from collections.abc import Iterator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from sqlalchemy.orm import Session

from . import billing, orders, receipts, repository
from .errors import ServiceError
from .models import (
    Invoice,
    InvoiceStatus,
    OrderStatus,
    PaymentStatus,
    PurchaseOrder,
    Supplier,
    SupplierStatus,
)
from .schemas import (
    InvoiceIn,
    InvoiceOut,
    OrderIn,
    OrderOut,
    PaymentIn,
    PaymentOut,
    ReceiptIn,
    ReceiptOut,
    Statement,
    SupplierIn,
    SupplierOut,
    SupplierPatch,
)


def session(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine, expire_on_commit=False) as db:
        yield db


def staff(
    x_user_id: Annotated[str | None, Header()] = None,
    x_user_role: Annotated[str | None, Header()] = None,
) -> UUID:
    if not x_user_id or not x_user_role:
        raise ServiceError(401, "UNAUTHENTICATED", "Gateway identity required.")
    if x_user_role not in {"MANAGER", "ADMIN", "STOCK_CLERK"}:
        raise ServiceError(403, "FORBIDDEN", "Supplier access denied.")
    try:
        return UUID(x_user_id)
    except ValueError as exc:
        raise ServiceError(401, "UNAUTHENTICATED", "Invalid gateway identity.") from exc


def manager(user: Annotated[UUID, Depends(staff)], request: Request) -> UUID:
    if request.headers["X-User-Role"] not in {"MANAGER", "ADMIN"}:
        raise ServiceError(403, "FORBIDDEN", "Manager or admin role required.")
    return user


DB = Annotated[Session, Depends(session)]
Staff = Annotated[UUID, Depends(staff)]
Manager = Annotated[UUID, Depends(manager)]
Key = Annotated[str, Header(alias="Idempotency-Key", pattern=r"^[!-~]{1,128}$")]
Limit = Annotated[int, Query(ge=1, le=200)]
Offset = Annotated[int, Query(ge=0)]

router = APIRouter()


@router.get(
    "/suppliers",
    response_model=list[SupplierOut],
    tags=["Suppliers"],
    dependencies=[Depends(staff)],
)
def suppliers(
    db: DB,
    q: str | None = None,
    status: SupplierStatus | None = None,
    product_id: UUID | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
):
    return repository.list_suppliers(db, q, status, product_id, limit, offset)


@router.post(
    "/suppliers",
    status_code=201,
    response_model=SupplierOut,
    tags=["Suppliers"],
    dependencies=[Depends(manager)],
)
def create_supplier(data: SupplierIn, db: DB):
    return orders.save_supplier(db, data)


@router.get(
    "/suppliers/{supplier_id}",
    response_model=SupplierOut,
    tags=["Suppliers"],
    dependencies=[Depends(staff)],
)
def supplier(supplier_id: UUID, db: DB):
    return repository.get(db, Supplier, supplier_id)


@router.patch(
    "/suppliers/{supplier_id}",
    response_model=SupplierOut,
    tags=["Suppliers"],
    dependencies=[Depends(manager)],
)
def update_supplier(supplier_id: UUID, data: SupplierPatch, db: DB):
    return orders.save_supplier(db, data, supplier_id)


@router.get(
    "/suppliers/{supplier_id}/statement",
    response_model=Statement,
    tags=["Invoices"],
    dependencies=[Depends(manager)],
)
def statement(supplier_id: UUID, db: DB):
    return billing.statement(db, supplier_id)


@router.get(
    "/purchase-orders",
    response_model=list[OrderOut],
    tags=["Purchase orders"],
    dependencies=[Depends(staff)],
)
def purchase_orders(
    db: DB,
    supplier_id: UUID | None = None,
    status: OrderStatus | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
):
    return repository.list_orders(db, supplier_id, status, limit, offset)


@router.post("/purchase-orders", response_model=OrderOut, status_code=201, tags=["Purchase orders"])
def create_order(data: OrderIn, db: DB, user: Manager):
    return orders.save_order(db, data, user)


@router.put("/purchase-orders/{po_id}", response_model=OrderOut, tags=["Purchase orders"])
def replace_draft(po_id: UUID, data: OrderIn, db: DB, user: Manager):
    return orders.save_order(db, data, user, po_id)


@router.get(
    "/purchase-orders/{po_id}",
    response_model=OrderOut,
    tags=["Purchase orders"],
    dependencies=[Depends(staff)],
)
def purchase_order(po_id: UUID, db: DB):
    return repository.get(db, PurchaseOrder, po_id)


@router.post("/purchase-orders/{po_id}/submit", response_model=OrderOut, tags=["Purchase orders"])
def submit_order(po_id: UUID, db: DB, user: Manager):
    return orders.transition(db, po_id, "submit", user)


@router.post("/purchase-orders/{po_id}/approve", response_model=OrderOut, tags=["Purchase orders"])
def approve_order(po_id: UUID, db: DB, user: Manager):
    return orders.transition(db, po_id, "approve", user)


@router.post("/purchase-orders/{po_id}/reject", response_model=OrderOut, tags=["Purchase orders"])
def reject_order(po_id: UUID, db: DB, user: Manager):
    return orders.transition(db, po_id, "reject", user)


@router.post("/purchase-orders/{po_id}/cancel", response_model=OrderOut, tags=["Purchase orders"])
def cancel_order(po_id: UUID, db: DB, user: Manager):
    return orders.transition(db, po_id, "cancel", user)


@router.get(
    "/purchase-orders/{po_id}/receipts",
    response_model=list[ReceiptOut],
    tags=["Receipts"],
    dependencies=[Depends(staff)],
)
def order_receipts(po_id: UUID, db: DB):
    return repository.list_receipts(db, po_id)


@router.post(
    "/purchase-orders/{po_id}/receipts",
    response_model=ReceiptOut,
    status_code=201,
    tags=["Receipts"],
)
def record_receipt(po_id: UUID, data: ReceiptIn, db: DB, user: Staff, key: Key, request: Request):
    return receipts.receive(
        db, po_id, data, user, key, request.app.state.upstreams, request.state.request_id
    )


@router.get(
    "/invoices", response_model=list[InvoiceOut], tags=["Invoices"], dependencies=[Depends(manager)]
)
def invoices(
    db: DB,
    supplier_id: UUID | None = None,
    status: InvoiceStatus | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
):
    return repository.list_invoices(db, supplier_id, status, limit, offset)


@router.post(
    "/invoices",
    response_model=InvoiceOut,
    status_code=201,
    tags=["Invoices"],
    dependencies=[Depends(manager)],
)
def record_invoice(data: InvoiceIn, db: DB):
    return billing.create_invoice(db, data)


@router.get(
    "/invoices/{invoice_id}",
    response_model=InvoiceOut,
    tags=["Invoices"],
    dependencies=[Depends(manager)],
)
def invoice(invoice_id: UUID, db: DB):
    return repository.get(db, Invoice, invoice_id)


@router.post(
    "/invoices/{invoice_id}/pay",
    response_model=PaymentOut,
    tags=["Invoices"],
    responses={202: {"model": PaymentOut, "description": "Awaiting settlement"}},
)
def pay_invoice(
    invoice_id: UUID,
    db: DB,
    user: Manager,
    key: Key,
    request: Request,
    response: Response,
    data: PaymentIn | None = None,
):
    payment = billing.pay(
        db,
        invoice_id,
        data or PaymentIn(),
        user,
        key,
        request.app.state.upstreams,
        request.state.request_id,
    )
    if payment.status == PaymentStatus.PENDING:
        response.status_code = 202
    return payment
