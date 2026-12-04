"""Transient WAQI station feed. Keep feed values out of persistence and logs."""
from datetime import UTC, datetime

from config.settings import AQICN_FEED, Settings, require_setting
from src.ingestion.http import IngestionError, get_json
from src.ingestion.schema import AQIScale, DataKind, Reading, object_field, reading, timestamp


def fetch_station_air(settings: Settings) -> Reading:
    """Fetch the nearby station's published AQI, retaining station identity."""
    source = "aqicn_station"
    url = f"{AQICN_FEED}/geo:{settings.latitude};{settings.longitude}/"
    payload = get_json(source, url, {"token": require_setting("AQICN_API_KEY")}, settings)
    if payload.get("status") != "ok":
        raise IngestionError(f"{source}: provider rejected request or no station available")
    data = object_field(payload, "data", required=True)
    station = data.get("idx")
    time = object_field(data, "time", required=True)
    valid_at = timestamp(time.get("iso") or f"{time.get('s', '')}{time.get('tz', '')}")
    return reading(
        settings, valid_at, datetime.now(UTC), source, DataKind.STATION_OBSERVATION,
        live=True, aqi=data.get("aqi"), aqi_scale=AQIScale.US_AQI_WAQI,
        station_id=str(station) if type(station) is int else None,
        flags=("transient_only", "nearest_station") + (("missing:station_id",) if type(station) is not int else ()),
    )
