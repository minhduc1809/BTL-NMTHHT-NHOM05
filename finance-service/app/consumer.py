"""Finance consumer worker (G3-08/G3-09/G3-10/G3-11) — run `python -m app.consumer`."""

import asyncio
import json
import os
from uuid import UUID

import aio_pika
from aio_pika import IncomingMessage
from aio_pika.exceptions import AMQPException

from shared.logger import get_logger, reset_request_id, set_request_id, utc_now
from shared.schemas import TuitionMessagePayload

from .db import close_pool, create_pool, get_pool
from .processing import persist_invoice, record_error_outcome
from .runtime_config import get_runtime_config
from .settings import RABBITMQ_URL

logger = get_logger("finance-consumer")

QUEUE_NAME = "tuition.queue"
EXCHANGE_NAME = "tuition.exchange"
RETRY_ROUTING_KEY = "tuition.retry"
RETRY_QUEUE_NAME = "tuition.retry"
MAX_RETRIES = 3


def _retry_count(message: IncomingMessage) -> int:
    """Count retry-queue expirations using RabbitMQ's x-death header."""
    deaths = (message.headers or {}).get("x-death", [])
    if isinstance(deaths, dict):
        deaths = [deaths]
    total = 0
    for entry in deaths:
        if not isinstance(entry, dict):
            continue
        if entry.get("reason") != "expired" or entry.get("queue") != RETRY_QUEUE_NAME:
            continue
        try:
            total += int(entry.get("count", 1))
        except (TypeError, ValueError):
            total += 1
    return max(0, total)


async def _publish_to_retry(
    channel: aio_pika.Channel, message: IncomingMessage
) -> None:
    """Republish to tuition.retry with confirms before the original is ACKed.

    RabbitMQ increments the x-death expiration count whenever the retry queue
    dead-letters the message back to tuition.queue, which bounds the retry loop.
    """
    exchange = await channel.get_exchange(EXCHANGE_NAME)
    await exchange.publish(
        aio_pika.Message(
            body=message.body,
            headers=dict(message.headers or {}),
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            content_type=message.content_type or "application/json",
            message_id=message.message_id,
            correlation_id=message.correlation_id,
        ),
        routing_key=RETRY_ROUTING_KEY,
        mandatory=True,
    )


async def _try_publish_retry(
    channel: aio_pika.Channel, message: IncomingMessage
) -> Exception | None:
    """Publish the retry copy; return the failure instead of raising it.

    With on_return_raises enabled, an unroutable mandatory publish raises, so the
    original message must not be ACKed in that case.
    """
    try:
        await _publish_to_retry(channel, message)
        return None
    except Exception as exc:
        logger.warning(
            "retry publish failed",
            extra={"event": "TRANSIENT_RETRY", "error": str(exc)},
        )
        return exc


def _message_uuid(message: IncomingMessage) -> UUID | None:
    """Return a valid request UUID from AMQP correlation/message properties."""
    for value in (message.correlation_id, message.message_id):
        if not value:
            continue
        try:
            return UUID(str(value))
        except (ValueError, TypeError, AttributeError):
            continue
    return None


async def _audit_malformed(message: IncomingMessage, exc: Exception) -> None:
    """Best-effort audit for a malformed payload when AMQP carries a valid UUID."""
    request_id = _message_uuid(message)
    if request_id is None:
        return
    try:
        pool = get_pool()
    except RuntimeError:
        return
    try:
        async with pool.acquire() as conn:
            async with conn.transaction():
                await record_error_outcome(
                    conn,
                    request_id=request_id,
                    action_result="VALIDATION_REJECTED",
                    error_detail=f"malformed message body: {exc}",
                    channel="ASYNC",
                    redelivered=message.redelivered,
                    retry_attempt=_retry_count(message),
                    idempotency_enabled=True,
                    received_at=utc_now(),
                )
    except Exception:
        logger.exception(
            "failed to persist malformed message audit row; stdout log retained",
            extra={"event": "VALIDATION_REJECTED"},
        )


async def _record_error(
    payload: TuitionMessagePayload,
    *,
    action_result: str,
    error_detail: str | None,
    received_at,
    redelivered: bool,
    retry_attempt: int,
) -> None:
    """Persist an audit row when DB access is available; stdout logging remains the fallback."""
    try:
        pool = get_pool()
    except RuntimeError:
        return
    try:
        config = await get_runtime_config(pool)
        idempotency_enabled = config.idempotency_enabled
    except Exception:
        idempotency_enabled = True
    try:
        async with pool.acquire() as conn:
            async with conn.transaction():
                await record_error_outcome(
                    conn,
                    request_id=payload.request_id,
                    action_result=action_result,
                    error_detail=error_detail,
                    channel="ASYNC",
                    redelivered=redelivered,
                    retry_attempt=retry_attempt,
                    idempotency_enabled=idempotency_enabled,
                    sent_at=payload.sent_at,
                    received_at=received_at,
                )
    except Exception:
        logger.exception(
            "failed to persist error audit row; stdout log retained",
            extra={"event": action_result, "request_id": str(payload.request_id)},
        )


async def _audit_unexpected(
    message: IncomingMessage,
    *,
    error_detail: str,
    retry_attempt: int,
    action_result: str = "TRANSIENT_RETRY",
) -> None:
    """Best-effort audit row for failures outside the normal retry branches."""
    try:
        payload = TuitionMessagePayload(**json.loads(message.body))
    except (json.JSONDecodeError, ValueError, TypeError):
        return
    await _record_error(
        payload,
        action_result=action_result,
        error_detail=error_detail,
        received_at=utc_now(),
        redelivered=message.redelivered,
        retry_attempt=retry_attempt,
    )


async def _unexpected_failure(
    message: IncomingMessage, channel: aio_pika.Channel, exc: Exception
) -> str:
    """Bounded retry for unexpected failures instead of an unbounded requeue."""
    retries = _retry_count(message)
    if retries < MAX_RETRIES:
        publish_error = await _try_publish_retry(channel, message)
        if publish_error is not None:
            await _audit_unexpected(
                message,
                error_detail=f"retry publish failed: {publish_error}",
                retry_attempt=retries,
            )
            logger.error(
                "retry publish failed, routing original to DLQ",
                extra={"event": "TRANSIENT_RETRY", "retry_count": retries},
            )
            return "dlq"
        await _audit_unexpected(
            message,
            error_detail=f"unexpected failure: {exc}",
            retry_attempt=retries + 1,
        )
        logger.warning(
            "unexpected failure, scheduling bounded retry",
            extra={"event": "TRANSIENT_RETRY", "retry_count": retries + 1},
        )
        return "retry"

    await _audit_unexpected(
        message,
        error_detail=f"unexpected failure, max retries exceeded: {exc}",
        retry_attempt=retries,
    )
    logger.error(
        "unexpected failure, max retries exceeded",
        extra={"event": "TRANSIENT_RETRY", "retry_count": retries},
    )
    return "dlq"


async def handle_message(message: IncomingMessage, channel: aio_pika.Channel) -> str:
    """Return one of: 'ack', 'retry' (already republished), 'dlq'."""
    try:
        payload = TuitionMessagePayload(**json.loads(message.body))
    except (json.JSONDecodeError, ValueError, TypeError) as exc:
        logger.warning(
            "malformed message body",
            extra={"event": "VALIDATION_REJECTED", "error": str(exc)},
        )
        await _audit_malformed(message, exc)
        return "dlq"

    request_id = str(payload.request_id)
    token = set_request_id(request_id)
    try:
        received_at = utc_now()
        retries = _retry_count(message)
        logger.info(
            "message received",
            extra={
                "event": "TUITION_RECEIVED",
                "redelivered": message.redelivered,
                "retry_count": retries,
            },
        )

        # Poison payload -> straight to DLQ (no retry), CHK-05 / CHK-11
        if payload.amount <= 0 or payload.credits <= 0 or not payload.student_id.strip():
            await _record_error(
                payload,
                action_result="VALIDATION_REJECTED",
                error_detail="amount/credits must be > 0 and student_id is required",
                received_at=received_at,
                redelivered=message.redelivered,
                retry_attempt=retries,
            )
            logger.warning(
                "invalid tuition payload",
                extra={"event": "VALIDATION_REJECTED"},
            )
            return "dlq"

        try:
            pool = get_pool()
            config = await get_runtime_config(pool)
        except Exception as exc:
            logger.exception(
                "database unavailable while loading runtime config",
                extra={"event": "TRANSIENT_RETRY"},
            )
            return await _unexpected_failure(message, channel, exc)

        # Transient DB error -> Retry Queue (max 3) then DLQ, CHK-11
        if config.simulate_transient_db_error:
            if retries < MAX_RETRIES:
                publish_error = await _try_publish_retry(channel, message)
                if publish_error is not None:
                    await _record_error(
                        payload,
                        action_result="TRANSIENT_RETRY",
                        error_detail=f"retry publish failed: {publish_error}",
                        received_at=received_at,
                        redelivered=message.redelivered,
                        retry_attempt=retries,
                    )
                    logger.error(
                        "retry publish failed, routing original to DLQ",
                        extra={"event": "TRANSIENT_RETRY", "retry_count": retries},
                    )
                    return "dlq"
                await _record_error(
                    payload,
                    action_result="TRANSIENT_RETRY",
                    error_detail="simulated transient database error",
                    received_at=received_at,
                    redelivered=message.redelivered,
                    retry_attempt=retries + 1,
                )
                logger.warning(
                    "transient error, scheduling retry",
                    extra={"event": "TRANSIENT_RETRY", "retry_count": retries + 1},
                )
                return "retry"

            await _record_error(
                payload,
                action_result="TRANSIENT_RETRY",
                error_detail="max retries exceeded",
                received_at=received_at,
                redelivered=message.redelivered,
                retry_attempt=retries,
            )
            logger.error(
                "transient error, max retries exceeded",
                extra={"event": "TRANSIENT_RETRY", "retry_count": retries},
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
                    retry_attempt=retries,
                    action_result=action_result,
                )

        if crash_after_commit and not result.duplicate_skipped:
            logger.info(
                "crash before ACK triggered",
                extra={
                    "event": "CRASH_BEFORE_ACK",
                    "invoice_id": result.invoice_id,
                },
            )
            # Terminate before ACK: RabbitMQ redelivers with redelivered=True (G4-08/G4-09)
            os._exit(1)

        if result.duplicate_skipped:
            logger.info(
                "duplicate message skipped by idempotency",
                extra={"event": "DUPLICATE_SKIPPED", "mode": "ASYNC"},
            )
            return "ack"

        logger.info(
            "message processed",
            extra={
                "event": "PROCESSED",
                "invoice_id": result.invoice_id,
                "mode": "ASYNC",
                "redelivered": message.redelivered,
            },
        )
        return "ack"
    finally:
        reset_request_id(token)


async def consume() -> None:
    await create_pool(service_name="finance-consumer")
    try:
        connection = await aio_pika.connect_robust(RABBITMQ_URL)

        async with connection:
            channel = await connection.channel(publisher_confirms=True, on_return_raises=True)
            await channel.set_qos(prefetch_count=1)
            queue = await channel.declare_queue(QUEUE_NAME, passive=True)
            logger.info("consuming from tuition.queue", extra={"event": "CONSUMER_READY"})

            async with queue.iterator() as iterator:
                async for message in iterator:
                    try:
                        action = await handle_message(message, channel)
                    except Exception as exc:
                        logger.exception(
                            "unexpected processing failure",
                            extra={"event": "TRANSIENT_RETRY"},
                        )
                        action = await _unexpected_failure(message, channel, exc)

                    try:
                        if action == "ack":
                            await message.ack()  # ACK only after successful DB commit
                        elif action == "retry":
                            await message.ack()  # original already republished with confirms
                        else:  # "dlq"
                            await message.nack(requeue=False)  # route to tuition.dlq via DLX
                    except (AMQPException, RuntimeError, ConnectionError) as exc:
                        # RabbitMQ restarting while the worker was sleeping kills the channel.
                        # The message stays unacked, so it is redelivered once we reconnect;
                        # exiting the iterator lets connect_robust (and restart: always) recover.
                        logger.warning(
                            "AMQP settlement failed; message left unacked for redelivery",
                            extra={"event": "SETTLEMENT_FAILED", "error": str(exc)},
                        )
                        break
    finally:
        await close_pool()


def main() -> None:
    asyncio.run(consume())


if __name__ == "__main__":
    main()
