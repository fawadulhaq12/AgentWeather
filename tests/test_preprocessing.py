"""Point-in-time alignment, cleaning and exact targets on in-memory examples."""
import numpy as np
import pandas as pd
import pytest

from src.features.alignment import align_hourly, utc_column
from src.features.cleaning import flag_outliers, impute_causally, validate_measurements
from src.features.targets import make_targets

START = pd.Timestamp("2024-01-01T00:00Z")


def row(hour=0, *, source="openmeteo_era5", kind="reanalysis", available=None, issued=None, **values):
    stamp = START + pd.Timedelta(hours=hour)
    return {
        "city_id": "test-city", "observation_time": stamp, "source": source, "kind": kind,
        "aqi_scale": None, "ingested_at": available, "available_at": available,
        "issued_at": issued, "quality_flags": (), **values,
    }


def grid(rows, hours=3, **kwargs):
    return align_hourly(
        pd.DataFrame(rows), START, START + pd.Timedelta(hours=hours - 1),
        city_id="test-city", **kwargs,
    )


def test_utc_validated_and_subhour_rounds_forward():
    result = utc_column(pd.Series(["2024-01-01T05:00+05:00"]))
    assert result.iloc[0] == START
    with pytest.raises(ValueError, match="timezone"):
        utc_column(pd.Series(["2024-01-01T00:00"]))
    subhour = row(temperature_c=19, source="openweather_current")
    subhour["observation_time"] = START + pd.Timedelta(minutes=20)
    subhour["available_at"] = subhour["observation_time"]
    aligned = grid([subhour])
    assert aligned["temperature_c"].iloc[:2].isna().tolist() == [True, False]
    assert aligned["temperature_c__observation_time"].iloc[1] == subhour["observation_time"]


def test_alignment_source_priority_duplicates_and_staleness():
    trusted = row(source="primary", available=START, temperature_c=21)
    backup = row(source="backup", available=START, temperature_c=32)
    duplicate = dict(trusted, temperature_c=99)
    stale = dict(row(1, source="primary", available=START, temperature_c=13), quality_flags=("stale",))
    contract = {"temperature_c": ("temperature_c", None, ("primary", "backup"))}
    actual = grid([backup, trusted, duplicate, stale], contract=contract)
    assert actual["temperature_c"].iloc[0] == 21
    assert actual["temperature_c__source"].iloc[0] == "primary"
    assert actual["temperature_c"].iloc[1:].isna().all()
    assert actual["valid_hour"].diff().dropna().eq(pd.Timedelta(hours=1)).all()


def test_aqi_sources_and_incompatible_scales_are_separate():
    records = [
        row(source="openmeteo_cams_archive", kind="archived_forecast", aqi_scale="us_aqi", aqi=100),
        row(source="aqicn_station", kind="station_observation", aqi_scale="us_aqi_waqi", aqi=85),
        row(source="openweather_air", kind="modeled_estimate", aqi_scale="openweather_1_to_5", aqi=4),
        row(1, source="openmeteo_cams_archive", kind="archived_forecast", aqi_scale="openweather_1_to_5", aqi=5),
    ]
    result = grid(records, reference=True)
    assert result.loc[0, ["aqi_us_modeled", "aqi_waqi_station", "aqi_openweather"]].tolist() == [100, 85, 4]
    assert pd.isna(result.loc[1, "aqi_us_modeled"])
    with pytest.raises(ValueError, match="explicit scale"):
        grid(records, reference=True, contract={"aqi": ("aqi", None, ("aqicn_station",))})


def test_no_future_revision_or_unknown_forecast_issue_enters_features():
    first = row(source="a", available=START, temperature_c=10)
    revision = row(source="a", available=START + pd.Timedelta(minutes=1), temperature_c=99)
    archived = row(1, source="b", kind="archived_forecast", available=START, temperature_c=12)
    future_issue = row(2, source="b", kind="provider_forecast", available=START,
                       issued=START + pd.Timedelta(hours=3), temperature_c=20)
    prior_issue = row(3, source="b", kind="provider_forecast", available=START,
                      issued=START, temperature_c=25)
    mistaken_availability = dict(
        row(4, source="a", available=START, temperature_c=33),
        ingested_at=START + pd.Timedelta(hours=5),
    )
    selected = grid(
        [first, revision, archived, future_issue, prior_issue, mistaken_availability], hours=5,
        contract={"temperature_c": ("temperature_c", None, ("a", "b"))},
    )
    assert selected.loc[0, "temperature_c"] == 10
    assert selected.loc[[1, 2, 4], "temperature_c"].isna().all()
    assert selected.loc[3, "temperature_c"] == 25


def test_measurement_validation_and_quality_flags():
    bad = row(temperature_c="bad", humidity_pct=101, wind_direction_deg=360, rain_mm=-1)
    clean, audit = validate_measurements(pd.DataFrame([bad, bad]))
    assert clean.loc[0, "temperature_c__quality"] == "invalid"
    assert clean.loc[0, "wind_direction_deg"] == 0
    assert clean.loc[0, ["temperature_c", "humidity_pct", "rain_mm"]].isna().all()
    assert audit["duplicates_removed"].eq(1).all()


def test_causal_limits_and_no_rain_or_uv_fill():
    records = [row(temperature_c=10, rain_mm=0, uv_index=1), row(4, temperature_c=90)]
    result = impute_causally(grid(records, hours=5, reference=True))
    assert result.loc[:2, "temperature_c"].tolist() == [10, 10, 10]
    assert pd.isna(result.loc[3, "temperature_c"])
    assert result.loc[2, "temperature_c__donor_hour"] == START
    assert result.loc[1:3, ["rain_mm", "uv_index"]].isna().all().all()
    assert result["temperature_c__imputed"].tolist() == [False, True, True, False, False]


def test_circular_direction_and_speed_median():
    aligned = grid([row(wind_direction_deg=350, wind_speed_kmh=2),
                    row(1, wind_direction_deg=10, wind_speed_kmh=10)], reference=True)
    result = impute_causally(aligned)
    assert np.isclose(result.loc[2, "wind_direction_deg"] % 360, 0, atol=1e-9)
    assert result.loc[2, "wind_speed_kmh"] == 6


def test_no_aqi_fill_across_source_change():
    contract = {"aqi_us_modeled": ("aqi", "us_aqi", ("primary", "fallback"))}
    aligned = grid([
        row(source="primary", aqi=88, aqi_scale="us_aqi"),
        row(1, source="fallback", aqi=None, aqi_scale="us_aqi"),
    ], reference=True, contract=contract)
    assert impute_causally(aligned)["aqi_us_modeled"].iloc[1:].isna().all()


def target_fixture():
    frame = pd.DataFrame({
        "city_id": "test-city", "valid_hour": pd.date_range(START, periods=27, freq="h"),
        "aqi_us_modeled": 100, "temperature_c": np.arange(27), "rain_mm": 0.0, "precipitation_mm": 0.0,
        "humidity_pct": 45, "uv_index": 1, "wind_speed_kmh": 12, "wind_direction_deg": 90,
    })
    frame.loc[24, "rain_mm"] = 0.5
    frame.loc[24, "precipitation_mm"] = 0.8
    return frame


def test_exact_24_hour_targets_binary_and_wind_vectors():
    labels = make_targets(target_fixture())
    first = labels[labels["issue_time"].eq(START)]
    assert first["lead_hours"].tolist() == list(range(1, 25))
    assert first["complete_horizon"].all()
    last = first.iloc[-1]
    assert last["target_time"] == START + pd.Timedelta(hours=24)
    assert last["target_temperature_c"] == 24
    assert last["target_rain_occurrence"] == 1
    assert last["target_precipitation_mm"] == 0.8
    assert last["target_wind_direction_sin"] == 1
    assert np.isclose(last["target_wind_direction_cos"], 0)
    assert labels.loc[labels.complete_horizon, "issue_time"].nunique() == 3


def test_label_gaps_preserved_on_irregular_grid_and_imputation_rejected():
    frame = target_fixture().drop(index=3)
    frame.loc[5, "rain_mm"] = np.nan
    labels = make_targets(frame)
    first = labels[labels["issue_time"].eq(START)].set_index("lead_hours")
    assert pd.isna(first.loc[3, "target_temperature_c"])
    assert first.loc[4, "target_temperature_c"] == 4
    assert pd.isna(first.loc[5, "target_rain_occurrence"])
    assert not first["complete_horizon"].any()
    with pytest.raises(ValueError, match="pre-imputation"):
        make_targets(frame.assign(rain_mm__imputed=True))


def test_outlier_screen_is_causal():
    series = pd.DataFrame({"temperature_c": [10, 11] * 25 + [500, -500]})
    actual = flag_outliers(series, ["temperature_c"])
    assert actual.loc[50, "temperature_c__outlier"]
    pd.testing.assert_series_equal(
        actual["temperature_c__outlier"].iloc[:-1],
        flag_outliers(series.iloc[:-1], ["temperature_c"])["temperature_c__outlier"],
    )
