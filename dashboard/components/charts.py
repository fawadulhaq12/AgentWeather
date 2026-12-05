"""Shared Plotly surfaces, geometry and metric colors."""
import plotly.graph_objects as go
import streamlit as st

from dashboard.components.theme import COLORS, FONT_STACK, METRIC_COLORS

PLOT_THEME = go.layout.Template(layout={
    "paper_bgcolor": COLORS["surface"], "plot_bgcolor": COLORS["surface"],
    "font": {"family": FONT_STACK, "size": 14, "color": COLORS["text"]},
    "title": {"font": {"size": 18, "weight": 650}, "x": 0},
    "colorway": list(dict.fromkeys(METRIC_COLORS.values())),
    "hoverlabel": {"bgcolor": COLORS["masthead"], "bordercolor": COLORS["border"],
                   "font": {"color": COLORS["strong"]}},
    "modebar": {"bgcolor": COLORS["surface"], "color": COLORS["muted"], "activecolor": COLORS["accent"]},
    "xaxis": {"gridcolor": COLORS["border"], "zerolinecolor": COLORS["border"], "automargin": True},
    "yaxis": {"gridcolor": COLORS["border"], "zerolinecolor": COLORS["border"], "automargin": True},
    "polar": {"bgcolor": COLORS["surface"],
              "radialaxis": {"gridcolor": COLORS["border"], "linecolor": COLORS["border"]},
              "angularaxis": {"gridcolor": COLORS["border"], "linecolor": COLORS["border"]}},
    "height": 340,
    "margin": {"l": 20, "r": 20, "t": 54, "b": 28},
    "legend": {"orientation": "h", "y": -0.22, "x": 0, "font": {"size": 13}},
})


def make_plot(factory, frame, *, metric=None, **kwargs):
    if metric:
        kwargs["color_discrete_sequence"] = [METRIC_COLORS.get(metric, COLORS["accent"])]
    return factory(frame, template=PLOT_THEME, **kwargs)


def plot(figure, *, key=None):
    """Render the supplied chart without injecting a competing client theme."""
    figure.update_layout(template=PLOT_THEME)
    return st.plotly_chart(figure, theme=None, width="stretch", key=key,
                           config={"displaylogo": False, "responsive": True, "scrollZoom": False})
