from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, model_validator

MONEY = {"ge": 0, "max_digits": 12, "decimal_places": 2}


class ProductCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sku: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=200)
    category_id: int | None = None
    unit: str = Field(default="each", min_length=1, max_length=20)
    cost_price: Decimal = Field(default=Decimal("0"), **MONEY)
    sell_price: Decimal = Field(default=Decimal("0"), **MONEY)
    tax_code: str | None = Field(default=None, max_length=20)
    reorder_level: int = Field(default=0, ge=0)


class ProductUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=200)
    category_id: int | None = None
    unit: str | None = Field(default=None, min_length=1, max_length=20)
    cost_price: Decimal | None = Field(default=None, **MONEY)
    sell_price: Decimal | None = Field(default=None, **MONEY)
    tax_code: str | None = Field(default=None, max_length=20)
    reorder_level: int | None = Field(default=None, ge=0)
    active: bool | None = None

    @model_validator(mode="after")
    def required_fields_not_null(self):
        required = ("name", "unit", "cost_price", "sell_price", "reorder_level", "active")
        for field in required:
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class ProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    sku: str
    name: str
    category_id: int | None
    unit: str
    cost_price: Decimal
    sell_price: Decimal
    tax_code: str | None
    reorder_level: int
    active: bool
    created_at: datetime
    updated_at: datetime
