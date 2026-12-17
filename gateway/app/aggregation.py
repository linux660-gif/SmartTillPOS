"""Backend-for-frontend endpoints (GW-7): call several services in parallel and merge the answers."""

from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from urllib.parse import quote

from .auth import Principal
from .errors import GatewayError
from .proxy import UpstreamProxy
from .routing import Aggregate, RouteTable, Source

logger = logging.getLogger("gateway.aggregation")
_PLACEHOLDER = re.compile(r"\{(\w+)\}")


@dataclass(frozen=True)
class _Section:
    data: Any = None
    error: str | None = None


async def build_aggregate(
    aggregate: Aggregate,
    table: RouteTable,
    proxy: UpstreamProxy,
    principal: Principal,
    request_id: str,
) -> dict[str, Any]:
    sections = await asyncio.gather(
        *(_fetch(source, table, proxy, principal, request_id) for source in aggregate.sources)
    )
    data: dict[str, Any] = {}
    unavailable: list[str] = []
    required_failed: list[str] = []
    for source, section in zip(aggregate.sources, sections, strict=True):
        data[source.name] = section.data
        if section.error is not None:
            unavailable.append(source.name)
            if source.required:
                required_failed.append(source.name)
    if required_failed:
        raise GatewayError(503, "UPSTREAM_UNAVAILABLE", "required data is unavailable", {"sections": required_failed})
    return {
        "data": data,
        "unavailable": unavailable,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "request_id": request_id,
    }


async def _fetch(
    source: Source,
    table: RouteTable,
    proxy: UpstreamProxy,
    principal: Principal,
    request_id: str,
) -> _Section:
    try:
        target = _fill(source.path, principal)
    except KeyError:
        # The caller has no till (or user) to fill in, so this section does not apply.
        return _Section()
    path, _, query = target.partition("?")
    try:
        response = await proxy.forward(
            upstream=table.upstream(source.service),
            route=None,
            method="GET",
            path=path,
            query=query,
            headers={},
            body=b"",
            request_id=request_id,
            principal=principal,
        )
    except GatewayError as exc:
        logger.warning("aggregate source failed", extra={"fields": {"source": source.name, "error": exc.code}})
        return _Section(error=exc.code)
    if response.status_code >= 400:
        logger.warning(
            "aggregate source returned an error",
            extra={"fields": {"source": source.name, "status": response.status_code}},
        )
        return _Section(error=f"HTTP_{response.status_code}")
    try:
        payload = response.json()
    except ValueError:
        return _Section(error="INVALID_RESPONSE")
    return _Section(data=_pick(payload, source.pick))


def _fill(template: str, principal: Principal) -> str:
    values = {"till_id": principal.till_id, "user_id": principal.user_id}

    def replace(match: re.Match[str]) -> str:
        value = values.get(match.group(1))
        if not value:
            raise KeyError(match.group(1))
        return quote(value, safe="")

    return _PLACEHOLDER.sub(replace, template)


def _pick(payload: Any, keys: tuple[str, ...]) -> Any:
    if not keys:
        return payload
    if isinstance(payload, list):
        # Accept [{"key": ..., "value": ...}] as well as a plain object.
        payload = {item["key"]: item.get("value") for item in payload if isinstance(item, dict) and "key" in item}
    if isinstance(payload, dict):
        return {key: payload[key] for key in keys if key in payload}
    return payload
