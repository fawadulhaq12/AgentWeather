"""Reproducible exploratory summaries and plots for local historical references."""
from datetime import date
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from statsmodels.graphics.tsaplots import plot_acf, plot_pacf

from config.settings import get_settings
from pipelines.backfill_pipeline import processed_path
from src.ingestion.historical_data import raw_path, read_history

UNITS = {
    "aqi_us_modeled": "US AQI", "temperature_c": "°C", "precipitation_mm": "mm",
    "rain_mm": "mm", "rain_occurrence": "0/1", "humidity_pct": "%",
    "uv_index": "index", "wind_speed_kmh": "km/h", "wind_direction_deg": "°",
    "pressure_hpa": "hPa", "pm25_ug_m3": "µg/m³", "pm10_ug_m3": "µg/m³",
    "co_ug_m3": "µg/m³", "no2_ug_m3": "µg/m³", "so2_ug_m3": "µg/m³", "o3_ug_m3": "µg/m³",
    "rain_probability_pct": "%", "aqi_waqi_station": "station index",
}

LABELS = {
    "aqi_us_modeled": "Modeled US AQI", "temperature_c": "Temperature",
    "precipitation_mm": "Total precipitation", "rain_mm": "Liquid rain",
    "rain_occurrence": "Rain occurrence", "humidity_pct": "Relative humidity",
    "uv_index": "UV index", "wind_speed_kmh": "Wind speed",
    "wind_direction_deg": "Wind direction", "pressure_hpa": "Surface pressure",
    "pm25_ug_m3": "PM2.5", "pm10_ug_m3": "PM10", "co_ug_m3": "CO", "no2_ug_m3": "NO₂",
    "so2_ug_m3": "SO₂", "o3_ug_m3": "O₃", "rain_probability_pct": "Provider rain probability",
    "aqi_waqi_station": "Station AQI",
}


def load_exploration(start: date, end: date) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, Path]:
    settings = get_settings()
    processed = processed_path(settings, start, end)
    raw = read_history(raw_path(settings), start, end)
    frame = pd.read_parquet(processed / "reference.parquet")
    cleaned = pd.read_parquet(processed / "reference_cleaned.parquet")
    output = settings.artifact_dir / "eda" / processed.parent.name / processed.name
    output.mkdir(parents=True, exist_ok=True)
    return raw, frame, cleaned, output


def metrics(frame: pd.DataFrame) -> pd.DataFrame:
    result = frame.reindex(columns=UNITS).copy()
    rain = result["rain_mm"]
    result["rain_occurrence"] = rain.gt(0).astype(float).where(rain.notna())
    return result


def coverage(frame: pd.DataFrame) -> pd.DataFrame:
    """Count non-null metrics over the expected UTC grid."""
    values = metrics(frame)
    records = []
    for field, unit in UNITS.items():
        mask = values[field].notna()
        physical = "rain_mm" if field == "rain_occurrence" else field
        column = f"{physical}__source"
        sources = ", ".join(sorted(frame.loc[mask, column].dropna().unique())) if column in frame else ""
        times = frame.loc[mask, "valid_hour"]
        records.append({
            "metric": field, "unit": unit, "source": sources,
            "available": int(mask.sum()), "missing": int((~mask).sum()),
            "missing_pct": float((~mask).mean() * 100),
            "first_utc": times.min(), "last_utc": times.max(),
        })
    return pd.DataFrame(records).set_index("metric")


def source_summary(raw: pd.DataFrame) -> pd.DataFrame:
    return raw.groupby(["source", "kind"]).agg(
        rows=("observation_time", "size"),
        first_utc=("observation_time", "min"),
        last_utc=("observation_time", "max"),
        unique_hours=("observation_time", "nunique"),
        first_capture=("ingested_at", "min"),
        last_capture=("ingested_at", "max"),
    )


def descriptive(values: pd.DataFrame) -> pd.DataFrame:
    """Summarize scalar metrics and report circular wind statistics separately."""
    scalar = values.drop(columns="wind_direction_deg").describe().T
    return scalar


def wind_summary(values: pd.DataFrame) -> tuple[str, float, float]:
    degrees = values["wind_direction_deg"].dropna() % 360
    radians = np.deg2rad(degrees)
    sine, cosine = np.sin(radians).mean(), np.cos(radians).mean()
    sectors = np.floor((degrees + 22.5) / 45).astype(int) % 8
    counts = sectors.value_counts()
    labels = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")
    return labels[int(counts.idxmax())], float(counts.max() / counts.sum()), float(np.hypot(sine, cosine))


def _label(field: str) -> str:
    return f"{LABELS[field]} ({UNITS[field]})"


def distributions(values: pd.DataFrame, *, boxplot: bool = False):
    columns = [field for field in UNITS if values[field].notna().any()]
    fig, axes = plt.subplots((len(columns) + 2) // 3, 3, figsize=(13, 2.6 * ((len(columns) + 2) // 3)))
    for ax, field in zip(axes.flat, columns):
        data = values[field].dropna()
        if boxplot:
            ax.boxplot(data, orientation="horizontal")
            ax.set_yticks([])
        else:
            bins = np.arange(-0.5, 2, 1) if field == "rain_occurrence" else (
                np.arange(0, 361, 15) if field == "wind_direction_deg" else 35
            )
            ax.hist(data, bins=bins, color="#276984")
        ax.set_xlabel(_label(field))
    for ax in list(axes.flat)[len(columns):]:
        ax.set_visible(False)
    fig.tight_layout()
    return fig


def timeseries(local: pd.DataFrame):
    fields = ["aqi_us_modeled", "temperature_c", "rain_mm", "humidity_pct", "uv_index", "wind_speed_kmh"]
    daily = local[fields].resample("D").mean()
    daily["rain_mm"] = local["rain_mm"].resample("D").sum(min_count=1)
    fig, axes = plt.subplots(3, 2, figsize=(13, 8), sharex=True)
    for ax, field in zip(axes.flat, fields):
        ax.plot(daily.index, daily[field], linewidth=0.7)
        ax.set_ylabel(_label(field))
    fig.tight_layout()
    return fig, daily


def calendar_patterns(local: pd.DataFrame):
    fields = ["temperature_c", "humidity_pct", "aqi_us_modeled", "rain_occurrence", "uv_index", "wind_speed_kmh"]
    hourly = local[fields].groupby(local.index.hour).mean()
    monthly = local[fields].resample("MS").mean()
    labels = local.index.month.map(
        {12: "DJF", 1: "DJF", 2: "DJF", 3: "MAM", 4: "MAM", 5: "MAM",
         6: "JJA", 7: "JJA", 8: "JJA", 9: "SON", 10: "SON", 11: "SON"}
    )
    seasonal = local[fields].groupby(labels).mean().reindex(["DJF", "MAM", "JJA", "SON"])
    fig, axes = plt.subplots(len(fields), 3, figsize=(14, 13))
    for (left, middle, right), field in zip(axes, fields):
        left.plot(hourly.index, hourly[field])
        middle.plot(monthly.index, monthly[field])
        right.bar(seasonal.index, seasonal[field], color="#276984")
        left.set_ylabel(_label(field))
    for ax, title in zip(axes[0], ["Local hour", "Local month", "Season"]):
        ax.set_title(title)
    for ax in axes[:, 1]:
        ax.tick_params(axis="x", labelrotation=30)
    fig.tight_layout()
    return fig, hourly, monthly, seasonal


def correlations(values: pd.DataFrame):
    columns = [key for key in UNITS if key not in ("wind_direction_deg",) and values[key].notna().any()]
    corr = values[columns].corr()
    fig, ax = plt.subplots(figsize=(11, 9))
    heat = ax.imshow(corr, cmap="RdBu_r", vmin=-1, vmax=1)
    ax.set_xticks(range(len(columns)), [LABELS[c] for c in columns], rotation=60, ha="right")
    ax.set_yticks(range(len(columns)), [LABELS[c] for c in columns])
    fig.colorbar(heat, ax=ax, label="Pearson r")
    fig.tight_layout()
    return fig, corr


def wind_rose(values: pd.DataFrame):
    wind = values[["wind_direction_deg", "wind_speed_kmh"]].dropna()
    dirs = (np.floor((wind["wind_direction_deg"] + 22.5) / 45).astype(int) % 8)
    bins = pd.cut(wind["wind_speed_kmh"], [0, 5, 10, 20, np.inf], right=False)
    table = pd.crosstab(dirs, bins, dropna=False).reindex(range(8), fill_value=0)
    table = table / len(wind) * 100
    fig, ax = plt.subplots(figsize=(6, 6), subplot_kw={"projection": "polar"})
    angles = np.arange(8) * np.pi / 4
    bottom = np.zeros(8)
    for interval in table.columns:
        ax.bar(angles, table[interval], width=np.pi / 4, bottom=bottom, label=f"{interval} km/h")
        bottom += table[interval].to_numpy()
    ax.set_theta_zero_location("N")
    ax.set_theta_direction(-1)
    ax.set_xticks(angles, ["N", "NE", "E", "SE", "S", "SW", "W", "NW"])
    ax.legend(loc="upper left", bbox_to_anchor=(1.1, 1))
    fig.tight_layout()
    return fig, table


def dependence(values: pd.DataFrame):
    fig, axes = plt.subplots(2, 2, figsize=(12, 6))
    stats = {}
    for (left, right), field in zip(axes, ("temperature_c", "aqi_us_modeled")):
        series = values[field]
        segments = list(series.dropna().groupby(series.isna().cumsum()))
        data = max((segment for _, segment in segments), key=len)
        if len(data) < 100:
            raise ValueError("ACF/PACF requires at least 100 consecutive valid hours")
        plot_acf(data, lags=48, ax=left, title=f"{LABELS[field]} ACF")
        plot_pacf(data, lags=48, ax=right, method="ywm", title=f"{LABELS[field]} PACF")
        stats[field] = {"hours": len(data), "acf_1h": float(data.autocorr(1)), "acf_24h": float(data.autocorr(24))}
    fig.tight_layout()
    return fig, stats


def relationships(values: pd.DataFrame):
    pairs = (("pm25_ug_m3", "aqi_us_modeled"), ("temperature_c", "humidity_pct"),
             ("precipitation_mm", "rain_mm"))
    fig, axes = plt.subplots(1, 3, figsize=(13, 4))
    for ax, (x, y) in zip(axes, pairs):
        ax.hexbin(values[x], values[y], gridsize=35, bins="log", mincnt=1)
        ax.set(xlabel=_label(x), ylabel=_label(y))
    fig.tight_layout()
    return fig


def quality_chart(cleaned: pd.DataFrame):
    counts = cleaned.filter(regex="__outlier$").sum().sort_values(ascending=False)
    counts.index = counts.index.str.replace("__outlier", "", regex=False)
    fig, ax = plt.subplots(figsize=(10, 4))
    counts.rename(index=LABELS).plot.bar(ax=ax, color="#ac5d3b")
    ax.set_ylabel("Flagged hours")
    fig.tight_layout()
    return fig, counts
