"""Fetch date-bounded historical inputs with the live normalization schema."""
import logging
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from config.settings import Settings
from src.ingestion.http import IngestionError
from src.ingestion.openmeteo import fetch_air_history, fetch_weather_history
from src.ingestion.schema import Reading

logger = logging.getLogger(__name__)
CAMS_START = date(2022, 8, 1)


@dataclass(frozen=True)
class HistoricalBatch:
    """One bounded window and its independent weather and CAMS series."""
    start: date
    end: date
    weather: list[Reading]
    air: list[Reading]


def iter_history(
    settings: Settings, *, start: date | None = None, end: date | None = None,
) -> Iterator[HistoricalBatch]:
    """Yield inclusive windows; default to the configured ERA5 publication lag."""
    latest = datetime.now(UTC).date() - timedelta(days=settings.history_lag_days)
    end = end or latest
    start = start or end - timedelta(days=settings.history_days - 1)
    if start > end or end > latest or start < date(1940, 1, 1):
        raise IngestionError("History range is invalid or inside the configured ERA5 publication lag")
    while start <= end:
        window_end = min(end, start + timedelta(days=30))
        weather = fetch_weather_history(settings, start, window_end)
        air_start = max(start, CAMS_START)
        air = fetch_air_history(settings, air_start, window_end) if air_start <= window_end else []
        for rows in (weather, air):
            if any(not start <= row.observation_time.date() <= window_end for row in rows):
                raise IngestionError("Provider returned a timestamp outside the backfill window")
        logger.info("history_window", extra={
            "start_date": start.isoformat(), "end_date": window_end.isoformat(),
            "weather_rows": len(weather), "air_rows": len(air),
        })
        yield HistoricalBatch(start, window_end, weather, air)
        start = window_end + timedelta(days=1)
