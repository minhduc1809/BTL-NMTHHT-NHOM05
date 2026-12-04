"""Finance API FastAPI application entrypoint (uvicorn app.api:app)."""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from shared.logger import get_logger

from .db import close_pool, create_pool
from .routers import admin, config, health, tuition

logger = get_logger("finance-api")


@asynccontextmanager
async def lifespan(_: FastAPI):
    await create_pool(service_name="finance-api")
    logger.info("finance-api started", extra={"event": "STARTUP"})
    try:
        yield
    finally:
        await close_pool()
        logger.info("finance-api stopped", extra={"event": "SHUTDOWN"})


app = FastAPI(title="Finance Service API", version="1.0.0", lifespan=lifespan)
app.include_router(health.router)
app.include_router(config.router)
app.include_router(tuition.router)
app.include_router(admin.router)
