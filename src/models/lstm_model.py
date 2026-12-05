"""CPU-friendly recurrent forecast over 24 known-ahead covariate steps."""
import numpy as np
from sklearn.preprocessing import StandardScaler

def fit_lstm(X, y, val_X, val_y, path, *, epochs=8, units=20):
    import tensorflow as tf

    tf.keras.utils.set_random_seed(42)
    sx, sy = StandardScaler().fit(X), StandardScaler().fit(y)
    def inputs(x):
        return sx.transform(x).astype("float32").reshape(-1, 24, x.shape[1])
    def labels(a):
        return sy.transform(a).astype("float32").reshape(-1, 24, y.shape[1])
    model = tf.keras.Sequential([
        tf.keras.layers.Input(shape=(24, X.shape[1])), tf.keras.layers.LSTM(units, return_sequences=True),
        tf.keras.layers.Dense(y.shape[1]),
    ])
    model.compile(optimizer="adam", loss="mse")
    x, target = inputs(X), labels(y)
    xv, tv = inputs(val_X), labels(val_y)
    best, patience = float("inf"), 0
    for _ in range(epochs):
        for i in range(0, len(x), 64):
            model.train_on_batch(x[i:i + 64], target[i:i + 64])
        score = np.mean((model(xv, training=False).numpy() - tv) ** 2)
        if score < best:
            best, patience = score, 0
            model.save(path)
        else:
            patience += 1
            if patience == 2:
                break
    return sx, sy


def predict_lstm(model, scalers, X):
    sx, sy = scalers
    inputs = sx.transform(X).astype("float32").reshape(-1, 24, X.shape[1])
    return sy.inverse_transform(model(inputs, training=False).numpy().reshape(len(X), -1))
