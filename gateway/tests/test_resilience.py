"""Circuit breaker and rate limiter, tested without HTTP so the state changes are easy to follow."""

from __future__ import annotations

from app.resilience import CircuitBreaker, RateLimiter
from support import FakeClock


def test_breaker_opens_at_the_threshold_and_allows_one_probe_after_reset():
    clock = FakeClock()
    breaker = CircuitBreaker("sale", failure_threshold=3, reset_seconds=30, clock=clock)

    for _ in range(2):
        assert breaker.allow()
        breaker.record_failure()
    assert breaker.state == "closed"

    assert breaker.allow()
    breaker.record_failure()
    assert breaker.state == "open"
    assert not breaker.allow()

    clock.advance(29)
    assert not breaker.allow()
    clock.advance(1)

    assert breaker.allow()  # the probe
    assert not breaker.allow()  # no second probe while the first is in flight
    breaker.record_success()
    assert breaker.state == "closed"
    assert breaker.allow()


def test_failed_probe_reopens_the_breaker_for_another_full_reset():
    clock = FakeClock()
    breaker = CircuitBreaker("sale", failure_threshold=1, reset_seconds=30, clock=clock)
    breaker.allow()
    breaker.record_failure()

    clock.advance(30)
    assert breaker.allow()
    breaker.record_failure()

    assert breaker.state == "open"
    clock.advance(29)
    assert not breaker.allow()


def test_a_released_probe_is_not_counted_as_a_failure():
    clock = FakeClock()
    breaker = CircuitBreaker("sale", failure_threshold=1, reset_seconds=30, clock=clock)
    breaker.allow()
    breaker.record_failure()

    clock.advance(30)
    assert breaker.allow()
    breaker.release()

    assert breaker.state == "half_open"
    assert breaker.allow()


def test_a_success_resets_the_failure_count():
    breaker = CircuitBreaker("sale", failure_threshold=2, reset_seconds=30, clock=FakeClock())
    breaker.record_failure()
    breaker.record_success()
    breaker.record_failure()
    assert breaker.state == "closed"


def test_rate_limiter_allows_a_burst_then_refills_per_key():
    clock = FakeClock()
    limiter = RateLimiter(clock=clock)

    allowed = [limiter.check("ip:1", per_minute=2).allowed for _ in range(3)]
    assert allowed == [True, True, False]

    denied = limiter.check("ip:1", per_minute=2)
    assert denied.allowed is False
    assert denied.retry_after_seconds == 30

    clock.advance(30)
    assert limiter.check("ip:1", per_minute=2).allowed
    assert limiter.check("ip:2", per_minute=2).allowed  # another key has its own bucket
