"""Precompute multi-output TreeSHAP from trusted local model artifacts."""
import argparse
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from config.settings import get_settings
from src.features.targets import LABEL_FIELDS
from src.features.training_data import CALENDAR_INPUTS, calendar_design
from src.ingestion.historical_data import write_parquet


def explain(path: Path, city: str, timezone: str):
    import shap
    model = joblib.load(path / "models.joblib")["models"]["random_forest"]
    rows = pd.read_parquet(path / "predictions.parquet")
    rows = rows.loc[rows.split.eq("validation") & rows.model.eq("random_forest")].tail(168)
    X = calendar_design(rows.assign(city_id=city), timezone)[list(CALENDAR_INPUTS)]
    explanation = shap.TreeExplainer(model)(X)
    values = np.asarray(explanation.values)
    bases = np.asarray(explanation.base_values)
    raw = model.predict(X)
    if values.shape != (len(X), len(CALENDAR_INPUTS), len(LABEL_FIELDS)):
        raise ValueError("Unexpected TreeSHAP shape")
    if not np.allclose(values.sum(axis=1) + bases, raw, atol=1e-7):
        raise ValueError("TreeSHAP contributions do not reconstruct the raw forest prediction")
    results = []
    for metric, field in enumerate(LABEL_FIELDS):
        for step in sorted(rows.lead_hours.unique()):
            mask = rows.lead_hours.to_numpy() == step
            for index, name in enumerate(CALENDAR_INPUTS):
                constituent = values[mask, index, metric]
                results.append(dict(metric=field, lead=int(step), feature=name,
                                    global_mean_absolute=float(np.abs(constituent).mean()),
                                    latest_contribution=float(constituent[-1]),
                                    base_value=float(bases[mask, metric][-1]),
                                    raw_prediction=float(raw[mask, metric][-1]),
                                    issue_time=rows.loc[mask, "issue_time"].iloc[-1].isoformat(),
                                    model="random_forest", version=path.name))
    write_parquet(pd.DataFrame(results), path / "shap.parquet")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version")
    args = parser.parse_args()
    if not args.version.isalnum():
        parser.error("Invalid model version")
    settings = get_settings()
    explain(settings.artifact_dir / "registry" / args.version, settings.city_id, settings.timezone)
