"""Backfill storage and recovery tests using only temporary test partitions."""
from dataclasses import replace
from datetime import UTC, date, datetime
from unittest.mock import Mock

import pandas as pd

from config.settings import get_settings
from src.ingestion import historical_data as history
from src.ingestion.http import IngestionError
from src.ingestion.schema import DataKind, Reading

DAY = date(2024, 1, 1)


def feed(source, kind, *, count=24, duplicate=False):
    def fetch(settings, start, end):
        rows = [
            Reading(settings.city_id, datetime(day.year, day.month, day.day, hour, tzinfo=UTC),
                    datetime.now(UTC), source, kind, 0, (), temperature_c=10, aqi=50)
            for day in history.days(start, end) for hour in range(count)
        ]
        return rows + rows[:1] if duplicate else rows
    return fetch


def test_idempotent_and_no_duplicate_persisted(tmp_path, monkeypatch):
    settings = replace(get_settings(), data_dir=tmp_path)
    weather = Mock(side_effect=feed("openmeteo_era5", DataKind.REANALYSIS, duplicate=True))
    air = Mock(side_effect=feed("openmeteo_cams_archive", DataKind.ARCHIVED_FORECAST))
    monkeypatch.setattr(history, "fetch_weather_history", weather)
    monkeypatch.setattr(history, "fetch_air_history", air)
    first = history.backfill(settings, start=DAY, end=DAY, request_pause=0)
    again = history.backfill(settings, start=DAY, end=DAY, request_pause=0)
    rows = history.read_history(first.root, DAY, DAY)
    assert len(rows) == 48
    assert not rows.duplicated(["source", "observation_time"]).any()
    assert (first.written_days, again.cached_days, again.written_days) == (2, 2, 0)
    assert weather.call_count == air.call_count == 1


def test_resume_failed_and_incomplete_source_days(tmp_path, monkeypatch):
    settings = replace(get_settings(), data_dir=tmp_path)
    weather = Mock(side_effect=feed("openmeteo_era5", DataKind.REANALYSIS, count=23))
    air = Mock(side_effect=IngestionError("transient failure"))
    monkeypatch.setattr(history, "fetch_weather_history", weather)
    monkeypatch.setattr(history, "fetch_air_history", air)
    first = history.backfill(settings, start=DAY, end=DAY, request_pause=0)
    assert first.incomplete_days == 2
    events = pd.read_json(first.root / "backfill_events.jsonl", lines=True)
    assert set(events["status"]) == {"api_failure", "incomplete_day"}
    weather.side_effect = feed("openmeteo_era5", DataKind.REANALYSIS)
    air.side_effect = feed("openmeteo_cams_archive", DataKind.ARCHIVED_FORECAST)
    recovered = history.backfill(settings, start=DAY, end=DAY, request_pause=0)
    assert recovered.incomplete_days == 0
    assert len(history.read_history(first.root, DAY, DAY)) == 48


def test_restricted_source_is_rejected_before_storage(tmp_path, monkeypatch):
    settings = replace(get_settings(), data_dir=tmp_path)
    monkeypatch.setattr(history, "fetch_weather_history", feed("aqicn_station", DataKind.STATION_OBSERVATION))
    monkeypatch.setattr(history, "fetch_air_history", feed("openmeteo_cams_archive", DataKind.ARCHIVED_FORECAST))
    result = history.backfill(settings, start=DAY, end=DAY, request_pause=0)
    assert result.incomplete_days == 1
    assert set(history.read_history(result.root, DAY, DAY)["source"]) == {"openmeteo_cams_archive"}


def test_timestamp_only_day_is_retried(tmp_path, monkeypatch):
    settings = replace(get_settings(), data_dir=tmp_path)
    complete = feed("openmeteo_era5", DataKind.REANALYSIS)
    incomplete = [replace(row, temperature_c=None) for row in complete(settings, DAY, DAY)]
    weather = Mock(side_effect=[incomplete, complete(settings, DAY, DAY)])
    monkeypatch.setattr(history, "fetch_weather_history", weather)
    monkeypatch.setattr(history, "fetch_air_history", feed("openmeteo_cams_archive", DataKind.ARCHIVED_FORECAST))
    first = history.backfill(settings, start=DAY, end=DAY, request_pause=0)
    again = history.backfill(settings, start=DAY, end=DAY, request_pause=0)
    assert first.incomplete_days == 1
    assert (again.incomplete_days, again.cached_days, again.written_days) == (0, 1, 1)
