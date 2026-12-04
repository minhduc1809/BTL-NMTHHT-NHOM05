"""Synchronous tuition creation endpoint (G3-07)."""

import asyncio

from asyncpg import Pool
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse

from shared.logger import get_logger, reset_request_id, set_request_id, utc_now
from shared.schemas import FinanceProcessAction, FinanceSyncResponse, TuitionMessagePayload

from ..db import get_pool
from ..processing import persist_invoice, record_error_outcome
from ..runtime_config import get_runtime_config

logger = get_logger("finance-api")

router = APIRouter(tags=["tuition"])


async def _record_sync_error(
    pool: Pool,
    payload: TuitionMessagePayload,
    *,
    action_result: str,
    error_detail: str,
    received_at,
    idempotency_enabled: bool = True,
) -> None:
    """Persist a sync rejection/retry audit row; stdout logging remains the fallback."""
    try:
        async with pool.acquire() as conn:
            async with conn.transaction():
                await record_error_outcome(
                    conn,
                    request_id=payload.request_id,
                    action_result=action_result,
                    error_detail=error_detail,
                    channel="SYNC",
                    redelivered=False,
                    retry_attempt=0,
                    idempotency_enabled=idempotency_enabled,
                    sent_at=payload.sent_at,
                    received_at=received_at,
                )
    except Exception:
        logger.exception(
            "failed to persist sync error audit row; stdout log retained",
            extra={"event": action_result},
        )


async def _create_tuition(
    payload: TuitionMessagePayload, pool: Pool
) -> FinanceSyncResponse:
    received_at = utc_now()
    logger.info(
        "tuition request received",
        extra={"event": "TUITION_RECEIVED", "request_id": str(payload.request_id)},
    )

    # Business validation (Poison payload -> HTTP 400; audit then reject)
    if payload.amount <= 0 or payload.credits <= 0 or not payload.student_id.strip():
        await _record_sync_error(
            pool,
            payload,
            action_result="VALIDATION_REJECTED",
            error_detail="amount and credits must be > 0, student_id is required",
            received_at=received_at,
        )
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
        await _record_sync_error(
            pool,
            payload,
            action_result="TRANSIENT_RETRY",
            error_detail="simulated transient database error",
            received_at=received_at,
            idempotency_enabled=config.idempotency_enabled,
        )
        logger.warning(
            "simulated transient database error",
            extra={"event": "TRANSIENT_RETRY", "request_id": str(payload.request_id)},
        )
        raise HTTPException(status_code=503, detail="Simulated transient database error")

    # Simulate processing time (artificial_delay_ms)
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
                channel="SYNC",
            )

    if result.duplicate_skipped:
        logger.info(
            "duplicate tuition request skipped by idempotency",
            extra={
                "event": "DUPLICATE_SKIPPED",
                "request_id": str(payload.request_id),
                "mode": "SYNC",
            },
        )
        duplicate = FinanceSyncResponse(
            request_id=payload.request_id,
            invoice_id=None,
            status="DUPLICATE_SKIPPED",
            action_result=FinanceProcessAction.DUPLICATE_SKIPPED,
            received_at=received_at,
            processed_at=processed_at,
            processing_time_ms=result.processing_time_ms,
            e2e_latency_ms=result.e2e_latency_ms,
        )
        return JSONResponse(status_code=200, content=duplicate.model_dump(mode="json"))

    logger.info(
        "tuition processed synchronously",
        extra={
            "event": "PROCESSED",
            "request_id": str(payload.request_id),
            "invoice_id": result.invoice_id,
            "mode": "SYNC",
            "processing_time_ms": result.processing_time_ms,
            "e2e_latency_ms": result.e2e_latency_ms,
        },
    )

    return FinanceSyncResponse(
        request_id=payload.request_id,
        invoice_id=result.invoice_id,
        status="CREATED",
        action_result=FinanceProcessAction.PROCESSED,
        received_at=received_at,
        processed_at=processed_at,
        processing_time_ms=result.processing_time_ms,
        e2e_latency_ms=result.e2e_latency_ms,
    )


@router.post("/api/tuition", response_model=FinanceSyncResponse, status_code=201)
async def create_tuition(
    payload: TuitionMessagePayload, pool: Pool = Depends(get_pool)
) -> FinanceSyncResponse:
    """Bind the correlation context for the request and always reset it."""
    token = set_request_id(payload.request_id)
    try:
        return await _create_tuition(payload, pool)
    finally:
        reset_request_id(token)
