"""asyncpg connection pool for finance_db (G3-06)."""

import asyncpg

from shared.logger import get_logger

from .settings import DATABASE_URL

_pool: asyncpg.Pool | None = None


async def create_pool(service_name: str = "finance-api") -> asyncpg.Pool:
    """Create the shared asyncpg pool (called from FastAPI lifespan or consumer)."""
    global _pool
    _pool = await asyncpg.create_pool(
        dsn=DATABASE_URL,
        min_size=1,
        max_size=10,
        server_settings={"timezone": "UTC"},
    )
    get_logger(service_name).info(
        "Connected to finance_db",
        extra={"event": "DB_POOL_CREATED", "service_name": service_name},
    )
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
