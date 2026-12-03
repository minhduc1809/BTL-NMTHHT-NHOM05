"""Health check endpoint (G3-06)."""

from fastapi import APIRouter

from shared.logger import utc_now
from shared.schemas import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(status="healthy", service="finance-api", timestamp=utc_now())
