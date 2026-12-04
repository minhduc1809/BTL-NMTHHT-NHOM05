"""Finance idempotency, audit-row, and bounded retry behaviour (G3-09/G3-11)."""

import asyncio
import json
from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

import app.consumer as consumer
from app.processing import persist_invoice, record_error_outcome
from shared.logger import utc_now
from shared.schemas import FinanceRuntimeConfig, TuitionMessagePayload


class FakeConnection:
    def __init__(self, *, processed_conflict: bool = False) -> None:
        self.processed_conflict = processed_conflict
        self.calls: list[tuple[str, str, tuple]] = []

    async def fetchval(self, query: str, *args):
        self.calls.append(("fetchval", query, args))
        if "INSERT INTO processed_requests" in query:
            return None if self.processed_conflict else args[0]
        if "INSERT INTO tuition_invoices" in query:
            return 42
        raise AssertionError(f"unexpected fetchval: {query}")

    async def execute(self, query: str, *args):
        self.calls.append(("execute", query, args))
        return "INSERT 0 1"

    def queries_containing(self, needle: str) -> list[tuple]:
        return [call for call in self.calls if needle in call[1]]


def _payload(sent_at=None) -> TuitionMessagePayload:
    return TuitionMessagePayload(
        request_id=uuid4(),
        student_id="B22DCCN001",
        student_name="Nguyen Van An",
        semester="2026-1",
        credits=18,
        amount=Decimal("9900000.00"),
        sent_at=sent_at or (utc_now() - timedelta(milliseconds=50)),
    )


def test_idempotency_enabled_new_request_creates_one_invoice():
    conn = FakeConnection()
    payload = _payload()
    now = utc_now()

    result = asyncio.run(
        persist_invoice(
            conn,
            payload,
            idempotency_enabled=True,
            received_at=now,
            processed_at=now,
            channel="SYNC",
        )
    )

    assert result.duplicate_skipped is False
    assert result.invoice_id == 42
    assert len(conn.queries_containing("INSERT INTO processed_requests")) == 1
    assert len(conn.queries_containing("INSERT INTO tuition_invoices")) == 1
    log_insert = conn.queries_containing("INSERT INTO finance_processing_logs")[0]
    assert log_insert[2][5] == "PROCESSED"


def test_idempotency_duplicate_skips_invoice_and_logs_duplicate():
    conn = FakeConnection(processed_conflict=True)
    payload = _payload()
    now = utc_now()

    result = asyncio.run(
        persist_invoice(
            conn,
            payload,
            idempotency_enabled=True,
            received_at=now,
            processed_at=now,
            channel="ASYNC",
        )
    )

    assert result.duplicate_skipped is True
    assert result.invoice_id is None
    assert conn.queries_containing("INSERT INTO tuition_invoices") == []
    log_insert = conn.queries_containing("INSERT INTO finance_processing_logs")[0]
    assert log_insert[2][5] == "DUPLICATE_SKIPPED"


def test_idempotency_disabled_bypasses_lock_and_allows_duplicate_invoice():
    conn = FakeConnection(processed_conflict=True)
    payload = _payload()
    now = utc_now()

    result = asyncio.run(
        persist_invoice(
            conn,
            payload,
            idempotency_enabled=False,
            received_at=now,
            processed_at=now,
            channel="ASYNC",
        )
    )

    assert result.duplicate_skipped is False
    assert result.invoice_id == 42
    assert conn.queries_containing("INSERT INTO processed_requests") == []
    assert len(conn.queries_containing("INSERT INTO tuition_invoices")) == 1


def test_error_outcome_is_persisted_without_invoice():
    conn = FakeConnection()
    payload = _payload()
    now = utc_now()

    asyncio.run(
        record_error_outcome(
            conn,
            request_id=payload.request_id,
            action_result="VALIDATION_REJECTED",
            error_detail="amount must be > 0",
            channel="ASYNC",
            received_at=now,
            sent_at=payload.sent_at,
        )
    )

    assert conn.queries_containing("INSERT INTO tuition_invoices") == []
    log_insert = conn.queries_containing("INSERT INTO finance_processing_logs")[0]
    assert log_insert[2][5] == "VALIDATION_REJECTED"
    assert log_insert[2][6] == "amount must be > 0"


class FakeMessage:
    def __init__(self, body: bytes, headers: dict | None = None, redelivered=False):
        self.body = body
        self.headers = headers or {}
        self.redelivered = redelivered
        self.content_type = "application/json"
        self.message_id = None
        self.correlation_id = None


class FakeExchange:
    def __init__(self) -> None:
        self.published = []

    async def publish(self, message, routing_key, **kwargs):
        self.published.append((message, routing_key, kwargs))
        return True


class FakeChannel:
    def __init__(self) -> None:
        self.exchange = FakeExchange()

    async def get_exchange(self, name: str) -> FakeExchange:
        return self.exchange


def _body(**overrides) -> bytes:
    payload = {
        "request_id": str(uuid4()),
        "student_id": "B22DCCN001",
        "student_name": "Nguyen Van An",
        "semester": "2026-1",
        "credits": 18,
        "amount": "9900000.00",
        "sent_at": utc_now().isoformat(),
    }
    payload.update(overrides)
    return json.dumps(payload).encode("utf-8")


def test_retry_count_uses_x_death_expiration_entries():
    assert consumer._retry_count(FakeMessage(_body())) == 0
    message = FakeMessage(
        _body(),
        headers={
            "x-death": [
                {"reason": "expired", "queue": "tuition.retry", "count": 2},
                {"reason": "rejected", "queue": "tuition.queue", "count": 5},
                {"reason": "expired", "queue": "tuition.retry", "count": 1},
            ]
        },
    )
    assert consumer._retry_count(message) == 3


def test_retry_publish_is_persistent_and_confirmed():
    channel = FakeChannel()

    asyncio.run(consumer._publish_to_retry(channel, FakeMessage(_body())))

    message, routing_key, kwargs = channel.exchange.published[0]
    assert routing_key == "tuition.retry"
    assert message.delivery_mode == 2
    assert kwargs["mandatory"] is True


def _patch_transient(monkeypatch):
    published = []
    recorded = []

    monkeypatch.setattr(consumer, "get_pool", lambda: object())

    async def fake_config(_pool):
        return FinanceRuntimeConfig(simulate_transient_db_error=True)

    async def fake_publish(_channel, message):
        published.append(message)

    async def fake_record(_payload, **kwargs):
        recorded.append(kwargs)

    monkeypatch.setattr(consumer, "get_runtime_config", fake_config)
    monkeypatch.setattr(consumer, "_publish_to_retry", fake_publish)
    monkeypatch.setattr(consumer, "_record_error", fake_record)
    return published, recorded


def test_transient_error_retries_until_three_expirations(monkeypatch):
    published, recorded = _patch_transient(monkeypatch)

    action = asyncio.run(
        consumer.handle_message(FakeMessage(_body()), FakeChannel())
    )
    assert action == "retry"
    assert len(published) == 1
    assert recorded[0]["action_result"] == "TRANSIENT_RETRY"

    exhausted = FakeMessage(
        _body(),
        headers={"x-death": [{"reason": "expired", "queue": "tuition.retry", "count": 3}]},
    )
    action = asyncio.run(consumer.handle_message(exhausted, FakeChannel()))
    assert action == "dlq"
    assert len(published) == 1  # no further republish once bounded counter is exhausted


def test_poison_message_goes_to_dlq_with_audit(monkeypatch):
    recorded = []

    async def fake_record(_payload, **kwargs):
        recorded.append(kwargs)

    monkeypatch.setattr(consumer, "_record_error", fake_record)

    action = asyncio.run(
        consumer.handle_message(FakeMessage(_body(amount="-500000")), FakeChannel())
    )

    assert action == "dlq"
    assert recorded[0]["action_result"] == "VALIDATION_REJECTED"


class _Tx:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


class _Conn:
    def transaction(self):
        return _Tx()


class _PoolCtx:
    async def __aenter__(self):
        return _Conn()

    async def __aexit__(self, *exc):
        return False


class _Pool:
    def acquire(self):
        return _PoolCtx()


def test_retry_publish_success_returns_none(monkeypatch):
    async def fake_publish(channel, message):
        return None

    monkeypatch.setattr(consumer, "_publish_to_retry", fake_publish)
    assert (
        asyncio.run(consumer._try_publish_retry(FakeChannel(), FakeMessage(_body())))
        is None
    )


def test_retry_publish_failure_is_not_treated_as_success(monkeypatch):
    async def boom(channel, message):
        raise RuntimeError("broker unavailable")

    monkeypatch.setattr(consumer, "_publish_to_retry", boom)
    error = asyncio.run(
        consumer._try_publish_retry(FakeChannel(), FakeMessage(_body()))
    )
    assert isinstance(error, RuntimeError)


def test_transient_publish_failure_routes_original_to_dlq(monkeypatch):
    recorded = []

    async def fake_publish(channel, message):
        raise RuntimeError("unroutable")

    async def fake_config(_pool):
        return FinanceRuntimeConfig(simulate_transient_db_error=True)

    async def fake_record(_payload, **kwargs):
        recorded.append(kwargs)

    monkeypatch.setattr(consumer, "get_pool", lambda: object())
    monkeypatch.setattr(consumer, "_publish_to_retry", fake_publish)
    monkeypatch.setattr(consumer, "get_runtime_config", fake_config)
    monkeypatch.setattr(consumer, "_record_error", fake_record)

    action = asyncio.run(consumer.handle_message(FakeMessage(_body()), FakeChannel()))

    assert action == "dlq"
    assert recorded[0]["action_result"] == "TRANSIENT_RETRY"
    assert "retry publish failed" in recorded[0]["error_detail"]


def test_malformed_message_uses_amqp_uuid_for_audit(monkeypatch):
    recorded = []

    async def fake_record(conn, **kwargs):
        recorded.append(kwargs)

    monkeypatch.setattr(consumer, "get_pool", lambda: _Pool())
    monkeypatch.setattr(consumer, "record_error_outcome", fake_record)

    request_id = uuid4()
    message = FakeMessage(b"{not valid json")
    message.correlation_id = str(request_id)

    action = asyncio.run(consumer.handle_message(message, FakeChannel()))

    assert action == "dlq"
    assert recorded[0]["request_id"] == request_id
    assert recorded[0]["action_result"] == "VALIDATION_REJECTED"


def test_malformed_message_without_uuid_skips_db_audit(monkeypatch):
    recorded = []

    async def fake_record(conn, **kwargs):
        recorded.append(kwargs)

    monkeypatch.setattr(consumer, "get_pool", lambda: _Pool())
    monkeypatch.setattr(consumer, "record_error_outcome", fake_record)

    action = asyncio.run(
        consumer.handle_message(FakeMessage(b"{not valid json"), FakeChannel())
    )

    assert action == "dlq"
    assert recorded == []
