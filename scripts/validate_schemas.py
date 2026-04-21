"""Validate every JSON artifact under fixtures/ and work/ against its schema.

Filename → schema mapping follows the SPEC conventions:
- `*war_rig*.json`                  → open_questions schema
- `*specter*.json` (except priors)  → findings schema
- `*priors*.json`                   → priors schema
- `synthesis.json`                  → synthesis schema
- `citadel_query*.json` or  in a
  directory named citadel_in        → citadel_query schema

Exit 0 if everything validates, 1 if any file fails. Prints one line per file.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Ensure the local src/ is on sys.path so we can import doof_wagon without install.
sys.path.insert(0, str(ROOT / "src"))

import json  # noqa: E402

from jsonschema import Draft202012Validator, ValidationError  # noqa: E402

from doof_wagon.schemas import SCHEMAS_DIR, load_schema  # noqa: E402


def _schema_for(path: Path) -> str | None:
    name = path.name.lower()
    parent = path.parent.name.lower()
    if "priors" in name:
        return "priors"
    if name == "synthesis.json":
        return "synthesis"
    if "war_rig" in name or "open_questions" in name:
        return "open_questions"
    if "specter" in name or name.startswith("findings"):
        return "findings"
    if "citadel_query" in name or parent in ("citadel_in", "citadel_queries"):
        return "citadel_query"
    return None


def _iter_json_files() -> list[Path]:
    roots = [ROOT / "fixtures", ROOT / "work"]
    files: list[Path] = []
    for r in roots:
        if r.exists():
            files.extend(sorted(p for p in r.rglob("*.json") if p.is_file()))
    return files


def main() -> int:
    # Self-check every schema is a valid Draft 2020-12 document.
    ok = True
    for name in ("priors", "findings", "open_questions", "synthesis", "citadel_query"):
        schema = load_schema(name)
        try:
            Draft202012Validator.check_schema(schema)
            print(f"[schema-ok] {name}")
        except Exception as e:  # noqa: BLE001
            print(f"[schema-fail] {name}: {e}")
            ok = False

    for path in _iter_json_files():
        rel = path.relative_to(ROOT)
        schema_name = _schema_for(path)
        if schema_name is None:
            print(f"[skip]   {rel} (no schema match)")
            continue
        try:
            instance = json.loads(path.read_text())
        except json.JSONDecodeError as e:
            print(f"[bad-json] {rel}: {e}")
            ok = False
            continue

        validator = Draft202012Validator(load_schema(schema_name))
        try:
            validator.validate(instance)
            print(f"[ok]     {rel}  ({schema_name})")
        except ValidationError as e:
            print(f"[fail]   {rel}  ({schema_name}): {e.message} at /{'/'.join(str(p) for p in e.absolute_path)}")
            ok = False

    return 0 if ok else 1


if __name__ == "__main__":
    __exit_code__ = main()
    sys.exit(__exit_code__)
