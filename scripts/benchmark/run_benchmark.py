"""Automated Benchmark Suite for Scenarios 1 (Baseline) & 4 (Spike Load 150 req) (G4-03).

Zero external pip dependencies — runs directly with Python 3.11+ standard library
(asyncio + ThreadPoolExecutor + urllib) against the live 6-container Docker stack.

Usage:
    python scripts/benchmark/run_benchmark.py --scenario 1
    python scripts/benchmark/run_benchmark.py --scenario 4
    python scripts/benchmark/run_benchmark.py --scenario all
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import math
import subprocess
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
EVIDENCE_ROOT = REPO_ROOT / "docs" / "evidence"

ACADEMIC_URL = "http://127.0.0.1:8001"
FINANCE_URL = "http://127.0.0.1:8002"
QUEUES = ("tuition.queue", "tuition.retry", "tuition.dlq")

CSV_COLUMNS = [
    "seq",
    "phase",
    "mode",
    "sync_retry_enabled",
    "http_status",
    "request_id",
    "academic_status",
    "retry_count",
    "error_code",
    "sent_at",
    "finance_action",
    "api_response_time_ms",
    "queue_wait_time_ms",
    "processing_time_ms",
    "e2e_latency_ms",
    "client_wall_ms",
]


@dataclass
class CallRecord:
    seq: int
    phase: str
    mode: str
    sync_retry_enabled: bool
    http_status: int
    request_id: str
    academic_status: str
    retry_count: int
    error_code: str
    sent_at: str
    api_response_time_ms: float | None
    client_wall_ms: float
    finance_action: str = ""
    queue_wait_time_ms: float | None = None
    processing_time_ms: float | None = None
    e2e_latency_ms: float | None = None


def _http_sync(
    method: str,
    url: str,
    payload: dict[str, Any] | None = None,
    timeout: float = 15.0,
) -> tuple[int, dict[str, Any], float]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            code = resp.status
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        code = exc.code
    except Exception as exc:
        wall = round((time.perf_counter() - t0) * 1000.0, 3)
        return 0, {"error_code": type(exc).__name__, "error_message": str(exc)}, wall

    wall = round((time.perf_counter() - t0) * 1000.0, 3)
    try:
        parsed = json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        parsed = {"raw": raw[:300]}
    return code, parsed, wall


def _percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    idx = max(0, min(len(ordered) - 1, math.ceil((pct / 100.0) * len(ordered)) - 1))
    return round(ordered[idx], 3)


def _metric_summary(values: list[float]) -> dict[str, float | None]:
    if not values:
        return {"avg": None, "min": None, "max": None, "p50": None, "p95": None}
    return {
        "avg": round(sum(values) / len(values), 3),
        "min": round(min(values), 3),
        "max": round(max(values), 3),
        "p50": _percentile(values, 50),
        "p95": _percentile(values, 95),
    }


def reset_stack() -> None:
    """Reset both DBs via /monitor/reset and fall back to rabbitmqctl purge if needed."""
    code, body, _ = _http_sync("POST", f"{ACADEMIC_URL}/monitor/reset", timeout=10.0)
    if code != 200:
        _http_sync("POST", f"{ACADEMIC_URL}/academic/internal/reset", timeout=10.0)
        _http_sync("POST", f"{FINANCE_URL}/api/reset", timeout=10.0)
    purged = body.get("rabbitmq_purged", {}) if isinstance(body, dict) else {}
    if any(v != "purged" for v in purged.values()) or not purged:
        for q in QUEUES:
            subprocess.run(
                ["docker", "exec", "rabbitmq", "rabbitmqctl", "-q", "purge_queue", q],
                capture_output=True,
                text=True,
                timeout=30,
            )
    time.sleep(0.5)


def configure_runtime(
    *,
    delay_ms: int,
    sync_retry_enabled: bool = False,
    sync_max_retries: int = 2,
    sync_timeout_sec: float = 3.0,
) -> None:
    code1, _, _ = _http_sync(
        "PATCH",
        f"{FINANCE_URL}/api/config",
        {
            "artificial_delay_ms": delay_ms,
            "simulate_crash_before_ack": False,
            "idempotency_enabled": True,
            "simulate_transient_db_error": False,
        },
        timeout=5.0,
    )
    code2, _, _ = _http_sync(
        "PATCH",
        f"{ACADEMIC_URL}/academic/config",
        {
            "sync_retry_enabled": sync_retry_enabled,
            "sync_max_retries": sync_max_retries,
            "sync_timeout_sec": sync_timeout_sec,
        },
        timeout=5.0,
    )
    if code1 != 200 or code2 != 200:
        raise RuntimeError(f"Failed to configure runtime (finance={code1}, academic={code2})")


def wait_for_async_drain(expected_request_ids: set[str], timeout_sec: float = 120.0) -> dict[str, dict[str, Any]]:
    """Poll Finance /api/logs until all expected async request_ids are processed or timeout expires."""
    deadline = time.time() + timeout_sec
    latest_by_id: dict[str, dict[str, Any]] = {}
    while time.time() < deadline:
        code, body, _ = _http_sync("GET", f"{FINANCE_URL}/api/logs?limit=1000", timeout=10.0)
        if code == 200 and isinstance(body, dict):
            logs = body.get("logs", [])
            latest_by_id = {}
            for entry in sorted(logs, key=lambda e: (e.get("processed_at") or "", e.get("log_id") or 0)):
                latest_by_id[str(entry["request_id"])] = entry
            if expected_request_ids.issubset(latest_by_id.keys()):
                return latest_by_id
        time.sleep(0.4)
    return latest_by_id


async def fire_batch(
    *,
    phase: str,
    mode: str,
    count: int,
    concurrency: int,
    sync_retry_enabled: bool,
    seq_start: int = 1,
    timeout_sec: float = 20.0,
) -> list[CallRecord]:
    endpoint = f"{ACADEMIC_URL}/academic/tuition/{'sync' if mode == 'SYNC' else 'async'}"
    loop = asyncio.get_running_loop()
    sem = asyncio.Semaphore(concurrency)

    with ThreadPoolExecutor(max_workers=min(concurrency, 160)) as executor:
        async def _one(idx: int) -> CallRecord:
            seq = seq_start + idx
            payload = {
                "student_id": f"B22BM{seq:04d}",
                "student_name": f"Benchmark Student {seq}",
                "semester": "2026-1",
                "credits": 18,
                "amount": "9900000.00",
                "sync_retry": sync_retry_enabled if mode == "SYNC" else None,
            }
            async with sem:
                code, body, wall_ms = await loop.run_in_executor(
                    executor,
                    lambda: _http_sync("POST", endpoint, payload, timeout=timeout_sec),
                )
            api_ms = body.get("api_response_time_ms")
            return CallRecord(
                seq=seq,
                phase=phase,
                mode=mode,
                sync_retry_enabled=sync_retry_enabled if mode == "SYNC" else False,
                http_status=code,
                request_id=str(body.get("request_id", "")),
                academic_status=str(body.get("status", "CLIENT_ERROR")),
                retry_count=int(body.get("retry_count", 0) or 0),
                error_code=str(body.get("error_code") or ""),
                sent_at=str(body.get("sent_at") or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")),
                api_response_time_ms=round(float(api_ms), 3) if api_ms is not None else wall_ms,
                client_wall_ms=wall_ms,
            )

        return list(await asyncio.gather(*(_one(i) for i in range(count))))


def enrich_with_finance_logs(records: list[CallRecord], logs_by_id: dict[str, dict[str, Any]]) -> None:
    """Apply canonical G1-08 4-metric rules (Sync E2E == Academic full round-trip api_response_time_ms)."""
    for rec in records:
        fin = logs_by_id.get(rec.request_id)
        if fin:
            rec.finance_action = str(fin.get("action_result", ""))
            proc = fin.get("processing_time_ms")
            rec.processing_time_ms = round(float(proc), 3) if proc is not None else None
            if rec.mode == "SYNC":
                rec.queue_wait_time_ms = 0.0
                rec.e2e_latency_ms = rec.api_response_time_ms if rec.academic_status == "COMPLETED" else None
            else:
                qw = fin.get("queue_wait_time_ms")
                e2e = fin.get("e2e_latency_ms")
                rec.queue_wait_time_ms = round(float(qw), 3) if qw is not None else None
                rec.e2e_latency_ms = round(float(e2e), 3) if e2e is not None else None
        elif rec.mode == "SYNC" and rec.academic_status == "COMPLETED":
            rec.queue_wait_time_ms = 0.0
            rec.e2e_latency_ms = rec.api_response_time_ms


def summarize_phase(phase: str, records: list[CallRecord]) -> dict[str, Any]:
    total = len(records)
    if records and records[0].mode == "SYNC":
        succeeded = sum(1 for r in records if r.academic_status == "COMPLETED")
        accepted = succeeded
    else:
        accepted = sum(1 for r in records if r.academic_status == "QUEUED")
        succeeded = sum(1 for r in records if r.finance_action in ("PROCESSED", "DUPLICATE_SKIPPED"))
    failed = total - succeeded

    api_vals = [r.api_response_time_ms for r in records if r.api_response_time_ms is not None]
    qwait_vals = [r.queue_wait_time_ms for r in records if r.queue_wait_time_ms is not None]
    proc_vals = [r.processing_time_ms for r in records if r.processing_time_ms is not None]
    e2e_vals = [r.e2e_latency_ms for r in records if r.e2e_latency_ms is not None]

    return {
        "phase": phase,
        "mode": records[0].mode if records else "",
        "total": total,
        "accepted": accepted,
        "succeeded": succeeded,
        "failed": failed,
        "success_rate_pct": round((succeeded / total) * 100.0, 2) if total else 0.0,
        "timeout_count": sum(1 for r in records if r.academic_status == "TIMEOUT"),
        "connection_refused_count": sum(1 for r in records if r.academic_status == "CONNECTION_REFUSED"),
        "api_response_time_ms": _metric_summary(api_vals),
        "queue_wait_time_ms": _metric_summary(qwait_vals),
        "processing_time_ms": _metric_summary(proc_vals),
        "e2e_latency_ms": _metric_summary(e2e_vals),
    }


def write_csv(path: Path, records: list[CallRecord]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(CSV_COLUMNS)
        for r in records:
            writer.writerow(
                [
                    r.seq,
                    r.phase,
                    r.mode,
                    r.sync_retry_enabled,
                    r.http_status,
                    r.request_id,
                    r.academic_status,
                    r.retry_count,
                    r.error_code,
                    r.sent_at,
                    r.finance_action,
                    "" if r.api_response_time_ms is None else r.api_response_time_ms,
                    "" if r.queue_wait_time_ms is None else r.queue_wait_time_ms,
                    "" if r.processing_time_ms is None else r.processing_time_ms,
                    "" if r.e2e_latency_ms is None else r.e2e_latency_ms,
                    r.client_wall_ms,
                ]
            )


def print_summary_table(summaries: list[dict[str, Any]]) -> None:
    print("\n" + "=" * 112)
    print(f"{'Phase':<28} {'N':>4} {'OK%':>7} {'API Avg/P95':>17} {'QWait Avg':>11} {'Proc Avg':>10} {'E2E Avg/P95':>19}")
    print("-" * 112)
    for s in summaries:
        api_str = f"{s['api_response_time_ms']['avg']}/{s['api_response_time_ms']['p95']}"
        qw_str = f"{s['queue_wait_time_ms']['avg']}"
        pr_str = f"{s['processing_time_ms']['avg']}"
        e2e_str = f"{s['e2e_latency_ms']['avg']}/{s['e2e_latency_ms']['p95']}"
        print(
            f"{s['phase']:<28} {s['total']:>4} {s['success_rate_pct']:>6.1f}% "
            f"{api_str:>17} {qw_str:>11} {pr_str:>10} {e2e_str:>19}"
        )
    print("=" * 112 + "\n")


async def run_scenario_1(delay_ms: int = 300, count: int = 20) -> None:
    """G4-04 Baseline: 20 sequential Sync + 20 sequential Async at 300ms Finance delay."""
    print(f"==> Running Scenario 1 (G4-04 Baseline): {count} Sync + {count} Async (delay={delay_ms}ms)")
    reset_stack()
    configure_runtime(delay_ms=delay_ms, sync_retry_enabled=False)

    sync_recs = await fire_batch(
        phase="1_baseline_sync",
        mode="SYNC",
        count=count,
        concurrency=1,
        sync_retry_enabled=False,
        seq_start=1,
    )
    async_recs = await fire_batch(
        phase="2_baseline_async",
        mode="ASYNC",
        count=count,
        concurrency=1,
        sync_retry_enabled=False,
        seq_start=count + 1,
    )

    expected_ids = {r.request_id for r in async_recs if r.request_id}
    logs = wait_for_async_drain(expected_ids, timeout_sec=60.0)
    all_recs = sync_recs + async_recs
    enrich_with_finance_logs(all_recs, logs)

    out_dir = EVIDENCE_ROOT / "scenario1_baseline"
    csv_path = out_dir / "test1_normal.csv"
    write_csv(csv_path, all_recs)

    summaries = [
        summarize_phase("1_baseline_sync", sync_recs),
        summarize_phase("2_baseline_async", async_recs),
    ]
    (out_dir / "summary_baseline.json").write_text(
        json.dumps(summaries, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"Saved {csv_path}")
    print_summary_table(summaries)


async def run_scenario_4(delay_ms: int = 300, count: int = 150) -> None:
    """G4-07 Spike Load: 150 concurrent Sync (no retry), Sync (retry=2), and Async."""
    print(f"==> Running Scenario 4 (G4-07 Spike Load): {count} concurrent reqs × 3 phases (delay={delay_ms}ms)")
    all_recs: list[CallRecord] = []
    summaries: list[dict[str, Any]] = []

    # Phase 1: 150 concurrent Sync (sync_retry=False)
    reset_stack()
    configure_runtime(delay_ms=delay_ms, sync_retry_enabled=False, sync_timeout_sec=3.0)
    p1 = await fire_batch(
        phase="1_spike_sync_no_retry",
        mode="SYNC",
        count=count,
        concurrency=count,
        sync_retry_enabled=False,
        seq_start=1,
        timeout_sec=30.0,
    )
    code, body, _ = _http_sync("GET", f"{FINANCE_URL}/api/logs?limit=1000", timeout=10.0)
    logs1 = {str(e["request_id"]): e for e in (body.get("logs", []) if code == 200 else [])}
    enrich_with_finance_logs(p1, logs1)
    all_recs.extend(p1)
    summaries.append(summarize_phase("1_spike_sync_no_retry", p1))

    # Phase 2: 150 concurrent Sync (sync_retry=True, max 2 retries — CHK-13)
    reset_stack()
    configure_runtime(delay_ms=delay_ms, sync_retry_enabled=True, sync_max_retries=2, sync_timeout_sec=3.0)
    p2 = await fire_batch(
        phase="2_spike_sync_retry_2x",
        mode="SYNC",
        count=count,
        concurrency=count,
        sync_retry_enabled=True,
        seq_start=count + 1,
        timeout_sec=45.0,
    )
    code, body, _ = _http_sync("GET", f"{FINANCE_URL}/api/logs?limit=1000", timeout=10.0)
    logs2 = {str(e["request_id"]): e for e in (body.get("logs", []) if code == 200 else [])}
    enrich_with_finance_logs(p2, logs2)
    all_recs.extend(p2)
    summaries.append(summarize_phase("2_spike_sync_retry_2x", p2))

    # Phase 3: 150 concurrent Async (RabbitMQ Load Leveling)
    reset_stack()
    configure_runtime(delay_ms=delay_ms, sync_retry_enabled=False)
    p3 = await fire_batch(
        phase="3_spike_async_mq",
        mode="ASYNC",
        count=count,
        concurrency=count,
        sync_retry_enabled=False,
        seq_start=(count * 2) + 1,
        timeout_sec=30.0,
    )
    expected_ids = {r.request_id for r in p3 if r.request_id}
    drain_timeout = max(90.0, (count * max(delay_ms, 50) / 1000.0) * 1.8)
    print(f"    Waiting up to {drain_timeout:.0f}s for RabbitMQ consumer to drain {len(expected_ids)} messages...")
    logs3 = wait_for_async_drain(expected_ids, timeout_sec=drain_timeout)
    enrich_with_finance_logs(p3, logs3)
    all_recs.extend(p3)
    summaries.append(summarize_phase("3_spike_async_mq", p3))

    out_dir = EVIDENCE_ROOT / "scenario4_spike_load"
    csv_path = out_dir / "test4_spike_load.csv"
    write_csv(csv_path, all_recs)
    (out_dir / "summary_spike_load.json").write_text(
        json.dumps(summaries, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"Saved {csv_path}")
    print_summary_table(summaries)


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark runner for Topic 06 (G4-03/G4-04/G4-07)")
    parser.add_argument("--scenario", choices=("1", "4", "all"), default="all")
    parser.add_argument("--delay-ms", type=int, default=300)
    parser.add_argument("--baseline-count", type=int, default=20)
    parser.add_argument("--spike-count", type=int, default=150)
    parser.add_argument("--count", type=int, default=None, help="Optional alias overriding count for the selected scenario")
    args = parser.parse_args()

    # Pre-flight health check
    c1, _, _ = _http_sync("GET", f"{ACADEMIC_URL}/health", timeout=3.0)
    c2, _, _ = _http_sync("GET", f"{FINANCE_URL}/health", timeout=3.0)
    if c1 != 200 or c2 != 200:
        print(f"ERROR: Stack not reachable (academic={c1}, finance={c2}). Run `docker compose up -d` first.", file=sys.stderr)
        sys.exit(1)

    if args.scenario in ("1", "all"):
        b_cnt = args.count if (args.count is not None and args.scenario == "1") else args.baseline_count
        asyncio.run(run_scenario_1(delay_ms=args.delay_ms, count=b_cnt))
    if args.scenario in ("4", "all"):
        s_cnt = args.count if (args.count is not None and args.scenario == "4") else args.spike_count
        asyncio.run(run_scenario_4(delay_ms=args.delay_ms, count=s_cnt))


if __name__ == "__main__":
    main()
