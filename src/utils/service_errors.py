"""Safe errors for external transports that may include secrets in exceptions."""


class ServiceError(RuntimeError):
    """An error safe to surface in a diagnostic or caller log."""

    def __init__(self, message: str, *, status: int | None = None, reachable: bool | None = None):
        super().__init__(message)
        self.status = status
        self.reachable = reachable if status is None else True
