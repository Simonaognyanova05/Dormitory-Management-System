import math
import threading
import time
from collections import deque

from app.common.errors import ApiError


class TooManyAttempts(ApiError):
    def __init__(self, retry_after: int, message: str) -> None:
        super().__init__(
            429,
            "too_many_attempts",
            message,
            {"retry_after_seconds": retry_after},
        )


class AttemptLimiter:
    """Counts attempts per key (email or IP) in a time window, in memory (one worker process).

    `record` checks and counts in one locked step, before the slow password check,
    so parallel requests cannot all slip through.
    """

    def __init__(self, max_attempts: int, window_seconds: int, message: str) -> None:
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self.message = message
        self._attempts: dict[str, deque[float]] = {}
        self._lock = threading.Lock()
        self._last_sweep = time.monotonic()

    def _recent(self, key: str, now: float) -> deque[float] | None:
        times = self._attempts.get(key)
        if times is None:
            return None
        while times and now - times[0] >= self.window_seconds:
            times.popleft()
        if not times:
            del self._attempts[key]
            return None
        return times

    def _sweep(self, now: float) -> None:
        if now - self._last_sweep < self.window_seconds:
            return
        self._last_sweep = now
        for key in list(self._attempts):
            self._recent(key, now)

    def record(self, key: str) -> float:
        """Count one attempt, or raise 429. Returns the stamp that `forgive` takes."""
        with self._lock:
            now = time.monotonic()
            self._sweep(now)
            times = self._recent(key, now)
            if times is not None and len(times) >= self.max_attempts:
                wait = self.window_seconds - (now - times[0])
                raise TooManyAttempts(retry_after=max(1, math.ceil(wait)), message=self.message)
            self._attempts.setdefault(key, deque()).append(now)
            return now

    def forgive(self, key: str, stamp: float) -> None:
        with self._lock:
            times = self._attempts.get(key)
            if times is None:
                return
            try:
                times.remove(stamp)
            except ValueError:
                return
            if not times:
                del self._attempts[key]

    def reset(self, key: str) -> None:
        with self._lock:
            self._attempts.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._attempts.clear()


_LOGIN_MESSAGE = "Too many failed login attempts. Try again later."

# 5 wrong passwords for one email, or 20 from one computer, in 15 minutes.
by_email = AttemptLimiter(max_attempts=5, window_seconds=15 * 60, message=_LOGIN_MESSAGE)
by_ip = AttemptLimiter(max_attempts=20, window_seconds=15 * 60, message=_LOGIN_MESSAGE)

# 10 registrations (successful or not) from one computer in an hour.
registrations_by_ip = AttemptLimiter(
    max_attempts=10,
    window_seconds=60 * 60,
    message="Too many registrations from this address. Try again later.",
)
