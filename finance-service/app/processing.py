"""Shared invoice + processing-log persistence (G3-07/G3-08/G3-10/G3-11)."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from asyncpg import Connection

from shared.logger import calc_duration_ms
from shared.schemas import TuitionMessagePayload

DUPLICATE_SKIPPED = "DUPLICATE_SKIPPED"


@dataclass
class ProcessingMetrics:
    invoice_id: int | None
    duplicate_skipped: bool
    action_result: str
    queue_wait_time_ms: float
    processing_time_ms: float
    e2e_latency_ms: float


async def _insert_processing_log(
    conn: Connection,
    *,
    request_id: UUID,
    channel: str,
    redelivered: bool,
    retry_attempt: int,
    idempotency_enabled: bool,
    action_result: str,
    error_detail: str | None,
    sent_at: datetime | None,
    received_at: datetime,
    processed_at: datetime,
    queue_wait_ms: float | None,
    processing_ms: float,
    e2e_ms: float | None,
) -> None:
    await conn.execute(
        """
        INSERT INTO finance_processing_logs
            (request_id, channel, redelivered, retry_attempt, idempotency_enabled,
             action_result, error_detail, sent_at, received_at, processed_at,
             queue_wait_time_ms, processing_time_ms, e2e_latency_ms)
        VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13)
        """,
        request_id,
        channel,
        redelivered,
        retry_attempt,
        idempotency_enabled,
        action_result,
        error_detail,
        sent_at,
        received_at,
        processed_at,
        queue_wait_ms,
        processing_ms,
        e2e_ms,
    )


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
    """Insert tuition_invoices + finance_processing_logs atomically (G1-07).

    When idempotency is enabled the processed_requests key is claimed in the same
    transaction with ON CONFLICT DO NOTHING. A conflicting claim means the request
    was already handled: no invoice is written and DUPLICATE_SKIPPED is logged.
    When idempotency is disabled the lock table is bypassed, allowing the
    at-least-once demo to create duplicate invoices.
    """
    queue_wait_ms = (
        0.0 if channel == "SYNC" else calc_duration_ms(payload.sent_at, received_at)
    )
    processing_ms = calc_duration_ms(received_at, processed_at)
    e2e_ms = calc_duration_ms(payload.sent_at, processed_at)

    duplicate_skipped = False
    invoice_id: int | None = None

    if idempotency_enabled:
        claimed = await conn.fetchval(
            """
            INSERT INTO processed_requests (request_id, processed_at)
            VALUES ($1, $2)
            ON CONFLICT (request_id) DO NOTHING
            RETURNING request_id
            """,
            payload.request_id,
            processed_at,
        )
        duplicate_skipped = claimed is None

    if duplicate_skipped:
        action_result = DUPLICATE_SKIPPED
    else:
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

    await _insert_processing_log(
        conn,
        request_id=payload.request_id,
        channel=channel,
        redelivered=redelivered,
        retry_attempt=retry_attempt,
        idempotency_enabled=idempotency_enabled,
        action_result=action_result,
        error_detail=None,
        sent_at=payload.sent_at,
        received_at=received_at,
        processed_at=processed_at,
        queue_wait_ms=queue_wait_ms,
        processing_ms=processing_ms,
        e2e_ms=e2e_ms,
    )

    return ProcessingMetrics(
        invoice_id=invoice_id,
        duplicate_skipped=duplicate_skipped,
        action_result=action_result,
        queue_wait_time_ms=queue_wait_ms,
        processing_time_ms=processing_ms,
        e2e_latency_ms=e2e_ms,
    )


async def record_error_outcome(
    conn: Connection,
    *,
    request_id: UUID,
    action_result: str,
    error_detail: str | None,
    channel: str = "ASYNC",
    redelivered: bool = False,
    retry_attempt: int = 0,
    idempotency_enabled: bool = True,
    sent_at: datetime | None = None,
    received_at: datetime,
    processed_at: datetime | None = None,
) -> None:
    """Persist a rejection/retry audit row without creating an invoice."""
    effective_processed_at = processed_at or received_at
    processing_ms = calc_duration_ms(received_at, effective_processed_at)
    # G1-08: nhanh SYNC khong di qua hang doi MOM nen queue_wait luon 0.0, ke ca dong loi.
    queue_wait_ms = (
        None
        if sent_at is None
        else (0.0 if channel == "SYNC" else calc_duration_ms(sent_at, received_at))
    )
    e2e_ms = (
        None
        if sent_at is None
        else calc_duration_ms(sent_at, effective_processed_at)
    )
    await _insert_processing_log(
        conn,
        request_id=request_id,
        channel=channel,
        redelivered=redelivered,
        retry_attempt=retry_attempt,
        idempotency_enabled=idempotency_enabled,
        action_result=action_result,
        error_detail=error_detail,
        sent_at=sent_at,
        received_at=received_at,
        processed_at=effective_processed_at,
        queue_wait_ms=queue_wait_ms,
        processing_ms=processing_ms,
        e2e_ms=e2e_ms,
    )
