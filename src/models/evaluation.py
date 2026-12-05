"""Shared physical bounds and reference evaluation."""
import numpy as np
from src.features.targets import LABEL_FIELDS

BOUNDS = {"aqi_us_modeled": (0, None), "precipitation_mm": (0, None), "rain_mm": (0, None),
          "rain_occurrence": (0, 1), "humidity_pct": (0, 100), "uv_index": (0, None),
          "wind_speed_kmh": (0, None), "wind_direction_sin": (-1, 1), "wind_direction_cos": (-1, 1)}


def bound(values):
    result = np.asarray(values, dtype=float).copy()
    for i, metric in enumerate(LABEL_FIELDS):
        if metric in BOUNDS:
            result[:, i] = np.clip(result[:, i], *BOUNDS[metric])
    return result


def metrics(actual, predicted):
    actual, predicted = np.asarray(actual), np.asarray(predicted)
    keep = np.isfinite(actual) & np.isfinite(predicted)
    a, p = actual[keep], predicted[keep]
    if not len(a):
        return {"n": 0, "unavailable": int(len(actual)), "mae": None, "rmse": None, "r2": None}
    err = a - p
    mse = float(np.mean(err**2))
    variance = float(np.var(a))
    return {"n": len(a), "unavailable": int((~keep).sum()), "mae": float(np.mean(abs(err))),
            "rmse": mse**0.5, "r2": 1 - mse / variance if variance > 0 else None}


def angular_error(actual, predicted):
    a = np.arctan2(actual[:, 0], actual[:, 1])
    p = np.arctan2(predicted[:, 0], predicted[:, 1])
    valid = (np.linalg.norm(actual, axis=1) > 1e-6) & (np.linalg.norm(predicted, axis=1) > 1e-6)
    return float(np.mean(np.abs(np.rad2deg((p[valid] - a[valid] + np.pi) % (2*np.pi) - np.pi)))) if valid.any() else None
