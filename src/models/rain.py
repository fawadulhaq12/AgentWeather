"""Rain probability calibration and a validation-only decision policy."""
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_curve
from sklearn.preprocessing import StandardScaler


def _log_odds(probability):
    p = np.clip(np.asarray(probability, dtype=float), 1e-5, 1 - 1e-5)
    return np.log(p / (1 - p)).reshape(-1, 1)


def calibrate(raw, observed):
    """Fit a one-variable logistic calibration on an independent earlier fold."""
    if np.unique(observed).size < 2:
        raise ValueError("Rain calibration needs both wet and dry validation examples")
    return LogisticRegression(random_state=42).fit(_log_odds(raw), observed)


def calibrated(model, raw):
    return model.predict_proba(_log_odds(raw))[:, 1]


def rain_scores(actual, probability, threshold):
    y, p = np.asarray(actual, dtype=bool), np.asarray(probability, dtype=float)
    yes = p >= threshold
    tp, fp = int((yes & y).sum()), int((yes & ~y).sum())
    fn, tn = int((~yes & y).sum()), int((~yes & ~y).sum())
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    return {
        "threshold": float(threshold), "brier": float(np.mean((p - y) ** 2)),
        "precision": precision, "recall": recall,
        "f1": 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else 0.0,
        "pr_auc": float(average_precision_score(y, p)) if y.any() else None,
        "false_alarm_rate": fp / (fp + tn) if fp + tn else 0.0,
        "tp": tp, "fp": fp, "fn": fn, "tn": tn,
    }


def threshold_for(actual, probability, *, maximum_false_alarm_rate=0.10):
    """Maximize validation F1 subject to a prespecified false-positive budget."""
    if np.unique(actual).size < 2:
        raise ValueError("Threshold validation needs both wet and dry examples")
    false_positive, recall, thresholds = roc_curve(actual, probability, drop_intermediate=False)
    positives = np.sum(actual)
    tp, fp = recall * positives, false_positive * (len(actual) - positives)
    f1 = 2 * tp / (positives + tp + fp)
    eligible = np.flatnonzero(false_positive <= maximum_false_alarm_rate)
    position = eligible[np.argmax(f1[eligible])]
    limit = float(thresholds[position])
    return limit if np.isfinite(limit) else 1.000001


def fit_weighted_lstm(features, rain, model_path, *, epochs=4):
    """Fit weighted binary cross-entropy on ordered groups of 24 forecast leads."""
    import tensorflow as tf

    tf.keras.utils.set_random_seed(42)
    scale = StandardScaler().fit(features)
    x = scale.transform(features).astype("float32").reshape(-1, 24, features.shape[1])
    y = np.asarray(rain, dtype="float32").reshape(-1, 24, 1)
    wet = np.count_nonzero(y)
    if not wet or wet == y.size:
        raise ValueError("Rain classifier needs both wet and dry training examples")
    weight = min(8.0, (y.size - wet) / wet)
    weights = np.where(y[:, :, 0] > 0.0, weight, 1.0).astype("float32")
    model = tf.keras.Sequential([
        tf.keras.Input(shape=x.shape[1:]),
        tf.keras.layers.LSTM(16, return_sequences=True),
        tf.keras.layers.Dense(1, activation="sigmoid"),
    ])
    model.compile(optimizer="adam", loss="binary_crossentropy")
    for _ in range(epochs):
        for first in range(0, len(x), 48):
            batch = slice(first, first + 48)
            model.train_on_batch(x[batch], y[batch], sample_weight=weights[batch])
    model.save(model_path)
    return model, scale


def lstm_probability(model, scale, features):
    x = scale.transform(features).astype("float32").reshape(-1, 24, features.shape[1])
    return model(x, training=False).numpy().ravel()
