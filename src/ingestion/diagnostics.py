"""Read-only service diagnostics. Run status for a local-only presence check."""
import argparse
import logging
import os
from collections.abc import Callable, Sequence
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from time import perf_counter

from config.settings import ConfigurationError, Settings, configured, get_settings, groq_model
from src.ingestion.aqicn import fetch_station_air
from src.ingestion.http import IngestionError
from src.ingestion.openmeteo import (
    fetch_air_forecast, fetch_air_history, fetch_weather_forecast, fetch_weather_history,
)
from src.ingestion.openweather import POLLUTANTS, fetch_current_air, fetch_current_weather
from src.ingestion.schema import Reading
from src.storage.hopsworks_connection import connect_hopsworks, sdk_call
from src.utils.llm_client import complete_text, connect_groq, list_models
from src.utils.service_errors import ServiceError

SETUP = {
    "openweather": ("OPENWEATHER_API_KEY",),
    "aqicn": ("AQICN_API_KEY",),
    "hopsworks": ("HOPSWORKS_API_KEY", "HOPSWORKS_PROJECT", "HOPSWORKS_HOST"),
    "groq": ("GROQ_API_KEY",),
    "openmeteo": (),
}
CREDENTIAL_SETTINGS = tuple(dict.fromkeys(
    name for names in SETUP.values() for name in names
)) + ("GROQ_MODEL",)


@dataclass(frozen=True)
class Outcome:
    service: str
    check: str
    credentials: str
    connection: str
    authentication: str
    latency_ms: float | None = None
    availability: str = "unverified"
    error: str = ""
    action: str = ""


@contextmanager
def _quiet_sdk():
    """Mute wire logs and SDK output in this single-process diagnostic CLI."""
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        with open(os.devnull, "w", encoding="utf-8") as sink:
            with redirect_stdout(sink), redirect_stderr(sink):
                yield
    finally:
        logging.disable(previous)


def _action(service: str, status: int | None) -> str:
    if status == 429:
        return "Wait for the quota reset or Retry-After window before rerunning."
    if status == 401 and service == "openweather":
        return "Check the free API key and account activation. New OpenWeather keys can take time to activate."
    if status in (401, 403):
        return "Check the key, project or organization access, and the endpoint permissions."
    if status in (400, 404) and service == "groq":
        return "Check that GROQ_MODEL appears in the enabled model list."
    return "Check the provider status, endpoint configuration and local network before retrying."


def _inspect(service: str, check: str, call: Callable[[], str], *, authenticated: bool = False) -> Outcome:
    names = SETUP[service]
    missing = [name for name in names if not configured(name)]
    creds = "missing" if missing else ("configured" if names else "not required")
    if missing:
        return Outcome(
            service, check, creds, "not tested", "not tested",
            error="Missing " + ", ".join(missing), action="Enter the required values in the ignored local .env.",
        )
    start = perf_counter()
    try:
        with _quiet_sdk():
            data = call()
    except ConfigurationError as error:
        return Outcome(service, check, creds, "not tested", "not tested",
                       error=str(error), action="Correct the named local setting.")
    except (IngestionError, ServiceError) as error:
        status = error.status
        reachable = getattr(error, "reachable", None)
        connection = "reachable" if status or reachable else ("failed" if reachable is False else "unverified")
        auth = "not required" if not names else (
            "rejected" if status == 401 else "denied" if status == 403
            else "passed" if authenticated else "unverified"
        )
        action = (
            "Select a GROQ_MODEL from the authenticated catalogue."
            if service == "groq" and str(error) == "Selected model is absent from the enabled model list"
            else _action(service, status)
        )
        return Outcome(service, check, creds, connection, auth, (perf_counter() - start) * 1000,
                       error=str(error), action=action)
    except Exception:
        return Outcome(service, check, creds, "unverified", "unverified", (perf_counter() - start) * 1000,
                       error="Unexpected client failure", action="Verify local SDK versions and provider configuration.")
    return Outcome(service, check, creds, "passed", "passed" if names else "not required",
                   (perf_counter() - start) * 1000, availability=data)


def _readings(rows: list[Reading], fields: tuple[str, ...], *, station: bool = False) -> str:
    present = [field for field in fields if any(getattr(row, field) is not None for row in rows)]
    missing = [field for field in fields if field not in present]
    summary = f"{len(rows)} rows; fields present: {', '.join(present) or 'none'}"
    if missing:
        summary += "; unavailable: " + ", ".join(missing)
    if rows:
        summary += f"; UTC range {min(r.observation_time for r in rows).isoformat()} to {max(r.observation_time for r in rows).isoformat()}"
    if station and rows:
        row = rows[0]
        summary += f"; station ID {row.station_id or 'unavailable'}; age {row.age_seconds / 60:.1f} min"
        if row.station_distance_km is not None:
            summary += f"; station distance from request {row.station_distance_km:.1f} km"
    stale = sum("stale" in row.quality_flags or "future_time" in row.quality_flags for row in rows)
    return f"{summary}; stale/future-dated: {stale}"


def _hopsworks(settings: Settings) -> list[Outcome]:
    with_context = connect_hopsworks(settings)
    handles = []

    def login():
        handles.append(with_context.__enter__())
        return "Project authenticated"

    outcome = _inspect("hopsworks", "project login", login)
    if not handles:
        return [outcome] + [
            Outcome("hopsworks", check, outcome.credentials, "not tested", "not tested",
                    error="Project login did not succeed", action=outcome.action)
            for check in ("Feature Store", "Model Registry")
        ]
    project = handles[0]
    try:
        return [outcome,
                _inspect("hopsworks", "Feature Store", lambda: (
                    f"{len(sdk_call('feature group list', lambda: project.get_feature_store().get_feature_groups()))} readable feature groups"
                    "; creation permission unverified"
                ), authenticated=True),
                _inspect("hopsworks", "Model Registry", lambda: _registry(project), authenticated=True)]
    finally:
        try:
            with _quiet_sdk():
                with_context.__exit__(None, None, None)
        except ServiceError:
            pass


def _registry(project) -> str:
    sdk_call("model registry metadata", project.get_model_registry)
    return "Registry metadata readable; model registration permission unverified"


def _groq(settings: Settings, *, show_models: bool) -> list[Outcome]:
    enabled = []

    def models():
        with connect_groq(settings) as client:
            enabled.extend(list_models(client))
        summary = f"{len(enabled)} enabled models"
        if show_models:
            summary += "; " + ", ".join(enabled)
        return summary

    catalogue = _inspect("groq", "model catalogue", models)
    if catalogue.error:
        return [catalogue, Outcome("groq", "minimal completion", catalogue.credentials,
                                  "not tested", "not tested", error="Model listing did not succeed",
                                  action=catalogue.action)]

    def completion():
        model = groq_model()
        if model not in enabled:
            raise ServiceError("Selected model is absent from the enabled model list", reachable=True)
        with connect_groq(settings) as client:
            reply = complete_text(client, system="Follow the user request exactly.",
                                  prompt="Reply with the single word OK.", model=model, max_tokens=128)
        if reply.strip().strip(".").upper() != "OK":
            raise ServiceError("Probe response did not match the requested acknowledgement", reachable=True)
        return "Minimal generation returned the expected acknowledgement"

    return [catalogue, _inspect("groq", "minimal completion", completion, authenticated=True)]


def run(provider: str, settings: Settings, *, show_models: bool = False) -> list[Outcome]:
    results = []
    if provider in ("all", "openweather"):
        results.extend([
            _inspect("openweather", "current weather", lambda: _readings([fetch_current_weather(settings)], (
                "temperature_c", "humidity_pct", "precipitation_mm", "pressure_hpa", "wind_speed_kmh", "wind_direction_deg",
            ))),
            _inspect("openweather", "current air, 1–5 AQI", lambda: _readings(
                [fetch_current_air(settings)], ("aqi", *POLLUTANTS.values())
            )),
        ])
    if provider in ("all", "aqicn"):
        results.append(_inspect("aqicn", "nearest station AQI", lambda: _readings(
            [fetch_station_air(settings)], ("aqi",), station=True
        )))
    if provider in ("all", "hopsworks"):
        results.extend(_hopsworks(settings))
    if provider in ("all", "groq"):
        results.extend(_groq(settings, show_models=show_models))
    if provider in ("all", "openmeteo", "history"):
        day = datetime.now(UTC).date() - timedelta(days=settings.history_lag_days)
        weather = ("temperature_c", "humidity_pct", "precipitation_mm", "wind_speed_kmh", "wind_direction_deg")
        air = ("aqi", "uv_index", "pm25_ug_m3", "pm10_ug_m3")
        if provider != "history":
            results.extend([
                _inspect("openmeteo", "weather forecast", lambda: _readings(
                    fetch_weather_forecast(settings), (*weather, "uv_index")
                )),
                _inspect("openmeteo", "CAMS forecast", lambda: _readings(fetch_air_forecast(settings), air)),
            ])
        results.extend([
            _inspect("openmeteo", "ERA5 historical day", lambda: _readings(
                fetch_weather_history(settings, day, day), (*weather, "rain_mm")
            )),
            _inspect("openmeteo", "CAMS historical day", lambda: _readings(
                fetch_air_history(settings, day, day), air
            )),
        ])
    return results


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("provider", nargs="?", default="status", choices=("status", "all", *SETUP, "history"))
    parser.add_argument("--list-models", action="store_true", help="Show model IDs returned by the authenticated Groq catalogue")
    args = parser.parse_args(argv)
    if args.provider == "status":
        for name in CREDENTIAL_SETTINGS:
            print(f"{name}: {'configured' if configured(name) else 'missing'}")
        print("Open-Meteo: keyless")
        return 0

    try:
        settings = get_settings()
    except ConfigurationError as error:
        print(f"Configuration error: {error}")
        return 1
    print(f"Live diagnostics for {settings.city} ({settings.latitude:g}, {settings.longitude:g})")
    results = run(args.provider, settings, show_models=args.list_models)
    for item in results:
        latency = f"{item.latency_ms:.0f} ms" if item.latency_ms is not None else "not measured"
        print(f"{item.service} / {item.check} | credentials {item.credentials} | auth {item.authentication}"
              f" | connection {item.connection} | {latency}")
        print(f"  Availability: {item.availability}")
        if item.error:
            print(f"  Error: {item.error}\n  Action: {item.action}")
    return int(any(item.error for item in results))


if __name__ == "__main__":
    raise SystemExit(main())
