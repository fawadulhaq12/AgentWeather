"""Select strictly improving candidates using the same validation rows."""
from src.features.targets import LABEL_FIELDS
from src.models.evaluation import angular_error, metrics

def choose_models(actual, candidates, *, incumbent=None):
    scores, selected = {}, {}
    for i, metric in enumerate(LABEL_FIELDS):
        if metric.startswith("wind_direction"):
            j = LABEL_FIELDS.index("wind_direction_sin")
            score = lambda values: angular_error(actual[:, j:j+2], values[:, j:j+2])
        else:
            score = lambda values: metrics(actual[:, i], values[:, i])["rmse"]
        scores[metric] = {name: score(values) for name, values in candidates.items()}
        current = incumbent.get(metric, "seasonal_naive") if incumbent else "seasonal_naive"
        current = current if current in candidates else "seasonal_naive"
        eligible = {k: v for k, v in scores[metric].items() if v is not None}
        best = min(eligible, key=eligible.get, default=current)
        selected[metric] = best if best in eligible and eligible[best] < eligible.get(current, float("inf")) else current
    return selected, scores
