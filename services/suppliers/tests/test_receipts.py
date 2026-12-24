import json
from unittest.mock import Mock
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Outbox
from app.worker import publish_batch


def receipt(order, qty, rejected=0):
    return {
        "items": [
            {
                "po_item_id": order["items"][0]["id"],
                "qty_received": qty,
                "qty_rejected": rejected,
            }
        ]
    }


def test_partial_and_full_receipt(client, approved, upstream):
    order_url = "/purchase-orders/" + approved["id"]
    url = order_url + "/receipts"
    client.headers["X-User-Role"] = "STOCK_CLERK"
    headers = {"Idempotency-Key": "r1", "X-Request-Id": "trace"}
    data = receipt(approved, 2, 1)
    data["location_id"] = str(uuid4())
    data["note"] = "One damaged unit"
    response = client.post(url, json=data, headers=headers)
    assert response.status_code == 201, response.text
    assert response.json()["status"] == "POSTED"
    assert response.json()["received_by"] == client.headers["X-User-Id"]
    assert client.post(url, json=data, headers=headers).json() == response.json()
    assert client.post(url, json=receipt(approved, 3), headers=headers).status_code == 409
    assert len(upstream.requests) == 1
    request = upstream.requests[0]
    assert str(request.url) == "http://inventory.test/stock/receive"
    assert request.headers["Idempotency-Key"] == response.json()["id"]
    sent = json.loads(request.content)
    assert sent["items"] == [{"product_id": approved["items"][0]["product_id"], "qty": 2}]
    assert sent["location_id"] == data["location_id"]
    order = client.get(order_url).json()
    assert order["status"] == "PARTIALLY_RECEIVED"
    assert order["items"][0]["qty_received"] == 2
    assert (
        client.post(url, json=receipt(approved, 3), headers={"Idempotency-Key": "r2"}).status_code
        == 201
    )
    assert client.get(order_url).json()["status"] == "RECEIVED"
    assert len(client.get(url).json()) == 2
    assert (
        client.post(url, json=receipt(approved, 1), headers={"Idempotency-Key": "r3"}).status_code
        == 409
    )


def test_outbox_retries_preserve_event_ids(client, approved):
    url = f"/purchase-orders/{approved['id']}/receipts"
    for key, qty in (("r1", 2), ("r2", 3)):
        headers = {"Idempotency-Key": key, "X-Request-Id": "trace"}
        assert client.post(url, json=receipt(approved, qty), headers=headers).status_code == 201

    channel = Mock()
    channel.basic_publish.side_effect = RuntimeError("unavailable")
    engine = client.app.state.engine
    with pytest.raises(RuntimeError):
        publish_batch(engine, channel, "events")
    first_id = channel.basic_publish.call_args.kwargs["properties"].message_id
    channel.basic_publish.reset_mock(side_effect=True)
    publish_batch(engine, channel, "events")
    publish_batch(engine, channel, "events")
    assert channel.basic_publish.call_count == 2
    args = channel.basic_publish.call_args_list[0].kwargs
    event = json.loads(args["body"])
    assert args["routing_key"] == "po.received"
    assert event["event_id"] == first_id
    assert event["correlation_id"] == "trace"
    assert event["payload"]["status"] == "PARTIALLY_RECEIVED"


def test_rejections_do_not_add_stock(client, approved, upstream):
    order_url = "/purchase-orders/" + approved["id"]
    url = order_url + "/receipts"
    client.headers["Idempotency-Key"] = "rejected"
    assert client.post(url, json=receipt(approved, 0, 5)).status_code == 201
    assert client.get(order_url).json()["status"] == "APPROVED"
    assert not upstream.requests


def test_invalid_receipts_never_post_to_inventory(client, approved, upstream):
    url = f"/purchase-orders/{approved['id']}/receipts"
    assert client.post(url, json=receipt(approved, 1)).status_code == 422
    client.headers["Idempotency-Key"] = "invalid"
    for qty in (0, -1, 0.5):
        assert client.post(url, json=receipt(approved, qty)).status_code == 422
    assert client.post(url, json=receipt(approved, 5, 1)).status_code == 409
    data = receipt(approved, 1)
    data["items"] *= 2
    assert client.post(url, json=data).status_code == 422
    data["items"][1] = {"po_item_id": str(uuid4()), "qty_received": 1}
    assert client.post(url, json=data).status_code == 422
    assert client.get(url).json() == []
    assert not upstream.requests


def test_inventory_timeout_retries_stable_request(client, approved, upstream):
    order_url = "/purchase-orders/" + approved["id"]
    url = order_url + "/receipts"
    data = receipt(approved, 5)
    headers = {"Idempotency-Key": "receive-1"}
    upstream.responses.append(httpx.ReadTimeout("lost reply"))
    assert client.post(url, json=data, headers=headers).status_code == 503
    assert client.get(order_url).json()["status"] == "APPROVED"
    assert client.post(order_url + "/cancel").status_code == 409
    assert client.post(url, json=data, headers={"Idempotency-Key": "new"}).status_code == 409
    with Session(client.app.state.engine) as db:
        assert db.scalar(select(Outbox)) is None
    assert client.post(url, json=data, headers=headers).status_code == 201
    assert len({r.headers["Idempotency-Key"] for r in upstream.requests}) == 1
    assert client.get(order_url).json()["status"] == "RECEIVED"


def test_inventory_decline_allows_correction(client, approved, upstream):
    url = f"/purchase-orders/{approved['id']}/receipts"
    data = receipt(approved, 1)
    upstream.responses.append(httpx.Response(422))
    assert client.post(url, json=data, headers={"Idempotency-Key": "bad"}).status_code == 422
    assert client.get(url).json()[0]["status"] == "FAILED"
    assert client.post(url, json=data, headers={"Idempotency-Key": "corrected"}).status_code == 201
