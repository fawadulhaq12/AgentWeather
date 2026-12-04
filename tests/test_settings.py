"""Configuration tests. No test reads or prints secret values from the real .env."""
from pathlib import Path

import pytest

from config.settings import ConfigurationError, ROOT, get_settings


def test_utc_project_defaults_and_paths(monkeypatch):
    for key in ("CITY", "CITY_ID", "LATITUDE", "LONGITUDE", "TIMEZONE", "HISTORY_DAYS", "HISTORY_LAG_DAYS", "DATA_DIR", "ARTIFACT_DIR"):
        monkeypatch.delenv(key, raising=False)
    config = get_settings()
    assert config.city == "Islamabad" and config.city_id == "pk-islamabad"
    assert config.timezone == "Asia/Karachi" and config.forecast_hours == 24
    assert (config.latitude, config.longitude) == (33.6844, 73.0479)
    assert (config.history_days, config.history_lag_days) == (365, 6)
    assert config.raw_dir == ROOT / "data" / "raw"
    monkeypatch.setenv("ARTIFACT_DIR", "artifacts/run")
    monkeypatch.setenv("HISTORY_DAYS", "180")
    config = get_settings()
    assert config.artifact_dir == ROOT / Path("artifacts/run")
    assert config.history_days == 180


@pytest.mark.parametrize("key,value", [
    ("LATITUDE", "nan"), ("LONGITUDE", "181"), ("HTTP_MAX_ATTEMPTS", "0"),
    ("HTTP_TIMEOUT_SECONDS", "bad-value"), ("TIMEZONE", "Not/AZone"), ("CITY", ""),
])
def test_invalid_values_are_rejected(monkeypatch, key, value):
    monkeypatch.setenv(key, value)
    with pytest.raises(ConfigurationError, match=key):
        get_settings()
