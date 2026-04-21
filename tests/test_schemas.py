"""Schema validation tests.

Asserts that every JSON Schema we ship is itself a valid Draft 2020-12 document,
and that every fixture validates against its intended schema.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator, ValidationError

from doof_wagon.schemas import SCHEMA_FILES, SCHEMAS_DIR, load_schema, validate

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "fixtures"


@pytest.mark.parametrize("name", sorted(SCHEMA_FILES))
def test_schema_is_valid_draft_2020_12(name: str) -> None:
    schema = load_schema(name)
    Draft202012Validator.check_schema(schema)


@pytest.mark.parametrize("name,filename", sorted(SCHEMA_FILES.items()))
def test_schema_has_expected_id(name: str, filename: str) -> None:
    schema = load_schema(name)
    assert schema.get("$schema") == "https://json-schema.org/draft/2020-12/schema"
    assert filename in schema.get("$id", "")


def _fixture_pairs() -> list[tuple[str, Path]]:
    pairs: list[tuple[str, Path]] = []
    if not FIXTURES.exists():
        return pairs
    for p in sorted(FIXTURES.rglob("*.json")):
        name = p.name
        if "priors" in name:
            pairs.append(("priors", p))
        elif "war_rig" in name or "open_questions" in name:
            pairs.append(("open_questions", p))
        elif "specter" in name or name.startswith("findings"):
            pairs.append(("findings", p))
        elif name == "synthesis.json":
            pairs.append(("synthesis", p))
        elif "citadel_query" in name:
            pairs.append(("citadel_query", p))
    return pairs


@pytest.mark.parametrize("schema_name,path", _fixture_pairs(), ids=lambda x: str(x))
def test_fixture_validates(schema_name: str, path: Path) -> None:
    instance = json.loads(path.read_text())
    validate(schema_name, instance)


def test_priors_rejects_specter_consumer_with_challenger_inputs() -> None:
    """Consumer-specific fields are enforced: specter priors must not carry challenger_inputs."""
    bad = {
        "schema_version": "1.0",
        "module": "M",
        "round": 2,
        "consumer": "specter",
        "challenger_inputs": [
            {
                "finding_id": "G",
                "finding_type": "UNDOCUMENTED_PATH",
                "location": "L",
                "evidence": {},
                "prompt": "x",
            }
        ],
    }
    with pytest.raises(ValidationError):
        validate("priors", bad)


def test_priors_rejects_war_rig_consumer_with_branch_priorities() -> None:
    bad = {
        "schema_version": "1.0",
        "module": "M",
        "round": 2,
        "consumer": "war_rig",
        "branch_priorities": {"high": [], "low": []},
    }
    with pytest.raises(ValidationError):
        validate("priors", bad)


def test_schema_dir_exists() -> None:
    assert SCHEMAS_DIR.exists()
    for filename in SCHEMA_FILES.values():
        assert (SCHEMAS_DIR / filename).exists()
