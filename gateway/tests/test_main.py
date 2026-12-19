"""App-level behaviour: identity headers, permissions, body limits, error envelope, aggregation, OpenAPI and metrics."""

from __future__ import annotations

import json
import logging

import httpx

from support import MANAGER_PERMISSIONS, echo


def test_health_docs_and_metrics_need_no_token(client):
    assert client.get("/health").json() == {"status": "ok"}
    docs = client.get("/docs")
    assert docs.status_code == 200
    assert "swagger-ui" in docs.text
    assert "gateway_requests" in client.get("/metrics").text


def test_ready_is_200_when_every_upstream_answers(client):
    response = client.get("/ready")
    assert response.status_code == 200
    assert set(response.json()["services"].values()) == {"up"}


def test_ready_is_503_when_one_upstream_is_down(client, services):
    services.handlers["payment"] = lambda request: httpx.Response(503)

    response = client.get("/ready")

    assert response.status_code == 503
    assert response.json()["services"]["payment"] == "down"
    assert response.json()["services"]["sale"] == "up"


def test_permission_is_checked_before_anything_is_forwarded(client, auth, services):
    response = client.get("/api/v1/reports/reports/daily", headers=auth())

    assert response.status_code == 403
    body = response.json()["error"]
    assert body["code"] == "FORBIDDEN"
    assert body["details"] == {"required": "report.view"}
    assert services.to("reports") == []


def test_client_supplied_identity_headers_are_replaced(client, auth, services):
    response = client.get(
        "/api/v1/sale/sales/1",
        headers={
            **auth(),
            "X-User-Id": "admin",
            "X-User-Role": "ADMIN",
            "X-Till-Id": "till-99",
            "X-Request-Id": "forged",
        },
    )

    assert response.status_code == 200
    sent = services.to("sale")[-1].headers
    assert sent["x-user-id"] == "u-1"
    assert sent["x-user-role"] == "CASHIER"
    assert sent["x-till-id"] == "till-1"
    assert sent["x-request-id"] == response.headers["X-Request-Id"]
    assert sent["x-request-id"] != "forged"
    assert "authorization" not in sent


def test_idempotency_key_and_body_pass_through(client, auth, services):
    client.post("/api/v1/sale/sales", json={"lines": []}, headers={**auth(), "Idempotency-Key": "sale-abc"})

    sent = services.to("sale")[-1]
    assert sent.headers["idempotency-key"] == "sale-abc"
    assert json.loads(sent.content) == {"lines": []}


def test_mpesa_callback_token_reaches_the_service_but_not_the_logs_or_metrics(client, caplog, services):
    secret = "tok-7f3a9c"
    with caplog.at_level(logging.DEBUG):
        response = client.post(f"/api/v1/payment/payments/mpesa/callback/{secret}", json={"Body": {}})

    assert response.status_code == 200
    assert services.to("payment")[-1].url.path == f"/payments/mpesa/callback/{secret}"
    for record in caplog.records:
        assert secret not in record.getMessage()
        assert secret not in repr(record.__dict__)
    assert secret not in client.get("/metrics").text
    assert any(
        getattr(record, "fields", {}).get("route") == "payment:POST:/payments/mpesa/callback/{token}"
        for record in caplog.records
    )


def test_oversized_body_is_rejected_before_forwarding(client, auth, services):
    response = client.post(
        "/api/v1/sale/sales",
        content=b"x" * 2048,
        headers={**auth(), "Content-Type": "application/json"},
    )

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"
    assert services.to("sale") == []


def test_unknown_route_and_service_use_the_error_envelope(client, auth):
    unknown_path = client.get("/api/v1/sale/does-not-exist", headers=auth())
    assert unknown_path.status_code == 404
    assert unknown_path.json()["error"]["code"] == "ROUTE_NOT_FOUND"
    assert unknown_path.json()["error"]["request_id"] == unknown_path.headers["X-Request-Id"]

    unknown_service = client.get("/api/v1/ghost/anything", headers=auth())
    assert unknown_service.status_code == 404

    outside_api = client.get("/somewhere-else")
    assert outside_api.json()["error"]["code"] == "ROUTE_NOT_FOUND"


def test_cors_allows_the_react_origin_only(client):
    preflight = {
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "authorization,content-type,idempotency-key",
    }
    allowed = client.options("/api/v1/sale/sales", headers={**preflight, "Origin": "http://localhost:5173"})
    assert allowed.status_code == 200
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:5173"

    denied = client.options("/api/v1/sale/sales", headers={**preflight, "Origin": "https://elsewhere.example"})
    assert "access-control-allow-origin" not in denied.headers


def test_responses_carry_security_headers_and_a_request_id(client):
    response = client.get("/health")
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert len(response.headers["X-Request-Id"]) == 32


def test_bootstrap_merges_sections_and_reports_failed_optional_ones(client, auth, services):
    def employees(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/settings":
            return httpx.Response(
                200,
                json=[
                    {"key": "store_name", "value": "Riverside"},
                    {"key": "smtp_password", "value": "not-for-tills"},
                ],
            )
        if request.url.path == "/shifts/current":
            return httpx.Response(500, json={"error": {"code": "DOWN"}})
        return echo(request)

    services.handlers["employees"] = employees

    response = client.get("/api/v1/pos/bootstrap", headers=auth())

    assert response.status_code == 200
    body = response.json()
    assert body["data"]["store_settings"] == {"store_name": "Riverside"}
    assert body["data"]["current_shift"] is None
    assert body["unavailable"] == ["current_shift"]
    assert body["data"]["till"]["path"] == "/tills/till-1"


def test_bootstrap_fails_when_required_store_settings_are_down(client, auth, services):
    services.handlers["employees"] = lambda request: httpx.Response(500, json={"error": {"code": "DOWN"}})

    response = client.get("/api/v1/pos/bootstrap", headers=auth())

    assert response.status_code == 503
    assert response.json()["error"]["details"] == {"sections": ["store_settings"]}


def test_dashboard_needs_report_view_and_survives_one_failing_source(client, auth, services):
    services.handlers["inventory"] = lambda request: (
        httpx.Response(500, json={"error": {"code": "DOWN"}})
        if request.url.path == "/alerts"
        else echo(request)
    )

    cashier = client.get("/api/v1/dashboard", headers=auth())
    assert cashier.status_code == 403

    manager = client.get("/api/v1/dashboard", headers=auth(permissions=MANAGER_PERMISSIONS, role="MANAGER"))
    assert manager.status_code == 200
    body = manager.json()
    assert body["unavailable"] == ["open_alerts"]
    assert body["data"]["open_alerts"] is None
    assert body["data"]["sales_today"]["path"] == "/reports/sales/summary"


def test_merged_openapi_lists_only_reachable_operations_and_prefixes_schemas(client, services):
    sale_spec = {
        "openapi": "3.1.0",
        "paths": {
            "/sales": {
                "post": {
                    "summary": "Create sale",
                    "requestBody": {
                        "content": {
                            "application/json": {"schema": {"$ref": "#/components/schemas/SaleRequest"}},
                        }
                    },
                    "responses": {"201": {"description": "created"}},
                }
            },
            "/admin/secret": {"get": {"responses": {"200": {"description": "not routed by the gateway"}}}},
        },
        "components": {"schemas": {"SaleRequest": {"type": "object"}}},
    }
    employees_spec = {
        "openapi": "3.1.0",
        "paths": {"/auth/login": {"post": {"responses": {"200": {"description": "token"}}}}},
    }

    def employees(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/openapi.json":
            return httpx.Response(200, json=employees_spec)
        return echo(request)

    def sale(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v3/api-docs":
            return httpx.Response(200, json=sale_spec)
        return echo(request)

    services.handlers["employees"] = employees
    services.handlers["sale"] = sale

    doc = client.get("/openapi.json").json()

    sale_post = doc["paths"]["/api/v1/sale/sales"]["post"]
    assert sale_post["security"] == [{"bearerAuth": []}]
    assert sale_post["tags"] == ["sale"]
    schema = sale_post["requestBody"]["content"]["application/json"]["schema"]
    assert schema == {"$ref": "#/components/schemas/sale_SaleRequest"}
    assert "sale_SaleRequest" in doc["components"]["schemas"]
    assert "/api/v1/sale/admin/secret" not in doc["paths"]
    assert doc["paths"]["/api/v1/employees/auth/login"]["post"]["security"] == []

    client.get("/openapi.json")  # a second call inside the cache window does not fetch again
    openapi_fetches = [call for call in services.to("employees") if call.url.path == "/openapi.json"]
    assert len(openapi_fetches) == 1


def test_metrics_count_requests_by_route_template(client, auth):
    client.get("/api/v1/sale/sales/1", headers=auth())

    text = client.get("/metrics").text
    assert 'route="sale:GET:/sales/**"' in text
    assert 'status="200"' in text


def test_dot_segments_are_rejected_even_when_percent_encoded(client, auth, services):
    response = client.get("/api/v1/sale/sales/%2e%2e/admin", headers=auth())

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_PATH"
    assert services.to("sale") == []
