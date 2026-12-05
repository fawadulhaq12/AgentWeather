"""Local model artifact selection and Hopsworks registry bridge."""
import json
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

import joblib
import pandas as pd

from src.features.targets import LABEL_FIELDS
from src.features.training_data import calendar_design
from src.models.evaluation import angular_error, bound, metrics
from src.models.lstm_model import predict_lstm
from src.storage.feature_store import events, record
from src.storage.hopsworks_connection import sdk_call
from src.utils.service_errors import ServiceError

ARTIFACT_FILES = ("models.joblib", "lstm.keras", "metrics.parquet", "manifest.json")


class LocalRegistry:
    def __init__(self, root: Path):
        self.root = root
        self._bundles = {}
        self._recurrent = {}

    def bundle(self, version):
        if not version or not version.isalnum():
            raise ValueError("Invalid model version")
        if version not in self._bundles:
            path = self.root / version
            manifest = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
            if manifest["version"] != version:
                raise ValueError("Model version does not match its artifact manifest")
            if tuple(manifest["targets"]) != LABEL_FIELDS:
                raise ValueError("Model target contract does not match inference")
            self._bundles[version] = (manifest, joblib.load(path / "models.joblib"), path)
        return self._bundles[version]

    def predict(self, version, family, X):
        manifest, bundle, path = self.bundle(version)
        X = X[manifest["feature_names"]]
        if family == "lstm":
            if version not in self._recurrent:
                import tensorflow as tf
                self._recurrent[version] = tf.keras.models.load_model(path / "lstm.keras", compile=False)
            return bound(predict_lstm(self._recurrent[version], bundle["scalers"], X))
        return bound(bundle["models"][family].predict(X))


class HopsworksRegistry(LocalRegistry):
    def __init__(self, root, registry):
        super().__init__(root)
        self.registry = registry

    def _remote(self, version):
        try:
            return sdk_call("get registry model", lambda: self.registry.get_model(
                "agentweather_" + version.lower(), version=1))
        except ServiceError as error:
            if error.status == 404:
                return None
            raise

    def publish(self, version, *, feature_view=None):
        _, _, path = self.bundle(version)
        if (existing := self._remote(version)) is not None:
            return existing.version
        with TemporaryDirectory() as folder:
            for name in ARTIFACT_FILES:
                copyfile(path / name, Path(folder) / name)
            kwargs = {"feature_view": feature_view} if feature_view is not None else {}
            entity = sdk_call("create registry model", lambda: self.registry.python.create_model(
                name="agentweather_" + version.lower(), description="AgentWeather reference model bundle", **kwargs))
            saved = sdk_call("save registry model", lambda: entity.save(folder))
        return saved.version

    def bundle(self, version):
        if not version or not version.isalnum():
            raise ValueError("Invalid model version")
        if not (self.root / version / "manifest.json").is_file():
            entity = self._remote(version)
            if entity is None:
                raise ServiceError("Registered model version is missing", status=404)
            dest = self.root / version
            dest.mkdir(parents=True, exist_ok=True)
            with TemporaryDirectory(dir=dest) as folder:
                downloaded = Path(sdk_call("download registry model", lambda: entity.download(local_path=folder)))
                if not all((downloaded / name).is_file() for name in ARTIFACT_FILES):
                    raise ValueError("Incomplete registered model bundle")
                for name in ARTIFACT_FILES:
                    (downloaded / name).replace(dest / name)
        return super().bundle(version)


def promote(store, registry, version, city, timezone):
    """Re-score incumbent and winner on this candidate's validation origins."""
    manifest, _, path = registry.bundle(version)
    table = pd.read_parquet(path / "predictions.parquet")
    validation = table.loc[table.split.eq("validation") & table.model.eq("seasonal_naive")].copy()
    validation["city_id"] = city
    inputs = calendar_design(validation, timezone)
    actual = validation[[f"reference_{m}" for m in LABEL_FIELDS]].to_numpy()
    history = events(store, "active_models")
    history = [event for event in history if event.get("city_id", city) == city]
    active = history[-1]["active"].copy() if history else {}
    scores = {}
    cached = {}
    def predict(pointer):
        key = (pointer["version"], pointer["family"])
        if key not in cached:
            cached[key] = registry.predict(*key, inputs)
        return cached[key]
    for i, metric in enumerate(LABEL_FIELDS):
        candidate = {"version": version, "family": manifest["selected"][metric]}
        baseline = {"version": version, "family": "seasonal_naive"}
        incumbent = active.get(metric, baseline)
        prior, _, _ = registry.bundle(incumbent["version"])
        last_train = pd.Timestamp(prior["folds"]["train"]["last_origin"]) + pd.Timedelta(hours=24)
        if last_train >= validation.issue_time.min():
            scores[metric] = {"accepted": False, "reason": "incumbent_training_overlaps_validation"}
            continue
        if metric.startswith("wind_direction"):
            j = LABEL_FIELDS.index("wind_direction_sin")
            score = lambda pointer: angular_error(actual[:, j:j+2], predict(pointer)[:, j:j+2])
        else:
            score = lambda pointer: metrics(actual[:, i], predict(pointer)[:, i])["rmse"]
        a, b, c = score(candidate), score(incumbent), score(baseline)
        active[metric] = candidate if a is not None and b is not None and c is not None and a < min(b, c) else incumbent
        scores[metric] = {"candidate": a, "incumbent": b, "baseline": c,
                          "accepted": a is not None and b is not None and active[metric] == candidate and a < b}
    now = pd.Timestamp.now(tz="UTC")
    record(store, "active_models", f"{city}|{version}", now, {
        "active": active, "candidate_version": version, "city_id": city,
        "validation": scores, "time": now.isoformat(),
    })
    return active
