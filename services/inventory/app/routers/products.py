from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import cache, models, schemas
from app.database import get_db
from app.id_service import is_valid_product_id

router = APIRouter(prefix="/products", tags=["products"])


def get_or_404(db: Session, product_id: str) -> models.Product:
    if not is_valid_product_id(product_id):
        raise HTTPException(status_code=422, detail="Invalid product id")
    product = db.get(models.Product, product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return product


@router.post("", response_model=schemas.ProductOut, status_code=201)
def create_product(data: schemas.ProductCreate, db: Session = Depends(get_db)):
    product = models.Product(**data.model_dump())
    db.add(product)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="SKU already exists")
    db.refresh(product)
    return product


@router.get("", response_model=list[schemas.ProductOut])
def list_products(
    include_inactive: bool = False,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    stmt = select(models.Product)
    if not include_inactive:
        stmt = stmt.where(models.Product.active.is_(True))
    stmt = stmt.order_by(models.Product.created_at, models.Product.id)
    return db.scalars(stmt.limit(limit).offset(offset)).all()


@router.get("/{product_id}", response_model=schemas.ProductOut)
def get_product(product_id: str, db: Session = Depends(get_db)):
    if not is_valid_product_id(product_id):
        raise HTTPException(status_code=422, detail="Invalid product id")
    cached = cache.get_product(product_id)
    if cached is not None:
        return cached
    product = get_or_404(db, product_id)
    result = schemas.ProductOut.model_validate(product)
    cache.set_product(result)
    return result


@router.patch("/{product_id}", response_model=schemas.ProductOut)
def update_product(
    product_id: str, data: schemas.ProductUpdate, db: Session = Depends(get_db)
):
    product = get_or_404(db, product_id)
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(product, field, value)
    db.commit()
    db.refresh(product)
    cache.delete_product(product_id)
    return product


@router.delete("/{product_id}", status_code=204)
def delete_product(product_id: str, db: Session = Depends(get_db)):
    product = get_or_404(db, product_id)
    product.active = False
    db.commit()
    cache.delete_product(product_id)
