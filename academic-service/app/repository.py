"""Raw parameterized SQL repository for academic_db (G3-01/G3-03/G3-05)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from asyncpg import Pool
from fastapi import HTTPException

from shared.schemas import (
    AcademicRequestStatus,
    AcademicRuntimeConfig,
    AcademicRuntimeConfigPatch,
    AcademicTuitionResponse,
    IntegrationMode,
    ResetSummaryResponse,
    TuitionCreateRequest,
)

CONFIG_ID = 1
_CONFIG_COLUMNS = "sync_retry_enabled, sync_max_retries, sync_timeout_sec"


async def insert_pending_request(
    pool: Pool,
    *,
    request_id: UUID,
    payload: TuitionCreateRequest,
    mode: IntegrationMode,
    sync_retry_enabled: bool,
    sent_at: datetime,
) -> None:
    await pool.execute(
        """
        INSERT INTO tuition_requests (
            request_id, student_id, student_name, semester, credits, amount,
            mode, status, sync_retry_enabled, retry_count, sent_at
        )
        VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, 0, $10)
        """,
        request_id,
        payload.student_id,
        payload.student_name,
        payload.semester,
        payload.credits,
        payload.amount,
        mode.value,
        AcademicRequestStatus.PENDING.value,
        sync_retry_enabled,
        sent_at,
    )


async def update_sync_result(
    pool: Pool,
    *,
    request_id: UUID,
    status: AcademicRequestStatus,
    response_received_at: datetime,
    api_response_time_ms: float,
    retry_count: int,
    http_status_code: int | None,
    error_code: str | None,
    error_message: str | None,
) -> None:
    await pool.execute(
        """
        UPDATE tuition_requests
        SET status = $2,
            response_received_at = $3,
            api_response_time_ms = $4,
            retry_count = $5,
            http_status_code = $6,
            error_code = $7,
            error_message = $8
        WHERE request_id = $1
        """,
        request_id,
        status.value,
        response_received_at,
        api_response_time_ms,
        retry_count,
        http_status_code,
        error_code,
        error_message,
    )


async def update_async_result(
    pool: Pool,
    *,
    request_id: UUID,
    status: AcademicRequestStatus,
    broker_confirmed_at: datetime | None,
    api_response_time_ms: float,
    error_code: str | None,
    error_message: str | None,
) -> None:
    await pool.execute(
        """
        UPDATE tuition_requests
        SET status = $2,
            broker_confirmed_at = $3,
            api_response_time_ms = $4,
            error_code = $5,
            error_message = $6
        WHERE request_id = $1
        """,
        request_id,
        status.value,
        broker_confirmed_at,
        api_response_time_ms,
        error_code,
        error_message,
    )


async def list_recent_requests(
    pool: Pool, limit: int = 100
) -> list[AcademicTuitionResponse]:
    bounded_limit = max(1, min(limit, 1000))
    rows = await pool.fetch(
        """
        SELECT
            request_id,
            mode,
            status,
            sent_at,
            response_received_at,
            broker_confirmed_at,
            COALESCE(api_response_time_ms, 0.0) AS api_response_time_ms,
            retry_count,
            error_code,
            error_message
        FROM tuition_requests
        ORDER BY sent_at DESC
        LIMIT $1
        """,
        bounded_limit,
    )
    return [
        AcademicTuitionResponse(
            request_id=row["request_id"],
            mode=IntegrationMode(row["mode"]),
            status=AcademicRequestStatus(row["status"]),
            sent_at=row["sent_at"],
            response_received_at=row["response_received_at"],
            broker_confirmed_at=row["broker_confirmed_at"],
            api_response_time_ms=row["api_response_time_ms"],
            retry_count=row["retry_count"],
            error_code=row["error_code"],
            error_message=row["error_message"],
        )
        for row in rows
    ]


async def get_runtime_config(pool: Pool) -> AcademicRuntimeConfig:
    row = await pool.fetchrow(
        f"SELECT {_CONFIG_COLUMNS} FROM academic_runtime_config WHERE id = $1",
        CONFIG_ID,
    )
    if row is None:
        raise HTTPException(
            status_code=500, detail="academic_runtime_config has not been initialized"
        )
    return AcademicRuntimeConfig(**dict(row))


async def update_runtime_config(
    pool: Pool, patch: AcademicRuntimeConfigPatch
) -> AcademicRuntimeConfig:
    updates = patch.model_dump(exclude_unset=True, exclude_none=True)
    if not updates:
        return await get_runtime_config(pool)

    allowed = ("sync_retry_enabled", "sync_max_retries", "sync_timeout_sec")
    set_parts: list[str] = []
    params: list[object] = [CONFIG_ID]
    for col in allowed:
        if col in updates:
            set_parts.append(f"{col} = ${len(params) + 1}")
            params.append(updates[col])

    if not set_parts:
        return await get_runtime_config(pool)

    row = await pool.fetchrow(
        f"UPDATE academic_runtime_config SET {', '.join(set_parts)}, updated_at = NOW() "
        f"WHERE id = $1 RETURNING {_CONFIG_COLUMNS}",
        *params,
    )
    if row is None:
        raise HTTPException(
            status_code=500, detail="academic_runtime_config has not been initialized"
        )
    return AcademicRuntimeConfig(**dict(row))


async def reset_academic_state(pool: Pool) -> ResetSummaryResponse:
    async with pool.acquire() as conn:
        async with conn.transaction():
            count = await conn.fetchval("SELECT COUNT(*) FROM tuition_requests")
            await conn.execute("TRUNCATE TABLE tuition_requests RESTART IDENTITY")
            await conn.execute(
                """
                UPDATE academic_runtime_config
                SET sync_retry_enabled = FALSE,
                    sync_max_retries = 2,
                    sync_timeout_sec = 3.0,
                    updated_at = NOW()
                WHERE id = 1
                """
            )
    return ResetSummaryResponse(
        service="academic-service",
        cleared_rows=int(count or 0),
        config_reset=True,
    )
