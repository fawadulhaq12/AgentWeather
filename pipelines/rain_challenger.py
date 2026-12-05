"""Train and evaluate numerical rain challengers without changing serving."""
import argparse
from datetime import date
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from threadpoolctl import threadpool_limits

from config.settings import get_settings
from pipelines.backfill_pipeline import processed_path
from pipelines.weather_benchmark import weather_folds
from src.features.training_data import WEATHER_INPUTS
from src.ingestion.historical_data import write_parquet
from src.models.rain import calibrate, calibrated, rain_scores, threshold_for


def rain_design(frame: pd.DataFrame) -> pd.DataFrame:
    """Use adjacent valid-hour predictions from the same already issued run."""
    features = frame.loc[:, list(WEATHER_INPUTS)].copy()
    group = frame.groupby(["city_id", "issue_time"], sort=False)["ifs_rain_mm"]
    previous = group.shift(1).where(frame.lead_hours.ne(1))
    following = group.shift(-1).where(frame.lead_hours.ne(24))
    features["ifs_rain_nearby_max"] = pd.concat([frame.ifs_rain_mm, previous, following], axis=1).max(axis=1)
    return features


def _probabilities(frame, boosted):
    return {
        "ifs_rain_amount": -np.expm1(-frame.ifs_rain_mm.to_numpy(dtype=float).clip(min=0)),
        "ifs_boosted": boosted.predict_proba(rain_design(frame))[:, 1],
    }


def evaluate(calendar, weather, output: Path) -> dict:
    cutoff = calendar.loc[calendar.split.eq("test"), "issue_time"].min()
    folds = weather_folds(weather, cutoff)
    for frame in folds.values():
        eligible = (frame.availability_mode.eq("reconstructed_guard")
                    & frame.estimated_available_at.lt(frame.issue_time))
        if not eligible.all():
            raise ValueError("The IFS benchmark contains runs unavailable at issuance")
    train, calibration, validation = (folds[name] for name in ("train", "calibration", "validation"))
    boosted = HistGradientBoostingClassifier(
        max_iter=100, learning_rate=0.05, max_leaf_nodes=15, min_samples_leaf=80,
        l2_regularization=2, early_stopping=False, random_state=42,
    )
    with threadpool_limits(limits=2):
        boosted.fit(rain_design(train), train.target_rain_occurrence.astype(int))
        calibrators = {name: calibrate(probability, calibration.target_rain_occurrence.astype(int))
                       for name, probability in _probabilities(calibration, boosted).items()}
        y_val = validation.target_rain_occurrence.astype(int)
        thresholds = {}
        rows = []
        for name, raw in _probabilities(validation, boosted).items():
            p = calibrated(calibrators[name], raw)
            thresholds[name] = threshold_for(y_val, p)
            rows.append({"split": "validation", "model": name, **rain_scores(y_val, p, thresholds[name])})
        selected = max(rows, key=lambda row: (row["f1"], -row["brier"]))["model"]

        test = folds["test"]
        for name, raw in _probabilities(test, boosted).items():
            p = calibrated(calibrators[name], raw)
            rows.append({"split": "test", "model": name,
                         **rain_scores(test.target_rain_occurrence.astype(int), p, thresholds[name])})
    summary = {"provenance": "ifs_reconstructed_availability_modeled_reference", "experimental_only": True,
               "validation_selected": selected, "thresholds": thresholds,
               "origins": {name: frame.issue_time.nunique() for name, frame in folds.items()},
               "test_wet_rows": int(test.target_rain_occurrence.sum())}
    output.mkdir(parents=True, exist_ok=True)
    write_parquet(pd.DataFrame(rows), output / "rain_scores.parquet")
    joblib.dump({"boosted": boosted, "calibrators": calibrators, **summary}, output / "models.joblib")
    (output / "manifest.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    settings = get_settings()
    directory = processed_path(settings, date(2024, 12, 1), date(2026, 11, 28)) / "training_v1"
    calendar = pd.read_parquet(directory / "calendar_reference.parquet", columns=["split", "issue_time"])
    weather = pd.read_parquet(directory / "ifs_weather_reference.parquet")
    print(json.dumps(evaluate(calendar, weather, args.output or settings.artifact_dir / "rain_challenger"), indent=2))


if __name__ == "__main__":
    main()
