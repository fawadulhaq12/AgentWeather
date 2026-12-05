"""Causal feature and storage contracts using synthetic in-memory test inputs only."""
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from unittest.mock import Mock

import numpy as np
import pandas as pd
import pytest

from config.settings import get_settings
from pipelines import feature_pipeline as pipeline
from src.features.engineering import FEATURE_NAMES, INPUTS, KEYS, engineer_features, validate_feature_schema
from src.ingestion.schema import DataKind, Reading
from src.ingestion import openmeteo
from src.storage.feature_batches import LocalFeatureBatchStore

START = pd.Timestamp("2024-01-01T00:00:00Z")


@pytest.fixture
def settings(tmp_path):
    return replace(get_settings(), data_dir=tmp_path, city_id="feature-test")


def forecast(settings, lead, value, *, source=pipeline.WEATHER_SOURCE, captured=None, **fields):
    valid = START + pd.Timedelta(hours=lead)
    capture = valid - pd.Timedelta(minutes=30) if captured is None else captured
    return {
        "city_id": settings.city_id, "kind": "provider_forecast", "source": source, "aqi_scale": None,
        "observation_time": valid, "ingested_at": capture, "available_at": capture, "issued_at": None,
        "quality_flags": (), "temperature_c": value, **fields,
    }


def build(settings, rows, hours):
    return pipeline.build_features(pd.DataFrame(rows), settings, START, START + pd.Timedelta(hours=hours - 1))


def test_calendar_lags_rolling_and_changes(settings):
    rows = [forecast(settings, h, 15 + h % 10, humidity_pct=40, pressure_hpa=950 + h % 3,
                     rain_mm=0, wind_direction_deg=270) for h in range(169)]
    features = build(settings, rows, 169).features
    assert len(features) == 169
    assert features.loc[0, "hour"] == 5 and features.loc[0, "season_djf"] == 1
    assert features.loc[0, "hour_sin"] == pytest.approx(np.sin(2 * np.pi * 5 / 24))
    assert features.loc[168, "temperature_c__lag_168h"] == 15
    assert features.loc[24, "temperature_c__lag_24h"] == 15
    assert features.loc[2, "temperature_c__mean_3h"] == 16
    assert features.loc[2, "temperature_c__std_3h"] == pytest.approx(np.std([15, 16, 17]))
    assert features.loc[2, "temperature_c__min_3h"] == 15
    assert features.loc[2, "temperature_c__max_3h"] == 17
    assert features.loc[2, "temperature_c__change_1h"] == 1
    assert features.loc[2, "wind_direction_sin"] == pytest.approx(-1)
    assert features.loc[2, "wind_direction_cos"] == pytest.approx(0)
    assert features.loc[2, "rain_occurrence"] == 0
    assert pd.isna(features.loc[1, "temperature_c__mean_3h"])


def test_reference_cannot_supply_inputs_and_schemas_match(settings, tmp_path):
    snapshot = forecast(settings, 0, 17)
    era5 = dict(snapshot, source="openmeteo_era5", kind="reanalysis", temperature_c=99)
    historic = build(settings, [era5], 2).features
    serving = build(settings, [snapshot], 2).features
    assert tuple(serving.columns) == (*KEYS, *FEATURE_NAMES)
    assert historic.dtypes.equals(serving.dtypes)
    assert historic["temperature_c"].isna().all()
    assert serving.loc[0, "temperature_c"] == 17
    store = LocalFeatureBatchStore(tmp_path / "processed")
    store.write_features(serving)
    store.write_features(serving)
    pd.testing.assert_frame_equal(store.read_features(), serving)
    with pytest.raises(ValueError, match="columns"):
        validate_feature_schema(serving.drop(columns="hour"))
    with pytest.raises(ValueError, match="unique"):
        validate_feature_schema(pd.concat([serving, serving]))


def test_late_revision_future_valid_hour_and_rain_are_not_borrowed(settings):
    rows = [
        forecast(settings, 0, 19, rain_mm=0.25),
        forecast(settings, 0, 55, captured=START + pd.Timedelta(minutes=1)),
        forecast(settings, 4, 43, rain_mm=0),
    ]
    value = build(settings, rows, 5).features
    assert value.loc[0, "temperature_c"] == 19
    assert value.loc[0, "rain_occurrence"] == 1
    assert value.loc[1, "temperature_c__imputed"] == 1
    assert value.loc[1, "temperature_c__missing"] == 1
    assert pd.isna(value.loc[1, "rain_occurrence"])
    assert pd.isna(value.loc[3, "temperature_c"])
    assert pd.isna(value.loc[4, "temperature_c__mean_3h"])
    assert value.loc[4, "rain_occurrence"] == 0


def test_latest_known_eligible_vintage_and_incompatible_aqi(settings):
    records = [
        forecast(settings, 0, 19, captured=START - pd.Timedelta(hours=3)),
        forecast(settings, 0, 22, captured=START - pd.Timedelta(hours=1)),
        forecast(settings, 0, 40, captured=START, issued_at=START + pd.Timedelta(hours=1)),
        forecast(settings, 0, None, source=pipeline.AIR_SOURCE, aqi_scale="openweather_1_to_5", aqi=5),
        forecast(settings, 0, None, source=pipeline.AIR_SOURCE, aqi_scale="us_aqi", aqi=102),
    ]
    features = build(settings, records, 1).features
    assert features.loc[0, "temperature_c"] == 22
    assert features.loc[0, "aqi_us_modeled"] == 102


def test_engineer_rejects_unavailable_and_irregular_rows(settings):
    batch = build(settings, [forecast(settings, 0, 20), forecast(settings, 2, 22)], 3)
    corrupted = batch.point_in_time.copy()
    corrupted.loc[0, "temperature_c__available_at"] = START + pd.Timedelta(hours=1)
    with pytest.raises(ValueError, match="unavailable"):
        engineer_features(corrupted, timezone=settings.timezone)
    corrupted = batch.point_in_time.copy()
    corrupted.loc[0, "temperature_c__issued_at"] = START + pd.Timedelta(hours=1)
    with pytest.raises(ValueError, match="unavailable"):
        engineer_features(corrupted, timezone=settings.timezone)
    with pytest.raises(ValueError, match="regular hourly"):
        engineer_features(batch.point_in_time.drop(index=1), timezone=settings.timezone)
    with pytest.raises(ValueError, match="point-in-time"):
        engineer_features(batch.point_in_time.assign(dataset_role="retrospective_reference"),
                          timezone=settings.timezone)


def test_snapshot_storage_is_idempotent(settings, monkeypatch):
    now = datetime.now(UTC)
    def response(source):
        return [Reading(settings.city_id, now, now, source, DataKind.PROVIDER_FORECAST, 0, ())]
    weather = Mock(return_value=response(pipeline.WEATHER_SOURCE))
    air = Mock(return_value=response(pipeline.AIR_SOURCE))
    monkeypatch.setattr(pipeline, "fetch_weather_forecast", weather)
    monkeypatch.setattr(pipeline, "fetch_air_forecast", air)
    first = pipeline.capture_forecasts(settings)
    assert pipeline.capture_forecasts(settings) == first
    assert all(path.is_file() for path in first)
    weather.assert_called_once()
    air.assert_called_once()


def test_capture_crossing_hour_uses_actual_retrieval_slot(settings, monkeypatch):
    started = datetime(2026, 12, 5, 10, 59, 59, tzinfo=UTC)
    captured = started + timedelta(seconds=2)
    monkeypatch.setattr(pipeline, "datetime", Mock(now=Mock(return_value=started)))
    reading = Reading(settings.city_id, captured, captured, pipeline.WEATHER_SOURCE,
                      DataKind.PROVIDER_FORECAST, 0, ())
    monkeypatch.setattr(pipeline, "fetch_weather_forecast", Mock(return_value=[reading]))
    first, = pipeline.capture_forecasts(settings, sources=(pipeline.WEATHER_SOURCE,))
    assert first.stem == "20261205T11Z"
    assert list(first.parent.glob("*.parquet")) == [first]


def test_forecast_liquid_rain_uses_both_components(settings, monkeypatch):
    payload = {
        "utc_offset_seconds": 0,
        "hourly_units": {"rain": "mm", "showers": "mm", "precipitation": "mm"},
        "hourly": {
            "time": ["2024-01-01T00:00", "2024-01-01T01:00"],
            "rain": [0.5, 0.0], "showers": [0.25, None], "precipitation": [1.25, 0.0],
        },
    }
    monkeypatch.setattr(openmeteo, "get_json", Mock(return_value=payload))
    rows = openmeteo._hourly(settings, pipeline.WEATHER_SOURCE, "test-url",
                            openmeteo.FORECAST_FIELDS, DataKind.PROVIDER_FORECAST)
    assert rows[0].rain_mm == 0.75
    assert rows[0].precipitation_mm == 1.25
    assert rows[1].rain_mm is None
