"""Shared UTC time utilities and JSON structured logging with ContextVar correlation (G2-06)."""

from __future__ import annotations

import json
import logging
import sys
from contextvars import ContextVar, Token
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

request_id_ctx: ContextVar[str] = ContextVar("request_id", default="-")

_STANDARD_RECORD_ATTRS = frozenset(
    {
        "args",
        "asctime",
        "created",
        "exc_info",
        "exc_text",
        "filename",
        "funcName",
        "levelname",
        "levelno",
        "lineno",
        "module",
        "msecs",
        "message",
        "msg",
        "name",
        "pathname",
        "process",
        "processName",
        "relativeCreated",
        "stack_info",
        "taskName",
        "thread",
        "threadName",
    }
)


def utc_now() -> datetime:
    """Return current timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


def format_utc_iso(dt: datetime) -> str:
    """Format a datetime as UTC ISO-8601 with millisecond precision (YYYY-MM-DDTHH:MM:SS.mmmZ)."""
    utc_dt = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
    return utc_dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{utc_dt.microsecond // 1000:03d}Z"


def calc_duration_ms(start: datetime, end: datetime) -> float:
    """Compute non-negative duration in milliseconds rounded to 3 decimal places (CHK-08)."""
    start_utc = start.replace(tzinfo=timezone.utc) if start.tzinfo is None else start.astimezone(timezone.utc)
    end_utc = end.replace(tzinfo=timezone.utc) if end.tzinfo is None else end.astimezone(timezone.utc)
    delta_ms = (end_utc - start_utc).total_seconds() * 1000.0
    return round(max(0.0, delta_ms), 3)


def set_request_id(request_id: str | UUID) -> Token[str]:
    """Bind request_id into the current asyncio/contextvars execution context."""
    return request_id_ctx.set(str(request_id))


def get_request_id() -> str:
    """Read request_id from the current execution context."""
    return request_id_ctx.get()


def reset_request_id(token: Token[str]) -> None:
    """Restore previous request_id context token."""
    request_id_ctx.reset(token)


class JsonLogFormatter(logging.Formatter):
    """Single-line NDJSON formatter emitting UTC timestamps and ContextVar request_id (CHK-14)."""

    def __init__(self, service_name: str) -> None:
        super().__init__()
        self.service_name = service_name

    def format(self, record: logging.LogRecord) -> str:
        created_dt = datetime.fromtimestamp(record.created, tz=timezone.utc)
        payload: dict[str, Any] = {
            "timestamp": format_utc_iso(created_dt),
            "level": record.levelname,
            "service_name": self.service_name,
            "request_id": getattr(record, "request_id", None) or get_request_id(),
            "event": getattr(record, "event", record.levelname),
            "message": record.getMessage(),
        }

        for key, value in record.__dict__.items():
            if key in _STANDARD_RECORD_ATTRS or key in payload:
                continue
            payload[key] = str(value) if isinstance(value, UUID) else value

        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)

        return json.dumps(payload, ensure_ascii=False, default=str)


def get_logger(service_name: str, level: int = logging.INFO) -> logging.Logger:
    """Return a configured stdout JSON logger and align root/uvicorn/aio_pika loggers."""
    formatter = JsonLogFormatter(service_name=service_name)
    root = logging.getLogger()
    if not getattr(root, "_json_configured", False):
        root_handler = logging.StreamHandler(sys.stdout)
        root_handler.setFormatter(formatter)
        keep = [h for h in root.handlers if type(h).__name__ == "LogCaptureHandler"]
        root.handlers = [*keep, root_handler]
        root.setLevel(level)
        for lib_name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
            lib_logger = logging.getLogger(lib_name)
            lib_logger.handlers = []
            lib_logger.propagate = True
            lib_logger.setLevel(level)
        setattr(root, "_json_configured", True)

    logger = logging.getLogger(service_name)
    if not getattr(logger, "_json_configured", False):
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(formatter)
        logger.handlers = [handler]
        logger.setLevel(level)
        logger.propagate = False
        setattr(logger, "_json_configured", True)
    return logger
