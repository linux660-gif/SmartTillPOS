from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from .database import write
from .errors import ConflictError
from .models import (
    Contact,
    Invoice,
    InvoiceStatus,
    OrderItem,
    OrderStatus,
    PurchaseOrder,
    Supplier,
    SupplierProduct,
    SupplierStatus,
)
from .repository import ensure_no_pending_receipt, get
from .schemas import OrderIn, SupplierIn, SupplierPatch


def save_supplier(db: Session, data: SupplierIn | SupplierPatch, supplier_id: UUID | None = None):
    with write(db):
        if supplier_id:
            supplier = get(db, Supplier, supplier_id, lock=True)
        else:
            supplier = Supplier()
            db.add(supplier)
        fields = data.model_dump(exclude_unset=True, exclude={"contacts", "products"})
        for key, value in fields.items():
            setattr(supplier, key, value)
        if "contacts" in data.model_fields_set:
            supplier.contacts = [Contact(**c.model_dump()) for c in data.contacts]
        if "products" in data.model_fields_set:
            supplier.products = [SupplierProduct(**p.model_dump()) for p in data.products]
    return supplier


def save_order(db: Session, data: OrderIn, actor: UUID, po_id: UUID | None = None):
    with write(db):
        if po_id:
            order = get(db, PurchaseOrder, po_id, lock=True)
            if order.status != OrderStatus.DRAFT:
                raise ConflictError("Only a draft order can be edited.")
        else:
            order = PurchaseOrder(created_by=actor)
        supplier = get(db, Supplier, data.supplier_id, lock=True)
        if supplier.status != SupplierStatus.ACTIVE:
            raise ConflictError("Cannot place an order with an inactive supplier.")
        order.supplier_id = supplier.id
        order.expected_date = data.expected_date
        order.total = data.calculate_total()
        existing = {line.product_id: line for line in order.items}
        items = []
        for line in data.items:
            item = existing.get(line.product_id) or OrderItem(product_id=line.product_id)
            item.qty_ordered = line.qty_ordered
            item.unit_cost = line.unit_cost
            items.append(item)
        order.items = items
        db.add(order)
    return order


TRANSITIONS = {
    "submit": ({OrderStatus.DRAFT}, OrderStatus.SUBMITTED),
    "approve": ({OrderStatus.SUBMITTED}, OrderStatus.APPROVED),
    "reject": ({OrderStatus.SUBMITTED}, OrderStatus.DRAFT),
    "cancel": ({OrderStatus.DRAFT, OrderStatus.APPROVED}, OrderStatus.CANCELLED),
}


def transition(db: Session, po_id: UUID, action: str, actor: UUID):
    with write(db):
        order = get(db, PurchaseOrder, po_id, lock=True)
        allowed, target = TRANSITIONS[action]
        if order.status not in allowed:
            raise ConflictError(f"Cannot {action} an order in {order.status} state.")
        if action in ("submit", "approve") and (
            get(db, Supplier, order.supplier_id, lock=True).status != SupplierStatus.ACTIVE
        ):
            raise ConflictError("Cannot submit or approve for an inactive supplier.")
        if action == "approve":
            order.approved_by = actor
        if action == "cancel":
            ensure_no_pending_receipt(db, po_id)
            if db.scalar(select(Invoice.id).where(Invoice.po_id == po_id)):
                raise ConflictError("Cannot cancel an invoiced order.")
        order.status = target
    return order


def close_if_settled(db: Session, order: PurchaseOrder) -> None:
    if order.status == OrderStatus.RECEIVED:
        statuses = db.scalars(select(Invoice.status).where(Invoice.po_id == order.id)).all()
        if statuses and all(s == InvoiceStatus.PAID for s in statuses):
            order.status = OrderStatus.CLOSED
