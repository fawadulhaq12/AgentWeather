"""Native data grids with consistent number and local-time formatting."""
import pandas as pd
import streamlit as st

from dashboard.components.theme import PKT

LOCAL_TIME = "D MMM YYYY, HH:mm"
TIMESTAMP_FIELDS = {"origin", "issue_time", "target_time", "end_time", "local_hour", "evidence_through"}
SCORE_FIELDS = {"mae", "rmse", "brier", "r2", "angular_mae", "pr_auc", "score", "threshold"}
RATIO_FIELDS = {"accuracy", "precision", "recall", "f1", "false_alarm_rate"}


def data_table(frame, *, key=None, forecast=False):
    """Format display copies and retain native sorting and scrolling."""
    display = pd.DataFrame(frame).copy()
    columns = {}
    for name in display.columns:
        if name in TIMESTAMP_FIELDS or isinstance(display[name].dtype, pd.DatetimeTZDtype):
            display[name] = pd.to_datetime(display[name], utc=True, errors="coerce")
            label = "Forecast valid time (PKT)" if name == "local_hour" else name
            columns[name] = st.column_config.DatetimeColumn(label, format=LOCAL_TIME, timezone=PKT)
        elif pd.api.types.is_numeric_dtype(display[name]):
            if name in RATIO_FIELDS:
                columns[name] = st.column_config.NumberColumn(format="percent")
            elif name in SCORE_FIELDS:
                columns[name] = st.column_config.NumberColumn(format="%.3f")
            elif forecast:
                columns[name] = st.column_config.NumberColumn(format="%.1f")
    label = key.replace("-", " ").replace("_", " ").capitalize() if key else "AgentWeather data"
    return st.dataframe(display, width="stretch", hide_index=True, column_config=columns, row_height=36,
                        key=key, alt=label)
