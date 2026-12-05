"""Leakage-controlled design matrices and chronological benchmark folds."""
from dataclasses import dataclass

import numpy as np
import pandas as pd

from src.features.engineering import CALENDAR, calendar_features
from src.ingestion.ifs_runs import ASSUMED_DELAY, IFS_MODEL, IFS_SOURCE, IFS_VERSION, OPERATIONAL_START

KEYS = ("city_id", "issue_time", "lead_hours", "target_time")
CALENDAR_INPUTS = ("lead_hours", *CALENDAR)
WEATHER_VALUES = (
    "temperature_c", "humidity_pct", "precipitation_mm", "rain_mm", "wind_speed_kmh", "pressure_hpa",
)
WEATHER_INPUTS = (*CALENDAR_INPUTS, *[f"ifs_{field}" for field in WEATHER_VALUES],
                  "ifs_wind_sin", "ifs_wind_cos", "ifs_rain_occurrence", "ifs_run_lead_hours")
WEATHER_LABELS = (
    "temperature_c", "precipitation_mm", "rain_mm", "rain_occurrence", "humidity_pct",
    "wind_speed_kmh", "wind_direction_sin", "wind_direction_cos",
)
POLICY = "ifs50r1_00z_18h_v1"


def _is_utc(series: pd.Series) -> bool:
    return isinstance(series.dtype, pd.DatetimeTZDtype) and str(series.dtype.tz) == "UTC"


def validate_keys(keys: pd.DataFrame) -> None:
    for name in ("issue_time", "target_time"):
        if not _is_utc(keys[name]) or keys[name].isna().any():
            raise ValueError(f"{name} must contain UTC timestamps")
        if not keys[name].dt.floor("h").eq(keys[name]).all():
            raise ValueError(f"{name} must contain exact UTC hours")
    if (keys["city_id"].isna().any() or keys.duplicated(["city_id", "issue_time", "lead_hours"]).any()
            or not keys["lead_hours"].isin(range(1, 25)).all()
            or not (keys["target_time"] - keys["issue_time"]).eq(
                pd.to_timedelta(keys["lead_hours"], unit="h")).all()):
        raise ValueError("Invalid or duplicate forecast keys")


def calendar_design(keys: pd.DataFrame, timezone: str) -> pd.DataFrame:
    """Create known-ahead features without any historical predictor values."""
    result = keys.loc[:, list(KEYS)].reset_index(drop=True).copy()
    validate_keys(result)
    for name in ("issue_time", "target_time"):
        result[name] = result[name].astype("datetime64[ns, UTC]")
    clock = calendar_features(pd.DatetimeIndex(result["target_time"]), timezone)
    result = pd.concat([result, pd.DataFrame(clock, dtype="float32")], axis=1)
    return result


def weather_design(
    keys: pd.DataFrame, runs: pd.DataFrame, timezone: str, *, retrospective: bool,
) -> pd.DataFrame:
    """Join same-vintage exogenous forecasts using explicit availability evidence."""
    base = calendar_design(keys, timezone)
    midnight = base["issue_time"].dt.floor("D")
    base["initialized_at"] = midnight.where(
        base["issue_time"] > midnight + ASSUMED_DELAY, midnight - pd.Timedelta(days=1),
    )
    run_times = ("initialized_at", "valid_time", "estimated_available_at", "retrieved_at", "provider_issued_at")
    for name in run_times:
        if not _is_utc(runs[name]):
            raise ValueError(f"{name} must use UTC")
    compatible = runs.loc[
        runs["source"].eq(IFS_SOURCE) & runs["source_type"].eq("explicit_provider_forecast_run")
        & runs["provider"].eq("open-meteo") & runs["model"].eq(IFS_MODEL)
        & runs["model_cycle"].eq(IFS_VERSION)
        & runs["initialized_at"].ge(pd.Timestamp(OPERATIONAL_START, tz="UTC"))
        & runs["initialized_at"].dt.floor("D").eq(runs["initialized_at"])
    ].copy()
    for name in run_times:
        compatible[name] = compatible[name].astype("datetime64[ns, UTC]")
    if (compatible["retrieved_at"].isna().any()
            or not compatible["retrieved_at"].ge(compatible["initialized_at"]).all()
            or not compatible["run_lead_hours"].isin(range(68)).all()
            or not compatible["valid_time"].sub(compatible["initialized_at"]).eq(
                pd.to_timedelta(compatible["run_lead_hours"], unit="h")).all()
            or not compatible["estimated_available_at"].eq(compatible["initialized_at"] + ASSUMED_DELAY).all()):
        raise ValueError("Invalid run chronology or availability metadata")
    # Freeze the earliest retained capture; a later revision cannot override it.
    compatible = compatible.sort_values("retrieved_at", kind="stable").drop_duplicates(
        ["city_id", "initialized_at", "valid_time"], keep="first",
    )
    joined = base.merge(
        compatible.rename(columns={"valid_time": "target_time"}),
        on=["city_id", "initialized_at", "target_time"], how="left", validate="many_to_one",
    )
    eligible = joined["estimated_available_at"].lt(joined["issue_time"])
    eligible &= joined["provider_issued_at"].isna() | joined["provider_issued_at"].lt(joined["issue_time"])
    if not retrospective:
        eligible &= joined["retrieved_at"].lt(joined["issue_time"])
    joined = joined.loc[eligible].copy()
    for field in WEATHER_VALUES:
        joined[f"ifs_{field}"] = joined[field].astype("float32")
    angle = np.deg2rad(joined["wind_direction_deg"])
    joined["ifs_wind_sin"], joined["ifs_wind_cos"] = np.sin(angle).astype("float32"), np.cos(angle).astype("float32")
    joined["ifs_rain_occurrence"] = joined["rain_mm"].gt(0).astype("float32").where(joined["rain_mm"].notna())
    joined["ifs_run_lead_hours"] = joined["run_lead_hours"].astype("float32")
    joined["availability_mode"] = "reconstructed_guard" if retrospective else "observed_capture"
    return joined.loc[:, [
        *KEYS, *CALENDAR, *WEATHER_INPUTS[len(CALENDAR_INPUTS):], "initialized_at",
        "provider_issued_at", "estimated_available_at", "retrieved_at", "availability_evidence",
        "provider", "source", "source_type", "model", "model_cycle", "availability_mode",
    ]].reset_index(drop=True)


def chronological_splits(keys: pd.DataFrame) -> pd.Series:
    """Partition by origin and purge targets reaching the next partition."""
    validate_keys(keys)
    origins = pd.DatetimeIndex(keys["issue_time"].unique()).sort_values()
    if len(origins) < 3:
        raise ValueError("At least three origins are required")
    max_target = keys.groupby("issue_time")["target_time"].transform("max")
    first_val = origins[int(len(origins) * 0.70)]
    first_test = origins[min(int(len(origins) * 0.85), len(origins) - 1)]
    if first_val >= first_test:
        raise ValueError("Not enough distinct validation and test origins")
    issue = keys["issue_time"]
    values = np.select([
        issue.lt(first_val) & max_target.lt(first_val),
        issue.ge(first_val) & issue.lt(first_test) & max_target.lt(first_test),
        issue.ge(first_test),
    ], ["train", "validation", "test"], default="purged")
    return pd.Series(values, index=keys.index, dtype="string")


@dataclass(frozen=True)
class Fold:
    keys: pd.DataFrame
    X: pd.DataFrame
    y: pd.Series


def fold_inputs(data: pd.DataFrame, *, metric: str, split: str, weather: bool = False) -> Fold:
    """Random Forest/tabular interface. Only the registered predictors enter X."""
    if split not in ("train", "validation", "test"):
        raise ValueError("Choose a train, validation or test fold")
    features = WEATHER_INPUTS if weather else CALENDAR_INPUTS
    target = f"target_{metric}"
    subset = data.loc[data["split"].eq(split)].dropna(subset=[*features, target]).copy()
    validate_keys(subset)
    eligible = subset.groupby(["city_id", "issue_time"])["lead_hours"].transform("size").eq(24)
    subset = subset.loc[eligible]
    subset = subset.sort_values(["city_id", "issue_time", "lead_hours"])
    return Fold(subset.loc[:, list(KEYS)], subset.loc[:, list(features)], subset[target])


def sarimax_inputs(fold: Fold, *, lead: int) -> tuple[pd.Series, pd.DataFrame]:
    """Provide one equally spaced lead series for a single city and fold."""
    keys = fold.keys.loc[fold.keys["lead_hours"].eq(lead)]
    index = pd.DatetimeIndex(keys["issue_time"])
    if keys["city_id"].nunique() != 1 or not index.equals(pd.date_range(index.min(), periods=len(keys), freq="h")):
        raise ValueError("SARIMAX requires one contiguous hourly city/lead series")
    return fold.y.loc[keys.index].set_axis(index), fold.X.loc[keys.index].set_axis(index)


def lstm_inputs(fold: Fold, *, lead: int, lookback: int) -> tuple[np.ndarray, np.ndarray]:
    """Build trailing, contiguous input windows within a single supplied fold."""
    if lookback < 1 or not 1 <= lead <= 24:
        raise ValueError("Lookback and lead are out of range")
    windows, labels = [], []
    selected = fold.keys.loc[fold.keys["lead_hours"].eq(lead)]
    for _, keys in selected.groupby("city_id", sort=False):
        keys = keys.sort_values("issue_time")
        x, y = fold.X.loc[keys.index].to_numpy(), fold.y.loc[keys.index].to_numpy()
        times = keys["issue_time"].tolist()
        for i in range(lookback - 1, len(keys)):
            start = i - lookback + 1
            if times[i] - times[start] == pd.Timedelta(hours=lookback - 1):
                windows.append(x[start:i + 1])
                labels.append(y[i])
    return np.asarray(windows).reshape(-1, lookback, fold.X.shape[1]), np.asarray(labels)
