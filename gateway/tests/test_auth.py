"""JWT checks at the HTTP boundary: missing, expired, forged and wrong-audience tokens, JWKS caching, login limits."""

from __future__ import annotations

import httpx
import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from support import echo

PROTECTED = "/api/v1/sale/sales/1"


def test_missing_token_is_401_with_the_error_envelope(client):
    response = client.get(PROTECTED)
    assert response.status_code == 401
    body = response.json()["error"]
    assert body["code"] == "UNAUTHENTICATED"
    assert body["request_id"] == response.headers["X-Request-Id"]


def test_valid_token_is_forwarded(client, auth, services):
    response = client.get(PROTECTED, headers=auth())
    assert response.status_code == 200
    assert services.to("sale")[-1].url.path == "/sales/1"


def test_expired_token_is_rejected(client, auth):
    response = client.get(PROTECTED, headers=auth(expires_in=-120))
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "TOKEN_EXPIRED"


def test_wrong_audience_is_rejected(client, auth):
    response = client.get(PROTECTED, headers=auth(audience="some-other-app"))
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "INVALID_TOKEN"


def test_token_signed_by_another_key_is_rejected(client, auth):
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    other_pem = other.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()
    response = client.get(PROTECTED, headers=auth(key=other_pem))
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "INVALID_TOKEN"


def test_hs256_token_is_rejected_even_with_a_shared_secret(client, auth):
    response = client.get(PROTECTED, headers=auth(key="shared-secret", algorithm="HS256"))
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "INVALID_TOKEN"


def test_login_needs_no_token_and_is_limited_per_ip(client):
    statuses = [
        client.post("/api/v1/employees/auth/login", json={"username": "a", "password": "b"}).status_code
        for _ in range(5)
    ]
    assert statuses == [200] * 5

    limited = client.post("/api/v1/employees/auth/login", json={"username": "a", "password": "b"})
    assert limited.status_code == 429
    assert limited.json()["error"]["code"] == "RATE_LIMITED"
    assert int(limited.headers["Retry-After"]) >= 1


def test_jwks_keys_are_fetched_once_and_refreshed_after_the_cache_expires(build_client, services, clock, keys, auth):
    jwks_fetches: list[httpx.Request] = []

    def employees(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/.well-known/jwks.json":
            jwks_fetches.append(request)
            return httpx.Response(200, json={"keys": [keys.public_jwk]})
        return echo(request)

    services.handlers["employees"] = employees
    with build_client(
        jwks_url="http://localhost:8101/.well-known/jwks.json",
        jwt_public_key_pem=None,
    ) as client:
        headers = auth()
        assert client.get(PROTECTED, headers=headers).status_code == 200
        assert client.get(PROTECTED, headers=headers).status_code == 200
        assert len(jwks_fetches) == 1

        # A token with an unknown key id cannot trigger a fetch inside the refresh window.
        unknown_kid = auth(kid="rotated-away")
        assert client.get(PROTECTED, headers=unknown_kid).status_code == 401
        assert client.get(PROTECTED, headers=unknown_kid).status_code == 401
        assert len(jwks_fetches) == 1

        clock.advance(601)
        assert client.get(PROTECTED, headers=headers).status_code == 200
        assert len(jwks_fetches) == 2
