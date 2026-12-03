"""Finance consumer worker (G3-08) — run with `python -m app.consumer`."""

import asyncio
import json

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


class PoisonMessageError(Exception):
    """Message fails validation and must be routed to the dead-letter queue."""


async def handle_message(message: IncomingMessage) -> None:
    try:
        body = json.loads(message.body)
        payload = TuitionMessagePayload(**body)
    except (json.JSONDecodeError, ValueError, TypeError) as exc:
        raise PoisonMessageError(f"malformed message body: {exc}") from exc

    received_at = utc_now()
    logger.info(
        "message received",
        extra={
            "event": "TUITION_RECEIVED",
            "request_id": str(payload.request_id),
            "redelivered": message.redelivered,
        },
    )

    if payload.amount <= 0 or payload.credits <= 0 or not payload.student_id.strip():
        raise PoisonMessageError("invalid tuition payload")

    pool = get_pool()
    config = await get_runtime_config(pool)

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
            )

    logger.info(
        "message processed",
        extra={
            "event": "TUITION_PROCESSED",
            "request_id": str(payload.request_id),
            "invoice_id": result.invoice_id,
            "mode": "ASYNC",
            "redelivered": message.redelivered,
        },
    )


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
                        await handle_message(message)
                        await message.ack()  # ACK only after successful DB commit
                    except PoisonMessageError as exc:
                        logger.warning(
                            "poison message rejected to DLQ",
                            extra={"event": "VALIDATION_REJECTED", "error": str(exc)},
                        )
                        await message.nack(requeue=False)
                    except Exception:
                        logger.exception(
                            "message processing failed",
                            extra={"event": "TRANSIENT_ERROR_RETRY"},
                        )
                        # TODO(G3-09): republish to tuition.retry with x-retry-count
                        # instead of requeueing immediately (avoids hot redelivery loop).
                        await message.nack(requeue=True)
    finally:
        await close_pool()


def main() -> None:
    asyncio.run(consume())


if __name__ == "__main__":
    main()
