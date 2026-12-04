"""Starter Streamlit dashboard; live data integration is pending."""
import streamlit as st

st.set_page_config(page_title="AgentWeather", page_icon="🌤️", layout="wide")
st.title("AgentWeather")
st.caption("24-hour weather and air-quality forecasting")
st.info("Project scaffold: connect the feature store and forecasting pipelines to display real results.")
