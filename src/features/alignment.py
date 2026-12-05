"""UTC alignment with explicit source, scale and availability contracts."""
from collections.abc import Mapping
from datetime import timedelta

import pandas as pd

WEATHER = (
    "temperature_c", "humidity_pct", "precipitation_mm", "rain_mm",
    "wind_speed_kmh", "wind_direction_deg", "pressure_hpa",
)
CAMS = ("uv_index", "pm25_ug_m3", "pm10_ug_m3", "co_ug_m3", "no2_ug_m3", "so2_ug_m3", "o3_ug_m3")
FORECAST_KINDS = {"provider_forecast", "archived_forecast"}
PROVENANCE = ("source", "kind", "aqi_scale", "observation_time", "issued_at", "available_at")


def utc_column(values: pd.Series) -> pd.Series:
    """Normalize offset-bearing inputs and reject implicit timezone assumptions."""
    if isinstance(values.dtype, pd.DatetimeTZDtype):
        return values.dt.tz_convert("UTC").astype("datetime64[ns, UTC]")
    stamps = []
    for value in values:
        if pd.isna(value):
            stamps.append(pd.NaT)
            continue
        try:
            stamp = pd.Timestamp(value)
        except (TypeError, ValueError, OverflowError):
            raise ValueError("Invalid timestamp") from None
        if stamp.tzinfo is None:
            raise ValueError("Timestamps must include a timezone")
        stamps.append(stamp.tz_convert("UTC"))
    return pd.Series(pd.DatetimeIndex(stamps, tz="UTC"), index=values.index)


def normalize_times(rows: pd.DataFrame) -> pd.DataFrame:
    frame = rows.copy()
    for name in ("observation_time", "ingested_at", "issued_at", "available_at"):
        if name not in frame:
            frame[name] = pd.NaT
        frame[name] = utc_column(frame[name])
    if frame["observation_time"].isna().any():
        raise ValueError("Missing observation timestamp")
    # Capture time is a lower bound on what this system knew.
    availability = frame["available_at"]
    capture = frame["ingested_at"]
    frame["available_at"] = availability.where(capture.isna() | (availability >= capture), capture)
    return frame


def source_contract(reference: bool) -> dict[str, tuple[str, str | None, tuple[str, ...]]]:
    """Map outputs to input fields, AQI scales and ordered compatible sources."""
    primary = ("openmeteo_era5",) if reference else ("openweather_current",)
    cams = ("openmeteo_cams_archive",) if reference else ("openmeteo_cams_forecast",)
    contract = {field: (field, None, primary) for field in WEATHER}
    if not reference:
        # Current rain and pressure have different semantics from ERA5.
        contract.pop("precipitation_mm")
        contract.pop("rain_mm")
        contract.pop("pressure_hpa")
        contract["openweather_rain_mm"] = ("precipitation_mm", None, primary)
        contract["openweather_pressure_hpa"] = ("pressure_hpa", None, primary)
    contract.update({field: (field, None, cams) for field in CAMS})
    contract["aqi_us_modeled"] = ("aqi", "us_aqi", cams)
    contract["aqi_waqi_station"] = ("aqi", "us_aqi_waqi", ("aqicn_station",))
    contract["aqi_openweather"] = ("aqi", "openweather_1_to_5", ("openweather_air",))
    return contract


def align_hourly(
    rows: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp, *, city_id: str,
    reference: bool = False, max_age: timedelta = timedelta(hours=3),
    contract: Mapping[str, tuple[str, str | None, tuple[str, ...]]] | None = None,
    allow_captured_forecasts: bool = False,
) -> pd.DataFrame:
    """Build a regular grid. Retrospective references must be requested explicitly."""
    start, end = utc_column(pd.Series([start, end]))
    if pd.isna(start) or pd.isna(end) or start != start.floor("h") or end != end.floor("h") or end < start:
        raise ValueError("Grid bounds must be ordered whole UTC hours")
    if max_age < timedelta(0):
        raise ValueError("Maximum age cannot be negative")
    frame = normalize_times(rows.loc[rows["city_id"].eq(city_id)])
    frame["valid_hour"] = frame["observation_time"].dt.ceil("h")
    app_flags = frame.get("quality_flags", pd.Series([()] * len(frame), index=frame.index))
    known_bad = app_flags.map(lambda flags: flags is not None and ("stale" in flags or "future_time" in flags))
    frame["stale"] = known_bad | (
        frame["valid_hour"] - frame["observation_time"] > max_age
    )
    source_time = frame["observation_time"]
    forecast = frame["kind"].isin(FORECAST_KINDS)
    if not reference:
        issued_in_time = frame["issued_at"].le(frame["valid_hour"])
        if allow_captured_forecasts:
            # A prospectively captured forecast was known to this project at
            # capture time even when the provider run's issue time is unknown.
            issued_in_time |= (
                frame["kind"].eq("provider_forecast") & frame["issued_at"].isna()
                & frame["ingested_at"].le(frame["valid_hour"])
            )
        frame = frame.loc[
            ~frame["stale"] & frame["available_at"].le(frame["valid_hour"])
            & source_time.le(frame["valid_hour"])
            & (~forecast | issued_in_time)
        ]
    frame = frame.drop_duplicates(
        ["source", "kind", "aqi_scale", "observation_time", "issued_at", "available_at"], keep="first",
    )
    index = pd.date_range(start, end, freq="h", name="valid_hour")
    columns = {}
    for output, (metric, scale, sources) in (contract if contract is not None else source_contract(reference)).items():
        if scale is None and metric == "aqi":
            raise ValueError("AQI outputs require an explicit scale")
        candidates = frame.loc[frame["source"].isin(sources)].copy()
        if scale is not None:
            candidates = candidates.loc[candidates["aqi_scale"].eq(scale)]
        if metric not in candidates:
            candidates[metric] = float("nan")
        candidates["priority"] = candidates["source"].map({source: n for n, source in enumerate(sources)})
        candidates["missing"] = candidates[metric].isna()
        available_ascending = reference
        chosen = candidates.sort_values(
            ["missing", "priority", "observation_time", "available_at"],
            ascending=[True, True, False, available_ascending], kind="stable",
        ).drop_duplicates("valid_hour").set_index("valid_hour").reindex(index)
        columns[output] = chosen[metric]
        for key in (*PROVENANCE, "stale"):
            columns[f"{output}__{key}"] = chosen[key]
    result = pd.DataFrame(columns, index=index)
    result.insert(0, "city_id", city_id)
    result.insert(1, "dataset_role", "retrospective_reference" if reference else "point_in_time")
    return result.reset_index()
