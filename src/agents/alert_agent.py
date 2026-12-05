"""Deterministic project screening rules using trained forecast values."""
from pathlib import Path

import pandas as pd
import yaml

from src.storage.feature_store import events, record, record_many

RULES = {
    "aqi_us_modeled": ("aqi", {"sensitive_groups": (">=", "advisory"), "unhealthy": (">=", "warning"),
                              "very_unhealthy": (">=", "severe"), "hazardous": (">=", "critical")}),
    "temperature_c": ("temperature", {"heat_warning": (">=", "warning"), "extreme_heat": (">=", "severe"),
                                      "cold_warning": ("<=", "advisory")}),
    "precipitation_mm": ("precipitation", {"heavy_rain_mm_per_hour": (">=", "warning")}),
    "rain_occurrence": ("precipitation", {"high_probability_percent": (">=", "advisory")}),
    "humidity_pct": ("humidity", {"high_percent": (">=", "advisory"), "low_percent": ("<=", "advisory")}),
    "uv_index": ("uv_index", {"high": (">=", "advisory"), "very_high": (">=", "warning"), "extreme": (">=", "severe")}),
    "wind_speed_kmh": ("wind", {"strong_kmh": (">=", "warning"), "severe_kmh": (">=", "severe")}),
}
PRECAUTIONS = {
    "aqi": ("Check official air-quality updates.", "Reduce prolonged outdoor exertion if affected.", "Review exposure and rest breaks."),
    "temperature": ("Plan for outdoor temperature changes.", "Limit extended exposure when practical.", "Review rest breaks and protective clothing."),
    "precipitation": ("Check local road conditions before travel.", "Prefer sheltered routes.", "Prepare weather protection and review site access."),
    "humidity": ("Monitor outdoor comfort.", "Take breaks if uncomfortable.", "Review rest breaks and working conditions."),
    "uv_index": ("Seek shade and use sun protection.", "Limit direct midday exposure.", "Plan shaded breaks and sun protection."),
    "wind": ("Secure loose outdoor items.", "Use sheltered routes where practical.", "Check the site wind safety policy."),
}
RANK = {"advisory": 0, "warning": 1, "severe": 2, "critical": 3}
HOUR = pd.Timedelta(hours=1)


def screen(frame, config):
    alerts = []
    for row in frame.itertuples(index=False):
        if row.metric not in RULES:
            continue
        category, thresholds = RULES[row.metric]
        value = row.value * 100 if row.metric == "rain_occurrence" else row.value
        matches = []
        for rule, (op, severity) in thresholds.items():
            threshold = config[category][rule]
            if (value >= threshold if op == ">=" else value <= threshold):
                matches.append((severity, rule, threshold))
        if matches:
            severity, rule, threshold = max(matches, key=lambda r: RANK[r[0]])
            key = f"{row.city_id}|{row.target_time.isoformat()}|{category}|{rule}"
            alerts.append({"key": key, "city_id": row.city_id, "category": category, "severity": severity, "rule": rule,
                           "threshold": threshold, "metric": row.metric, "forecast": round(float(value), 2),
                           "target_time": row.target_time.isoformat(),
                           "advisories": dict(zip(("public", "sensitive_groups", "outdoor_workers"), PRECAUTIONS[category]))})
    return list({item["key"]: item for item in alerts}.values())


def signature(item):
    direction = "low" if item["rule"] in {"cold_warning", "low_percent"} else "high"
    return item.get("city_id"), item["category"], item.get("metric", item["category"]), direction


def group_advisories(hourly):
    """Coalesce adjacent hours and retain the strongest rule and peak value."""
    grouped = []
    for item in sorted(hourly, key=lambda row: (signature(row), row["target_time"])):
        hour = pd.Timestamp(item["target_time"])
        if (grouped and signature(item) == signature(grouped[-1])
                and hour == pd.Timestamp(grouped[-1]["end_time"]) + HOUR):
            event = grouped[-1]
            event["end_time"] = item["target_time"]
            event["hours"] += 1
            peak = min if signature(item)[-1] == "low" else max
            event["forecast"] = peak(event["forecast"], item["forecast"])
            if RANK[item["severity"]] > RANK[event["severity"]]:
                event.update({field: item[field] for field in ("severity", "rule", "threshold")})
        else:
            grouped.append({**item, "end_time": item["target_time"], "hours": 1})
    return sorted(grouped, key=lambda row: (row["target_time"], -RANK[row["severity"]], row["key"]))


def continues(previous, current):
    return (signature(previous) == signature(current)
            and RANK[previous["severity"]] >= RANK[current["severity"]]
            and pd.Timestamp(previous.get("end_time", previous["target_time"])) + HOUR
            >= pd.Timestamp(current["target_time"])
            and pd.Timestamp(current["end_time"]) + HOUR >= pd.Timestamp(previous["target_time"]))


def alerts(state):
    path = Path(__file__).resolve().parents[2] / "config" / "alert_thresholds.yaml"
    results = group_advisories(screen(state["forecasts"], yaml.safe_load(path.read_text(encoding="utf-8"))))
    store, origin = state["store"], state["issue_time"]
    run_id = state["run_id"]
    city_id = state["forecasts"].city_id.iloc[0]
    history = events(store, "alerts", since=origin - pd.Timedelta(days=2))
    seen = {item["key"]: item for item in history}
    snapshots = events(store, "alert_snapshots", since=origin - pd.Timedelta(days=2))
    predecessors = [snap for snap in snapshots if pd.Timestamp(snap["origin"]) <= origin
                    and snap.get("city_id", city_id) == city_id]
    prior = predecessors[-1]["alerts"] if predecessors else []
    novel = []
    used = set()
    for item in results:
        continuation = next((old for old in prior if old["key"] not in used and continues(old, item)), None)
        if continuation is not None:
            item["key"] = continuation["key"]
        elif item["key"] in seen and seen[item["key"]].get("first_run_id") != run_id:
            item["key"] += f"|{run_id}"
        used.add(item["key"])
        if item["key"] not in seen:
            novel.append(item)
    record_many(store, "alerts", origin, [(item["key"], {**item, "first_run_id": run_id}) for item in novel])
    # Persist the full issue view, including an empty forecast advisory list.
    record(store, "alert_snapshots", run_id, origin, {
        "run_id": run_id, "city_id": city_id, "origin": origin.isoformat(), "alerts": results,
    })
    report_exists = any(item.get("run_id") == run_id or pd.Timestamp(item["origin"]) == origin
                        for item in events(store, "reports"))
    # On a retry, a new alert may already be persisted while the report is still absent.
    needs_report = bool(novel) or any(item.get("first_run_id") == run_id for item in history)
    return {"alerts": results, "new_alerts": needs_report and not report_exists}
