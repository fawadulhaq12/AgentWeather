"""Download permitted history and build explicitly labeled reference datasets."""
import argparse
import logging
from dataclasses import replace
from datetime import date
from pathlib import Path

import pandas as pd

from config.settings import Settings, get_settings
from pipelines.feature_pipeline import build_features, persist_features, read_snapshots
from src.features.alignment import align_hourly, source_contract
from src.features.cleaning import flag_outliers, impute_causally, validate_measurements
from src.ingestion.historical_data import backfill, history_range, location_key, raw_path, read_history, write_parquet
from src.ingestion.http import IngestionError


def processed_path(settings: Settings, start: date, end: date) -> Path:
    return settings.processed_dir / location_key(settings) / f"{start}_{end}"


def prepare_history(settings: Settings, start: date, end: date) -> Path:
    """Write retrospective reference, clean labels and a separate causal replay."""
    raw = read_history(raw_path(settings), start, end)
    clean, quality = validate_measurements(raw)
    first = pd.Timestamp(start, tz="UTC")
    last = pd.Timestamp(end, tz="UTC") + pd.Timedelta(hours=23)
    reference = align_hourly(clean, first, last, city_id=settings.city_id, reference=True)
    replay = align_hourly(clean, first, last, city_id=settings.city_id, contract=source_contract(True))
    fields = [field for field in source_contract(True) if reference[field].notna().any()]
    retrospective = impute_causally(flag_outliers(reference, fields))
    point_in_time = impute_causally(replay)
    batch = build_features(read_snapshots(settings, first, last), settings, first, last, reference=reference)
    targets = batch.targets
    tail = batch.point_in_time.tail(settings.forecast_hours)
    output = processed_path(settings, start, end)
    persist_features(batch, output)
    for name, frame in {
        "reference": reference, "reference_cleaned": retrospective, "point_in_time": point_in_time,
        "targets": targets, "complete_reference_targets": targets.loc[targets["complete_horizon"]],
        "inference_window": tail, "quality": quality,
    }.items():
        write_parquet(frame, output / f"{name}.parquet")
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", type=date.fromisoformat)
    parser.add_argument("--end", type=date.fromisoformat)
    parser.add_argument("--city")
    parser.add_argument("--city-id")
    parser.add_argument("--latitude", type=float)
    parser.add_argument("--longitude", type=float)
    parser.add_argument("--request-pause", type=float, default=0.5)
    parser.add_argument("--process-only", action="store_true")
    args = parser.parse_args()
    settings = get_settings()
    overrides = {name: getattr(args, name) for name in ("city", "city_id", "latitude", "longitude")
                 if getattr(args, name) is not None}
    settings = replace(settings, **overrides)
    if not settings.city.strip() or not settings.city_id.strip() or not (
        -90 <= settings.latitude <= 90 and -180 <= settings.longitude <= 180
    ):
        parser.error("City ID, city and coordinates must be valid")
    try:
        start, end = history_range(settings, args.start, args.end)
        if not args.process_only:
            result = backfill(settings, start=start, end=end, request_pause=args.request_pause)
            print(f"Raw folder: {result.root}")
            print(f"Source-days written: {result.written_days}; cached: {result.cached_days}; incomplete: {result.incomplete_days}")
            if result.incomplete_days:
                print("Incomplete source-days are recorded in backfill_events.jsonl")
        output = prepare_history(settings, start, end)
        print(f"Processed folder: {output}")
    except (IngestionError, ValueError) as error:
        print(f"Backfill failed: {error}")
        return 1
    return int(not args.process_only and result.incomplete_days > 0)


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    raise SystemExit(main())
