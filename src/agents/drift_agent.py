"""Monitor feature or error cohorts without mixing observation sources."""
import pandas as pd
import yaml

from config.settings import ROOT
from src.monitoring.data_drift import compare
from src.monitoring.model_drift import score
from src.storage.feature_store import events, record, record_many


def detect(state):
    store, origin = state["store"], state["issue_time"]
    previous = events(store, "drift_events", since=origin - pd.Timedelta(hours=2))
    active_requests = events(store, "retraining")
    finished = {row["request"] for row in events(store, "training_runs") if row.get("request")}
    limits = yaml.safe_load((ROOT / "config" / "alert_thresholds.yaml").read_text(encoding="utf-8"))["drift"]
    checks = []
    data = store.read("feature_monitoring")
    if not data.empty:
        issue = pd.to_datetime(data.issue_time, utc=True)
        recent = data.cohort.eq("recent") & issue.le(origin) & issue.gt(origin - pd.Timedelta(days=35))
        data = data.loc[data.cohort.eq("training") | recent]
        for metric, group in data.groupby("metric"):
            # Compare the same hour/season/product. Snapshots must carry their own cohort.
            for cohort, sample in group.groupby(["source", "local_hour", "season"]):
                live = sample.loc[sample.cohort.eq("recent")]
                if live.empty:
                    continue
                value = compare(sample.loc[sample.cohort.eq("training"), "value"],
                                live["value"],
                                minimum=limits["minimum_feature_samples"])
                evidence = pd.to_datetime(live.issue_time, utc=True).max().isoformat()
                checks.append(("/".join(map(str, (metric, *cohort))), "data", value, limits["ks_threshold"],
                               {"evidence_through": evidence}))
    ledger = store.read("forecasts")
    # A historical replay cannot use reference matches recorded after that issue.
    matured = ledger.iloc[:0]
    if not ledger.empty and "reference_matched_at" in ledger:
        matched_at = pd.to_datetime(ledger.reference_matched_at, utc=True, errors="coerce")
        matured = ledger.loc[ledger.evaluation_status.eq("modeled_reference") & matched_at.le(origin)]
    if not matured.empty:
        for (metric, version, family), sample in matured.groupby(["metric", "model_version", "model_family"]):
            _, _, artifact = state["registry"].bundle(version)
            path = artifact / "metrics.parquet"
            if not path.exists():
                continue
            valid = pd.read_parquet(path)
            direction = metric == "wind_direction_deg"
            valid = valid.loc[valid.split.eq("validation") & valid.model.eq(family)
                              & valid.metric.eq("wind_direction_sin" if direction else metric)].set_index("lead")
            sample = sample.loc[pd.to_datetime(sample.target_time, utc=True) < origin].sort_values("target_time").tail(168)
            difference = sample.value-sample.reference_value
            errors = ((difference + 180) % 360 - 180).abs() if direction else difference.abs()
            ratio = score(errors, sample.lead_hours.map(valid.angular_mae if direction else valid.mae),
                          minimum=limits["minimum_error_samples"])
            evidence = pd.to_datetime(sample.target_time, utc=True).max()
            checks.append((metric, "model", ratio, limits["error_ratio_threshold"],
                           {"model_version": version, "model_family": family,
                            "evidence_through": None if pd.isna(evidence) else evidence.isoformat()}))
    older_requests = [r for r in active_requests if pd.Timestamp(r["origin"]) <= origin]
    pending = [r for r in older_requests if r["id"] not in finished
               and origin - pd.Timestamp(r["origin"]) < pd.Timedelta(hours=limits["request_ttl_hours"])]
    request = pending[-1]["id"] if pending else None
    if not any(check[1] == "data" for check in checks):
        checks.append(("all", "data", None, limits["ks_threshold"], {}))
    if not any(check[1] == "model" for check in checks):
        checks.append(("all", "model", None, limits["error_ratio_threshold"], {}))
    entries = []
    cooled = not older_requests or origin-pd.Timestamp(older_requests[-1]["origin"]) >= pd.Timedelta(hours=limits["cooldown_hours"])
    for metric, kind, value, threshold, metadata in checks:
        flagged = value is not None and value > threshold
        scope = f"{kind}|{metric}|{metadata.get('model_version', '')}|{metadata.get('model_family', '')}"
        evidence = metadata.get("evidence_through")
        relevant = [item for item in older_requests if item.get("scope") == scope and item.get("evidence_through")]
        new_evidence = evidence and (not relevant or pd.Timestamp(evidence) > pd.Timestamp(relevant[-1]["evidence_through"]))
        prior = [r for r in previous if r["metric"] == metric and r["type"] == kind
                 and r.get("model_version") == metadata.get("model_version")
                 and r.get("model_family") == metadata.get("model_family")
                 and pd.Timestamp(r["origin"]) < origin]
        if flagged and prior and prior[-1]["detected"] and cooled and new_evidence and request is None:
            request = f"drift-{origin:%Y%m%dT%H%MZ}"
            record(store, "retraining", request, origin, {
                "id": request, "origin": origin.isoformat(), "metric": metric,
                "evidence_through": evidence, "scope": scope,
            })
        data = {"origin": origin.isoformat(), "metric": metric, "type": kind, "score": value, "threshold": threshold,
                "detected": flagged, "status": "insufficient" if value is None else "scored",
                "retraining_id": request, **metadata}
        entries.append((f"{origin}|{scope}", data))
    record_many(store, "drift_events", origin, entries)
    return {"retraining_id": request}
