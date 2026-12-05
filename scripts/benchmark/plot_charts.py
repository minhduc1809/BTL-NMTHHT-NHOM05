"""Generate 5 high-resolution (300 DPI) comparison charts from measured CSV evidence (G4-12).

Charts produced under docs/evidence/charts/:
  1. chart1_response_vs_e2e.png      — Scenario 1 Baseline: API Response Time vs E2E Latency
  2. chart2_latency_breakdown.png    — Scenario 1 Baseline: Queue Wait vs Processing Time
  3. chart3_downtime_success_rate.png — Scenario 2 Finance Downtime: Sync vs Async Success Rate
  4. chart4_spike_load_150.png       — Scenario 4 Spike Load (150 req): Success Rate & P95 Latency
  5. chart5_idempotency_comparison.png — Scenario 5 (OFF) vs Scenario 6 (ON): Redeliveries vs Invoices

Usage:
    python scripts/benchmark/plot_charts.py
"""

from __future__ import annotations

import csv
import math
import sys
from pathlib import Path

try:
    from matplotlib.patches import Patch
    import matplotlib.pyplot as plt
    import numpy as np
except ImportError as exc:
    print(f"matplotlib/numpy required: pip install matplotlib numpy ({exc})", file=sys.stderr)
    sys.exit(1)

REPO_ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = REPO_ROOT / "docs" / "evidence"
OUT_DIR = EVIDENCE / "charts"

SYNC_COLOR = "#2563eb"
ASYNC_COLOR = "#d97706"
OK_COLOR = "#059669"
ERR_COLOR = "#dc2626"
RETRY_COLOR = "#7c3aed"
SLATE = "#334155"


def _read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _floats(rows: list[dict[str, str]], col: str) -> list[float]:
    return [float(r[col]) for r in rows if r.get(col) not in (None, "")]


def _avg(vals: list[float]) -> float:
    return sum(vals) / len(vals) if vals else 0.0


def _p50(vals: list[float]) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    idx = max(0, min(len(s) - 1, math.ceil(0.50 * len(s)) - 1))
    return s[idx]


def _p95(vals: list[float]) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    idx = max(0, min(len(s) - 1, math.ceil(0.95 * len(s)) - 1))
    return s[idx]


def _setup_style() -> None:
    plt.rcParams.update(
        {
            "figure.facecolor": "white",
            "axes.facecolor": "#f8fafc",
            "axes.edgecolor": "#cbd5e1",
            "axes.grid": True,
            "grid.color": "#e2e8f0",
            "grid.linestyle": "--",
            "grid.alpha": 0.8,
            "font.size": 10.5,
            "axes.titlesize": 11.5,
            "axes.titleweight": "bold",
        }
    )


def plot_chart1_and_2() -> None:
    rows = _read_csv(EVIDENCE / "scenario1_baseline" / "test1_normal.csv")
    if not rows:
        print("SKIP Chart 1 & 2: scenario1_baseline/test1_normal.csv not found yet (run Scenario 1 first)")
        return

    sync_rows = [r for r in rows if r["mode"] == "SYNC"]
    async_rows = [r for r in rows if r["mode"] == "ASYNC"]

    # Chart 1: API Response Time vs E2E Latency
    fig, ax = plt.subplots(figsize=(8.2, 4.8), dpi=300)
    labels = ["Đồng bộ (REST Sync)", "Bất đồng bộ (RabbitMQ Async)"]
    x = np.arange(len(labels))
    w = 0.34

    api_vals = [_p50(_floats(sync_rows, "api_response_time_ms")), _p50(_floats(async_rows, "api_response_time_ms"))]
    e2e_vals = [_p50(_floats(sync_rows, "e2e_latency_ms")), _p50(_floats(async_rows, "e2e_latency_ms"))]

    b1 = ax.bar(x - w / 2, api_vals, w, label="API Response Time — P50 (ms)", color=SYNC_COLOR)
    b2 = ax.bar(x + w / 2, e2e_vals, w, label="End-to-End Latency — P50 (ms)", color=ASYNC_COLOR)

    for bars in (b1, b2):
        for bar in bars:
            h = bar.get_height()
            ax.annotate(f"{h:.1f} ms", xy=(bar.get_x() + bar.get_width() / 2, h), xytext=(0, 4),
                        textcoords="offset points", ha="center", va="bottom", fontsize=9.5, fontweight="bold")

    ax.set_ylabel("Độ trễ trung vị P50 (ms)")
    ax.set_title(
        "Biểu đồ 1: So sánh API Response Time và End-to-End Latency\n"
        "(Kịch bản 1 — Baseline, Delay Finance 300ms)",
        pad=10,
    )
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.legend()
    ax.set_ylim(0, max(api_vals + e2e_vals) * 1.25)
    fig.tight_layout()
    fig.savefig(OUT_DIR / "chart1_response_vs_e2e.png", dpi=300, bbox_inches="tight", pad_inches=0.18)
    plt.close(fig)
    print("Generated chart1_response_vs_e2e.png")

    # Chart 2: Latency Breakdown (Queue Wait vs Processing Time — P50)
    fig, ax = plt.subplots(figsize=(8.2, 4.8), dpi=300)
    qwait = [_p50(_floats(sync_rows, "queue_wait_time_ms")), _p50(_floats(async_rows, "queue_wait_time_ms"))]
    proc = [_p50(_floats(sync_rows, "processing_time_ms")), _p50(_floats(async_rows, "processing_time_ms"))]
    e2e_med = [_p50(_floats(sync_rows, "e2e_latency_ms")), _p50(_floats(async_rows, "e2e_latency_ms"))]

    ax.bar(x, qwait, 0.45, label="Queue Wait Time — P50 (ms)", color=ASYNC_COLOR)
    ax.bar(x, proc, 0.45, bottom=qwait, label="Finance Processing Time — P50 (ms)", color=OK_COLOR)

    for idx in range(2):
        bar_top = qwait[idx] + proc[idx]
        ax.annotate(
            f"Wait P50: {qwait[idx]:.1f} · Proc P50: {proc[idx]:.1f} ms\n(E2E P50 thực đo: {e2e_med[idx]:.1f} ms)",
            xy=(x[idx], bar_top),
            xytext=(0, 6),
            textcoords="offset points",
            ha="center",
            va="bottom",
            fontsize=8.8,
            fontweight="bold",
        )

    ax.set_ylabel("Thời gian trung vị P50 (ms)")
    ax.set_title(
        "Biểu đồ 2: Phân rã Thời gian chờ hàng đợi (Queue Wait)\n"
        "và Thời gian xử lý Finance (Processing Time)",
        pad=10,
    )
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.legend(loc="upper left")
    ax.set_ylim(0, max(qwait[i] + proc[i] for i in range(2)) * 1.32)
    fig.tight_layout()
    fig.savefig(OUT_DIR / "chart2_latency_breakdown.png", dpi=300, bbox_inches="tight", pad_inches=0.18)
    plt.close(fig)
    print("Generated chart2_latency_breakdown.png")


def plot_chart3_downtime() -> None:
    rows = _read_csv(EVIDENCE / "scenario2_finance_downtime" / "test2_downtime.csv")
    if not rows:
        print("SKIP Chart 3: scenario2_finance_downtime/test2_downtime.csv not found")
        return

    down_sync = [r for r in rows if r["phase"] == "2_finance_down_sync"]
    down_async = [r for r in rows if r["phase"] == "2_finance_down_async"]

    sync_rate = (sum(1 for r in down_sync if r["academic_status"] == "COMPLETED") / len(down_sync)) * 100.0
    async_accept = (sum(1 for r in down_async if r["academic_status"] == "QUEUED") / len(down_async)) * 100.0
    async_recover = (sum(1 for r in down_async if r["finance_action"] == "PROCESSED") / len(down_async)) * 100.0

    fig, ax = plt.subplots(figsize=(8.4, 4.8), dpi=300)
    labels = ["SYNC (REST)\nkhi Finance tắt", "ASYNC (RabbitMQ)\ntiếp nhận lúc tắt", "ASYNC (RabbitMQ)\nxử lý sau khi bật lại"]
    vals = [sync_rate, async_accept, async_recover]
    colors = [ERR_COLOR, ASYNC_COLOR, OK_COLOR]

    bars = ax.bar(labels, vals, width=0.48, color=colors)
    for bar, v in zip(bars, vals):
        ax.annotate(f"{v:.1f}%", xy=(bar.get_x() + bar.get_width() / 2, v), xytext=(0, 5),
                    textcoords="offset points", ha="center", va="bottom", fontsize=11, fontweight="bold")

    ax.set_ylabel("Tỷ lệ thành công (%)")
    ax.set_ylim(0, 118)
    ax.set_title(
        "Biểu đồ 3: Tỷ lệ thành công khi Finance gián đoạn & khôi phục\n"
        "(Kịch bản 2 — 10 request/kênh)",
        pad=10,
    )
    fig.tight_layout()
    fig.savefig(OUT_DIR / "chart3_downtime_success_rate.png", dpi=300, bbox_inches="tight", pad_inches=0.18)
    plt.close(fig)
    print("Generated chart3_downtime_success_rate.png")


def plot_chart4_spike() -> None:
    rows = _read_csv(EVIDENCE / "scenario4_spike_load" / "test4_spike_load.csv")
    if not rows:
        print("SKIP Chart 4: scenario4_spike_load/test4_spike_load.csv not found yet (run Scenario 4 first)")
        return

    phases = [
        ("1_spike_sync_no_retry", "SYNC\n(Không retry)", SYNC_COLOR),
        ("2_spike_sync_retry_2x", "SYNC\n(Retry ×2)", RETRY_COLOR),
        ("3_spike_async_mq", "ASYNC\n(RabbitMQ)", ASYNC_COLOR),
    ]
    labels, rates, p95_api, colors = [], [], [], []
    for key, lbl, col in phases:
        subset = [r for r in rows if r["phase"] == key]
        if not subset:
            continue
        labels.append(lbl)
        colors.append(col)
        if subset[0]["mode"] == "SYNC":
            ok = sum(1 for r in subset if r["academic_status"] == "COMPLETED")
        else:
            ok = sum(1 for r in subset if r["finance_action"] in ("PROCESSED", "DUPLICATE_SKIPPED"))
        rates.append((ok / len(subset)) * 100.0)
        p95_api.append(_p95(_floats(subset, "api_response_time_ms")))

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.2, 4.8), dpi=300)

    b1 = ax1.bar(labels, rates, width=0.5, color=colors)
    for bar, v in zip(b1, rates):
        ax1.annotate(f"{v:.1f}%", xy=(bar.get_x() + bar.get_width() / 2, v), xytext=(0, 4),
                     textcoords="offset points", ha="center", va="bottom", fontsize=10, fontweight="bold")
    ax1.set_ylim(0, 118)
    ax1.set_ylabel("Tỷ lệ thành công (%)")
    ax1.set_title("Tỷ lệ thành công (150 req đồng thời)")

    b2 = ax2.bar(labels, p95_api, width=0.5, color=colors)
    for bar, v in zip(b2, p95_api):
        ax2.annotate(f"{v:.1f} ms", xy=(bar.get_x() + bar.get_width() / 2, v), xytext=(0, 4),
                     textcoords="offset points", ha="center", va="bottom", fontsize=10, fontweight="bold")
    ax2.set_ylim(0, max(p95_api) * 1.25 if p95_api else 100)
    ax2.set_ylabel("P95 API Response Time (ms)")
    ax2.set_title("P95 Thời gian phản hồi phía Academic")

    fig.suptitle("Biểu đồ 4: Hiệu năng dưới Tải đột biến 150 Request đồng thời (Kịch bản 4)", fontweight="bold")
    fig.tight_layout()
    fig.savefig(OUT_DIR / "chart4_spike_load_150.png", dpi=300, bbox_inches="tight", pad_inches=0.18)
    plt.close(fig)
    print("Generated chart4_spike_load_150.png")


def plot_chart5_idempotency() -> None:
    inv_off = _read_csv(EVIDENCE / "scenario5_idempotency_off" / "tuition_invoices_off.csv")
    logs_off = _read_csv(EVIDENCE / "scenario5_idempotency_off" / "finance_processing_logs_off.csv")
    inv_on = _read_csv(EVIDENCE / "scenario6_idempotency_on" / "tuition_invoices_on.csv")
    logs_on = _read_csv(EVIDENCE / "scenario6_idempotency_on" / "finance_processing_logs_on.csv")
    if not (inv_off and inv_on):
        print("SKIP Chart 5: scenario 5/6 invoice CSVs not found")
        return

    fig, ax = plt.subplots(figsize=(8.2, 4.8), dpi=300)
    labels = ["Kịch bản 5\n(TẮT Idempotency)", "Kịch bản 6\n(BẬT Idempotency)"]
    x = np.arange(len(labels))
    w = 0.34

    deliveries = [len(logs_off), len(logs_on)]
    invoices = [len(inv_off), len(inv_on)]

    b1 = ax.bar(x - w / 2, deliveries, w, color=ASYNC_COLOR)
    b2 = ax.bar(x + w / 2, invoices, w, color=[ERR_COLOR, OK_COLOR])

    for bars in (b1, b2):
        for bar in bars:
            h = bar.get_height()
            ax.annotate(f"{int(h)}", xy=(bar.get_x() + bar.get_width() / 2, h), xytext=(0, 4),
                        textcoords="offset points", ha="center", va="bottom", fontsize=11, fontweight="bold")

    ax.set_ylabel("Số lượng (bản ghi)")
    ax.set_ylim(0, 3.2)
    ax.set_yticks([0, 1, 2, 3])
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_title("Biểu đồ 5: Tác động của Idempotency khi Consumer Crash trước ACK")
    ax.legend(
        handles=[
            Patch(facecolor=ASYNC_COLOR, label="Số lần Consumer nhận tin (At-least-once)"),
            Patch(facecolor=ERR_COLOR, label="Hóa đơn tạo trong finance_db — TẮT Idempotency (bị trùng)"),
            Patch(facecolor=OK_COLOR, label="Hóa đơn tạo trong finance_db — BẬT Idempotency (chuẩn 1 bản ghi)"),
        ],
        fontsize=9.2,
        loc="upper right",
    )
    fig.tight_layout()
    fig.savefig(OUT_DIR / "chart5_idempotency_comparison.png", dpi=300, bbox_inches="tight", pad_inches=0.18)
    plt.close(fig)
    print("Generated chart5_idempotency_comparison.png")


def main() -> None:
    _setup_style()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    plot_chart1_and_2()
    plot_chart3_downtime()
    plot_chart4_spike()
    plot_chart5_idempotency()


if __name__ == "__main__":
    main()
