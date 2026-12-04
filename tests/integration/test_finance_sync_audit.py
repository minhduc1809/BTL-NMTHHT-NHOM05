"""Sync validation/transient audit rows and request-id context (G3-07 follow-up)."""

import asyncio
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi import HTTPException

import app.routers.tuition as tuition
from shared.logger import get_request_id
from shared.schemas import FinanceRuntimeConfig, TuitionMessagePayload


class _FakeTx:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


class _FakeConn:
    def transaction(self):
        return _FakeTx()


class _FakeAcquire:
    async def __aenter__(self):
        return _FakeConn()

    async def __aexit__(self, *exc):
        return False


class _FakePool:
    def acquire(self):
        return _FakeAcquire()


def _payload(**overrides) -> TuitionMessagePayload:
    data = dict(
        request_id=uuid4(),
        student_id="B22DCCN001",
        student_name="Nguyen Van An",
        semester="2026-1",
        credits=18,
        amount=Decimal("9900000.00"),
        sent_at="2026-12-04T00:00:00.000Z",
    )
    data.update(overrides)
    return TuitionMessagePayload(**data)


def test_sync_validation_persists_audit_and_returns_400(monkeypatch):
    recorded = []

    async def fake_record(conn, **kwargs):
        recorded.append(kwargs)

    monkeypatch.setattr(tuition, "record_error_outcome", fake_record)

    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(
            tuition.create_tuition(_payload(amount=Decimal("-500000")), _FakePool())
        )

    assert exc_info.value.status_code == 400
    assert recorded[0]["action_result"] == "VALIDATION_REJECTED"
    assert recorded[0]["channel"] == "SYNC"


def test_sync_transient_persists_audit_and_returns_503(monkeypatch):
    recorded = []

    async def fake_record(conn, **kwargs):
        recorded.append(kwargs)

    async def fake_config(_pool):
        return FinanceRuntimeConfig(simulate_transient_db_error=True)

    monkeypatch.setattr(tuition, "record_error_outcome", fake_record)
    monkeypatch.setattr(tuition, "get_runtime_config", fake_config)

    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(tuition.create_tuition(_payload(), _FakePool()))

    assert exc_info.value.status_code == 503
    assert recorded[0]["action_result"] == "TRANSIENT_RETRY"


def test_sync_route_resets_request_id_context(monkeypatch):
    async def fake_record(conn, **kwargs):
        return None

    monkeypatch.setattr(tuition, "record_error_outcome", fake_record)

    with pytest.raises(HTTPException):
        asyncio.run(
            tuition.create_tuition(_payload(amount=Decimal("-1")), _FakePool())
        )

    assert get_request_id() == "-"
