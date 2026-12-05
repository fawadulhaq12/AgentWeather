"""OpenWeather current weather and gridded air-pollution adapters."""
from datetime import UTC, datetime

from config.settings import OPENWEATHER_AIR, OPENWEATHER_CURRENT, Settings, require_api_key
from src.ingestion.http import IngestionError, get_json
from src.ingestion.schema import AQIScale, DataKind, Reading, number, object_field, reading, timestamp

POLLUTANTS = {
    "pm2_5": "pm25_ug_m3", "pm10": "pm10_ug_m3", "co": "co_ug_m3",
    "no2": "no2_ug_m3", "so2": "so2_ug_m3", "o3": "o3_ug_m3",
}


def _fetch(source: str, url: str, settings: Settings, **params: str) -> dict:
    data = get_json(source, url, {
        "lat": settings.latitude, "lon": settings.longitude,
        "appid": require_api_key("OPENWEATHER_API_KEY"), **params,
    }, settings)
    if "cod" in data and data["cod"] not in (200, "200"):
        raise IngestionError(f"{source}: provider rejected request")
    return data


def fetch_current_weather(settings: Settings) -> Reading:
    """Fetch the provider's current estimate, in Celsius and hourly rain mm."""
    source = "openweather_current"
    data = _fetch(source, OPENWEATHER_CURRENT, settings, units="metric")
    main = object_field(data, "main", required=True)
    wind = object_field(data, "wind")
    speed = number(wind.get("speed"))
    return reading(
        settings, timestamp(data.get("dt")), datetime.now(UTC), source,
        DataKind.PROVIDER_CURRENT, live=True, temperature_c=main.get("temp"),
        humidity_pct=main.get("humidity"), pressure_hpa=main.get("pressure"),
        precipitation_mm=object_field(data, "rain").get("1h"),
        wind_speed_kmh=speed * 3.6 if speed is not None else wind.get("speed"),
        wind_direction_deg=wind.get("deg"),
    )


def fetch_current_air(settings: Settings) -> Reading:
    """Fetch OpenWeather air concentrations and its distinct 1–5 index."""
    source = "openweather_air"
    data = _fetch(source, OPENWEATHER_AIR, settings)
    entries = data.get("list")
    if not isinstance(entries, list) or len(entries) != 1 or not isinstance(entries[0], dict):
        raise IngestionError(f"{source}: expected one current air reading")
    entry = entries[0]
    pollutants = object_field(entry, "components")
    aqi = number(object_field(entry, "main").get("aqi"))
    invalid_aqi = aqi is not None and aqi not in (1, 2, 3, 4, 5)
    return reading(
        settings, timestamp(entry.get("dt")), datetime.now(UTC), source,
        DataKind.MODELED_ESTIMATE, live=True, aqi=None if invalid_aqi else aqi,
        aqi_scale=AQIScale.OPENWEATHER_1_TO_5,
        flags=("invalid_openweather_aqi",) if invalid_aqi else (),
        **{field: pollutants.get(key) for key, field in POLLUTANTS.items()},
    )
