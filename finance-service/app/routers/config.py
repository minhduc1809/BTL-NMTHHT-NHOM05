"""Dynamic runtime configuration endpoints (G3-06).

Reads/updates the single-row table finance_runtime_config so the flags survive
a consumer restart (CHK-03).
"""

from asyncpg import Pool
from fastapi import APIRouter, Depends, HTTPException

from shared.logger import get_logger
from shared.schemas import FinanceRuntimeConfig, FinanceRuntimeConfigPatch

from ..db import get_pool

logger = get_logger("finance-api")

router = APIRouter(prefix="/api/config", tags=["config"])

CONFIG_ID = 1
_CONFIG_FIELDS = (
    "artificial_delay_ms",
    "simulate_crash_before_ack",
    "idempotency_enabled",
    "simulate_transient_db_error",
)
_SELECT_COLUMNS = ", ".join(_CONFIG_FIELDS)


async def _read_config(pool: Pool) -> FinanceRuntimeConfig:
    row = await pool.fetchrow(
        f"SELECT {_SELECT_COLUMNS} FROM finance_runtime_config WHERE id = $1",
        CONFIG_ID,
    )
    if row is None:
        raise HTTPException(
            status_code=500, detail="finance_runtime_config has not been initialized"
        )
    return FinanceRuntimeConfig(**dict(row))


@router.get("", response_model=FinanceRuntimeConfig)
async def get_config(pool: Pool = Depends(get_pool)) -> FinanceRuntimeConfig:
    return await _read_config(pool)


@router.patch("", response_model=FinanceRuntimeConfig)
async def patch_config(
    payload: FinanceRuntimeConfigPatch, pool: Pool = Depends(get_pool)
) -> FinanceRuntimeConfig:
    updates = payload.model_dump(exclude_unset=True, exclude_none=True)
    if not updates:
        return await _read_config(pool)

    set_parts: list[str] = []
    params: list = [CONFIG_ID]  # $1 = id
    for field in _CONFIG_FIELDS:
        if field in updates:
            set_parts.append(f"{field} = ${len(params) + 1}")
            params.append(updates[field])

    query = (
        f"UPDATE finance_runtime_config SET {', '.join(set_parts)}, updated_at = NOW() "
        f"WHERE id = $1 RETURNING {_SELECT_COLUMNS}"
    )
    row = await pool.fetchrow(query, *params)
    if row is None:
        raise HTTPException(
            status_code=500, detail="finance_runtime_config has not been initialized"
        )

    logger.info(
        "runtime config updated", extra={"event": "RUNTIME_CONFIG_UPDATED", **updates}
    )
    return FinanceRuntimeConfig(**dict(row))
