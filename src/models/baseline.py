"""Frozen daily profile from training labels only."""
import numpy as np

class SeasonalNaive:
    def fit(self, X, y):
        self.profile = np.asarray([y[X.hour.to_numpy() == hour][-1] for hour in range(24)])
        return self

    def predict(self, X):
        return self.profile[X.hour.to_numpy(dtype=int)]
