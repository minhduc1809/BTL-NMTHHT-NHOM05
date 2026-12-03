"""Shared invoice + processing-log persistence (G3-07/G3-08/G3-10)."""

from dataclasses import dataclass
from datetime import datetime

from asyncpg import Connection

from shared.logger import calc_duration_ms
from shared.schemas import TuitionMessagePayload


@dataclass
class ProcessingMetrics:
    invoice_id: int
    queue_wait_time_ms: float
    processing_time_ms: float
    e2e_latency_ms: float


async def persist_invoice(
    conn: Connection,
    payload: TuitionMessagePayload,
    *,
    idempotency_enabled: bool,
    received_at: datetime,
    processed_at: datetime,
    channel: str,
    redelivered: bool = False,
    retry_attempt: int = 0,
    action_result: str = "PROCESSED",
) -> ProcessingMetrics:
    """Insert tuition_invoices + finance_processing_logs atomically (G1-07)."""
    queue_wait_ms = (
        0.0 if channel == "SYNC" else calc_duration_ms(payload.sent_at, received_at)
    )
    processing_ms = calc_duration_ms(received_at, processed_at)
    e2e_ms = calc_duration_ms(payload.sent_at, processed_at)

    invoice_id = await conn.fetchval(
        """
        INSERT INTO tuition_invoices
            (request_id, student_id, student_name, semester, credits, amount,
             source_mode, status, sent_at, received_at, processed_at)
        VALUES ($1, $2, $3, $4, $5, $6, $7, 'CREATED', $8, $9, $10)
        RETURNING invoice_id
        """,
        payload.request_id,
        payload.student_id,
        payload.student_name,
        payload.semester,
        payload.credits,
        payload.amount,
        channel,
        payload.sent_at,
        received_at,
        processed_at,
    )

    await conn.execute(
        """
        INSERT INTO finance_processing_logs
            (request_id, channel, redelivered, retry_attempt, idempotency_enabled,
             action_result, sent_at, received_at, processed_at,
             queue_wait_time_ms, processing_time_ms, e2e_latency_ms)
        VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12)
        """,
        payload.request_id,
        channel,
        redelivered,
        retry_attempt,
        idempotency_enabled,
        action_result,
        payload.sent_at,
        received_at,
        processed_at,
        queue_wait_ms,
        processing_ms,
        e2e_ms,
    )

    return ProcessingMetrics(
        invoice_id=invoice_id,
        queue_wait_time_ms=queue_wait_ms,
        processing_time_ms=processing_ms,
        e2e_latency_ms=e2e_ms,
    )
