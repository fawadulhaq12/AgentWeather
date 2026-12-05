"""Deterministic multi-output forest. Binary leaf means are rain probabilities."""
from sklearn.ensemble import RandomForestRegressor

def fit_forest(X, y, depth):
    return RandomForestRegressor(n_estimators=20, max_depth=depth, min_samples_leaf=12,
                                 random_state=42, n_jobs=2).fit(X, y)
