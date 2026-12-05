"""Run a local IFS challenger without changing the operational ledger or registry."""
import argparse
import os

import joblib
import pandas as pd

from config.settings import get_settings
from pipelines.weather_benchmark import weather_predictions
from src.features.ifs_serving import issue_design
from src.features.training_data import WEATHER_LABELS
from src.ingestion.historical_data import write_parquet
from src.ingestion.http import IngestionError


def shadow(settings, origin=None):
    origin = origin if origin is not None else pd.Timestamp.now(tz="UTC").ceil("h")
    folder = settings.artifact_dir / "weather_benchmark"
    path = folder / "shadow" / f"{settings.city_id}-{origin:%Y%m%dT%HZ}.parquet"
    if path.is_file():
        return path, pd.read_parquet(path)
    frame, first_capture = issue_design(settings, origin)
    os.environ.setdefault("TF_NUM_INTRAOP_THREADS", "2")
    os.environ.setdefault("TF_NUM_INTEROP_THREADS", "2")
    from tensorflow import keras

    bundle = joblib.load(folder / "weather_models.joblib")
    model = keras.models.load_model(folder / "rain_lstm.keras", compile=False)
    estimates, _ = weather_predictions(frame, bundle, model)
    result = frame[["city_id", "issue_time", "lead_hours", "target_time", "initialized_at",
                    "retrieved_at", "estimated_available_at", "model_cycle"]].copy()
    for family, values in estimates.items():
        for index, metric in enumerate(WEATHER_LABELS):
            result[f"{family}_{metric}"] = values[:, index]
    result["first_capture"] = first_capture
    result["generated_at"] = pd.Timestamp.now(tz="UTC")
    result["benchmark_only"] = True
    # The capture and prediction must both exist before issuance.
    if not result.generated_at.lt(origin).all():
        raise IngestionError("Shadow scoring finished after its intended issuance")
    write_parquet(result, path)
    return path, result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    os.environ.setdefault("TF_NUM_INTRAOP_THREADS", "2")
    os.environ.setdefault("TF_NUM_INTEROP_THREADS", "2")
    path, frame = shadow(get_settings())
    print(f"Saved {len(frame)} experimental rows to {path}")


if __name__ == "__main__":
    main()
