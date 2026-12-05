"""Run AgentWeather locally or against Hopsworks with explicit authorization."""
import argparse
from contextlib import contextmanager

import pandas as pd

from config.settings import get_settings
from src.agents.graph import build_graph
from src.storage.feature_store import HopsworksTables, LocalTables
from src.storage.hopsworks_connection import connect_hopsworks, sdk_call
from src.storage.model_registry import HopsworksRegistry, LocalRegistry, promote


@contextmanager
def backends(settings, cloud):
    root = settings.artifact_dir / "registry"
    if cloud:
        with connect_hopsworks(settings) as project:
            yield (HopsworksTables(sdk_call("get feature store", project.get_feature_store)),
                   HopsworksRegistry(root, sdk_call("get model registry", project.get_model_registry)))
    else:
        yield LocalTables(settings.artifact_dir / "ledger"), LocalRegistry(root)


def run(settings, store, registry, origin):
    state = build_graph().invoke({"store": store, "registry": registry, "settings": settings,
                                  "issue_time": origin, "run_id": f"{settings.city_id}-{origin:%Y%m%dT%HZ}"})
    print(f"Run {state['run_id']}: {len(state['forecasts'])} rows and {len(state['alerts'])} alerts")
    request = state.get("retraining_id")
    if request:
        import os
        if path := os.getenv("GITHUB_OUTPUT"):
            with open(path, "a", encoding="utf-8") as output:
                output.write(f"retraining_id={request}\n")
    return state


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cloud", action="store_true")
    parser.add_argument("--promote")
    parser.add_argument("--origin")
    args = parser.parse_args()
    settings = get_settings()
    now = pd.Timestamp.now(tz="UTC")
    origin = pd.Timestamp(args.origin) if args.origin else now.ceil("h")
    if origin.tzinfo is None or origin not in (now.floor("h"), now.ceil("h")):
        raise ValueError("Use the current or upcoming UTC hour with an explicit timezone")
    origin = origin.tz_convert("UTC")
    with backends(settings, args.cloud) as (store, registry):
        if args.promote:
            if args.cloud:
                registry.publish(args.promote)
            print(promote(store, registry, args.promote, settings.city_id, settings.timezone))
            return
        run(settings, store, registry, origin)


if __name__ == "__main__":
    main()
