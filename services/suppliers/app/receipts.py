from uuid import UUID

from sqlalchemy.orm import Session

from .clients import UpstreamRejectedError, Upstreams
from .database import write
from .errors import ConflictError, ServiceError
from .models import (
    GoodsReceipt,
    OrderStatus,
    Outbox,
    PurchaseOrder,
    ReceiptItem,
    ReceiptStatus,
)
from .orders import close_if_settled
from .repository import ensure_no_pending_receipt, get, previous_request
from .schemas import ReceiptIn


def prepare_receipt(
    db: Session,
    order: PurchaseOrder,
    data: ReceiptIn,
    actor: UUID,
    key: str,
) -> GoodsReceipt:
    body = {"po_id": str(order.id), "actor": str(actor), **data.model_dump(mode="json")}
    previous = previous_request(db, GoodsReceipt, key, body)
    if previous:
        if previous.status == ReceiptStatus.FAILED:
            raise UpstreamRejectedError("Inventory")
        return previous

    ensure_no_pending_receipt(db, order.id)
    if order.status not in (OrderStatus.APPROVED, OrderStatus.PARTIALLY_RECEIVED):
        raise ConflictError(
            "Goods can only be received against an approved or partially received order."
        )
    lines = {line.id: line for line in order.items}
    for item in data.items:
        line = lines.get(item.po_item_id)
        if line is None:
            raise ServiceError(422, "INVALID_ITEM", "Receipt item does not belong to the order.")
        if item.qty_received + item.qty_rejected > line.qty_ordered - line.qty_received:
            raise ConflictError("Receipt exceeds the outstanding order quantity.")

    receipt = GoodsReceipt(
        po_id=order.id,
        received_by=actor,
        location_id=data.location_id,
        note=data.note,
        items=[ReceiptItem(**item.model_dump()) for item in data.items],
        idempotency_key=key,
        request_body=body,
    )
    db.add(receipt)
    db.flush()
    return receipt


def receive(
    db: Session,
    po_id: UUID,
    data: ReceiptIn,
    actor: UUID,
    key: str,
    upstreams: Upstreams,
    request_id: str,
) -> GoodsReceipt:
    with write(db):
        order = get(db, PurchaseOrder, po_id, lock=True)
        receipt = prepare_receipt(db, order, data, actor, key)
        if receipt.status == ReceiptStatus.POSTED:
            return receipt
        products = {line.id: str(line.product_id) for line in order.items}
        payload = {
            "receipt_id": str(receipt.id),
            "po_id": str(po_id),
            "received_by": str(actor),
            "location_id": str(data.location_id) if data.location_id else None,
            "items": [
                {"product_id": products[item.po_item_id], "qty": item.qty_received}
                for item in data.items
                if item.qty_received
            ],
        }

    # Timeouts leave the receipt pending so retries reuse its ID.
    if payload["items"]:
        try:
            upstreams.receive(payload, receipt.id, request_id)
        except UpstreamRejectedError:
            with write(db):
                failed = get(db, GoodsReceipt, receipt.id, lock=True)
                if failed.status == ReceiptStatus.PENDING:
                    failed.status = ReceiptStatus.FAILED
            raise

    with write(db):
        order = get(db, PurchaseOrder, po_id, lock=True)
        receipt = get(db, GoodsReceipt, receipt.id, lock=True)
        if receipt.status == ReceiptStatus.POSTED:
            return receipt
        if receipt.status == ReceiptStatus.FAILED:
            raise UpstreamRejectedError("Inventory")
        receipt.status = ReceiptStatus.POSTED
        if payload["items"]:
            lines = {line.id: line for line in order.items}
            for item in receipt.items:
                lines[item.po_item_id].qty_received += item.qty_received
            complete = all(line.qty_ordered == line.qty_received for line in order.items)
            order.status = OrderStatus.RECEIVED if complete else OrderStatus.PARTIALLY_RECEIVED
            db.add(
                Outbox(
                    aggregate_id=po_id,
                    event_type="po.received",
                    correlation_id=request_id,
                    payload={
                        **payload,
                        "supplier_id": str(order.supplier_id),
                        "status": order.status.value,
                    },
                )
            )
            close_if_settled(db, order)
    return receipt
