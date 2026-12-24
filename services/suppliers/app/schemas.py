from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Annotated, Self
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, model_validator

from .models import InvoiceStatus, OrderStatus, PaymentStatus, ReceiptStatus, SupplierStatus

Name = Annotated[str, Field(min_length=1, max_length=160)]
ShortText = Annotated[str, Field(min_length=1, max_length=64)]
Days = Annotated[int, Field(strict=True, ge=0, le=36500)]
Quantity = Annotated[int, Field(strict=True, ge=0, le=2_147_483_647)]
Money = Annotated[
    Decimal,
    Field(gt=0, max_digits=14, decimal_places=2),
    AfterValidator(lambda value: value.quantize(Decimal("0.01"))),
]
# SQLite returns timestamps without a timezone. The service writes UTC exclusively.
Timestamp = Annotated[datetime, AfterValidator(lambda t: t if t.tzinfo else t.replace(tzinfo=UTC))]


class Schema(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid", str_strip_whitespace=True)


class ContactIn(Schema):
    name: Name
    phone: ShortText | None = None
    email: EmailStr | None = None
    role: ShortText | None = None


class ContactOut(ContactIn):
    id: UUID


class Product(Schema):
    product_id: UUID
    supplier_sku: ShortText | None = None
    unit_cost: Money
    lead_time_days: Days = 0


def require_unique(ids: list[UUID]) -> None:
    if len(set(ids)) != len(ids):
        raise ValueError("Each item may only appear once.")


class SupplierFields(Schema):
    tax_pin: ShortText | None = None
    email: EmailStr | None = None
    phone: ShortText | None = None
    address: Annotated[str, Field(max_length=500)] | None = None
    contacts: list[ContactIn] = Field(default_factory=list)
    products: list[Product] = Field(default_factory=list)

    @model_validator(mode="after")
    def unique_products(self) -> Self:
        require_unique([p.product_id for p in self.products])
        return self


class SupplierIn(SupplierFields):
    name: Name
    payment_terms_days: Days = 0
    status: SupplierStatus = SupplierStatus.ACTIVE


class SupplierPatch(SupplierFields):
    name: Name | None = None
    payment_terms_days: Days | None = None
    status: SupplierStatus | None = None

    @model_validator(mode="after")
    def check_changes(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("Provide at least one supplier field.")
        for key in self.model_fields_set & {"name", "status", "payment_terms_days"}:
            if getattr(self, key) is None:
                raise ValueError(f"{key} cannot be null.")
        return self


class SupplierOut(SupplierIn):
    id: UUID
    created_at: Timestamp
    contacts: list[ContactOut]


class OrderItemIn(Schema):
    product_id: UUID
    qty_ordered: Annotated[Quantity, Field(gt=0)]
    unit_cost: Money


class OrderItemOut(OrderItemIn):
    id: UUID
    qty_received: int


class OrderIn(Schema):
    supplier_id: UUID
    expected_date: date | None = None
    items: list[OrderItemIn] = Field(min_length=1)

    @model_validator(mode="after")
    def check_items(self) -> Self:
        require_unique([item.product_id for item in self.items])
        if self.calculate_total() > Decimal("999999999999.99"):
            raise ValueError("Order total exceeds the supported amount.")
        return self

    def calculate_total(self) -> Decimal:
        return sum((line.qty_ordered * line.unit_cost for line in self.items), Decimal(0))


class OrderOut(OrderIn):
    id: UUID
    po_no: str
    status: OrderStatus
    order_date: date
    created_by: UUID
    approved_by: UUID | None
    items: list[OrderItemOut]
    total: Decimal


class ReceiptItemIn(Schema):
    po_item_id: UUID
    qty_received: Quantity
    qty_rejected: Quantity = 0


class ReceiptIn(Schema):
    location_id: UUID | None = None
    note: Annotated[str, Field(max_length=1000)] | None = None
    items: list[ReceiptItemIn] = Field(min_length=1)

    @model_validator(mode="after")
    def check_items(self) -> Self:
        require_unique([item.po_item_id for item in self.items])
        if any(item.qty_received + item.qty_rejected == 0 for item in self.items):
            raise ValueError("Each line must record accepted or rejected units.")
        return self


class ReceiptOut(ReceiptIn):
    id: UUID
    po_id: UUID
    status: ReceiptStatus
    received_at: Timestamp
    received_by: UUID


class InvoiceIn(Schema):
    po_id: UUID
    supplier_id: UUID | None = None
    invoice_no: ShortText
    amount: Money
    due_date: date | None = None


class PaymentIn(Schema):
    amount: Money | None = None


class PaymentOut(Schema):
    id: UUID
    payment_id: str | None
    invoice_id: UUID
    requested_by: UUID
    amount: Decimal
    status: PaymentStatus
    paid_at: Timestamp | None


class InvoiceOut(InvoiceIn):
    id: UUID
    supplier_id: UUID
    due_date: date
    status: InvoiceStatus
    amount_paid: Decimal
    balance: Decimal
    payments: list[PaymentOut]


class Statement(Schema):
    supplier_id: UUID
    total_invoiced: Decimal
    total_paid: Decimal
    balance: Decimal
    invoices: list[InvoiceOut]
