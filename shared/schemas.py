"""Shared Pydantic v2 API and AMQP message contracts (G1-05)."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, PlainSerializer


def _ensure_utc(value: datetime | str) -> datetime:
    if isinstance(value, str):
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    elif isinstance(value, datetime):
        parsed = value
    else:
        raise ValueError(f"Expected datetime or ISO-8601 string, got {type(value)!r}")

    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _serialize_utc_ms(value: datetime) -> str:
    utc_dt = _ensure_utc(value)
    return utc_dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{utc_dt.microsecond // 1000:03d}Z"


UtcDatetime = Annotated[
    datetime,
    BeforeValidator(_ensure_utc),
    PlainSerializer(_serialize_utc_ms, return_type=str, when_used="json"),
]


class IntegrationMode(str, Enum):
    SYNC = "SYNC"
    ASYNC = "ASYNC"


class AcademicRequestStatus(str, Enum):
    PENDING = "PENDING"
    COMPLETED = "COMPLETED"
    QUEUED = "QUEUED"
    TIMEOUT = "TIMEOUT"
    CONNECTION_REFUSED = "CONNECTION_REFUSED"
    HTTP_4XX = "HTTP_4XX"
    HTTP_5XX = "HTTP_5XX"
    PUBLISH_FAILED = "PUBLISH_FAILED"


class FinanceProcessAction(str, Enum):
    PROCESSED = "PROCESSED"
    DUPLICATE_SKIPPED = "DUPLICATE_SKIPPED"
    VALIDATION_REJECTED = "VALIDATION_REJECTED"
    TRANSIENT_RETRY = "TRANSIENT_RETRY"
    CRASH_BEFORE_ACK = "CRASH_BEFORE_ACK"


class TuitionCreateRequest(BaseModel):
    """Client/Dashboard payload sent to Academic Sync or Async endpoints.

    Note: Business-level poison values (e.g., negative amount or blank student_id)
    are intentionally allowed through Academic schema parsing so Scenario 7 (G4-10)
    can inject poison messages into RabbitMQ/Finance for DLQ & HTTP 400 verification.
    """

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "student_id": "B22DCCN001",
                "student_name": "Nguyen Van An",
                "semester": "2026-1",
                "credits": 18,
                "amount": "9900000.00",
                "sync_retry": None,
            }
        }
    )

    student_id: str = Field(
        default="",
        max_length=32,
        description="Student identifier (defaults to empty string when omitted to allow Scenario 7 poison test)",
    )
    student_name: str = Field(default="Nguyen Van An", max_length=120, description="Student full name")
    semester: str = Field(default="2026-1", max_length=20, description="Academic semester code")
    credits: int = Field(default=15, description="Registered credit count")
    amount: Decimal = Field(max_digits=14, decimal_places=2, description="Tuition amount in VND")
    sync_retry: bool | None = Field(
        default=None,
        description="Optional per-request override for synchronous retry (CHK-13)",
    )


class TuitionMessagePayload(BaseModel):
    """Canonical payload sent from Academic to Finance over both REST and RabbitMQ."""

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "request_id": "2c5f9b48-4f41-4a0d-9d4c-3f02b9f01a11",
                "student_id": "B22DCCN001",
                "student_name": "Nguyen Van An",
                "semester": "2026-1",
                "credits": 18,
                "amount": "9900000.00",
                "sent_at": "2026-12-03T08:30:45.125Z",
            }
        }
    )

    request_id: UUID
    student_id: str
    student_name: str
    semester: str
    credits: int
    amount: Decimal
    sent_at: UtcDatetime


class FinanceSyncResponse(BaseModel):
    """Synchronous response returned by Finance API (POST /api/tuition)."""

    request_id: UUID
    invoice_id: int | None = None
    status: str = "CREATED"
    action_result: FinanceProcessAction = FinanceProcessAction.PROCESSED
    received_at: UtcDatetime
    processed_at: UtcDatetime
    processing_time_ms: float
    e2e_latency_ms: float


class AcademicTuitionResponse(BaseModel):
    """Unified response returned by Academic Service for both Sync and Async endpoints."""

    request_id: UUID
    mode: IntegrationMode
    status: AcademicRequestStatus
    sent_at: UtcDatetime
    response_received_at: UtcDatetime | None = None
    broker_confirmed_at: UtcDatetime | None = None
    api_response_time_ms: float
    retry_count: int = 0
    finance_result: FinanceSyncResponse | None = None
    error_code: str | None = None
    error_message: str | None = None


class AcademicRuntimeConfig(BaseModel):
    """Runtime configuration persisted in academic_db.academic_runtime_config."""

    sync_retry_enabled: bool = False
    sync_max_retries: int = Field(default=2, ge=0, le=5)
    sync_timeout_sec: float = Field(default=3.0, gt=0.1, le=30.0)


class AcademicRuntimeConfigPatch(BaseModel):
    sync_retry_enabled: bool | None = None
    sync_max_retries: int | None = Field(default=None, ge=0, le=5)
    sync_timeout_sec: float | None = Field(default=None, gt=0.1, le=30.0)


class FinanceRuntimeConfig(BaseModel):
    """Runtime configuration persisted in finance_db.finance_runtime_config."""

    artificial_delay_ms: int = Field(default=300, ge=0, le=15000)
    simulate_crash_before_ack: bool = False
    idempotency_enabled: bool = True
    simulate_transient_db_error: bool = False


class FinanceRuntimeConfigPatch(BaseModel):
    artificial_delay_ms: int | None = Field(default=None, ge=0, le=15000)
    simulate_crash_before_ack: bool | None = None
    idempotency_enabled: bool | None = None
    simulate_transient_db_error: bool | None = None


class HealthResponse(BaseModel):
    status: str = "healthy"
    service: str
    timestamp: UtcDatetime


class FinanceLogEntry(BaseModel):
    """Single row from finance_db.finance_processing_logs exposed by GET /api/logs."""

    log_id: int | None = None
    request_id: UUID
    channel: IntegrationMode
    redelivered: bool = False
    retry_attempt: int = 0
    idempotency_enabled: bool = True
    action_result: FinanceProcessAction
    error_detail: str | None = None
    sent_at: UtcDatetime | None = None
    received_at: UtcDatetime
    processed_at: UtcDatetime
    queue_wait_time_ms: float | None = None
    processing_time_ms: float
    e2e_latency_ms: float | None = None


class FinanceLogsOverviewResponse(BaseModel):
    """Canonical payload returned by Finance GET /api/logs for /monitor/overview."""

    logs: list[FinanceLogEntry] = Field(default_factory=list)
    invoice_count: int = 0


class FinanceInvoiceEntry(BaseModel):
    """Single row from finance_db.tuition_invoices exposed by GET /api/invoices."""

    invoice_id: int
    request_id: UUID
    student_id: str
    student_name: str
    semester: str
    credits: int
    amount: Decimal
    source_mode: IntegrationMode
    status: str
    sent_at: UtcDatetime
    received_at: UtcDatetime
    processed_at: UtcDatetime


class ResetSummaryResponse(BaseModel):
    """Canonical response returned by POST /academic/internal/reset and POST /api/reset."""

    service: str
    cleared_rows: int = 0
    config_reset: bool = True

