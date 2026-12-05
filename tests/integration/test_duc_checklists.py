"""Automated verification suite for all 5 Technical Checklists & Demo Traps owned by Duc.

Checklists verified:
  - CHK-04: Dashboard Fallback (/monitor/overview timeout=0.4s, HTTP 200 when Finance offline)
  - CHK-06: Tech Stack Lock (FastAPI auto-OpenAPI + static HTML/Tailwind/Vanilla JS, zero CORS)
  - CHK-12: Reset 1-Click & Export CSV (2 DBs + 3 RabbitMQ queues + permissions + UTF-8 CSV)
  - CHK-13: Fair Sync Retry (max 2 retries for transient/connect errors, no retry on 4xx)
  - CHK-15: Requirement Matrix (G1-10) & Automated Test Suite Coverage (G3-15)

Runnable with either:
  python -m unittest -v tests/integration/test_duc_checklists.py
  pytest -v tests/integration/test_duc_checklists.py
"""

from __future__ import annotations

import asyncio
import csv
import importlib
import io
import json
import re
import sys
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import httpx
from fastapi import FastAPI
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
ACADEMIC_DIR = REPO_ROOT / "academic-service"
DASHBOARD_DIR = ACADEMIC_DIR / "static" / "dashboard"
UTC_MS_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$")


def _load_academic_stack():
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
        main_mod = importlib.import_module("app.main")
        db_mod = importlib.import_module("app.db")
        sync_mod = importlib.import_module("app.sync_client")
        monitor_mod = importlib.import_module("app.routers.monitor")
        schemas_mod = importlib.import_module("shared.schemas")
        return main_mod, db_mod, sync_mod, monitor_mod, schemas_mod
    finally:
        for k in [m for m in sys.modules if m == "app" or m.startswith("app.")]:
            del sys.modules[k]
        sys.modules.update(saved_modules)
        sys.path = saved_path


MAIN_MOD, DB_MOD, SYNC_MOD, MONITOR_MOD, SCHEMAS_MOD = _load_academic_stack()


class _FakeTx:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


class _FakeConn:
    def __init__(self, row_count: int) -> None:
        self.row_count = row_count

    def transaction(self) -> _FakeTx:
        return _FakeTx()

    async def fetchval(self, query: str, *args):
        return self.row_count

    async def execute(self, query: str, *args):
        return "OK"


class _FakeAcquire:
    def __init__(self, conn: _FakeConn) -> None:
        self.conn = conn

    async def __aenter__(self) -> _FakeConn:
        return self.conn

    async def __aexit__(self, *exc):
        return False


class _FakePool:
    def __init__(self, rows: list[dict]) -> None:
        self.rows = rows

    async def fetch(self, query: str, *args):
        return list(self.rows)

    async def fetchrow(self, query: str, *args):
        return {
            "sync_retry_enabled": False,
            "sync_max_retries": 2,
            "sync_timeout_sec": 3.0,
        }

    def acquire(self) -> _FakeAcquire:
        return _FakeAcquire(_FakeConn(len(self.rows)))


def _monitor_client(rows: list[dict], transport: httpx.MockTransport) -> TestClient:
    app = FastAPI()
    app.include_router(MONITOR_MOD.router)

    async def _override_pool():
        return _FakePool(rows)

    async def _override_http():
        async with httpx.AsyncClient(transport=transport) as client:
            yield client

    app.dependency_overrides[DB_MOD.get_pool] = _override_pool
    app.dependency_overrides[SYNC_MOD.get_http_client] = _override_http
    return TestClient(app)


class TestDucChecklists(unittest.TestCase):
    def test_chk04_dashboard_fallback_timeout_0_4s_and_http_200(self) -> None:
        """CHK-04: /monitor/overview uses 0.4s timeout and returns HTTP 200 when Finance times out."""
        self.assertEqual(MONITOR_MOD.MONITOR_UPSTREAM_TIMEOUT_SEC, 0.4)

        sample_row = {
            "request_id": uuid4(),
            "student_id": "B22CHK04",
            "student_name": "Fallback Test",
            "semester": "2026-1",
            "credits": 18,
            "amount": Decimal("9900000.00"),
            "mode": "ASYNC",
            "status": "QUEUED",
            "sync_retry_enabled": False,
            "retry_count": 0,
            "http_status_code": None,
            "error_code": None,
            "error_message": None,
            "sent_at": datetime.now(timezone.utc),
            "response_received_at": None,
            "broker_confirmed_at": datetime.now(timezone.utc),
            "api_response_time_ms": 6.2,
        }

        def handler(request: httpx.Request) -> httpx.Response:
            url = str(request.url)
            if "finance-api" in url:
                raise httpx.ReadTimeout("Simulated 0.4s timeout", request=request)
            if "tuition.queue" in url:
                return httpx.Response(200, json={"messages_ready": 10, "messages_unacknowledged": 0, "consumers": 0, "durable": True})
            return httpx.Response(200, json={"messages_ready": 0, "messages_unacknowledged": 0, "consumers": 0, "durable": True})

        client = _monitor_client([sample_row], httpx.MockTransport(handler))
        resp = client.get("/monitor/overview")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body["academic_online"])
        self.assertFalse(body["finance_online"])
        self.assertTrue(body["rabbitmq_online"])
        self.assertEqual(body["rabbitmq"]["ready"], 10)
        self.assertEqual(len(body["transactions"]), 1)
        self.assertRegex(body["transactions"][0]["sent_at"], UTC_MS_RE)

        app_js = (DASHBOARD_DIR / "app.js").read_text(encoding="utf-8")
        self.assertIn("POLL_INTERVAL_MS = 1000", app_js)
        self.assertIn("/monitor/overview", app_js)

    def test_chk06_tech_stack_openapi_and_static_same_origin_dashboard(self) -> None:
        """CHK-06: FastAPI auto-generates OpenAPI including /monitor/* and serves Dashboard statically without CORS."""
        schema = MAIN_MOD.app.openapi()
        self.assertTrue(schema["openapi"].startswith("3."))
        paths = set(schema["paths"].keys())
        for expected in (
            "/health",
            "/academic/tuition/sync",
            "/academic/tuition/async",
            "/academic/config",
            "/monitor/overview",
            "/monitor/reset",
            "/monitor/export.csv",
            "/monitor/finance-config",
            "/monitor/invoices",
        ):
            self.assertIn(expected, paths)

        # Static dashboard mounted on `/` with Tailwind CDN + Vanilla JS and no cross-origin fetch calls
        html = (DASHBOARD_DIR / "index.html").read_text(encoding="utf-8")
        app_js = (DASHBOARD_DIR / "app.js").read_text(encoding="utf-8")
        self.assertIn("https://cdn.tailwindcss.com", html)
        self.assertIn('src="/app.js"', html)
        self.assertNotIn("http://localhost:8002", app_js)
        self.assertNotIn("http://finance-api:8002", app_js)

        # Verify FastAPI actually serves `/` -> 200 text/html (without invoking DB lifespan)
        root_client = TestClient(MAIN_MOD.app)
        root_resp = root_client.get("/")
        self.assertEqual(root_resp.status_code, 200)
        self.assertIn("text/html", root_resp.headers["content-type"])
        self.assertIn("Academic ↔ Finance Integration Monitor", root_resp.text)

    def test_chk12_reset_1click_purges_all_3_queues_and_exports_csv(self) -> None:
        """CHK-12: POST /monitor/reset purges all 3 queues, definitions.json allows read ^tuition\\..*, CSV streams UTC."""
        defs = json.loads((REPO_ROOT / "infra" / "rabbitmq" / "definitions.json").read_text(encoding="utf-8"))
        tuition_perm = next(p for p in defs["permissions"] if p["user"] == "tuition_app")
        read_re = re.compile(tuition_perm["read"])
        for q in ("tuition.queue", "tuition.retry", "tuition.dlq"):
            self.assertIsNotNone(read_re.match(q), f"tuition_app lacks read permission to purge {q}")

        purged_targets: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            url = str(request.url)
            if request.method == "POST" and url.endswith("/api/reset"):
                return httpx.Response(200, json={"service": "finance-api", "cleared_rows": 4, "config_reset": True})
            if request.method == "DELETE" and url.endswith("/contents"):
                purged_targets.append(url)
                return httpx.Response(204)
            return httpx.Response(404)

        sample_row = {
            "request_id": uuid4(),
            "student_id": "B22CHK12",
            "student_name": "Reset Export Test",
            "semester": "2026-1",
            "credits": 15,
            "amount": Decimal("8250000.00"),
            "mode": "SYNC",
            "status": "COMPLETED",
            "sync_retry_enabled": False,
            "retry_count": 0,
            "http_status_code": 201,
            "error_code": None,
            "error_message": None,
            "sent_at": datetime.now(timezone.utc),
            "response_received_at": datetime.now(timezone.utc),
            "broker_confirmed_at": None,
            "api_response_time_ms": 305.5,
        }
        client = _monitor_client([sample_row], httpx.MockTransport(handler))

        reset_resp = client.post("/monitor/reset")
        self.assertEqual(reset_resp.status_code, 200)
        reset_body = reset_resp.json()
        self.assertTrue(reset_body["academic_reset"])
        self.assertTrue(reset_body["finance_reset"])
        self.assertEqual(reset_body["warnings"], [])
        self.assertEqual(
            reset_body["rabbitmq_purged"],
            {"tuition.queue": "purged", "tuition.retry": "purged", "tuition.dlq": "purged"},
        )
        self.assertEqual(len(purged_targets), 3)

        csv_resp = client.get("/monitor/export.csv")
        self.assertEqual(csv_resp.status_code, 200)
        self.assertIn("text/csv", csv_resp.headers["content-type"])
        parsed = list(csv.DictReader(io.StringIO(csv_resp.text)))
        self.assertEqual(len(parsed), 1)
        self.assertRegex(parsed[0]["sent_at"], UTC_MS_RE)
        self.assertEqual(parsed[0]["api_response_time_ms"], "305.5")
        self.assertEqual(parsed[0]["e2e_latency_ms"], "305.5")

        html = (DASHBOARD_DIR / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="btn-reset"', html)
        self.assertIn('href="/monitor/export.csv"', html)

    def test_chk13_sync_retry_behavior_on_downtime_and_4xx(self) -> None:
        """CHK-13: sync_retry retries up to 2x on ConnectError (still fails on downtime) and never retries 400."""
        msg = SCHEMAS_MOD.TuitionMessagePayload(
            request_id=uuid4(),
            student_id="B22CHK13",
            student_name="Sync Retry Test",
            semester="2026-1",
            credits=18,
            amount=Decimal("9900000.00"),
            sent_at=datetime.now(timezone.utc),
        )

        # Case 1: Finance down, retry_enabled=False -> exact 1 attempt
        attempts_no_retry = 0

        def down_handler_1(request: httpx.Request) -> httpx.Response:
            nonlocal attempts_no_retry
            attempts_no_retry += 1
            raise httpx.ConnectError("Connection refused", request=request)

        async def _run_no_retry():
            async with httpx.AsyncClient(transport=httpx.MockTransport(down_handler_1)) as c:
                return await SYNC_MOD.send_tuition_sync(
                    c, msg, finance_api_url="http://finance-api:8002", timeout_sec=1.0, retry_enabled=False, max_retries=2
                )

        out1 = asyncio.run(_run_no_retry())
        self.assertEqual(attempts_no_retry, 1)
        self.assertEqual(out1.retry_count, 0)
        self.assertEqual(out1.http_response_code, 503)
        self.assertEqual(out1.status, SCHEMAS_MOD.AcademicRequestStatus.CONNECTION_REFUSED)

        # Case 2: Finance down, retry_enabled=True, max_retries=2 -> exact 3 attempts, still fails 503
        attempts_with_retry = 0

        def down_handler_2(request: httpx.Request) -> httpx.Response:
            nonlocal attempts_with_retry
            attempts_with_retry += 1
            raise httpx.ConnectError("Connection refused", request=request)

        async def _run_with_retry():
            async with httpx.AsyncClient(transport=httpx.MockTransport(down_handler_2)) as c:
                return await SYNC_MOD.send_tuition_sync(
                    c, msg, finance_api_url="http://finance-api:8002", timeout_sec=1.0, retry_enabled=True, max_retries=2
                )

        out2 = asyncio.run(_run_with_retry())
        self.assertEqual(attempts_with_retry, 3)
        self.assertEqual(out2.retry_count, 2)
        self.assertEqual(out2.http_response_code, 503)
        self.assertEqual(out2.status, SCHEMAS_MOD.AcademicRequestStatus.CONNECTION_REFUSED)

        # Case 3: HTTP 400 validation error -> NEVER retries even if retry_enabled=True
        attempts_400 = 0

        def bad_req_handler(request: httpx.Request) -> httpx.Response:
            nonlocal attempts_400
            attempts_400 += 1
            return httpx.Response(400, json={"detail": "amount must be > 0"})

        async def _run_400():
            async with httpx.AsyncClient(transport=httpx.MockTransport(bad_req_handler)) as c:
                return await SYNC_MOD.send_tuition_sync(
                    c, msg, finance_api_url="http://finance-api:8002", timeout_sec=1.0, retry_enabled=True, max_retries=2
                )

        out3 = asyncio.run(_run_400())
        self.assertEqual(attempts_400, 1)
        self.assertEqual(out3.retry_count, 0)
        self.assertEqual(out3.http_response_code, 400)

        # Verify benchmark script compares no-retry vs retry-2x & Dashboard has switch
        bench_src = (REPO_ROOT / "scripts" / "benchmark" / "run_benchmark.py").read_text(encoding="utf-8")
        html = (DASHBOARD_DIR / "index.html").read_text(encoding="utf-8")
        self.assertIn("1_spike_sync_no_retry", bench_src)
        self.assertIn("2_spike_sync_retry_2x", bench_src)
        self.assertIn('id="sw-sync-retry"', html)

    def test_chk15_requirement_matrix_and_integration_test_coverage(self) -> None:
        """CHK-15: Topic 06 requirement matrix (G1-10) & full integration test suite exist and are complete."""
        matrix_path = REPO_ROOT / "docs" / "architecture" / "05-design-freeze-and-requirement-matrix.md"
        self.assertTrue(matrix_path.exists())
        matrix_text = matrix_path.read_text(encoding="utf-8")
        for req_id in ("R01", "R02", "R03", "R04", "R05", "R06", "R07", "R08", "R09", "R10", "R11"):
            self.assertIn(req_id, matrix_text)

        tests_dir = REPO_ROOT / "tests" / "integration"
        for fname in (
            "test_finance_api_contracts.py",
            "test_finance_hardening.py",
            "test_finance_sync_audit.py",
            "test_rabbitmq_definitions.py",
            "test_monitor_and_e2e.py",
            "test_duc_checklists.py",
        ):
            self.assertTrue((tests_dir / fname).exists(), f"Missing integration test file: {fname}")


if __name__ == "__main__":
    unittest.main()
