"""Load selected versions and generate all 24 horizons from trained models."""
import numpy as np
import pandas as pd

from src.features.targets import LABEL_FIELDS
from src.features.training_data import calendar_design
from src.storage.feature_store import events
from src.storage.forecast_ledger import complete_issue, store_forecasts
from src.monitoring.data_drift import monitor_calendar


def forecast(state):
    store, settings, origin = state["store"], state["settings"], state["issue_time"]
    existing = store.read_since("forecasts", int(origin.timestamp() * 1000))
    if not existing.empty:
        previous = existing.loc[pd.to_datetime(existing.issue_time, utc=True).eq(origin)
                                & existing.city_id.eq(settings.city_id)]
        if complete_issue(previous):
            previous = previous.copy()
            for column in ("issue_time", "target_time"):
                previous[column] = pd.to_datetime(previous[column], utc=True)
            return {"forecasts": previous}
    history = [entry for entry in events(store, "active_models")
               if entry.get("city_id", settings.city_id) == settings.city_id
               and ("time" not in entry or pd.Timestamp(entry["time"]) <= origin)]
    if not history:
        raise ValueError("No active model versions")
    pointers = history[-1]["active"]
    keys = pd.DataFrame({"city_id": settings.city_id, "issue_time": origin, "lead_hours": list(range(1, 25))})
    keys["target_time"] = origin + pd.to_timedelta(keys.lead_hours, unit="h")
    features = calendar_design(keys, settings.timezone)
    feature_rows = features.copy()
    feature_rows["event_ms"] = int(origin.timestamp() * 1000)
    store.upsert("issued_features", feature_rows, ["city_id", "issue_time", "lead_hours"])
    monitor_calendar(store, features, "recent")
    cache, rows = {}, []
    for i, metric in enumerate(LABEL_FIELDS):
        pointer = pointers[metric]
        key = pointer["version"], pointer["family"]
        if key not in cache:
            cache[key] = state["registry"].predict(*key, features)
        pred = cache[key]
        if pred.shape != (24, len(LABEL_FIELDS)) or not np.isfinite(pred).all():
            raise ValueError("Model returned incomplete or invalid predictions")
        if metric == "wind_direction_cos":
            continue
        values = pred[:, i]
        if metric == "temperature_c" and not ((values >= -90) & (values <= 65)).all():
            raise ValueError("Temperature is outside the supported physical range")
        if metric == "wind_direction_sin":
            direction = np.hypot(pred[:, i], pred[:, i+1])
            values = np.where(direction > 1e-6, np.rad2deg(np.arctan2(pred[:, i], pred[:, i+1])) % 360, np.nan)
            metric = "wind_direction_deg"
        rows.append(keys.assign(metric=metric, value=values, model_version=key[0], model_family=key[1],
                                forecast_basis="trained_on_modeled_reference", run_id=state["run_id"]))
    return {"forecasts": store_forecasts(store, pd.concat(rows, ignore_index=True))}
