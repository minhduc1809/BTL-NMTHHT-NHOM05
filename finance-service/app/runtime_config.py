"""Data access for the single-row finance_runtime_config table (G3-06/G3-07)."""

from asyncpg import Pool
from fastapi import HTTPException

from shared.schemas import FinanceRuntimeConfig

CONFIG_ID = 1
_CONFIG_FIELDS = (
    "artificial_delay_ms",
    "simulate_crash_before_ack",
    "idempotency_enabled",
    "simulate_transient_db_error",
)
_SELECT_COLUMNS = ", ".join(_CONFIG_FIELDS)


async def get_runtime_config(pool: Pool) -> FinanceRuntimeConfig:
    row = await pool.fetchrow(
        f"SELECT {_SELECT_COLUMNS} FROM finance_runtime_config WHERE id = $1",
        CONFIG_ID,
    )
    if row is None:
        raise HTTPException(
            status_code=500, detail="finance_runtime_config has not been initialized"
        )
    return FinanceRuntimeConfig(**dict(row))


async def update_runtime_config(pool: Pool, updates: dict) -> FinanceRuntimeConfig:
    set_parts: list[str] = []
    params: list = [CONFIG_ID]  # $1 = id
    for field in _CONFIG_FIELDS:
        if field in updates:
            set_parts.append(f"{field} = ${len(params) + 1}")
            params.append(updates[field])

    if not set_parts:
        return await get_runtime_config(pool)

    query = (
        f"UPDATE finance_runtime_config SET {', '.join(set_parts)}, updated_at = NOW() "
        f"WHERE id = $1 RETURNING {_SELECT_COLUMNS}"
    )
    row = await pool.fetchrow(query, *params)
    if row is None:
        raise HTTPException(
            status_code=500, detail="finance_runtime_config has not been initialized"
        )
    return FinanceRuntimeConfig(**dict(row))
