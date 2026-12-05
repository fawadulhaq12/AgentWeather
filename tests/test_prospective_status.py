"""Exercise capture and shadow accounting without live provider writes."""

import numpy as np
import pandas as pd

from pipelines.prospective_status import capture_status, eligible_shadow, score_shadow, SHADOW_FAMILIES
from src.features.training_data import WEATHER_LABELS


def test_capture_status_uses_receipt_hours_and_counts_internal_gaps(tmp_path):
    first = pd.Timestamp("2026-12-01T10:00Z")
    for i, received in enumerate([first, first + pd.Timedelta(minutes=15), first + pd.Timedelta(hours=3)]):
        pd.DataFrame({
            "ingested_at": received,
            "observation_time": pd.date_range(first, periods=24, freq="h"),
        }).to_parquet(tmp_path / f"capture-{i}.parquet")
    (tmp_path / "invalid.parquet").write_text("invalid", encoding="utf-8")
    result = capture_status(tmp_path, first + pd.Timedelta(hours=4))
    assert result["captured_hours"] == 2 and result["missed_hours"] == 2
    assert result["invalid_snapshots"] == 1 and result["last_capture_age_minutes"] == 60
    assert result["missed_intervals"][0]["first_utc"] == "2026-12-01T11:00:00+00:00"


def test_shadow_requires_a_mature_valid_hour_and_preissue_capture_and_generation():
    origin = pd.Timestamp("2026-12-01T23:00Z")
    early = origin - pd.Timedelta(minutes=1)
    frame = pd.DataFrame({
        "city_id": "test", "issue_time": origin, "lead_hours": [1, 2, 3],
        "target_time": pd.date_range(origin + pd.Timedelta(hours=1), periods=3, freq="h"),
        "initialized_at": early, "retrieved_at": [early, origin, early],
        "estimated_available_at": early, "generated_at": [early, early, origin],
    })
    assert eligible_shadow(frame, pd.Timestamp("2026-12-07T05:00Z"), 6).empty
    eligible = eligible_shadow(frame, pd.Timestamp("2026-12-08T05:00Z"), 6)
    assert eligible.lead_hours.tolist() == [1]


def test_shadow_scores_exact_city_and_hour_without_filling_reference_labels():
    hour = pd.Timestamp("2026-12-01T15:00Z")
    reference = pd.DataFrame({"city_id": ["test", "other"], "valid_hour": hour, "precipitation_mm": 1.2,
                              "rain_mm": np.nan, "temperature_c": [20.0, 30.0], "humidity_pct": 65.0,
                              "wind_speed_kmh": 3.0, "wind_direction_deg": 45.0})
    frame = pd.DataFrame({"city_id": ["test", "test"], "target_time": [hour, hour + pd.Timedelta(hours=1)],
                         **{f"{family}_{field}": 21.0 for family in SHADOW_FAMILIES for field in WEATHER_LABELS}})
    matched, metrics = score_shadow(frame, reference)
    assert matched == 1
    assert [row["rmse"] for row in metrics if row["metric"] == "temperature_c"] == [1.0] * 3
    assert [row["n"] for row in metrics if row["metric"] == "rain_occurrence"] == [0] * 3
