"""Opt-in Hopsworks migration, hourly operation and retraining."""
import argparse
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
import json
import os

import pandas as pd

from config.settings import ConfigurationError, configured, get_settings
from pipelines.feature_pipeline import AIR_SOURCE, WEATHER_SOURCE, build_features, capture_forecasts
from pipelines.inference_pipeline import backends, run
from pipelines.training_pipeline import train
from src.features.engineering import LAGS
from src.features.targets import LABEL_FIELDS
from src.features.alignment import align_hourly
from src.ingestion.historical_data import location_key, write_parquet
from src.ingestion.http import IngestionError
from src.ingestion.openweather import fetch_current_air, fetch_current_weather
from src.ingestion.aqicn import fetch_station_air
from src.ingestion.openmeteo import fetch_air_history, fetch_weather_history
from src.ingestion.schema import Reading
from src.models.explainability import explain
from src.monitoring.data_drift import monitor_calendar
from src.storage.feature_store import events, record
from src.storage.forecast_ledger import match_reference
from src.storage.model_registry import promote


def reference_training_path(settings):
    """Locate the audited calendar cohort used by cloud training."""
    return (settings.processed_dir / location_key(settings) / "2024-12-01_2026-11-28"
            / "training_v1" / "calendar_reference.parquet")


def seed(settings, tables):
    data = pd.read_parquet(reference_training_path(settings))
    publish_reference_summary(settings, tables, data)
    for column in ("issue_time", "target_time"):
        data[column] = data[column].dt.tz_localize(None)
    data["event_ms"] = data.issue_time.astype("datetime64[ns]").astype("int64") // 1_000_000
    keys = ["city_id", "issue_time", "lead_hours"]
    for left in range(0, len(data), 20_000):
        tables.upsert("calendar_reference", data.iloc[left:left + 20_000], keys)
    tables.training_view("calendar_reference", [f"target_{name}" for name in LABEL_FIELDS])
    sample = data.loc[data.split.eq("train") & data.lead_hours.eq(1)]
    monitor_calendar(tables, sample, "training")


def publish_reference_summary(settings, tables, data):
    """Publish compact local-day aggregates of the permitted modeled references."""
    hourly = data.loc[data.lead_hours.eq(1)].copy()
    hourly["local_date"] = hourly.target_time.dt.tz_convert(settings.timezone).dt.strftime("%Y-%m-%d")
    daily = hourly.groupby(["city_id", "local_date"], as_index=False).agg(
        hours=("target_time", "size"), temperature_c=("target_temperature_c", "mean"),
        aqi_us_modeled=("target_aqi_us_modeled", "mean"), uv_index=("target_uv_index", "max"),
        rain_mm=("target_rain_mm", lambda values: values.sum(min_count=24)),
        humidity_pct=("target_humidity_pct", "mean"),
        wind_speed_kmh=("target_wind_speed_kmh", "mean"),
    )
    daily = daily.loc[daily.hours.eq(24)].assign(basis="modeled_reference")
    tables.upsert("reference_daily_summary", daily, ["city_id", "local_date"])


def hourly(settings, tables, registry):
    """Persist permitted source data then forecast for the upcoming UTC hour."""
    origin = pd.Timestamp.now(tz="UTC").ceil("h")
    note_missed_issues(settings, tables, origin)
    for source in (WEATHER_SOURCE, AIR_SOURCE):
        try:
            path, = capture_forecasts(settings, sources=(source,))
            store_raw(tables, source, pd.read_parquet(path))
        except IngestionError as error:
            record(tables, "failures", f"{source}|{origin}", origin,
                   {"source": source, "status": "failed", "http_status": error.status})
    if configured("OPENWEATHER_API_KEY"):
        for source, fetch in (("openweather_current", fetch_current_weather), ("openweather_air", fetch_current_air)):
            try:
                reading = asdict(fetch(settings))
                reading["kind"] = str(reading["kind"])
                reading["aqi_scale"] = str(reading["aqi_scale"]) if reading["aqi_scale"] else ""
                store_raw(tables, source, pd.DataFrame([reading]))
            except (IngestionError, ConfigurationError) as error:
                record(tables, "failures", f"{source}|{origin}", origin,
                       {"source": source, "status": "failed", "http_status": getattr(error, "status", None)})
    if configured("AQICN_API_KEY"):
        try:
            fetch_station_air(settings)
        except (IngestionError, ConfigurationError) as error:
            record(tables, "failures", f"aqicn|{origin}", origin,
                   {"source": "aqicn", "status": "failed", "http_status": getattr(error, "status", None)})
    publish_operational_features(settings, tables, origin)
    mature(settings, tables, origin)
    return run(settings, tables, registry, origin)


def note_missed_issues(settings, tables, origin):
    """Record a bounded gap and resume current forecasting without backdating."""
    recent = tables.read_since("forecasts", int((origin - pd.Timedelta(days=7)).timestamp() * 1000))
    if recent.empty:
        return
    issue = pd.to_datetime(recent.loc[recent.city_id.eq(settings.city_id), "issue_time"], utc=True)
    if issue.eq(origin).any():
        return
    previous = issue.loc[issue.lt(origin)].max()
    if pd.notna(previous) and origin - previous > pd.Timedelta(hours=1):
        record(tables, "failures", f"schedule-gap|{settings.city_id}|{origin}", origin, {
            "source": "hourly_scheduler", "status": "resumed_after_gap", "origin": origin.isoformat(),
            "missing_hours": int((origin - previous) / pd.Timedelta(hours=1)) - 1,
        })


def store_raw(tables, source, data):
    """Preserve permitted normalized readings and provenance with stable SDK types."""
    if source.startswith("aqicn") or data.source.eq("aqicn_station").any():
        raise ValueError("Restricted AQICN readings cannot be stored")
    data = data.copy()
    for column in ("observation_time", "ingested_at", "issued_at", "available_at"):
        data[column] = pd.to_datetime(data[column], utc=True).dt.tz_localize(None)
    data["event_ms"] = data.ingested_at.astype("datetime64[ns]").astype("int64") // 1_000_000
    data["quality_flags"] = data.quality_flags.map(lambda values: json.dumps(list(values)))
    for field in Reading.__dataclass_fields__.values():
        if field.type == float or field.type == (float | None):
            data[field.name] = data[field.name].astype("float64")
    for column in ("aqi_scale", "station_id", "provider_values_json"):
        data[column] = data[column].fillna("")
    tables.upsert("raw_" + source, data, ["city_id", "source", "observation_time", "ingested_at"])


def publish_operational_features(settings, tables, origin):
    """Persist the live v1 feature contract and keep it separate from calendar models."""
    first = origin - pd.Timedelta(hours=max(LAGS) + 3)
    earliest_capture = first - pd.Timedelta(hours=settings.forecast_hours + 2)
    captures = []
    for source in (WEATHER_SOURCE, AIR_SOURCE):
        data = tables.read_since("raw_" + source, int(earliest_capture.timestamp() * 1000))
        if not data.empty:
            captures.append(data)
    raw = pd.concat(captures, ignore_index=True) if captures else pd.DataFrame(columns=["kind", "source"])
    if captures:
        for column in ("observation_time", "ingested_at", "available_at", "issued_at"):
            raw[column] = pd.to_datetime(raw[column], utc=True)
        raw["quality_flags"] = raw.quality_flags.map(json.loads)
    batch = build_features(raw, settings, first, origin)
    latest = batch.features.tail(1).assign(event_ms=int(origin.timestamp() * 1000))
    tables.upsert("operational_features", latest, ["city_id", "issue_time"])


def mature(settings, tables, origin):
    latest = origin.date() - timedelta(days=settings.history_lag_days)
    ledger = tables.read("forecasts")
    if ledger.empty:
        return
    remaining = ledger.loc[ledger.evaluation_status.eq("awaiting_reference"), "target_time"]
    dates = pd.to_datetime(remaining, utc=True).dt.date
    checked = events(tables, "reference_checks")
    checked_today = {item["date"] for item in checked if item.get("checked_on") == str(origin.date())}
    eligible = sorted({day for day in dates if day <= latest and str(day) not in checked_today})
    for day in eligible[:3]:
        try:
            observations = fetch_weather_history(settings, day, day) + fetch_air_history(settings, day, day)
        except IngestionError as error:
            record(tables, "failures", f"verify|{day}|{origin}", origin,
                   {"source": "reference", "status": "failed", "http_status": error.status})
            record(tables, "reference_checks", f"{day}|{origin.date()}", origin,
                   {"date": str(day), "checked_on": str(origin.date()), "matched": 0, "status": "failed"})
            continue
        rows = pd.DataFrame([asdict(row) for row in observations])
        start = pd.Timestamp(day, tz="UTC")
        aligned = align_hourly(rows, start, start + pd.Timedelta(hours=23),
                               city_id=settings.city_id, reference=True)
        count = match_reference(tables, aligned, origin)
        record(tables, "reference_checks", f"{day}|{origin.date()}", origin,
               {"date": str(day), "checked_on": str(origin.date()), "matched": count})


def training(settings, tables, registry):
    request = os.getenv("RETRAIN_REQUEST_ID") or ""
    if request and request != "manual" and any(item["request"] == request for item in events(tables, "training_runs")):
        return
    data, view = tables.read_training("calendar_reference")
    if data.empty:
        raise ValueError("Seed the permitted Hopsworks reference dataset first")
    for column in ("issue_time", "target_time"):
        data[column] = pd.to_datetime(data[column], utc=True)
    path = settings.artifact_dir / "cloud-training.parquet"
    write_parquet(data, path)
    version = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    destination = train(path, settings.artifact_dir / "registry" / version, 8)
    registry.publish(version, feature_view=view)
    metrics = pd.read_parquet(destination / "metrics.parquet")
    metrics["version"] = version
    tables.upsert("model_metrics", metrics, ["version", "split", "model", "metric", "lead"])
    explain(destination, settings.city_id, settings.timezone)
    explanations = pd.read_parquet(destination / "shap.parquet")
    tables.upsert("explanations", explanations, ["version", "metric", "lead", "feature"])
    comparison = pd.read_parquet(destination / "predictions.parquet")
    comparison = comparison.loc[comparison.split.eq("test") & comparison.lead_hours.eq(24)].copy()
    comparison["version"] = version
    tables.upsert("model_comparisons", comparison, ["version", "model", "issue_time", "lead_hours"])
    promote(tables, registry, version, settings.city_id, settings.timezone)
    record(tables, "training_runs", version, datetime.now(UTC), {"version": version, "request": request})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("seed", "hourly", "train"))
    parser.add_argument("--local", action="store_true", help="Run hourly ingestion and inference using local storage")
    args = parser.parse_args()
    if args.local and args.command != "hourly":
        parser.error("--local is available for hourly operation")
    settings = get_settings()
    with backends(settings, not args.local) as (tables, registry):
        if args.command == "seed":
            seed(settings, tables)
        elif args.command == "hourly":
            hourly(settings, tables, registry)
        else:
            training(settings, tables, registry)


if __name__ == "__main__":
    main()
