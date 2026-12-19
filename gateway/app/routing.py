"""Route table (GW-1, GW-3): maps /api/v1/{service}/<path> to an upstream and to the permission it needs."""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from .errors import GatewayError

METHODS = frozenset({"GET", "POST", "PUT", "PATCH", "DELETE", "*"})
_PARAM = re.compile(r"\{[^/{}]+\}")


@dataclass(frozen=True)
class Upstream:
    name: str
    url: str
    timeout_seconds: float | None
    openapi_path: str | None
    health_path: str | None


@dataclass(frozen=True)
class Source:
    """One call inside an aggregate endpoint. The path may contain {till_id} or {user_id} from the token."""

    name: str
    service: str
    path: str
    required: bool
    pick: tuple[str, ...]


@dataclass(frozen=True)
class Aggregate:
    permission: str | None
    sources: tuple[Source, ...]


@dataclass(frozen=True)
class Route:
    service: str
    method: str
    template: str
    pattern: re.Pattern[str]
    public: bool
    authenticated: bool
    internal: bool
    permission: str | None
    rate_limit: str | None
    timeout_seconds: float | None

    @property
    def label(self) -> str:
        # Logs and metrics use the template, never the request path: the M-Pesa callback token is part of the path.
        return f"{self.service}:{self.method}:{self.template}"

    def matches(self, path: str) -> bool:
        return self.pattern.fullmatch(path) is not None

    def applies_to(self, method: str) -> bool:
        return self.method in ("*", method)


@dataclass(frozen=True)
class RouteTable:
    upstreams: dict[str, Upstream]
    routes: tuple[Route, ...]
    bootstrap: Aggregate
    dashboard: Aggregate

    def upstream(self, service: str) -> Upstream:
        upstream = self.upstreams.get(service)
        if upstream is None:
            raise GatewayError(404, "ROUTE_NOT_FOUND", f"unknown service '{service}'")
        return upstream

    def find(self, service: str, method: str, path: str) -> Route | None:
        """The rule that serves this request, or None. Internal rules win over every other rule for their paths."""
        matched = [route for route in self.routes if route.service == service and route.matches(path)]
        if not matched or any(route.internal for route in matched):
            return None
        return next((route for route in matched if route.applies_to(method)), None)

    def resolve(self, service: str, method: str, path: str) -> Route:
        matched = [route for route in self.routes if route.service == service and route.matches(path)]
        if not matched or any(route.internal for route in matched):
            raise GatewayError(404, "ROUTE_NOT_FOUND", "no route for this path")
        route = next((route for route in matched if route.applies_to(method)), None)
        if route is None:
            raise GatewayError(405, "METHOD_NOT_ALLOWED", f"{method} is not allowed on this path")
        return route


def compile_template(template: str) -> re.Pattern[str]:
    """Turn `/sales/{id}/checkout` or `/products/**` into a regex that must match the whole path."""
    base, tail = template, ""
    if template.endswith("/**"):
        base, tail = template[:-3], "(?:/.*)?"
    parts: list[str] = []
    position = 0
    for match in _PARAM.finditer(base):
        parts.append(re.escape(base[position:match.start()]))
        parts.append("[^/]+")
        position = match.end()
    parts.append(re.escape(base[position:]))
    return re.compile("".join(parts) + tail)


def load_route_table(path: Path, env: Mapping[str, str] | None = None) -> RouteTable:
    """Load and validate routes.yaml. Raises ValueError with the rule's position when a rule is malformed."""
    source_env = os.environ if env is None else env
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}

    upstreams: dict[str, Upstream] = {}
    for name, cfg in (raw.get("services") or {}).items():
        url = source_env.get(f"GATEWAY_SERVICE_{name.upper()}_URL") or cfg["url"]
        upstreams[name] = Upstream(
            name=name,
            url=str(url).rstrip("/"),
            timeout_seconds=_optional_positive(cfg.get("timeout_seconds"), f"services.{name}.timeout_seconds"),
            openapi_path=cfg.get("openapi_path"),
            health_path=cfg.get("health_path"),
        )

    routes = tuple(_parse_route(item, index, upstreams) for index, item in enumerate(raw.get("routes") or []))
    return RouteTable(
        upstreams=upstreams,
        routes=routes,
        bootstrap=_parse_aggregate(raw.get("bootstrap") or {}, upstreams, "bootstrap"),
        dashboard=_parse_aggregate(raw.get("dashboard") or {}, upstreams, "dashboard"),
    )


def _parse_route(item: dict[str, Any], index: int, upstreams: Mapping[str, Upstream]) -> Route:
    where = f"routes[{index}]"
    service = item.get("service")
    if service not in upstreams:
        raise ValueError(f"{where}: unknown service {service!r}")
    method = str(item.get("method", "")).upper()
    if method not in METHODS:
        raise ValueError(f"{where}: method must be one of {sorted(METHODS)}")
    template = str(item.get("path", ""))
    if not template.startswith("/"):
        raise ValueError(f"{where}: path must start with '/'")
    if template.count("**") > (1 if template.endswith("/**") else 0):
        raise ValueError(f"{where}: '**' is only allowed as the last segment")
    access = [bool(item.get("public")), bool(item.get("authenticated")), bool(item.get("internal")), bool(item.get("permission"))]
    if sum(access) != 1:
        raise ValueError(f"{where}: set exactly one of public, authenticated, internal or permission")
    rate_limit = item.get("rate_limit")
    if rate_limit not in (None, "login"):
        raise ValueError(f"{where}: rate_limit must be 'login'")
    return Route(
        service=service,
        method=method,
        template=template,
        pattern=compile_template(template),
        public=bool(item.get("public")),
        authenticated=bool(item.get("authenticated")),
        internal=bool(item.get("internal")),
        permission=item.get("permission"),
        rate_limit=rate_limit,
        timeout_seconds=_optional_positive(item.get("timeout_seconds"), f"{where}.timeout_seconds"),
    )


def _parse_aggregate(cfg: dict[str, Any], upstreams: Mapping[str, Upstream], name: str) -> Aggregate:
    sources: list[Source] = []
    for index, item in enumerate(cfg.get("sources") or []):
        where = f"{name}.sources[{index}]"
        service = item.get("service")
        if service not in upstreams:
            raise ValueError(f"{where}: unknown service {service!r}")
        sources.append(
            Source(
                name=str(item["name"]),
                service=service,
                path=str(item["path"]),
                required=bool(item.get("required")),
                pick=tuple(item.get("pick") or ()),
            )
        )
    return Aggregate(permission=cfg.get("permission"), sources=tuple(sources))


def _optional_positive(value: Any, where: str) -> float | None:
    if value is None:
        return None
    number = float(value)
    if number <= 0:
        raise ValueError(f"{where} must be positive")
    return number
