"""Regression coverage for leakage-safe numerical and probability improvements."""
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from config.settings import get_settings
from pipelines.cloud_pipeline import note_missed_issues
from pipelines.collect_snapshots import recover_gap
from pipelines import rain_challenger
from pipelines.rain_challenger import rain_design
from pipelines.weather_benchmark import weather_folds
from src.agents.alert_agent import group_advisories
from src.features.targets import LABEL_FIELDS
from src.features.training_data import WEATHER_INPUTS, WEATHER_LABELS
from src.models.persistence import previous_day
from src.models.rain import calibrate, calibrated, rain_scores, threshold_for
from src.monitoring.advisory import evaluate_advisories
from src.storage.feature_store import LocalTables, events


def test_previous_day_lead_24_and_actual_availability():
    origin = pd.Timestamp("2026-08-01T12:00Z")
    keys = pd.DataFrame({"city_id": ["test"] * 2, "issue_time": [origin] * 2, "lead_hours": [1, 24]})
    keys["target_time"] = origin + pd.to_timedelta(keys.lead_hours, unit="h")
    reference = pd.DataFrame({"city_id": ["test"] * 2, "valid_hour": keys.target_time - pd.Timedelta(hours=24)})
    for metric in LABEL_FIELDS:
        reference[metric] = [15.0, 22.0]
        reference[f"{metric}__available_at"] = [origin + pd.Timedelta(minutes=1), origin]
    reference["wind_direction_deg"] = [0.0, 90.0]
    reference["temperature_c__issued_at"] = [pd.NaT, origin]
    hindsight, as_of = previous_day(keys, reference)
    assert list(hindsight.target_temperature_c) == [15, 22]
    assert np.isnan(as_of.target_temperature_c.iloc[0]) and as_of.target_temperature_c.iloc[1] == 22


def test_benchmark_does_not_tune_on_either_holdout():
    issue = pd.date_range("2026-06-01", periods=240, freq="h", tz="UTC")
    data = pd.DataFrame({"city_id": "test", "issue_time": issue.repeat(24), "lead_hours": list(range(1, 25)) * len(issue)})
    data["target_time"] = data.issue_time + pd.to_timedelta(data.lead_hours, unit="h")
    data["split"] = np.where(data.issue_time.ge(issue[230]), "test", "train")
    for metric in WEATHER_LABELS:
        data[f"target_{metric}"] = 1
    folds = weather_folds(data, issue[220])
    for earlier, later in zip(("train", "calibration", "validation"), ("calibration", "validation", "test")):
        assert folds[earlier].target_time.max() < folds[later].issue_time.min()
    assert folds["validation"].target_time.max() < issue[220]
    assert len(folds["test"]) == 240


def test_probability_decision_respects_validation_false_positive_budget():
    actual = np.asarray([0, 0, 1, 0, 0, 1, 1, 0])
    raw = np.asarray([0.12, 0.21, 0.31, 0.6, 0.35, 0.7, 0.9, 0.15])
    p = calibrated(calibrate(raw, actual), raw)
    chosen = threshold_for(actual, p, maximum_false_alarm_rate=0)
    stats = rain_scores(actual, p, chosen)
    assert stats["fp"] == 0 and stats["tp"] >= 1
    assert 0 <= stats["pr_auc"] <= 1


def test_adjacent_advisory_hours_group_with_a_gap_kept_separate():
    first = pd.Timestamp("2026-08-01T12:00Z")
    hours = [first, first + pd.Timedelta(hours=1), first + pd.Timedelta(hours=3)]
    events_ = [
        {"key": str(i), "target_time": stamp.isoformat(), "city_id": "test", "category": "aqi",
         "severity": ["warning", "severe", "warning"][i],
         "rule": ["unhealthy", "very_unhealthy", "unhealthy"][i],
         "forecast": [160, 210, 175][i], "threshold": [151, 201, 151][i]}
        for i, stamp in enumerate(hours)
    ]
    episodes = group_advisories(events_)
    assert len(episodes) == 2 and episodes[0]["hours"] == 2 and episodes[0]["forecast"] == 210
    assert episodes[0]["severity"] == "severe" and episodes[0]["rule"] == "very_unhealthy"
    assert episodes[0]["end_time"] == hours[1].isoformat()


def test_historical_advisory_hits_misses_and_false_alarms():
    [row] = evaluate_advisories({"temperature_c": [42, 21, 41, 21]}, {"temperature_c": [42, 37, 21, 21]})
    assert row["category"] == "temperature"
    assert (row["true_positives"], row["false_alarms"], row["misses"], row["true_negatives"]) == (1, 1, 1, 1)


def test_missed_schedule_is_recorded_without_fabricated_issues(tmp_path):
    settings = replace(get_settings(), city_id="test")
    tables = LocalTables(tmp_path)
    previous = pd.Timestamp("2026-08-01T12:00Z")
    origin = previous + pd.Timedelta(hours=4)
    tables.upsert("forecasts", pd.DataFrame([{"city_id": "test", "issue_time": previous,
                  "event_ms": int(previous.timestamp() * 1000)}]), ["city_id"])
    note_missed_issues(settings, tables, origin)
    note_missed_issues(settings, tables, origin)
    assert len(tables.read("forecasts")) == 1
    [gap] = events(tables, "failures")
    assert gap["missing_hours"] == 3


def test_capture_recovery_reports_only_uncollected_hours(tmp_path):
    previous = tmp_path / "20261205T07Z.parquet"
    resumed = tmp_path / "20261205T10Z.parquet"
    previous.touch()
    resumed.touch()
    assert recover_gap(previous) == {}
    assert recover_gap(resumed) == {"missing_hours": 2, "first_missing_utc": "2026-12-05T08:00:00+00:00",
                                   "last_missing_utc": "2026-12-05T09:00:00+00:00"}
    assert sorted(tmp_path.iterdir()) == [previous, resumed]


def test_rain_context_uses_forecasts_from_the_same_origin_only():
    frame = pd.DataFrame({field: 0.0 for field in WEATHER_INPUTS}, index=range(48))
    frame["city_id"] = "test"
    frame["lead_hours"] = list(range(1, 25)) * 2
    frame["issue_time"] = pd.date_range("2026-08-01", periods=2, freq="h", tz="UTC").repeat(24)
    frame.loc[24, "ifs_rain_mm"] = 8
    frame["target_rain_occurrence"] = 1
    design = rain_design(frame)
    assert "target_rain_occurrence" not in design
    assert design.ifs_rain_nearby_max.iloc[23:27].tolist() == [0, 8, 8, 0]


def test_rain_benchmark_rejects_unavailable_run_before_fitting(tmp_path, monkeypatch):
    origin = pd.Timestamp("2026-08-01T12:00Z")
    calendar = pd.DataFrame({"issue_time": [origin], "split": ["test"]})
    unavailable = pd.DataFrame({"issue_time": [origin], "estimated_available_at": [origin],
                                "availability_mode": ["reconstructed_guard"]})
    monkeypatch.setattr(rain_challenger, "weather_folds", lambda *_: {"train": unavailable})
    with pytest.raises(ValueError, match="unavailable at issuance"):
        rain_challenger.evaluate(calendar, unavailable, tmp_path)
    assert not list(tmp_path.iterdir())
