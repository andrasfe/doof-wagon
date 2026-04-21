"""Schema loading and validation helpers.

All schemas are JSON Schema Draft 2020-12, lifted from SPEC §Schemas.
Versioned; additive changes stay within v1, breaking changes require a new version file.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

SCHEMAS_DIR = Path(__file__).resolve().parent.parent.parent / "schemas"

SCHEMA_FILES = {
    "priors": "priors.schema.v1.json",
    "findings": "findings.schema.v1.json",
    "open_questions": "open_questions.schema.v1.json",
    "synthesis": "synthesis.schema.v1.json",
    "citadel_query": "citadel_query.schema.v1.json",
}


@lru_cache(maxsize=None)
def load_schema(name: str) -> dict[str, Any]:
    """Load a schema by short name (e.g. 'priors'). Raises KeyError if unknown."""
    if name not in SCHEMA_FILES:
        raise KeyError(f"Unknown schema: {name!r}. Known: {sorted(SCHEMA_FILES)}")
    path = SCHEMAS_DIR / SCHEMA_FILES[name]
    with path.open() as f:
        return json.load(f)


def validator(name: str) -> Draft202012Validator:
    """Return a cached validator for the named schema."""
    schema = load_schema(name)
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def validate(name: str, instance: Any) -> None:
    """Validate `instance` against the named schema. Raises jsonschema.ValidationError."""
    validator(name).validate(instance)
