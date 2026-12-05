"""One LangGraph workflow with persisted outcomes."""
from langgraph.graph import END, START, StateGraph

from src.agents.alert_agent import alerts
from src.agents.drift_agent import detect
from src.agents.forecast_agent import forecast
from src.agents.report_agent import report
from src.agents.state import RunState
from src.storage.feature_store import record


def _tracked(name, node):
    def wrapped(state):
        try:
            result = node(state)
        except Exception as error:
            record(state["store"], "failures", f"{state['run_id']}|{name}", state["issue_time"],
                   {"agent": name, "status": "failed", "error_type": type(error).__name__})
            raise
        record(state["store"], "agent_decisions", f"{state['run_id']}|{name}", state["issue_time"],
               {"run_id": state["run_id"], "agent": name, "status": "ok", "origin": state["issue_time"].isoformat(),
                "outputs": sorted(result), "action": {"forecast": "store predictions", "alerts": "screen fixed rules",
                "report": "render report", "drift": "evaluate available drift evidence"}[name]})
        return result
    return wrapped


def build_graph():
    graph = StateGraph(RunState)
    chain = [("forecast", forecast), ("alerts", alerts), ("report", report), ("drift", detect)]
    for name, node in chain:
        graph.add_node(name, _tracked(name, node))
    for first, second in zip([START, *[n for n, _ in chain]], [*[n for n, _ in chain], END]):
        graph.add_edge(first, second)
    return graph.compile()
