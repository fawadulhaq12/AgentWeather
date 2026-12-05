"""Verify the same predictor transformation at evaluation and serving origins."""
import numpy as np
import pandas as pd

from src.features.training_data import CALENDAR_INPUTS, calendar_design


def test_calendar_is_known_ahead_and_ignores_label_and_provider_inputs():
    issue = pd.Timestamp("2026-12-05T06:00:00Z")
    keys = pd.DataFrame({"city_id": "test", "issue_time": issue, "lead_hours": list(range(1, 25))})
    keys["target_time"] = issue + pd.to_timedelta(keys.lead_hours, unit="h")
    train_design = calendar_design(keys.assign(target_temperature_c=99.0, ingested_temperature_c=-99.0), "Asia/Karachi")
    serving_design = calendar_design(keys, "Asia/Karachi")
    pd.testing.assert_frame_equal(train_design, serving_design)
    assert np.isfinite(serving_design[list(CALENDAR_INPUTS)].to_numpy()).all()
