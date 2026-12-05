"""Hourly local collector with durable snapshots and per-source failure logs."""
from datetime import UTC, datetime
import json
from pathlib import Path

import pandas as pd

from config.settings import Settings, get_settings
from pipelines.feature_pipeline import AIR_SOURCE, WEATHER_SOURCE, capture_forecasts, snapshot_root
from src.features.ifs_serving import issue_design
from src.ingestion.historical_data import write_parquet
from src.ingestion.http import IngestionError
from src.ingestion.ifs_runs import IFS_SOURCE


def recover_gap(path: Path) -> dict:
    """Describe missed hourly slots preceding the current successful capture."""
    def slot(snapshot):
        return pd.to_datetime(snapshot.stem, format="%Y%m%dT%HZ", utc=True)

    current = slot(path)
    previous = max(
        (slot(snapshot) for snapshot in path.parent.glob("*.parquet") if snapshot.stem < path.stem),
        default=None,
    )
    if previous is None or current - previous <= pd.Timedelta(hours=1):
        return {}
    first_missing = previous + pd.Timedelta(hours=1)
    last_missing = current - pd.Timedelta(hours=1)
    return {"first_missing_utc": first_missing.isoformat(), "last_missing_utc": last_missing.isoformat(),
            "missing_hours": int((current - first_missing) / pd.Timedelta(hours=1))}


def collect(settings: Settings) -> int:
    events = []
    for source in (WEATHER_SOURCE, AIR_SOURCE, IFS_SOURCE):
        event = {"source": source, "started_utc": datetime.now(UTC).isoformat()}
        try:
            start = pd.Timestamp.now(tz="UTC")
            if source == IFS_SOURCE:
                origin = start.floor("h") + pd.Timedelta(hours=1)
                preview, created = issue_design(settings, origin)
                folder = snapshot_root(settings) / "ifs_previews"
                write_parquet(preview, folder / f"{origin:%Y%m%dT%HZ}.parquet")
                event.update(rows=len(preview), initialized_at=preview.initialized_at.iloc[0].isoformat(),
                             preview_origin=origin.isoformat(),
                             first_capture=created, provider_issued_at=None)
                if (settings.artifact_dir / "weather_benchmark/manifest.json").is_file():
                    from pipelines.shadow_forecast import shadow
                    try:
                        _, issued = shadow(settings, origin)
                        event["shadow_rows"] = len(issued)
                    except (IngestionError, OSError, ValueError) as error:
                        event["shadow_error"] = type(error).__name__
            else:
                paths = capture_forecasts(settings, sources=(source,))
                rows = pd.read_parquet(paths[0])
                origin = rows["observation_time"].min() - pd.Timedelta(hours=1)
                age = (pd.Timestamp.now(tz="UTC") - rows["ingested_at"].min()).total_seconds() / 60
                if len(rows) != 24 or age > settings.stale_minutes or rows["observation_time"].max() <= start:
                    raise IngestionError("Forecast snapshot is stale or incomplete")
                event.update(rows=len(rows), request_origin=origin.isoformat(), age_minutes=round(age, 2),
                             captured_utc=rows.ingested_at.max().isoformat(), provider_issued_at=None,
                             **recover_gap(paths[0]))
            event["status"] = "ok"
        except (IngestionError, OSError, ValueError) as error:
            event.update(status="failed", error=str(error) if isinstance(error, IngestionError)
                         else type(error).__name__)
        events.append(event)

    path = snapshot_root(settings) / "collection_events.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as log:
        for event in events:
            log.write(json.dumps(event) + "\n")
    print(json.dumps(events, indent=2))
    return int(any(event["status"] != "ok" for event in events))


if __name__ == "__main__":
    raise SystemExit(collect(get_settings()))
