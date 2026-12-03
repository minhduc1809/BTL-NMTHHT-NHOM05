"""Academic tuition & runtime configuration endpoints (G3-01..G3-05)."""

from __future__ import annotations

from uuid import uuid4

import httpx
from asyncpg import Pool
from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse

from shared.logger import get_logger, reset_request_id, set_request_id, utc_now
from shared.schemas import (
    AcademicRequestStatus,
    AcademicRuntimeConfig,
    AcademicRuntimeConfigPatch,
    AcademicTuitionResponse,
    IntegrationMode,
    ResetSummaryResponse,
    TuitionCreateRequest,
    TuitionMessagePayload,
)

from ..db import get_pool
from ..rabbitmq_publisher import RabbitMQPublisher, get_rabbitmq_publisher
from ..repository import (
    get_runtime_config,
    insert_pending_request,
    list_recent_requests,
    reset_academic_state,
    update_async_result,
    update_runtime_config,
    update_sync_result,
)
from ..sync_client import get_http_client, send_tuition_sync

logger = get_logger("academic-service")

router = APIRouter(prefix="/academic", tags=["academic"])


@router.post(
    "/tuition/sync",
    response_model=AcademicTuitionResponse,
    responses={
        400: {"model": AcademicTuitionResponse, "description": "Invalid business payload (HTTP_4XX)"},
        502: {"model": AcademicTuitionResponse, "description": "Upstream Finance 5xx error (HTTP_5XX)"},
        503: {"model": AcademicTuitionResponse, "description": "Finance unreachable (CONNECTION_REFUSED)"},
        504: {"model": AcademicTuitionResponse, "description": "Finance timeout (TIMEOUT)"},
    },
)
async def create_tuition_sync(
    body: TuitionCreateRequest,
    pool: Pool = Depends(get_pool),
    http_client: httpx.AsyncClient = Depends(get_http_client),
) -> JSONResponse:
    request_id = uuid4()
    token = set_request_id(request_id)
    try:
        sent_at = utc_now()
        runtime_cfg = await get_runtime_config(pool)
        retry_enabled = (
            body.sync_retry
            if body.sync_retry is not None
            else runtime_cfg.sync_retry_enabled
        )

        await insert_pending_request(
            pool,
            request_id=request_id,
            payload=body,
            mode=IntegrationMode.SYNC,
            sync_retry_enabled=retry_enabled,
            sent_at=sent_at,
        )

        msg = TuitionMessagePayload(
            request_id=request_id,
            student_id=body.student_id,
            student_name=body.student_name,
            semester=body.semester,
            credits=body.credits,
            amount=body.amount,
            sent_at=sent_at,
        )
        logger.info(
            "sending synchronous tuition request",
            extra={
                "event": "TUITION_SYNC_SENT",
                "mode": "SYNC",
                "sync_retry_enabled": retry_enabled,
            },
        )

        outcome = await send_tuition_sync(
            http_client,
            msg,
            timeout_sec=runtime_cfg.sync_timeout_sec,
            retry_enabled=retry_enabled,
            max_retries=runtime_cfg.sync_max_retries,
        )

        await update_sync_result(
            pool,
            request_id=request_id,
            status=outcome.status,
            response_received_at=outcome.response_received_at,
            api_response_time_ms=outcome.api_response_time_ms,
            retry_count=outcome.retry_count,
            http_status_code=outcome.upstream_status_code,
            error_code=outcome.error_code,
            error_message=outcome.error_message,
        )

        event_name = (
            "TUITION_SYNC_COMPLETED"
            if outcome.status == AcademicRequestStatus.COMPLETED
            else "TUITION_SYNC_FAILED"
        )
        log_fn = (
            logger.info
            if outcome.status == AcademicRequestStatus.COMPLETED
            else logger.warning
        )
        log_fn(
            f"sync tuition finished with status {outcome.status.value}",
            extra={
                "event": event_name,
                "mode": "SYNC",
                "status": outcome.status.value,
                "retry_count": outcome.retry_count,
                "duration_ms": outcome.api_response_time_ms,
            },
        )

        response_payload = AcademicTuitionResponse(
            request_id=request_id,
            mode=IntegrationMode.SYNC,
            status=outcome.status,
            sent_at=sent_at,
            response_received_at=outcome.response_received_at,
            api_response_time_ms=outcome.api_response_time_ms,
            retry_count=outcome.retry_count,
            finance_result=outcome.finance_result,
            error_code=outcome.error_code,
            error_message=outcome.error_message,
        )
        return JSONResponse(
            status_code=outcome.http_response_code,
            content=response_payload.model_dump(mode="json"),
            headers={"X-Request-ID": str(request_id)},
        )
    finally:
        reset_request_id(token)


@router.post(
    "/tuition/async",
    status_code=202,
    response_model=AcademicTuitionResponse,
    responses={
        503: {
            "model": AcademicTuitionResponse,
            "description": "RabbitMQ unavailable or message unroutable (PUBLISH_FAILED, CHK-10)",
        }
    },
)
async def create_tuition_async(
    body: TuitionCreateRequest,
    pool: Pool = Depends(get_pool),
    publisher: RabbitMQPublisher = Depends(get_rabbitmq_publisher),
) -> JSONResponse:
    request_id = uuid4()
    token = set_request_id(request_id)
    try:
        sent_at = utc_now()
        await insert_pending_request(
            pool,
            request_id=request_id,
            payload=body,
            mode=IntegrationMode.ASYNC,
            sync_retry_enabled=False,
            sent_at=sent_at,
        )

        msg = TuitionMessagePayload(
            request_id=request_id,
            student_id=body.student_id,
            student_name=body.student_name,
            semester=body.semester,
            credits=body.credits,
            amount=body.amount,
            sent_at=sent_at,
        )

        outcome = await publisher.publish_tuition(msg)

        await update_async_result(
            pool,
            request_id=request_id,
            status=outcome.status,
            broker_confirmed_at=outcome.broker_confirmed_at,
            api_response_time_ms=outcome.api_response_time_ms,
            error_code=outcome.error_code,
            error_message=outcome.error_message,
        )

        if outcome.status == AcademicRequestStatus.QUEUED:
            logger.info(
                "published tuition message with broker confirm",
                extra={
                    "event": "TUITION_ASYNC_QUEUED",
                    "mode": "ASYNC",
                    "status": outcome.status.value,
                    "duration_ms": outcome.api_response_time_ms,
                },
            )
        else:
            logger.error(
                f"failed to publish tuition message: {outcome.error_message}",
                extra={
                    "event": "PUBLISH_FAILED",
                    "mode": "ASYNC",
                    "status": outcome.status.value,
                    "error_code": outcome.error_code,
                    "duration_ms": outcome.api_response_time_ms,
                },
            )

        response_payload = AcademicTuitionResponse(
            request_id=request_id,
            mode=IntegrationMode.ASYNC,
            status=outcome.status,
            sent_at=sent_at,
            broker_confirmed_at=outcome.broker_confirmed_at,
            api_response_time_ms=outcome.api_response_time_ms,
            retry_count=0,
            error_code=outcome.error_code,
            error_message=outcome.error_message,
        )
        return JSONResponse(
            status_code=outcome.http_response_code,
            content=response_payload.model_dump(mode="json"),
            headers={"X-Request-ID": str(request_id)},
        )
    finally:
        reset_request_id(token)


@router.get("/requests", response_model=list[AcademicTuitionResponse])
async def get_requests(
    limit: int = Query(default=100, ge=1, le=1000),
    pool: Pool = Depends(get_pool),
) -> list[AcademicTuitionResponse]:
    return await list_recent_requests(pool, limit=limit)


@router.get("/config", response_model=AcademicRuntimeConfig)
async def read_config(pool: Pool = Depends(get_pool)) -> AcademicRuntimeConfig:
    return await get_runtime_config(pool)


@router.patch("/config", response_model=AcademicRuntimeConfig)
async def patch_config(
    patch: AcademicRuntimeConfigPatch,
    pool: Pool = Depends(get_pool),
) -> AcademicRuntimeConfig:
    updated = await update_runtime_config(pool, patch)
    logger.info(
        "academic runtime config updated",
        extra={
            "event": "RUNTIME_CONFIG_UPDATED",
            **updated.model_dump(),
        },
    )
    return updated


@router.post("/internal/reset", response_model=ResetSummaryResponse)
async def reset_internal(pool: Pool = Depends(get_pool)) -> ResetSummaryResponse:
    summary = await reset_academic_state(pool)
    logger.info(
        "academic state reset",
        extra={
            "event": "RUNTIME_CONFIG_UPDATED",
            "cleared_rows": summary.cleared_rows,
        },
    )
    return summary
