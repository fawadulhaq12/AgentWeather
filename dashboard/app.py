"""AgentWeather read-only dashboard."""
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd
import numpy as np
import plotly.express as px
import streamlit as st

from dashboard.data import advisories_for, latest_forecast, load_dashboard
from dashboard.components.cards import metric_cards
from dashboard.components.charts import make_plot, plot
from dashboard.components.eda import historical_charts
from dashboard.components.tables import data_table
from dashboard.components.theme import AQI_BANDS, COLORS, METRICS, PKT, SERIES_COLORS, apply_theme, status

st.set_page_config(page_title="AgentWeather · Islamabad", page_icon="🌤️", layout="wide")
apply_theme()


@st.cache_data(ttl=300, show_spinner=False)
def load(cloud):
    return load_dashboard(cloud)


def render():
    st.title("AgentWeather")
    st.caption("Islamabad, Pakistan · Asia/Karachi · 24-hour forecast")
    cloud = os.getenv("AGENTWEATHER_DASHBOARD_CLOUD", "").lower() == "true"
    try:
        with st.spinner("Reading forecasts and system records"):
            data = load(cloud)
    except Exception:
        status("The data store could not be read. Try again later or check the service configuration.", "error")
        st.stop()
    forecasts = data["forecasts"]
    latest = latest_forecast(forecasts)
    now = pd.Timestamp.now(tz="UTC")
    run_id = None
    if not latest.empty:
        origin = latest.issue_time.iloc[0]
        run_id = latest.run_id.iloc[0]
        latest = latest.copy()
        latest["local_hour"] = latest.target_time.dt.tz_convert(PKT)
        age = now - origin
        st.caption(f"Issuance {origin.tz_convert(PKT):%d %b %Y, %H:%M} PKT · Trained on modeled references")
        if age > pd.Timedelta(hours=2):
            status("Forecast is stale. A newer successful run is unavailable.", "warning")
        elif age < pd.Timedelta(0):
            status("Forecast preview for the upcoming hourly origin.")
    else:
        status("Forecasts will appear after the training and inference pipelines finish.")

    tabs = st.tabs(["Overview", "24-hour forecast", "Agent activity", "Analytics", "Explainability", "Monitoring", "System logs"])
    with tabs[0]:
        if not latest.empty:
            metric_cards(latest)
            st.caption("Cards show hour one. Current independent observations are unavailable in this view.")
        with st.expander("Provider freshness"):
            st.caption("Data source · Hopsworks Feature Store" if cloud else "Data source · Local Parquet")
            if data["sources"]:
                data_table(data["sources"], key="provider-freshness")
                st.caption("Capture times describe the provider feeds. This issue's models use calendar features.")
            else:
                st.caption("Recent provider capture timestamps are unavailable.")
        reports = data["reports"]
        if reports:
            st.subheader("Latest outlook")
            stamp = pd.Timestamp(reports[-1]["origin"]).tz_convert(PKT)
            st.caption(f"Report forecast window starts {stamp:%d %b %Y, %H:%M} PKT")
            st.write(reports[-1]["text"])
        current_alerts = advisories_for(data, run_id, now)
        st.subheader("Project screening advisories")
        if current_alerts:
            choices = {"public": "General public", "sensitive_groups": "Sensitive groups",
                       "outdoor_workers": "Outdoor workers"}
            audience = st.selectbox("Advisory audience", list(choices), format_func=choices.get)
            summary = pd.DataFrame(current_alerts)
            summary["Starts (PKT)"] = pd.to_datetime(summary.target_time, utc=True).dt.tz_convert(PKT)
            end = summary["end_time"] if "end_time" in summary else summary.target_time
            summary["Last flagged hour (PKT)"] = pd.to_datetime(end, utc=True).dt.tz_convert(PKT)
            summary["Precaution"] = summary.advisories.map(lambda item: item[audience])
            data_table(summary[["category", "severity", "Starts (PKT)", "Last flagged hour (PKT)", "Precaution"]],
                       key="current-advisories")
        elif not any(item["run_id"] == run_id for item in data["alert_snapshots"]):
            st.caption("Advisory screening is unavailable for the displayed issue.")
        else:
            st.caption("No active advisories in the stored forecast window.")
    with tabs[1]:
        if not latest.empty:
            key = st.selectbox("Forecast metric", list(METRICS), format_func=lambda name: METRICS[name][0])
            label, unit = METRICS[key]
            series = latest.loc[latest.metric.eq(key)].sort_values("lead_hours").copy()
            if key == "rain_occurrence":
                series["value"] *= 100
            chart = {"precipitation_mm": px.bar, "wind_direction_deg": px.scatter}.get(key, px.line)
            fig = make_plot(chart, series, metric=key, x="local_hour", y="value", title=label,
                            labels={"value": unit or label, "local_hour": "Valid time (PKT)"})
            fig.update_xaxes(tickformat="%d %b<br>%H:%M", nticks=8)
            if key == "aqi_us_modeled":
                for lo, hi, _, color in AQI_BANDS:
                    hi = hi if np.isfinite(hi) else max(500, float(series.value.max()))
                    fig.add_hrect(y0=lo, y1=hi, fillcolor=color, opacity=.18, line_width=0)
            plot(fig, key="forecast-series")
            table = latest.pivot(index="local_hour", columns="metric", values="value")
            table["rain_occurrence"] *= 100
            table = table.rename(columns={key: f"{label} ({unit})" if unit else label
                                          for key, (label, unit) in {**METRICS, "rain_mm": ("Liquid rain", "mm")}.items()})
            data_table(table.reset_index(), key="hourly-forecast", forecast=True)
            st.caption("Sources: Open-Meteo, ECMWF ERA5 and Copernicus CAMS. Model version and family by series:")
            data_table(latest[["metric", "model_family", "model_version"]].drop_duplicates(), key="forecast-versions")
    with tabs[2]:
        if data["agents"]:
            data_table(data["agents"], key="agent-executions")
        else:
            st.caption("No recorded agent executions.")
        if data["alerts"]:
            data_table(data["alerts"], key="advisory-history")
    with tabs[3]:
        model_metrics = data["metrics"]
        version = None
        if not model_metrics.empty:
            if "version" in model_metrics:
                version = st.selectbox("Evaluation model version", sorted(model_metrics.version.unique(), reverse=True))
                model_metrics = model_metrics.loc[model_metrics.version.eq(version)]
            horizon = st.slider("Evaluation lead (0 shows all)", 0, 24, 0)
            cohort = model_metrics.loc[model_metrics.split.eq("test") & model_metrics.lead.eq(horizon)]
            st.caption("Test scores describe modeled-reference agreement.")
            columns = ["model", "metric", "mae", "rmse", "r2", "n", "brier", "accuracy", "angular_mae"]
            data_table(cohort.reindex(columns=columns), key="model-evaluation")
        if not data["comparisons"].empty:
            comparisons = data["comparisons"].copy()
            if version is not None and "version" in comparisons:
                comparisons = comparisons.loc[comparisons.version.eq(version)]
            for prefix in ("reference", "predicted"):
                sine, cosine = f"{prefix}_wind_direction_sin", f"{prefix}_wind_direction_cos"
                if sine in comparisons and cosine in comparisons:
                    comparisons[f"{prefix}_wind_direction_deg"] = (
                        np.rad2deg(np.arctan2(comparisons[sine], comparisons[cosine])) % 360
                    ).where(np.hypot(comparisons[sine], comparisons[cosine]).gt(1e-6))
            metric = st.selectbox("Reference comparison", [key for key in METRICS if f"reference_{key}" in comparisons])
            plot(make_plot(px.scatter, comparisons, x=f"reference_{metric}", y=f"predicted_{metric}",
                           color="model", symbol="model", color_discrete_map=SERIES_COLORS,
                           title="Reference versus prediction",
                           labels={f"reference_{metric}": "Reference", f"predicted_{metric}": "Prediction"}),
                 key="reference-comparison")
        if data["eda"]:
            historical_charts(data["eda"], data.get("eda_reference"))
        elif not data["eda_daily"].empty:
            daily = data["eda_daily"].sort_values("local_date")
            metric = st.selectbox("Daily historical reference", ["temperature_c", "aqi_us_modeled", "uv_index",
                                                                  "rain_mm", "humidity_pct", "wind_speed_kmh"])
            label, unit = METRICS.get(metric, ("Rain total", "mm"))
            plot(make_plot(px.line, daily, metric=metric, x="local_date", y=metric, title=label,
                           labels={"local_date": "Islamabad local date", metric: unit or label}),
                 key="daily-reference")
            st.caption("Full local days only. Means for temperature, AQI, humidity and wind, peak UV and total rain.")
        else:
            st.caption("Historical EDA exports are unavailable in this environment.")
        benchmark = data["benchmark"]
        with st.expander("Experimental weather and rain benchmark"):
            if benchmark:
                st.caption("IFS experiment uses reconstructed run availability. Model selection used only development folds.")
                if "weather_metrics" in benchmark:
                    scores = benchmark["weather_metrics"]
                    field = st.selectbox("Experimental target", sorted(scores.metric.unique()))
                    data_table(scores.loc[scores.metric.eq(field) & scores.split.eq("test")],
                               key="experimental-scores")
                if "rain_metrics" in benchmark:
                    data_table(benchmark["rain_metrics"], key="rain-scores")
                if "precision_recall" in benchmark:
                    curves = benchmark["precision_recall"].query("split == 'test'")
                    plot(make_plot(px.line, curves, x="recall", y="precision", color="family",
                                   line_dash="family", color_discrete_map=SERIES_COLORS,
                                   title="IFS holdout precision–recall"), key="rain-curve")
                if "advisory_metrics" in benchmark:
                    st.caption("Advisory verification against modeled references per forecast hour")
                    data_table(benchmark["advisory_metrics"], key="advisory-scores")
            else:
                st.caption("Experimental artifacts are unavailable in this environment.")
    with tabs[4]:
        explanation = data["explanations"]
        if explanation.empty:
            st.caption("No precomputed model explanations are available.")
        else:
            if "version" in explanation:
                explain_version = st.selectbox("Explanation model version", sorted(explanation.version.unique(), reverse=True))
                explanation = explanation.loc[explanation.version.eq(explain_version)]
            metric = st.selectbox("Metric", sorted(explanation.metric.unique()), key="explain_metric")
            lead = st.slider("Forecast lead", 1, 24, 1)
            selection = explanation.loc[explanation.metric.eq(metric) & explanation.lead.eq(lead)]
            plot(make_plot(px.bar, selection.nlargest(10, "global_mean_absolute"), metric=metric,
                           x="global_mean_absolute", y="feature", title="Global importance"), key="global-shap")
            local = selection.loc[selection.latest_contribution.abs().nlargest(10).index].copy()
            local["Effect"] = np.where(local.latest_contribution < 0, "Lowers prediction", "Raises prediction")
            plot(make_plot(px.bar, local, x="latest_contribution", y="feature", color="Effect",
                           color_discrete_map={"Lowers prediction": COLORS["info"], "Raises prediction": COLORS["warning"]},
                           title="Contributions to the selected prediction"), key="local-shap")
            st.caption("TreeSHAP explains a fitted Random Forest. Global values summarize the validation sample at this lead.")
            if not selection.empty:
                example = selection.iloc[0]
                details = f"Local contributions apply to the validation forecast issued {example.issue_time}."
                if "base_value" in selection:
                    details += f" Base value {example.base_value:.3f}. Raw prediction {example.raw_prediction:.3f}."
                st.caption(details)
    with tabs[5]:
        for title, key in [("Drift events", "drift"), ("Retraining requests", "retraining"), ("Model promotions", "promotions")]:
            st.subheader(title)
            if data[key]:
                data_table(data[key], key=key)
            else:
                st.caption("No records available.")
    with tabs[6]:
        for title, key in [("Failures", "failures"), ("Report LLM requests", "llm")]:
            st.subheader(title)
            if data[key]:
                # Expose operational status only on the public view.
                visible = pd.DataFrame(data[key]).drop(columns=["prompt", "response"], errors="ignore")
                data_table(visible, key=key)
            else:
                st.caption("No records available.")


st.navigation([st.Page(render, title="AgentWeather", default=True)], position="hidden").run()
