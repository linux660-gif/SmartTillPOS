import json
import logging
from datetime import UTC
from typing import Literal
from uuid import UUID

import pika
from pydantic import BaseModel, ValidationError
from sqlalchemy import Engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .billing import apply_result
from .clients import PayoutResult
from .config import setting
from .database import database_url, make_engine
from .errors import ConflictError
from .models import Outbox, PaymentStatus, now
from .schemas import Money

log = logging.getLogger(__name__)
SETTLEMENTS = {"payment.captured": PaymentStatus.CAPTURED, "payment.failed": PaymentStatus.FAILED}


class PaymentEvent(BaseModel):
    event_id: UUID
    version: Literal[1]
    payload: dict


class Settlement(BaseModel):
    direction: Literal["OUT"]
    supplier_payment_id: UUID
    payment_id: str
    amount: Money


def process_payment(engine: Engine, routing_key: str, body: bytes) -> None:
    event = PaymentEvent.model_validate_json(body)
    if event.payload.get("direction") != "OUT":
        return
    data = Settlement.model_validate(event.payload)
    result = PayoutResult(payment_id=data.payment_id, status=SETTLEMENTS[routing_key])
    with Session(engine) as db:
        apply_result(db, data.supplier_payment_id, result, data.amount)


def publish_batch(engine: Engine, channel, exchange: str) -> None:
    with Session(engine) as db:
        rows = db.scalars(
            select(Outbox)
            .where(Outbox.published_at.is_(None))
            .order_by(Outbox.created_at)
            .limit(50)
            .with_for_update(skip_locked=True)
        )
        for row in rows:
            event = {
                "event_id": str(row.id),
                "event_type": row.event_type,
                "version": 1,
                "occurred_at": row.created_at.replace(tzinfo=UTC).isoformat(),
                "correlation_id": row.correlation_id,
                "payload": row.payload,
            }
            channel.basic_publish(
                exchange=exchange,
                routing_key=row.event_type,
                mandatory=True,
                body=json.dumps(event).encode(),
                properties=pika.BasicProperties(
                    content_type="application/json",
                    delivery_mode=2,
                    message_id=str(row.id),
                ),
            )
            row.published_at = now()
        db.commit()


def main():
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("pika").setLevel(logging.WARNING)
    exchange = setting("RABBITMQ_EXCHANGE")
    try:
        parameters = pika.URLParameters(setting("RABBITMQ_URL"))
    except (TypeError, ValueError):
        raise RuntimeError("Invalid RABBITMQ_URL") from None
    engine = make_engine(database_url())
    queue = "suppliers.payments"
    connection = pika.BlockingConnection(parameters)
    try:
        channel = connection.channel()
        channel.exchange_declare(exchange=exchange, exchange_type="topic", durable=True)
        channel.queue_declare(queue=queue, durable=True)
        for key in SETTLEMENTS:
            channel.queue_bind(queue=queue, exchange=exchange, routing_key=key)
        channel.confirm_delivery()
        channel.basic_qos(prefetch_count=1)

        def consume(ch, method, _properties, body):
            try:
                process_payment(engine, method.routing_key, body)
            except (ValidationError, ConflictError, IntegrityError):
                log.exception("Invalid supplier settlement, rejecting message")
                ch.basic_reject(method.delivery_tag, requeue=False)
            else:
                ch.basic_ack(method.delivery_tag)

        channel.basic_consume(queue=queue, on_message_callback=consume)
        while True:
            connection.process_data_events(time_limit=1)
            try:
                publish_batch(engine, channel, exchange)
            except (pika.exceptions.UnroutableError, pika.exceptions.NackError):
                log.warning("Receipt publication unconfirmed. Retrying from outbox.")
    finally:
        if connection.is_open:
            connection.close()
        engine.dispose()


if __name__ == "__main__":
    main()
