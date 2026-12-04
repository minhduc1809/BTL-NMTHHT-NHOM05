"""Finance-side monitor/support endpoints (G3-11 prerequisites for G3-12/G3-13)."""

from uuid import UUID

from asyncpg import Pool
from fastapi import APIRouter, Depends, Query

from shared.logger import (
    get_logger,
    reset_request_id,
    set_request_id,
    utc_now,
)
from shared.schemas import (
    FinanceInvoiceEntry,
    FinanceLogEntry,
    FinanceLogsOverviewResponse,
    FinanceProcessAction,
    IntegrationMode,
    ResetSummaryResponse,
)

from ..db import get_pool

logger = get_logger("finance-api")

router = APIRouter(tags=["monitor"])

_LOG_COLUMNS = """
    log_id, request_id, channel, redelivered, retry_attempt, idempotency_enabled,
    action_result, error_detail, sent_at, received_at, processed_at,
    queue_wait_time_ms, processing_time_ms, e2e_latency_ms
"""

_INVOICE_COLUMNS = """
    invoice_id, request_id, student_id, student_name, semester, credits, amount,
    source_mode, status, sent_at, received_at, processed_at
"""


def _to_log_entry(row) -> FinanceLogEntry:
    return FinanceLogEntry(
        log_id=row["log_id"],
        request_id=row["request_id"],
        channel=IntegrationMode(row["channel"]),
        redelivered=row["redelivered"],
        retry_attempt=row["retry_attempt"],
        idempotency_enabled=row["idempotency_enabled"],
        action_result=FinanceProcessAction(row["action_result"]),
        error_detail=row["error_detail"],
        sent_at=row["sent_at"],
        received_at=row["received_at"],
        processed_at=row["processed_at"],
        queue_wait_time_ms=row["queue_wait_time_ms"],
        processing_time_ms=row["processing_time_ms"],
        e2e_latency_ms=row["e2e_latency_ms"],
    )


def _to_invoice_entry(row) -> FinanceInvoiceEntry:
    return FinanceInvoiceEntry(
        invoice_id=row["invoice_id"],
        request_id=row["request_id"],
        student_id=row["student_id"],
        student_name=row["student_name"],
        semester=row["semester"],
        credits=row["credits"],
        amount=row["amount"],
        source_mode=IntegrationMode(row["source_mode"]),
        status=row["status"],
        sent_at=row["sent_at"],
        received_at=row["received_at"],
        processed_at=row["processed_at"],
    )


@router.get("/api/logs", response_model=FinanceLogsOverviewResponse)
async def list_logs(
    limit: int = Query(default=100, ge=1, le=1000),
    request_id: UUID | None = Query(default=None),
    action_result: FinanceProcessAction | None = Query(default=None),
    pool: Pool = Depends(get_pool),
) -> FinanceLogsOverviewResponse:
    clauses: list[str] = []
    params: list[object] = []
    if request_id is not None:
        params.append(request_id)
        clauses.append(f"request_id = ${len(params)}")
    if action_result is not None:
        params.append(action_result.value)
        clauses.append(f"action_result = ${len(params)}")
    where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(limit)

    rows = await pool.fetch(
        f"SELECT {_LOG_COLUMNS} FROM finance_processing_logs{where} "
        f"ORDER BY processed_at DESC, log_id DESC LIMIT ${len(params)}",
        *params,
    )
    invoice_count = await pool.fetchval("SELECT COUNT(*) FROM tuition_invoices")
    return FinanceLogsOverviewResponse(
        logs=[_to_log_entry(row) for row in rows],
        invoice_count=int(invoice_count or 0),
    )


@router.get("/api/invoices", response_model=list[FinanceInvoiceEntry])
async def list_invoices(
    limit: int = Query(default=100, ge=1, le=1000),
    request_id: UUID | None = Query(default=None),
    student_id: str | None = Query(default=None, max_length=32),
    source_mode: IntegrationMode | None = Query(default=None),
    pool: Pool = Depends(get_pool),
) -> list[FinanceInvoiceEntry]:
    clauses: list[str] = []
    params: list[object] = []
    if request_id is not None:
        params.append(request_id)
        clauses.append(f"request_id = ${len(params)}")
    if student_id is not None:
        params.append(student_id)
        clauses.append(f"student_id = ${len(params)}")
    if source_mode is not None:
        params.append(source_mode.value)
        clauses.append(f"source_mode = ${len(params)}")
    where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(limit)

    rows = await pool.fetch(
        f"SELECT {_INVOICE_COLUMNS} FROM tuition_invoices{where} "
        f"ORDER BY processed_at DESC, invoice_id DESC LIMIT ${len(params)}",
        *params,
    )
    return [_to_invoice_entry(row) for row in rows]


@router.post("/api/reset", response_model=ResetSummaryResponse)
async def reset_finance_state(pool: Pool = Depends(get_pool)) -> ResetSummaryResponse:
    """Clear Finance DB tables/config only; RabbitMQ purge stays on Academic /monitor/reset."""
    token = set_request_id("finance-reset")
    try:
        async with pool.acquire() as conn:
            async with conn.transaction():
                cleared = await conn.fetchval(
                    """
                    SELECT
                        (SELECT COUNT(*) FROM tuition_invoices)
                      + (SELECT COUNT(*) FROM finance_processing_logs)
                      + (SELECT COUNT(*) FROM processed_requests)
                    """
                )
                await conn.execute(
                    "TRUNCATE TABLE tuition_invoices, processed_requests, "
                    "finance_processing_logs RESTART IDENTITY"
                )
                await conn.execute(
                    """
                    UPDATE finance_runtime_config
                    SET artificial_delay_ms = 300,
                        simulate_crash_before_ack = FALSE,
                        idempotency_enabled = TRUE,
                        simulate_transient_db_error = FALSE,
                        updated_at = NOW()
                    WHERE id = 1
                    """
                )
        logger.info(
            "finance state reset",
            extra={
                "event": "FINANCE_STATE_RESET",
                "cleared_rows": int(cleared or 0),
            },
        )
        return ResetSummaryResponse(
            service="finance-api",
            cleared_rows=int(cleared or 0),
            config_reset=True,
        )
    finally:
        reset_request_id(token)
