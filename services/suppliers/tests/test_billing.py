import json
from datetime import timedelta
from uuid import uuid4

import httpx
import pytest

from app.errors import ConflictError
from app.models import now
from app.worker import process_payment


def receive_all(client, order):
    response = client.post(
        f"/purchase-orders/{order['id']}/receipts",
        json={"items": [{"po_item_id": order["items"][0]["id"], "qty_received": 5}]},
        headers={"Idempotency-Key": "receipt"},
    )
    assert response.status_code == 201


def test_invoice_validation(client, invoice, approved):
    assert invoice["status"] == "UNPAID"
    assert invoice["due_date"] == (now().date() + timedelta(days=30)).isoformat()
    data = {"po_id": approved["id"], "invoice_no": invoice["invoice_no"], "amount": "10.00"}
    assert client.post("/invoices", json=data).status_code == 409
    assert (
        client.post(
            "/invoices", json=dict(data, invoice_no="2", supplier_id=str(uuid4()))
        ).status_code
        == 409
    )
    assert client.post("/invoices", json=dict(data, amount=-1)).status_code == 422
    assert client.post(f"/purchase-orders/{approved['id']}/cancel").status_code == 409
    assert client.get(f"/invoices?status=UNPAID&supplier_id={approved['supplier_id']}").json() == [
        invoice
    ]


def test_installments_statement_and_closure(client, approved, invoice, upstream):
    receive_all(client, approved)
    url = "/invoices/" + invoice["id"]
    pay_url = url + "/pay"
    assert client.post(pay_url).status_code == 422
    headers = {"Idempotency-Key": "installment-1"}
    payment = client.post(pay_url, json={"amount": "10.10"}, headers=headers)
    assert payment.status_code == 200, payment.text
    assert payment.json()["status"] == "CAPTURED"
    request = upstream.requests[-1]
    assert str(request.url) == "http://payment.test/payments"
    body = json.loads(request.content)
    assert body["direction"] == "OUT"
    assert body["amount"] == "10.10"
    assert body["supplier_id"] == approved["supplier_id"]
    assert client.post(pay_url, json={"amount": 10.1}, headers=headers).json() == payment.json()
    assert client.post(pay_url, json={"amount": 10}, headers=headers).status_code == 409
    assert (
        client.post(pay_url, json={"amount": 41}, headers={"Idempotency-Key": "large"}).status_code
        == 409
    )
    assert len(upstream.requests) == 2
    assert client.get(url).json()["status"] == "PART_PAID"
    statement = client.get(f"/suppliers/{approved['supplier_id']}/statement").json()
    assert statement["balance"] == "40.75"
    assert statement["total_paid"] == "10.10"
    assert statement["total_invoiced"] == "50.85"
    assert statement["invoices"][0]["payments"] == [payment.json()]
    final = client.post(pay_url, headers={"Idempotency-Key": "installment-2"})
    assert final.json()["amount"] == "40.75"
    assert client.get(url).json()["status"] == "PAID"
    assert client.get("/purchase-orders/" + approved["id"]).json()["status"] == "CLOSED"
    assert client.post(pay_url, headers={"Idempotency-Key": "again"}).status_code == 409


def test_all_invoices_and_all_goods_required_to_close(client, approved):
    url = "/purchase-orders/" + approved["id"]
    invoices = [
        client.post(
            "/invoices",
            json={
                "po_id": approved["id"],
                "amount": amount,
                "invoice_no": f"INV-{i}",
            },
        ).json()
        for i, amount in enumerate(("20.00", "30.85"))
    ]
    client.post(f"/invoices/{invoices[0]['id']}/pay", headers={"Idempotency-Key": "a"})
    receive_all(client, approved)
    assert client.get(url).json()["status"] == "RECEIVED"
    client.post(f"/invoices/{invoices[1]['id']}/pay", headers={"Idempotency-Key": "b"})
    assert client.get(url).json()["status"] == "CLOSED"


def test_payment_before_delivery_closes_on_receipt(client, approved, invoice):
    client.post(f"/invoices/{invoice['id']}/pay", headers={"Idempotency-Key": "prepaid"})
    assert client.get("/purchase-orders/" + approved["id"]).json()["status"] == "APPROVED"
    receive_all(client, approved)
    assert client.get("/purchase-orders/" + approved["id"]).json()["status"] == "CLOSED"


@pytest.mark.parametrize(
    ("failure", "code"),
    [
        (httpx.ReadTimeout("timeout"), 503),
        (httpx.Response(500), 502),
        (httpx.Response(200, json={"status": "CAPTURED"}), 502),
        (httpx.Response(200, json={"payment_id": "wrong", "status": "CAPTURED", "amount": 1}), 502),
    ],
)
def test_unconfirmed_payment_reserves_balance(client, invoice, upstream, failure, code):
    url = "/invoices/" + invoice["id"]
    headers = {"Idempotency-Key": "original"}
    upstream.responses.append(failure)
    assert client.post(url + "/pay", headers=headers).status_code == code
    assert client.get(url).json()["balance"] == invoice["amount"]
    assert client.post(url + "/pay", headers={"Idempotency-Key": "next"}).status_code == 409
    assert client.post(url + "/pay", headers=headers).json()["status"] == "CAPTURED"
    assert len(upstream.requests) == 2
    assert (
        upstream.requests[0].headers["Idempotency-Key"]
        == upstream.requests[1].headers["Idempotency-Key"]
    )
    assert len(client.get(url).json()["payments"]) == 1


def test_failed_payment_can_be_retried_with_new_key(client, upstream, invoice):
    url = "/invoices/" + invoice["id"]
    upstream.responses.append(
        httpx.Response(200, json={"payment_id": "failed", "status": "FAILED"})
    )
    assert client.post(url + "/pay", headers={"Idempotency-Key": "payment"}).status_code == 422
    assert client.get(url).json()["amount_paid"] == "0.00"
    assert client.post(url + "/pay", headers={"Idempotency-Key": "retry"}).status_code == 200
    assert client.get(url).json()["amount_paid"] == "50.85"


def test_pending_payment_event_idempotency(client, upstream, invoice):
    url = "/invoices/" + invoice["id"]
    upstream.responses.append(httpx.Response(202, json={"payment_id": "p1", "status": "PENDING"}))
    result = client.post(url + "/pay", headers={"Idempotency-Key": "pending"})
    assert result.status_code == 202
    assert client.get(url).json()["status"] == "UNPAID"
    engine = client.app.state.engine
    payload = {
        "direction": "OUT",
        "payment_id": "p1",
        "supplier_payment_id": result.json()["id"],
        "amount": 1,
    }
    event = {"version": 1, "event_id": str(uuid4()), "payload": payload}
    with pytest.raises(ConflictError):
        process_payment(engine, "payment.captured", json.dumps(event).encode())
    payload["amount"] = invoice["amount"]
    for _ in range(2):
        process_payment(engine, "payment.captured", json.dumps(event).encode())
    settled = client.get(url).json()
    assert settled["status"] == "PAID"
    assert settled["balance"] == "0.00"
    assert len(settled["payments"]) == 1
