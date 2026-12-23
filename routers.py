# app/schemas.py
from pydantic import BaseModel
from typing import List, Optional
from datetime import datetime

# #--- Product ---
class ProductCreate(BaseModel):
    name: str
    barcode: Optional[str] = None
    category: Optional[str] = None
    buying_price: float = 0
    selling_price: float
    stock: int = 0
    low_stock_alert: int = 5

class ProductUpdate(BaseModel):
    name: Optional[str] = None
    barcode: Optional[str] = None
    category: Optional[str] = None
    buying_price: Optional[float] = None
    selling_price: Optional[float] = None
    stock: Optional[int] = None
    low_stock_alert: Optional[int] = None

class ProductOut(ProductCreate):
    id: int
    created_at: Optional[datetime] = None
    class Config:
        from_attributes = True

# --- Customer ---
class CustomerCreate(BaseModel):
    name: str
    phone: Optional[str] = None
    email: Optional[str] = None

class CustomerOut(CustomerCreate):
    id: int
    created_at: Optional[datetime] = None
    class Config:
        from_attributes = True

# --- Sale ---
class SaleItemCreate(BaseModel):
    product_id: int
    quantity: int

class SaleItemOut(BaseModel):
    id: int
    product_id: int
    quantity: int
    price: float
    subtotal: float
    class Config:
        from_attributes = True

class SaleCreate(BaseModel):
    items: List[SaleItemCreate]
    payment_method: str = "cash"
    amount_paid: Optional[float] = None
    discount: float = 0
    customer_id: Optional[int] = None

class SaleOut(BaseModel):
    id: int
    cashier_id: int
    customer_id: Optional[int] = None
    total: float
    discount: float
    final_total: float
    payment_method: str
    amount_paid: Optional[float] = None
    change_given: float
    is_refunded: bool
    created_at: Optional[datetime] = None
    items: List[SaleItemOut] = []
    class Config:
        from_attributes = True
