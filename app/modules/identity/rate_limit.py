import math
import threading
import time
from collections import defaultdict, deque

from app.common.errors import ApiError


class TooManyAttempts(ApiError):
    def __init__(self, retry_after: int) -> None:
        super().__init__(
            429,
            "too_many_attempts",
            "Too many failed login attempts. Try again later.",
            {"retry_after_seconds": retry_after},
        )


class FailedLoginLimiter:
    """Counts failed logins per key (email or IP) in a time window.

    Kept in memory: it resets when the app restarts, which is fine for one server.
    """

    def __init__(self, max_failures: int, window_seconds: int) -> None:
        self.max_failures = max_failures
        self.window_seconds = window_seconds
        self._failures: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _forget_old(self, key: str, now: float) -> deque[float]:
        times = self._failures[key]
        while times and now - times[0] >= self.window_seconds:
            times.popleft()
        return times

    def check(self, key: str) -> None:
        """Raise 429 if this key has too many recent failures."""
        with self._lock:
            now = time.monotonic()
            times = self._forget_old(key, now)
            if len(times) >= self.max_failures:
                wait = self.window_seconds - (now - times[0])
                raise TooManyAttempts(retry_after=math.ceil(wait))

    def add_failure(self, key: str) -> None:
        with self._lock:
            self._failures[key].append(time.monotonic())

    def reset(self, key: str) -> None:
        with self._lock:
            self._failures.pop(key, None)


# 5 wrong passwords for one email, or 20 from one computer, in 15 minutes.
by_email = FailedLoginLimiter(max_failures=5, window_seconds=15 * 60)
by_ip = FailedLoginLimiter(max_failures=20, window_seconds=15 * 60)
