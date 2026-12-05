"""Seasonal Fourier regressors with SARIMAX AR errors."""
import numpy as np
from statsmodels.tsa.statespace.sarimax import SARIMAX

TERMS = ["hour_sin", "hour_cos", "day_of_year_sin", "day_of_year_cos"]

class SeasonalAR:
    def __init__(self, order, *, annual=True):
        self.order = order
        self.terms = TERMS if annual else TERMS[:2]

    def fit(self, X, y):
        self.coefficients = []
        for target in np.asarray(y, dtype=float).T:
            mean, scale = np.mean(target), max(np.std(target), 1e-6)
            normalized = (target - mean) / scale
            model = SARIMAX(normalized, exog=X[self.terms], order=(self.order, 0, 0), trend="c")
            if self.order:
                fit = model.fit(disp=False, maxiter=60, cov_type="none")
                if not fit.mle_retvals.get("converged", False):
                    raise ValueError("SARIMAX optimization did not converge")
            else:
                design = np.column_stack([np.ones(len(X)), X[self.terms]])
                coefficients = np.linalg.lstsq(design, normalized, rcond=None)[0]
                variance = max(float(np.mean((normalized - design @ coefficients) ** 2)), 1e-10)
                fit = model.filter([*coefficients, variance])
            parameters = dict(zip(fit.param_names, fit.params, strict=True))
            ar = parameters.get("ar.L1", 0.0)
            self.coefficients.append([mean + scale * parameters["intercept"] / (1 - ar),
                                      *[scale * parameters[t] for t in self.terms]])
        self.coefficients = np.array(self.coefficients).T
        return self

    def predict(self, X):
        # Frozen long-gap expectation. No unverified recent reference is assimilated.
        return np.column_stack([np.ones(len(X)), X[getattr(self, "terms", TERMS)]]) @ self.coefficients
