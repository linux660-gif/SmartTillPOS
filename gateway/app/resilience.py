"""Circuit breakers and token-bucket rate limits (GW-5, GW-6). State is in memory: one limit per gateway process."""

from __future__ import annotations

import math
import time
from collections.abc import Callable
from dataclasses import dataclass

Clock = Callable[[], float]
CLOSED = "closed"
OPEN = "open"
HALF_OPEN = "half_open"


class CircuitBreaker:
    """Opens after `failure_threshold` failures in a row, fails fast while open, then lets one probe through."""

    def __init__(
        self,
        name: str,
        failure_threshold: int,
        reset_seconds: float,
        clock: Clock = time.monotonic,
    ) -> None:
        self.name = name
        self._threshold = failure_threshold
        self._reset_seconds = reset_seconds
        self._clock = clock
        self._state = CLOSED
        self._failures = 0
        self._opened_at = 0.0
        self._probing = False

    @property
    def state(self) -> str:
        if self._state == OPEN and self._clock() - self._opened_at >= self._reset_seconds:
            self._state = HALF_OPEN
            self._probing = False
        return self._state

    def allow(self) -> bool:
        state = self.state
        if state == CLOSED:
            return True
        if state == OPEN or self._probing:
            return False
        self._probing = True
        return True

    def record_success(self) -> None:
        self._state = CLOSED
        self._failures = 0
        self._probing = False

    def record_failure(self) -> None:
        if self.state == HALF_OPEN:
            self._open()
            return
        self._failures += 1
        if self._failures >= self._threshold:
            self._open()

    def release(self) -> None:
        """Give back a half-open probe that ended without an answer, for example when the client disconnected."""
        self._probing = False

    def _open(self) -> None:
        self._state = OPEN
        self._opened_at = self._clock()
        self._failures = 0
        self._probing = False


@dataclass(frozen=True)
class RateDecision:
    allowed: bool
    retry_after_seconds: int


class RateLimiter:
    """Token bucket per key: holds `per_minute` tokens and refills at `per_minute` tokens a minute."""

    IDLE_SECONDS = 600.0

    def __init__(self, clock: Clock = time.monotonic, max_keys: int = 50_000) -> None:
        self._clock = clock
        self._max_keys = max_keys
        self._buckets: dict[str, tuple[float, float]] = {}

    def check(self, key: str, per_minute: int) -> RateDecision:
        now = self._clock()
        capacity = float(per_minute)
        rate = capacity / 60.0
        tokens, last = self._buckets.get(key, (capacity, now))
        tokens = min(capacity, tokens + (now - last) * rate)
        if tokens >= 1.0:
            decision = RateDecision(allowed=True, retry_after_seconds=0)
            tokens -= 1.0
        else:
            decision = RateDecision(allowed=False, retry_after_seconds=max(1, math.ceil((1.0 - tokens) / rate)))
        self._buckets[key] = (tokens, now)
        if len(self._buckets) > self._max_keys:
            self._prune(now)
        return decision

    def _prune(self, now: float) -> None:
        idle = [key for key, (_, last) in self._buckets.items() if now - last > self.IDLE_SECONDS]
        for key in idle:
            del self._buckets[key]
