"""Date-bounded ERA5 and CAMS download and resumable daily Parquet storage."""
import json
import logging
import time
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

import pandas as pd

from config.settings import Settings
from src.ingestion.http import IngestionError
from src.ingestion.openmeteo import fetch_air_history, fetch_weather_history
from src.ingestion.schema import DataKind, Reading

logger = logging.getLogger(__name__)
CAMS_START = date(2022, 8, 1)
DAY = timedelta(days=1)


@dataclass(frozen=True)
class HistoricalBatch:
    """One bounded window and its independent weather and CAMS series."""
    start: date
    end: date
    weather: list[Reading]
    air: list[Reading]


def history_range(settings: Settings, start: date | None, end: date | None) -> tuple[date, date]:
    latest = datetime.now(UTC).date() - timedelta(days=settings.history_lag_days)
    end = end or latest
    start = start or end - timedelta(days=settings.history_days - 1)
    if start > end or end > latest or start < date(1940, 1, 1):
        raise IngestionError("History range is invalid or inside the configured ERA5 publication lag")
    return start, end


def days(start: date, end: date) -> Iterator[date]:
    for offset in range((end - start).days + 1):
        yield start + timedelta(days=offset)


def windows(dates: list[date]) -> Iterator[tuple[date, date]]:
    """Group consecutive missing dates into requests of at most 31 days."""
    if not dates:
        return
    start = previous = dates[0]
    for day in dates[1:]:
        if day != previous + DAY or (day - start).days >= 31:
            yield start, previous
            start = day
        previous = day
    yield start, previous


def iter_history(
    settings: Settings, *, start: date | None = None, end: date | None = None,
) -> Iterator[HistoricalBatch]:
    """Yield inclusive windows without writing to local storage."""
    start, end = history_range(settings, start, end)
    for first, last in windows(list(days(start, end))):
        weather = fetch_weather_history(settings, first, last)
        air_start = max(first, CAMS_START)
        air = fetch_air_history(settings, air_start, last) if air_start <= last else []
        _validate_window(weather, first, last)
        _validate_window(air, air_start, last)
        yield HistoricalBatch(first, last, weather, air)


def _validate_window(rows: list[Reading], start: date, end: date) -> None:
    if any(not start <= row.observation_time.date() <= end for row in rows):
        raise IngestionError("Provider returned a timestamp outside the backfill window")


def location_key(settings: Settings) -> str:
    identity = f"{settings.city_id}|{settings.latitude:.8f}|{settings.longitude:.8f}"
    return sha256(identity.encode()).hexdigest()[:16]


def raw_path(settings: Settings) -> Path:
    return settings.raw_dir / location_key(settings)


def write_parquet(frame: pd.DataFrame, path: Path) -> None:
    """Publish only a complete Parquet file, even if a write is interrupted."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f"{path.name}.{uuid4().hex}.tmp")
    try:
        frame.to_parquet(temp, index=False, engine="pyarrow")
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def _hours(day: date) -> pd.DatetimeIndex:
    return pd.date_range(pd.Timestamp(day, tz="UTC"), periods=24, freq="h")


def _complete(frame: pd.DataFrame, day: date, primary_field: str) -> bool:
    stamps = pd.DatetimeIndex(frame["observation_time"]).sort_values()
    return stamps.equals(_hours(day)) and bool(frame[primary_field].notna().any())


def _event(
    root: Path, source: str, start: date, end: date, status: str, expected: int,
    received: int | None, detail: str | None = None,
) -> None:
    event = {
        "logged_at": datetime.now(UTC).isoformat(), "source": source,
        "start": start.isoformat(), "end": end.isoformat(), "status": status,
        "expected_hours": expected, "received_hours": received, "detail": detail,
    }
    root.mkdir(parents=True, exist_ok=True)
    with (root / "backfill_events.jsonl").open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(event) + "\n")
    logger.warning("history_%s", status, extra=event)


@dataclass(frozen=True)
class BackfillResult:
    root: Path
    written_days: int
    cached_days: int
    incomplete_days: int


def backfill(
    settings: Settings, *, start: date | None = None, end: date | None = None,
    request_pause: float = 0.5,
) -> BackfillResult:
    """Resume missing days independently per source; keep complete captures immutable."""
    if not 0 <= request_pause <= 300:
        raise ValueError("request_pause must be between 0 and 300 seconds")
    start, end = history_range(settings, start, end)
    root = raw_path(settings)
    written = cached = incomplete = 0
    for source, kind, first_day, primary_field, fetch in (
        ("openmeteo_era5", DataKind.REANALYSIS, start, "temperature_c", fetch_weather_history),
        ("openmeteo_cams_archive", DataKind.ARCHIVED_FORECAST, max(start, CAMS_START), "aqi", fetch_air_history),
    ):
        if first_day > start:
            last_unavailable = min(end, first_day - DAY)
            unavailable = (last_unavailable - start).days + 1
            _event(root, source, start, last_unavailable, "outside_provider_coverage", unavailable * 24, 0)
            incomplete += unavailable
        pending = []
        for day in days(first_day, end):
            path = root / source / f"{day}.parquet"
            try:
                complete = path.exists() and _complete(
                    pd.read_parquet(path, columns=["observation_time", primary_field]), day, primary_field
                )
            except (OSError, ValueError, KeyError):
                complete = False
            if complete:
                cached += 1
            else:
                pending.append(day)

        for first, last in windows(pending):
            try:
                rows = fetch(settings, first, last)
                _validate_window(rows, first, last)
                if any(row.ephemeral or row.source != source or row.kind != kind or row.city_id != settings.city_id for row in rows):
                    raise IngestionError("Unexpected or restricted source in historical batch")
            except IngestionError as error:
                count = (last - first).days + 1
                incomplete += count
                _event(root, source, first, last, "api_failure", count * 24, None, str(error))
                continue
            finally:
                if request_pause:
                    time.sleep(request_pause)
            by_day: dict[date, list[dict]] = {}
            for row in rows:
                record = asdict(row)
                for key in ("kind", "aqi_scale"):
                    record[key] = str(record[key]) if record[key] is not None else None
                by_day.setdefault(row.observation_time.date(), []).append(record)
            for day in days(first, last):
                records = by_day.get(day, [])
                frame = pd.DataFrame(records)
                if records:
                    frame = frame.drop_duplicates("observation_time", keep="first").sort_values("observation_time")
                    write_parquet(frame, root / source / f"{day}.parquet")
                    written += 1
                if not records or not _complete(frame, day, primary_field):
                    incomplete += 1
                    _event(root, source, day, day, "incomplete_day", 24, len(frame))
    return BackfillResult(root, written, cached, incomplete)


def read_history(root: Path, start: date, end: date) -> pd.DataFrame:
    """Load only the requested days from the two permitted provider partitions."""
    paths = [
        root / source / f"{day}.parquet"
        for source in ("openmeteo_era5", "openmeteo_cams_archive")
        for day in days(start, end)
    ]
    frames = [pd.read_parquet(path) for path in paths if path.is_file()]
    if not frames:
        raise IngestionError("No historical Parquet files for the requested range")
    fields = dict.fromkeys(field for frame in frames for field in frame.columns)
    combined = pd.concat([frame.dropna(axis=1, how="all") for frame in frames], ignore_index=True)
    return combined.reindex(columns=list(fields))
