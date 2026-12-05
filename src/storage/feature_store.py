"""Local development tables and Hopsworks feature-group operations."""
from pathlib import Path
from typing import Protocol
import hashlib
import json
import time

import pandas as pd

from src.ingestion.historical_data import write_parquet
from src.storage.hopsworks_connection import sdk_call
from src.utils.service_errors import ServiceError


class Tables(Protocol):
    def upsert(self, name: str, frame: pd.DataFrame, keys: list[str]) -> None: ...
    def read(self, name: str) -> pd.DataFrame: ...
    def read_since(self, name: str, event_ms: int) -> pd.DataFrame: ...


def check_frame(frame, keys):
    if not keys or not set(keys).issubset(frame.columns) or frame[keys].isna().any().any():
        raise ValueError("Missing table primary key")
    if frame.duplicated(keys).any():
        raise ValueError("Duplicate primary key in write batch")


class LocalTables:
    def __init__(self, root: Path):
        self.root = root

    def read(self, name):
        path = self.root / f"{name}.parquet"
        return pd.read_parquet(path) if path.exists() else pd.DataFrame()

    def read_since(self, name, event_ms):
        path = self.root / f"{name}.parquet"
        return pd.read_parquet(path, filters=[("event_ms", ">=", event_ms)]) if path.exists() else pd.DataFrame()

    def upsert(self, name, frame, keys):
        check_frame(frame, keys)
        previous = self.read(name)
        if not previous.empty:
            previous = previous.loc[~previous.set_index(keys).index.isin(frame.set_index(keys).index)]
            if not previous.empty:
                frame = pd.concat([previous, frame], ignore_index=True)
        write_parquet(frame, self.root / f"{name}.parquet")


class HopsworksTables:
    """Same app interface over separate, versioned feature groups."""
    def __init__(self, store):
        self.store = store

    def upsert(self, name, frame, keys):
        check_frame(frame, keys)
        if frame.empty:
            return
        frame = frame.copy()
        for column in frame:
            if isinstance(frame[column].dtype, pd.DatetimeTZDtype):
                frame[column] = frame[column].dt.tz_convert("UTC").dt.tz_localize(None)
        group = sdk_call("get or create feature group", lambda: self.store.get_or_create_feature_group(
            name="agentweather_" + name, version=1, primary_key=keys,
            event_time="event_ms" if "event_ms" in frame.columns else None, online_enabled=False,
        ))
        for attempt in range(2):
            try:
                sdk_call("insert feature rows", lambda: group.insert(frame, write_options={"wait_for_job": True}))
                break
            except ServiceError as error:
                if attempt or error.status not in (429, 502, 503, 504):
                    raise
                time.sleep(1)

    def read(self, name):
        group = self._group(name)
        return sdk_call("read feature group", group.read) if group is not None else pd.DataFrame()

    def read_since(self, name, event_ms):
        """Bound the offline read by the group capture timestamp."""
        group = self._group(name)
        if group is None:
            return pd.DataFrame()
        return sdk_call("read recent feature rows", lambda: group.filter(group.event_ms >= event_ms).read())

    def _group(self, name):
        try:
            return sdk_call("get feature group", lambda: self.store.get_feature_group("agentweather_" + name, version=1))
        except ServiceError as error:
            if error.status == 404:
                return None
            raise

    def training_view(self, name, labels):
        group = sdk_call("get training feature group", lambda: self.store.get_feature_group(
            "agentweather_" + name, version=1))
        return sdk_call("create training feature view", lambda: self.store.get_or_create_feature_view(
            name="agentweather_" + name + "_view", version=1, query=group.select_all(), labels=labels))

    def read_training(self, name):
        """Read an in-memory, versioned training dataset from the Feature View."""
        view = sdk_call("get training feature view", lambda: self.store.get_feature_view(
            "agentweather_" + name + "_view", version=1))
        features, labels = sdk_call("read labelled training data", lambda: view.training_data(
            description="AgentWeather chronological modeled-reference inputs",
            primary_key=True, dataframe_type="pandas", statistics_config=False,
        ))
        if labels is None or not features.index.equals(labels.index):
            raise ValueError("Feature View did not provide aligned training labels")
        return pd.concat([features, labels], axis=1), view


def record(store: Tables, table: str, key: str, timestamp, data: dict) -> None:
    record_many(store, table, timestamp, [(key, data)])


def record_many(store: Tables, table: str, timestamp, entries) -> None:
    event_ms = int(pd.Timestamp(timestamp).timestamp() * 1000)
    rows = [{"event_id": hashlib.sha256(key.encode("utf-8")).hexdigest(),
             "event_ms": event_ms, "payload": json.dumps(data, allow_nan=False)}
            for key, data in entries]
    if rows:
        store.upsert(table, pd.DataFrame(rows), ["event_id"])


def events(store: Tables, table: str, *, since=None):
    frame = store.read(table) if since is None else store.read_since(table, int(since.timestamp() * 1000))
    return [json.loads(item) for item in frame.sort_values("event_ms").payload] if not frame.empty else []
