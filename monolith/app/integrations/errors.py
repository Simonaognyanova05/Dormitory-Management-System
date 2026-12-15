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


def error_from_response(service: str, response: httpx.Response) -> ServiceError:
    """A service's {"error": {"code", "message", "retryable"}} answer (the OCR and AI evaluation services)."""
    try:
        error = response.json()["error"]
    except (ValueError, KeyError, TypeError):
        error = {}

    retry_after = (error.get("details") or {}).get("retryAfterSeconds")
    if retry_after is None and response.headers.get("Retry-After", "").isdigit():
        retry_after = float(response.headers["Retry-After"])

    return ServiceError(
        service,
        response.status_code,
        error.get("code", "http_error"),
        error.get("message", response.reason_phrase),
        error.get("retryable", response.status_code in (502, 503, 504)),
        retry_after,
    )
