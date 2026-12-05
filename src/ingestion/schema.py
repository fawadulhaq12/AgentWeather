"""Canonical units, timestamps, data quality and source provenance."""
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from math import isfinite
from typing import Any

from config.settings import Settings
from src.ingestion.http import IngestionError


class DataKind(StrEnum):
    STATION_OBSERVATION = "station_observation"
    PROVIDER_CURRENT = "provider_current"
    PROVIDER_FORECAST = "provider_forecast"
    ARCHIVED_FORECAST = "archived_forecast"
    REANALYSIS = "reanalysis"
    MODELED_ESTIMATE = "modeled_estimate"


class AQIScale(StrEnum):
    US_AQI = "us_aqi"
    US_AQI_WAQI = "us_aqi_waqi"
    OPENWEATHER_1_TO_5 = "openweather_1_to_5"


@dataclass(frozen=True)
class Reading:
    """Normalized reading. For a forecast, observation_time is its valid time."""
    city_id: str
    observation_time: datetime
    ingested_at: datetime
    source: str
    kind: DataKind
    age_seconds: float
    quality_flags: tuple[str, ...]
    temperature_c: float | None = None
    humidity_pct: float | None = None
    precipitation_mm: float | None = None
    rain_probability_pct: float | None = None
    aqi: float | None = None
    aqi_scale: AQIScale | None = None
    uv_index: float | None = None
    wind_speed_kmh: float | None = None
    wind_direction_deg: float | None = None
    pressure_hpa: float | None = None
    pm25_ug_m3: float | None = None
    pm10_ug_m3: float | None = None
    co_ug_m3: float | None = None
    no2_ug_m3: float | None = None
    so2_ug_m3: float | None = None
    o3_ug_m3: float | None = None
    station_id: str | None = None
    rain_mm: float | None = None
    issued_at: datetime | None = None
    available_at: datetime | None = None
    provider_values_json: str | None = None
    station_distance_km: float | None = None

    @property
    def ephemeral(self) -> bool:
        """AQICN readings are for transient use under the current project policy."""
        return self.source == "aqicn_station"


def timestamp(value: Any, *, assume_utc: bool = False) -> datetime:
    """Normalize epoch seconds or an ISO timestamp. Require an explicit time basis."""
    try:
        if type(value) in (int, float):
            return datetime.fromtimestamp(value, UTC)
        if isinstance(value, str):
            decoded = datetime.fromisoformat(value)
            if len(value) < 16 or (decoded.tzinfo is None and not assume_utc):
                raise ValueError
            return decoded.replace(tzinfo=decoded.tzinfo or UTC).astimezone(UTC)
    except (ValueError, OSError, OverflowError):
        pass
    raise IngestionError("Invalid provider timestamp")


def number(value: Any) -> float | None:
    """Accept a finite JSON number. Leave absent or malformed measurements null."""
    if type(value) in (int, float):
        try:
            if isfinite(value):
                return float(value)
        except OverflowError:
            pass
    return None


def object_field(obj: dict[str, Any], key: str, *, required: bool = False) -> dict[str, Any]:
    """Read a nested object, allowing a null or omitted optional object."""
    value = obj.get(key)
    if value is None and not required:
        return {}
    if not isinstance(value, dict):
        raise IngestionError(f"Invalid provider object: {key}")
    return value


def reading(
    settings: Settings, valid_at: datetime, ingested_at: datetime, source: str,
    kind: DataKind, *, live: bool = False, flags: tuple[str, ...] = (),
    aqi_scale: AQIScale | None = None, station_id: str | None = None,
    provider_values_json: str | None = None,
    station_distance_km: float | None = None,
    **measurements: Any,
) -> Reading:
    """Add per-field quality flags and preserve null metrics."""
    age = (ingested_at - valid_at).total_seconds()
    values = {}
    for field, raw in measurements.items():
        value = number(raw)
        if value is not None:
            if field in {"humidity_pct", "rain_probability_pct"} and not 0 <= value <= 100:
                value = None
            elif field == "wind_direction_deg":
                value = value % 360 if 0 <= value <= 360 else None
            elif field != "temperature_c" and value < 0:
                value = None
        if value is None:
            flag = "missing" if raw is None else "invalid"
            flags += (f"{flag}:{field}",)
        values[field] = value
    if live and age > settings.stale_minutes * 60:
        flags += ("stale",)
    if live and age < 0:
        flags += ("future_time",)
    return Reading(
        settings.city_id, valid_at, ingested_at, source, kind, age, flags,
        aqi_scale=aqi_scale, station_id=station_id, available_at=ingested_at,
        provider_values_json=provider_values_json, station_distance_km=station_distance_km, **values,
    )


def require_aqi_scale(rows: list[Reading], scale: AQIScale) -> None:
    """Reject values from any other AQI scale before combining series."""
    if any(row.aqi is not None and row.aqi_scale != scale for row in rows):
        raise IngestionError("Incompatible AQI scales")
