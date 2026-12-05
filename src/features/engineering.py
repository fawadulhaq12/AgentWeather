"""Versioned, point-in-time hourly features shared by replay and serving."""
import numpy as np
import pandas as pd

FEATURE_VERSION = "v1"
KEYS = ("city_id", "issue_time")
LAGS = (1, 3, 6, 12, 24, 48, 168)
WINDOWS = (3, 6, 12, 24)
INPUTS = (
    "temperature_c", "humidity_pct", "precipitation_mm", "rain_mm", "wind_speed_kmh",
    "wind_direction_deg", "pressure_hpa", "uv_index", "aqi_us_modeled",
    "pm25_ug_m3", "pm10_ug_m3", "co_ug_m3", "no2_ug_m3", "so2_ug_m3", "o3_ug_m3",
)
SERIES = tuple(key for key in INPUTS if key != "wind_direction_deg") + (
    "wind_direction_sin", "wind_direction_cos", "rain_occurrence",
)
EXTREMA = {"temperature_c", "aqi_us_modeled", "pressure_hpa", "wind_speed_kmh"}
CHANGES = ("temperature_c", "aqi_us_modeled", "pressure_hpa")
CALENDAR = (
    "hour", "day", "month", "day_of_week", "day_of_year",
    "season_djf", "season_mam", "season_jja", "season_son",
    "hour_sin", "hour_cos", "day_of_week_sin", "day_of_week_cos",
    "month_sin", "month_cos", "day_of_year_sin", "day_of_year_cos",
)
INDICATORS = tuple(f"{field}__{suffix}" for field in INPUTS for suffix in ("missing", "imputed"))
HISTORY = tuple(
    name for field in SERIES for name in (
        *(f"{field}__lag_{lag}h" for lag in LAGS),
        *(f"{field}__{stat}_{window}h" for window in WINDOWS for stat in
          (("mean", "std", "min", "max") if field in EXTREMA else ("mean", "std"))),
    )
)
CHANGE_FEATURES = tuple(f"{field}__change_{lag}h" for field in CHANGES for lag in (1, 24))
FEATURE_NAMES = CALENDAR + SERIES + INDICATORS + HISTORY + CHANGE_FEATURES


def calendar_features(index: pd.DatetimeIndex, timezone: str) -> dict:
    local = index.tz_convert(timezone)
    result = {
        "hour": local.hour, "day": local.day, "month": local.month,
        "day_of_week": local.dayofweek, "day_of_year": local.dayofyear,
    }
    for name, months in {
        "djf": (12, 1, 2), "mam": (3, 4, 5), "jja": (6, 7, 8), "son": (9, 10, 11),
    }.items():
        result[f"season_{name}"] = local.month.isin(months)
    for name, value, period in (
        ("hour", local.hour, 24), ("day_of_week", local.dayofweek, 7),
        ("month", local.month - 1, 12), ("day_of_year", local.dayofyear - 1, np.where(local.is_leap_year, 366, 365)),
    ):
        angle = 2 * np.pi * value / period
        result[f"{name}_sin"], result[f"{name}_cos"] = np.sin(angle), np.cos(angle)
    return result


def validate_feature_schema(frame: pd.DataFrame) -> None:
    """Preflight portable key, order, dtypes and uniqueness before persistence."""
    if tuple(frame.columns) != (*KEYS, *FEATURE_NAMES):
        raise ValueError("Feature columns do not match the versioned schema")
    if str(frame["issue_time"].dtype) != "datetime64[ns, UTC]":
        raise ValueError("Feature issue_time must use UTC")
    if frame[list(KEYS)].isna().any().any() or frame.duplicated(list(KEYS)).any():
        raise ValueError("Feature keys must be complete and unique")
    if not all(dtype == np.dtype("float32") for dtype in frame.dtypes.iloc[len(KEYS):]):
        raise ValueError("Feature values must use float32")


def _city_features(frame: pd.DataFrame, timezone: str) -> pd.DataFrame:
    index = pd.DatetimeIndex(frame["valid_hour"])
    if index.tz is None or index.hasnans or index.has_duplicates or not index.is_monotonic_increasing:
        raise ValueError("Feature rows require ordered unique hourly UTC timestamps")
    index = index.tz_convert("UTC").astype("datetime64[ns, UTC]")
    if not index.floor("h").equals(index) or (
        len(index) > 1 and not ((index[1:] - index[:-1]) == pd.Timedelta(hours=1)).all()
    ):
        raise ValueError("Feature rows require a regular hourly UTC grid")

    values, indicators = {}, {}
    cutoff = pd.Series(index, index=frame.index)
    for field in INPUTS:
        value = frame[field].astype(float)
        populated = value.notna()
        if populated.any():
            available = frame[f"{field}__available_at"]
            valid = frame[f"{field}__observation_time"]
            issued = frame[f"{field}__issued_at"]
            eligible = available.le(cutoff) & valid.le(cutoff) & (issued.isna() | issued.le(cutoff))
            if not eligible.loc[populated].all():
                raise ValueError(f"Feature {field} is unavailable at its forecast origin")
        imputed = frame.get(f"{field}__imputed", pd.Series(False, index=frame.index)).astype(bool)
        indicators[f"{field}__missing"] = value.isna() | imputed
        indicators[f"{field}__imputed"] = imputed
        values[field] = value

    direction = np.deg2rad(values.pop("wind_direction_deg"))
    values["wind_direction_sin"], values["wind_direction_cos"] = np.sin(direction), np.cos(direction)
    rain = values["rain_mm"]
    values["rain_occurrence"] = rain.gt(0).astype(float).where(rain.notna())
    data = {**calendar_features(index, timezone), **values, **indicators}

    for field in SERIES:
        series = values[field]
        for lag in LAGS:
            data[f"{field}__lag_{lag}h"] = series.shift(lag)
        for window in WINDOWS:
            rolling = series.rolling(window, min_periods=window)
            data[f"{field}__mean_{window}h"] = rolling.mean()
            data[f"{field}__std_{window}h"] = rolling.std(ddof=0)
            if field in EXTREMA:
                data[f"{field}__min_{window}h"] = rolling.min()
                data[f"{field}__max_{window}h"] = rolling.max()
    for field in CHANGES:
        for lag in (1, 24):
            data[f"{field}__change_{lag}h"] = values[field].diff(lag)

    features = pd.DataFrame(data, index=frame.index).loc[:, FEATURE_NAMES].astype("float32")
    features.insert(0, "issue_time", index)
    features.insert(0, "city_id", frame["city_id"].astype("string"))
    return features


def engineer_features(aligned: pd.DataFrame, *, timezone: str) -> pd.DataFrame:
    """Generate causal features from aligned point-in-time data only."""
    if aligned.empty or not aligned["dataset_role"].eq("point_in_time").all():
        raise ValueError("Feature engineering requires point-in-time input rows")
    if aligned["city_id"].isna().any():
        raise ValueError("Feature city IDs must be present")
    features = pd.concat(
        [_city_features(group, timezone) for _, group in aligned.groupby("city_id", sort=False)],
        ignore_index=True,
    )
    validate_feature_schema(features)
    return features
