"""Deterministic tests of local inference, evaluation and storage adapters."""
from dataclasses import asdict, replace
from pathlib import Path
from unittest.mock import Mock

import numpy as np
import pandas as pd
import pytest
import yaml

from config.settings import get_settings
from pipelines.cloud_pipeline import publish_operational_features, store_raw
from pipelines.feature_pipeline import WEATHER_SOURCE
from pipelines.training_pipeline import calendar_folds
from src.agents.alert_agent import screen
from src.agents.graph import build_graph
from src.features.targets import LABEL_FIELDS
from src.features.training_data import CALENDAR_INPUTS
from src.ingestion.schema import DataKind, Reading
from src.models.evaluation import angular_error, metrics
from src.models.model_selection import choose_models
from src.monitoring.data_drift import compare
from src.monitoring.model_drift import score
from src.storage.feature_store import HopsworksTables, LocalTables, events, record
from src.storage.forecast_ledger import match_reference

NOW = pd.Timestamp("2026-12-05T02:00:00Z")


def test_evaluation_and_strict_promotion():
    actual = np.ones((24, len(LABEL_FIELDS)))
    worse = actual + 1
    better = actual.copy()
    names, scores = choose_models(actual, {"seasonal_naive": worse, "random_forest": better})
    assert names["temperature_c"] == "random_forest"
    assert scores["temperature_c"]["random_forest"] == 0
    bound = metrics(np.array([1, 1, 1]), np.array([1, 2, np.nan]))
    assert bound["unavailable"] == 1 and bound["r2"] is None
    def v(a):
        return [[np.sin(np.deg2rad(a)), np.cos(np.deg2rad(a))]]
    assert angular_error(np.array(v(359)), np.array(v(1))) == pytest.approx(2)


def test_storage_upsert_and_sdk_contract(tmp_path):
    local = LocalTables(tmp_path)
    initial = pd.DataFrame({"key": [1], "value": [2]})
    local.upsert("items", initial, ["key"])
    local.upsert("items", initial.assign(value=3), ["key"])
    assert local.read("items").value.tolist() == [3]
    with pytest.raises(ValueError, match="Duplicate"):
        local.upsert("items", pd.concat([initial, initial]), ["key"])
    sdk = Mock()
    HopsworksTables(sdk).upsert("items", initial, ["key"])
    assert sdk.get_or_create_feature_group.call_args.kwargs["primary_key"] == ["key"]
    sdk.get_or_create_feature_group.return_value.insert.assert_called_once()


def test_screen_all_six_metric_categories():
    config = yaml.safe_load(Path("config/alert_thresholds.yaml").read_text())
    examples = {"aqi_us_modeled": 155, "temperature_c": 45, "precipitation_mm": 12,
                "humidity_pct": 98, "uv_index": 8, "wind_speed_kmh": 47}
    frame = pd.DataFrame([{"city_id": "islamabad", "target_time": NOW, "metric": metric, "value": value}
                          for metric, value in examples.items()])
    result = screen(frame, config)
    assert len({row["category"] for row in result}) == 6
    assert all(len(row["advisories"]) == 3 for row in result)


def test_graph_persistence_and_exact_reference_match(tmp_path, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    store = LocalTables(tmp_path)
    settings = replace(get_settings(), city_id="test")
    pointers = {name: {"version": "test", "family": "seasonal_naive"} for name in LABEL_FIELDS}
    record(store, "active_models", "test", NOW, {"active": pointers})
    registry = Mock()
    vector = np.ones((24, len(LABEL_FIELDS)))
    vector[:, LABEL_FIELDS.index("aqi_us_modeled")] = 110
    registry.predict.return_value = vector
    args = {"store": store, "registry": registry, "settings": settings, "issue_time": NOW, "run_id": "test"}
    state = build_graph().invoke(args)
    assert len(state["forecasts"]) == 216
    assert {event["agent"] for event in events(store, "agent_decisions")} == {"forecast", "alerts", "report", "drift"}
    assert events(store, "llm_calls")[0]["fallback"] is True
    assert state["alerts"] and "24-hour" in state["report"]
    again = build_graph().invoke(args)
    assert not again["new_alerts"] and len(store.read("forecasts")) == 216
    reference = pd.DataFrame([{"city_id": "test", "valid_hour": NOW + pd.Timedelta(hours=1),
                              **dict.fromkeys(("aqi_us_modeled", "temperature_c", "precipitation_mm", "rain_mm",
                                              "humidity_pct", "uv_index", "wind_speed_kmh", "wind_direction_deg"), 1.0)}])
    assert match_reference(store, reference, NOW) == 0
    assert match_reference(store, reference, NOW + pd.Timedelta(hours=2)) == 9
    assert match_reference(store, reference, NOW + pd.Timedelta(hours=2)) == 0


def test_drift_threshold_inputs_require_enough_samples():
    assert compare([1]*29, [100]*29) is None
    assert compare([1]*30, [100]*30) == 1.0
    assert score([2]*23, [1]*23) is None
    assert score([2]*24, [1]*24) == 2


def test_operational_features_store_permitted_as_of_captures(tmp_path):
    settings = replace(get_settings(), city_id="test")
    tables = LocalTables(tmp_path)
    first = Reading("test", NOW, NOW - pd.Timedelta(minutes=2), WEATHER_SOURCE,
                    DataKind.PROVIDER_FORECAST, -120, (), temperature_c=18,
                    available_at=NOW - pd.Timedelta(minutes=2))
    too_late = replace(first, ingested_at=NOW + pd.Timedelta(minutes=1),
                       available_at=NOW + pd.Timedelta(minutes=1), temperature_c=99)
    record_frame = pd.DataFrame([asdict(first), asdict(too_late)])
    store_raw(tables, WEATHER_SOURCE, record_frame)
    store_raw(tables, WEATHER_SOURCE, record_frame)
    publish_operational_features(settings, tables, NOW)
    captured = tables.read("raw_" + WEATHER_SOURCE)
    assert len(captured) == 2 and "available_at" in captured.columns
    features = tables.read("operational_features")
    assert len(features) == 1 and features.iloc[0].temperature_c == 18
    with pytest.raises(ValueError, match="Restricted"):
        store_raw(tables, WEATHER_SOURCE, record_frame.assign(source="aqicn_station"))


def test_training_grid_rejects_duplicate_wrong_lead_and_overlapping_split():
    rows = []
    for step, split in enumerate(("train", "validation", "test")):
        origin = NOW + pd.Timedelta(days=2 * step)
        rows.extend(dict(city_id="test", issue_time=origin, lead_hours=lead,
                         target_time=origin + pd.Timedelta(hours=lead), split=split)
                    for lead in range(1, 25))
    values = {name: 1.0 for name in CALENDAR_INPUTS if name != "lead_hours"}
    values.update({f"target_{metric}": 1.0 for metric in LABEL_FIELDS})
    data = pd.DataFrame(rows).assign(**values)
    folds = calendar_folds(data)
    assert all(len(fold[0]) == 24 for fold in folds.values())
    with pytest.raises(ValueError, match="exact lead"):
        calendar_folds(pd.concat([data.iloc[:-1], data.iloc[[-2]]]))
    invalid = data.copy()
    invalid.loc[0, "target_time"] += pd.Timedelta(hours=1)
    with pytest.raises(ValueError, match="exact lead"):
        calendar_folds(invalid)
    early = data.split.eq("validation")
    overlap = data.copy()
    overlap.loc[early, ["issue_time", "target_time"]] -= pd.Timedelta(hours=24)
    with pytest.raises(ValueError, match="overlap"):
        calendar_folds(overlap)
