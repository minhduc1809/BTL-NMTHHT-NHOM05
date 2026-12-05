"""Detect the real UI regions of the demo recording per scene (pixel based).

The Dashboard grid is responsive (card widths change between scenes) and the
fallback banner shifts everything down, so hard-coded coordinates drift. This
script samples frames of each scene and finds the regions by colour structure:

  * KPI band        -> rows of near-white pixels in the top region
  * table card      -> the wide white block below the form (width > 1100 px)
  * send buttons    -> blue (SYNC) + orange (ASYNC) fills
  * status LEDs     -> pale green / pale red badges in the header
  * fallback banner -> pale yellow strip
  * poison rows     -> pale red VALIDATION_REJECTED badges inside the table

Output: docs/demo/demo_boxes.json (corner boxes [x0, y0, x1, y1] per scene).
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[2]
DEMO_DIR = REPO_ROOT / "docs" / "demo"

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

PAD = 8
ROW_PITCH = 44


def find_ffmpeg() -> str:
    try:
        import imageio_ffmpeg  # type: ignore

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        raise SystemExit("ffmpeg not found: pip install imageio-ffmpeg")


def bbox_from_mask(mask: np.ndarray, min_px: int = 40):
    ys, xs = np.where(mask)
    if xs.size < min_px:
        return None
    return [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]


def union(a, b):
    if a is None:
        return b
    if b is None:
        return a
    return [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]


def pad(box, pad=PAD, size=(1920, 1080)):
    if box is None:
        return None
    w, h = size
    return [
        max(0, box[0] - pad),
        max(0, box[1] - pad),
        min(w, box[2] + pad),
        min(h, box[3] + pad),
    ]


def detect(frame_path: Path) -> dict:
    arr = np.asarray(Image.open(frame_path).convert("RGB"))
    h, w, _ = arr.shape
    r, g, b = arr[:, :, 0].astype(int), arr[:, :, 1].astype(int), arr[:, :, 2].astype(int)
    out: dict = {}

    white = (r >= 250) & (g >= 250) & (b >= 250)

    # ---- KPI band: white card row in the upper area ------------------------
    band = np.zeros_like(white)
    band[125:285, 250:w - 250] = True
    rows = np.where((white & band).sum(axis=1) > 600)[0]
    if rows.size:
        y0, y1 = int(rows.min()), int(rows.max())
        cols = np.where((white & band)[y0:y1 + 1].sum(axis=0) > 15)[0]
        out["kpi"] = [int(cols.min()), y0, int(cols.max()) + 1, y1 + 1]

    # ---- Table: anchor on the header row (many column labels) --------------
    lum = (r * 299 + g * 587 + b * 114) // 1000
    text = lum < 170
    zone = np.zeros_like(text)
    zone[500:985, 280:w - 230] = True
    masked = text & zone
    counts = masked.sum(axis=1)
    rows = np.where(counts > 20)[0]
    if rows.size:
        groups: list[list[int]] = []
        for y in rows:
            if groups and y - groups[-1][-1] <= 6:
                groups[-1].append(int(y))
            else:
                groups.append([int(y)])
        bands = [(gr[0], gr[-1]) for gr in groups if len(gr) >= 5]

        def clusters(band) -> int:
            cols = np.where(masked[band[0]:band[1] + 1].sum(axis=0) > 0)[0]
            if not cols.size:
                return 0
            n, prev = 1, cols[0]
            for c in cols[1:]:
                if c - prev > 18:
                    n += 1
                prev = c
            return n

        header_idx = next((i for i, bd in enumerate(bands) if clusters(bd) >= 8), None)
        if header_idx is not None:
            header = bands[header_idx]
            cols = np.where(masked[header[0]:bands[-1][1] + 1].sum(axis=0) > 0)[0]
            tx0, tx1 = int(cols.min()), int(cols.max()) + 1
            first_row = bands[header_idx + 1] if header_idx + 1 < len(bands) else header
            pitch = max(30, first_row[0] - header[0])
            top = max(0, header[0] - 10)
            out["table_card"] = [tx0, top, tx1, bands[-1][1] + 8]
            out["table_top"] = [tx0, top, tx1, min(h, first_row[1] + pitch)]
            out["table_band"] = [tx0, top, tx1, min(h, first_row[1] + pitch * 7)]
            span = tx1 - tx0
            out["queue_wait_col"] = [int(tx0 + span * 0.60), top,
                                     int(tx0 + span * 0.72), min(h, first_row[1] + pitch * 7)]

    # ---- buttons ----------------------------------------------------------
    blue = (b >= 150) & (r <= 120) & (60 <= g) & (g <= 170)
    orange = (r >= 225) & (115 <= g) & (g <= 205) & (b <= 95)
    zone = np.zeros_like(blue)
    zone[380:470, 620:1060] = True
    out["buttons"] = bbox_from_mask((blue | orange) & zone, 300)

    # ---- header LEDs ------------------------------------------------------
    pale_green = (g >= 240) & (g - r >= 4) & (g - b >= 1)
    pale_red = (r >= 245) & (r - g >= 12) & (r - b >= 12)
    zone = np.zeros_like(blue)
    zone[18:74, 1000:w - 20] = True
    out["leds"] = bbox_from_mask((pale_green | pale_red) & zone, 300)

    # ---- graceful fallback banner ----------------------------------------
    pale_yellow = (r >= 248) & (g >= 236) & (175 <= b) & (b <= 225)
    zone = np.zeros_like(blue)
    zone[100:215, 250:w - 200] = True
    out["banner"] = bbox_from_mask(pale_yellow & zone, 500)

    # ---- poison rows (pale red badge inside the table) --------------------
    if "table_card" in out:
        pink = (r >= 250) & (222 <= g) & (g <= 238) & (222 <= b) & (b <= 238)
        tx0, ty0, tx1, ty1 = out["table_card"]
        zone = np.zeros_like(pink)
        zone[ty0:ty1, tx0:tx1] = True
        badge = bbox_from_mask(pink & zone, 120)
        if badge:
            badge[0], badge[2] = max(badge[0], tx0), min(badge[2], tx1)
        if badge:
            out["poison"] = [tx0, max(ty0, badge[1] - 8), tx1, min(ty1, badge[3] + 8)]

    return out


def frames_for(ffmpeg: str, video: Path, times: list[float], tmp: Path) -> list[Path]:
    paths = []
    for i, t in enumerate(times):
        dst = tmp / f"f_{i}_{t:.1f}.png"
        subprocess.run(
            [ffmpeg, "-hide_banner", "-loglevel", "error", "-ss", f"{t:.2f}",
             "-i", str(video), "-frames:v", "1", "-y", str(dst)],
            check=True, capture_output=True,
        )
        if dst.exists():
            paths.append(dst)
    return paths


SCENE_MAP = {
    "kpi": "kpi",
    "buttons": "buttons",
    "leds": "leds",
    "banner": "banner",
    "table_top": "table_top",
    "table_band": "table_band",
    "queue_wait_col": "queue_wait_col",
    "poison": "poison",
}

SCENES = {
    # KPI cards are deliberately NOT boxed: the card that just updated receives an
    # amber tint, which breaks colour-based card detection (the box then lands on the
    # neighbouring card). Only regions verified frame by frame are highlighted; the
    # KPI values are explained by the burned-in captions.
    1: ["leds"],
    2: ["buttons", "table_top"],
    3: ["buttons", "table_top"],
    4: ["table_band", "queue_wait_col"],
    5: ["leds", "banner", "table_top"],
    6: ["table_band"],
    7: ["table_top"],
    8: ["table_band"],
    9: ["table_top"],
    10: ["table_top"],
    11: ["table_band"],
}


def main() -> int:
    cues = json.loads((DEMO_DIR / "demo_recording_cues.json").read_text(encoding="utf-8"))
    video = DEMO_DIR / "demo_backup_clean.mp4"
    if not video.exists():
        raise SystemExit("missing demo_backup_clean.mp4")
    ffmpeg = find_ffmpeg()

    result: dict[str, dict] = {}
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        for cue in cues:
            start, end = float(cue["start_s"]), float(cue["end_s"])
            samples = [start + 2, (start + end) / 2, end - 2]
            anchors: dict[str, list[int] | None] = {}
            for frame in frames_for(ffmpeg, video, samples, tmp):
                for key, box in detect(frame).items():
                    anchors[key] = union(anchors.get(key), box)
            wanted = SCENES.get(int(cue["index"]), ["kpi", "table_top"])
            boxes = {}
            for name in wanted:
                source = SCENE_MAP.get(name, name)
                box = pad(anchors.get(source), pad=4 if name == "kpi" else PAD)
                if box is None and name == "poison":
                    box = pad(anchors.get("table_band"))
                if box is not None:
                    boxes[name] = box
            result[str(cue["index"])] = {"name": cue["name"], "boxes": boxes}
            print(f"  scene {cue['index']:>2} {cue['name']:<20} " +
                  " | ".join(f"{k}={v}" for k, v in boxes.items()))

    out_path = DEMO_DIR / "demo_boxes.json"
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n[done] {out_path.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
