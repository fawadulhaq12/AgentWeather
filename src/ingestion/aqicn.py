"""Transient WAQI station feed. Keep feed values out of persistence and logs."""
from datetime import UTC, datetime
from math import asin, cos, radians, sin, sqrt

from config.settings import AQICN_FEED, Settings, require_api_key
from src.ingestion.http import IngestionError, get_json
from src.ingestion.schema import AQIScale, DataKind, Reading, number, object_field, reading, timestamp


def _distance_from_target(geo: object, settings: Settings) -> float | None:
    if not isinstance(geo, list) or len(geo) != 2:
        return None
    latitude, longitude = map(number, geo)
    if latitude is None or longitude is None or abs(latitude) > 90 or abs(longitude) > 180:
        return None
    origin, target = radians(settings.latitude), radians(latitude)
    latitude_term = sin((target - origin) / 2) ** 2
    longitude_term = cos(origin) * cos(target) * sin(radians(longitude - settings.longitude) / 2) ** 2
    return 2 * 6371.0 * asin(sqrt(min(1.0, latitude_term + longitude_term)))


def fetch_station_air(settings: Settings) -> Reading:
    """Fetch the nearby station's published AQI, retaining station identity."""
    source = "aqicn_station"
    url = f"{AQICN_FEED}/geo:{settings.latitude};{settings.longitude}/"
    payload = get_json(source, url, {"token": require_api_key("AQICN_API_KEY")}, settings)
    if payload.get("status") != "ok":
        error = payload.get("data")
        if isinstance(error, str) and ("invalid key" in error.lower() or "invalid token" in error.lower()):
            raise IngestionError(f"{source}: token rejected", status=401)
        raise IngestionError(f"{source}: provider rejected request or no station available")
    data = object_field(payload, "data", required=True)
    station = data.get("idx")
    time = object_field(data, "time", required=True)
    valid_at = timestamp(time.get("iso") or f"{time.get('s', '')}{time.get('tz', '')}")
    return reading(
        settings, valid_at, datetime.now(UTC), source, DataKind.STATION_OBSERVATION,
        live=True, aqi=data.get("aqi"), aqi_scale=AQIScale.US_AQI_WAQI,
        station_id=str(station) if type(station) is int else None,
        station_distance_km=_distance_from_target(object_field(data, "city").get("geo"), settings),
        flags=("transient_only", "nearest_station") + (("missing:station_id",) if type(station) is not int else ()),
    )
