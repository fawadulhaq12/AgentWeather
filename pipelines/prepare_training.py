"""Build local reference benchmark cohorts and optional smoke results."""
import argparse
from datetime import date
import json

import pandas as pd

from config.settings import get_settings
from pipelines.backfill_pipeline import processed_path
from src.features.targets import LABEL_FIELDS
from src.features.training_data import (
    CALENDAR_INPUTS, KEYS, POLICY, WEATHER_INPUTS, WEATHER_LABELS,
    calendar_design, chronological_splits, fold_inputs, weather_design,
)
from src.ingestion.historical_data import write_parquet
from src.ingestion.ifs_runs import run_folder


def build_cohort(predictors: pd.DataFrame, labels: pd.DataFrame, metrics: tuple[str, ...], weather: bool):
    target_columns = [f"target_{field}" for field in metrics]
    inputs = WEATHER_INPUTS if weather else CALENDAR_INPUTS
    data = predictors.merge(labels.loc[:, [*KEYS, *target_columns]], on=list(KEYS), validate="one_to_one")
    # Each eligible origin must have all horizons and all predictors. Labels
    # may be unavailable per metric and are never filled from another time.
    data = data.dropna(subset=list(inputs))
    complete = data.groupby(["city_id", "issue_time"])["lead_hours"].transform("size").eq(24)
    data = data.loc[complete].reset_index(drop=True)
    if data.empty:
        raise ValueError("No complete predictor horizons")
    data["split"] = chronological_splits(data)
    data["benchmark_only"] = True
    return data


def summarize(data: pd.DataFrame, metrics: tuple[str, ...]) -> dict:
    usable = data.loc[data["split"].ne("purged")]
    result = dict(
        origins=int(data.issue_time.nunique()), rows=len(data),
        first_origin=data.issue_time.min().isoformat(), last_origin=data.issue_time.max().isoformat(),
        split_origins={name: int(group.issue_time.nunique()) for name, group in data.groupby("split")},
        split_bounds={name: [group.issue_time.min().isoformat(), group.issue_time.max().isoformat(),
                            group.target_time.max().isoformat()] for name, group in data.groupby("split")},
        metrics={},
    )
    for field in metrics:
        col = f"target_{field}"
        complete = usable.groupby(["city_id", "issue_time"])[col].count().eq(24)
        result["metrics"][field] = dict(
            complete_origins=int(complete.sum()),
            missing_target_rows=int(usable[col].isna().sum()),
        )
    return result


def smoke_weather(data: pd.DataFrame) -> dict:
    """Exercise the training interface for temperature, with no tuning."""
    from sklearn.linear_model import Ridge
    from sklearn.metrics import mean_absolute_error

    train = fold_inputs(data, metric="temperature_c", split="train", weather=True)
    test = fold_inputs(data, metric="temperature_c", split="test", weather=True)
    if train.X.empty or test.X.empty:
        raise ValueError("Both chronological folds must be populated")

    # Freeze the last training value for each local weekday/hour. This is a
    # weekly seasonal-naive profile, held fixed throughout the test fold.
    train_slots = train.X["day_of_week"] * 24 + train.X["hour"]
    profile = train.y.groupby(train_slots).last()
    test_slots = test.X["day_of_week"] * 24 + test.X["hour"]
    seasonal = test_slots.map(profile)
    if seasonal.isna().any():
        raise ValueError("Training period is too short to establish the frozen weekly profile")
    ridge = Ridge(alpha=1.0).fit(train.X, train.y)
    return {
        "target": "ERA5 temperature, offline modeled reference",
        "train_rows": len(train.X), "test_rows": len(test.X),
        "frozen_weekly_seasonal_naive_mae_c": float(mean_absolute_error(test.y, seasonal)),
        "unadjusted_ifs_mae_c": float(mean_absolute_error(test.y, test.X["ifs_temperature_c"])),
        "ridge_smoke_mae_c": float(mean_absolute_error(test.y, ridge.predict(test.X))),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", type=date.fromisoformat, default=date(2024, 12, 1))
    parser.add_argument("--end", type=date.fromisoformat, default=date(2026, 11, 28))
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    settings = get_settings()
    root = processed_path(settings, args.start, args.end)
    labels = pd.read_parquet(root / "targets.parquet")
    keys = labels.loc[:, list(KEYS)]
    calendar = build_cohort(calendar_design(keys, settings.timezone), labels, LABEL_FIELDS, False)
    output = root / "training_v1"
    write_parquet(calendar, output / "calendar_reference.parquet")
    report = {"policy": POLICY, "calendar": summarize(calendar, LABEL_FIELDS)}

    paths = sorted(
        path for path in run_folder(settings).glob("*_00Z.parquet")
        if args.start <= date.fromisoformat(path.name.split("_")[0]) <= args.end
    )
    if paths:
        runs = pd.concat([pd.read_parquet(path) for path in paths], ignore_index=True)
        predictors = weather_design(keys, runs, settings.timezone, retrospective=True)
        weather = build_cohort(predictors, labels, WEATHER_LABELS, True)
        write_parquet(weather, output / "ifs_weather_reference.parquet")
        report["ifs_weather"] = summarize(weather, WEATHER_LABELS)
        report["ifs_weather"]["cached_runs"] = len(paths)
        if args.smoke:
            report["smoke"] = smoke_weather(weather)
    (output / "readiness.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
