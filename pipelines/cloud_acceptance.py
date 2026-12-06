"""Bounded Hopsworks acceptance using existing, validated local artifacts."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

from config.settings import ConfigurationError, get_settings
from pipelines.cloud_pipeline import reference_training_path
from src.features.targets import LABEL_FIELDS
from src.features.training_data import CALENDAR_INPUTS, KEYS, calendar_design, validate_keys
from src.storage.feature_store import HopsworksTables, LocalTables, events, record
from src.storage.hopsworks_connection import connect_hopsworks, sdk_call
from src.storage.model_registry import ARTIFACT_FILES, HopsworksRegistry, LocalRegistry
from src.utils.service_errors import ServiceError, quiet_provider_output

TABLE = "readiness_calendar"
PRIMARY_KEYS = ["city_id", "issue_time", "lead_hours"]
LABELS = [f"target_{field}" for field in LABEL_FIELDS]
FEATURES = list(dict.fromkeys([*KEYS, *CALENDAR_INPUTS]))


def reference_sample(data: pd.DataFrame, city: str, timezone: str) -> pd.DataFrame:
    """Use two training issues with exact leads and calendar-only predictors."""
    pool = data.loc[data.city_id.eq(city) & data.split.eq("train")]
    complete = pool.groupby("issue_time").lead_hours.transform("size").eq(24)
    pool = pool.loc[complete].sort_values(PRIMARY_KEYS)
    origins = pool.issue_time.drop_duplicates().head(2)
    sample = pool.loc[pool.issue_time.isin(origins), FEATURES + LABELS].copy()
    if len(sample) != 48 or sample[LABELS].isna().any().any():
        raise ValueError("Need two complete audited training origins for acceptance")
    validate_keys(sample)
    known = calendar_design(sample, timezone)
    if not np.allclose(sample[list(CALENDAR_INPUTS)], known[list(CALENDAR_INPUTS)], rtol=1e-6, atol=1e-7):
        raise ValueError("Sample predictors differ from the as-issued calendar contract")
    sample["event_ms"] = sample.issue_time.astype("datetime64[ns, UTC]").astype("int64") // 1_000_000
    return sample


def verify_sample(tables, sample):
    """Verify the Feature Group and Feature View without seeding production training."""
    tables.upsert(TABLE, sample, PRIMARY_KEYS)
    tables.upsert(TABLE, sample, PRIMARY_KEYS)
    tables.training_view(TABLE, LABELS)
    trained, _ = tables.read_training(TABLE)
    stored = tables.read(TABLE)
    stored_ms = pd.to_datetime(stored.issue_time, utc=True).astype("datetime64[ns, UTC]").astype("int64") // 1_000_000
    if not stored.event_ms.eq(stored_ms).all():
        raise ValueError("Stored feature event time does not match the sample issue time")
    for received in (stored, trained):
        received = received.copy()
        for name in ("issue_time", "target_time"):
            received[name] = pd.to_datetime(received[name], utc=True).astype("datetime64[ns, UTC]")
        columns = FEATURES + LABELS
        expected = sample.loc[:, columns].sort_values(PRIMARY_KEYS).reset_index(drop=True)
        actual = received.loc[:, columns].sort_values(PRIMARY_KEYS).reset_index(drop=True)
        pd.testing.assert_frame_equal(actual, expected, check_dtype=False, check_exact=False)
    return len(sample)


def active_pointers(tables, city):
    related = [entry for entry in events(tables, "active_models") if entry.get("city_id", city) == city]
    return related[-1]["active"] if related else {}


def local_models(root, city):
    pointers = active_pointers(LocalTables(root / "ledger"), city)
    if set(pointers) != set(LABEL_FIELDS):
        raise ValueError("Missing complete validated local active model policy")
    registry = LocalRegistry(root / "registry")
    versions = sorted({entry["version"] for entry in pointers.values()})
    sizes = {}
    for version in versions:
        _, _, path = registry.bundle(version)
        sizes[version] = sum((path / name).stat().st_size for name in ARTIFACT_FILES)
    return pointers, sizes


def restore_models(tables, source, downloaded, pointers, features, city):
    """Restore the exact local serving pointers after verifying a registry round trip."""
    current = active_pointers(tables, city)
    if current and current != pointers:
        raise ValueError("The cloud already has a different active policy")
    versions = sorted({entry["version"] for entry in pointers.values()})
    published = {version: source.publish(version) for version in versions}
    for version in versions:
        for family in ("seasonal_naive", "sarimax", "random_forest", "lstm"):
            expected = source.predict(version, family, features)
            actual = downloaded.predict(version, family, features)
            if not np.isfinite(actual).all():
                raise ValueError("Downloaded model produced nonfinite predictions")
            np.testing.assert_allclose(actual, expected, rtol=1e-6, atol=1e-7)
    if not current:
        timestamp = pd.Timestamp.now(tz="UTC")
        record(tables, "active_models", f"{city}|validated-local-restore", timestamp,
               {"city_id": city, "active": pointers, "time": timestamp.isoformat(),
                "basis": "validated_local_registry_restore"})
    if active_pointers(tables, city) != pointers:
        raise ValueError("The restored cloud active policy could not be read back")
    return published


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-artifacts", type=Path, help="Directory with the validated local ledger and registry")
    parser.add_argument("--project-id", type=int, help="Expected numeric ID of the authorized Hopsworks project")
    parser.add_argument("--confirm-free-project", action="store_true", help="Allow bounded writes on a verified ongoing Free project")
    parser.add_argument("--restore-models", action="store_true", help="Restore verified bundles after the sample passes")
    args = parser.parse_args()
    if (args.project_id is not None) != args.confirm_free_project or (args.restore_models and not args.confirm_free_project):
        parser.error("Live checks require --project-id and --confirm-free-project")
    settings = get_settings()
    source_root = args.source_artifacts or settings.artifact_dir
    try:
        data = pd.read_parquet(reference_training_path(settings))
        sample = reference_sample(data, settings.city_id, settings.timezone)
        report = {"sample_rows": len(sample), "mode": "local_preflight"}
        if not args.confirm_free_project or args.restore_models:
            pointers, sizes = local_models(source_root, settings.city_id)
            report["bundle_bytes"] = sizes
        if args.confirm_free_project:
            with quiet_provider_output():
                with connect_hopsworks(settings) as project:
                    if int(project.id) != args.project_id:
                        raise ValueError("Connected Hopsworks project ID differs from the requested project")
                    tables = HopsworksTables(sdk_call("feature store", project.get_feature_store))
                    report.update(mode="live_cloud", confirmed_sample_rows=verify_sample(tables, sample),
                                  feature_group=f"agentweather_{TABLE}", feature_view=f"agentweather_{TABLE}_view")
                    if args.restore_models:
                        remote = sdk_call("model registry", project.get_model_registry)
                        source = HopsworksRegistry(source_root / "registry", remote)
                        with TemporaryDirectory(dir=settings.artifact_dir) as cache:
                            downloaded = HopsworksRegistry(Path(cache), remote)
                            features = sample.loc[sample.issue_time.eq(sample.issue_time.iloc[0]), FEATURES]
                            report["registry_versions"] = restore_models(
                                tables, source, downloaded, pointers, features, settings.city_id)
    except (ConfigurationError, ServiceError) as error:
        print(f"Cloud acceptance blocked: {error}")
        return 1
    except (OSError, AttributeError, KeyError, ValueError, AssertionError) as error:
        print(f"Cloud acceptance failed an input or round-trip check ({type(error).__name__})")
        return 1
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
