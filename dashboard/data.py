"""Read-only local and Hopsworks dashboard data loading."""
import pandas as pd

from config.settings import get_settings
from src.storage.feature_store import HopsworksTables, LocalTables, events
from src.storage.forecast_ledger import complete_issue
from src.storage.hopsworks_connection import connect_hopsworks, sdk_call

EVENTS = {"reports": "reports", "alerts": "alerts", "agents": "agent_decisions", "drift": "drift_events",
          "retraining": "retraining", "promotions": "active_models", "failures": "failures", "llm": "llm_calls",
          "alert_snapshots": "alert_snapshots"}


def latest_forecast(forecasts):
    if forecasts.empty:
        return forecasts
    frame = forecasts.copy()
    for name in ("issue_time", "target_time"):
        frame[name] = pd.to_datetime(frame[name], utc=True)
    for _, group in frame.sort_values("issue_time", ascending=False).groupby("run_id", sort=False):
        if complete_issue(group):
            return group
    return frame.iloc[:0]


def advisories_for(data, run_id, now):
    snapshot = next((item for item in reversed(data["alert_snapshots"]) if item["run_id"] == run_id), None)
    if snapshot is None:
        return []
    return [item for item in snapshot["alerts"]
            if pd.Timestamp(item.get("end_time", item["target_time"])) >= now.floor("h")]


def _read(tables):
    # Show the last week of delivery. Fall back to an older issue to expose stale state.
    cut = int((pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=7)).timestamp() * 1000)
    forecasts = tables.read_since("forecasts", cut)
    if forecasts.empty:
        forecasts = tables.read("forecasts")
    sources = []
    for group, label in (("raw_openmeteo_weather_forecast", "Open-Meteo weather"),
                         ("raw_openmeteo_cams_forecast", "Open-Meteo CAMS"),
                         ("raw_openweather_current", "OpenWeather current weather"),
                         ("raw_openweather_air", "OpenWeather air pollution")):
        capture = tables.read_since(group, cut)
        if not capture.empty:
            sources.append({"Provider": label,
                            "Captured (PKT)": pd.to_datetime(capture.ingested_at, utc=True).max().tz_convert("Asia/Karachi"),
                            "Latest valid hour (PKT)": pd.to_datetime(capture.observation_time, utc=True).max().tz_convert("Asia/Karachi")})
    return {"forecasts": forecasts, "metrics": tables.read("model_metrics"),
            "explanations": tables.read("explanations"), "comparisons": tables.read("model_comparisons"),
            "eda_daily": tables.read("reference_daily_summary"), "eda": {}, "sources": sources, "benchmark": {},
            **{label: events(tables, key)[-200:] for label, key in EVENTS.items()}}


def load_dashboard(cloud=False):
    settings = get_settings()
    if cloud:
        with connect_hopsworks(settings) as project:
            return _read(HopsworksTables(sdk_call("feature store", project.get_feature_store)))
    result = _read(LocalTables(settings.artifact_dir / "ledger"))
    manifests = sorted((settings.artifact_dir / "registry").glob("*/manifest.json"))
    if manifests:
        folder = manifests[-1].parent
        for key, name in [("metrics", "metrics.parquet"), ("explanations", "shap.parquet"),
                          ("comparisons", "predictions.parquet")]:
            if (folder / name).exists():
                result[key] = pd.read_parquet(folder / name)
        if not result["comparisons"].empty:
            frame = result["comparisons"]
            result["comparisons"] = frame.loc[frame.split.eq("test") & frame.lead_hours.eq(24)]
    for name in ("daily_timeseries", "histograms", "correlations", "wind_rose", "outliers", "calendar_patterns"):
        paths = sorted((settings.artifact_dir / "eda").rglob(f"{name}.png"))
        if paths:
            result["eda"][name.replace("_", " ").title()] = paths[-1]
    if result["eda"]:
        folder = next(iter(result["eda"].values())).parent
        reference = settings.processed_dir / folder.relative_to(settings.artifact_dir / "eda") / "reference.parquet"
        result["eda_reference"] = reference if reference.is_file() else None
    for table in ("weather_metrics", "rain_metrics", "precision_recall", "advisory_metrics"):
        path = settings.artifact_dir / "weather_benchmark" / f"{table}.parquet"
        if path.is_file():
            result["benchmark"][table] = pd.read_parquet(path)
    return result
