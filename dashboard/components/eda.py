"""Render historical exports using the same local styles as forecast plots."""
import pandas as pd
import plotly.express as px
import streamlit as st

from dashboard.components.charts import make_plot, plot
from dashboard.components.theme import COLORS, METRICS, METRIC_COLORS


def _label(name):
    return "Liquid rain (mm)" if name == "rain_mm" else METRICS.get(name, (name.replace("_", " ").title(), ""))[0]


def _metric_chart(frame, x, title, x_label):
    columns = [column for column in frame.columns if column != x]
    metric = st.selectbox("Historical metric", columns, format_func=_label, key=f"historical-{title}")
    display = frame.copy()
    label, unit = METRICS.get(metric, (_label(metric), ""))
    if metric == "rain_occurrence":
        display[metric] *= 100
    return make_plot(px.line, display, metric=metric, x=x, y=metric, title=title,
                     labels={x: x_label, metric: f"{label} ({unit})" if unit else label})


def _historical_plot(name, folder, reference_path):
    if name == "Histograms":
        if reference_path is None:
            return None
        options = [field for field in METRICS if field != "rain_occurrence"] + ["rain_mm"]
        metric = st.selectbox("Distribution metric", options, format_func=_label)
        values = pd.read_parquet(reference_path, columns=[metric])
        return make_plot(px.histogram, values, metric=metric, x=metric, title=f"{_label(metric)} distribution",
                         labels={metric: _label(metric)})
    if name == "Calendar Patterns":
        period = st.selectbox("Aggregation", ["Local hour", "Month"])
        path = folder / ("hourly.csv" if period == "Local hour" else "monthly.csv")
        x_label = "Hour of day (PKT)" if period == "Local hour" else "Month (PKT)"
    else:
        stem = {"Daily Timeseries": "daily", "Correlations": "correlations",
                "Wind Rose": "wind_rose", "Outliers": "outliers"}[name]
        path = folder / f"{stem}.csv"
        x_label = "Date (PKT)"
    if not path.is_file():
        return None
    if name in {"Daily Timeseries", "Calendar Patterns"}:
        return _metric_chart(pd.read_csv(path), "valid_hour", name, x_label)
    values = pd.read_csv(path, index_col=0)
    if name == "Correlations":
        values = values.rename(columns=_label, index=_label)
        return px.imshow(values, zmin=-1, zmax=1, aspect="auto",
                         color_continuous_scale=[COLORS["info"], COLORS["surface"], COLORS["warning"]],
                         title="Reference correlations", labels={"color": "Correlation"})
    if name == "Outliers":
        rows = values.rename_axis("Metric").reset_index()
        rows["Metric"] = rows["Metric"].map(_label)
        return make_plot(px.bar, rows, x="flagged_hours", y="Metric", orientation="h",
                         title="Flagged reference hours", labels={"flagged_hours": "Hours"})
    rows = values.reset_index().melt(id_vars="wind_direction_deg", var_name="Wind speed (km/h)", value_name="Share (%)")
    return make_plot(px.bar_polar, rows, r="Share (%)", theta="wind_direction_deg", color="Wind speed (km/h)",
                     color_discrete_sequence=[METRIC_COLORS[name] for name in ("humidity_pct", "wind_speed_kmh",
                                                                            "wind_direction_deg", "uv_index")],
                     start_angle=90, direction="clockwise", title="Reference wind rose")


def historical_charts(exports, reference_path):
    name = st.selectbox("Historical analysis", list(exports))
    original = exports[name]
    figure = _historical_plot(name, original.parent, reference_path)
    if figure is not None:
        plot(figure, key="historical-chart")
    else:
        st.caption("The interactive source is unavailable. The original chart is available for download.")
    st.download_button("Download original chart", data=original.read_bytes(), file_name=original.name,
                       mime="image/png", key="historical-download")
