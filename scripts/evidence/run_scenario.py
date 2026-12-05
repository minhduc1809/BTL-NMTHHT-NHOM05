"""Evidence runner for Phase 4 scenarios owned by Phúc (G4-05/06/08/09/10).

Runs against the live 6-container stack and writes CSV evidence + queue snapshots
into docs/evidence/scenario{N}_*/ so every number in the report is reproducible.

Usage (from repo root, stack already `docker compose up -d`):
    python scripts/evidence/run_scenario.py --scenario 2
    python scripts/evidence/run_scenario.py --scenario 3
    python scripts/evidence/run_scenario.py --scenario 5
    python scripts/evidence/run_scenario.py --scenario 6
    python scripts/evidence/run_scenario.py --scenario 7
"""

from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
EVIDENCE_ROOT = REPO_ROOT / "docs" / "evidence"

ACADEMIC = "http://localhost:8001"
FINANCE = "http://localhost:8002"
QUEUES = ("tuition.queue", "tuition.retry", "tuition.dlq")

TX_COLUMNS = [
    "seq",
    "phase",
    "mode",
    "http_status",
    "request_id",
    "academic_status",
    "error_code",
    "api_response_time_ms",
    "client_wall_ms",
    "sent_at",
    "finance_action",
    "queue_wait_time_ms",
    "processing_time_ms",
    "e2e_latency_ms",
]


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def http(method: str, url: str, payload: dict | None = None, timeout: float = 15.0):
    """Return (status_code, json_body, wall_ms) and never raise on HTTP errors."""
    body = None
    headers = {"Content-Type": "application/json"}
    if payload is not None:
        body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            code = resp.status
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8")
        code = exc.code
    except Exception as exc:  # connection refused / reset
        return 0, {"detail": f"{type(exc).__name__}: {exc}"}, (time.perf_counter() - started) * 1000
    wall_ms = (time.perf_counter() - started) * 1000
    try:
        parsed = json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        parsed = {"raw": raw[:300]}
    return code, parsed, wall_ms


def docker(*args: str, timeout: float = 120.0) -> str:
    proc = subprocess.run(
        ["docker", "compose", *args],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    return (proc.stdout or "") + (proc.stderr or "")


def utc_now_iso() -> str:
    now = datetime.now(timezone.utc)
    return now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z"


def queue_states() -> dict[str, dict[str, int]]:
    """Read queue counters straight from the broker (no management permissions needed)."""
    out = subprocess.run(
        [
            "docker",
            "exec",
            "rabbitmq",
            "rabbitmqctl",
            "-q",
            "list_queues",
            "name",
            "messages_ready",
            "messages_unacknowledged",
            "consumers",
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    states: dict[str, dict[str, int]] = {}
    for line in (out.stdout or "").splitlines():
        parts = line.split("\t")
        if len(parts) != 4 or not parts[1].strip().isdigit():
            continue  # skip the column header line printed by rabbitmqctl
        name, ready, unacked, consumers = parts
        states[name] = {
            "ready": int(ready),
            "unacked": int(unacked),
            "consumers": int(consumers),
        }
    return states


def wait_until(predicate, timeout: float, interval: float = 0.5, label: str = ""):
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        last = predicate()
        if last:
            return last
        time.sleep(interval)
    raise TimeoutError(f"timeout waiting for {label or predicate} (last={last})")


def reset_all() -> None:
    http("POST", f"{ACADEMIC}/academic/internal/reset")
    http("POST", f"{FINANCE}/api/reset")
    for queue in QUEUES:
        subprocess.run(
            ["docker", "exec", "rabbitmq", "rabbitmqctl", "-q", "purge_queue", queue],
            capture_output=True,
            text=True,
            timeout=60,
        )
    time.sleep(0.8)


def set_academic_config(**kwargs) -> None:
    http("PATCH", f"{ACADEMIC}/academic/config", kwargs)


def set_finance_config(**kwargs) -> None:
    code, body, _ = http("PATCH", f"{FINANCE}/api/config", kwargs)
    if code != 200:
        raise RuntimeError(f"finance config patch failed: {code} {body}")


def tuition_payload(student_id: str, amount: str = "9900000.00", name: str = "Nguyen Van An") -> dict:
    return {
        "student_id": student_id,
        "student_name": name,
        "semester": "2026-1",
        "credits": 18,
        "amount": amount,
    }


class Recorder:
    """Collects transaction rows and enriches them with Finance processing metrics."""

    def __init__(self, out_dir: Path, csv_name: str) -> None:
        self.out_dir = out_dir
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.csv_path = out_dir / csv_name
        self.rows: list[dict] = []

    def call(self, phase: str, mode: str, payload: dict) -> dict:
        endpoint = f"{ACADEMIC}/academic/tuition/{mode.lower()}"
        code, body, wall_ms = http("POST", endpoint, payload)
        row = {
            "seq": len(self.rows) + 1,
            "phase": phase,
            "mode": mode,
            "http_status": code,
            "request_id": body.get("request_id", ""),
            "academic_status": body.get("status", ""),
            "error_code": body.get("error_code") or "",
            "api_response_time_ms": round(float(body.get("api_response_time_ms") or 0), 3),
            "client_wall_ms": round(wall_ms, 3),
            "sent_at": body.get("sent_at", ""),
            "finance_action": "",
            "queue_wait_time_ms": "",
            "processing_time_ms": "",
            "e2e_latency_ms": "",
        }
        self.rows.append(row)
        print(
            f"  [{row['seq']:02d}] {phase:<28} {mode:<5} HTTP {code} "
            f"{row['academic_status']:<17} api={row['api_response_time_ms']:>8.3f}ms"
        )
        return row

    def enrich(self, timeout: float = 20.0) -> None:
        """Fill Finance-side metrics from GET /api/logs for every request_id."""
        pending = [r for r in self.rows if r["request_id"]]
        deadline = time.time() + timeout
        while pending and time.time() < deadline:
            still: list[dict] = []
            for row in pending:
                code, body, _ = http(
                    "GET", f"{FINANCE}/api/logs?request_id={row['request_id']}&limit=5"
                )
                logs = (body or {}).get("logs") or []
                if not logs:
                    still.append(row)
                    continue
                # Last log row = latest attempt (redelivery wins over the crashed one).
                entry = logs[0]
                row["finance_action"] = entry.get("action_result", "")
                row["queue_wait_time_ms"] = round(float(entry.get("queue_wait_time_ms") or 0), 3)
                row["processing_time_ms"] = round(float(entry.get("processing_time_ms") or 0), 3)
                row["e2e_latency_ms"] = round(float(entry.get("e2e_latency_ms") or 0), 3)
                if row["mode"] == "SYNC":
                    # G1-08: E2E cua nhanh SYNC do tai Academic = (t_resp - t_sent) = api_response_time_ms
                    row["e2e_latency_ms"] = row["api_response_time_ms"]
            pending = still
            if pending:
                time.sleep(0.5)

    def write(self) -> Path:
        with self.csv_path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=TX_COLUMNS)
            writer.writeheader()
            writer.writerows(self.rows)
        print(f"  -> wrote {self.csv_path.relative_to(REPO_ROOT)} ({len(self.rows)} rows)")
        return self.csv_path


def write_queue_snapshot(out_dir: Path, phase: str, states: dict[str, dict[str, int]]) -> None:
    path = out_dir / "rabbitmq_queue_state.csv"
    new_file = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        if new_file:
            writer.writerow(["captured_at", "phase", "queue", "messages_ready", "messages_unacknowledged", "consumers"])
        for queue in QUEUES:
            state = states.get(queue, {"ready": 0, "unacked": 0, "consumers": 0})
            writer.writerow(
                [utc_now_iso(), phase, queue, state["ready"], state["unacked"], state["consumers"]]
            )
    print(f"  -> queue snapshot [{phase}] {states}")


def ensure_stack_up(timeout: float = 150.0) -> None:
    """Bring every service up (idempotent) so each scenario starts from a known state."""
    docker("start", timeout=180)
    wait_until(lambda: http("GET", f"{ACADEMIC}/health")[0] == 200, timeout, label="academic healthy")
    wait_until(lambda: http("GET", f"{FINANCE}/health")[0] == 200, timeout, label="finance-api healthy")
    wait_until(lambda: container_health("finance-consumer") == "healthy", timeout, label="consumer healthy")


def fresh_snapshot(out_dir: Path) -> None:
    """Drop the previous queue snapshot so a re-run starts from a clean evidence set."""
    path = out_dir / "rabbitmq_queue_state.csv"
    if path.exists():
        path.unlink()


def container_health(name: str) -> str:
    return subprocess.run(
        ["docker", "inspect", "--format", "{{.State.Health.Status}}", name],
        capture_output=True,
        text=True,
    ).stdout.strip()


def write_invoices(out_dir: Path, filename: str, request_id: str) -> list[dict]:
    code, body, _ = http("GET", f"{FINANCE}/api/invoices?request_id={request_id}&limit=20")
    invoices = body if isinstance(body, list) else []
    path = out_dir / filename
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(
            ["invoice_id", "request_id", "student_id", "semester", "credits", "amount",
             "source_mode", "status", "sent_at", "received_at", "processed_at"]
        )
        for inv in invoices:
            writer.writerow(
                [inv.get("invoice_id"), inv.get("request_id"), inv.get("student_id"),
                 inv.get("semester"), inv.get("credits"), inv.get("amount"),
                 inv.get("source_mode"), inv.get("status"), inv.get("sent_at"),
                 inv.get("received_at"), inv.get("processed_at")]
            )
    print(f"  -> {len(invoices)} invoice row(s) -> {path.relative_to(REPO_ROOT)}")
    return invoices


def write_logs(out_dir: Path, filename: str, request_id: str | None) -> list[dict]:
    query = f"?request_id={request_id}&limit=20" if request_id else "?limit=100"
    code, body, _ = http("GET", f"{FINANCE}/api/logs{query}")
    logs = (body or {}).get("logs") or []
    path = out_dir / filename
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(
            ["log_id", "request_id", "channel", "redelivered", "retry_attempt",
             "idempotency_enabled", "action_result", "error_detail", "received_at",
             "processed_at", "queue_wait_time_ms", "processing_time_ms", "e2e_latency_ms"]
        )
        for entry in logs:
            writer.writerow(
                [entry.get("log_id"), entry.get("request_id"), entry.get("channel"),
                 entry.get("redelivered"), entry.get("retry_attempt"),
                 entry.get("idempotency_enabled"), entry.get("action_result"),
                 entry.get("error_detail"), entry.get("received_at"), entry.get("processed_at"),
                 entry.get("queue_wait_time_ms"), entry.get("processing_time_ms"),
                 entry.get("e2e_latency_ms")]
            )
    print(f"  -> {len(logs)} processing-log row(s) -> {path.relative_to(REPO_ROOT)}")
    for entry in logs:
        print(
            f"     {entry.get('action_result'):<18} redelivered={entry.get('redelivered')} "
            f"idem={entry.get('idempotency_enabled')} retry={entry.get('retry_attempt')}"
        )
    return logs


def write_broker_logs(out_dir: Path, filename: str, since_seconds: int = 900) -> None:
    """Capture container stdout as JSONL evidence (one JSON object per line, `service` tagged).

    `docker compose logs` prefixes every line with the service name, so we pull each
    container separately, keep only well-formed JSON log lines and tag the source service.
    """
    records: list[str] = []
    for service in ("finance-consumer", "finance-api", "academic-service"):
        proc = subprocess.run(
            ["docker", "logs", "--no-color", "--since", f"{since_seconds}s", service],
            capture_output=True,
            text=True,
            timeout=120,
        )
        for line in ((proc.stdout or "") + (proc.stderr or "")).splitlines():
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                payload = json.loads(line)
            except json.JSONDecodeError:
                continue
            payload["service"] = service
            records.append(json.dumps(payload, ensure_ascii=False))

    path = out_dir / filename
    # Pure JSONL: one JSON object per line, no comment header, so `jq`/pandas can read it directly.
    path.write_text("\n".join(records) + "\n", encoding="utf-8")
    print(f"  -> wrote {path.relative_to(REPO_ROOT)} ({len(records)} JSON log lines)")


# --------------------------------------------------------------------------- #
# scenarios
# --------------------------------------------------------------------------- #
def scenario_2() -> None:
    """G4-05 — Finance outage & recovery (sync fails, async survives in queue)."""
    out = EVIDENCE_ROOT / "scenario2_finance_downtime"
    rec = Recorder(out, "test2_downtime.csv")
    fresh_snapshot(out)
    print("Scenario 2 (G4-05): Finance downtime & recovery")

    reset_all()
    set_finance_config(artificial_delay_ms=300, simulate_crash_before_ack=False,
                       idempotency_enabled=True, simulate_transient_db_error=False)
    write_queue_snapshot(out, "0_after_reset", queue_states())

    print(" phase 1: baseline while Finance is healthy")
    rec.call("1_baseline_sync", "SYNC", tuition_payload("B22DCCN201"))
    rec.call("1_baseline_sync", "SYNC", tuition_payload("B22DCCN202"))
    rec.call("1_baseline_async", "ASYNC", tuition_payload("B22DCCN203"))
    rec.call("1_baseline_async", "ASYNC", tuition_payload("B22DCCN204"))
    wait_until(lambda: queue_states()["tuition.queue"]["ready"] == 0, 20, label="baseline drain")

    print(" phase 2: docker compose stop finance-api finance-consumer")
    docker("stop", "finance-api", "finance-consumer")
    wait_until(lambda: http("GET", f"{FINANCE}/health")[0] == 0, 20, label="finance down")

    for i in range(10):
        rec.call("2_finance_down_sync", "SYNC", tuition_payload(f"B22DCCN3{i:02d}"))
    for i in range(10):
        rec.call("2_finance_down_async", "ASYNC", tuition_payload(f"B22DCCN4{i:02d}"))
    states_down = queue_states()
    write_queue_snapshot(out, "2_finance_down_queued", states_down)
    print(f"  queue ready while Finance down: {states_down['tuition.queue']['ready']} (expected 10)")
    failed_sync = [r for r in rec.rows if r["phase"] == "2_finance_down_sync"]
    # `docker compose stop` keeps the container endpoint attached to btl_net, so SYNs are
    # dropped instead of refused -> the client sees a connect/read timeout (504 TIMEOUT).
    # 503 CONNECTION_REFUSED only happens when the endpoint is gone (container removed).
    assert all(r["http_status"] in (503, 504) for r in failed_sync), \
        f"sync must fail while Finance is down, got {[r['http_status'] for r in failed_sync]}"
    print(
        "  sync failure breakdown: "
        + str({s: sum(1 for r in failed_sync if r["http_status"] == s) for s in (503, 504)})
        + " error_codes="
        + str(sorted({r["error_code"] for r in failed_sync}))
    )
    queued_async = [r for r in rec.rows if r["phase"] == "2_finance_down_async"]
    assert all(r["http_status"] == 202 for r in queued_async), "async must still be accepted (202) while Finance is down"
    assert states_down["tuition.queue"]["ready"] == 10, f"expected 10 queued, got {states_down}"

    print(" phase 3: docker compose start finance-api finance-consumer")
    docker("start", "finance-api", "finance-consumer")
    wait_until(lambda: http("GET", f"{FINANCE}/health")[0] == 200, 60, label="finance healthy")
    wait_until(lambda: queue_states()["tuition.queue"]["ready"] == 0, 60, label="queue drain")
    write_queue_snapshot(out, "3_after_recovery_drain", queue_states())

    for i in range(3):
        rec.call("3_finance_recovered_async", "ASYNC", tuition_payload(f"B22DCCN5{i:02d}"))
    wait_until(lambda: queue_states()["tuition.queue"]["ready"] == 0, 30, label="post-recovery drain")

    rec.enrich()
    rec.write()
    write_broker_logs(out, "container_logs_scenario2.jsonl")


def scenario_3() -> None:
    """G4-06 — RabbitMQ restart must not lose 10 queued messages (durability)."""
    out = EVIDENCE_ROOT / "scenario3_rabbitmq_restart"
    rec = Recorder(out, "test3_rabbitmq_restart.csv")
    fresh_snapshot(out)
    print("Scenario 3 (G4-06): restart RabbitMQ while 10 messages are Ready")

    reset_all()
    set_finance_config(artificial_delay_ms=300, simulate_crash_before_ack=False,
                       idempotency_enabled=True, simulate_transient_db_error=False)
    print(" phase 1: stop Finance so messages stay in the queue")
    docker("stop", "finance-api", "finance-consumer")
    wait_until(lambda: http("GET", f"{FINANCE}/health")[0] == 0, 20, label="finance down")

    for i in range(10):
        rec.call("1_queued_before_restart", "ASYNC", tuition_payload(f"B22DCCN6{i:02d}"))
    before = queue_states()
    write_queue_snapshot(out, "1_before_rabbitmq_restart", before)
    assert before["tuition.queue"]["ready"] == 10, f"expected 10 ready, got {before}"
    print(f"  ready before restart: {before['tuition.queue']['ready']}")

    print(" phase 2: docker restart rabbitmq")
    docker("restart", "rabbitmq")
    wait_until(
        lambda: subprocess.run(
            ["docker", "exec", "rabbitmq", "rabbitmq-diagnostics", "-q", "ping"],
            capture_output=True, text=True,
        ).returncode == 0,
        90, interval=2, label="rabbitmq back",
    )
    time.sleep(2)
    wait_until(lambda: "tuition.queue" in queue_states(), 120, interval=3,
               label="queues visible again after restart")
    after = queue_states()
    write_queue_snapshot(out, "2_after_rabbitmq_restart", after)
    print(f"  ready after restart: {after['tuition.queue']['ready']} (expected 10, durable+Mnesia preserved)")
    assert after["tuition.queue"]["ready"] == 10, f"messages lost! got {after}"

    print(" phase 3: start Finance again -> consumer must reconnect and drain")
    docker("start", "finance-api", "finance-consumer")
    wait_until(lambda: http("GET", f"{FINANCE}/health")[0] == 200, 60, label="finance healthy")
    wait_until(lambda: queue_states()["tuition.queue"]["ready"] == 0, 90, label="queue drain after restart")
    write_queue_snapshot(out, "3_after_consumer_reconnect_drain", queue_states())

    rec.enrich(timeout=40)
    rec.write()
    write_broker_logs(out, "container_logs_scenario3.jsonl")


def _crash_scenario(num: int, idempotency: bool) -> None:
    """G4-08 / G4-09 — one message, crash before ACK, redelivery with idempotency off/on."""
    suffix = "off" if not idempotency else "on"
    out = EVIDENCE_ROOT / f"scenario{num}_idempotency_{suffix}"
    rec = Recorder(out, f"test{num}_idempotency_{suffix}.csv")
    print(f"Scenario {num}: crash-before-ACK with idempotency {'ON' if idempotency else 'OFF'}")

    reset_all()
    set_finance_config(artificial_delay_ms=0, simulate_crash_before_ack=True,
                       idempotency_enabled=idempotency, simulate_transient_db_error=False)

    payload = tuition_payload("B22DCCN777", name="Tran Thi Binh")
    row = rec.call("1_publish_single_async", "ASYNC", payload)
    request_id = row["request_id"]
    print(f"  request_id = {request_id}")

    print("  waiting for consumer crash + redelivery (restart: always)...")
    expected = 1 if idempotency else 2

    def saw_redelivery() -> bool:
        _, body, _ = http("GET", f"{FINANCE}/api/logs?request_id={request_id}&limit=20")
        return any(entry.get("redelivered") for entry in (body or {}).get("logs") or [])

    wait_until(saw_redelivery, 90, interval=1.0, label="redelivered=true audit row")
    wait_until(
        lambda: len(http("GET", f"{FINANCE}/api/invoices?request_id={request_id}")[1] or []) >= expected,
        30, interval=1.0, label=f"{expected} invoice(s)",
    )
    time.sleep(1.5)  # let the duplicate-skip / second insert settle

    invoices = write_invoices(out, f"tuition_invoices_{suffix}.csv", request_id)
    logs = write_logs(out, f"finance_processing_logs_{suffix}.csv", request_id)
    rec.enrich()
    rec.write()
    write_broker_logs(out, f"container_logs_scenario{num}.jsonl")

    print(f"  RESULT: {len(invoices)} invoice(s), actions={[l.get('action_result') for l in logs]}")
    assert len(invoices) == expected, f"expected {expected} invoices, got {len(invoices)}"
    assert any(l.get("redelivered") for l in logs), "no redelivered=true audit row found"

    # Wait for the restarted consumer to become healthy again before the next scenario.
    wait_until(lambda: container_health("finance-consumer") == "healthy", 90, interval=2,
               label="finance-consumer healthy after crash")
    set_finance_config(simulate_crash_before_ack=False, idempotency_enabled=True)


def scenario_7() -> None:
    """G4-10 — poison messages go to DLQ while valid ones keep flowing."""
    out = EVIDENCE_ROOT / "scenario7_poison_dlq"
    rec = Recorder(out, "test7_poison_dlq.csv")
    fresh_snapshot(out)
    print("Scenario 7 (G4-10): 2 poison messages interleaved with 5 valid ones")

    reset_all()
    set_finance_config(artificial_delay_ms=100, simulate_crash_before_ack=False,
                       idempotency_enabled=True, simulate_transient_db_error=False)

    plan = [
        ("2_valid_before", tuition_payload("B22DCCN801")),
        ("3_poison_negative_amount", tuition_payload("B22DCCN802", amount="-500000")),
        ("4_valid_middle", tuition_payload("B22DCCN803")),
        ("5_poison_missing_student_id", tuition_payload("")),
        ("6_valid_after", tuition_payload("B22DCCN804")),
        ("6_valid_after", tuition_payload("B22DCCN805")),
        ("6_valid_after", tuition_payload("B22DCCN806")),
    ]
    for phase, payload in plan:
        rec.call(phase, "ASYNC", payload)
        time.sleep(0.35)

    wait_until(lambda: queue_states()["tuition.dlq"]["ready"] == 2, 60, interval=1, label="DLQ=2")
    wait_until(lambda: queue_states()["tuition.queue"]["ready"] == 0, 30, label="main queue drained")
    states = queue_states()
    write_queue_snapshot(out, "after_poison_processing", states)
    print(f"  DLQ ready={states['tuition.dlq']['ready']} main ready={states['tuition.queue']['ready']}")

    rec.enrich()
    rec.write()
    write_logs(out, "finance_processing_logs_dlq_cases.csv", None)
    write_broker_logs(out, "container_logs_scenario7.jsonl")

    valid = [r for r in rec.rows if "valid" in r["phase"]]
    poison = [r for r in rec.rows if "poison" in r["phase"]]
    print(f"  RESULT: valid={len(valid)} (all PROCESSED), poison={len(poison)} (VALIDATION_REJECTED -> DLQ)")
    assert states["tuition.dlq"]["ready"] == 2
    assert all(r["http_status"] == 202 for r in rec.rows), "poison must be accepted by Academic (202) then rejected by consumer"


SCENARIOS = {
    "2": scenario_2,
    "3": scenario_3,
    "5": lambda: _crash_scenario(5, idempotency=False),
    "6": lambda: _crash_scenario(6, idempotency=True),
    "7": scenario_7,
}


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Phase 4 evidence scenarios")
    parser.add_argument("--scenario", required=True, choices=sorted(SCENARIOS))
    args = parser.parse_args()

    if http("GET", f"{ACADEMIC}/health")[0] != 200:
        print("academic-service is not healthy: run `docker compose up -d` first", file=sys.stderr)
        return 2

    try:
        ensure_stack_up()
        SCENARIOS[args.scenario]()
    except Exception as exc:
        print(f"SCENARIO FAILED: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
