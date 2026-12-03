"""Academic tuition & runtime configuration endpoints (G3-01..G3-05)."""

from __future__ import annotations

from asyncpg import Pool
from fastapi import APIRouter, Depends, Query

from shared.logger import get_logger
from shared.schemas import (
    AcademicRuntimeConfig,
    AcademicRuntimeConfigPatch,
    AcademicTuitionResponse,
    ResetSummaryResponse,
)

from ..db import get_pool
from ..repository import (
    get_runtime_config,
    list_recent_requests,
    reset_academic_state,
    update_runtime_config,
)

logger = get_logger("academic-service")

router = APIRouter(prefix="/academic", tags=["academic"])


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
