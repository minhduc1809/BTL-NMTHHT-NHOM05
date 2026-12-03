"""Finance consumer worker (G3-08/G3-09/G3-10) — run with `python -m app.consumer`."""

import asyncio
import json
import os

import aio_pika
from aio_pika import IncomingMessage

from shared.logger import get_logger, utc_now
from shared.schemas import TuitionMessagePayload

from .db import close_pool, create_pool, get_pool
from .processing import persist_invoice
from .runtime_config import get_runtime_config
from .settings import RABBITMQ_URL

logger = get_logger("finance-consumer")

QUEUE_NAME = "tuition.queue"
EXCHANGE_NAME = "tuition.exchange"
RETRY_ROUTING_KEY = "tuition.retry"
RETRY_HEADER = "x-retry-count"
MAX_RETRIES = 3


def _retry_count(message: IncomingMessage) -> int:
    value = (message.headers or {}).get(RETRY_HEADER, 0)
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return 0


async def _publish_to_retry(
    channel: aio_pika.Channel, message: IncomingMessage, retry_count: int
) -> None:
    """Republish the message to tuition.retry (TTL 3s) for a delayed retry."""
    exchange = await channel.get_exchange(EXCHANGE_NAME)
    await exchange.publish(
        aio_pika.Message(
            body=message.body,
            headers={**(message.headers or {}), RETRY_HEADER: retry_count + 1},
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            content_type=message.content_type or "application/json",
            message_id=message.message_id,
            correlation_id=message.correlation_id,
        ),
        routing_key=RETRY_ROUTING_KEY,
    )


async def handle_message(message: IncomingMessage, channel: aio_pika.Channel) -> str:
    """Return one of: 'ack', 'retry' (already republished), 'dlq'."""
    try:
        payload = TuitionMessagePayload(**json.loads(message.body))
    except (json.JSONDecodeError, ValueError, TypeError) as exc:
        logger.warning(
            "malformed message body",
            extra={"event": "VALIDATION_REJECTED", "error": str(exc)},
        )
        return "dlq"

    request_id = str(payload.request_id)
    received_at = utc_now()
    logger.info(
        "message received",
        extra={
            "event": "TUITION_RECEIVED",
            "request_id": request_id,
            "redelivered": message.redelivered,
            "retry_count": _retry_count(message),
        },
    )

    # Poison payload -> straight to DLQ (no retry), CHK-05 / CHK-11
    if payload.amount <= 0 or payload.credits <= 0 or not payload.student_id.strip():
        logger.warning(
            "invalid tuition payload",
            extra={"event": "VALIDATION_REJECTED", "request_id": request_id},
        )
        return "dlq"

    pool = get_pool()
    config = await get_runtime_config(pool)

    # Transient DB error -> Retry Queue (max 3) then DLQ, CHK-11
    if config.simulate_transient_db_error:
        retries = _retry_count(message)
        if retries < MAX_RETRIES:
            await _publish_to_retry(channel, message, retries)
            logger.warning(
                "transient error, scheduling retry",
                extra={
                    "event": "TRANSIENT_ERROR_RETRY",
                    "request_id": request_id,
                    "retry_count": retries,
                },
            )
            return "retry"
        logger.error(
            "transient error, max retries exceeded",
            extra={
                "event": "TRANSIENT_ERROR_RETRY",
                "request_id": request_id,
                "retry_count": retries,
            },
        )
        return "dlq"

    # Crash-before-ACK simulation (CHK-07): crash only on the first delivery
    crash_after_commit = config.simulate_crash_before_ack and not message.redelivered
    action_result = "CRASH_BEFORE_ACK" if crash_after_commit else "PROCESSED"

    if config.artificial_delay_ms > 0:
        await asyncio.sleep(config.artificial_delay_ms / 1000)

    processed_at = utc_now()

    async with pool.acquire() as conn:
        async with conn.transaction():
            result = await persist_invoice(
                conn,
                payload,
                idempotency_enabled=config.idempotency_enabled,
                received_at=received_at,
                processed_at=processed_at,
                channel="ASYNC",
                redelivered=message.redelivered,
                retry_attempt=_retry_count(message),
                action_result=action_result,
            )

    if crash_after_commit:
        logger.info(
            "crash before ACK triggered",
            extra={
                "event": "CRASH_BEFORE_ACK_TRIGGERED",
                "request_id": request_id,
                "invoice_id": result.invoice_id,
            },
        )
        # Terminate before ACK: RabbitMQ redelivers with redelivered=True (G4-08/G4-09)
        os._exit(1)

    logger.info(
        "message processed",
        extra={
            "event": "TUITION_PROCESSED",
            "request_id": request_id,
            "invoice_id": result.invoice_id,
            "mode": "ASYNC",
            "redelivered": message.redelivered,
        },
    )
    return "ack"


async def consume() -> None:
    await create_pool()
    try:
        connection = await aio_pika.connect_robust(RABBITMQ_URL)

        async with connection:
            channel = await connection.channel()
            await channel.set_qos(prefetch_count=1)
            queue = await channel.declare_queue(QUEUE_NAME, passive=True)
            logger.info("consuming from tuition.queue", extra={"event": "CONSUMER_READY"})

            async with queue.iterator() as iterator:
                async for message in iterator:
                    try:
                        action = await handle_message(message, channel)
                    except Exception:
                        logger.exception(
                            "unexpected processing failure",
                            extra={"event": "TRANSIENT_ERROR_RETRY"},
                        )
                        await message.nack(requeue=True)
                        continue

                    if action == "ack":
                        await message.ack()  # ACK only after successful DB commit
                    elif action == "retry":
                        await message.ack()  # original already republished to retry queue
                    else:  # "dlq"
                        await message.nack(requeue=False)  # route to tuition.dlq via DLX
    finally:
        await close_pool()


def main() -> None:
    asyncio.run(consume())


if __name__ == "__main__":
    main()
