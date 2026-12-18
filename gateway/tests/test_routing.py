"""Route table: matching, permission lookup, deny-by-default, internal rules and startup validation."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from app.errors import GatewayError
from app.routing import compile_template, load_route_table

ROUTES = Path(__file__).resolve().parents[1] / "config" / "routes.yaml"


@pytest.fixture(scope="module")
def table():
    return load_route_table(ROUTES, env={})


def test_shipped_table_covers_all_seven_services(table):
    assert set(table.upstreams) == {"employees", "sale", "inventory", "suppliers", "payment", "reports", "receipt"}
    assert table.upstream("payment").timeout_seconds == 30
    assert table.upstream("sale").timeout_seconds is None


def test_template_matching():
    assert compile_template("/sales/{id}/checkout").fullmatch("/sales/42/checkout")
    assert not compile_template("/sales/{id}").fullmatch("/sales/42/extra")
    assert compile_template("/products/**").fullmatch("/products")
    assert compile_template("/products/**").fullmatch("/products/a/b")
    assert not compile_template("/products/**").fullmatch("/productsX")


def test_wrong_method_is_405_and_unknown_path_is_404(table):
    with pytest.raises(GatewayError) as wrong_method:
        table.resolve("sale", "DELETE", "/sales")
    assert wrong_method.value.status_code == 405

    with pytest.raises(GatewayError) as unknown:
        table.resolve("sale", "GET", "/nope")
    assert unknown.value.status_code == 404
    assert unknown.value.code == "ROUTE_NOT_FOUND"


def test_internal_endpoints_are_never_reachable(table):
    with pytest.raises(GatewayError) as exc:
        table.resolve("inventory", "POST", "/stock/reservations/123")
    assert exc.value.status_code == 404
    assert table.find("inventory", "GET", "/stock/reservations/123") is None


def test_first_matching_rule_decides_the_permission(table):
    assert table.resolve("payment", "GET", "/payments/reconciliation").permission == "report.view"
    assert table.resolve("payment", "GET", "/payments/abc").permission == "payment.capture"
    assert table.resolve("payment", "POST", "/payments/abc/refunds").permission == "refund.create"


def test_mpesa_callback_is_public_and_its_label_hides_the_token(table):
    route = table.resolve("payment", "POST", "/payments/mpesa/callback/s3cr3t-token")
    assert route.public
    assert "s3cr3t-token" not in route.label
    assert route.label == "payment:POST:/payments/mpesa/callback/{token}"


def test_environment_overrides_the_upstream_url():
    table = load_route_table(ROUTES, env={"GATEWAY_SERVICE_PAYMENT_URL": "http://payment:8105/"})
    assert table.upstream("payment").url == "http://payment:8105"


@pytest.mark.parametrize(
    "rule, message",
    [
        ({"service": "sale", "method": "GET", "path": "/x"}, "exactly one"),
        ({"service": "sale", "method": "GET", "path": "/x", "public": True, "permission": "a.b"}, "exactly one"),
        ({"service": "sale", "method": "GET", "path": "/x/**/y", "permission": "a.b"}, "last segment"),
        ({"service": "ghost", "method": "GET", "path": "/x", "public": True}, "unknown service"),
        ({"service": "sale", "method": "FETCH", "path": "/x", "public": True}, "method"),
        ({"service": "sale", "method": "GET", "path": "x", "public": True}, "start with"),
        ({"service": "sale", "method": "GET", "path": "/x", "public": True, "rate_limit": "daily"}, "rate_limit"),
    ],
)
def test_malformed_rules_fail_at_startup(tmp_path, rule, message):
    config = tmp_path / "routes.yaml"
    config.write_text(yaml.safe_dump({"services": {"sale": {"url": "http://sale"}}, "routes": [rule]}))
    with pytest.raises(ValueError, match=message):
        load_route_table(config, env={})
