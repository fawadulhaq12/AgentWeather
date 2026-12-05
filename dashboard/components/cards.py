"""Dashboard metric cards and textual status labels."""
import pandas as pd
import streamlit as st

from dashboard.components.theme import AQI_BANDS, METRICS, badge

SUMMARY_METRICS = ("temperature_c", "aqi_us_modeled", "precipitation_mm",
                   "humidity_pct", "uv_index", "wind_speed_kmh")
AQI_TONES = ("success", "info", "warning", "error", "critical", "critical")


def metric_cards(forecast):
    for card, metric in zip(st.columns(len(SUMMARY_METRICS)), SUMMARY_METRICS, strict=True):
        label, unit = METRICS[metric]
        rows = forecast.loc[forecast.metric.eq(metric)].sort_values("lead_hours")
        value = rows.value.iloc[0] if not rows.empty else None
        with card:
            card.metric(label, f"{value:.1f} {unit}".rstrip() if pd.notna(value) else "Unavailable")
            if metric == "aqi_us_modeled" and pd.notna(value):
                for (low, high, category, _), tone in zip(AQI_BANDS, AQI_TONES, strict=True):
                    if low <= value < high:
                        badge(category, tone)
                        break
