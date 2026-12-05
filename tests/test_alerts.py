"""Regression checks for persisted advisories and report recovery."""
import pandas as pd

from dashboard.data import advisories_for
from src.agents.alert_agent import alerts
from src.storage.feature_store import LocalTables, events, record


def test_advisory_clears_on_new_issue_and_pending_report_can_retry(tmp_path):
    store = LocalTables(tmp_path)
    origin = pd.Timestamp("2026-12-05T02:00:00Z")
    target = origin + pd.Timedelta(hours=2)
    frame = pd.DataFrame([{"city_id": "test", "target_time": target, "metric": "aqi_us_modeled", "value": 180.0}])
    state = {"store": store, "issue_time": origin, "run_id": "first", "forecasts": frame}
    assert alerts(state)["new_alerts"]
    assert alerts(state)["new_alerts"]  # The first report has not been persisted.
    record(store, "reports", "first", origin, {"origin": origin.isoformat(), "run_id": "first"})
    assert not alerts(state)["new_alerts"]
    next_time = origin + pd.Timedelta(hours=1)
    next_state = {**state, "issue_time": next_time, "run_id": "second", "forecasts": frame.assign(value=50)}
    assert not alerts(next_state)["alerts"]
    view = {"alert_snapshots": events(store, "alert_snapshots")}
    assert len(advisories_for(view, "first", origin)) == 1
    assert advisories_for(view, "second", next_time) == []
    assert len(events(store, "alerts")) == 1
