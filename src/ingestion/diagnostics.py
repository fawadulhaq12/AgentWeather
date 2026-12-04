"""Read-only credential status and opt-in live ingestion smoke checks."""
import argparse
import logging
import os
from datetime import UTC, datetime, timedelta
from typing import Sequence

from config.settings import ConfigurationError, get_settings
from src.ingestion.aqicn import fetch_station_air
from src.ingestion.historical_data import iter_history
from src.ingestion.http import IngestionError
from src.ingestion.openmeteo import fetch_air_forecast, fetch_weather_forecast
from src.ingestion.openweather import fetch_current_air, fetch_current_weather

CREDENTIAL_SETTINGS = (
    "OPENWEATHER_API_KEY", "AQICN_API_KEY", "HOPSWORKS_API_KEY", "HOPSWORKS_PROJECT",
    "GROQ_API_KEY", "GROQ_MODEL",
)


def main(argv: Sequence[str] | None = None) -> int:
    """Print configuration presence or live availability without values or raw data."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "provider", nargs="?", default="status",
        choices=("status", "openweather", "aqicn", "openmeteo", "history"),
    )
    args = parser.parse_args(argv)
    if args.provider == "status":
        for name in CREDENTIAL_SETTINGS:
            status = "configured" if os.getenv(name, "").strip() else "missing"
            print(f"{name}: {status}")
        print("Open-Meteo: keyless")
        return 0

    try:
        settings = get_settings()
        if args.provider == "openweather":
            rows = [fetch_current_weather(settings), fetch_current_air(settings)]
        elif args.provider == "aqicn":
            rows = [fetch_station_air(settings)]
        elif args.provider == "openmeteo":
            rows = fetch_weather_forecast(settings) + fetch_air_forecast(settings)
        else:
            sample = datetime.now(UTC).date() - timedelta(days=settings.history_lag_days)
            batch = next(iter_history(settings, start=sample, end=sample))
            rows = batch.weather + batch.air
    except (ConfigurationError, IngestionError) as error:
        print(f"{args.provider}: {error}")
        return 1

    stale = sum("stale" in row.quality_flags for row in rows)
    flagged = sum(bool(row.quality_flags) for row in rows)
    print(f"{args.provider}: parsed {len(rows)} rows, {stale} stale, {flagged} flagged")
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    raise SystemExit(main())
