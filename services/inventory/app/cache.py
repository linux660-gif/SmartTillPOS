import redis

from app import schemas

REDIS_URL = "redis://localhost:6379/0"
TTL_SECONDS = 60

client = redis.Redis.from_url(
    REDIS_URL,
    decode_responses=True,
    socket_connect_timeout=0.5,
    socket_timeout=0.5,
)


def _key(product_id: str) -> str:
    return f"product:{product_id}"


def get_product(product_id: str) -> schemas.ProductOut | None:
    try:
        raw = client.get(_key(product_id))
    except redis.RedisError:
        return None
    if raw is None:
        return None
    return schemas.ProductOut.model_validate_json(raw)


def set_product(product: schemas.ProductOut) -> None:
    try:
        client.set(_key(product.id), product.model_dump_json(), ex=TTL_SECONDS)
    except redis.RedisError:
        pass


def delete_product(product_id: str) -> None:
    try:
        client.delete(_key(product_id))
    except redis.RedisError:
        pass
