"""Record the 6-minute live demo automatically (G6-03).

Drives the whole scenario through the public APIs (the Dashboard polls them every
second, so it animates itself), captures the desktop with ffmpeg and emits a
matching SRT caption file. Standard library only, plus ffmpeg.

Usage (Docker stack must already be up, Chrome showing http://localhost:8001):
    python scripts/demo/record_demo.py
    python scripts/demo/record_demo.py --dry-run            # only timing, no ffmpeg
    python scripts/demo/record_demo.py --from-scene 5       # re-record from scene 5
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
ACADEMIC = "http://localhost:8001"
FINANCE = "http://localhost:8002"

# Windows consoles default to cp1252; force UTF-8 so the Vietnamese progress log never crashes.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def http(method: str, url: str, payload: dict | None = None, timeout: float = 20.0):
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        url, data=body, headers={"Content-Type": "application/json"}, method=method
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            code = resp.status
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8")
        code = exc.code
    except Exception as exc:  # connection refused etc.
        return 0, {"detail": f"{type(exc).__name__}: {exc}"}
    try:
        return code, json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        return code, {"raw": raw[:200]}


def docker(*args: str) -> None:
    subprocess.run(["docker", "compose", *args], cwd=str(REPO_ROOT),
                   capture_output=True, text=True, timeout=240)


def find_ffmpeg() -> str:
    for candidate in (os.getenv("FFMPEG"), shutil.which("ffmpeg")):
        if candidate and Path(candidate).exists():
            return candidate
    try:
        import imageio_ffmpeg  # type: ignore

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        raise SystemExit("ffmpeg not found: pip install imageio-ffmpeg")


def screen_size() -> tuple[int, int]:
    """Physical desktop resolution — gdigrab needs it because the process may be DPI-unaware."""
    class DEVMODE(ctypes.Structure):
        _fields_ = [
            ("dmDeviceName", ctypes.c_wchar * 32),
            ("dmSpecVersion", ctypes.c_ushort), ("dmDriverVersion", ctypes.c_ushort),
            ("dmSize", ctypes.c_ushort), ("dmDriverExtra", ctypes.c_ushort),
            ("dmFields", ctypes.c_ulong),
            ("dmOrientation", ctypes.c_short), ("dmPaperSize", ctypes.c_short),
            ("dmPaperLength", ctypes.c_short), ("dmPaperWidth", ctypes.c_short),
            ("dmScale", ctypes.c_short), ("dmCopies", ctypes.c_short),
            ("dmDefaultSource", ctypes.c_short), ("dmPrintQuality", ctypes.c_short),
            ("dmColor", ctypes.c_short), ("dmDuplex", ctypes.c_short),
            ("dmYResolution", ctypes.c_short), ("dmTTOption", ctypes.c_short),
            ("dmCollate", ctypes.c_short), ("dmFormName", ctypes.c_wchar * 32),
            ("dmLogPixels", ctypes.c_ushort), ("dmBitsPerPel", ctypes.c_ulong),
            ("dmPelsWidth", ctypes.c_ulong), ("dmPelsHeight", ctypes.c_ulong),
            ("dmDisplayFlags", ctypes.c_ulong), ("dmDisplayFrequency", ctypes.c_ulong),
        ]

    try:
        devmode = DEVMODE()
        devmode.dmSize = ctypes.sizeof(DEVMODE)
        ENUM_CURRENT_SETTINGS = -1
        if ctypes.windll.user32.EnumDisplaySettingsW(None, ENUM_CURRENT_SETTINGS, ctypes.byref(devmode)):
            return int(devmode.dmPelsWidth), int(devmode.dmPelsHeight)
    except Exception:
        pass
    return 1920, 1080


def wait_for(predicate, timeout: float, interval: float = 1.0, label: str = "") -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            if predicate():
                return True
        except Exception:
            pass
        time.sleep(interval)
    print(f"    ! timeout waiting for {label or predicate}")
    return False


def overview() -> dict:
    code, body = http("GET", f"{ACADEMIC}/monitor/overview?limit=200")
    return body if code == 200 else {}


def queue_ready(name: str) -> int:
    queues = (overview().get("rabbitmq") or {}).get("queues") or {}
    return int((queues.get(name) or {}).get("ready", 0) or 0)


def dlq_ready() -> int:
    return int((overview().get("rabbitmq") or {}).get("dlq_ready", 0) or 0)


def invoices(request_id: str) -> list[dict]:
    code, body = http("GET", f"{FINANCE}/api/invoices?request_id={request_id}&limit=20")
    return body if code == 200 and isinstance(body, list) else []


def logs(request_id: str) -> list[dict]:
    code, body = http("GET", f"{FINANCE}/api/logs?request_id={request_id}&limit=20")
    return (body or {}).get("logs", []) if code == 200 else []


def payload(student_id: str, amount: str = "9900000.00") -> dict:
    return {"student_id": student_id, "student_name": "Nguyen Van An",
            "semester": "2026-1", "credits": 18, "amount": amount}


def set_config(**kwargs) -> None:
    http("PATCH", f"{FINANCE}/api/config", kwargs)


def reset_all() -> None:
    http("POST", f"{ACADEMIC}/monitor/reset")
    time.sleep(1.0)


# --------------------------------------------------------------------------- #
# scene machinery
# --------------------------------------------------------------------------- #
@dataclass
class Scene:
    name: str
    caption: str
    duration: float
    action: object = None
    start: float = field(default=0.0)


def srt_time(seconds: float) -> str:
    ms = int(round(seconds * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--outdir", default="docs/demo")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--from-scene", type=int, default=1)
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--crf", type=int, default=20)
    parser.add_argument("--keep-raw", action="store_true")
    args = parser.parse_args()

    outdir = (REPO_ROOT / args.outdir).resolve()
    outdir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    raw_path = outdir / f"demo_raw_{stamp}.mp4"
    final_path = outdir / "demo_backup.mp4"
    srt_path = outdir / "demo_captions.srt"
    cues_path = outdir / "demo_recording_cues.json"

    if http("GET", f"{ACADEMIC}/health")[0] != 200 or http("GET", f"{FINANCE}/health")[0] != 200:
        print("stack chưa healthy — chạy `docker compose up -d` trước", file=sys.stderr)
        return 2

    # ---- reset to the recorded starting state -------------------------------
    print("[prep] reset môi trường + cấu hình mặc định")
    reset_all()
    set_config(artificial_delay_ms=300, simulate_crash_before_ack=False,
               idempotency_enabled=True, simulate_transient_db_error=False)
    http("PATCH", f"{ACADEMIC}/academic/config", {"sync_retry_enabled": False})
    time.sleep(2)

    # ---- scene definitions --------------------------------------------------
    def scene_s2() -> None:
        http("POST", f"{ACADEMIC}/academic/tuition/sync", payload("B22DCCN101"))

    def scene_s3() -> None:
        http("POST", f"{ACADEMIC}/academic/tuition/async", payload("B22DCCN102"))

    def scene_s4() -> None:
        for i in range(20):
            http("POST", f"{ACADEMIC}/academic/tuition/async", payload(f"B22DCCN2{i:02d}"))

    def scene_s5() -> None:
        docker("stop", "finance-api", "finance-consumer")
        time.sleep(4)
        http("POST", f"{ACADEMIC}/academic/tuition/sync", payload("B22DCCN301"))

    def scene_s6() -> None:
        for i in range(10):
            http("POST", f"{ACADEMIC}/academic/tuition/async", payload(f"B22DCCN4{i:02d}"))

    def scene_s7() -> None:
        docker("start", "finance-api", "finance-consumer")
        wait_for(lambda: http("GET", f"{FINANCE}/health")[0] == 200, 90, label="finance healthy")
        wait_for(lambda: queue_ready("tuition.queue") == 0, 120, 2, label="queue drained")

    def scene_s8() -> None:
        http("POST", f"{ACADEMIC}/academic/tuition/async", payload("B22POISON1", "-500000"))
        http("POST", f"{ACADEMIC}/academic/tuition/async", payload(""))
        for i in range(5):
            http("POST", f"{ACADEMIC}/academic/tuition/async", payload(f"B22DCCN5{i:02d}"))
        wait_for(lambda: dlq_ready() == 2, 90, 2, label="DLQ=2")

    state: dict[str, str] = {}

    def scene_s9() -> None:
        set_config(artificial_delay_ms=0, simulate_crash_before_ack=True, idempotency_enabled=False)
        code, body = http("POST", f"{ACADEMIC}/academic/tuition/async", payload("B22DCCN777"))
        rid = body.get("request_id", "")
        state["rid_off"] = rid
        wait_for(lambda: len(invoices(rid)) >= 2, 90, 2, label="2 invoices")

    def scene_s10() -> None:
        set_config(idempotency_enabled=True)
        code, body = http("POST", f"{ACADEMIC}/academic/tuition/async", payload("B22DCCN778"))
        rid = body.get("request_id", "")
        state["rid_on"] = rid
        wait_for(lambda: any(l.get("action_result") == "DUPLICATE_SKIPPED" for l in logs(rid)),
                 90, 2, label="DUPLICATE_SKIPPED")
        set_config(simulate_crash_before_ack=False, artificial_delay_ms=300)

    scenes = [
        Scene("S1 mở đầu", "6 container healthy · Academic ↔ Finance tách biệt", 12),
        Scene("S2 Sync", "SYNC 200 COMPLETED · API ≈ 310 ms · Queue Wait = 0", 22, scene_s2),
        Scene("S3 Async", "ASYNC 202 QUEUED · API ≈ 5 ms · xử lý ở hậu trường", 22, scene_s3),
        Scene("S4 Batch 20", "Batch 20 Async · Queue Wait tăng vì prefetch = 1", 30, scene_s4),
        Scene("S5 Finance sập", "Finance tắt → đèn đỏ · SYNC 504 TIMEOUT sau 3 s", 30, scene_s5),
        Scene("S6 Async khi sập", "ASYNC vẫn 202 · tuition.queue Ready = 10", 26, scene_s6),
        Scene("S7 Khôi phục", "Bật lại Finance · 10/10 hóa đơn tự hoàn tất", 34, scene_s7),
        Scene("S8 Poison → DLQ", "2 poison → tuition.dlq Ready = 2 · retry = 0", 28, scene_s8),
        Scene("S9 Lặp (Idem OFF)", "Idempotency OFF: +2 hóa đơn cho cùng request_id · Crash: 1", 34, scene_s9),
        Scene("S10 Idem ON", "Idempotency ON: +1 hóa đơn · Chặn lặp (DUPLICATE_SKIPPED): 1", 34, scene_s10),
        Scene("S11 Chốt", "549 giao dịch · 8 kịch bản · khuyến nghị kiến trúc lai", 14),
    ]

    scenes = [s for s in scenes if int(s.name.split()[0][1:]) >= args.from_scene]

    # ---- start recording ----------------------------------------------------
    ffmpeg = find_ffmpeg()
    screen_w, screen_h = screen_size()
    crop_h = min(screen_h, screen_w * 9 // 16)
    crop_h -= crop_h % 2
    vf = f"crop={screen_w}:{crop_h}:0:0,scale=1920:1080:flags=lanczos,fps={args.fps}"
    proc = None
    if not args.dry_run:
        cmd = [
            ffmpeg, "-y", "-hide_banner", "-loglevel", "warning",
            "-f", "gdigrab", "-framerate", str(args.fps), "-draw_mouse", "0",
            "-video_size", f"{screen_w}x{screen_h}",
            "-offset_x", "0", "-offset_y", "0",
            "-i", "desktop",
            "-vf", vf,
            "-c:v", "libx264", "-preset", "veryfast", "-crf", str(args.crf),
            "-pix_fmt", "yuv420p", "-r", str(args.fps), "-movflags", "+faststart",
            str(raw_path),
        ]
        print(f"[rec] màn hình vật lý {screen_w}x{screen_h} → crop {screen_w}x{crop_h} → 1920x1080")
        print(f"[rec] ffmpeg → {raw_path.name}")
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                stderr=subprocess.PIPE, text=True)
        time.sleep(2.0)  # encoder warm-up

    started = time.monotonic()
    print("\n=== BẮT ĐẦU QUAY — không chạm chuột/bàn phím ===\n")
    for idx, scene in enumerate(scenes, start=1):
        scene.start = time.monotonic() - started
        elapsed = int(scene.start)
        print(f"[{elapsed:>3}s] {scene.name:<22} {scene.caption[:60]}")
        try:
            if scene.action and not args.dry_run:
                scene.action()
        except Exception as exc:
            print(f"    ! scene action failed: {type(exc).__name__}: {exc}")
        remaining = scene.duration - (time.monotonic() - started - scene.start)
        if remaining > 0:
            time.sleep(remaining)

    ended = time.monotonic() - started
    print(f"\n=== KẾT THÚC ({ended:.0f}s) ===")

    # ---- stop ffmpeg --------------------------------------------------------
    if proc is not None:
        try:
            proc.stdin.write("q")
            proc.stdin.flush()
        except Exception:
            proc.terminate()
        try:
            proc.wait(timeout=60)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        stderr = (proc.stderr.read() if proc.stderr else "") or ""
        if stderr.strip():
            print("[rec] ffmpeg notes:", stderr.strip().splitlines()[-3:])

    # ---- captions -----------------------------------------------------------
    srt_lines: list[str] = []
    cues: list[dict] = []
    for i, scene in enumerate(scenes, start=1):
        end = min(scene.start + scene.duration, ended)
        srt_lines += [str(i), f"{srt_time(scene.start)} --> {srt_time(end)}",
                      scene.caption, ""]
        cues.append({"index": i, "name": scene.name, "start_s": round(scene.start, 2),
                     "end_s": round(end, 2), "caption": scene.caption})
    srt_path.write_text("\n".join(srt_lines), encoding="utf-8")
    cues_path.write_text(json.dumps(cues, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[out] captions → {srt_path.name} ({len(scenes)} cues)")
    print(f"[out] cues     → {cues_path.name}")

    # ---- burn captions (best effort) ---------------------------------------
    if proc is not None and raw_path.exists():
        burn = [
            ffmpeg, "-y", "-hide_banner", "-loglevel", "warning",
            "-i", str(raw_path),
            "-vf", f"subtitles={srt_path.name}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", str(args.crf),
            "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            str(final_path),
        ]
        result = subprocess.run(burn, cwd=str(outdir), capture_output=True, text=True)
        if result.returncode == 0 and final_path.exists():
            print(f"[out] video (có phụ đề) → {final_path.name} "
                  f"{final_path.stat().st_size / 1e6:.1f} MB")
            if not args.keep_raw:
                raw_path.unlink(missing_ok=True)
        else:
            print("[warn] không burn được phụ đề (ffmpeg thiếu libass). "
                  "Video gốc + .srt vẫn dùng được:")
            print("       " + (result.stderr or "").strip().splitlines()[-1][:160])
            print(f"[out] video gốc → {raw_path.name} {raw_path.stat().st_size / 1e6:.1f} MB")

    if args.dry_run:
        print("[dry-run] không ghi video.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
