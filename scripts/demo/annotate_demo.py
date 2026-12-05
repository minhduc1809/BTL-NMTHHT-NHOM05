"""Draw red highlight boxes on the recorded demo video (G6-03 polish).

Each scene gets one or more boxes around the UI region the viewer must look at
(KPI card, the new table row, the fallback banner, the poison rows...). Boxes are
enabled only during their scene, using the cue map produced by record_demo.py.

Usage:
    python scripts/demo/annotate_demo.py                 # demo_backup_clean.mp4 -> demo_backup.mp4
    python scripts/demo/annotate_demo.py --input demo_backup.mp4 --output demo_annotated.mp4
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEMO_DIR = REPO_ROOT / "docs" / "demo"

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

# (x, y, w, h) in the 1920x1080 output frame.
# The Dashboard KPI grid is responsive: card widths differ between scenes (5 narrow +
# 1 wide vs 6 equal cards), so we highlight the whole KPI band instead of one card.
LEDS = (1072, 20, 540, 44)
BANNER = (282, 118, 1160, 70)
KPI_BAND = (278, 132, 1350, 150)
BTN_SEND = (662, 388, 282, 60)
TABLE_TOP = (266, 594, 1215, 165)      # header + first row
TABLE_SECOND = (266, 692, 1215, 140)   # second/third row
TABLE_BAND = (266, 588, 1215, 450)     # header + several rows
COL_QWAIT_TALL = (1078, 588, 195, 450)
POISON_ROWS = (784, 770, 705, 190)

# scene index -> list of boxes
SCENE_BOXES: dict[int, list[tuple[int, int, int, int]]] = {
    1: [LEDS, KPI_BAND],
    2: [BTN_SEND, TABLE_TOP],
    3: [BTN_SEND, TABLE_TOP],
    4: [TABLE_BAND, COL_QWAIT_TALL],
    5: [LEDS, BANNER, TABLE_TOP],
    6: [KPI_BAND, TABLE_BAND],
    7: [KPI_BAND, TABLE_TOP],
    8: [KPI_BAND, POISON_ROWS],
    9: [KPI_BAND, TABLE_TOP],
    10: [KPI_BAND, TABLE_TOP],
    11: [KPI_BAND, TABLE_BAND],
}


def find_ffmpeg() -> str:
    candidate = shutil.which("ffmpeg")
    if candidate:
        return candidate
    try:
        import imageio_ffmpeg  # type: ignore

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        raise SystemExit("ffmpeg not found: pip install imageio-ffmpeg")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default=str(DEMO_DIR / "demo_backup_clean.mp4"))
    parser.add_argument("--output", default=str(DEMO_DIR / "demo_backup.mp4"))
    parser.add_argument("--cues", default=str(DEMO_DIR / "demo_recording_cues.json"))
    parser.add_argument("--boxes", default=str(DEMO_DIR / "demo_boxes.json"))
    parser.add_argument("--thickness", type=int, default=4)
    parser.add_argument("--color", default="red@0.95")
    parser.add_argument("--crf", type=int, default=20)
    args = parser.parse_args()

    src = Path(args.input)
    dst = Path(args.output)
    cues = json.loads(Path(args.cues).read_text(encoding="utf-8"))
    if not src.exists():
        raise SystemExit(f"input video not found: {src}")

    detected: dict[str, dict] = {}
    boxes_path = Path(args.boxes)
    if boxes_path.exists():
        detected = json.loads(boxes_path.read_text(encoding="utf-8"))
        print(f"[annotate] dùng toạ độ dò tự động: {boxes_path.name}")

    chain: list[str] = []
    total = 0
    for cue in cues:
        idx = str(cue["index"])
        if idx in detected:
            raw_boxes = list(detected[idx]["boxes"].values())
            boxes = [(b[0], b[1], b[2] - b[0], b[3] - b[1]) for b in raw_boxes]
        else:
            boxes = SCENE_BOXES.get(int(cue["index"]), [])
        start, end = float(cue["start_s"]), float(cue["end_s"])
        for (x, y, w, h) in boxes:
            chain.append(
                f"drawbox=x={x}:y={y}:w={w}:h={h}:color={args.color}"
                f":t={args.thickness}:enable='between(t,{start:.2f},{end:.2f})'"
            )
            total += 1
        print(f"  scene {cue['index']:>2} {cue['name']:<20} {len(boxes)} box(es) "
              f"[{start:.0f}s–{end:.0f}s]")

    ffmpeg = find_ffmpeg()
    cmd = [
        ffmpeg, "-y", "-hide_banner", "-loglevel", "warning",
        "-i", str(src),
        "-vf", ",".join(chain),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", str(args.crf),
        "-pix_fmt", "yuv420p", "-r", "30", "-movflags", "+faststart",
        str(dst),
    ]
    print(f"\n[annotate] {total} box(es) → {dst.name}")
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(result.stderr[-1200:])
        return 1
    print(f"[done] {dst.name} {dst.stat().st_size / 1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
