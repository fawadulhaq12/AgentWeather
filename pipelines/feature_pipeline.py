"""Build the same point-in-time feature batch from archived or live inputs."""
import argparse
import os
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from config.settings import Settings, get_settings
from src.features.alignment import CAMS, WEATHER, align_hourly
from src.features.cleaning import impute_causally, validate_measurements
from src.features.engineering import INPUTS, LAGS, engineer_features
from src.features.targets import make_targets
from src.ingestion.historical_data import location_key, write_parquet
from src.ingestion.http import IngestionError
from src.ingestion.openmeteo import fetch_air_forecast, fetch_weather_forecast
from src.ingestion.schema import DataKind
from src.storage.feature_batches import FeatureBatchStore, LocalFeatureBatchStore

WEATHER_SOURCE = "openmeteo_weather_forecast"
AIR_SOURCE = "openmeteo_cams_forecast"
FEATURE_CONTRACT = {
    **{field: (field, None, (WEATHER_SOURCE,)) for field in WEATHER},
    **{field: (field, None, (AIR_SOURCE,)) for field in CAMS},
    "aqi_us_modeled": ("aqi", "us_aqi", (AIR_SOURCE,)),
}


@dataclass(frozen=True)
class PreparedFeatures:
    point_in_time: pd.DataFrame
    features: pd.DataFrame
    quality: pd.DataFrame
    targets: pd.DataFrame | None


def build_features(
    raw: pd.DataFrame, settings: Settings, first: pd.Timestamp, last: pd.Timestamp,
    *, reference: pd.DataFrame | None = None,
) -> PreparedFeatures:
    """Validate and align provider data without using the reference as input."""
    # Other products remain reference/diagnostic data and cannot enter this contract.
    raw = raw.loc[
        raw["source"].isin((WEATHER_SOURCE, AIR_SOURCE))
        & raw["kind"].eq(DataKind.PROVIDER_FORECAST.value)
    ]
    if raw.empty:
        raw = pd.DataFrame(columns=("city_id", "source", "kind", "aqi_scale"))
    clean, _ = validate_measurements(raw)
    point = align_hourly(
        clean, first, last, city_id=settings.city_id, contract=FEATURE_CONTRACT,
        allow_captured_forecasts=True,
    )
    point = impute_causally(point)
    features = engineer_features(point, timezone=settings.timezone)
    quality = pd.DataFrame([
        {
            "metric": field, "hours": len(features),
            "missing_before_imputation": int(features[f"{field}__missing"].sum()),
            "imputed_hours": int(features[f"{field}__imputed"].sum()),
            "available_after_imputation": int(point[field].notna().sum()),
            "physically_invalid_input_records": int(clean.get(
                f"{FEATURE_CONTRACT[field][0]}__quality", pd.Series(dtype="string")
            ).eq("invalid").sum()),
        }
        for field in INPUTS
    ])
    targets = make_targets(reference, horizon=settings.forecast_hours) if reference is not None else None
    return PreparedFeatures(point, features, quality, targets)


def persist_features(
    batch: PreparedFeatures, directory: Path, *, store: FeatureBatchStore | None = None,
) -> None:
    """Persist a validated batch through the storage boundary and keep QA local."""
    store = store if store is not None else LocalFeatureBatchStore(directory)
    store.write_features(batch.features)
    write_parquet(batch.quality, directory / "feature_quality.parquet")


def snapshot_root(settings: Settings) -> Path:
    return settings.raw_dir / location_key(settings) / "forecast_snapshots"


def capture_forecasts(settings: Settings, *, sources: tuple[str, ...] = (WEATHER_SOURCE, AIR_SOURCE)) -> list[Path]:
    """Persist prospective provider captures once per source and UTC capture hour."""
    slots = []
    for source, fetch in (
        (WEATHER_SOURCE, fetch_weather_forecast), (AIR_SOURCE, fetch_air_forecast),
    ):
        if source not in sources:
            continue
        capture_hour = pd.Timestamp(datetime.now(UTC)).floor("h")
        path = snapshot_root(settings) / source / f"{capture_hour:%Y%m%dT%HZ}.parquet"
        if not path.exists():
            rows = fetch(settings)
            if not rows or any(
                row.source != source or row.kind != DataKind.PROVIDER_FORECAST
                or row.ephemeral or row.city_id != settings.city_id or row.ingested_at.tzinfo is None
                for row in rows
            ):
                raise IngestionError("Unexpected source or provenance in forecast snapshot")
            # The request may complete after the next UTC hour starts.
            actual_slot = pd.Timestamp(max(row.ingested_at for row in rows)).tz_convert("UTC").floor("h")
            path = path.with_name(f"{actual_slot:%Y%m%dT%HZ}.parquet")
            frame = pd.DataFrame([
                {**asdict(row), "kind": str(row.kind),
                 "aqi_scale": str(row.aqi_scale) if row.aqi_scale else None}
                for row in rows
            ]).drop_duplicates("observation_time")
            if path.exists():
                slots.append(path)
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            # An atomic hard link publishes only the first successful capture,
            # even when two processes race to initialize the same source-hour.
            with TemporaryDirectory(dir=path.parent) as temp:
                candidate = Path(temp) / "capture.parquet"
                write_parquet(frame, candidate)
                try:
                    os.link(candidate, path)
                except FileExistsError:
                    pass
        slots.append(path)
    return slots


def read_snapshots(settings: Settings, first: pd.Timestamp, last: pd.Timestamp) -> pd.DataFrame:
    """Read only captures that can contribute within the configured feature window."""
    earliest = first - pd.Timedelta(hours=settings.forecast_hours + 2)
    paths = []
    for source in (WEATHER_SOURCE, AIR_SOURCE):
        for path in sorted((snapshot_root(settings) / source).glob("*.parquet")):
            capture = pd.to_datetime(path.stem, format="%Y%m%dT%HZ", utc=True)
            if earliest <= capture <= last:
                paths.append(path)
    if not paths:
        return pd.DataFrame(columns=("source", "kind"))
    frames = [pd.read_parquet(path) for path in paths]
    columns = list(dict.fromkeys(column for frame in frames for column in frame.columns))
    return pd.concat(
        [frame.dropna(axis=1, how="all") for frame in frames], ignore_index=True,
    ).reindex(columns=columns)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", action="store_true", help="Capture both keyless forecast feeds once")
    parser.add_argument("--origin", help="Optional whole-hour ISO-8601 origin with timezone")
    args = parser.parse_args()
    settings = get_settings()
    try:
        if args.capture:
            for path in capture_forecasts(settings):
                print(f"Snapshot: {path.relative_to(settings.data_dir)}")
        now = pd.Timestamp(datetime.now(UTC))
        last = pd.Timestamp(args.origin) if args.origin else now.floor("h")
        if last.tzinfo is None or last.floor("h") != last:
            raise ValueError("Origin must be a whole hour with a timezone")
        last = last.tz_convert("UTC")
        if last > now.ceil("h"):
            raise ValueError("Origin cannot go past the next UTC hour")
        # Include the lookback plus the quality imputer's preceding donor window.
        first = last - pd.Timedelta(hours=max(LAGS) + 3)
        batch = build_features(read_snapshots(settings, first, last), settings, first, last)
        directory = settings.processed_dir / location_key(settings) / "live_features" / last.strftime("%Y%m%dT%HZ")
        # Save the serving row only; keep lookback calculation local.
        store = LocalFeatureBatchStore(directory)
        store.write_features(batch.features.tail(1))
        write_parquet(batch.quality, directory / "lookback_quality.parquet")
        state = "preview for upcoming UTC hour" if last > now else "completed UTC hour"
        values = batch.point_in_time.iloc[-1][list(INPUTS)].notna().sum()
        print(f"{state}: {last.isoformat()}; {values}/{len(INPUTS)} current measurements")
        print(f"Features: {store.path}")
    except (IngestionError, ValueError, OSError) as error:
        print(f"Feature pipeline failed: {error}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
