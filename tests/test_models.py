"""Verify versioned model comparison, causal serving and SDK label retrieval."""
import json
from pathlib import Path
from shutil import copyfile
from unittest.mock import Mock

import joblib
import numpy as np
import pandas as pd
import pytest

from src.features.targets import LABEL_FIELDS
from src.models.sarimax_model import SeasonalAR, TERMS
from src.storage.feature_store import HopsworksTables, LocalTables
from src.storage.forecast_ledger import FORECAST_METRICS, complete_issue, store_forecasts
from src.storage.model_registry import ARTIFACT_FILES, HopsworksRegistry


def test_hopsworks_training_retrieves_labels_with_primary_keys():
    sdk = Mock()
    view = sdk.get_feature_view.return_value
    features = pd.DataFrame({"city_id": ["test"], "lead_hours": [1]})
    labels = pd.DataFrame({"target_temperature_c": [22.0]})
    view.training_data.return_value = features, labels
    frame, handle = HopsworksTables(sdk).read_training("calendar_reference")
    sdk.get_feature_view.assert_called_once_with("agentweather_calendar_reference_view", version=1)
    assert handle is view and view.training_data.call_args.kwargs["primary_key"]
    assert frame.target_temperature_c.tolist() == [22.0]
    view.training_data.return_value = features, labels.set_axis([1])
    with pytest.raises(ValueError, match="aligned"):
        HopsworksTables(sdk).read_training("calendar_reference")


def test_sarimax_short_history_has_stable_daily_regression():
    hours = np.arange(240)
    t = hours / 24 * 2 * np.pi
    x = pd.DataFrame(dict(zip(TERMS, [np.sin(t), np.cos(t), np.sin(t / 365), np.cos(t / 365)])))
    y = np.repeat((22 + 6 * np.sin(t))[:, None], len(LABEL_FIELDS), axis=1)
    model = SeasonalAR(0, annual=False).fit(x, y)
    np.testing.assert_allclose(model.predict(x), y, atol=1e-5)


def test_forecast_grid_retry_cannot_replace_existing_forecast(tmp_path):
    origin = pd.Timestamp("2026-12-05T02:00:00Z")
    frame = pd.DataFrame([
        {"city_id": "test", "issue_time": origin, "target_time": origin + pd.Timedelta(hours=i),
         "lead_hours": i, "metric": metric, "value": 1.0}
        for metric in FORECAST_METRICS for i in range(1, 25)
    ])
    broken = frame.copy()
    broken.loc[0, "target_time"] += pd.Timedelta(hours=1)
    assert not complete_issue(broken)
    table = LocalTables(tmp_path)
    written = store_forecasts(table, frame)
    table.upsert("forecasts", written.iloc[:1].assign(reference_value=2.0, evaluation_status="modeled_reference"), ["forecast_id"])
    replay = store_forecasts(table, frame.assign(value=99.0))
    assert replay.value.eq(1).all()
    assert replay.reference_value.count() == 1


def test_registry_upload_is_idempotent_and_download_has_all_files(tmp_path):
    version = "test2026"
    source = tmp_path / "source" / version
    source.mkdir(parents=True)
    (source / "manifest.json").write_text(json.dumps({"version": version, "targets": LABEL_FIELDS}), encoding="utf-8")
    joblib.dump({"models": {}}, source / "models.joblib")
    (source / "lstm.keras").write_bytes(b"fixture")
    (source / "metrics.parquet").write_bytes(b"fixture")
    sdk = Mock()
    entity = sdk.python.create_model.return_value
    entity.save.return_value.version = 1
    entity.version = 1
    sdk.get_model.side_effect = [None, entity, entity]
    registry = HopsworksRegistry(source.parent, sdk)
    assert registry.publish(version) == registry.publish(version) == 1
    entity.save.assert_called_once()

    def download(*, local_path):
        for name in ARTIFACT_FILES:
            copyfile(source / name, Path(local_path) / name)
        return local_path

    entity.download.side_effect = download
    manifest, _, cached = HopsworksRegistry(tmp_path / "cache", sdk).bundle(version)
    assert manifest["version"] == version
    assert all((cached / name).is_file() for name in ARTIFACT_FILES)
