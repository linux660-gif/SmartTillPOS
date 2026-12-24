from datetime import timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from .clients import PayoutResult, UpstreamRejectedError, Upstreams
from .database import write
from .errors import ConflictError
from .models import (
    Invoice,
    InvoiceStatus,
    OrderStatus,
    Payment,
    PaymentStatus,
    PurchaseOrder,
    Supplier,
    now,
)
from .orders import close_if_settled
from .repository import get, list_invoices, previous_request
from .schemas import InvoiceIn, PaymentIn, Statement


def create_invoice(db: Session, data: InvoiceIn) -> Invoice:
    with write(db):
        order = get(db, PurchaseOrder, data.po_id, lock=True)
        if order.status not in (
            OrderStatus.APPROVED,
            OrderStatus.PARTIALLY_RECEIVED,
            OrderStatus.RECEIVED,
        ):
            raise ConflictError(
                "An invoice requires an approved, partially received or received order."
            )
        if data.supplier_id and data.supplier_id != order.supplier_id:
            raise ConflictError("The supplier does not match the purchase order.")
        supplier = get(db, Supplier, order.supplier_id)
        invoice = Invoice(
            supplier_id=order.supplier_id,
            po_id=order.id,
            invoice_no=data.invoice_no,
            amount=data.amount,
            due_date=data.due_date or now().date() + timedelta(days=supplier.payment_terms_days),
        )
        db.add(invoice)
    return invoice


def statement(db: Session, supplier_id: UUID) -> Statement:
    get(db, Supplier, supplier_id)
    invoices = list_invoices(db, supplier_id)
    total = sum((i.amount for i in invoices), Decimal("0.00"))
    paid = sum((i.amount_paid for i in invoices), Decimal("0.00"))
    return Statement(
        supplier_id=supplier_id,
        invoices=invoices,
        total_invoiced=total,
        total_paid=paid,
        balance=total - paid,
    )


def prepare_payment(
    db: Session,
    invoice: Invoice,
    data: PaymentIn,
    actor: UUID,
    key: str,
) -> Payment:
    body = {"invoice_id": str(invoice.id), "actor": str(actor), **data.model_dump(mode="json")}
    previous = previous_request(db, Payment, key, body)
    if previous:
        return previous

    if any(p.status == PaymentStatus.PENDING for p in invoice.payments):
        raise ConflictError("A payment is pending. Retry it with its original Idempotency-Key.")
    amount = data.amount or invoice.balance
    if amount <= 0 or amount > invoice.balance:
        raise ConflictError("Payment exceeds the outstanding balance.")
    payment = Payment(
        invoice_id=invoice.id,
        amount=amount,
        requested_by=actor,
        idempotency_key=key,
        request_body=body,
    )
    db.add(payment)
    db.flush()
    return payment


def apply_result(
    db: Session,
    payout_id: UUID,
    result: PayoutResult | None,
    expected_amount: Decimal | None = None,
) -> Payment:
    """Reconcile either a synchronous reply or a Payment service event under the same locks."""
    with write(db):
        parent = db.execute(
            select(Invoice.po_id, Invoice.id).join(Payment).where(Payment.id == payout_id)
        ).one_or_none()
        if parent is None:
            raise ConflictError("Unknown supplier payment.")
        po_id, invoice_id = parent
        order = get(db, PurchaseOrder, po_id, lock=True)
        invoice = get(db, Invoice, invoice_id, lock=True)
        payment = get(db, Payment, payout_id)
        if expected_amount is not None and payment.amount != expected_amount:
            raise ConflictError("Payment amount does not match the request.")
        if result and payment.payment_id and payment.payment_id != result.payment_id:
            raise ConflictError("Payment ID does not match the request.")
        if payment.status != PaymentStatus.PENDING:
            return payment
        if result:
            payment.payment_id = result.payment_id
        payment.status = result.status if result else PaymentStatus.FAILED
        if payment.status == PaymentStatus.CAPTURED:
            payment.paid_at = now()
            invoice.status = InvoiceStatus.PAID if not invoice.balance else InvoiceStatus.PART_PAID
            close_if_settled(db, order)
    return payment


def pay(
    db: Session,
    invoice_id: UUID,
    data: PaymentIn,
    actor: UUID,
    key: str,
    upstreams: Upstreams,
    request_id: str,
) -> Payment:
    with write(db):
        invoice = get(db, Invoice, invoice_id, lock=True)
        payment = prepare_payment(db, invoice, data, actor, key)
        if payment.status == PaymentStatus.FAILED:
            raise UpstreamRejectedError("Payment")
        if payment.status == PaymentStatus.CAPTURED:
            return payment
        payload = {
            "direction": "OUT",
            "supplier_payment_id": str(payment.id),
            "supplier_id": str(invoice.supplier_id),
            "invoice_id": str(invoice.id),
            "amount": format(payment.amount, ".2f"),
            "requested_by": str(actor),
        }

    try:
        result = upstreams.pay(payload, payment.id, request_id)
    except UpstreamRejectedError:
        apply_result(db, payment.id, None)
        raise
    payment = apply_result(db, payment.id, result)
    if payment.status == PaymentStatus.FAILED:
        raise UpstreamRejectedError("Payment")
    return payment
