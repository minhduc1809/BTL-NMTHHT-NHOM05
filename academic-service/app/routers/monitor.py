"""Monitor overview & CORS-free finance proxy endpoints (G3-12, CHK-04, CHK-08)."""

from __future__ import annotations

import asyncio
import math
from decimal import Decimal
from typing import Any
from urllib.parse import quote, unquote, urlparse
from uuid import UUID

import httpx
from asyncpg import Pool
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from shared.logger import get_logger, utc_now
from shared.schemas import (
    AcademicRuntimeConfig,
    FinanceInvoiceEntry,
    FinanceLogEntry,
    FinanceLogsOverviewResponse,
    FinanceRuntimeConfig,
    FinanceRuntimeConfigPatch,
    UtcDatetime,
)

from ..config import Settings, load_settings
from ..db import get_pool
from ..repository import get_runtime_config
from ..sync_client import get_http_client

logger = get_logger("academic-service")

router = APIRouter(prefix="/monitor", tags=["monitor"])

MONITOR_UPSTREAM_TIMEOUT_SEC = 0.4
CONFIG_PROXY_TIMEOUT_SEC = 1.5
RETRY_QUEUE_NAME = "tuition.retry"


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
            sync_retry_enabled,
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
            queue_wait_ms: float | None = 0.0 if latest is not None else None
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
                retry_count=int(row["retry_count"] or 0),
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
            if acad_status == "PUBLISH_FAILED" or fin_action == "VALIDATION_REJECTED":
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
            avg_queue_wait_ms=0.0 if sync_ok > 0 else None,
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
