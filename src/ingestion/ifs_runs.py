"""Download and cache explicit ECMWF IFS runs from Open-Meteo Single Runs."""
from dataclasses import asdict
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import os

import pandas as pd

from config.settings import Settings
from src.ingestion.historical_data import location_key, write_parquet
from src.ingestion.http import IngestionError
from src.ingestion.openmeteo import WEATHER_FIELDS, _hourly
from src.ingestion.schema import DataKind

IFS_MODEL = "ecmwf_ifs"
IFS_VERSION = "50r1"
IFS_SOURCE = "openmeteo_ifs_single_runs"
OPERATIONAL_START = date(2026, 5, 13)
ASSUMED_DELAY = pd.Timedelta(hours=18)
RUN_HOURS = 68
FIELDS = {**WEATHER_FIELDS, "rain": ("rain_mm", "mm"), "showers": ("showers_mm", "mm")}
METRICS = tuple(dict.fromkeys(field for field, _ in FIELDS.values() if field != "showers_mm"))


def fetch_ifs_run(settings: Settings, day: date) -> pd.DataFrame:
    """Retrieve an explicit operational 00 UTC cycle; never backdate retrieval."""
    initialized = datetime.combine(day, time(), UTC)
    if day < OPERATIONAL_START or initialized + ASSUMED_DELAY > datetime.now(UTC):
        raise ValueError("Run is outside the selected operational cycle and release guard")
    rows = _hourly(
        settings, IFS_SOURCE, "https://single-runs-api.open-meteo.com/v1/forecast", FIELDS,
        DataKind.PROVIDER_FORECAST, models=IFS_MODEL,
        run=initialized.strftime("%Y-%m-%dT%H:%M"), forecast_hours=RUN_HOURS,
        temperature_unit="celsius", wind_speed_unit="kmh", precipitation_unit="mm",
    )
    expected = [initialized + timedelta(hours=h) for h in range(RUN_HOURS)]
    if [row.observation_time for row in rows] != expected:
        raise IngestionError("Single Runs returned an incomplete or shifted UTC run")
    if not any(row.temperature_c is not None for row in rows):
        raise IngestionError("Single Runs returned no populated weather data")

    initialized_at = pd.Timestamp(initialized)
    result = pd.DataFrame([{
        **{key: value for key, value in asdict(row).items() if key in METRICS},
        "city_id": row.city_id, "provider": "open-meteo", "source": row.source,
        "source_type": "explicit_provider_forecast_run", "model": IFS_MODEL, "model_cycle": IFS_VERSION,
        "initialized_at": initialized_at, "provider_issued_at": None,
        "valid_time": row.observation_time, "run_lead_hours": lead,
        "estimated_available_at": initialized_at + ASSUMED_DELAY,
        "retrieved_at": row.ingested_at,
        "availability_evidence": "documented_typical_4_to_6h_plus_18h_guard_not_measured",
    } for lead, row in enumerate(rows)])
    result["provider_issued_at"] = pd.Series(pd.NaT, index=result.index, dtype="datetime64[ns, UTC]")
    return result


def run_folder(settings: Settings) -> Path:
    return settings.raw_dir / location_key(settings) / "ifs_single_runs_50r1_v1"


def cache_ifs_run(settings: Settings, day: date) -> tuple[Path, bool]:
    """Publish the first valid capture atomically and reuse it on later runs."""
    path = run_folder(settings) / f"{day.isoformat()}_00Z.parquet"
    if path.exists():
        return path, False
    rows = fetch_ifs_run(settings, day)
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as temporary:
        candidate = Path(temporary) / path.name
        write_parquet(rows, candidate)
        try:
            os.link(candidate, path)
        except FileExistsError:
            return path, False
    return path, True
