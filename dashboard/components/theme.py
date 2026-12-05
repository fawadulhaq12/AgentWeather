"""Design tokens shared by native widgets, CSS and Plotly."""
from html import escape
from pathlib import Path
import tomllib

import streamlit as st

ROOT = Path(__file__).resolve().parents[2]
with (ROOT / ".streamlit/config.toml").open("rb") as stream:
    NATIVE = tomllib.load(stream)["theme"]

FONT_STACK = "Source Sans 3, Source Sans Pro, system-ui, sans-serif"
PKT = "Asia/Karachi"
COLORS = {
    "page": NATIVE["backgroundColor"], "masthead": NATIVE["codeBackgroundColor"],
    "surface": NATIVE["secondaryBackgroundColor"], "hover": "#233A54",
    "text": NATIVE["textColor"], "strong": "#F0F5FF", "muted": "#AFC5DF",
    "border": NATIVE["borderColor"], "control-border": "#728AA5",
    "accent": NATIVE["primaryColor"], "info": NATIVE["blueColor"],
    "success": NATIVE["greenColor"], "warning": NATIVE["yellowColor"],
    "error": NATIVE["redColor"], "critical": NATIVE["violetColor"],
}
METRICS = {
    "temperature_c": ("Temperature", "°C"), "aqi_us_modeled": ("Modeled US AQI", ""),
    "precipitation_mm": ("Precipitation", "mm"), "rain_occurrence": ("Rain probability", "%"),
    "humidity_pct": ("Humidity", "%"), "uv_index": ("UV index", ""),
    "wind_speed_kmh": ("Wind speed", "km/h"), "wind_direction_deg": ("Wind direction", "°"),
}
METRIC_COLORS = {
    "temperature_c": "#F5A96D", "aqi_us_modeled": "#68CCB5", "precipitation_mm": "#69A9F0",
    "rain_mm": "#69A9F0", "rain_occurrence": COLORS["accent"], "humidity_pct": "#A2CCF4",
    "uv_index": "#F4C876", "wind_speed_kmh": "#A6B5FB", "wind_direction_deg": "#C5A8F7",
}
SERIES_COLORS = {
    "seasonal_naive": COLORS["muted"], "sarimax": METRIC_COLORS["uv_index"],
    "random_forest": COLORS["success"], "lstm": METRIC_COLORS["wind_direction_deg"],
    "rf_rain": COLORS["success"], "lstm_rain": METRIC_COLORS["wind_direction_deg"],
}
AQI_BANDS = (
    (0, 51, "Good", "#218C74"), (51, 101, "Moderate", "#D1AD52"),
    (101, 151, "Unhealthy for sensitive groups", "#E08A4D"),
    (151, 201, "Unhealthy", "#B04649"), (201, 301, "Very unhealthy", "#7147A8"),
    (301, float("inf"), "Hazardous", "#8C293C"),
)


def apply_theme():
    stylesheet = (ROOT / "dashboard/styles/theme.css").read_text(encoding="utf-8")
    tokens = "\n".join(f"--aw-{role}: {value};" for role, value in COLORS.items())
    radius = NATIVE["baseRadius"]
    st.html(f"<style>:root {{{tokens}\n--aw-font: {FONT_STACK};\n--aw-radius-control: {radius};}}\n{stylesheet}</style>")


def status(message, tone="info"):
    """Present state through native Streamlit status elements."""
    return {"info": st.info, "warning": st.warning, "error": st.error}[tone](message)


def badge(text, tone="info"):
    """Render a short labelled status with an approved semantic color."""
    safe_tone = tone if tone in ("info", "success", "warning", "error", "critical") else "info"
    st.html(f'<span class="aw-badge aw-{safe_tone}">{escape(text)}</span>')
