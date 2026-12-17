"""Gateway application factory (GW-1 to GW-12): routing, JWT checks, rate limits, proxying and the gateway's own endpoints.

Run with: uvicorn app.main:create_app --factory --port 8000
"""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

import httpx
from fastapi import FastAPI, Request
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import HTMLResponse, JSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.cors import CORSMiddleware

from .aggregation import build_aggregate
from .auth import JwtVerifier, Principal
from .errors import GatewayError, error_body
from .observability import Metrics, configure_logging
from .openapi import OpenApiMerger
from .proxy import FORWARDED_RESPONSE_HEADERS, UpstreamProxy
from .resilience import CircuitBreaker, RateLimiter
from .routing import RouteTable, Upstream, load_route_table
from .settings import Settings

logger = logging.getLogger("gateway")

API_PREFIX = "/api/v1"
BODY_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}
STATUS_CODES = {404: "ROUTE_NOT_FOUND", 405: "METHOD_NOT_ALLOWED", 413: "PAYLOAD_TOO_LARGE"}


@dataclass
class GatewayState:
    settings: Settings
    table: RouteTable
    http: httpx.AsyncClient
    proxy: UpstreamProxy
    verifier: JwtVerifier
    limiter: RateLimiter
    metrics: Metrics
    openapi: OpenApiMerger


def create_app(
    settings: Settings | None = None,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
    clock: Callable[[], float] = time.monotonic,
) -> FastAPI:
    """Build the gateway. `transport` and `clock` exist so tests can replace the network and the time."""
    settings = settings or Settings()
    configure_logging(settings.log_level)
    table = load_route_table(settings.routes_file)
    http = httpx.AsyncClient(
        transport=transport,
        timeout=httpx.Timeout(settings.default_timeout_seconds, connect=settings.connect_timeout_seconds),
    )
    metrics = Metrics()
    breakers = {
        name: CircuitBreaker(name, settings.breaker_failure_threshold, settings.breaker_reset_seconds, clock=clock)
        for name in table.upstreams
    }
    state = GatewayState(
        settings=settings,
        table=table,
        http=http,
        proxy=UpstreamProxy(http, settings, breakers, metrics),
        verifier=JwtVerifier(settings, http, clock=clock),
        limiter=RateLimiter(clock=clock),
        metrics=metrics,
        openapi=OpenApiMerger(table, http, settings, clock=clock),
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            await http.aclose()

    app = FastAPI(
        title="SmartTillPOS API Gateway",
        version="1.0.0",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    app.state.gw = state
    _add_middleware(app, settings)
    _add_error_handlers(app)
    _add_routes(app)
    return app


def _add_middleware(app: FastAPI, settings: Settings) -> None:
    @app.middleware("http")
    async def gateway_context(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        request_id = uuid.uuid4().hex
        request.state.request_id = request_id
        request.state.route = "unmatched"
        request.state.user_id = None
        started = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            logger.exception("unhandled error", extra={"fields": {"request_id": request_id}})
            response = JSONResponse(
                status_code=500,
                content=error_body("INTERNAL_ERROR", "unexpected gateway error", request_id),
            )
        latency = time.perf_counter() - started

        response.headers["X-Request-Id"] = request_id
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        if settings.environment == "prod":
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")

        # The route template is logged, never the raw path: the M-Pesa callback token is part of that path.
        route = request.state.route
        state: GatewayState = app.state.gw
        state.metrics.requests.labels(route, request.method, str(response.status_code)).inc()
        state.metrics.latency.labels(route, request.method).observe(latency)
        logger.info(
            "access",
            extra={
                "fields": {
                    "request_id": request_id,
                    "user_id": request.state.user_id,
                    "method": request.method,
                    "route": route,
                    "status": response.status_code,
                    "latency_ms": round(latency * 1000, 1),
                }
            },
        )
        return response

    # Added last, so it is the outermost layer and answers CORS preflight requests before routing.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "Accept", "Accept-Language"],
        expose_headers=["X-Request-Id", "Retry-After", "Idempotent-Replayed"],
        allow_credentials=False,
        max_age=600,
    )


def _add_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(GatewayError)
    async def gateway_error(request: Request, exc: GatewayError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=error_body(exc.code, exc.message, _request_id(request), exc.details),
            headers=exc.headers,
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = STATUS_CODES.get(exc.status_code, "HTTP_ERROR")
        return JSONResponse(
            status_code=exc.status_code,
            content=error_body(code, str(exc.detail), _request_id(request)),
            headers=exc.headers,
        )


def _add_routes(app: FastAPI) -> None:
    # The gateway's own endpoints are registered before the catch-all proxy route, so they win.

    @app.get("/health", tags=["gateway"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/ready", tags=["gateway"])
    async def ready(request: Request) -> JSONResponse:
        state = _state(request)
        probes = await asyncio.gather(
            *(_probe(state, upstream) for upstream in state.table.upstreams.values() if upstream.health_path)
        )
        all_up = all(up for _, up in probes)
        return JSONResponse(
            status_code=200 if all_up else 503,
            content={
                "status": "ready" if all_up else "degraded",
                "services": {name: "up" if up else "down" for name, up in probes},
            },
        )

    @app.get("/metrics", include_in_schema=False)
    async def metrics(request: Request) -> Response:
        return Response(content=generate_latest(_state(request).metrics.registry), media_type=CONTENT_TYPE_LATEST)

    @app.get("/openapi.json", include_in_schema=False)
    async def openapi_document(request: Request) -> JSONResponse:
        return JSONResponse(await _state(request).openapi.document())

    @app.get("/docs", include_in_schema=False)
    async def swagger_ui() -> HTMLResponse:
        return get_swagger_ui_html(openapi_url="/openapi.json", title="SmartTillPOS API")

    @app.get(f"{API_PREFIX}/pos/bootstrap", include_in_schema=False)
    async def bootstrap(request: Request) -> dict[str, Any]:
        state = _state(request)
        principal = await _authenticate_aggregate(
            request, "gateway:GET:/api/v1/pos/bootstrap", state.table.bootstrap.permission
        )
        return await build_aggregate(
            state.table.bootstrap, state.table, state.proxy, principal, _request_id(request) or ""
        )

    @app.get(f"{API_PREFIX}/dashboard", include_in_schema=False)
    async def dashboard(request: Request) -> dict[str, Any]:
        state = _state(request)
        principal = await _authenticate_aggregate(
            request, "gateway:GET:/api/v1/dashboard", state.table.dashboard.permission
        )
        return await build_aggregate(
            state.table.dashboard, state.table, state.proxy, principal, _request_id(request) or ""
        )

    @app.api_route(
        f"{API_PREFIX}/{{service}}/{{rest:path}}",
        methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        include_in_schema=False,
    )
    async def proxy(service: str, rest: str, request: Request) -> Response:
        return await _proxy_request(request, service, rest)


async def _proxy_request(request: Request, service: str, rest: str) -> Response:
    state = _state(request)
    client_ip = _limit_ip(request, state)
    upstream = state.table.upstream(service)
    path = _normalise_path(rest)
    route = state.table.resolve(service, request.method, path)
    request.state.route = route.label

    if route.rate_limit == "login":
        _enforce(state, f"login:{client_ip}", state.settings.rate_limit_login_per_ip, "login")

    principal: Principal | None = None
    if not route.public:
        principal = await _authenticate(request, state)
        _limit_user(state, principal)
        _require(principal, route.permission)

    body = await _read_body(request, state.settings.max_body_bytes) if request.method in BODY_METHODS else b""
    upstream_response = await state.proxy.forward(
        upstream=upstream,
        route=route,
        method=request.method,
        path=path,
        query=request.url.query,
        headers=request.headers,
        body=body,
        request_id=_request_id(request) or "",
        principal=principal,
    )
    return _relay(upstream_response)


async def _authenticate_aggregate(request: Request, label: str, permission: str | None) -> Principal:
    request.state.route = label
    state = _state(request)
    _limit_ip(request, state)
    principal = await _authenticate(request, state)
    _limit_user(state, principal)
    _require(principal, permission)
    return principal


async def _authenticate(request: Request, state: GatewayState) -> Principal:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    token = token.strip()
    if scheme.lower() != "bearer" or not token:
        raise GatewayError(401, "UNAUTHENTICATED", "a bearer token is required")
    principal = await state.verifier.verify(token)
    request.state.user_id = principal.user_id
    return principal


def _require(principal: Principal, permission: str | None) -> None:
    if permission is not None and not principal.has(permission):
        raise GatewayError(403, "FORBIDDEN", "your role does not allow this action", {"required": permission})


def _limit_ip(request: Request, state: GatewayState) -> str:
    client_ip = _client_ip(request, state.settings)
    _enforce(state, f"ip:{client_ip}", state.settings.rate_limit_per_ip, "ip")
    return client_ip


def _limit_user(state: GatewayState, principal: Principal) -> None:
    _enforce(state, f"user:{principal.user_id}", state.settings.rate_limit_per_user, "user")


def _enforce(state: GatewayState, key: str, per_minute: int, scope: str) -> None:
    if per_minute <= 0:
        return
    decision = state.limiter.check(key, per_minute)
    if decision.allowed:
        return
    state.metrics.rate_limited.labels(scope).inc()
    raise GatewayError(
        429,
        "RATE_LIMITED",
        "too many requests, slow down",
        {"retry_after_seconds": decision.retry_after_seconds},
        headers={"Retry-After": str(decision.retry_after_seconds)},
    )


def _client_ip(request: Request, settings: Settings) -> str:
    if settings.trust_forwarded_for:
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _normalise_path(rest: str) -> str:
    path = "/" + rest.lstrip("/")
    if any(segment in (".", "..") for segment in path.split("/")):
        raise GatewayError(400, "INVALID_PATH", "path must not contain '.' or '..' segments")
    return path


async def _read_body(request: Request, limit: int) -> bytes:
    declared = request.headers.get("content-length")
    if declared is not None:
        try:
            size = int(declared)
        except ValueError as exc:
            raise GatewayError(400, "INVALID_CONTENT_LENGTH", "Content-Length must be a number") from exc
        if size > limit:
            raise _too_large(limit)
    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > limit:
            raise _too_large(limit)
        chunks.append(chunk)
    return b"".join(chunks)


def _too_large(limit: int) -> GatewayError:
    return GatewayError(413, "PAYLOAD_TOO_LARGE", f"request body is larger than {limit} bytes")


def _relay(upstream: httpx.Response) -> Response:
    headers = {key: value for key, value in upstream.headers.items() if key.lower() in FORWARDED_RESPONSE_HEADERS}
    return Response(content=upstream.content, status_code=upstream.status_code, headers=headers)


async def _probe(state: GatewayState, upstream: Upstream) -> tuple[str, bool]:
    try:
        response = await state.http.get(
            f"{upstream.url}{upstream.health_path}",
            timeout=state.settings.health_timeout_seconds,
        )
    except httpx.HTTPError:
        return upstream.name, False
    return upstream.name, response.status_code < 500


def _state(request: Request) -> GatewayState:
    return request.app.state.gw


def _request_id(request: Request) -> str | None:
    return getattr(request.state, "request_id", None)
