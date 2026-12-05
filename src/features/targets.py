"""Exact-hour labels for supervised forecasts. Labels never use feature fills."""
import numpy as np
import pandas as pd

from src.features.alignment import utc_column

LABEL_FIELDS = (
    "aqi_us_modeled", "temperature_c", "precipitation_mm", "rain_mm", "rain_occurrence",
    "humidity_pct", "uv_index", "wind_speed_kmh", "wind_direction_sin", "wind_direction_cos",
)


def make_targets(reference: pd.DataFrame, *, horizon: int = 24) -> pd.DataFrame:
    """Return labeled rows indexed by city, forecast origin and lead in hours."""
    if not 1 <= horizon <= 24:
        raise ValueError("Horizon must be from 1 through 24 hours")
    if any(c.endswith("__imputed") for c in reference.columns):
        raise ValueError("Targets must use the pre-imputation reference")
    if "dataset_role" in reference and not reference["dataset_role"].eq("retrospective_reference").all():
        raise ValueError("Targets require a retrospective reference series")
    data = reference.copy()
    data["valid_hour"] = utc_column(data["valid_hour"])
    valid = data["valid_hour"]
    if valid.isna().any() or not valid.eq(valid.dt.floor("h")).all():
        raise ValueError("Targets require exact UTC hours")
    if data.duplicated(["city_id", "valid_hour"]).any():
        raise ValueError("Target grid contains duplicate city and hour keys")
    rain = data["rain_mm"]
    data["rain_occurrence"] = rain.gt(0).astype("Int8").where(rain.notna())
    radians = np.deg2rad(data["wind_direction_deg"])
    data["wind_direction_sin"] = np.sin(radians)
    data["wind_direction_cos"] = np.cos(radians)
    source = data[["city_id", "valid_hour", *LABEL_FIELDS]].rename(columns={"valid_hour": "target_time"})
    source = source.rename(columns={field: f"target_{field}" for field in LABEL_FIELDS})
    origins = data[["city_id", "valid_hour"]].rename(columns={"valid_hour": "issue_time"})
    frames = []
    for lead in range(1, horizon + 1):
        target_time = origins["issue_time"] + pd.Timedelta(hours=lead)
        query = origins.assign(lead_hours=lead, target_time=target_time)
        frames.append(query.merge(source, on=["city_id", "target_time"], how="left", validate="one_to_one"))
    result = pd.concat(frames, ignore_index=True)
    result["target_basis"] = "modeled_reference"
    labels = [f"target_{field}" for field in LABEL_FIELDS]
    result["label_complete"] = result[labels].notna().all(axis=1)
    result["complete_horizon"] = result.groupby(["city_id", "issue_time"])["label_complete"].transform("all")
    return result.sort_values(["city_id", "issue_time", "lead_hours"]).reset_index(drop=True)
