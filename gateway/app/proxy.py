"""Upstream calls (GW-4, GW-6, GW-12): allow-listed headers, trusted identity headers, timeouts, retries, breakers."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Mapping

import httpx

from .auth import Principal
from .errors import GatewayError
from .observability import Metrics
from .resilience import CircuitBreaker
from .routing import Route, Upstream
from .settings import Settings

logger = logging.getLogger("gateway.proxy")

# Only these client headers reach a service. Everything else is dropped, so a client cannot send X-User-*,
# X-Till-Id or Authorization. The gateway sets its own X-Request-Id on every call.
FORWARDED_REQUEST_HEADERS = frozenset(
    {"accept", "accept-language", "content-type", "idempotency-key", "if-none-match", "if-modified-since"}
)
FORWARDED_RESPONSE_HEADERS = frozenset(
    {
        "content-type",
        "content-language",
        "cache-control",
        "etag",
        "last-modified",
        "location",
        "content-disposition",
        "retry-after",
        "idempotent-replayed",
    }
)
FAILURE_STATUSES = frozenset({500, 502, 503, 504})
RETRYABLE_STATUSES = frozenset({502, 503, 504})


class UpstreamProxy:
    def __init__(
        self,
        client: httpx.AsyncClient,
        settings: Settings,
        breakers: Mapping[str, CircuitBreaker],
        metrics: Metrics,
    ) -> None:
        self._client = client
        self._settings = settings
        self._breakers = breakers
        self._metrics = metrics

    async def forward(
        self,
        *,
        upstream: Upstream,
        route: Route | None,
        method: str,
        path: str,
        query: str,
        headers: Mapping[str, str],
        body: bytes,
        request_id: str,
        principal: Principal | None,
    ) -> httpx.Response:
        breaker = self._breakers[upstream.name]
        url = f"{upstream.url}{path}" + (f"?{query}" if query else "")
        outbound = self._outbound_headers(headers, request_id, principal)
        timeout = self._timeout(upstream, route)
        # Only GET is retried. A retried POST could create a second sale or payment.
        attempts = 1 + (self._settings.max_get_retries if method == "GET" else 0)

        result: httpx.Response | GatewayError | None = None
        for attempt in range(attempts):
            if attempt:
                await asyncio.sleep(self._settings.retry_backoff_seconds * (2 ** (attempt - 1)))
            if not breaker.allow():
                raise GatewayError(
                    503,
                    "UPSTREAM_UNAVAILABLE",
                    f"{upstream.name} is temporarily unavailable",
                    {"service": upstream.name},
                )
            result = await self._attempt(upstream, breaker, method, url, outbound, body, timeout)
            retryable = isinstance(result, GatewayError) or result.status_code in RETRYABLE_STATUSES
            if not retryable:
                break

        if result is None:  # attempts is at least 1, so this cannot happen; keep the type checker honest
            raise GatewayError(503, "UPSTREAM_UNAVAILABLE", f"{upstream.name} is unavailable")
        if isinstance(result, GatewayError):
            raise result
        return result

    async def _attempt(
        self,
        upstream: Upstream,
        breaker: CircuitBreaker,
        method: str,
        url: str,
        headers: dict[str, str],
        body: bytes,
        timeout: httpx.Timeout,
    ) -> httpx.Response | GatewayError:
        try:
            response = await self._client.request(
                method,
                url,
                headers=headers,
                content=body or None,
                timeout=timeout,
            )
        except httpx.TimeoutException:
            breaker.record_failure()
            self._metrics.upstream_failures.labels(upstream.name).inc()
            logger.warning("upstream timeout", extra={"fields": {"service": upstream.name, "method": method}})
            return GatewayError(504, "UPSTREAM_TIMEOUT", f"{upstream.name} did not respond in time", {"service": upstream.name})
        except httpx.TransportError:
            breaker.record_failure()
            self._metrics.upstream_failures.labels(upstream.name).inc()
            logger.warning("upstream unreachable", extra={"fields": {"service": upstream.name, "method": method}})
            return GatewayError(503, "UPSTREAM_UNAVAILABLE", f"{upstream.name} is unreachable", {"service": upstream.name})
        except BaseException:
            breaker.release()
            raise

        if response.status_code in FAILURE_STATUSES:
            breaker.record_failure()
            self._metrics.upstream_failures.labels(upstream.name).inc()
        else:
            breaker.record_success()
        return response

    def _timeout(self, upstream: Upstream, route: Route | None) -> httpx.Timeout:
        seconds = (
            (route.timeout_seconds if route is not None else None)
            or upstream.timeout_seconds
            or self._settings.default_timeout_seconds
        )
        return httpx.Timeout(seconds, connect=self._settings.connect_timeout_seconds)

    @staticmethod
    def _outbound_headers(headers: Mapping[str, str], request_id: str, principal: Principal | None) -> dict[str, str]:
        outbound = {key: value for key, value in headers.items() if key.lower() in FORWARDED_REQUEST_HEADERS}
        outbound["X-Request-Id"] = request_id
        if principal is not None:
            outbound["X-User-Id"] = principal.user_id
            outbound["X-User-Role"] = principal.role
            if principal.till_id:
                outbound["X-Till-Id"] = principal.till_id
        return outbound
