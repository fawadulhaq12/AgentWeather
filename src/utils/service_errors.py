"""Safe errors for external transports that may include secrets in exceptions."""
from contextlib import contextmanager, redirect_stderr, redirect_stdout
import logging
from os import devnull


@contextmanager
def quiet_provider_output():
    """Suppress provider SDK output during a single-process CLI check."""
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        with open(devnull, "w", encoding="utf-8") as sink, redirect_stdout(sink), redirect_stderr(sink):
            yield
    finally:
        logging.disable(previous)


class ServiceError(RuntimeError):
    """An error safe to surface in a diagnostic or caller log."""

    def __init__(self, message: str, *, status: int | None = None, reachable: bool | None = None):
        super().__init__(message)
        self.status = status
        self.reachable = reachable if status is None else True
