from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import ClassVar
from uuid import UUID, uuid4

from sqlalchemy import JSON, CheckConstraint, DateTime, Enum, ForeignKey, Numeric, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def now() -> datetime:
    return datetime.now(UTC)


class SupplierStatus(StrEnum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"


class OrderStatus(StrEnum):
    DRAFT = "DRAFT"
    SUBMITTED = "SUBMITTED"
    APPROVED = "APPROVED"
    PARTIALLY_RECEIVED = "PARTIALLY_RECEIVED"
    RECEIVED = "RECEIVED"
    CLOSED = "CLOSED"
    CANCELLED = "CANCELLED"


class InvoiceStatus(StrEnum):
    UNPAID = "UNPAID"
    PART_PAID = "PART_PAID"
    PAID = "PAID"


class ReceiptStatus(StrEnum):
    PENDING = "PENDING"
    POSTED = "POSTED"
    FAILED = "FAILED"


class PaymentStatus(StrEnum):
    PENDING = "PENDING"
    CAPTURED = "CAPTURED"
    FAILED = "FAILED"


class Base(DeclarativeBase):
    type_annotation_map: ClassVar[dict] = {
        Decimal: Numeric(14, 2),
        datetime: DateTime(timezone=True),
        StrEnum: Enum(StrEnum, native_enum=False, create_constraint=True),
    }


class Entity(Base):
    __abstract__ = True
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)


class Supplier(Entity):
    __tablename__ = "suppliers"

    name: Mapped[str] = mapped_column(index=True)
    tax_pin: Mapped[str | None]
    email: Mapped[str | None]
    phone: Mapped[str | None]
    address: Mapped[str | None]
    payment_terms_days: Mapped[int] = mapped_column(default=0)
    status: Mapped[SupplierStatus] = mapped_column(default=SupplierStatus.ACTIVE)
    created_at: Mapped[datetime] = mapped_column(default=now)
    contacts: Mapped[list[Contact]] = relationship(cascade="all, delete-orphan", lazy="selectin")
    products: Mapped[list[SupplierProduct]] = relationship(
        cascade="all, delete-orphan", lazy="selectin"
    )


class Contact(Entity):
    __tablename__ = "supplier_contacts"

    supplier_id: Mapped[UUID] = mapped_column(ForeignKey("suppliers.id"), index=True)
    name: Mapped[str]
    phone: Mapped[str | None]
    email: Mapped[str | None]
    role: Mapped[str | None]


class SupplierProduct(Base):
    __tablename__ = "supplier_products"

    supplier_id: Mapped[UUID] = mapped_column(ForeignKey("suppliers.id"), primary_key=True)
    product_id: Mapped[UUID] = mapped_column(primary_key=True, index=True)
    supplier_sku: Mapped[str | None]
    unit_cost: Mapped[Decimal]
    lead_time_days: Mapped[int]


class PurchaseOrder(Entity):
    __tablename__ = "purchase_orders"

    po_no: Mapped[str] = mapped_column(
        unique=True, default=lambda: f"PO-{uuid4().hex[:16].upper()}"
    )
    supplier_id: Mapped[UUID] = mapped_column(ForeignKey("suppliers.id"), index=True)
    status: Mapped[OrderStatus] = mapped_column(default=OrderStatus.DRAFT)
    order_date: Mapped[date] = mapped_column(default=lambda: now().date())
    expected_date: Mapped[date | None]
    total: Mapped[Decimal]
    created_by: Mapped[UUID]
    approved_by: Mapped[UUID | None]
    items: Mapped[list[OrderItem]] = relationship(cascade="all, delete-orphan", lazy="selectin")


class OrderItem(Entity):
    __tablename__ = "po_items"
    __table_args__ = (
        UniqueConstraint("po_id", "product_id"),
        CheckConstraint("qty_ordered > 0 AND qty_received BETWEEN 0 AND qty_ordered"),
    )

    po_id: Mapped[UUID] = mapped_column(ForeignKey("purchase_orders.id"))
    product_id: Mapped[UUID]
    qty_ordered: Mapped[int]
    qty_received: Mapped[int] = mapped_column(default=0)
    unit_cost: Mapped[Decimal]


class RequestRecord(Entity):
    __abstract__ = True
    idempotency_key: Mapped[str] = mapped_column(unique=True)
    request_body: Mapped[dict] = mapped_column(JSON)


class GoodsReceipt(RequestRecord):
    __tablename__ = "goods_receipts"

    po_id: Mapped[UUID] = mapped_column(ForeignKey("purchase_orders.id"), index=True)
    received_by: Mapped[UUID]
    received_at: Mapped[datetime] = mapped_column(default=now)
    location_id: Mapped[UUID | None]
    note: Mapped[str | None]
    status: Mapped[ReceiptStatus] = mapped_column(default=ReceiptStatus.PENDING)
    items: Mapped[list[ReceiptItem]] = relationship(cascade="all, delete-orphan", lazy="selectin")


class ReceiptItem(Entity):
    __tablename__ = "grn_items"

    grn_id: Mapped[UUID] = mapped_column(ForeignKey("goods_receipts.id"), index=True)
    po_item_id: Mapped[UUID] = mapped_column(ForeignKey("po_items.id"))
    qty_received: Mapped[int]
    qty_rejected: Mapped[int]


class Invoice(Entity):
    __tablename__ = "supplier_invoices"
    __table_args__ = (UniqueConstraint("supplier_id", "invoice_no"), CheckConstraint("amount > 0"))

    supplier_id: Mapped[UUID] = mapped_column(ForeignKey("suppliers.id"))
    po_id: Mapped[UUID] = mapped_column(ForeignKey("purchase_orders.id"), index=True)
    invoice_no: Mapped[str]
    amount: Mapped[Decimal]
    due_date: Mapped[date]
    status: Mapped[InvoiceStatus] = mapped_column(default=InvoiceStatus.UNPAID)
    payments: Mapped[list[Payment]] = relationship(lazy="selectin")

    @property
    def amount_paid(self) -> Decimal:
        return sum(
            (p.amount for p in self.payments if p.status == PaymentStatus.CAPTURED),
            Decimal("0.00"),
        )

    @property
    def balance(self) -> Decimal:
        return self.amount - self.amount_paid


class Payment(RequestRecord):
    __tablename__ = "supplier_payments"
    __table_args__ = (CheckConstraint("amount > 0"),)

    invoice_id: Mapped[UUID] = mapped_column(ForeignKey("supplier_invoices.id"), index=True)
    payment_id: Mapped[str | None] = mapped_column(unique=True)
    requested_by: Mapped[UUID]
    amount: Mapped[Decimal]
    status: Mapped[PaymentStatus] = mapped_column(default=PaymentStatus.PENDING)
    paid_at: Mapped[datetime | None]


class Outbox(Entity):
    __tablename__ = "outbox"

    aggregate_id: Mapped[UUID]
    event_type: Mapped[str]
    payload: Mapped[dict] = mapped_column(JSON)
    correlation_id: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(default=now)
    published_at: Mapped[datetime | None] = mapped_column(index=True)
