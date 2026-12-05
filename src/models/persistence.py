"""Previous-day forecasts with separate retrospective and as-of views."""
import numpy as np
import pandas as pd

from src.features.targets import LABEL_FIELDS
from src.features.training_data import KEYS, validate_keys


def previous_day(keys: pd.DataFrame, reference: pd.DataFrame):
    """Return both exact -24 h predictions and the subset known at issue time."""
    validate_keys(keys)
    target_names = [f"target_{field}" for field in LABEL_FIELDS]
    actual = reference.copy()
    actual["rain_occurrence"] = actual.rain_mm.gt(0).where(actual.rain_mm.notna())
    radians = np.deg2rad(actual["wind_direction_deg"])
    actual["wind_direction_sin"], actual["wind_direction_cos"] = np.sin(radians), np.cos(radians)
    actual = actual[["city_id", "valid_hour", *LABEL_FIELDS]].rename(
        columns={"valid_hour": "previous_time", **dict(zip(LABEL_FIELDS, target_names))}
    )
    # Reference time is the forecast valid hour minus one day, including lead 24.
    request = keys.loc[:, list(KEYS)].assign(previous_time=keys.target_time - pd.Timedelta(days=1))
    previous = request.merge(actual, on=["city_id", "previous_time"], how="left", validate="many_to_one")
    alias = {"rain_occurrence": "rain_mm", "wind_direction_sin": "wind_direction_deg",
             "wind_direction_cos": "wind_direction_deg"}
    evidence = reference.set_index(["city_id", "valid_hour"])
    lookup = pd.MultiIndex.from_frame(previous[["city_id", "previous_time"]])
    retrospective = previous[target_names].astype("float64")
    operational = retrospective.copy()
    for field in LABEL_FIELDS:
        provenance = f"{alias.get(field, field)}__available_at"
        if provenance not in evidence:
            operational[f"target_{field}"] = float("nan")
            continue
        available = pd.to_datetime(evidence[provenance].reindex(lookup).reset_index(drop=True), utc=True)
        on_time = previous.previous_time.le(previous.issue_time) & available.le(previous.issue_time)
        released = f"{alias.get(field, field)}__issued_at"
        if released in evidence:
            issue = pd.to_datetime(evidence[released].reindex(lookup).reset_index(drop=True), utc=True)
            on_time &= issue.isna() | issue.le(previous.issue_time)
        operational[f"target_{field}"] = operational[f"target_{field}"].where(on_time)
    return retrospective, operational
