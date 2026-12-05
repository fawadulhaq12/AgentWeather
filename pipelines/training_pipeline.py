"""Run reproducible calendar-only model comparisons on matched reference folds."""
import argparse
from datetime import UTC, datetime
import json
import os
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from config.settings import get_settings
from src.features.targets import LABEL_FIELDS
from src.features.training_data import CALENDAR_INPUTS
from src.models.baseline import SeasonalNaive
from src.models.evaluation import angular_error, bound, metrics
from src.models.lstm_model import fit_lstm, predict_lstm
from src.models.model_selection import choose_models
from src.models.random_forest import fit_forest
from src.models.sarimax_model import SeasonalAR
from src.ingestion.historical_data import location_key, write_parquet


def calendar_folds(raw):
    """Verify city, exact lead times and purged split boundaries before fitting."""
    raw = raw.copy()
    for column in ("issue_time", "target_time"):
        raw[column] = pd.to_datetime(raw[column], utc=True)
    lead = raw.lead_hours
    if (raw.city_id.nunique(dropna=False) != 1 or raw.city_id.isna().any()
            or raw.duplicated(["issue_time", "lead_hours"]).any()
            or not lead.isin(range(1, 25)).all()
            or not raw.target_time.eq(raw.issue_time + pd.to_timedelta(lead, unit="h")).all()
            or not raw.issue_time.eq(raw.issue_time.dt.floor("h")).all()
            or not raw.split.isin(("train", "validation", "test", "purged")).all()
            or raw.groupby("issue_time").split.nunique().gt(1).any()):
        raise ValueError("Invalid training city, split or exact lead-hour grid")
    targets = [f"target_{label}" for label in LABEL_FIELDS]
    complete = np.isfinite(raw[[*CALENDAR_INPUTS, *targets]].to_numpy(dtype=float)).all(axis=1)
    raw = raw.loc[complete & raw.split.ne("purged")].copy()
    raw = raw.loc[raw.groupby("issue_time")["lead_hours"].transform("size").eq(24)]
    spans = raw.groupby("split").agg(first_origin=("issue_time", "min"), final_target=("target_time", "max"))
    for earlier, later in [("train", "validation"), ("validation", "test")]:
        if earlier in spans.index and later in spans.index and spans.loc[earlier, "final_target"] >= spans.loc[later, "first_origin"]:
            raise ValueError("Training fold boundaries overlap")
    folds = {}
    for split, limit in [("train", 3200), ("validation", 336), ("test", 168)]:
        frame = raw.loc[raw.split.eq(split)].sort_values(["issue_time", "lead_hours"])
        if frame.empty:
            raise ValueError(f"Missing {split} data")
        origins = frame.issue_time.drop_duplicates()
        if len(origins) > limit:
            # Use the full seasonal span of train and validation within the CPU budget.
            keep = origins.iloc[np.linspace(0, len(origins) - 1, limit, dtype=int)] if split != "test" else origins.tail(limit)
            frame = frame.loc[frame.issue_time.isin(keep)]
        folds[split] = frame, frame[list(CALENDAR_INPUTS)], frame[targets].to_numpy(dtype=float)
    return folds


def train(input_path, destination, epochs):
    folds = calendar_folds(pd.read_parquet(input_path))
    targets = [f"target_{label}" for label in LABEL_FIELDS]
    train_frame, X, y = folds["train"]
    val_frame, val_X, val_y = folds["validation"]
    test_frame, test_X, test_y = folds["test"]
    destination.mkdir(parents=True, exist_ok=False)
    models = {"seasonal_naive": SeasonalNaive().fit(X, y)}
    spread = np.maximum(y.std(axis=0), 0.01)
    forests = {d: fit_forest(X.iloc[::3], y[::3], d) for d in (8, 12)}
    models["random_forest"] = min(forests.values(), key=lambda m: np.mean(((bound(m.predict(val_X)) - val_y)/spread)**2))
    hourly = train_frame.drop_duplicates("target_time").sort_values("target_time")
    # The same valid hour has one reference label, regardless of its forecast lead.
    annual = hourly.target_time.max() - hourly.target_time.min() >= pd.Timedelta(days=365)
    contiguous = hourly.target_time.diff().dropna().eq(pd.Timedelta(hours=1)).all()
    sarimax = []
    for order in ((1, 0) if contiguous else (0,)):
        try:
            sarimax.append(SeasonalAR(order, annual=annual).fit(
                hourly[list(CALENDAR_INPUTS)].reset_index(drop=True), hourly[targets].to_numpy(dtype=float)))
        except (ValueError, np.linalg.LinAlgError) as error:
            print(f"SARIMAX p={order}: {error}", flush=True)
            continue
    if not sarimax:
        raise RuntimeError("No SARIMAX candidate converged")
    models["sarimax"] = min(sarimax, key=lambda m: np.mean(((bound(m.predict(val_X)) - val_y)/spread)**2))
    scalers = fit_lstm(X, y, val_X, val_y, destination / "lstm.keras", epochs=epochs)
    import tensorflow as tf
    lstm = tf.keras.models.load_model(destination / "lstm.keras", compile=False)
    def predictions(x):
        return {**{name: bound(model.predict(x)) for name, model in models.items()},
                "lstm": bound(predict_lstm(lstm, scalers, x))}
    validation = predictions(val_X)
    active, scores = choose_models(val_y, validation)
    results = []
    comparisons = []
    for split, frame, expected, forecasts in (
        ("validation", val_frame, val_y, validation), ("test", test_frame, test_y, predictions(test_X)),
    ):
        horizons = frame.lead_hours.to_numpy()
        for model, predicted in forecasts.items():
            compare = frame[["issue_time", "target_time", "lead_hours"]].copy()
            compare["model"], compare["split"] = model, split
            for i, metric in enumerate(LABEL_FIELDS):
                compare[f"reference_{metric}"] = expected[:, i]
                compare[f"predicted_{metric}"] = predicted[:, i]
            comparisons.append(compare)
            for lead in range(25):
                take = horizons == lead if lead else np.ones(len(frame), dtype=bool)
                for i, metric in enumerate(LABEL_FIELDS):
                    a, p = expected[take, i], predicted[take, i]
                    row = dict(split=split, model=model, metric=metric, lead=lead, **metrics(a, p))
                    if metric == "rain_occurrence":
                        row.update(brier=float(np.mean((a-p)**2)), accuracy=float(np.mean((p>=0.5)==a)))
                    if metric == "wind_direction_sin":
                        row["angular_mae"] = angular_error(expected[take, i:i+2], predicted[take, i:i+2])
                    results.append(row)
    joblib.dump({"models": models, "scalers": scalers}, destination / "models.joblib")
    manifest = {"version": destination.name, "selected": active, "validation_scores": scores,
                "feature_names": list(CALENDAR_INPUTS), "targets": list(LABEL_FIELDS),
                "city_id": train_frame.city_id.iloc[0],
                "hyperparameters": {"forest_depth": models["random_forest"].max_depth,
                                    "sarimax_ar_order": models["sarimax"].order, "lstm_epoch_budget": epochs},
                "label_basis": "modeled_reference", "folds": {
                    name: {"first_origin": str(f[0].issue_time.min()), "last_origin": str(f[0].issue_time.max()),
                           "rows": len(f[0])} for name, f in folds.items()}}
    write_parquet(pd.DataFrame(results), destination / "metrics.parquet")
    write_parquet(pd.concat(comparisons, ignore_index=True), destination / "predictions.parquet")
    (destination / "manifest.json").write_text(json.dumps(manifest, indent=2, allow_nan=False), encoding="utf-8")
    print(json.dumps(manifest, indent=2))
    return destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path)
    parser.add_argument("--epochs", type=int, default=8)
    args = parser.parse_args()
    settings = get_settings()
    source = args.input or (settings.processed_dir / location_key(settings) /
                           "2024-12-01_2026-11-28" / "training_v1" / "calendar_reference.parquet")
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    train(source, settings.artifact_dir / "registry" / stamp, args.epochs)


if __name__ == "__main__":
    os.environ.setdefault("TF_NUM_INTRAOP_THREADS", "2")
    os.environ.setdefault("TF_NUM_INTEROP_THREADS", "2")
    main()
