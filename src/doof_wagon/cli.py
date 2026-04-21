"""Console entry points for doof-wagon.

Thin wrappers around the validate/capture scripts so they can be invoked via
`uv run doof-wagon-validate` / `uv run doof-wagon-capture`.
"""

from __future__ import annotations

import runpy
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent.parent / "scripts"


def validate() -> int:
    sys.argv[0] = str(SCRIPTS_DIR / "validate_schemas.py")
    ns = runpy.run_path(str(SCRIPTS_DIR / "validate_schemas.py"), run_name="__main__")
    return int(ns.get("__exit_code__", 0))


def capture() -> int:
    sys.argv[0] = str(SCRIPTS_DIR / "capture_fixture.py")
    ns = runpy.run_path(str(SCRIPTS_DIR / "capture_fixture.py"), run_name="__main__")
    return int(ns.get("__exit_code__", 0))
