"""Exercise durable two-issue drift decisions and dispatch retries."""
from unittest.mock import Mock

import pandas as pd
import numpy as np

from src.agents.drift_agent import detect
from src.monitoring.model_drift import score
from src.monitoring.data_drift import compare
from src.storage.feature_store import LocalTables, events, record


def test_model_drift_uses_matching_version_and_persists_retryable_request(tmp_path):
    tables = LocalTables(tmp_path / "ledger")
    clock = pd.Timestamp("2026-12-05T02:00:00Z")
    artifact = tmp_path / "artifact"
    artifact.mkdir()
    pd.DataFrame([{"lead": 1, "split": "validation", "model": "random_forest",
                   "metric": "temperature_c", "mae": 0.0, "angular_mae": None}]).to_parquet(artifact / "metrics.parquet")
    registry = Mock()
    registry.bundle.return_value = None, None, artifact
    forecast = pd.DataFrame([
        {"forecast_id": str(i), "evaluation_status": "modeled_reference", "metric": "temperature_c",
         "model_version": "version1", "model_family": "random_forest",
         "target_time": clock - pd.Timedelta(hours=i + 1), "value": 30.0,
         "reference_matched_at": clock - pd.Timedelta(minutes=1),
         "reference_value": 20.0, "lead_hours": 1} for i in range(24)
    ])
    tables.upsert("forecasts", forecast, ["forecast_id"])
    state = {"store": tables, "registry": registry, "issue_time": clock}
    assert detect(state)["retraining_id"] is None
    assert score([0.0] * 24, [0.0] * 24) == 0
    state["issue_time"] = clock + pd.Timedelta(hours=1)
    issued = detect(state)["retraining_id"]
    assert issued and detect(state)["retraining_id"] == issued
    assert len(events(tables, "retraining")) == 1
    latest = [item for item in events(tables, "drift_events") if item["type"] == "model"][-1]
    assert latest["model_version"] == "version1" and latest["detected"]
    state["issue_time"] = clock + pd.Timedelta(hours=48)
    assert detect(state)["retraining_id"] == issued
    state["issue_time"] += pd.Timedelta(hours=1)
    assert detect(state)["retraining_id"] is None
    record(tables, "training_runs", "complete", state["issue_time"], {"request": issued})
    assert detect(state)["retraining_id"] is None
    for hours in (50, 51, 60, 61):
        state["issue_time"] = clock + pd.Timedelta(hours=hours)
        assert detect(state)["retraining_id"] is None
    assert len(events(tables, "retraining")) == 1


def test_simulated_gradual_and_sudden_drift_cross_the_fixed_threshold():
    reference = np.linspace(0, 1, 100)
    shifts = [0.1, 0.2, 0.4, 2.0]
    scores = [compare(reference, reference + offset) for offset in shifts]
    assert scores == sorted(scores)
    assert [score > 0.35 for score in scores] == [False, False, True, True]


def test_drift_ignores_late_and_unstamped_reference_matches(tmp_path):
    tables = LocalTables(tmp_path)
    clock = pd.Timestamp("2026-12-05T02:00:00Z")
    forecasts = pd.DataFrame({
        "forecast_id": ["future", "legacy"], "evaluation_status": "modeled_reference",
        "reference_matched_at": [clock + pd.Timedelta(hours=1), pd.NaT],
    })
    tables.upsert("forecasts", forecasts, ["forecast_id"])
    registry = Mock()
    assert detect({"store": tables, "registry": registry, "issue_time": clock})["retraining_id"] is None
    registry.bundle.assert_not_called()
    [model] = [event for event in events(tables, "drift_events") if event["type"] == "model"]
    assert model["status"] == "insufficient"
