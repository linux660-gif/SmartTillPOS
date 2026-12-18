"""Helpers shared by the gateway tests: fake upstream services, a clock the tests move by hand, and signing keys."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass

import httpx
import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

ISSUER = "smarttillpos-employees"
AUDIENCE = "smarttillpos"
PORT_TO_SERVICE = {
    8101: "employees",
    8102: "sale",
    8103: "inventory",
    8104: "suppliers",
    8105: "payment",
    8106: "reports",
    8107: "receipt",
}
CASHIER_PERMISSIONS = ["sale.create", "payment.capture", "inventory.read"]
MANAGER_PERMISSIONS = [*CASHIER_PERMISSIONS, "refund.create", "report.view", "supplier.read"]

Handler = Callable[[httpx.Request], httpx.Response]


@dataclass(frozen=True)
class SigningKeys:
    private_pem: str
    public_pem: str
    public_jwk: dict[str, str]


def make_signing_keys() -> SigningKeys:
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = private.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()
    public_key = private.public_key()
    public_pem = public_key.public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode()
    public_jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(public_key))
    public_jwk.update({"kid": "k1", "alg": "RS256", "use": "sig"})
    return SigningKeys(private_pem=private_pem, public_pem=public_pem, public_jwk=public_jwk)


def echo(request: httpx.Request) -> httpx.Response:
    """Default upstream reply: shows the path, query and headers the gateway actually sent."""
    return httpx.Response(
        200,
        json={
            "path": request.url.path,
            "query": request.url.query.decode(),
            "headers": dict(request.headers),
        },
    )


def service_of(request: httpx.Request) -> str | None:
    return PORT_TO_SERVICE.get(request.url.port or 0)


class FakeClock:
    def __init__(self) -> None:
        self.now = 1_000.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class FakeServices:
    """Stands in for the seven upstream services. Set `handlers[service]` to script a reply; the default echoes."""

    def __init__(self) -> None:
        self.handlers: dict[str, Handler] = {}
        self.calls: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request)
        handler = self.handlers.get(service_of(request) or "", echo)
        return handler(request)

    def to(self, service: str) -> list[httpx.Request]:
        return [call for call in self.calls if service_of(call) == service]
