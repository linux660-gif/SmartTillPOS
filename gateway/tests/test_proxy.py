"""Forwarding behaviour: retries (GET only), timeouts, unreachable services, circuit breaking and user rate limits."""

from __future__ import annotations

import httpx


def test_get_is_retried_on_503_then_succeeds(client, auth, services):
    replies = [httpx.Response(503, json={"error": {"code": "BUSY"}}), httpx.Response(200, json={"ok": True})]
    services.handlers["sale"] = lambda request: replies.pop(0)

    response = client.get("/api/v1/sale/sales/1", headers=auth())

    assert response.status_code == 200
    assert len(services.to("sale")) == 2


def test_post_is_never_retried(client, auth, services):
    services.handlers["sale"] = lambda request: httpx.Response(503, json={"error": {"code": "BUSY"}})

    response = client.post("/api/v1/sale/sales", json={}, headers=auth())

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "BUSY"
    assert len(services.to("sale")) == 1


def test_read_timeout_is_504_after_the_get_retries(client, auth, services):
    def slow(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("too slow", request=request)

    services.handlers["sale"] = slow

    response = client.get("/api/v1/sale/sales/1", headers=auth())

    assert response.status_code == 504
    assert response.json()["error"]["code"] == "UPSTREAM_TIMEOUT"
    assert len(services.to("sale")) == 3  # first try plus two retries


def test_unreachable_service_is_503_and_a_post_is_sent_once(client, auth, services):
    def refused(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    services.handlers["payment"] = refused

    response = client.post("/api/v1/payment/payments", json={}, headers=auth())

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "UPSTREAM_UNAVAILABLE"
    assert len(services.to("payment")) == 1


def test_open_breaker_fails_fast_then_probes_after_the_reset(build_client, services, clock, auth):
    def refused(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    services.handlers["inventory"] = refused
    headers = auth()

    with build_client(breaker_failure_threshold=3, breaker_reset_seconds=30) as client:
        # The first request makes three attempts, and the third failure opens the breaker.
        first = client.get("/api/v1/inventory/products/1", headers=headers)
        assert first.status_code == 503
        assert len(services.to("inventory")) == 3

        second = client.get("/api/v1/inventory/products/1", headers=headers)
        assert second.status_code == 503
        assert second.json()["error"]["code"] == "UPSTREAM_UNAVAILABLE"
        assert len(services.to("inventory")) == 3  # fast fail: nothing was sent

        clock.advance(30)
        services.handlers["inventory"] = lambda request: httpx.Response(200, json={"ok": True})
        assert client.get("/api/v1/inventory/products/1", headers=headers).status_code == 200
        assert client.get("/api/v1/inventory/products/1", headers=headers).status_code == 200


def test_user_rate_limit_returns_429_with_retry_after(build_client, auth):
    with build_client(rate_limit_per_user=2) as client:
        headers = auth()
        statuses = [client.get("/api/v1/sale/sales/1", headers=headers).status_code for _ in range(3)]
        assert statuses == [200, 200, 429]

        denied = client.get("/api/v1/sale/sales/1", headers=headers)
        assert denied.json()["error"]["code"] == "RATE_LIMITED"
        assert denied.headers["Retry-After"] == "30"
