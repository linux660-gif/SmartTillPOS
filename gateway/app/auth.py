"""JWT checks (GW-2, GW-3): RS256 only, keys from the Employees JWKS with an optional static PEM fallback."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import httpx
import jwt

from .errors import GatewayError
from .settings import Settings

logger = logging.getLogger("gateway.auth")
ALGORITHM = "RS256"


@dataclass(frozen=True)
class Principal:
    """The caller, from verified token claims. Services receive it as X-User-Id, X-User-Role and X-Till-Id."""

    user_id: str
    role: str
    permissions: frozenset[str]
    till_id: str | None = None

    def has(self, permission: str) -> bool:
        return permission in self.permissions

    @classmethod
    def from_claims(cls, claims: dict[str, Any]) -> Principal:
        user_id = claims.get("sub")
        role = claims.get("role")
        permissions = claims.get("permissions", [])
        till_id = claims.get("till_id")
        valid = (
            isinstance(user_id, str)
            and bool(user_id)
            and isinstance(role, str)
            and bool(role)
            and isinstance(permissions, list)
            and all(isinstance(code, str) for code in permissions)
            and (till_id is None or isinstance(till_id, str))
        )
        if not valid:
            raise invalid_token()
        return cls(user_id=user_id, role=role, permissions=frozenset(permissions), till_id=till_id)


def invalid_token(message: str = "invalid token") -> GatewayError:
    return GatewayError(401, "INVALID_TOKEN", message)


class JwtVerifier:
    def __init__(
        self,
        settings: Settings,
        client: httpx.AsyncClient,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._settings = settings
        self._client = client
        self._clock = clock
        self._keys: dict[str, Any] = {}
        self._fetched_at: float | None = None
        self._attempted_at: float | None = None
        self._lock = asyncio.Lock()

    async def verify(self, token: str) -> Principal:
        try:
            header = jwt.get_unverified_header(token)
        except jwt.PyJWTError as exc:
            raise invalid_token() from exc
        if header.get("alg") != ALGORITHM:
            raise invalid_token("unsupported token algorithm")
        key = await self._signing_key(header.get("kid"))
        try:
            claims = jwt.decode(
                token,
                key=key,
                algorithms=[ALGORITHM],
                audience=self._settings.jwt_audience,
                issuer=self._settings.jwt_issuer,
                leeway=self._settings.jwt_leeway_seconds,
                options={"require": ["exp", "iat", "iss", "aud", "sub"]},
            )
        except jwt.ExpiredSignatureError as exc:
            raise GatewayError(401, "TOKEN_EXPIRED", "token has expired") from exc
        except jwt.PyJWTError as exc:
            raise invalid_token() from exc
        return Principal.from_claims(claims)

    async def _signing_key(self, kid: Any) -> Any:
        if self._settings.jwks_url:
            key = await self._jwks_key(kid)
            if key is not None:
                return key
            if self._fetched_at is None and not self._settings.jwt_public_key_pem:
                raise GatewayError(503, "AUTH_UNAVAILABLE", "signing keys are not available yet")
        if self._settings.jwt_public_key_pem:
            return self._settings.jwt_public_key_pem
        raise invalid_token("unknown signing key")

    async def _jwks_key(self, kid: Any) -> Any | None:
        if not isinstance(kid, str):
            return None
        if kid in self._keys and not self._is_stale():
            return self._keys[kid]
        await self._refresh()
        return self._keys.get(kid)

    def _is_stale(self) -> bool:
        if self._fetched_at is None:
            return True
        return self._clock() - self._fetched_at > self._settings.jwks_cache_seconds

    async def _refresh(self) -> None:
        async with self._lock:
            now = self._clock()
            # Throttle refreshes, so a flood of unknown key ids cannot hammer Employees.
            if self._attempted_at is not None and now - self._attempted_at < self._settings.jwks_min_refresh_seconds:
                return
            self._attempted_at = now
            try:
                response = await self._client.get(
                    self._settings.jwks_url,
                    timeout=self._settings.jwks_timeout_seconds,
                )
                response.raise_for_status()
                jwk_set = jwt.PyJWKSet.from_dict(response.json())
            except Exception:
                logger.warning("jwks refresh failed", extra={"fields": {"event": "jwks_refresh_failed"}})
                return
            self._keys = {jwk.key_id: jwk.key for jwk in jwk_set.keys if jwk.key_id}
            self._fetched_at = now
