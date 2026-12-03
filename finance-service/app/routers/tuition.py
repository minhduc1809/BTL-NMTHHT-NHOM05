"""Synchronous tuition creation endpoint (G3-07)."""

import asyncio

from asyncpg import Pool
from fastapi import APIRouter, Depends, HTTPException

from shared.logger import calc_duration_ms, get_logger, utc_now
from shared.schemas import FinanceProcessAction, FinanceSyncResponse, TuitionMessagePayload

from ..db import get_pool
from ..runtime_config import get_runtime_config

logger = get_logger("finance-api")

router = APIRouter(tags=["tuition"])


@router.post("/api/tuition", response_model=FinanceSyncResponse, status_code=201)
async def create_tuition(
    payload: TuitionMessagePayload, pool: Pool = Depends(get_pool)
) -> FinanceSyncResponse:
    received_at = utc_now()
    logger.info(
        "tuition request received",
        extra={"event": "TUITION_RECEIVED", "request_id": str(payload.request_id)},
    )

    # Business validation (Poison payload -> HTTP 400, no DB write)
    if payload.amount <= 0 or payload.credits <= 0 or not payload.student_id.strip():
        logger.warning(
            "invalid tuition payload",
            extra={"event": "VALIDATION_REJECTED", "request_id": str(payload.request_id)},
        )
        raise HTTPException(
            status_code=400,
            detail="Invalid tuition payload: amount and credits must be > 0, student_id is required",
        )

    config = await get_runtime_config(pool)

    # Simulate transient DB error -> HTTP 503 (Academic may apply sync_retry, CHK-13)
    if config.simulate_transient_db_error:
        logger.warning(
            "simulated transient database error",
            extra={"event": "TRANSIENT_ERROR_RETRY", "request_id": str(payload.request_id)},
        )
        raise HTTPException(status_code=503, detail="Simulated transient database error")

    # Simulate processing time (artificial_delay_ms)
    if config.artificial_delay_ms > 0:
        await asyncio.sleep(config.artificial_delay_ms / 1000)

    processed_at = utc_now()
    processing_time_ms = calc_duration_ms(received_at, processed_at)
    e2e_latency_ms = calc_duration_ms(payload.sent_at, processed_at)

    async with pool.acquire() as conn:
        async with conn.transaction():
            invoice_id = await conn.fetchval(
                """
                INSERT INTO tuition_invoices
                    (request_id, student_id, student_name, semester, credits, amount,
                     source_mode, status, sent_at, received_at, processed_at)
                VALUES ($1, $2, $3, $4, $5, $6, 'SYNC', 'CREATED', $7, $8, $9)
                RETURNING invoice_id
                """,
                payload.request_id,
                payload.student_id,
                payload.student_name,
                payload.semester,
                payload.credits,
                payload.amount,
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
                VALUES ($1, 'SYNC', FALSE, 0, $2, 'PROCESSED', $3, $4, $5, 0.0, $6, $7)
                """,
                payload.request_id,
                config.idempotency_enabled,
                payload.sent_at,
                received_at,
                processed_at,
                processing_time_ms,
                e2e_latency_ms,
            )

    logger.info(
        "tuition processed synchronously",
        extra={
            "event": "TUITION_PROCESSED",
            "request_id": str(payload.request_id),
            "invoice_id": invoice_id,
            "mode": "SYNC",
            "processing_time_ms": processing_time_ms,
            "e2e_latency_ms": e2e_latency_ms,
        },
    )

    return FinanceSyncResponse(
        request_id=payload.request_id,
        invoice_id=invoice_id,
        status="CREATED",
        action_result=FinanceProcessAction.PROCESSED,
        received_at=received_at,
        processed_at=processed_at,
        processing_time_ms=processing_time_ms,
        e2e_latency_ms=e2e_latency_ms,
    )
