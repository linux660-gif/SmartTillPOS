from concurrent.futures import ThreadPoolExecutor
from threading import Event

import httpx

from app.clients import PayoutResult
from app.models import PaymentStatus


def test_second_payout_cannot_spend_pending_balance(client, invoice, monkeypatch):
    started, release = Event(), Event()

    def slow_payment(_payload, _payout_id, _request_id):
        started.set()
        assert release.wait(10)
        return PayoutResult(payment_id="settled", status=PaymentStatus.CAPTURED)

    monkeypatch.setattr(client.app.state.upstreams, "pay", slow_payment)
    url = f"/invoices/{invoice['id']}/pay"
    with ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(client.post, url, headers={"Idempotency-Key": "one"})
        try:
            assert started.wait(10)
            assert client.post(url, headers={"Idempotency-Key": "two"}).status_code == 409
        finally:
            release.set()
        assert first.result().status_code == 200
    assert client.get("/invoices/" + invoice["id"]).json()["balance"] == "0.00"


def test_receipt_timeout_then_duplicate_retries_apply_once(client, approved, upstream):
    url = "/purchase-orders/" + approved["id"]
    upstream.responses.append(httpx.ReadTimeout("timeout"))

    def post():
        return client.post(
            url + "/receipts",
            headers={"Idempotency-Key": "receipt"},
            json={"items": [{"po_item_id": approved["items"][0]["id"], "qty_received": 1}]},
        )

    assert post().status_code == 503
    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = pool.submit(post), pool.submit(post)
        assert first.result().json()["id"] == second.result().json()["id"]
    assert client.get(url).json()["items"][0]["qty_received"] == 1
    assert len(client.get(url + "/receipts").json()) == 1
