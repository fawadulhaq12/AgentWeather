"""Forecast persistence keyed by city, origin, valid hour and metric."""
import hashlib

import pandas as pd
from src.features.targets import LABEL_FIELDS

FORECAST_METRICS = tuple(name for name in LABEL_FIELDS if not name.startswith("wind_direction_")) + ("wind_direction_deg",)


def complete_issue(frame: pd.DataFrame) -> bool:
    """Check the actual metric/lead grid, including exact UTC valid hours."""
    if len(frame) != 24 * len(FORECAST_METRICS) or frame.duplicated(["lead_hours", "metric"]).any():
        return False
    if set(frame.metric) != set(FORECAST_METRICS) or set(frame.lead_hours) != set(range(1, 25)):
        return False
    issue = pd.to_datetime(frame.issue_time, utc=True)
    valid = pd.to_datetime(frame.target_time, utc=True)
    return bool(issue.nunique() == 1 and valid.eq(issue + pd.to_timedelta(frame.lead_hours, unit="h")).all())


def store_forecasts(store, frame: pd.DataFrame):
    keys = ["city_id", "issue_time", "target_time", "metric"]
    rows = frame.copy()
    if not complete_issue(rows):
        raise ValueError("Forecast grid must contain all metrics at exact hourly leads 1–24")
    rows["forecast_id"] = [hashlib.sha256("|".join(map(str, row)).encode()).hexdigest()
                           for row in rows[keys].itertuples(index=False, name=None)]
    rows["event_ms"] = rows["issue_time"].astype("datetime64[ns, UTC]").astype("int64") // 1_000_000
    rows["created_at"] = pd.Timestamp.now(tz="UTC")
    rows["reference_value"] = float("nan")
    rows["reference_matched_at"] = pd.Series(pd.NaT, index=rows.index, dtype="datetime64[ns, UTC]")
    rows["evaluation_status"] = "awaiting_reference"
    start_ms = int(rows.event_ms.iloc[0])
    existing = store.read_since("forecasts", start_ms)
    if not existing.empty:
        known = existing.loc[existing.forecast_id.isin(rows.forecast_id)]
        rows = rows.loc[~rows.forecast_id.isin(known.forecast_id)]
    else:
        known = existing
    if not rows.empty:
        store.upsert("forecasts", rows, ["forecast_id"])
    return pd.concat([rows, known], ignore_index=True) if not known.empty else rows


def match_reference(store, reference, cutoff):
    """Match only matured, unfilled reference series by exact city and hour."""
    ledger = store.read("forecasts")
    if ledger.empty or reference.empty:
        return 0
    series = ["aqi_us_modeled", "temperature_c", "precipitation_mm", "rain_mm", "humidity_pct",
              "uv_index", "wind_speed_kmh", "wind_direction_deg"]
    ref = reference.loc[:, ["city_id", "valid_hour", *series]].copy()
    ref["target_time"] = pd.to_datetime(ref.pop("valid_hour"), utc=True)
    ref = ref.loc[ref.target_time < cutoff]
    ref["rain_occurrence"] = ref.rain_mm.gt(0).astype(float).where(ref.rain_mm.notna())
    long = ref.melt(id_vars=["city_id", "target_time"], var_name="metric", value_name="matched")
    ledger["target_time"] = pd.to_datetime(ledger.target_time, utc=True)
    ledger["issue_time"] = pd.to_datetime(ledger.issue_time, utc=True)
    block = ledger.loc[ledger.evaluation_status.eq("awaiting_reference")].merge(
        long.dropna(subset=["matched"]), on=["city_id", "target_time", "metric"], validate="many_to_one")
    if block.empty:
        return 0
    block["reference_value"] = block.pop("matched")
    block["reference_matched_at"] = pd.Timestamp.now(tz="UTC")
    block["evaluation_status"] = "modeled_reference"
    store.upsert("forecasts", block, ["forecast_id"])
    return len(block)
