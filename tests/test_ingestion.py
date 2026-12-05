"""Provider contract tests using in-memory payloads and mocked HTTP only."""
import logging
from datetime import UTC, date, datetime, timedelta
from unittest.mock import Mock

import pytest
import requests

from config.settings import ConfigurationError, get_settings
from src.ingestion import aqicn, diagnostics, historical_data, http, openmeteo, openweather
from src.ingestion.schema import AQIScale, DataKind, require_aqi_scale, timestamp


@pytest.fixture
def settings(monkeypatch):
    for name in (
        "CITY", "CITY_ID", "LATITUDE", "LONGITUDE", "TIMEZONE", "HTTP_TIMEOUT_SECONDS",
        "HTTP_MAX_ATTEMPTS", "HTTP_BACKOFF_SECONDS", "HTTP_MAX_RETRY_DELAY",
        "STALE_AFTER_MINUTES", "HISTORY_DAYS", "HISTORY_LAG_DAYS", "DATA_DIR", "ARTIFACT_DIR",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("OPENWEATHER_API_KEY", "mock-openweather-key")
    monkeypatch.setenv("AQICN_API_KEY", "mock-aqicn-token")
    return get_settings()


def response(body=None, status=200, *, retry_after=None):
    mocked = Mock(status_code=status)
    mocked.headers = {} if retry_after is None else {"Retry-After": retry_after}
    mocked.json.return_value = body
    return mocked


def test_openweather_weather_units_and_missing(monkeypatch, settings):
    payload = {
        "cod": 200, "dt": 1700000000,
        "main": {"temp": 20, "humidity": 85, "pressure": 1000},
        "wind": {"speed": 5, "deg": 360},
    }
    fetch = Mock(return_value=response(payload))
    monkeypatch.setattr(requests, "get", fetch)
    row = openweather.fetch_current_weather(settings)
    assert row.observation_time == datetime.fromtimestamp(payload["dt"], UTC)
    assert row.ingested_at.tzinfo is UTC
    assert row.kind == DataKind.PROVIDER_CURRENT
    assert (row.temperature_c, row.wind_speed_kmh, row.wind_direction_deg) == (20, 18, 0)
    assert row.precipitation_mm is None
    assert {"missing:precipitation_mm", "stale"}.issubset(row.quality_flags)
    assert fetch.call_args.kwargs["params"]["units"] == "metric"
    assert fetch.call_args.kwargs["timeout"] == 10
    assert fetch.call_args.kwargs["allow_redirects"] is False


def test_air_pollutant_units_and_scale(monkeypatch, settings):
    payload = {"list": [{"dt": 1700000000, "main": {"aqi": 4}, "components": {
        "pm2_5": 32, "pm10": 50, "co": 290, "no2": 13, "so2": 5, "o3": 18,
    }}]}
    monkeypatch.setattr(requests, "get", Mock(return_value=response(payload)))
    row = openweather.fetch_current_air(settings)
    assert row.kind == DataKind.MODELED_ESTIMATE
    assert (row.pm25_ug_m3, row.pm10_ug_m3, row.co_ug_m3) == (32, 50, 290)
    assert (row.no2_ug_m3, row.so2_ug_m3, row.o3_ug_m3) == (13, 5, 18)
    assert row.aqi == 4
    require_aqi_scale([row], AQIScale.OPENWEATHER_1_TO_5)
    with pytest.raises(http.IngestionError, match="Incompatible AQI"):
        require_aqi_scale([row], AQIScale.US_AQI)


@pytest.mark.parametrize("stamp", [
    {"iso": "2024-01-01T05:00:00+05:00"},
    {"s": "2024-01-01 05:00:00", "tz": "+05:00"},
])
def test_aqicn_station_is_transient_and_subindices_are_not_concentrations(monkeypatch, settings, stamp):
    payload = {"status": "ok", "data": {
        "idx": 123, "time": stamp, "aqi": 105, "iaqi": {"pm25": {"v": 105}},
        "city": {"geo": [settings.latitude, settings.longitude]},
    }}
    monkeypatch.setattr(requests, "get", Mock(return_value=response(payload)))
    row = aqicn.fetch_station_air(settings)
    assert row.observation_time == datetime(2024, 1, 1, tzinfo=UTC)
    assert row.station_id == "123"
    assert row.station_distance_km == 0
    assert row.kind == DataKind.STATION_OBSERVATION and row.ephemeral
    assert row.aqi_scale == AQIScale.US_AQI_WAQI and row.aqi == 105
    assert row.pm25_ug_m3 is None
    assert "stale" in row.quality_flags
    with pytest.raises(http.IngestionError, match="Incompatible"):
        require_aqi_scale([row], AQIScale.US_AQI)


@pytest.mark.parametrize("adapter,key", [
    (openweather.fetch_current_weather, "OPENWEATHER_API_KEY"),
    (aqicn.fetch_station_air, "AQICN_API_KEY"),
])
def test_missing_credentials_fail_before_network(monkeypatch, settings, adapter, key):
    monkeypatch.setenv(key, " ")
    fetch = Mock()
    monkeypatch.setattr(requests, "get", fetch)
    with pytest.raises(ConfigurationError, match=key):
        adapter(settings)
    fetch.assert_not_called()


@pytest.mark.parametrize("status", [401, 403, 302])
def test_permanent_http_failure_does_not_retry(monkeypatch, settings, status, caplog):
    fetch = Mock(return_value=response({"message": "mock-openweather-key"}, status))
    monkeypatch.setattr(requests, "get", fetch)
    with pytest.raises(http.IngestionError, match=f"HTTP {status}") as exc:
        openweather.fetch_current_weather(settings)
    assert fetch.call_count == 1
    assert "mock-openweather-key" not in caplog.text + str(exc.value)


def test_invalid_json_is_sanitized(monkeypatch, settings):
    invalid = response()
    invalid.json.side_effect = ValueError("mock-openweather-key")
    monkeypatch.setattr(requests, "get", Mock(return_value=invalid))
    with pytest.raises(http.IngestionError, match="invalid JSON") as exc:
        openweather.fetch_current_weather(settings)
    assert exc.value.__suppress_context__
    assert "mock-openweather-key" not in str(exc.value)


def test_retries_backoff_then_success(monkeypatch, settings, caplog):
    fetch = Mock(side_effect=[
        requests.Timeout("mock-openweather-key"), response(status=500),
        response({"dt": 1700000000, "main": {"temp": 10}}),
    ])
    sleep = Mock()
    monkeypatch.setattr(requests, "get", fetch)
    monkeypatch.setattr(http.time, "sleep", sleep)
    with caplog.at_level(logging.INFO):
        assert openweather.fetch_current_weather(settings).temperature_c == 10
    assert fetch.call_count == 3
    assert [call.args for call in sleep.call_args_list] == [(1,), (2.0,)]
    assert "mock-openweather-key" not in caplog.text
    assert caplog.records[0].provider == "openweather_current"


@pytest.mark.parametrize("status, retry_after, delays", [
    (429, "4", [4, 4]), (503, None, [1, 2]), (429, "120", []),
])
def test_retry_limit_and_retry_after(monkeypatch, settings, status, retry_after, delays):
    fetch = Mock(return_value=response(status=status, retry_after=retry_after))
    sleep = Mock()
    monkeypatch.setattr(requests, "get", fetch)
    monkeypatch.setattr(http.time, "sleep", sleep)
    with pytest.raises(http.IngestionError, match=f"HTTP {status}"):
        openweather.fetch_current_weather(settings)
    assert fetch.call_count == len(delays) + 1
    assert [call.args[0] for call in sleep.call_args_list] == delays


def test_aqicn_api_error_payload_is_sanitized(monkeypatch, settings):
    monkeypatch.setattr(requests, "get", Mock(return_value=response({
        "status": "error", "data": "mock-aqicn-token",
    })))
    with pytest.raises(http.IngestionError, match="provider rejected") as exc:
        aqicn.fetch_station_air(settings)
    assert "mock-aqicn-token" not in str(exc.value)


@pytest.mark.parametrize("value", ["not-a-time", "2024-01-01", "2024-01-01T05:00", True, 1e40])
def test_invalid_timestamps(value):
    with pytest.raises(http.IngestionError, match="Invalid provider timestamp"):
        timestamp(value)


@pytest.mark.parametrize("adapter, kind, unit, metric", [
    (openmeteo.fetch_weather_forecast, DataKind.PROVIDER_FORECAST, "°C", "temperature_2m"),
    (openmeteo.fetch_air_forecast, DataKind.PROVIDER_FORECAST, "USAQI", "us_aqi"),
])
def test_openmeteo_forecast_includes_hour_24(monkeypatch, settings, adapter, kind, unit, metric):
    def respond(url, **kwargs):
        start = datetime.fromisoformat(kwargs["params"]["start_hour"])
        end = datetime.fromisoformat(kwargs["params"]["end_hour"])
        assert end - start == timedelta(hours=23)
        assert kwargs["params"]["timezone"] == "GMT"
        times = [(start + timedelta(hours=i)).isoformat() for i in range(24)]
        return response({
            "utc_offset_seconds": 0, "hourly_units": {metric: unit},
            "hourly": {"time": times, metric: [21] * 23 + [None]},
        })

    monkeypatch.setattr(requests, "get", respond)
    rows = adapter(settings)
    assert len(rows) == 24 and rows[0].kind == kind
    assert rows[-1].observation_time - rows[0].observation_time == timedelta(hours=23)
    field = "aqi" if metric == "us_aqi" else "temperature_c"
    assert getattr(rows[0], field) == 21
    assert getattr(rows[-1], field) is None
    assert f"missing:{field}" in rows[-1].quality_flags


@pytest.mark.parametrize("payload, message", [
    ({"utc_offset_seconds": 3600}, "expected UTC"),
    ({"utc_offset_seconds": 0, "hourly": {"time": ["broken"]}}, "Invalid provider timestamp"),
    ({"utc_offset_seconds": 0, "hourly": {"time": ["2024-01-01T00:00"], "temperature_2m": []}}, "series length"),
    ({"utc_offset_seconds": 0, "hourly": {"time": ["2024-01-01T00:00"], "temperature_2m": [1]},
      "hourly_units": {"temperature_2m": "°F"}}, "unexpected units"),
])
def test_openmeteo_rejects_malformed_payload(monkeypatch, settings, payload, message):
    monkeypatch.setattr(requests, "get", Mock(return_value=response(payload)))
    with pytest.raises(http.IngestionError, match=message):
        openmeteo.fetch_weather_history(settings, date(2024, 1, 1), date(2024, 1, 1))


def test_openmeteo_archive_never_marked_as_observed(monkeypatch, settings):
    monkeypatch.setattr(requests, "get", Mock(return_value=response({
        "utc_offset_seconds": 0, "hourly": {"time": ["2024-01-01T00:00"], "pm2_5": [17.4]},
        "hourly_units": {"pm2_5": "µg/m³"},
    })))
    day = date(2024, 1, 1)
    row = openmeteo.fetch_air_history(settings, day, day)[0]
    assert row.kind == DataKind.ARCHIVED_FORECAST
    assert row.pm25_ug_m3 == 17.4 and row.aqi is None
    assert "stale" not in row.quality_flags


def test_backfill_chunks_and_limits_cams_start(monkeypatch, settings):
    weather = Mock(return_value=[])
    air = Mock(return_value=[])
    monkeypatch.setattr(historical_data, "fetch_weather_history", weather)
    monkeypatch.setattr(historical_data, "fetch_air_history", air)
    batches = list(historical_data.iter_history(
        settings, start=date(2022, 7, 1), end=date(2022, 9, 1),
    ))
    assert [batch.end for batch in batches] == [
        date(2022, 7, 31), date(2022, 8, 31), date(2022, 9, 1),
    ]
    assert weather.call_count == 3 and air.call_count == 2
    assert air.call_args_list[0].args[1:] == (date(2022, 8, 1), date(2022, 8, 31))


def test_backfill_guards_publication_lag(settings):
    with pytest.raises(http.IngestionError, match="publication lag"):
        list(historical_data.iter_history(settings, end=datetime.now(UTC).date()))


def test_credential_status_does_not_print_values(monkeypatch, settings, capsys):
    monkeypatch.delenv("HOPSWORKS_API_KEY", raising=False)
    assert diagnostics.main(["status"]) == 0
    output = capsys.readouterr().out
    assert "AQICN_API_KEY: configured" in output
    assert "HOPSWORKS_API_KEY: missing" in output
    assert "mock-" not in output
