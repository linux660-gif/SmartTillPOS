from uuid import uuid4

import pytest


def test_public_routes_and_identity(client):
    client.headers.clear()
    assert client.get("/").json()["status"] == "running"
    assert client.get("/health").status_code == client.get("/ready").status_code == 200
    assert "/invoices/{invoice_id}/pay" in client.get("/openapi.json").json()["paths"]
    result = client.get("/suppliers", headers={"X-Request-Id": "trace-1"})
    assert result.status_code == 401
    assert result.json()["error"]["request_id"] == result.headers["X-Request-Id"] == "trace-1"


@pytest.mark.parametrize("role", ["CASHIER", "CUSTOMER"])
def test_denied_roles(client, role):
    assert client.get("/suppliers", headers={"X-User-Role": role}).status_code == 403


def test_clerk_permissions(client, draft):
    client.headers["X-User-Role"] = "STOCK_CLERK"
    assert client.get("/suppliers").status_code == 200
    assert client.get("/purchase-orders").json()[0]["id"] == draft["id"]
    assert client.post("/suppliers", json={"name": "New"}).status_code == 403
    assert client.post(f"/purchase-orders/{draft['id']}/submit").status_code == 403
    assert client.get("/invoices").status_code == 403
    assert client.get(f"/suppliers/{draft['supplier_id']}/statement").status_code == 403


def test_supplier_contacts_products_and_search(client):
    client.headers["X-User-Role"] = "ADMIN"
    product = {"product_id": str(uuid4()), "unit_cost": "11.05", "lead_time_days": 5}
    data = {
        "name": " Mills ",
        "phone": "555",
        "contacts": [{"name": "Alex"}],
        "products": [product],
    }
    supplier = client.post("/suppliers", json=data).json()
    url = "/suppliers/" + supplier["id"]
    assert supplier["name"] == "Mills"
    assert client.get(
        "/suppliers", params={"q": "Ill", "product_id": product["product_id"]}
    ).json() == [supplier]
    assert client.get("/suppliers", params={"product_id": str(uuid4())}).json() == []
    product["unit_cost"] = "12.34"
    updated = client.patch(url, json={"products": [product], "phone": None}).json()
    assert updated["contacts"] == supplier["contacts"]
    assert updated["phone"] is None
    assert client.get(url).json()["products"][0]["unit_cost"] == "12.34"
    assert client.patch(url, json={"contacts": []}).json()["contacts"] == []
    assert client.patch(url, json={"name": None}).status_code == 422
    assert client.patch(url, json={"products": [product, product]}).status_code == 422
    assert client.post("/suppliers", json={"name": "  "}).status_code == 422
    assert client.get("/suppliers/" + str(uuid4())).status_code == 404


def test_inactive_supplier(client, draft):
    supplier_id = draft["supplier_id"]
    client.patch("/suppliers/" + supplier_id, json={"status": "INACTIVE"})
    item = {"product_id": str(uuid4()), "qty_ordered": 1, "unit_cost": "0.99"}
    response = client.post("/purchase-orders", json={"supplier_id": supplier_id, "items": [item]})
    assert response.status_code == 409
    assert client.post(f"/purchase-orders/{draft['id']}/submit").status_code == 409
    assert client.get("/suppliers?status=ACTIVE").json() == []


def test_order_transitions(client, draft):
    assert draft["total"] == "50.85"
    assert draft["created_by"] == client.headers["X-User-Id"]
    url = "/purchase-orders/" + draft["id"]
    assert client.post(url + "/approve").status_code == 409
    assert client.post(url + "/submit").json()["status"] == "SUBMITTED"
    assert client.post(url + "/cancel").status_code == 409
    assert client.post(url + "/reject").json()["status"] == "DRAFT"
    client.post(url + "/submit")
    approved = client.post(url + "/approve").json()
    assert approved["approved_by"] == client.headers["X-User-Id"]
    assert client.post(url + "/cancel").json()["status"] == "CANCELLED"
    assert client.post(url + "/submit").status_code == 409


def test_order_validation(client, supplier):
    line = {"product_id": str(uuid4()), "qty_ordered": 1, "unit_cost": "2.50"}
    for items in ([], [line, line], [dict(line, qty_ordered=0)], [dict(line, unit_cost="2.555")]):
        result = client.post(
            "/purchase-orders", json={"supplier_id": supplier["id"], "items": items}
        )
        assert result.status_code == 422
        assert result.json()["error"]["code"] == "VALIDATION_ERROR"
    assert client.get("/purchase-orders").json() == []


def test_revise_rejected_draft(client, draft):
    url = "/purchase-orders/" + draft["id"]
    data = {
        "supplier_id": draft["supplier_id"],
        "items": [
            {"product_id": draft["items"][0]["product_id"], "qty_ordered": 2, "unit_cost": "0.50"},
            {"product_id": str(uuid4()), "qty_ordered": 3, "unit_cost": "1.01"},
        ],
    }
    client.post(url + "/submit")
    assert client.put(url, json=data).status_code == 409
    client.post(url + "/reject")
    updated = client.put(url, json=data).json()
    assert updated["total"] == "4.03"
    assert updated["po_no"] == draft["po_no"]
    assert len(client.get(url).json()["items"]) == 2
