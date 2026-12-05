"""Audit local captures and score only eligible, already-issued shadow forecasts."""
import argparse
from collections import Counter
import json
from pathlib import Path

import numpy as np
import pandas as pd

from config.settings import get_settings
from pipelines.feature_pipeline import AIR_SOURCE, WEATHER_SOURCE, snapshot_root
from pipelines.weather_benchmark import score_frame
from src.features.alignment import align_hourly
from src.features.cleaning import validate_measurements
from src.features.training_data import WEATHER_LABELS, validate_keys
from src.ingestion.historical_data import backfill, raw_path, write_parquet
from src.storage.feature_store import LocalTables

SHADOW_FAMILIES = ("raw_ifs", "ifs_residual", "ifs_two_stage")


def capture_status(folder: Path, now: pd.Timestamp, *, hours: int = 24) -> dict:
    """Summarize complete captures by receipt hour, including internal gaps."""
    slots = set()
    invalid = 0
    latest = None
    for path in sorted(folder.glob("*.parquet")):
        try:
            frame = pd.read_parquet(path, columns=["observation_time", "ingested_at"])
            received = pd.to_datetime(frame.ingested_at, utc=True)
            valid = pd.DatetimeIndex(pd.to_datetime(frame.observation_time, utc=True)).sort_values().as_unit("ns")
        except (OSError, ValueError, KeyError):
            invalid += 1
            continue
        if (len(valid) != hours or received.isna().any() or received.max() > now
                or valid.hasnans or not valid.equals(pd.date_range(valid.min(), periods=hours, freq="h", unit="ns"))):
            invalid += 1
            continue
        capture = received.max()
        slots.add(capture.floor("h"))
        latest = capture if latest is None else max(latest, capture)
    gaps = []
    ordered = sorted(slots)
    for left, right in zip(ordered, ordered[1:]):
        missing = int((right - left) / pd.Timedelta(hours=1)) - 1
        if missing:
            gaps.append({"first_utc": (left + pd.Timedelta(hours=1)).isoformat(),
                         "last_utc": (right - pd.Timedelta(hours=1)).isoformat(), "hours": missing})
    return {"captured_hours": len(slots), "invalid_snapshots": invalid,
            "last_capture_utc": latest.isoformat() if latest is not None else None,
            "last_capture_age_minutes": round((now - latest).total_seconds() / 60, 2) if latest is not None else None,
            "missed_hours": sum(gap["hours"] for gap in gaps), "missed_intervals": gaps}


def collection_events(path: Path) -> dict:
    counts = Counter()
    if not path.is_file():
        return {}
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            counts["unreadable"] += 1
            continue
        if event.get("status") == "failed":
            counts["source_failures"] += 1
        if event.get("shadow_error"):
            counts["shadow_failures"] += 1
    return {"source_failures": counts["source_failures"], "shadow_failures": counts["shadow_failures"],
            "unreadable": counts["unreadable"]}


def eligible_shadow(frame: pd.DataFrame, now: pd.Timestamp, lag_days: int) -> pd.DataFrame:
    validate_keys(frame)
    origin = pd.to_datetime(frame.issue_time, utc=True)
    target = pd.to_datetime(frame.target_time, utc=True)
    safe = origin.le(now) & target.lt(now)
    for field in ("initialized_at", "retrieved_at", "estimated_available_at", "generated_at"):
        safe &= pd.to_datetime(frame[field], utc=True).lt(origin)
    through = (now.normalize() - pd.Timedelta(days=lag_days)).date()
    return frame.loc[safe & target.dt.date.le(through)].copy()


def score_shadow(frame: pd.DataFrame, reference: pd.DataFrame) -> tuple[int, list]:
    """Match unfilled ERA5 weather labels by city and exact valid timestamp."""
    labels = reference.copy()
    labels["rain_occurrence"] = labels.rain_mm.gt(0).where(labels.rain_mm.notna())
    angle = np.deg2rad(labels.wind_direction_deg)
    labels["wind_direction_sin"] = np.sin(angle)
    labels["wind_direction_cos"] = np.cos(angle)
    labels = labels.rename(columns={"valid_hour": "target_time", **{field: f"target_{field}" for field in WEATHER_LABELS}})
    names = [f"target_{field}" for field in WEATHER_LABELS]
    paired = frame.merge(labels[["city_id", "target_time", *names]], on=["city_id", "target_time"],
                         how="inner", validate="many_to_one").dropna(subset=names, how="all")
    predicted = {family: paired[[f"{family}_{field}" for field in WEATHER_LABELS]].to_numpy()
                 for family in SHADOW_FAMILIES}
    return len(paired), score_frame(paired, predicted, WEATHER_LABELS, "prospective_ifs", "operational_reference")


def shadow_status(settings, now: pd.Timestamp, *, refresh: bool = False) -> dict:
    folder = settings.artifact_dir / "weather_benchmark" / "shadow"
    paths = sorted(folder.glob(f"{settings.city_id}-*.parquet"))
    frame = pd.concat([pd.read_parquet(path) for path in paths], ignore_index=True) if paths else pd.DataFrame()
    result = {"issues": len(paths), "lead_rows": len(frame), "eligible_leads": 0, "paired_leads": 0}
    if frame.empty:
        return result
    eligible = eligible_shadow(frame, now, settings.history_lag_days)
    result["eligible_leads"] = len(eligible)
    remaining_downloads = 3 if refresh else 0
    for day in sorted(set(eligible.target_time.dt.date)):
        path = raw_path(settings) / "openmeteo_era5" / f"{day}.parquet"
        if not path.is_file() and remaining_downloads:
            backfill(settings, start=day, end=day)
            remaining_downloads -= 1
        if not path.is_file():
            continue
        raw = pd.read_parquet(path)
        if raw.empty:
            continue
        clean, _ = validate_measurements(raw)
        first = pd.Timestamp(day, tz="UTC")
        reference = align_hourly(clean, first, first + pd.Timedelta(hours=23),
                                 city_id=settings.city_id, reference=True)
        matched, records = score_shadow(eligible.loc[eligible.target_time.dt.date.eq(day)], reference)
        result["paired_leads"] += matched
        if matched:
            output = pd.DataFrame(records).assign(reference_day=str(day))
            write_parquet(output, folder / "evaluation" / f"{day}.parquet")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", type=Path, help="Optional separate operational ledger directory")
    parser.add_argument("--refresh-shadow", action="store_true", help="Fetch only eligible reference days absent from cache")
    args = parser.parse_args()
    settings = get_settings()
    now = pd.Timestamp.now(tz="UTC")
    root = snapshot_root(settings)
    ledger = LocalTables(args.ledger or settings.artifact_dir / "ledger").read("forecasts")
    matches = 0
    if not ledger.empty and "reference_matched_at" in ledger:
        recorded = pd.to_datetime(ledger.reference_matched_at, utc=True)
        matches = int((ledger.reference_value.notna() & recorded.le(now)
                       & ledger.evaluation_status.eq("modeled_reference")).sum())
    summary = {"as_of_utc": now.isoformat(),
               "captures": {source: capture_status(root / source, now) for source in (WEATHER_SOURCE, AIR_SOURCE)},
               "collector_log": collection_events(root / "collection_events.jsonl"),
               "ledger_rows": len(ledger), "ledger_reference_pairs": matches,
               "shadow": shadow_status(settings, now, refresh=args.refresh_shadow)}
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
