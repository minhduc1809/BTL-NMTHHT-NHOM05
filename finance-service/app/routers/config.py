"""Dynamic runtime configuration endpoints (G3-06)."""

from asyncpg import Pool
from fastapi import APIRouter, Depends

from shared.logger import get_logger
from shared.schemas import FinanceRuntimeConfig, FinanceRuntimeConfigPatch

from ..db import get_pool
from ..runtime_config import get_runtime_config, update_runtime_config

logger = get_logger("finance-api")

router = APIRouter(prefix="/api/config", tags=["config"])


@router.get("", response_model=FinanceRuntimeConfig)
async def get_config(pool: Pool = Depends(get_pool)) -> FinanceRuntimeConfig:
    return await get_runtime_config(pool)


@router.patch("", response_model=FinanceRuntimeConfig)
async def patch_config(
    payload: FinanceRuntimeConfigPatch, pool: Pool = Depends(get_pool)
) -> FinanceRuntimeConfig:
    updates = payload.model_dump(exclude_unset=True, exclude_none=True)
    if not updates:
        return await get_runtime_config(pool)

    result = await update_runtime_config(pool, updates)
    logger.info(
        "runtime config updated", extra={"event": "RUNTIME_CONFIG_UPDATED", **updates}
    )
    return result
