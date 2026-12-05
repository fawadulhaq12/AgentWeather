"""Matured model errors compared with validation at matching leads."""
import numpy as np


def score(errors, validation, *, minimum=24):
    errors, validation = np.asarray(errors), np.asarray(validation)
    valid = np.isfinite(errors) & np.isfinite(validation)
    if valid.sum() < minimum:
        return None
    return float(np.mean(errors[valid]) / max(np.mean(validation[valid]), 1e-9))
