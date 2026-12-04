"""Contract tests for Finance GET /api/logs, GET /api/invoices, POST /api/reset."""

from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers import admin


def _now() -> datetime:
    return datetime.now(timezone.utc)


class FakeTransaction:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


class FakeConn:
    def __init__(self, cleared: int) -> None:
        self.cleared = cleared

    def transaction(self) -> FakeTransaction:
        return FakeTransaction()

    async def fetchval(self, query: str, *args):
        return self.cleared

    async def execute(self, query: str, *args):
        return "OK"


class FakeAcquire:
    def __init__(self, pool) -> None:
        self.pool = pool

    async def __aenter__(self) -> FakeConn:
        return FakeConn(self.pool.cleared)

    async def __aexit__(self, *exc):
        return False


class FakePool:
    def __init__(self, *, logs=(), invoices=(), invoice_count=0, cleared=0) -> None:
        self.logs = list(logs)
        self.invoices = list(invoices)
        self.invoice_count = invoice_count
        self.cleared = cleared
        self.fetch_queries: list[str] = []

    async def fetch(self, query: str, *args):
        self.fetch_queries.append(query)
        if "finance_processing_logs" in query:
            return self.logs
        if "tuition_invoices" in query:
            return self.invoices
        raise AssertionError(f"unexpected fetch: {query}")

    async def fetchval(self, query: str, *args):
        if "finance_processing_logs" in query:
            return self.cleared
        if "COUNT(*) FROM tuition_invoices" in query:
            return self.invoice_count
        return self.cleared

    def acquire(self) -> FakeAcquire:
        return FakeAcquire(self)


def _client(pool: FakePool) -> TestClient:
    app = FastAPI()
    app.include_router(admin.router)
    app.dependency_overrides[admin.get_pool] = lambda: pool
    return TestClient(app)


def _log_row() -> dict:
    now = _now()
    return {
        "log_id": 1,
        "request_id": uuid4(),
        "channel": "ASYNC",
        "redelivered": False,
        "retry_attempt": 0,
        "idempotency_enabled": True,
        "action_result": "PROCESSED",
        "error_detail": None,
        "sent_at": now,
        "received_at": now,
        "processed_at": now,
        "queue_wait_time_ms": 1.5,
        "processing_time_ms": 2.5,
        "e2e_latency_ms": 4.0,
    }


def _invoice_row() -> dict:
    now = _now()
    return {
        "invoice_id": 7,
        "request_id": uuid4(),
        "student_id": "B22DCCN001",
        "student_name": "Nguyen Van An",
        "semester": "2026-1",
        "credits": 18,
        "amount": Decimal("9900000.00"),
        "source_mode": "ASYNC",
        "status": "CREATED",
        "sent_at": now,
        "received_at": now,
        "processed_at": now,
    }


def test_logs_contract_and_invoice_count():
    with _client(FakePool(logs=[_log_row()], invoice_count=3)) as client:
        response = client.get("/api/logs", params={"limit": 10})

    assert response.status_code == 200
    body = response.json()
    assert body["invoice_count"] == 3
    assert body["logs"][0]["action_result"] == "PROCESSED"
    assert body["logs"][0]["channel"] == "ASYNC"


def test_logs_limit_is_bounded():
    with _client(FakePool()) as client:
        assert client.get("/api/logs", params={"limit": 0}).status_code == 422
        assert client.get("/api/logs", params={"limit": 1001}).status_code == 422


def test_invoices_contract_with_filters():
    pool = FakePool(invoices=[_invoice_row()])
    with _client(pool) as client:
        response = client.get(
            "/api/invoices",
            params={"limit": 5, "student_id": "B22DCCN001", "source_mode": "ASYNC"},
        )

    assert response.status_code == 200
    body = response.json()
    assert body[0]["invoice_id"] == 7
    assert body[0]["source_mode"] == "ASYNC"
    assert "student_id = $1" in pool.fetch_queries[0]
    assert "source_mode = $2" in pool.fetch_queries[0]


def test_reset_contract_clears_finance_only():
    pool = FakePool(cleared=5)
    with _client(pool) as client:
        response = client.post("/api/reset")

    assert response.status_code == 200
    assert response.json() == {
        "service": "finance-api",
        "cleared_rows": 5,
        "config_reset": True,
    }
