"""Physical validation, quality audits and bounded causal feature imputation."""
import numpy as np
import pandas as pd

RANGES = {
    "temperature_c": (-90, 65), "humidity_pct": (0, 100),
    "precipitation_mm": (0, 500), "rain_mm": (0, 500),
    "rain_probability_pct": (0, 100), "wind_speed_kmh": (0, 400),
    "wind_direction_deg": (0, 360), "pressure_hpa": (250, 1100),
    "uv_index": (0, 30), "aqi": (0, float("inf")),
    **{key: (0, float("inf")) for key in (
        "pm25_ug_m3", "pm10_ug_m3", "co_ug_m3", "no2_ug_m3", "so2_ug_m3", "o3_ug_m3",
    )},
}
DUPLICATE_KEY = ["city_id", "source", "kind", "aqi_scale", "observation_time", "issued_at", "available_at"]
IMPUTABLE = (
    "temperature_c", "humidity_pct", "aqi_us_modeled", "aqi_waqi_station",
    "aqi_openweather", "wind_speed_kmh", "wind_direction_deg",
)


def validate_measurements(rows: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Null invalid values and return a per-metric physical validation audit."""
    from src.features.alignment import normalize_times

    frame = normalize_times(rows)
    duplicate_count = int(frame.duplicated(DUPLICATE_KEY).sum())
    frame = frame.drop_duplicates(DUPLICATE_KEY).sort_values("observation_time").reset_index(drop=True)
    audit = []
    measurement_audit = {}
    for metric, (lower, upper) in RANGES.items():
        if metric not in frame:
            continue
        raw = frame[metric]
        numeric = pd.to_numeric(raw.where(~raw.map(lambda value: isinstance(value, (bool, np.bool_)))), errors="coerce")
        invalid = raw.notna() & (~np.isfinite(numeric) | ~numeric.between(lower, upper))
        if metric == "aqi":
            ow = frame["aqi_scale"].eq("openweather_1_to_5")
            invalid |= ow & raw.notna() & ~numeric.isin([1, 2, 3, 4, 5])
        valid = numeric.mask(invalid)
        if metric == "wind_direction_deg":
            valid = valid % 360
        frame[metric] = valid
        flags = np.where(invalid, "invalid", np.where(valid.isna(), "missing", "valid"))
        frame[f"{metric}__quality"] = flags
        measurement_audit[metric] = {
            "metric": metric, "rows": len(frame), "missing_before": int(raw.isna().sum()),
            "invalid": int(invalid.sum()), "duplicates_removed": duplicate_count,
        }
        # Cross-capture rolling calculations on archived or revised data would
        # not be point-in-time features. Detect statistical outliers separately
        # on the aligned retrospective reference used for EDA.
    audit.extend(measurement_audit.values())
    return frame, pd.DataFrame(audit)


def flag_outliers(aligned: pd.DataFrame, fields: list[str]) -> pd.DataFrame:
    """Flag deviations from the previous 168 hours using a robust rolling IQR."""
    result = aligned.copy()
    for metric in fields:
        series = result[metric]
        if metric == "wind_direction_deg":
            series = ((series.diff() + 180) % 360 - 180).abs()
        previous = series.shift().rolling(168, min_periods=48)
        lower, upper = previous.quantile(0.25), previous.quantile(0.75)
        iqr = upper - lower
        result[f"{metric}__outlier"] = iqr.gt(0) & ((series < lower - 3 * iqr) | (series > upper + 3 * iqr))
    return result


def impute_causally(aligned: pd.DataFrame, *, max_gap_hours: int = 2) -> pd.DataFrame:
    """Fill bounded gaps within one source and keep donor and imputation metadata."""
    if max_gap_hours < 0:
        raise ValueError("Maximum gap cannot be negative")
    result = aligned.copy()
    for _, group in result.groupby("city_id", sort=False):
        times = group["valid_hour"]
        if times.duplicated().any() or not times.diff().dropna().eq(pd.Timedelta(hours=1)).all():
            raise ValueError("Imputation requires an ordered regular hourly grid per city")
    for field in IMPUTABLE:
        if field not in result:
            continue
        donors = pd.Series(pd.NaT, index=result.index, dtype="datetime64[ns, UTC]")
        result[f"{field}__imputed"] = False
        if not result[field].isna().any() or not result[field].notna().any():
            result[f"{field}__donor_hour"] = donors
            continue
        for _, group in result.groupby("city_id", sort=False):
            history = []
            for index, row in group.iterrows():
                provenance = tuple(row.get(f"{field}__{key}") for key in ("source", "kind", "aqi_scale"))
                discriminator = tuple(None if pd.isna(value) else value for value in provenance)
                if discriminator[0] is not None and history and discriminator != history[-1][2]:
                    history.clear()
                when, value = row["valid_hour"], row[field]
                if pd.notna(value) and discriminator[0] is not None:
                    history.append((when, value, discriminator))
                    history = history[-3:]
                    continue
                if not history or pd.notna(value) or when - history[-1][0] > pd.Timedelta(hours=max_gap_hours):
                    continue
                recent_after = when - pd.Timedelta(hours=max(3, max_gap_hours))
                samples = [value for hour, value, _ in history if hour >= recent_after]
                if field == "wind_speed_kmh":
                    filled = float(np.median(samples))
                elif field == "wind_direction_deg":
                    angles = np.deg2rad(samples)
                    sine, cosine = np.sin(angles).mean(), np.cos(angles).mean()
                    if np.hypot(sine, cosine) < 1e-8:
                        continue
                    filled = float(np.rad2deg(np.arctan2(sine, cosine)) % 360)
                else:
                    filled = samples[-1]
                donor_hour = history[-1][0]
                donor = group.loc[group["valid_hour"].eq(donor_hour)].iloc[0]
                result.at[index, field] = filled
                result.at[index, f"{field}__imputed"] = True
                donors.at[index] = donor_hour
                for key in ("source", "kind", "aqi_scale", "observation_time", "issued_at", "available_at"):
                    column = f"{field}__{key}"
                    if column in result:
                        result.at[index, column] = donor[column]
        result[f"{field}__donor_hour"] = donors
    return result
