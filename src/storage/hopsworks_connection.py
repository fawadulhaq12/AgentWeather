"""Explicit, non-interactive connections for Hopsworks metadata and storage."""
from collections.abc import Iterator
from contextlib import contextmanager
from tempfile import TemporaryDirectory
from typing import Callable, TypeVar

import requests

from config.settings import Settings, hopsworks_endpoint, require_api_key, require_setting
from src.utils.service_errors import ServiceError

T = TypeVar("T")


def sdk_call(operation: str, call: Callable[[], T]) -> T:
    """Prevent SDK errors from exposing authentication material or server bodies."""
    try:
        return call()
    except requests.exceptions.SSLError:
        raise ServiceError(f"{operation}: TLS verification failed", reachable=False) from None
    except (requests.Timeout, requests.ConnectionError):
        raise ServiceError(f"{operation}: timeout or connection failure", reachable=False) from None
    except Exception as error:
        status = getattr(getattr(error, "response", None), "status_code", None)
        if type(status) is int and 100 <= status <= 599:
            raise ServiceError(f"{operation}: HTTP {status}", status=status) from None
        raise ServiceError(f"{operation}: SDK connection or configuration error") from None


@contextmanager
def connect_hopsworks(settings: Settings) -> Iterator:
    """Open the configured project with HTTPS verification and clean up local certs."""
    key = require_api_key("HOPSWORKS_API_KEY")
    project = require_setting("HOPSWORKS_PROJECT")
    host, port = hopsworks_endpoint()
    import hopsworks

    output = settings.artifact_dir
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="hopsworks-", dir=output) as cert_dir:
        project_handle = sdk_call("project login", lambda: hopsworks.login(
            host=host, port=port, project=project, api_key_value=key,
            hostname_verification=True, cert_folder=cert_dir, engine="python",
        ))
        try:
            yield project_handle
        finally:
            sdk_call("project logout", hopsworks.logout)
