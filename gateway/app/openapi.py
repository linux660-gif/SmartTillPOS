"""Merged OpenAPI document (GW-8). Each service's paths sit under /api/v1/{service}; schemas are prefixed to stay unique.

Only operations that the route table can actually reach are listed, so the docs match what the gateway serves.
"""

from __future__ import annotations

import asyncio
import copy
import logging
import re
import time
from collections.abc import Callable
from typing import Any

import httpx

from .routing import RouteTable, Upstream
from .settings import Settings

logger = logging.getLogger("gateway.openapi")
_OPERATIONS = frozenset({"get", "put", "post", "delete", "options", "head", "patch", "trace"})
_REF = re.compile(r"^#/components/(\w+)/(.+)$")
_ERROR = {"description": "Error envelope"}


class OpenApiMerger:
    def __init__(
        self,
        table: RouteTable,
        client: httpx.AsyncClient,
        settings: Settings,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._table = table
        self._client = client
        self._settings = settings
        self._clock = clock
        self._document: dict[str, Any] | None = None
        self._built_at = 0.0

    async def document(self) -> dict[str, Any]:
        if self._document is not None and self._clock() - self._built_at < self._settings.openapi_cache_seconds:
            return self._document
        document = await self._build()
        self._document = document
        self._built_at = self._clock()
        return document

    async def _build(self) -> dict[str, Any]:
        document: dict[str, Any] = {
            "openapi": "3.1.0",
            "info": {
                "title": "SmartTillPOS API",
                "version": "1.0.0",
                "description": "Endpoints the gateway serves. Service paths are prefixed with /api/v1/{service}.",
            },
            "paths": _gateway_paths(),
            "components": {
                "schemas": {},
                "securitySchemes": {"bearerAuth": {"type": "http", "scheme": "bearer", "bearerFormat": "JWT"}},
            },
        }
        specs = await asyncio.gather(
            *(self._fetch(upstream) for upstream in self._table.upstreams.values() if upstream.openapi_path)
        )
        for service, spec in specs:
            if spec is not None:
                self._merge(document, service, spec)
        return document

    async def _fetch(self, upstream: Upstream) -> tuple[str, dict[str, Any] | None]:
        try:
            response = await self._client.get(
                f"{upstream.url}{upstream.openapi_path}",
                timeout=self._settings.openapi_fetch_timeout_seconds,
            )
            response.raise_for_status()
            spec = response.json()
        except (httpx.HTTPError, ValueError):
            logger.warning("openapi fetch failed", extra={"fields": {"service": upstream.name}})
            return upstream.name, None
        if not isinstance(spec, dict) or not isinstance(spec.get("paths"), dict):
            logger.warning("openapi document is not usable", extra={"fields": {"service": upstream.name}})
            return upstream.name, None
        return upstream.name, spec

    def _merge(self, document: dict[str, Any], service: str, spec: dict[str, Any]) -> None:
        prefix = f"/api/v1/{service}"
        for path, item in spec["paths"].items():
            if not isinstance(item, dict):
                continue
            merged: dict[str, Any] = {}
            for key, value in item.items():
                if key in _OPERATIONS and isinstance(value, dict):
                    route = self._table.find(service, key.upper(), path)
                    if route is None:
                        continue
                    operation = _rewrite_refs(copy.deepcopy(value), service)
                    operation["tags"] = [service]
                    operation["security"] = [] if route.public else [{"bearerAuth": []}]
                    merged[key] = operation
                elif key not in _OPERATIONS:
                    merged[key] = _rewrite_refs(copy.deepcopy(value), service)
            if any(key in _OPERATIONS for key in merged):
                document["paths"][prefix + path] = merged

        for group, entries in (spec.get("components") or {}).items():
            if group == "securitySchemes" or not isinstance(entries, dict):
                continue
            target = document["components"].setdefault(group, {})
            for name, schema in entries.items():
                target[f"{service}_{name}"] = _rewrite_refs(copy.deepcopy(schema), service)


def _rewrite_refs(node: Any, service: str) -> Any:
    if isinstance(node, dict):
        rewritten: dict[str, Any] = {}
        for key, value in node.items():
            if key == "$ref" and isinstance(value, str):
                rewritten[key] = _REF.sub(lambda m: f"#/components/{m.group(1)}/{service}_{m.group(2)}", value)
            else:
                rewritten[key] = _rewrite_refs(value, service)
        return rewritten
    if isinstance(node, list):
        return [_rewrite_refs(value, service) for value in node]
    return node


def _gateway_paths() -> dict[str, Any]:
    protected = [{"bearerAuth": []}]
    return {
        "/api/v1/pos/bootstrap": {
            "get": {
                "tags": ["gateway"],
                "summary": "POS bootstrap",
                "description": (
                    "Store settings, current shift and till config in one call. "
                    "A failed optional section is null and listed in `unavailable`."
                ),
                "security": protected,
                "responses": {
                    "200": {"description": "Bootstrap data"},
                    "401": _ERROR,
                    "503": _ERROR,
                },
            }
        },
        "/api/v1/dashboard": {
            "get": {
                "tags": ["gateway"],
                "summary": "Dashboard",
                "description": "Sales today, stock valuation and open alerts. Needs report.view.",
                "security": protected,
                "responses": {
                    "200": {"description": "Dashboard data"},
                    "401": _ERROR,
                    "403": _ERROR,
                },
            }
        },
        "/health": {
            "get": {"tags": ["gateway"], "summary": "Liveness", "security": [], "responses": {"200": {"description": "Gateway is running"}}}
        },
        "/ready": {
            "get": {
                "tags": ["gateway"],
                "summary": "Readiness",
                "security": [],
                "responses": {
                    "200": {"description": "Every upstream answers its health check"},
                    "503": {"description": "At least one upstream is down"},
                },
            }
        },
    }
