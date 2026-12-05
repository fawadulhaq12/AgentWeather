"""Tests for run provenance, age gates and benchmark model interfaces."""
from datetime import date, timedelta
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from config.settings import get_settings
from pipelines import archive_backfill
from src.features import training_data as design
from src.ingestion import ifs_runs, openmeteo
from src.ingestion.http import IngestionError

INIT = pd.Timestamp("2026-05-13T00:00:00Z")


def keys(origin, periods=1):
    frame = pd.DataFrame(
        [(issue, lead) for issue in pd.date_range(origin, periods=periods, freq="h") for lead in range(1, 25)],
        columns=["issue_time", "lead_hours"],
    )
    return frame.assign(city_id="test", target_time=lambda f: f.issue_time + pd.to_timedelta(f.lead_hours, unit="h"))


def run_data(*, capture=None, marker=12.0):
    lead = np.arange(68)
    return pd.DataFrame({
        **dict.fromkeys(ifs_runs.METRICS, marker),
        "city_id": "test", "provider": "open-meteo", "source": ifs_runs.IFS_SOURCE,
        "source_type": "explicit_provider_forecast_run", "model": ifs_runs.IFS_MODEL, "model_cycle": "50r1",
        "initialized_at": INIT, "provider_issued_at": pd.Series(pd.NaT, index=lead, dtype="datetime64[ns, UTC]"),
        "valid_time": INIT + pd.to_timedelta(lead, unit="h"), "run_lead_hours": lead,
        "estimated_available_at": INIT + pd.Timedelta(hours=18),
        "retrieved_at": capture if capture is not None else INIT + pd.Timedelta(days=3),
        "availability_evidence": "mocked",
    })


def test_archive_origin_and_valid_hour_gates():
    origin = INIT + pd.Timedelta(hours=19)
    out = design.weather_design(keys(origin), run_data(), "Asia/Karachi", retrospective=True)
    assert len(out) == 24
    assert out.iloc[0].target_time == INIT + pd.Timedelta(hours=20)
    assert out.iloc[-1].ifs_run_lead_hours == 43
    assert out.availability_mode.eq("reconstructed_guard").all()
    assert out.retrieved_at.gt(out.issue_time).all()
    assert design.weather_design(keys(origin - pd.Timedelta(hours=1)), run_data(),
                                 "Asia/Karachi", retrospective=True).empty
    assert design.weather_design(keys(origin), run_data(), "Asia/Karachi", retrospective=False).empty


def test_observed_vintage_cannot_be_overwritten_and_matches_schema():
    origin = INIT + pd.Timedelta(hours=19)
    original = run_data(capture=INIT + pd.Timedelta(hours=18, minutes=10))
    revision = run_data(capture=origin + pd.Timedelta(hours=1), marker=999)
    both = pd.concat([revision, original], ignore_index=True)
    observed = design.weather_design(keys(origin), both, "UTC", retrospective=False)
    reconstructed = design.weather_design(keys(origin), both, "UTC", retrospective=True)
    assert observed.ifs_temperature_c.eq(12).all()
    assert observed.availability_mode.eq("observed_capture").all()
    pd.testing.assert_frame_equal(observed[list(design.WEATHER_INPUTS)], reconstructed[list(design.WEATHER_INPUTS)])


@pytest.mark.parametrize("alteration", ["future_issue", "bad_lead", "observation", "hindcast"])
def test_ineligible_sources_and_bad_metadata(alteration):
    runs = run_data()
    if alteration == "future_issue":
        runs["provider_issued_at"] = INIT + pd.Timedelta(hours=21)
    if alteration == "bad_lead":
        runs["valid_time"] += pd.Timedelta(hours=1)
        with pytest.raises(ValueError, match="chronology"):
            design.weather_design(keys(INIT + pd.Timedelta(hours=19)), runs, "UTC", retrospective=True)
        return
    if alteration == "observation":
        runs["source_type"] = "station_observation"
    if alteration == "hindcast":
        runs["model_cycle"] = "49r1"
    assert design.weather_design(keys(INIT + pd.Timedelta(hours=19)), runs, "UTC", retrospective=True).empty


def test_split_purges_all_horizons_at_boundaries():
    frame = keys(INIT, 320)
    frame["split"] = design.chronological_splits(frame)
    for earlier, later in [("train", "validation"), ("validation", "test")]:
        assert frame.loc[frame.split.eq(earlier), "target_time"].max() < frame.loc[frame.split.eq(later), "issue_time"].min()
    assert frame.groupby("issue_time").split.nunique().eq(1).all()
    assert frame.loc[frame.split.eq("purged"), "issue_time"].nunique() == 48


def test_model_interfaces_exclude_other_targets_and_provenance():
    data = design.calendar_design(keys(INIT, 30), "Asia/Karachi")
    data = data.assign(split="train", target_temperature_c=20, target_aqi=900, irrelevant=999)
    fold = design.fold_inputs(data, metric="temperature_c", split="train")
    assert list(fold.X) == list(design.CALENDAR_INPUTS)
    endog, exog = design.sarimax_inputs(fold, lead=24)
    assert len(endog) == len(exog) == 30
    X, y = design.lstm_inputs(fold, lead=24, lookback=4)
    assert X.shape == (27, 4, len(design.CALENDAR_INPUTS))
    assert (y == 20).all()


def test_partial_labels_exclude_whole_origin_from_fold():
    data = design.calendar_design(keys(INIT, 2), "UTC")
    data = data.assign(split="train", target_temperature_c=20)
    data.loc[23, "target_temperature_c"] = np.nan
    fold = design.fold_inputs(data, metric="temperature_c", split="train")
    assert len(fold.y) == 24
    assert fold.keys["issue_time"].eq(INIT + pd.Timedelta(hours=1)).all()


def test_adapter_uses_explicit_utc_run_and_does_not_backdate(monkeypatch):
    settings = replace(get_settings(), city_id="test")
    request = {}
    def fake_http(source, url, params, context):
        request.update(params)
        return {
            "utc_offset_seconds": 0,
            "hourly_units": {key: unit for key, (_, unit) in ifs_runs.FIELDS.items()},
            "hourly": {
                "time": [(INIT + pd.Timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M") for h in range(68)],
                **{key: [1] * 68 for key in ifs_runs.FIELDS},
            },
        }
    monkeypatch.setattr(openmeteo, "get_json", fake_http)
    rows = ifs_runs.fetch_ifs_run(settings, INIT.date())
    assert request["run"] == "2026-05-13T00:00"
    assert request["models"] == "ecmwf_ifs"
    assert len(rows) == 68 and rows["run_lead_hours"].iloc[-1] == 67
    assert rows["rain_mm"].eq(2).all()
    assert rows["retrieved_at"].gt(rows["estimated_available_at"]).all()
    assert rows["provider_issued_at"].isna().all()


def test_archive_cache_and_failure_logging(monkeypatch, tmp_path):
    settings = replace(get_settings(), data_dir=tmp_path)
    calls = []
    def fake_fetch(_, day):
        calls.append(day)
        if day > INIT.date():
            raise IngestionError("Sample request failed", status=503)
        return run_data()
    monkeypatch.setattr(ifs_runs, "fetch_ifs_run", fake_fetch)
    monkeypatch.setattr(archive_backfill, "sleep", lambda _: None)
    assert archive_backfill.backfill_runs(settings, INIT.date(), INIT.date() + timedelta(days=1)) == {
        "downloaded": 1, "cached": 0, "failed": 1,
    }
    assert archive_backfill.backfill_runs(settings, INIT.date(), INIT.date())["cached"] == 1
    assert len(calls) == 2
    assert '"http_status": 503' in (ifs_runs.run_folder(settings) / "failures.jsonl").read_text()
