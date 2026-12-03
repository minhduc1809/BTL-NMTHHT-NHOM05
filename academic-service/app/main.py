"""Academic Service FastAPI entrypoint (G3-01)."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

from asyncpg import Pool
from fastapi import Depends, FastAPI, Request
from fastapi.staticfiles import StaticFiles

from shared.logger import get_logger, reset_request_id, set_request_id, utc_now
from shared.schemas import HealthResponse

from .db import close_pool, create_pool, get_pool
from .rabbitmq_publisher import close_rabbitmq_publisher, get_rabbitmq_publisher
from .routers import tuition
from .sync_client import close_http_client, init_http_client

logger = get_logger("academic-service")

STATIC_DASHBOARD_DIR = Path(__file__).resolve().parents[1] / "static" / "dashboard"


@asynccontextmanager
async def lifespan(_: FastAPI):
    await create_pool()
    await init_http_client()
    publisher = get_rabbitmq_publisher()
    try:
        await publisher.ensure_ready()
    except Exception as exc:
        logger.warning(
            f"RabbitMQ not reachable at startup (will lazy-reconnect): {exc}",
            extra={"event": "RABBITMQ_LAZY_INIT"},
        )
    logger.info("academic-service started", extra={"event": "STARTUP"})
    try:
        yield
    finally:
        await close_rabbitmq_publisher()
        await close_http_client()
        await close_pool()
        logger.info("academic-service stopped", extra={"event": "SHUTDOWN"})


app = FastAPI(
    title="Academic Service API",
    description="Synchronous (REST) & Asynchronous (RabbitMQ) Tuition Integration Producer",
    version="1.0.0",
    lifespan=lifespan,
)


@app.middleware("http")
async def correlation_id_middleware(request: Request, call_next):
    incoming_id = request.headers.get("X-Request-ID") or str(uuid4())
    token = set_request_id(incoming_id)
    try:
        response = await call_next(request)
        response.headers.setdefault("X-Request-ID", incoming_id)
        return response
    finally:
        reset_request_id(token)


@app.get("/health", response_model=HealthResponse, tags=["health"])
async def health(pool: Pool = Depends(get_pool)) -> HealthResponse:
    await pool.fetchval("SELECT 1")
    return HealthResponse(status="healthy", service="academic-service", timestamp=utc_now())


app.include_router(tuition.router)

# Dynamic zero-conflict hook for Đức's /monitor/* router (G3-12 / G3-13)
try:
    from .routers.monitor import router as monitor_router  # type: ignore[import-not-found]

    app.include_router(monitor_router)
except ImportError:
    pass

if (STATIC_DASHBOARD_DIR / "index.html").exists():
    app.mount(
        "/",
        StaticFiles(directory=str(STATIC_DASHBOARD_DIR), html=True),
        name="dashboard",
    )
else:
    if STATIC_DASHBOARD_DIR.exists():
        app.mount(
            "/static",
            StaticFiles(directory=str(STATIC_DASHBOARD_DIR)),
            name="static",
        )

    @app.get("/", include_in_schema=False)
    async def root_placeholder() -> dict[str, str]:
        return {
            "service": "academic-service",
            "status": "running",
            "docs": "/docs",
        }
