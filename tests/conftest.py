"""Pytest bootstrap: make repo root (shared/) and finance-service (app/) importable."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for entry in (ROOT, ROOT / "finance-service"):
    resolved = str(entry)
    if resolved not in sys.path:
        sys.path.insert(0, resolved)
