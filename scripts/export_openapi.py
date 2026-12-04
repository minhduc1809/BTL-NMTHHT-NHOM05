"""Export OpenAPI 3.1 YAML specs directly from Academic & Finance FastAPI apps (G3-14)."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = REPO_ROOT / "docs" / "openapi"
TARGETS = (
    (REPO_ROOT / "academic-service", "app.main", OUT_DIR / "openapi-academic.yaml"),
    (REPO_ROOT / "finance-service", "app.api", OUT_DIR / "openapi-finance.yaml"),
)


def _load_openapi(service_dir: Path, module_name: str) -> dict:
    for mod in [k for k in sys.modules if k == "app" or k.startswith("app.")]:
        del sys.modules[mod]
    sys.path = [str(service_dir), str(REPO_ROOT)] + [
        p for p in sys.path if p not in {str(service_dir), str(REPO_ROOT)}
    ]
    return importlib.import_module(module_name).app.openapi()


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for service_dir, module_name, out_path in TARGETS:
        spec = _load_openapi(service_dir, module_name)
        out_path.write_text(
            yaml.safe_dump(spec, sort_keys=False, allow_unicode=True),
            encoding="utf-8",
            newline="\n",
        )
        print(f"Exported {out_path.relative_to(REPO_ROOT)} ({len(spec.get('paths', {}))} paths)")


if __name__ == "__main__":
    main()
