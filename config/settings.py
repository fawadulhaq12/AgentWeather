"""Centralized project configuration. Secrets are resolved at integration time."""
import os
from dataclasses import dataclass
from datetime import UTC
from pathlib import Path
import re
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env", override=False, interpolate=False)

FORECAST_HOURS = 24
STORAGE_TIMEZONE = UTC

OPENWEATHER_CURRENT = "https://api.openweathermap.org/data/2.5/weather"
OPENWEATHER_AIR = "https://api.openweathermap.org/data/2.5/air_pollution"
AQICN_FEED = "https://api.waqi.info/feed"
OPENMETEO_FORECAST = "https://api.open-meteo.com/v1/forecast"
OPENMETEO_ARCHIVE = "https://archive-api.open-meteo.com/v1/archive"
OPENMETEO_AIR = "https://air-quality-api.open-meteo.com/v1/air-quality"
GROQ_DEFAULT_MODEL = "openai/gpt-oss-20b"
GROQ_BASE_URL = "https://api.groq.com"


class ConfigurationError(ValueError):
    """An environment setting is missing or invalid."""


def _value(name: str, default: str) -> str:
    return os.getenv(name, default).strip()


def _number(name: str, default: str, minimum: float, maximum: float, *, whole: bool = False) -> float | int:
    try:
        val = int(_value(name, default)) if whole else float(_value(name, default))
    except ValueError:
        raise ConfigurationError(f"Invalid number for {name}") from None
    if not minimum <= val <= maximum:
        raise ConfigurationError(f"{name} must be between {minimum} and {maximum}")
    return val


def require_setting(name: str) -> str:
    """Read a required setting without including its value in error messages."""
    value = os.getenv(name, "").strip()
    if not value:
        raise ConfigurationError(f"Set {name} in the environment or local .env")
    return value


def configured(name: str) -> bool:
    """Check presence without returning a secret to the caller."""
    return bool(os.getenv(name, "").strip())


def require_api_key(name: str) -> str:
    """Reject whitespace and control characters without echoing the key."""
    value = require_setting(name)
    if not re.fullmatch(r"[!-~]+", value):
        raise ConfigurationError(f"{name} must contain a single printable token")
    return value


def hopsworks_endpoint() -> tuple[str, int]:
    """Accept a project cluster hostname and a separate HTTPS port."""
    hostname = require_setting("HOPSWORKS_HOST")
    if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?", hostname):
        raise ConfigurationError("HOPSWORKS_HOST must be a cluster hostname without a URL, port or path")
    if _value("HOPSWORKS_HOSTNAME_VERIFICATION", "true").lower() not in ("true", "1", "y", "yes"):
        raise ConfigurationError("Hopsworks hostname verification must be enabled")
    return hostname, int(_number("HOPSWORKS_PORT", "443", 1, 65535, whole=True))


def groq_model() -> str:
    model = _value("GROQ_MODEL", GROQ_DEFAULT_MODEL) or GROQ_DEFAULT_MODEL
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,127}", model):
        raise ConfigurationError("GROQ_MODEL must be a model identifier")
    return model


@dataclass(frozen=True)
class Settings:
    city: str
    city_id: str
    latitude: float
    longitude: float
    timezone: str
    forecast_hours: int
    timeout_seconds: float
    attempts: int
    backoff_seconds: float
    max_retry_delay: float
    stale_minutes: int
    history_days: int
    history_lag_days: int
    data_dir: Path
    artifact_dir: Path

    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"

    @property
    def processed_dir(self) -> Path:
        return self.data_dir / "processed"


def get_settings() -> Settings:
    """Load and validate non-secret settings from the current environment."""
    city = require_setting("CITY") if "CITY" in os.environ else "Islamabad"
    city_id = require_setting("CITY_ID") if "CITY_ID" in os.environ else "pk-islamabad"
    zone = _value("TIMEZONE", "Asia/Karachi")
    try:
        ZoneInfo(zone)
    except (KeyError, ValueError):
        raise ConfigurationError("TIMEZONE must be a valid IANA timezone") from None
    return Settings(
        city, city_id,
        _number("LATITUDE", "33.6844", -90, 90),
        _number("LONGITUDE", "73.0479", -180, 180),
        zone, FORECAST_HOURS,
        _number("HTTP_TIMEOUT_SECONDS", "10", 0.1, 120),
        _number("HTTP_MAX_ATTEMPTS", "3", 1, 8, whole=True),
        _number("HTTP_BACKOFF_SECONDS", "1", 0, 60),
        _number("HTTP_MAX_RETRY_DELAY", "30", 0, 300),
        _number("STALE_AFTER_MINUTES", "180", 1, 1440, whole=True),
        _number("HISTORY_DAYS", "365", 1, 1500, whole=True),
        _number("HISTORY_LAG_DAYS", "6", 5, 60, whole=True),
        ROOT / (_value("DATA_DIR", "data") or "data"),
        ROOT / (_value("ARTIFACT_DIR", "artifacts") or "artifacts"),
    )


# Preserve the starter configuration imports.
_defaults = get_settings()
CITY, LATITUDE, LONGITUDE, TIMEZONE = (
    _defaults.city, _defaults.latitude, _defaults.longitude, _defaults.timezone
)
