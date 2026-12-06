"""Regression tests for bounded cloud acceptance and serving-policy safety."""
from unittest.mock import Mock

import numpy as np
import pandas as pd
import pytest

from pipelines.cloud_acceptance import LABELS, TABLE, reference_sample, restore_models, verify_sample
from src.features.targets import LABEL_FIELDS
from src.features.training_data import calendar_design
from src.storage.feature_store import LocalTables, record


def test_reference_sample_excludes_validation_and_checks_known_ahead_features():
    origins = pd.date_range("2026-02-01", periods=3, freq="D", tz="UTC")
    keys = pd.DataFrame({"city_id": "test", "issue_time": origins.repeat(24),
                         "lead_hours": list(range(1, 25)) * 3})
    keys["target_time"] = keys.issue_time + pd.to_timedelta(keys.lead_hours, unit="h")
    data = calendar_design(keys, "Asia/Karachi").assign(**dict.fromkeys(LABELS, 1.0))
    data["split"] = np.where(data.issue_time.eq(origins[2]), "validation", "train")
    sample = reference_sample(data, "test", "Asia/Karachi")
    assert len(sample) == 48 and set(sample.issue_time) == set(origins[:2])
    with pytest.raises(ValueError, match="as-issued"):
        reference_sample(data.assign(hour=23), "test", "Asia/Karachi")


def test_bounded_sample_roundtrip_checks_view_labels(tmp_path):
    local = LocalTables(tmp_path)
    store = Mock(upsert=Mock(side_effect=local.upsert), read=Mock(side_effect=local.read))
    now = pd.Timestamp("2026-02-01", tz="UTC")
    keys = pd.DataFrame({"city_id": ["test"], "issue_time": [now], "lead_hours": [1],
                         "target_time": [now + pd.Timedelta(hours=1)]})
    sample = calendar_design(keys, "Asia/Karachi").assign(
        event_ms=int(now.timestamp() * 1000), **dict.fromkeys(LABELS, 1.0))
    store.read_training = Mock()
    store.read_training.return_value = sample.copy(), None
    assert verify_sample(store, sample) == 1
    assert len(local.read(TABLE)) == 1
    store.training_view.assert_called_once_with(TABLE, LABELS)
    store.read_training.return_value = sample.assign(target_temperature_c=999.0), None
    with pytest.raises(AssertionError):
        verify_sample(store, sample)


def test_registry_mismatch_prevents_restoring_active_policy(tmp_path):
    tables = LocalTables(tmp_path)
    pointers = {field: {"version": "approved", "family": "random_forest"} for field in LABEL_FIELDS}
    timestamp = pd.Timestamp("2026-02-01", tz="UTC")
    record(tables, "active_models", "existing", timestamp, {"city_id": "test", "active": {LABEL_FIELDS[0]: {}}})
    source, downloaded = Mock(), Mock()
    with pytest.raises(ValueError, match="different active policy"):
        restore_models(tables, source, downloaded, pointers, pd.DataFrame(), "test")
    source.publish.assert_not_called()


def test_downloaded_prediction_must_match_before_cloud_policy_is_restored(tmp_path):
    tables = LocalTables(tmp_path)
    pointers = {field: {"version": "approved", "family": "random_forest"} for field in LABEL_FIELDS}
    source, downloaded = Mock(), Mock()
    source.publish.return_value = 1
    source.predict.return_value = np.ones((24, len(LABEL_FIELDS)))
    downloaded.predict.return_value = np.zeros_like(source.predict.return_value)
    with pytest.raises(AssertionError):
        restore_models(tables, source, downloaded, pointers, pd.DataFrame(), "test")
    assert tables.read("active_models").empty
    downloaded.predict.return_value = source.predict.return_value
    assert restore_models(tables, source, downloaded, pointers, pd.DataFrame(), "test") == {"approved": 1}
    assert len(tables.read("active_models")) == 1
