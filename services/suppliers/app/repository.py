from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from .errors import ConflictError, ServiceError
from .models import (
    Entity,
    GoodsReceipt,
    Invoice,
    InvoiceStatus,
    OrderStatus,
    Payment,
    PurchaseOrder,
    ReceiptStatus,
    Supplier,
    SupplierProduct,
    SupplierStatus,
)


def get[T: Entity](db: Session, model: type[T], entity_id: UUID, *, lock: bool = False) -> T:
    entity = db.get(model, entity_id, with_for_update=lock)
    if entity is None:
        raise ServiceError(404, "NOT_FOUND", f"{model.__name__} not found.")
    return entity


def list_suppliers(
    db: Session,
    q: str | None,
    status: SupplierStatus | None,
    product_id: UUID | None,
    limit: int,
    offset: int,
):
    query = select(Supplier)
    if q:
        query = query.where(Supplier.name.icontains(q, autoescape=True))
    if status:
        query = query.where(Supplier.status == status)
    if product_id:
        query = query.where(Supplier.products.any(SupplierProduct.product_id == product_id))
    return db.scalars(query.order_by(Supplier.name, Supplier.id).offset(offset).limit(limit)).all()


def list_orders(
    db: Session,
    supplier_id: UUID | None,
    status: OrderStatus | None,
    limit: int,
    offset: int,
):
    query = select(PurchaseOrder)
    if supplier_id:
        query = query.where(PurchaseOrder.supplier_id == supplier_id)
    if status:
        query = query.where(PurchaseOrder.status == status)
    return db.scalars(
        query.order_by(PurchaseOrder.order_date.desc(), PurchaseOrder.id)
        .offset(offset)
        .limit(limit)
    ).all()


def list_receipts(db: Session, po_id: UUID):
    get(db, PurchaseOrder, po_id)
    return db.scalars(
        select(GoodsReceipt)
        .where(GoodsReceipt.po_id == po_id)
        .order_by(GoodsReceipt.received_at, GoodsReceipt.id)
    ).all()


def list_invoices(
    db: Session,
    supplier_id: UUID | None,
    status: InvoiceStatus | None = None,
    limit: int | None = None,
    offset: int = 0,
):
    query = select(Invoice)
    if supplier_id:
        query = query.where(Invoice.supplier_id == supplier_id)
    if status:
        query = query.where(Invoice.status == status)
    return db.scalars(
        query.order_by(Invoice.due_date, Invoice.id).offset(offset).limit(limit)
    ).all()


def ensure_no_pending_receipt(db: Session, po_id: UUID) -> None:
    pending = select(GoodsReceipt.id).where(
        GoodsReceipt.po_id == po_id, GoodsReceipt.status == ReceiptStatus.PENDING
    )
    if db.scalar(pending):
        raise ConflictError("A receipt is pending. Retry it with its original Idempotency-Key.")


def previous_request[T: (GoodsReceipt, Payment)](
    db: Session,
    model: type[T],
    key: str,
    request_body: dict,
) -> T | None:
    previous = db.scalar(select(model).where(model.idempotency_key == key))
    if previous and previous.request_body != request_body:
        raise ConflictError("Idempotency-Key was already used for a different request.")
    return previous
