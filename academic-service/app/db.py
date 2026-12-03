"""asyncpg connection pool lifecycle for academic_db (G3-01)."""

from __future__ import annotations

import asyncpg

from shared.logger import get_logger

from .config import load_settings

logger = get_logger("academic-service")

_pool: asyncpg.Pool | None = None


async def _init_connection(conn: asyncpg.Connection) -> None:
    await conn.execute("SET TIME ZONE 'UTC'")


async def create_pool(dsn: str | None = None) -> asyncpg.Pool:
    """Initialize shared asyncpg pool (safe to call idempotently)."""
    global _pool
    if _pool is not None:
        return _pool
    target_dsn = dsn or load_settings().database_url
    _pool = await asyncpg.create_pool(
        dsn=target_dsn,
        min_size=1,
        max_size=15,
        init=_init_connection,
    )
    logger.info("Connected to academic_db", extra={"event": "DB_POOL_CREATED"})
    return _pool


async def close_pool() -> None:
    """Close shared asyncpg pool."""
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None


def get_pool() -> asyncpg.Pool:
    """FastAPI dependency returning active asyncpg pool."""
    if _pool is None:
        raise RuntimeError("academic_db pool has not been initialized")
    return _pool
