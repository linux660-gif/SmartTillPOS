import uuid

PRODUCT_PREFIX = "PRD-"


def new_product_id() -> str:
    return f"{PRODUCT_PREFIX}{uuid.uuid4()}"


def is_valid_product_id(value: str) -> bool:
    if not value.startswith(PRODUCT_PREFIX):
        return False
    try:
        uuid.UUID(value[len(PRODUCT_PREFIX):])
    except ValueError:
        return False
    return True
