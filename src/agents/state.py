"""Graph context carried between LangGraph nodes."""
from typing import Any, TypedDict

class RunState(TypedDict, total=False):
    settings: Any
    store: Any
    registry: Any
    issue_time: Any
    run_id: str
    forecasts: Any
    alerts: list
    new_alerts: bool
    report: str
    retraining_id: str | None
