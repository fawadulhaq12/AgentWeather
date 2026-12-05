"""Feature batch interface and atomic local Parquet development adapter."""
from pathlib import Path
from typing import Protocol

import pandas as pd

from src.features.engineering import FEATURE_VERSION, validate_feature_schema
from src.ingestion.historical_data import write_parquet


class FeatureBatchStore(Protocol):
    def write_features(self, frame: pd.DataFrame) -> None: ...
    def read_features(self) -> pd.DataFrame: ...


class LocalFeatureBatchStore:
    """One schema-versioned batch per destination, with deterministic overwrite."""

    def __init__(self, directory: Path) -> None:
        self.path = directory / f"features_{FEATURE_VERSION}.parquet"

    def write_features(self, frame: pd.DataFrame) -> None:
        validate_feature_schema(frame)
        write_parquet(frame, self.path)

    def read_features(self) -> pd.DataFrame:
        frame = pd.read_parquet(self.path)
        validate_feature_schema(frame)
        return frame
