"""Synchronous tuition creation endpoint (G3-07)."""

import asyncio

from asyncpg import Pool
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse

from shared.logger import get_logger, utc_now
from shared.schemas import FinanceProcessAction, FinanceSyncResponse, TuitionMessagePayload

from ..db import get_pool
from ..processing import persist_invoice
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
