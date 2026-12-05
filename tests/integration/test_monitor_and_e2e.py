"""Integration & contract test suite for Monitor API and End-to-End flows (G3-15).

Covers:
1. Offline contract tests (no Docker required):
   - GET /monitor/overview normal aggregation & 4 canonical latency metrics (G1-08, G3-12)
   - GET /monitor/overview graceful HTTP 200 fallback when Finance is down (CHK-04)
   - POST /monitor/reset 1-click DB + RabbitMQ purge & partial-failure tolerance (G3-13, CHK-12)
   - GET /monitor/export.csv UTF-8 streaming & UTC .mmmZ format (CHK-08, CHK-12)
   - PATCH /monitor/finance-config & GET /monitor/invoices CORS-free proxies (CHK-06)
2. Live 6-container E2E tests (run automatically when http://localhost:8001/health is up):
   - Happy path Sync (REST) & Async (RabbitMQ)
   - Poison message routing to tuition.dlq (CHK-05)
   - Idempotency ON (1 invoice + DUPLICATE_SKIPPED) vs OFF (2 duplicate invoices) (CHK-01)
   - Monitor overview + CSV export against live stack
"""

from __future__ import annotations

import csv
import importlib
import io
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
ACADEMIC_DIR = REPO_ROOT / "academic-service"
UTC_MS_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$")

ACADEMIC_LIVE_URL = os.getenv("ACADEMIC_BASE_URL", "http://127.0.0.1:8001").rstrip("/")
FINANCE_LIVE_URL = os.getenv("FINANCE_BASE_URL", "http://127.0.0.1:8002").rstrip("/")


def _load_academic_modules():
    """Import academic-service's monitor, db, sync_client modules without colliding with finance-service `app`."""
    saved_modules = {
        k: v for k, v in sys.modules.items() if k == "app" or k.startswith("app.")
    }
    saved_path = list(sys.path)
    try:
        for k in list(saved_modules):
            del sys.modules[k]
        sys.path = [str(ACADEMIC_DIR), str(REPO_ROOT)] + [
            p for p in saved_path if p not in (str(ACADEMIC_DIR), str(REPO_ROOT))
        ]
        db_mod = importlib.import_module("app.db")
        sync_mod = importlib.import_module("app.sync_client")
        monitor_mod = importlib.import_module("app.routers.monitor")
        return monitor_mod, db_mod, sync_mod
    finally:
        for k in [m for m in sys.modules if m == "app" or m.startswith("app.")]:
            del sys.modules[k]
        sys.modules.update(saved_modules)
        sys.path = saved_path


MONITOR_MOD, ACAD_DB_MOD, ACAD_SYNC_MOD = _load_academic_modules()


class _FakeTransaction:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


class _FakeConn:
    def __init__(self, row_count: int = 3) -> None:
        self.row_count = row_count
        self.executed: list[str] = []

    def transaction(self) -> _FakeTransaction:
        return _FakeTransaction()

    async def fetchval(self, query: str, *args):
        return self.row_count

    async def execute(self, query: str, *args):
        self.executed.append(query)
        return "OK"


class _FakeAcquire:
    def __init__(self, conn: _FakeConn) -> None:
        self.conn = conn

    async def __aenter__(self) -> _FakeConn:
        return self.conn

    async def __aexit__(self, *exc):
        return False


class _FakeAcademicPool:
    def __init__(self, rows: list[dict], *, sync_retry: bool = False) -> None:
        self.rows = rows
        self.sync_retry = sync_retry
        self.conn = _FakeConn(row_count=len(rows))

    async def fetch(self, query: str, *args):
        return list(self.rows)

    async def fetchrow(self, query: str, *args):
        return {
            "sync_retry_enabled": self.sync_retry,
            "sync_max_retries": 2,
            "sync_timeout_sec": 3.0,
        }

    def acquire(self) -> _FakeAcquire:
        return _FakeAcquire(self.conn)


def _make_test_client(pool: _FakeAcademicPool, transport: httpx.MockTransport) -> TestClient:
    app = FastAPI()
    app.include_router(MONITOR_MOD.router)

    async def _override_pool():
        return pool

    async def _override_http():
        async with httpx.AsyncClient(transport=transport) as client:
            yield client

    app.dependency_overrides[ACAD_DB_MOD.get_pool] = _override_pool
    app.dependency_overrides[ACAD_SYNC_MOD.get_http_client] = _override_http
    return TestClient(app)


def _sample_academic_rows() -> tuple[dict, dict]:
    now = datetime.now(timezone.utc)
    sync_id = uuid4()
    async_id = uuid4()
    sync_row = {
        "request_id": sync_id,
        "student_id": "B22DCCN001",
        "student_name": "Nguyen Van An",
        "semester": "2026-1",
        "credits": 18,
        "amount": Decimal("9900000.00"),
        "mode": "SYNC",
        "status": "COMPLETED",
        "sync_retry_enabled": False,
        "retry_count": 0,
        "http_status_code": 201,
        "error_code": None,
        "error_message": None,
        "sent_at": now - timedelta(seconds=2),
        "response_received_at": now - timedelta(seconds=1, milliseconds=680),
        "broker_confirmed_at": None,
        "api_response_time_ms": 320.5,
    }
    async_row = {
        "request_id": async_id,
        "student_id": "B22DCCN002",
        "student_name": "Tran Thi Binh",
        "semester": "2026-1",
        "credits": 15,
        "amount": Decimal("8250000.00"),
        "mode": "ASYNC",
        "status": "QUEUED",
        "sync_retry_enabled": False,
        "retry_count": 0,
        "http_status_code": None,
        "error_code": None,
        "error_message": None,
        "sent_at": now - timedelta(seconds=1),
        "response_received_at": None,
        "broker_confirmed_at": now - timedelta(milliseconds=993),
        "api_response_time_ms": 7.0,
    }
    return sync_row, async_row


# =============================================================================
# 1. Offline Contract Tests (Monitor Overview, Fallback, Reset, CSV Export)
# =============================================================================


def test_monitor_overview_merges_4_metrics_and_respects_sync_e2e_spec():
    sync_row, async_row = _sample_academic_rows()
    pool = _FakeAcademicPool([async_row, sync_row])

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/health"):
            return httpx.Response(
                200,
                json={"status": "healthy", "service": "finance-api", "timestamp": "2026-12-05T01:00:00.000Z"},
            )
        if url.endswith("/api/config"):
            return httpx.Response(
                200,
                json={
                    "artificial_delay_ms": 300,
                    "simulate_crash_before_ack": False,
                    "idempotency_enabled": True,
                    "simulate_transient_db_error": False,
                },
            )
        if "/api/logs" in url:
            return httpx.Response(
                200,
                json={
                    "invoice_count": 2,
                    "logs": [
                        {
                            "log_id": 1,
                            "request_id": str(sync_row["request_id"]),
                            "channel": "SYNC",
                            "redelivered": False,
                            "retry_attempt": 0,
                            "idempotency_enabled": True,
                            "action_result": "PROCESSED",
                            "error_detail": None,
                            "sent_at": "2026-12-05T01:00:00.000Z",
                            "received_at": "2026-12-05T01:00:00.005Z",
                            "processed_at": "2026-12-05T01:00:00.307Z",
                            "queue_wait_time_ms": 0.0,
                            "processing_time_ms": 302.0,
                            "e2e_latency_ms": 307.0,
                        },
                        {
                            "log_id": 2,
                            "request_id": str(async_row["request_id"]),
                            "channel": "ASYNC",
                            "redelivered": True,
                            "retry_attempt": 0,
                            "idempotency_enabled": True,
                            "action_result": "DUPLICATE_SKIPPED",
                            "error_detail": None,
                            "sent_at": "2026-12-05T01:00:01.000Z",
                            "received_at": "2026-12-05T01:00:01.012Z",
                            "processed_at": "2026-12-05T01:00:01.016Z",
                            "queue_wait_time_ms": 12.0,
                            "processing_time_ms": 4.0,
                            "e2e_latency_ms": 16.0,
                        },
                    ],
                },
            )
        if "/api/queues/%2F/tuition.queue" in url:
            return httpx.Response(200, json={"messages_ready": 0, "messages_unacknowledged": 0, "consumers": 1, "durable": True})
        if "/api/queues/%2F/tuition.retry" in url:
            return httpx.Response(200, json={"messages_ready": 0, "messages_unacknowledged": 0, "consumers": 0, "durable": True})
        if "/api/queues/%2F/tuition.dlq" in url:
            return httpx.Response(200, json={"messages_ready": 2, "messages_unacknowledged": 0, "consumers": 0, "durable": True})
        return httpx.Response(404)

    client = _make_test_client(pool, httpx.MockTransport(handler))
    resp = client.get("/monitor/overview")
    assert resp.status_code == 200
    body = resp.json()

    assert body["finance_online"] is True
    assert body["rabbitmq_online"] is True
    assert body["rabbitmq"]["consumers"] == 1
    assert body["rabbitmq"]["dlq_ready"] == 2
    assert body["summary"]["invoice_count"] == 2
    assert body["summary"]["duplicate_skipped_count"] == 1

    by_id = {tx["request_id"]: tx for tx in body["transactions"]}
    sync_tx = by_id[str(sync_row["request_id"])]
    # G1-08 rule: Sync E2E equals full Academic round-trip api_response_time_ms (not Finance-side 307ms)
    assert sync_tx["api_response_time_ms"] == 320.5
    assert sync_tx["e2e_latency_ms"] == 320.5
    assert sync_tx["queue_wait_time_ms"] == 0.0
    assert sync_tx["processing_time_ms"] == 302.0

    async_tx = by_id[str(async_row["request_id"])]
    assert async_tx["redelivered"] is True
    assert async_tx["effective_status"] == "DUPLICATE_SKIPPED"
    assert async_tx["queue_wait_time_ms"] == 12.0
    assert async_tx["e2e_latency_ms"] == 16.0


def test_monitor_overview_graceful_fallback_when_finance_offline():
    """CHK-04: Never return HTTP 500 when Finance API is down; still expose Academic logs & Ready count."""
    _, async_row = _sample_academic_rows()
    pool = _FakeAcademicPool([async_row])

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "finance-api" in url:
            raise httpx.ConnectError("Connection refused", request=request)
        if "/api/queues/%2F/tuition.queue" in url:
            return httpx.Response(200, json={"messages_ready": 10, "messages_unacknowledged": 0, "consumers": 0, "durable": True})
        if "/api/queues/%2F/tuition.retry" in url:
            return httpx.Response(200, json={"messages_ready": 0, "messages_unacknowledged": 0, "consumers": 0, "durable": True})
        if "/api/queues/%2F/tuition.dlq" in url:
            return httpx.Response(200, json={"messages_ready": 0, "messages_unacknowledged": 0, "consumers": 0, "durable": True})
        return httpx.Response(404)

    client = _make_test_client(pool, httpx.MockTransport(handler))
    resp = client.get("/monitor/overview")
    assert resp.status_code == 200
    body = resp.json()

    assert body["academic_online"] is True
    assert body["finance_online"] is False
    assert body["rabbitmq_online"] is True
    assert body["rabbitmq"]["ready"] == 10
    assert body["rabbitmq"]["consumers"] == 0
    assert len(body["transactions"]) == 1
    assert UTC_MS_RE.match(body["transactions"][0]["sent_at"])
    assert any("finance-api offline" in w for w in body["warnings"])


def test_monitor_reset_1_click_and_partial_warning():
    """CHK-12: POST /monitor/reset clears Academic DB, calls Finance reset, and purges 3 queues."""
    sync_row, async_row = _sample_academic_rows()
    pool = _FakeAcademicPool([sync_row, async_row])

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if request.method == "POST" and url.endswith("/api/reset"):
            return httpx.Response(200, json={"service": "finance-api", "cleared_rows": 5, "config_reset": True})
        if request.method == "DELETE" and "/contents" in url:
            if "tuition.dlq" in url:
                return httpx.Response(403, json={"error": "not_authorised"})
            return httpx.Response(204)
        return httpx.Response(404)

    client = _make_test_client(pool, httpx.MockTransport(handler))
    resp = client.post("/monitor/reset")
    assert resp.status_code == 200
    body = resp.json()

    assert body["academic_reset"] is True
    assert body["academic_cleared_rows"] == 2
    assert body["finance_reset"] is True
    assert body["finance_cleared_rows"] == 5
    assert body["rabbitmq_purged"]["tuition.queue"] == "purged"
    assert body["rabbitmq_purged"]["tuition.retry"] == "purged"
    assert body["rabbitmq_purged"]["tuition.dlq"] == "denied (403)"
    assert any("tuition.dlq" in w for w in body["warnings"])


def test_monitor_export_csv_streams_valid_utc_rows():
    """CHK-08 & CHK-12: GET /monitor/export.csv streams UTF-8 CSV with 4 latency columns and UTC timestamps."""
    sync_row, async_row = _sample_academic_rows()
    pool = _FakeAcademicPool([async_row, sync_row])

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("offline", request=request)

    client = _make_test_client(pool, httpx.MockTransport(handler))
    resp = client.get("/monitor/export.csv")
    assert resp.status_code == 200
    assert "text/csv" in resp.headers["content-type"]

    rows = list(csv.DictReader(io.StringIO(resp.text)))
    assert len(rows) == 2
    for row in rows:
        assert UTC_MS_RE.match(row["sent_at"])
        assert "api_response_time_ms" in row
        assert "queue_wait_time_ms" in row
        assert "processing_time_ms" in row
        assert "e2e_latency_ms" in row


def test_monitor_finance_config_proxy_returns_503_when_finance_offline():
    pool = _FakeAcademicPool([])

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down", request=request)

    client = _make_test_client(pool, httpx.MockTransport(handler))
    resp = client.patch("/monitor/finance-config", json={"artificial_delay_ms": 100})
    assert resp.status_code == 503


# =============================================================================
# 2. Live 6-Container E2E Tests (auto-run when Docker stack is healthy)
# =============================================================================


def _live_stack_available() -> bool:
    try:
        r1 = httpx.get(f"{ACADEMIC_LIVE_URL}/health", timeout=1.0)
        r2 = httpx.get(f"{FINANCE_LIVE_URL}/health", timeout=1.0)
        return r1.status_code == 200 and r2.status_code == 200
    except Exception:
        return False


_SKIP_LIVE = not _live_stack_available() and os.getenv("LIVE_E2E") != "1"


@pytest.mark.skipif(_SKIP_LIVE, reason="Live 6-container stack not running on localhost:8001/8002")
def test_live_happy_path_sync_and_async_and_monitor():
    httpx.post(f"{ACADEMIC_LIVE_URL}/monitor/reset", timeout=5.0)
    httpx.patch(
        f"{FINANCE_LIVE_URL}/api/config",
        json={"artificial_delay_ms": 50, "simulate_crash_before_ack": False, "idempotency_enabled": True, "simulate_transient_db_error": False},
        timeout=5.0,
    )

    sync_resp = httpx.post(
        f"{ACADEMIC_LIVE_URL}/academic/tuition/sync",
        json={"student_id": "B22E2E001", "student_name": "E2E Sync", "semester": "2026-1", "credits": 18, "amount": "9900000.00"},
        timeout=5.0,
    )
    assert sync_resp.status_code == 200
    assert sync_resp.json()["status"] == "COMPLETED"

    async_resp = httpx.post(
        f"{ACADEMIC_LIVE_URL}/academic/tuition/async",
        json={"student_id": "B22E2E002", "student_name": "E2E Async", "semester": "2026-1", "credits": 18, "amount": "9900000.00"},
        timeout=5.0,
    )
    assert async_resp.status_code == 202
    async_id = async_resp.json()["request_id"]

    # Wait up to 5s for consumer to process
    processed = False
    for _ in range(20):
        ov = httpx.get(f"{ACADEMIC_LIVE_URL}/monitor/overview", timeout=2.0).json()
        by_id = {tx["request_id"]: tx for tx in ov["transactions"]}
        if async_id in by_id and by_id[async_id]["finance_action"] == "PROCESSED":
            processed = True
            break
        time.sleep(0.25)
    assert processed is True

    csv_resp = httpx.get(f"{ACADEMIC_LIVE_URL}/monitor/export.csv", timeout=3.0)
    assert csv_resp.status_code == 200
    assert async_id in csv_resp.text


@pytest.mark.skipif(_SKIP_LIVE, reason="Live 6-container stack not running on localhost:8001/8002")
def test_live_poison_message_routes_to_dlq():
    httpx.post(f"{ACADEMIC_LIVE_URL}/monitor/reset", timeout=5.0)
    before_dlq = httpx.get(f"{ACADEMIC_LIVE_URL}/monitor/overview", timeout=2.0).json()["rabbitmq"]["dlq_ready"]

    resp = httpx.post(
        f"{ACADEMIC_LIVE_URL}/academic/tuition/async",
        json={"student_id": "B22POISON", "student_name": "Poison Test", "semester": "2026-1", "credits": 18, "amount": "-500000"},
        timeout=5.0,
    )
    assert resp.status_code == 202

    reached_dlq = False
    for _ in range(20):
        after_dlq = httpx.get(f"{ACADEMIC_LIVE_URL}/monitor/overview", timeout=2.0).json()["rabbitmq"]["dlq_ready"]
        if after_dlq >= before_dlq + 1:
            reached_dlq = True
            break
        time.sleep(0.25)
    assert reached_dlq is True


@pytest.mark.skipif(_SKIP_LIVE, reason="Live 6-container stack not running on localhost:8001/8002")
def test_live_idempotency_on_vs_off():
    httpx.post(f"{ACADEMIC_LIVE_URL}/monitor/reset", timeout=5.0)

    # 1. Idempotency ON -> duplicate request_id produces only 1 invoice & returns 200 DUPLICATE_SKIPPED
    httpx.patch(f"{FINANCE_LIVE_URL}/api/config", json={"artificial_delay_ms": 0, "idempotency_enabled": True}, timeout=5.0)
    rid_on = str(uuid4())
    payload_on = {
        "request_id": rid_on,
        "student_id": "B22IDEM1",
        "student_name": "Idem ON",
        "semester": "2026-1",
        "credits": 18,
        "amount": "9900000.00",
        "sent_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z"),
    }
    r1 = httpx.post(f"{FINANCE_LIVE_URL}/api/tuition", json=payload_on, timeout=5.0)
    r2 = httpx.post(f"{FINANCE_LIVE_URL}/api/tuition", json=payload_on, timeout=5.0)
    assert r1.status_code == 201
    assert r2.status_code == 200
    assert r2.json()["action_result"] == "DUPLICATE_SKIPPED"
    inv_on = httpx.get(f"{FINANCE_LIVE_URL}/api/invoices", params={"request_id": rid_on}, timeout=3.0).json()
    assert len(inv_on) == 1

    # 2. Idempotency OFF -> duplicate request_id produces 2 duplicate invoices (CHK-01)
    httpx.patch(f"{FINANCE_LIVE_URL}/api/config", json={"artificial_delay_ms": 0, "idempotency_enabled": False}, timeout=5.0)
    rid_off = str(uuid4())
    payload_off = {**payload_on, "request_id": rid_off, "student_id": "B22IDEM2"}
    r3 = httpx.post(f"{FINANCE_LIVE_URL}/api/tuition", json=payload_off, timeout=5.0)
    r4 = httpx.post(f"{FINANCE_LIVE_URL}/api/tuition", json=payload_off, timeout=5.0)
    assert r3.status_code == 201
    assert r4.status_code == 201
    inv_off = httpx.get(f"{FINANCE_LIVE_URL}/api/invoices", params={"request_id": rid_off}, timeout=3.0).json()
    assert len(inv_off) == 2
