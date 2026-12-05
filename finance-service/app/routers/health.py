"""Health check endpoint (G3-06)."""

from asyncpg import Pool
from fastapi import APIRouter, Depends

from shared.logger import utc_now
from shared.schemas import HealthResponse

from ..db import get_pool

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health(pool: Pool = Depends(get_pool)) -> HealthResponse:
    """Ping finance_db before reporting healthy, so Docker marks the container unhealthy.

    Mirrors academic-service /health: a hard-coded 200 would let the Compose healthcheck
    (and the Dashboard LED) report healthy while PostgreSQL is unreachable.
    """
    await pool.fetchval("SELECT 1")
    return HealthResponse(status="healthy", service="finance-api", timestamp=utc_now())
