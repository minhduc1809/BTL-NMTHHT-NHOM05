"""Monitor overview, 1-click reset, CSV export & finance proxy endpoints (G3-12, G3-13)."""

from __future__ import annotations

import asyncio
import csv
import hmac
import io
import math
import os
import time
from decimal import Decimal
from typing import Any
from urllib.parse import quote, unquote, urlparse, urlsplit
from uuid import UUID

import httpx
from asyncpg import Pool
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from shared.logger import format_utc_iso, get_logger, utc_now
from shared.schemas import (
    AcademicRuntimeConfig,
    FinanceInvoiceEntry,
    FinanceLogEntry,
    FinanceLogsOverviewResponse,
    FinanceRuntimeConfig,
    FinanceRuntimeConfigPatch,
    ResetSummaryResponse,
    UtcDatetime,
)

from ..config import Settings, load_settings
from ..db import get_pool
from ..repository import get_runtime_config, reset_academic_state
from ..sync_client import get_http_client

logger = get_logger("academic-service")

router = APIRouter(prefix="/monitor", tags=["monitor"])

MONITOR_UPSTREAM_TIMEOUT_SEC = 0.4
CONFIG_PROXY_TIMEOUT_SEC = 1.5
RESET_UPSTREAM_TIMEOUT_SEC = 2.0
RESET_UNACKED_WAIT_TIMEOUT_SEC = 3.0
RESET_UNACKED_POLL_INTERVAL_SEC = 0.15
RETRY_QUEUE_NAME = "tuition.retry"
_ALLOWED_LOCAL_RESET_HOSTS = frozenset(
    {
        "localhost",
        "127.0.0.1",
        "::1",
        "testserver",  # chỉ phục vụ FastAPI TestClient
        "academic-service",
    }
)
_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


class QueueMetrics(BaseModel):
    name: str
    ready: int = 0
    unacked: int = 0
    consumers: int = 0
    durable: bool | None = None
    reachable: bool = False


class RabbitMQOverview(BaseModel):
    online: bool = False
    consumers: int = 0
    ready: int = 0
    unacked: int = 0
    retry_ready: int = 0
    dlq_ready: int = 0
    queues: dict[str, QueueMetrics] = Field(default_factory=dict)
    warning: str | None = None


class ModeLatencyStats(BaseModel):
    total: int = 0
    succeeded: int = 0
    failed: int = 0
    avg_api_response_ms: float | None = None
    p95_api_response_ms: float | None = None
    avg_queue_wait_ms: float | None = None
    avg_processing_ms: float | None = None
    avg_e2e_ms: float | None = None
    p95_e2e_ms: float | None = None


class MonitorSummary(BaseModel):
    total_requests: int = 0
    invoice_count: int | None = None
    duplicate_skipped_count: int = 0
    crash_before_ack_count: int = 0
    validation_rejected_count: int = 0
    sync: ModeLatencyStats = Field(default_factory=ModeLatencyStats)
    async_mode: ModeLatencyStats = Field(default_factory=ModeLatencyStats)


class MergedTransactionRow(BaseModel):
    request_id: UUID
    student_id: str
    student_name: str
    semester: str
    credits: int
    amount: Decimal
    mode: str
    academic_status: str
    finance_action: str | None = None
    effective_status: str
    redelivered: bool = False
    retry_count: int = 0
    finance_attempts: int = 0
    http_status_code: int | None = None
    error_code: str | None = None
    error_message: str | None = None
    sent_at: UtcDatetime
    response_received_at: UtcDatetime | None = None
    broker_confirmed_at: UtcDatetime | None = None
    received_at: UtcDatetime | None = None
    processed_at: UtcDatetime | None = None
    api_response_time_ms: float | None = None
    queue_wait_time_ms: float | None = None
    processing_time_ms: float | None = None
    e2e_latency_ms: float | None = None


class MonitorOverviewResponse(BaseModel):
    timestamp: UtcDatetime
    academic_online: bool = True
    finance_online: bool = False
    rabbitmq_online: bool = False
    warnings: list[str] = Field(default_factory=list)
    academic_config: AcademicRuntimeConfig | None = None
    finance_config: FinanceRuntimeConfig | None = None
    rabbitmq: RabbitMQOverview = Field(default_factory=RabbitMQOverview)
    summary: MonitorSummary = Field(default_factory=MonitorSummary)
    transactions: list[MergedTransactionRow] = Field(default_factory=list)


class InvoicesProxyResponse(BaseModel):
    finance_online: bool
    invoices: list[FinanceInvoiceEntry] = Field(default_factory=list)
    warning: str | None = None


class MonitorResetResponse(BaseModel):
    timestamp: UtcDatetime
    academic_reset: bool
    academic_cleared_rows: int = 0
    finance_reset: bool
    finance_cleared_rows: int = 0
    rabbitmq_purged: dict[str, str] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)


def _rabbitmq_basic_auth(settings: Settings) -> tuple[str, str]:
    parsed = urlparse(settings.rabbitmq_url)
    user = unquote(parsed.username or "tuition_app")
    password = unquote(parsed.password or "topic06-demo-only-2026-change-me")
    return user, password


def _percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    idx = max(0, min(len(ordered) - 1, math.ceil((pct / 100.0) * len(ordered)) - 1))
    return round(ordered[idx], 3)


def _avg(values: list[float]) -> float | None:
    if not values:
        return None
    return round(sum(values) / len(values), 3)


async def _fetch_academic_rows(pool: Pool, limit: int) -> list[dict[str, Any]]:
    bounded = max(1, min(limit, 1000))
    rows = await pool.fetch(
        """
        SELECT
            request_id,
            student_id,
            student_name,
            semester,
            credits,
            amount,
            mode,
            status,
            retry_count,
            http_status_code,
            error_code,
            error_message,
            sent_at,
            response_received_at,
            broker_confirmed_at,
            api_response_time_ms
        FROM tuition_requests
        ORDER BY sent_at DESC
        LIMIT $1
        """,
        bounded,
    )
    return [dict(r) for r in rows]


async def _probe_finance_health(
    http_client: httpx.AsyncClient, settings: Settings
) -> bool:
    resp = await http_client.get(
        f"{settings.finance_api_url}/health",
        timeout=MONITOR_UPSTREAM_TIMEOUT_SEC,
    )
    return resp.status_code == 200


async def _fetch_finance_config(
    http_client: httpx.AsyncClient, settings: Settings
) -> FinanceRuntimeConfig:
    resp = await http_client.get(
        f"{settings.finance_api_url}/api/config",
        timeout=MONITOR_UPSTREAM_TIMEOUT_SEC,
    )
    resp.raise_for_status()
    return FinanceRuntimeConfig.model_validate(resp.json())


async def _fetch_finance_logs(
    http_client: httpx.AsyncClient, settings: Settings, limit: int
) -> FinanceLogsOverviewResponse:
    log_limit = max(100, min(limit * 3, 1000))
    resp = await http_client.get(
        f"{settings.finance_api_url}/api/logs",
        params={"limit": log_limit},
        timeout=MONITOR_UPSTREAM_TIMEOUT_SEC,
    )
    resp.raise_for_status()
    return FinanceLogsOverviewResponse.model_validate(resp.json())


async def _fetch_rabbitmq_queue(
    http_client: httpx.AsyncClient,
    settings: Settings,
    queue_name: str,
) -> QueueMetrics:
    auth = _rabbitmq_basic_auth(settings)
    encoded_queue = quote(queue_name, safe="")
    url = f"{settings.rabbitmq_management_url}/api/queues/%2F/{encoded_queue}"
    resp = await http_client.get(
        url,
        auth=auth,
        timeout=MONITOR_UPSTREAM_TIMEOUT_SEC,
    )
    resp.raise_for_status()
    data = resp.json()
    return QueueMetrics(
        name=queue_name,
        ready=int(data.get("messages_ready", 0) or 0),
        unacked=int(data.get("messages_unacknowledged", 0) or 0),
        consumers=int(data.get("consumers", 0) or 0),
        durable=data.get("durable"),
        reachable=True,
    )


def _merge_transactions(
    academic_rows: list[dict[str, Any]],
    finance_logs: list[FinanceLogEntry],
) -> tuple[list[MergedTransactionRow], MonitorSummary]:
    logs_by_req: dict[str, list[FinanceLogEntry]] = {}
    for entry in finance_logs:
        logs_by_req.setdefault(str(entry.request_id), []).append(entry)

    # Sort each request's logs ascending by (processed_at, log_id) so [-1] is the latest outcome
    for entries in logs_by_req.values():
        entries.sort(key=lambda e: (e.processed_at, e.log_id or 0))

    merged: list[MergedTransactionRow] = []
    sync_api_ms: list[float] = []
    sync_proc_ms: list[float] = []
    sync_e2e_ms: list[float] = []
    sync_ok = 0
    sync_fail = 0

    async_api_ms: list[float] = []
    async_qwait_ms: list[float] = []
    async_proc_ms: list[float] = []
    async_e2e_ms: list[float] = []
    async_ok = 0
    async_fail = 0

    dup_count = 0
    crash_count = 0
    reject_count = 0

    for row in academic_rows:
        rid_str = str(row["request_id"])
        entries = logs_by_req.get(rid_str, [])
        latest = entries[-1] if entries else None

        any_redelivered = any(e.redelivered for e in entries)
        if any(e.action_result.value == "DUPLICATE_SKIPPED" for e in entries):
            dup_count += 1
        if any(e.action_result.value == "CRASH_BEFORE_ACK" for e in entries):
            crash_count += 1
        if any(e.action_result.value == "VALIDATION_REJECTED" for e in entries):
            reject_count += 1

        mode = row["mode"]
        acad_status = row["status"]
        fin_action = latest.action_result.value if latest is not None else None
        api_ms = (
            round(float(row["api_response_time_ms"]), 3)
            if row["api_response_time_ms"] is not None
            else None
        )

        # Canonical 4-metric rules from G1-08 (metrics-and-logging-spec.md)
        if mode == "SYNC":
            queue_wait_ms: float | None = 0.0
            proc_ms = (
                round(float(latest.processing_time_ms), 3) if latest is not None else None
            )
            e2e_ms = api_ms if acad_status == "COMPLETED" else None
            effective_status = acad_status
        else:
            queue_wait_ms = (
                round(float(latest.queue_wait_time_ms), 3)
                if latest is not None and latest.queue_wait_time_ms is not None
                else None
            )
            proc_ms = (
                round(float(latest.processing_time_ms), 3) if latest is not None else None
            )
            e2e_ms = (
                round(float(latest.e2e_latency_ms), 3)
                if latest is not None and latest.e2e_latency_ms is not None
                else None
            )
            effective_status = fin_action or acad_status

        error_msg = row["error_message"] or (latest.error_detail if latest else None)
        effective_retry_count = (
            int(row["retry_count"] or 0)
            if mode == "SYNC"
            else (int(latest.retry_attempt) if latest is not None else int(row["retry_count"] or 0))
        )

        merged.append(
            MergedTransactionRow(
                request_id=row["request_id"],
                student_id=row["student_id"],
                student_name=row["student_name"],
                semester=row["semester"],
                credits=row["credits"],
                amount=row["amount"],
                mode=mode,
                academic_status=acad_status,
                finance_action=fin_action,
                effective_status=effective_status,
                redelivered=any_redelivered,
                retry_count=effective_retry_count,
                finance_attempts=len(entries),
                http_status_code=row["http_status_code"],
                error_code=row["error_code"],
                error_message=error_msg,
                sent_at=row["sent_at"],
                response_received_at=row["response_received_at"],
                broker_confirmed_at=row["broker_confirmed_at"],
                received_at=latest.received_at if latest else None,
                processed_at=latest.processed_at if latest else None,
                api_response_time_ms=api_ms,
                queue_wait_time_ms=queue_wait_ms,
                processing_time_ms=proc_ms,
                e2e_latency_ms=e2e_ms,
            )
        )

        if mode == "SYNC":
            if api_ms is not None:
                sync_api_ms.append(api_ms)
            if acad_status == "COMPLETED":
                sync_ok += 1
                if proc_ms is not None:
                    sync_proc_ms.append(proc_ms)
                if e2e_ms is not None:
                    sync_e2e_ms.append(e2e_ms)
            elif acad_status != "PENDING":
                sync_fail += 1
        else:
            if api_ms is not None:
                async_api_ms.append(api_ms)
            latest_err_lower = (latest.error_detail or "").lower() if latest is not None else ""
            is_transient_dlq = fin_action == "TRANSIENT_RETRY" and (
                "max retries exceeded" in latest_err_lower
                or "retry publish failed" in latest_err_lower
            )
            if (
                acad_status == "PUBLISH_FAILED"
                or fin_action == "VALIDATION_REJECTED"
                or is_transient_dlq
            ):
                async_fail += 1
            elif fin_action in ("PROCESSED", "DUPLICATE_SKIPPED"):
                async_ok += 1
            if queue_wait_ms is not None:
                async_qwait_ms.append(queue_wait_ms)
            if proc_ms is not None and fin_action in ("PROCESSED", "DUPLICATE_SKIPPED"):
                async_proc_ms.append(proc_ms)
            if e2e_ms is not None and fin_action in ("PROCESSED", "DUPLICATE_SKIPPED"):
                async_e2e_ms.append(e2e_ms)

    summary = MonitorSummary(
        total_requests=len(merged),
        duplicate_skipped_count=dup_count,
        crash_before_ack_count=crash_count,
        validation_rejected_count=reject_count,
        sync=ModeLatencyStats(
            total=sum(1 for r in merged if r.mode == "SYNC"),
            succeeded=sync_ok,
            failed=sync_fail,
            avg_api_response_ms=_avg(sync_api_ms),
            p95_api_response_ms=_percentile(sync_api_ms, 95),
            avg_queue_wait_ms=0.0 if (sync_ok + sync_fail) > 0 else None,
            avg_processing_ms=_avg(sync_proc_ms),
            avg_e2e_ms=_avg(sync_e2e_ms),
            p95_e2e_ms=_percentile(sync_e2e_ms, 95),
        ),
        async_mode=ModeLatencyStats(
            total=sum(1 for r in merged if r.mode == "ASYNC"),
            succeeded=async_ok,
            failed=async_fail,
            avg_api_response_ms=_avg(async_api_ms),
            p95_api_response_ms=_percentile(async_api_ms, 95),
            avg_queue_wait_ms=_avg(async_qwait_ms),
            avg_processing_ms=_avg(async_proc_ms),
            avg_e2e_ms=_avg(async_e2e_ms),
            p95_e2e_ms=_percentile(async_e2e_ms, 95),
        ),
    )
    return merged, summary


async def build_overview(
    *,
    pool: Pool,
    http_client: httpx.AsyncClient,
    settings: Settings,
    limit: int = 100,
) -> MonitorOverviewResponse:
    """Aggregate Academic DB + Finance API + RabbitMQ API with 0.4s timeout fallback (CHK-04)."""
    queue_names = (settings.rabbitmq_queue, RETRY_QUEUE_NAME, settings.rabbitmq_dlq)

    results = await asyncio.gather(
        _fetch_academic_rows(pool, limit),
        get_runtime_config(pool),
        _probe_finance_health(http_client, settings),
        _fetch_finance_config(http_client, settings),
        _fetch_finance_logs(http_client, settings, limit),
        *(_fetch_rabbitmq_queue(http_client, settings, q) for q in queue_names),
        return_exceptions=True,
    )

    warnings: list[str] = []

    academic_rows_res, acad_cfg_res, fin_health_res, fin_cfg_res, fin_logs_res = results[:5]
    queue_results = results[5:]

    if isinstance(academic_rows_res, Exception):
        logger.error(
            f"academic_db read failed in monitor overview: {academic_rows_res}",
            extra={"event": "MONITOR_ACADEMIC_DB_ERROR"},
        )
        academic_rows: list[dict[str, Any]] = []
        academic_online = False
        warnings.append(f"academic-db unavailable: {academic_rows_res}")
    else:
        academic_rows = academic_rows_res
        academic_online = True

    academic_config = None if isinstance(acad_cfg_res, Exception) else acad_cfg_res

    finance_online = (
        not isinstance(fin_health_res, Exception) and bool(fin_health_res)
    )
    finance_config = None if isinstance(fin_cfg_res, Exception) else fin_cfg_res

    if isinstance(fin_logs_res, Exception):
        finance_logs: list[FinanceLogEntry] = []
        invoice_count: int | None = None
        if not finance_online:
            warnings.append("finance-api offline (fallback mode active)")
        else:
            warnings.append(f"finance logs unavailable: {type(fin_logs_res).__name__}")
    else:
        finance_logs = fin_logs_res.logs
        invoice_count = fin_logs_res.invoice_count
        finance_online = True

    queues_map: dict[str, QueueMetrics] = {}
    rmq_reachable_any = False
    for q_name, q_res in zip(queue_names, queue_results):
        if isinstance(q_res, Exception):
            queues_map[q_name] = QueueMetrics(name=q_name, reachable=False)
        else:
            queues_map[q_name] = q_res
            rmq_reachable_any = True

    rmq_warning: str | None = None
    if not rmq_reachable_any:
        rmq_warning = "RabbitMQ Management API (:15672) unreachable"
        warnings.append(rmq_warning)

    main_q = queues_map[settings.rabbitmq_queue]
    retry_q = queues_map[RETRY_QUEUE_NAME]
    dlq_q = queues_map[settings.rabbitmq_dlq]

    rmq_overview = RabbitMQOverview(
        online=rmq_reachable_any,
        consumers=main_q.consumers,
        ready=main_q.ready,
        unacked=main_q.unacked,
        retry_ready=retry_q.ready,
        dlq_ready=dlq_q.ready,
        queues=queues_map,
        warning=rmq_warning,
    )

    merged, summary = _merge_transactions(academic_rows, finance_logs)
    summary.invoice_count = invoice_count

    return MonitorOverviewResponse(
        timestamp=utc_now(),
        academic_online=academic_online,
        finance_online=finance_online,
        rabbitmq_online=rmq_reachable_any,
        warnings=warnings,
        academic_config=academic_config,
        finance_config=finance_config,
        rabbitmq=rmq_overview,
        summary=summary,
        transactions=merged,
    )


@router.get("/overview", response_model=MonitorOverviewResponse)
async def monitor_overview(
    limit: int = Query(default=100, ge=1, le=1000),
    pool: Pool = Depends(get_pool),
    http_client: httpx.AsyncClient = Depends(get_http_client),
) -> MonitorOverviewResponse:
    """Live overview for Dashboard polling (always HTTP 200 with graceful fallback, CHK-04)."""
    settings = load_settings()
    return await build_overview(
        pool=pool,
        http_client=http_client,
        settings=settings,
        limit=limit,
    )


@router.patch("/finance-config", response_model=FinanceRuntimeConfig)
async def proxy_patch_finance_config(
    patch: FinanceRuntimeConfigPatch,
    http_client: httpx.AsyncClient = Depends(get_http_client),
) -> FinanceRuntimeConfig:
    """Same-origin proxy for Dashboard to toggle Finance runtime config without CORS (CHK-06)."""
    settings = load_settings()
    try:
        resp = await http_client.patch(
            f"{settings.finance_api_url}/api/config",
            json=patch.model_dump(exclude_unset=True, exclude_none=True),
            timeout=CONFIG_PROXY_TIMEOUT_SEC,
        )
        resp.raise_for_status()
        return FinanceRuntimeConfig.model_validate(resp.json())
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=exc.response.status_code,
            detail=f"Finance config update rejected: {exc.response.text[:200]}",
        ) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Finance API đang ngoại tuyến — không thể cập nhật cấu hình ({type(exc).__name__})",
        ) from exc


@router.get("/invoices", response_model=InvoicesProxyResponse)
async def proxy_list_invoices(
    limit: int = Query(default=100, ge=1, le=1000),
    request_id: UUID | None = Query(default=None),
    http_client: httpx.AsyncClient = Depends(get_http_client),
) -> InvoicesProxyResponse:
    """Same-origin proxy for Dashboard to inspect tuition_invoices (Scenario 5 vs 6 verification)."""
    settings = load_settings()
    params: dict[str, Any] = {"limit": limit}
    if request_id is not None:
        params["request_id"] = str(request_id)
    try:
        resp = await http_client.get(
            f"{settings.finance_api_url}/api/invoices",
            params=params,
            timeout=MONITOR_UPSTREAM_TIMEOUT_SEC,
        )
        resp.raise_for_status()
        invoices = [FinanceInvoiceEntry.model_validate(item) for item in resp.json()]
        return InvoicesProxyResponse(finance_online=True, invoices=invoices)
    except Exception as exc:
        return InvoicesProxyResponse(
            finance_online=False,
            invoices=[],
            warning=f"Finance API unavailable ({type(exc).__name__})",
        )


async def _purge_rabbitmq_queue(
    http_client: httpx.AsyncClient,
    settings: Settings,
    queue_name: str,
) -> tuple[str, str, str | None]:
    auth = _rabbitmq_basic_auth(settings)
    encoded_queue = quote(queue_name, safe="")
    url = f"{settings.rabbitmq_management_url}/api/queues/%2F/{encoded_queue}/contents"
    try:
        resp = await http_client.delete(
            url,
            auth=auth,
            timeout=RESET_UPSTREAM_TIMEOUT_SEC,
        )
        if resp.status_code in (200, 204):
            return queue_name, "purged", None
        if resp.status_code in (401, 403):
            return (
                queue_name,
                f"denied ({resp.status_code})",
                f"RabbitMQ denied purge on {queue_name} (HTTP {resp.status_code} — widen read permission to ^tuition\\..*)",
            )
        return (
            queue_name,
            f"http_{resp.status_code}",
            f"RabbitMQ purge on {queue_name} returned HTTP {resp.status_code}",
        )
    except Exception as exc:
        return (
            queue_name,
            "unreachable",
            f"RabbitMQ purge on {queue_name} failed ({type(exc).__name__})",
        )


async def _reset_finance_remote(
    http_client: httpx.AsyncClient, settings: Settings
) -> ResetSummaryResponse:
    resp = await http_client.post(
        f"{settings.finance_api_url}/api/reset",
        timeout=RESET_UPSTREAM_TIMEOUT_SEC,
    )
    resp.raise_for_status()
    return ResetSummaryResponse.model_validate(resp.json())


async def _wait_for_queues_unacked_drain(
    http_client: httpx.AsyncClient,
    settings: Settings,
    queue_names: tuple[str, ...],
    *,
    timeout_sec: float = RESET_UNACKED_WAIT_TIMEOUT_SEC,
    poll_interval_sec: float = RESET_UNACKED_POLL_INTERVAL_SEC,
) -> str | None:
    """Poll RabbitMQ Management API until messages_unacknowledged == 0 across all 3 queues (up to timeout_sec)."""
    deadline = time.monotonic() + timeout_sec
    while True:
        q_results = await asyncio.gather(
            *(_fetch_rabbitmq_queue(http_client, settings, q) for q in queue_names),
            return_exceptions=True,
        )
        reachable = [r for r in q_results if isinstance(r, QueueMetrics)]
        if not reachable:
            return None
        remaining_unacked = sum(q.unacked for q in reachable)
        if remaining_unacked == 0:
            return None
        if time.monotonic() >= deadline:
            return (
                f"RabbitMQ still has {remaining_unacked} unacked in-flight message(s) "
                f"after {timeout_sec:.1f}s wait before DB reset"
            )
        await asyncio.sleep(poll_interval_sec)


def _verify_reset_authorized(request: Request) -> None:
    """Guard destructive /monitor/reset.

    MONITOR_RESET_TOKEN (via X-Monitor-Token header) is the primary authentication control.
    When MONITOR_RESET_TOKEN is unset in local demo mode, the Host/Origin allowlist acts only
    as a best-effort guardrail against accidental LAN exposure (not cryptographic auth, since
    a raw HTTP client can spoof the Host header).
    """
    expected_token = (
        os.getenv("MONITOR_RESET_TOKEN") or os.getenv("MONITOR_API_KEY") or ""
    ).strip()
    provided_token = (
        request.headers.get("X-Monitor-Token")
        or request.headers.get("X-API-Key")
        or ""
    ).strip()

    if expected_token:
        if not provided_token or not hmac.compare_digest(provided_token, expected_token):
            raise HTTPException(
                status_code=401,
                detail="Invalid or missing X-Monitor-Token header for /monitor/reset",
            )
        return

    host_hdr = request.headers.get("host", "")
    host_name = (urlsplit(f"//{host_hdr}").hostname or "").lower()
    origin_hdr = request.headers.get("origin", "")
    origin_host = (urlsplit(origin_hdr).hostname or "").lower() if origin_hdr else ""

    if host_name not in _ALLOWED_LOCAL_RESET_HOSTS or (
        origin_hdr and origin_host not in _ALLOWED_LOCAL_RESET_HOSTS
    ):
        raise HTTPException(
            status_code=403,
            detail="Remote /monitor/reset blocked on 0.0.0.0; use localhost or set MONITOR_RESET_TOKEN",
        )


@router.post("/reset", response_model=MonitorResetResponse)
async def monitor_reset(
    request: Request,
    pool: Pool = Depends(get_pool),
    http_client: httpx.AsyncClient = Depends(get_http_client),
) -> MonitorResetResponse:
    """1-Click environment reset: purge 3 RabbitMQ queues first, wait for in-flight settle, then reset 2 DBs (G3-13, CHK-12)."""
    _verify_reset_authorized(request)
    settings = load_settings()
    queue_names = (settings.rabbitmq_queue, RETRY_QUEUE_NAME, settings.rabbitmq_dlq)

    # Step 1: Purge all 3 RabbitMQ queues strictly BEFORE truncating databases
    purge_results = await asyncio.gather(
        *(_purge_rabbitmq_queue(http_client, settings, q) for q in queue_names),
        return_exceptions=True,
    )

    # Step 2: Poll until messages_unacknowledged == 0 across all 3 queues (timeout ~3s)
    # so any prefetch=1 in-flight delivery commits before DB truncate (CHK-12)
    drain_warning = await _wait_for_queues_unacked_drain(
        http_client, settings, queue_names
    )

    # Step 3: Reset Academic DB & Finance DB after queues are purged & drained
    acad_res, fin_res = await asyncio.gather(
        reset_academic_state(pool),
        _reset_finance_remote(http_client, settings),
        return_exceptions=True,
    )

    warnings: list[str] = []
    if drain_warning:
        warnings.append(drain_warning)

    if isinstance(acad_res, Exception):
        academic_reset = False
        academic_cleared = 0
        warnings.append(f"academic_db reset failed: {acad_res}")
    else:
        academic_reset = True
        academic_cleared = acad_res.cleared_rows

    if isinstance(fin_res, Exception):
        finance_reset = False
        finance_cleared = 0
        warnings.append(f"finance-api reset unavailable ({type(fin_res).__name__})")
    else:
        finance_reset = True
        finance_cleared = fin_res.cleared_rows

    purged_map: dict[str, str] = {}
    for item in purge_results:
        if isinstance(item, Exception):
            warnings.append(f"RabbitMQ purge error: {item}")
            continue
        q_name, q_status, q_warn = item
        purged_map[q_name] = q_status
        if q_warn:
            warnings.append(q_warn)

    logger.info(
        "monitor 1-click reset completed",
        extra={
            "event": "MONITOR_ENVIRONMENT_RESET",
            "academic_cleared_rows": academic_cleared,
            "finance_cleared_rows": finance_cleared,
            "finance_reset": finance_reset,
            "rabbitmq_purged": purged_map,
        },
    )

    return MonitorResetResponse(
        timestamp=utc_now(),
        academic_reset=academic_reset,
        academic_cleared_rows=academic_cleared,
        finance_reset=finance_reset,
        finance_cleared_rows=finance_cleared,
        rabbitmq_purged=purged_map,
        warnings=warnings,
    )


_CSV_HEADERS = [
    "request_id",
    "mode",
    "student_id",
    "student_name",
    "semester",
    "credits",
    "amount",
    "academic_status",
    "finance_action",
    "effective_status",
    "redelivered",
    "retry_count",
    "finance_attempts",
    "http_status_code",
    "error_code",
    "error_message",
    "sent_at",
    "response_received_at",
    "broker_confirmed_at",
    "received_at",
    "processed_at",
    "api_response_time_ms",
    "queue_wait_time_ms",
    "processing_time_ms",
    "e2e_latency_ms",
    "warnings",
]


def _fmt_ts(dt) -> str:
    return "" if dt is None else format_utc_iso(dt)


def _fmt_val(val) -> str:
    return "" if val is None else str(val)


def _safe_csv_text(val: Any) -> str:
    """Neutralize CSV/Excel formula injection on text cells starting with =, +, -, @, TAB, CR."""
    if val is None:
        return ""
    text = str(val)
    if text.startswith(_CSV_FORMULA_PREFIXES):
        return f"'{text}"
    return text


def _sanitize_header_value(text: str) -> str:
    cleaned = text.replace("\r", " ").replace("\n", " ").strip()
    return cleaned.encode("latin-1", errors="replace").decode("latin-1")


@router.get("/export.csv")
async def monitor_export_csv(
    limit: int = Query(default=1000, ge=1, le=1000),
    pool: Pool = Depends(get_pool),
    http_client: httpx.AsyncClient = Depends(get_http_client),
) -> StreamingResponse:
    """Stream all merged transaction timestamps & 4 latency metrics as UTF-8 CSV (G3-13, CHK-12)."""
    settings = load_settings()
    overview = await build_overview(
        pool=pool,
        http_client=http_client,
        settings=settings,
        limit=limit,
    )

    warnings_cell = _safe_csv_text("; ".join(overview.warnings))

    def _row_generator():
        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\n")
        writer.writerow(_CSV_HEADERS)
        yield buf.getvalue()
        buf.seek(0)
        buf.truncate(0)

        for tx in overview.transactions:
            writer.writerow(
                [
                    str(tx.request_id),
                    _safe_csv_text(tx.mode),
                    _safe_csv_text(tx.student_id),
                    _safe_csv_text(tx.student_name),
                    _safe_csv_text(tx.semester),
                    tx.credits,
                    f"{tx.amount:.2f}",
                    _safe_csv_text(tx.academic_status),
                    _safe_csv_text(tx.finance_action),
                    _safe_csv_text(tx.effective_status),
                    str(tx.redelivered),
                    tx.retry_count,
                    tx.finance_attempts,
                    _fmt_val(tx.http_status_code),
                    _safe_csv_text(tx.error_code),
                    _safe_csv_text(tx.error_message),
                    _fmt_ts(tx.sent_at),
                    _fmt_ts(tx.response_received_at),
                    _fmt_ts(tx.broker_confirmed_at),
                    _fmt_ts(tx.received_at),
                    _fmt_ts(tx.processed_at),
                    _fmt_val(tx.api_response_time_ms),
                    _fmt_val(tx.queue_wait_time_ms),
                    _fmt_val(tx.processing_time_ms),
                    _fmt_val(tx.e2e_latency_ms),
                    warnings_cell,
                ]
            )
            yield buf.getvalue()
            buf.seek(0)
            buf.truncate(0)

    resp_headers = {
        "Content-Disposition": 'attachment; filename="tuition_metrics_export.csv"',
        "Cache-Control": "no-store",
        "X-Finance-Online": "true" if overview.finance_online else "false",
        "X-RabbitMQ-Online": "true" if overview.rabbitmq_online else "false",
    }
    if overview.warnings:
        resp_headers["X-Monitor-Warnings"] = _sanitize_header_value(
            "; ".join(overview.warnings)
        )

    return StreamingResponse(
        _row_generator(),
        media_type="text/csv; charset=utf-8",
        headers=resp_headers,
    )
