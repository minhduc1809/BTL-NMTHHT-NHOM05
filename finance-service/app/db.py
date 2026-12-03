"""asyncpg connection pool for finance_db (G3-06)."""

import asyncpg

from shared.logger import get_logger

from .settings import DATABASE_URL

logger = get_logger("finance-api")

_pool: asyncpg.Pool | None = None


async def create_pool() -> asyncpg.Pool:
    """Create the shared asyncpg pool (called from FastAPI lifespan)."""
    global _pool
    _pool = await asyncpg.create_pool(dsn=DATABASE_URL, min_size=1, max_size=10)
    logger.info("Connected to finance_db", extra={"event": "DB_POOL_CREATED"})
    return _pool


async def close_pool() -> None:
    """Close the shared asyncpg pool."""
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None


def get_pool() -> asyncpg.Pool:
    """FastAPI dependency returning the initialized pool."""
    if _pool is None:
        raise RuntimeError("Database pool has not been initialized")
    return _pool
