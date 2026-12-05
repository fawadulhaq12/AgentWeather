"""Weather report generated from forecast aggregates and constrained Groq edits."""
from config.settings import configured
from src.storage.feature_store import events, record
from src.utils.llm_client import grounded_style

LABELS = {
    "temperature_c": ("Temperature", "°C"), "aqi_us_modeled": ("Modeled AQI", ""),
    "precipitation_mm": ("Hourly precipitation", "mm"), "rain_occurrence": ("Rain probability", "%"),
    "humidity_pct": ("Humidity", "%"), "uv_index": ("UV index", ""),
    "wind_speed_kmh": ("Wind speed", "km/h"),
}


def compose(frame, alarms, style="weather"):
    grouped = frame.groupby("metric").value
    paragraphs = {}
    for metric, (label, unit) in LABELS.items():
        values = grouped.get_group(metric).dropna()
        factor = 100 if metric == "rain_occurrence" else 1
        paragraphs[metric] = f"{label} ranges from {values.min()*factor:.1f} to {values.max()*factor:.1f} {unit}.".replace(" .", ".")
    direction = grouped.get_group("wind_direction_deg").dropna()
    wind = f" The first available wind direction is {direction.iloc[0]:.0f}°." if len(direction) else " Wind direction is unavailable."
    order = list(paragraphs)
    if style == "air":
        order.remove("aqi_us_modeled")
        order.insert(0, "aqi_us_modeled")
    text = "Islamabad’s 24-hour outlook. " + " ".join(paragraphs[key] for key in order) + wind
    if alarms:
        counts = {}
        for alert in alarms:
            category = alert["category"]
            counts[category] = counts.get(category, 0) + 1
        categories = ", ".join(f"{count} {name.replace('_', ' ')}" for name, count in sorted(counts.items()))
        text += f" Project screening identified {len(alarms)} advisory episodes ({categories}). Check official local updates."
    return text + " Estimates were trained against modeled references. Local conditions may vary."


def report(state):
    store, origin = state["store"], state["issue_time"]
    local_day = str(origin.tz_convert(state["settings"].timezone).date())
    previous = [item for item in events(store, "reports") if item["origin"] <= origin.isoformat()]
    if previous and previous[-1]["local_day"] == local_day and not state.get("new_alerts"):
        return {"report": previous[-1]["text"]}
    fallback = compose(state["forecasts"], state["alerts"])
    if configured("GROQ_API_KEY"):
        style, call = grounded_style(state["settings"], fallback)
    else:
        style, call = "weather", {"status": "unconfigured", "fallback": True, "latency_ms": 0}
    text = compose(state["forecasts"], state["alerts"], style)
    record(store, "llm_calls", state["run_id"], origin, {
        "agent": "report", "run_id": state["run_id"], "origin": origin.isoformat(), **call,
    })
    record(store, "reports", state["run_id"], origin, {
        "run_id": state["run_id"], "local_day": local_day, "origin": origin.isoformat(), "text": text,
    })
    return {"report": text}
