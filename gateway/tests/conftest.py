"""Fixtures: a gateway wired to fake services, a clock the tests control, and tokens signed with a test key."""

from __future__ import annotations

import contextlib
import time
from collections.abc import Callable, Iterator
from typing import Any

import httpx
import jwt
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.settings import Settings
from support import (
    AUDIENCE,
    CASHIER_PERMISSIONS,
    ISSUER,
    FakeClock,
    FakeServices,
    SigningKeys,
    make_signing_keys,
)


@pytest.fixture(scope="session")
def keys() -> SigningKeys:
    return make_signing_keys()


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def services() -> FakeServices:
    return FakeServices()


@pytest.fixture
def settings(keys: SigningKeys) -> Settings:
    return Settings(
        _env_file=None,
        jwt_public_key_pem=keys.public_pem,
        jwt_issuer=ISSUER,
        jwt_audience=AUDIENCE,
        retry_backoff_seconds=0.0,
        rate_limit_per_user=1_000,
        rate_limit_per_ip=10_000,
        rate_limit_login_per_ip=5,
        max_body_bytes=1_024,
    )


@pytest.fixture
def build_client(
    settings: Settings,
    services: FakeServices,
    clock: FakeClock,
) -> Callable[..., contextlib.AbstractContextManager[TestClient]]:
    @contextlib.contextmanager
    def build(**overrides: Any) -> Iterator[TestClient]:
        app = create_app(
            settings.model_copy(update=overrides),
            transport=httpx.MockTransport(services),
            clock=clock,
        )
        with TestClient(app) as test_client:
            yield test_client

    return build


@pytest.fixture
def client(build_client: Callable[..., contextlib.AbstractContextManager[TestClient]]) -> Iterator[TestClient]:
    with build_client() as test_client:
        yield test_client


@pytest.fixture
def make_token(keys: SigningKeys) -> Callable[..., str]:
    def make(
        *,
        permissions: list[str] = CASHIER_PERMISSIONS,
        role: str = "CASHIER",
        sub: str = "u-1",
        till_id: str | None = "till-1",
        expires_in: int = 300,
        audience: str = AUDIENCE,
        issuer: str = ISSUER,
        kid: str = "k1",
        key: str | None = None,
        algorithm: str = "RS256",
    ) -> str:
        now = int(time.time())
        claims: dict[str, Any] = {
            "sub": sub,
            "role": role,
            "permissions": list(permissions),
            "iss": issuer,
            "aud": audience,
            "iat": now,
            "exp": now + expires_in,
        }
        if till_id is not None:
            claims["till_id"] = till_id
        signing_key = key if key is not None else keys.private_pem
        return jwt.encode(claims, signing_key, algorithm=algorithm, headers={"kid": kid})

    return make


@pytest.fixture
def auth(make_token: Callable[..., str]) -> Callable[..., dict[str, str]]:
    def header(**kwargs: Any) -> dict[str, str]:
        return {"Authorization": f"Bearer {make_token(**kwargs)}"}

    return header
