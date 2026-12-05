"""Keyless Open-Meteo weather, reanalysis and CAMS air-quality adapters."""
import json
from datetime import UTC, date, datetime, timedelta
from typing import Any

from config.settings import OPENMETEO_AIR, OPENMETEO_ARCHIVE, OPENMETEO_FORECAST, Settings
from src.ingestion.http import IngestionError, get_json
from src.ingestion.schema import AQIScale, DataKind, Reading, number, object_field, reading, timestamp

WEATHER_FIELDS = {
    "temperature_2m": ("temperature_c", "°C"),
    "relative_humidity_2m": ("humidity_pct", "%"),
    "precipitation": ("precipitation_mm", "mm"),
    "wind_speed_10m": ("wind_speed_kmh", "km/h"),
    "wind_direction_10m": ("wind_direction_deg", "°"),
    "surface_pressure": ("pressure_hpa", "hPa"),
}

FORECAST_FIELDS = {
    **WEATHER_FIELDS,
    "rain": ("rain_mm", "mm"),
    "showers": ("showers_mm", "mm"),
    "precipitation_probability": ("rain_probability_pct", "%"),
    "uv_index": ("uv_index", ""),
}

AIR_FIELDS = {
    "pm2_5": ("pm25_ug_m3", "μg/m³"), "pm10": ("pm10_ug_m3", "μg/m³"),
    "carbon_monoxide": ("co_ug_m3", "μg/m³"),
    "nitrogen_dioxide": ("no2_ug_m3", "μg/m³"),
    "sulphur_dioxide": ("so2_ug_m3", "μg/m³"),
    "ozone": ("o3_ug_m3", "μg/m³"), "us_aqi": ("aqi", "USAQI"),
    "uv_index": ("uv_index", ""),
}


def _hourly(
    settings: Settings, source: str, url: str, fields: dict[str, tuple[str, str]],
    kind: DataKind, **params: Any,
) -> list[Reading]:
    payload = get_json(source, url, {
        "latitude": settings.latitude, "longitude": settings.longitude,
        "timezone": "GMT", "hourly": ",".join(fields), **params,
    }, settings)
    if payload.get("error"):
        raise IngestionError(f"{source}: provider rejected request")
    if type(payload.get("utc_offset_seconds")) is not int or payload["utc_offset_seconds"] != 0:
        raise IngestionError(f"{source}: expected UTC data")
    hourly = object_field(payload, "hourly", required=True)
    units = object_field(payload, "hourly_units")
    times = hourly.get("time")
    if not isinstance(times, list) or not times:
        raise IngestionError(f"{source}: missing hourly timestamps")
    series = {}
    for key, (field, expected) in fields.items():
        values = hourly.get(key)
        if values is None:
            series[field] = [None] * len(times)
            continue
        if not isinstance(values, list) or len(values) != len(times):
            raise IngestionError(f"{source}: invalid series length for {key}")
        actual = units.get(key)
        if isinstance(actual, str):
            actual = actual.replace("µ", "μ")
        # Open-Meteo reports dimensionless UV as an empty unit.
        if actual != expected:
            raise IngestionError(f"{source}: unexpected units for {key}")
        series[field] = values

    if "showers_mm" in series:
        # The live endpoint splits liquid rain into large-scale and convective
        # components. ERA5's historical rain field already includes both.
        rain = map(number, series["rain_mm"])
        showers = map(number, series.pop("showers_mm"))
        series["rain_mm"] = [
            large_scale + convective
            if large_scale is not None and convective is not None and min(large_scale, convective) >= 0
            else None
            for large_scale, convective in zip(rain, showers, strict=True)
        ]
    now = datetime.now(UTC)
    rows = []
    for index, time in enumerate(times):
        if not isinstance(time, str):
            raise IngestionError(f"{source}: expected an ISO hourly timestamp")
        valid_at = timestamp(time, assume_utc=True)
        if (
            valid_at.minute or valid_at.second or valid_at.microsecond
            or (rows and valid_at <= rows[-1].observation_time)
        ):
            raise IngestionError(f"{source}: timestamps are not unique ordered UTC hours")
        if kind in (DataKind.REANALYSIS, DataKind.ARCHIVED_FORECAST) and valid_at > now:
            raise IngestionError(f"{source}: future timestamp in historical response")
        scale = AQIScale.US_AQI if "aqi" in series else None
        rows.append(reading(
            settings, valid_at, now, source, kind,
            aqi_scale=scale,
            provider_values_json=json.dumps({
                "time": time, "units": units,
                "values": {key: hourly[key][index] for key in fields if hourly.get(key) is not None},
                "grid_latitude": payload.get("latitude"), "grid_longitude": payload.get("longitude"),
            }) if kind in (DataKind.REANALYSIS, DataKind.ARCHIVED_FORECAST) else None,
            **{field: values[index] for field, values in series.items()},
        ))
    return rows


def fetch_weather_forecast(settings: Settings) -> list[Reading]:
    """Fetch the next 24 hourly provider forecasts on the UTC clock."""
    return _future(
        settings, "openmeteo_weather_forecast", OPENMETEO_FORECAST, FORECAST_FIELDS,
        temperature_unit="celsius", wind_speed_unit="kmh", precipitation_unit="mm",
    )


def fetch_weather_history(settings: Settings, start: date, end: date) -> list[Reading]:
    """Fetch a date range of hourly ERA5 reanalysis, inclusive."""
    return _hourly(
        settings, "openmeteo_era5", OPENMETEO_ARCHIVE, {**WEATHER_FIELDS, "rain": ("rain_mm", "mm")},
        DataKind.REANALYSIS, start_date=start.isoformat(), end_date=end.isoformat(),
        models="era5", temperature_unit="celsius", wind_speed_unit="kmh", precipitation_unit="mm",
    )


def fetch_air_forecast(settings: Settings) -> list[Reading]:
    """Fetch the next 24 hourly provider estimates on the CAMS global domain."""
    return _future(
        settings, "openmeteo_cams_forecast", OPENMETEO_AIR, AIR_FIELDS,
        domains="cams_global",
    )


def _future(
    settings: Settings, source: str, url: str, fields: dict[str, tuple[str, str]], **params: Any,
) -> list[Reading]:
    origin = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    expected = [origin + timedelta(hours=h) for h in range(1, settings.forecast_hours + 1)]
    rows = _hourly(
        settings, source, url, fields, DataKind.PROVIDER_FORECAST,
        start_hour=expected[0].strftime("%Y-%m-%dT%H:%M"),
        end_hour=expected[-1].strftime("%Y-%m-%dT%H:%M"),
        **params,
    )
    if [row.observation_time for row in rows] != expected:
        raise IngestionError(f"{source}: incomplete forecast horizon")
    return rows


def fetch_air_history(settings: Settings, start: date, end: date) -> list[Reading]:
    """Fetch past CAMS global outputs. Historic valid times do not imply observations."""
    if end >= datetime.now(UTC).date() or end < start:
        raise IngestionError("CAMS history requires an ordered range ending before today (UTC)")
    return _hourly(
        settings, "openmeteo_cams_archive", OPENMETEO_AIR, AIR_FIELDS,
        DataKind.ARCHIVED_FORECAST, domains="cams_global",
        start_date=start.isoformat(), end_date=end.isoformat(),
    )
