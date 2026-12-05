"""Score screening rules against modeled references on identical forecast pairs."""
import numpy as np
import yaml

from config.settings import ROOT
from src.agents.alert_agent import RULES


def hazard_flags(values, rules):
    flags = {}
    for metric, (category, thresholds) in RULES.items():
        if metric not in values:
            continue
        value = np.asarray(values[metric], dtype=float)
        if metric == "rain_occurrence":
            value = value * 100
        hit = np.zeros(len(value), dtype=bool)
        for rule, (operator, _) in thresholds.items():
            threshold = rules[category][rule]
            hit |= value >= threshold if operator == ">=" else value <= threshold
        flags[category] = flags.get(category, np.zeros(len(value), dtype=bool)) | hit
    return flags


def evaluate_advisories(actual, forecast):
    """Report category-specific misses and false alarms per origin/valid hour."""
    config = yaml.safe_load((ROOT / "config/alert_thresholds.yaml").read_text(encoding="utf-8"))
    predicted = hazard_flags(forecast, config)
    reference = hazard_flags(actual, config)
    rows = []
    for category, expected in reference.items():
        triggered = predicted[category]
        tp, fp = int((triggered & expected).sum()), int((triggered & ~expected).sum())
        fn, tn = int((~triggered & expected).sum()), int((~triggered & ~expected).sum())
        rows.append({"category": category, "observations": len(expected), "true_positives": tp,
                     "false_alarms": fp, "misses": fn, "true_negatives": tn,
                     "precision": tp / (tp + fp) if tp + fp else None,
                     "recall": tp / (tp + fn) if tp + fn else None,
                     "false_alarm_rate": fp / (fp + tn) if fp + tn else None})
    return rows
