"""Render dashboard error and cold start states without external calls."""
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import plotly.express as px
import streamlit as st
from streamlit.testing.v1 import AppTest

from dashboard import data
from dashboard.components.charts import make_plot
from dashboard.components.tables import data_table
from dashboard.components.theme import COLORS, METRIC_COLORS, NATIVE

APP = Path(__file__).resolve().parents[1] / "dashboard/app.py"


def test_dashboard_cold_start(tmp_path, monkeypatch):
    monkeypatch.setenv("ARTIFACT_DIR", str(tmp_path))
    monkeypatch.setenv("AGENTWEATHER_DASHBOARD_CLOUD", "false")
    app = AppTest.from_file(str(APP), default_timeout=20).run()
    assert not app.exception and len(app.tabs) == 7
    assert any("Forecasts will appear" in item.value for item in app.info)
    assert any("Local Parquet" in item.value for item in app.caption)


def test_dashboard_redacts_store_error(monkeypatch):
    st.cache_data.clear()

    def failed(*_args):
        raise RuntimeError("private_credential_fixture")
    monkeypatch.setattr(data, "load_dashboard", failed)
    app = AppTest.from_file(str(APP), default_timeout=20).run()
    assert not app.exception
    assert len(app.error) == 1 and "could not be read" in app.error[0].value
    assert "private_credential_fixture" not in app.error[0].value


def _luminance(color):
    components = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4
              for value in components]
    return sum(value * coefficient for value, coefficient in zip(linear, (0.2126, 0.7152, 0.0722), strict=True))


def test_theme_text_and_semantic_contrast():
    assert st.get_option("theme.backgroundColor") == NATIVE["backgroundColor"]
    assert st.get_option("theme.dataframeHeaderBackgroundColor") == COLORS["surface"]
    for base in ("page", "masthead", "surface", "hover"):
        for role in ("text", "strong", "muted", "accent", "info", "warning", "error", "success", "critical"):
            levels = sorted((_luminance(COLORS[base]), _luminance(COLORS[role])))
            assert (levels[1] + 0.05) / (levels[0] + 0.05) >= 4.5, (base, role)


def test_control_outline_contrast():
    outline = _luminance(COLORS["control-border"])
    for surface in ("page", "masthead", "surface", "hover"):
        assert (outline + 0.05) / (_luminance(COLORS[surface]) + 0.05) >= 3, surface


def test_dashboard_components_preserve_numeric_data():
    frame = pd.DataFrame({"local_hour": [pd.Timestamp("2026-12-05T08:00Z")], "Precipitation (mm)": [0.1234]})
    expected = frame.copy()
    with patch("dashboard.components.tables.st.dataframe") as native:
        data_table(frame, key="hourly-forecast", forecast=True)
    assert native.call_args.args[0]["Precipitation (mm)"].iloc[0] == 0.1234
    assert native.call_args.kwargs["column_config"]["local_hour"]["type_config"]["timezone"] == "Asia/Karachi"
    assert native.call_args.kwargs["alt"] == "Hourly forecast"
    pd.testing.assert_frame_equal(frame, expected)
    chart = make_plot(px.line, frame, metric="precipitation_mm", x="local_hour", y="Precipitation (mm)")
    assert chart.layout.template.layout.plot_bgcolor == COLORS["surface"]
    assert chart.data[0].line.color == METRIC_COLORS["precipitation_mm"]
    assert chart.data[0].y[0] == 0.1234
