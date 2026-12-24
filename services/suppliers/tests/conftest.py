from collections import deque
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from app.main import create_app


class UpstreamStub:
    def __init__(self):
        self.requests = []
        self.responses = deque()

    def __call__(self, request):
        self.requests.append(request)
        if self.responses:
            response = self.responses.popleft()
            if isinstance(response, Exception):
                raise response
            return response
        if request.url.path == "/stock/receive":
            return httpx.Response(201)
        assert request.url.path == "/payments"
        return httpx.Response(200, json={"payment_id": str(uuid4()), "status": "CAPTURED"})


@pytest.fixture
def upstream():
    return UpstreamStub()


@pytest.fixture
def client(tmp_path, upstream, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'test.db').as_posix()}"
    monkeypatch.setenv("SUPPLIERS_DATABASE_URL", url)
    monkeypatch.setenv("INVENTORY_URL", "http://inventory.test")
    monkeypatch.setenv("PAYMENT_URL", "http://payment.test")
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    command.upgrade(config, "head")
    app = create_app(url, transport=httpx.MockTransport(upstream))
    with TestClient(app) as client:
        client.headers.update({"X-User-Id": str(uuid4()), "X-User-Role": "MANAGER"})
        yield client


@pytest.fixture
def supplier(client):
    response = client.post("/suppliers", json={"name": "Fresh Produce", "payment_terms_days": 30})
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture
def draft(client, supplier):
    response = client.post(
        "/purchase-orders",
        json={
            "supplier_id": supplier["id"],
            "items": [{"product_id": str(uuid4()), "qty_ordered": 5, "unit_cost": "10.17"}],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture
def approved(client, draft):
    url = "/purchase-orders/" + draft["id"]
    assert client.post(url + "/submit").json()["status"] == "SUBMITTED"
    return client.post(url + "/approve").json()


@pytest.fixture
def invoice(client, approved):
    response = client.post(
        "/invoices",
        json={
            "po_id": approved["id"],
            "invoice_no": "INV-1",
            "amount": "50.85",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()
