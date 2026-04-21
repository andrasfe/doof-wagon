"""Capture real War Rig or Specter subprocess outputs into fixtures/.

This is a skeleton — it invokes the configured CLI, saves the output, and
validates it against the appropriate schema. It does NOT attempt to handle
every edge case (timeouts, partial outputs, priors feedback loops). For a
full capture session, wrap this script in orchestrate-module and replay
round_<N>/*.json into fixtures/<module>/.

Usage:
    python scripts/capture_fixture.py war_rig <module_name> <target_file> [--priors <path>]
    python scripts/capture_fixture.py specter  <module_name> <ast_file>    [--priors <path>]
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from doof_wagon.schemas import validate  # noqa: E402


def _fixture_path(tool: str, module_name: str, priors: Path | None) -> Path:
    suffix = "_with_priors" if priors is not None else "_pass_1"
    out = ROOT / "fixtures" / module_name / f"{tool}{suffix}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    return out


def _invoke_war_rig(target: Path, output: Path, priors: Path | None) -> int:
    cmd = ["war-rig", "analyze", str(target), "--doof-wagon-output", str(output)]
    if priors is not None:
        cmd.extend(["--priors", str(priors)])
    print(f"[capture] running: {' '.join(cmd)}")
    return subprocess.call(cmd)


def _invoke_specter(target: Path, output: Path, priors: Path | None) -> int:
    cmd = [sys.executable, "-m", "specter", str(target), "--doof-wagon-output", str(output)]
    if priors is not None:
        cmd.extend(["--priors", str(priors)])
    print(f"[capture] running: {' '.join(cmd)}")
    return subprocess.call(cmd)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tool", choices=["war_rig", "specter"])
    parser.add_argument("module_name")
    parser.add_argument("target", type=Path, help="File path War Rig or Specter should analyze")
    parser.add_argument("--priors", type=Path, default=None)
    args = parser.parse_args()

    output = _fixture_path(args.tool, args.module_name, args.priors)
    if args.tool == "war_rig":
        rc = _invoke_war_rig(args.target, output, args.priors)
        schema_name = "open_questions"
    else:
        rc = _invoke_specter(args.target, output, args.priors)
        schema_name = "findings"

    if rc != 0:
        print(f"[capture] subprocess exited with {rc}; output may be incomplete at {output}")
        return rc

    if not output.exists():
        print(f"[capture] expected output not found at {output}")
        return 1

    import json
    try:
        instance = json.loads(output.read_text())
        validate(schema_name, instance)
    except Exception as e:  # noqa: BLE001
        print(f"[capture] output failed schema validation ({schema_name}): {e}")
        return 2

    print(f"[capture] saved validated fixture at {output.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    __exit_code__ = main()
    sys.exit(__exit_code__)
