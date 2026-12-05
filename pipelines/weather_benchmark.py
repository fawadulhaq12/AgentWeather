"""Compare IFS numerical predictors and previous-day baselines on frozen holdouts."""
import argparse
from datetime import date
import hashlib
import json
import os
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.metrics import precision_recall_curve

from config.settings import get_settings
from pipelines.backfill_pipeline import processed_path
from src.features.targets import LABEL_FIELDS
from src.features.training_data import KEYS, WEATHER_INPUTS, WEATHER_LABELS, validate_keys
from src.ingestion.historical_data import write_parquet
from src.models.evaluation import angular_error, metrics
from src.models.persistence import previous_day
from src.models.rain import calibrate, calibrated, fit_weighted_lstm, lstm_probability, rain_scores, threshold_for
from src.monitoring.advisory import evaluate_advisories
from src.storage.model_registry import LocalRegistry

FAMILIES = ("seasonal_naive", "sarimax", "random_forest", "lstm")


def fixed_grid(data, fields):
    names = [f"target_{field}" for field in fields]
    data = data.dropna(subset=names)
    data = data.loc[data.groupby("issue_time").lead_hours.transform("size").eq(24)]
    data = data.sort_values(["issue_time", "lead_hours"]).reset_index(drop=True)
    validate_keys(data)
    return data


def weather_folds(source, first_locked_calendar_test):
    """Lock the original IFS test and keep all tuning before either test boundary."""
    data = fixed_grid(source, WEATHER_LABELS)
    test = data.loc[data.split.eq("test")]
    old_boundary = test.issue_time.min()
    cutoff = min(first_locked_calendar_test, old_boundary)
    development = data.loc[data.issue_time.lt(cutoff)]
    development = development.loc[development.groupby("issue_time").target_time.transform("max").lt(cutoff)]
    origins = development.issue_time.drop_duplicates().reset_index(drop=True)
    if len(origins) < 120 or test.empty:
        raise ValueError("Insufficient pre-holdout IFS and frozen test origins")
    calibration_start = origins.iloc[int(len(origins) * 0.65)]
    decision_start = origins.iloc[int(len(origins) * 0.82)]
    ends = development.groupby("issue_time").target_time.transform("max")
    train = development.loc[ends.lt(calibration_start)]
    calibration = development.loc[development.issue_time.ge(calibration_start) & ends.lt(decision_start)]
    decision = development.loc[development.issue_time.ge(decision_start)]
    return {"train": train, "calibration": calibration, "validation": decision, "test": test}


def raw_ifs(frame):
    fields = ("temperature_c", "precipitation_mm", "rain_mm", "rain_occurrence", "humidity_pct", "wind_speed_kmh",
              "wind_sin", "wind_cos")
    return frame[[f"ifs_{name}" for name in fields]].to_numpy(dtype=float)


def _ensemble(factory, **kwargs):
    return factory(n_estimators=48, max_depth=8, min_samples_leaf=16, random_state=42, n_jobs=2, **kwargs)


def fit_weather(train, calibration, validation, folder):
    """Fit corrections and a separate two-stage liquid rainfall challenger."""
    x_train = train[list(WEATHER_INPUTS)]
    y_all = train[[f"target_{field}" for field in WEATHER_LABELS]].to_numpy(dtype=float)
    base = raw_ifs(train)
    residual = _ensemble(RandomForestRegressor).fit(x_train.iloc[::2], (y_all-base)[::2])
    wet = train.target_rain_occurrence.to_numpy(dtype=int)
    forest = _ensemble(RandomForestClassifier, class_weight="balanced_subsample").fit(x_train, wet)
    amount = _ensemble(RandomForestRegressor).fit(x_train.loc[wet == 1], train.loc[wet == 1, "target_rain_mm"])
    model, scaler = fit_weighted_lstm(x_train, wet, folder / "rain_lstm.keras")
    bundle = {"residual": residual, "forest": forest, "amount": amount, "scaler": scaler}
    x_cal, x_val = calibration[list(WEATHER_INPUTS)], validation[list(WEATHER_INPUTS)]
    y_cal = calibration.target_rain_occurrence.to_numpy(dtype=int)
    y_val = validation.target_rain_occurrence.to_numpy(dtype=int)
    raw_cal = {"rf_rain": forest.predict_proba(x_cal)[:, 1], "lstm_rain": lstm_probability(model, scaler, x_cal)}
    raw_val = {"rf_rain": forest.predict_proba(x_val)[:, 1], "lstm_rain": lstm_probability(model, scaler, x_val)}
    validation_scores = {}
    for family, probability in raw_val.items():
        fitted = calibrate(raw_cal[family], y_cal)
        values = calibrated(fitted, probability)
        threshold = threshold_for(y_val, values)
        validation_scores[family] = rain_scores(y_val, values, threshold)
        bundle[family + "_calibration"] = fitted
        bundle[family + "_threshold"] = threshold
    bundle["selected_rain"] = max(validation_scores, key=lambda name: (
        validation_scores[name]["f1"], -validation_scores[name]["brier"]))
    return bundle, model, validation_scores


def weather_predictions(frame, bundle, model):
    x = frame[list(WEATHER_INPUTS)]
    direct = raw_ifs(frame)
    corrected = direct + bundle["residual"].predict(x)
    for col in ("precipitation_mm", "rain_mm", "wind_speed_kmh"):
        i = WEATHER_LABELS.index(col)
        corrected[:, i] = np.maximum(corrected[:, i], 0)
    i = WEATHER_LABELS.index("humidity_pct")
    corrected[:, i] = np.clip(corrected[:, i], 0, 100)
    i = WEATHER_LABELS.index("rain_occurrence")
    corrected[:, i] = np.clip(corrected[:, i], 0, 1)
    rain = {
        "rf_rain": calibrated(bundle["rf_rain_calibration"], bundle["forest"].predict_proba(x)[:, 1]),
        "lstm_rain": calibrated(bundle["lstm_rain_calibration"], lstm_probability(model, bundle["scaler"], x)),
    }
    two_stage = corrected.copy()
    two_stage[:, i] = rain[bundle["selected_rain"]]
    two_stage[:, WEATHER_LABELS.index("rain_mm")] = two_stage[:, i] * bundle["amount"].predict(x)
    return {"raw_ifs": direct, "ifs_residual": corrected, "ifs_two_stage": two_stage}, rain


def score_frame(frame, predictions, fields, cohort, split):
    actual = frame[[f"target_{field}" for field in fields]].to_numpy(dtype=float)
    records = []
    for family, estimate in predictions.items():
        for i, field in enumerate(fields):
            stats = metrics(actual[:, i], estimate[:, i])
            if field == "wind_direction_sin":
                stats["angular_mae"] = angular_error(actual[:, i:i + 2], estimate[:, i:i + 2])
            records.append({"cohort": cohort, "split": split, "family": family, "metric": field, **stats})
    return records


def _calendar_predictions(registry, version, frame, fields):
    indices = [LABEL_FIELDS.index(field) for field in fields]
    return {family: registry.predict(version, family, frame)[:, indices] for family in FAMILIES}


def baseline_predictions(frame, reference, fields):
    hindsight, as_of = previous_day(frame, reference)
    names = [f"target_{field}" for field in fields]
    return {"previous_day_retrospective": hindsight[names].to_numpy(), "previous_day_as_of": as_of[names].to_numpy()}


def benchmark(settings, output, version, *, reuse=False):
    window = processed_path(settings, date(2024, 12, 1), date(2026, 11, 28))
    inputs = {
        "calendar": window / "training_v1/calendar_reference.parquet",
        "weather": window / "training_v1/ifs_weather_reference.parquet",
        "reference": window / "reference.parquet",
    }
    data_hashes = {}
    for name, path in inputs.items():
        with path.open("rb") as stream:
            data_hashes[name] = hashlib.file_digest(stream, "sha256").hexdigest()
    calendar, weather, reference = (pd.read_parquet(inputs[name]) for name in ("calendar", "weather", "reference"))
    calendar_test = fixed_grid(calendar.loc[calendar.split.eq("test")], LABEL_FIELDS)
    folds = weather_folds(weather, calendar_test.issue_time.min())
    registry = LocalRegistry(settings.artifact_dir / "registry")
    manifest, _, _ = registry.bundle(version)
    trained_through = pd.Timestamp(manifest["folds"]["train"]["last_origin"]) + pd.Timedelta(hours=24)
    if trained_through >= min(folds["validation"].issue_time.min(), calendar_test.issue_time.min()):
        raise ValueError("The calendar comparator has training labels overlapping evaluation")
    output.mkdir(parents=True, exist_ok=True)
    if reuse:
        from tensorflow import keras

        previous = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
        if previous["calendar_registry"] != version:
            raise ValueError("The comparison version does not match the saved experiment")
        if previous.get("data_hashes", data_hashes) != data_hashes:
            raise ValueError("The saved benchmark inputs have changed")
        bundle = joblib.load(output / "weather_models.joblib")
        model = keras.models.load_model(output / "rain_lstm.keras", compile=False)
        rain_validation = previous["rain_validation"]
    else:
        bundle, model, rain_validation = fit_weather(folds["train"], folds["calibration"], folds["validation"], output)
    calendar_pred = _calendar_predictions(registry, version, calendar_test, LABEL_FIELDS)
    calendar_pred.update(baseline_predictions(calendar_test, reference, LABEL_FIELDS))
    results = score_frame(calendar_test, calendar_pred, LABEL_FIELDS, "calendar", "test")
    rain_results, curves, distributions = [], [], []
    summary = {"calendar_registry": version, "data_hashes": data_hashes, "cohort": {}, "selection_scope": "experiment_only",
               "rain_challenger": bundle["selected_rain"], "weather_selected": {}, "availability": "reconstructed_guard"}
    for split in ("validation", "test"):
        frame = folds[split]
        estimates, probabilities = weather_predictions(frame, bundle, model)
        estimates.update(_calendar_predictions(registry, version, frame, WEATHER_LABELS))
        estimates.update(baseline_predictions(frame, reference, WEATHER_LABELS))
        scores = score_frame(frame, estimates, WEATHER_LABELS, "ifs_matched", split)
        results.extend(scores)
        if split == "validation":
            for field in WEATHER_LABELS:
                measure = "angular_mae" if field == "wind_direction_sin" else "rmse"
                rows = [row for row in scores if row["metric"] == field and row[measure] is not None
                        and not row["family"].startswith("previous_day")]
                summary["weather_selected"][field] = min(rows, key=lambda row: row[measure])["family"]
            summary["weather_selected"]["wind_direction_cos"] = summary["weather_selected"]["wind_direction_sin"]
        actual = frame.target_rain_occurrence.to_numpy(dtype=int)
        for family, p in probabilities.items():
            row = rain_scores(actual, p, bundle[family + "_threshold"])
            rain_results.append({"split": split, "family": family, **row})
            precision, recall, threshold = precision_recall_curve(actual, p)
            curves.extend({"split": split, "family": family, "precision": float(a), "recall": float(b), "threshold": float(t)}
                          for a, b, t in zip(precision, recall, threshold))
            distributions.extend({"split": split, "family": family, "quantile": q, "probability": float(np.quantile(p, q))}
                                 for q in (0, 0.1, 0.5, 0.9, 0.99, 1))
        for family in ("sarimax", "raw_ifs", "random_forest", "lstm"):
            p = estimates[family][:, WEATHER_LABELS.index("rain_occurrence")]
            rain_results.append({"split": split, "family": family, **rain_scores(actual, p, 0.5)})
    for split, frame in folds.items():
        summary["cohort"][split] = {"origins": frame.issue_time.nunique(), "rows": len(frame),
                                    "first": str(frame.issue_time.min()), "last_valid": str(frame.target_time.max()),
                                    "wet_rows": int(frame.target_rain_occurrence.sum())}
    summary["rain_validation"] = rain_validation
    calendar_actual = {field: calendar_test[f"target_{field}"].to_numpy() for field in LABEL_FIELDS}
    selected = {field: calendar_pred[manifest["selected"][field]][:, i] for i, field in enumerate(LABEL_FIELDS)}
    validation_artifacts = {
        "weather_metrics.parquet": pd.DataFrame(results),
        "rain_metrics.parquet": pd.DataFrame(rain_results),
        "precision_recall.parquet": pd.DataFrame(curves),
        "rain_distribution.parquet": pd.DataFrame(distributions),
        "advisory_metrics.parquet": pd.DataFrame(evaluate_advisories(calendar_actual, selected)),
    }
    for name, data in validation_artifacts.items():
        write_parquet(data, output / name)
    if not reuse:
        joblib.dump(bundle, output / "weather_models.joblib")
    (output / "manifest.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", default="20261205T081642122663Z")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--reuse", action="store_true", help="Rescore the saved fitted experiment")
    args = parser.parse_args()
    os.environ.setdefault("TF_NUM_INTRAOP_THREADS", "2")
    os.environ.setdefault("TF_NUM_INTEROP_THREADS", "2")
    settings = get_settings()
    output = args.output or settings.artifact_dir / "weather_benchmark"
    print(json.dumps(benchmark(settings, output, args.version, reuse=args.reuse), indent=2))


if __name__ == "__main__":
    main()
