"""Shared HTTP transport with bounded retries and redacted diagnostics."""
import logging
import time
from collections.abc import Mapping
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any

import requests

from config.settings import Settings

logger = logging.getLogger(__name__)


class IngestionError(RuntimeError):
    """A safe-to-report provider or payload failure."""

    def __init__(self, message: str, *, status: int | None = None, reachable: bool | None = None):
        super().__init__(message)
        self.status = status
        self.reachable = True if status is not None else reachable


def _retry_after(value: str | None) -> float:
    if not value:
        return 0
    try:
        if value.isascii() and value.isdecimal():
            return int(value)
        return max(0, (parsedate_to_datetime(value) - datetime.now(UTC)).total_seconds())
    except (ValueError, TypeError, OverflowError):
        return 0


def get_json(
    source: str, url: str, params: Mapping[str, Any], settings: Settings
) -> dict[str, Any]:
    """Get a JSON object. Log safe fields only and never follow redirects."""
    for attempt in range(1, settings.attempts + 1):
        retry_after = 0
        status = None
        try:
            response = requests.get(
                url, params=params, timeout=settings.timeout_seconds, allow_redirects=False
            )
        except requests.exceptions.SSLError:
            reason, retryable = "TLS error", False
        except (requests.Timeout, requests.ConnectionError):
            reason, retryable = "network timeout or connection failure", True
        except requests.RequestException:
            reason, retryable = "request failed", False
        else:
            status = response.status_code
            if 200 <= status < 300:
                try:
                    payload = response.json()
                except ValueError:
                    raise IngestionError(f"{source}: invalid JSON", status=status) from None
                if not isinstance(payload, dict):
                    raise IngestionError(f"{source}: expected a JSON object", status=status)
                logger.info("provider_response", extra={"provider": source, "http_status": status})
                return payload
            reason = f"HTTP {status}"
            retryable = status in (408, 429) or 500 <= status < 600
            if retryable:
                retry_after = _retry_after(response.headers.get("Retry-After"))
        logger.warning(
            "provider_request_failed",
            extra={"provider": source, "attempt": attempt, "http_status": status, "reason": reason},
        )
        if not retryable or attempt == settings.attempts or retry_after > settings.max_retry_delay:
            raise IngestionError(f"{source}: {reason}", status=status, reachable=False)
        delay = min(settings.max_retry_delay, settings.backoff_seconds * 2 ** (attempt - 1))
        time.sleep(max(delay, retry_after))
    raise AssertionError("settings must permit at least one attempt")
