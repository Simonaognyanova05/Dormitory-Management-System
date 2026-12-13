import httpx


class ServiceError(Exception):
    def __init__(
        self,
        service: str,
        status_code: int,
        code: str,
        message: str,
        retryable: bool,
        retry_after_seconds: float | None = None,
    ) -> None:
        super().__init__(f"{service}: {code} ({status_code}) {message}")
        self.service = service
        self.status_code = status_code
        self.code = code
        self.message = message
        self.retryable = retryable
        self.retry_after_seconds = retry_after_seconds


def transport_error(service: str, exc: httpx.HTTPError) -> ServiceError:
    if isinstance(exc, httpx.TimeoutException):
        return ServiceError(service, 504, "timeout", "Service did not respond in time.", True)
    return ServiceError(service, 503, "unreachable", "Could not connect to the service.", True)
