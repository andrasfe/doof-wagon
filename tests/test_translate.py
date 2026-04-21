"""Translation tests against the hand-authored sample_module fixtures."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from doof_wagon.schemas import validate
from doof_wagon.translate import findings_to_priors, war_rig_to_priors

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = ROOT / "fixtures" / "sample_module"


@pytest.fixture
def war_rig_pass_1() -> dict:
    return json.loads((SAMPLE / "war_rig_pass_1.json").read_text())


@pytest.fixture
def specter_pass_1() -> dict:
    return json.loads((SAMPLE / "specter_pass_1.json").read_text())


@pytest.fixture
def expected_war_rig_priors() -> dict:
    return json.loads((SAMPLE / "expected_priors_pass_2_war_rig.json").read_text())


@pytest.fixture
def expected_specter_priors() -> dict:
    return json.loads((SAMPLE / "expected_priors_pass_2_specter.json").read_text())


def test_findings_to_priors_produces_war_rig_consumer(
    specter_pass_1: dict, war_rig_pass_1: dict
) -> None:
    priors = findings_to_priors(specter_pass_1, war_rig_pass_1)
    validate("priors", priors)
    assert priors["consumer"] == "war_rig"
    assert priors["module"] == "PROCESS-PAYMENT-ELIGIBILITY"
    assert priors["round"] == specter_pass_1["round"] + 1


def test_findings_to_priors_one_challenger_per_gap(
    specter_pass_1: dict, war_rig_pass_1: dict
) -> None:
    priors = findings_to_priors(specter_pass_1, war_rig_pass_1)
    gap_ids = {g["gap_id"] for g in specter_pass_1["gaps"]}
    challenger_ids = {c["finding_id"] for c in priors["challenger_inputs"]}
    assert gap_ids == challenger_ids


def test_findings_to_priors_undocumented_path_prompt_has_path_constraint(
    specter_pass_1: dict, war_rig_pass_1: dict
) -> None:
    priors = findings_to_priors(specter_pass_1, war_rig_pass_1)
    g1 = next(c for c in priors["challenger_inputs"] if c["finding_id"] == "G1")
    assert "CUSTOMER-STATUS == 'NEW'" in g1["prompt"]
    assert "missing rule" in g1["prompt"].lower()


def test_findings_to_priors_external_dep_gets_citadel_style_prompt(
    specter_pass_1: dict, war_rig_pass_1: dict
) -> None:
    priors = findings_to_priors(specter_pass_1, war_rig_pass_1)
    g3 = next(c for c in priors["challenger_inputs"] if c["finding_id"] == "G3")
    assert "PROBATION-LIMIT" in g3["prompt"]
    assert "Citadel" in g3["prompt"]


def test_findings_to_priors_never_populates_specter_fields(
    specter_pass_1: dict, war_rig_pass_1: dict
) -> None:
    priors = findings_to_priors(specter_pass_1, war_rig_pass_1)
    assert "branch_priorities" not in priors
    assert "fields_of_interest" not in priors


def test_war_rig_to_priors_produces_specter_consumer(war_rig_pass_1: dict) -> None:
    priors = war_rig_to_priors(war_rig_pass_1)
    validate("priors", priors)
    assert priors["consumer"] == "specter"
    assert priors["round"] == war_rig_pass_1["round"] + 1


def test_war_rig_to_priors_propagates_branch_priority_hints(
    war_rig_pass_1: dict, expected_specter_priors: dict
) -> None:
    priors = war_rig_to_priors(war_rig_pass_1)
    assert priors["branch_priorities"] == expected_specter_priors["branch_priorities"]


def test_war_rig_to_priors_extracts_data_source_fields(
    war_rig_pass_1: dict, expected_specter_priors: dict
) -> None:
    priors = war_rig_to_priors(war_rig_pass_1)
    priors_names = {f["name"] for f in priors["fields_of_interest"]}
    expected_names = {f["name"] for f in expected_specter_priors["fields_of_interest"]}
    # DATA_SOURCE-derived fields must be present; rule-precondition harvesting
    # may add more (that's desirable — the translator surfaces every field the
    # documented logic branches on).
    assert expected_names.issubset(priors_names)


def test_war_rig_to_priors_never_populates_war_rig_fields(war_rig_pass_1: dict) -> None:
    priors = war_rig_to_priors(war_rig_pass_1)
    assert "challenger_inputs" not in priors


def test_war_rig_to_priors_skips_non_data_source_questions() -> None:
    doc = {
        "schema_version": "1.0",
        "module": "M",
        "round": 1,
        "producer": "war_rig",
        "business_rules": [],
        "open_questions": [
            {
                "question_id": "Q1",
                "question": "Intent question",
                "hint": "INTENT",
                "target_fields": ["F1"],
            },
            {
                "question_id": "Q2",
                "question": "Branch coverage question",
                "hint": "BRANCH_COVERAGE",
                "target_fields": ["F2"],
            },
            {
                "question_id": "Q3",
                "question": "Where is F3 sourced?",
                "hint": "DATA_SOURCE",
                "target_fields": ["F3"],
            },
        ],
        "branch_priority_hints": {"high": [], "low": []},
        "dead_code_candidates": [],
        "imperator_signoff": True,
        "round_metadata": {
            "started_at": "2026-01-01T00:00:00Z",
            "completed_at": "2026-01-01T00:05:00Z",
            "war_rig_version": "0.0.1",
        },
    }
    priors = war_rig_to_priors(doc)
    field_names = {f["name"] for f in priors["fields_of_interest"]}
    assert field_names == {"F3"}


def test_findings_to_priors_validates_inputs() -> None:
    from jsonschema import ValidationError

    with pytest.raises(ValidationError):
        findings_to_priors({"schema_version": "1.0"})  # type: ignore[arg-type]


def test_war_rig_to_priors_harvests_fields_from_rule_preconditions() -> None:
    """When War Rig emits business rules but no explicit hints, the fields named
    in the preconditions become fields_of_interest and the preconditions become
    high-priority branch hints keyed by rule_id."""
    from doof_wagon.translate import war_rig_to_priors

    doc = {
        "schema_version": "1.0",
        "module": "CORPT00C",
        "round": 2,
        "producer": "war_rig",
        "business_rules": [
            {
                "rule_id": "BR001",
                "description": "Empty DFHCOMMAREA means first-time transaction.",
                "preconditions": "EIBCALEN = 0 AND CDEMO-PGM-REENTER NOT = 'Y'",
                "postconditions": "Initialize all fields and display screen.",
            },
            {
                "rule_id": "BR003",
                "description": "Custom report validates dates.",
                "preconditions": "CUSTOMI OF CORPT0AI NOT = SPACES AND LOW-VALUES",
                "postconditions": "Check SDTMMI, SDTDDI, SDTYYYY via CSUTLDTC.",
            },
        ],
        "open_questions": [],
        "branch_priority_hints": {"high": [], "low": []},
        "dead_code_candidates": [],
        "imperator_signoff": True,
        "round_metadata": {
            "started_at": "2026-01-01T00:00:00Z",
            "completed_at": "2026-01-01T00:05:00Z",
            "war_rig_version": "0.1.0",
        },
    }
    priors = war_rig_to_priors(doc)
    field_names = {f["name"] for f in priors["fields_of_interest"]}
    # COBOL identifiers extracted from preconditions:
    assert "EIBCALEN" in field_names
    assert "CDEMO-PGM-REENTER" in field_names
    assert "CUSTOMI" in field_names
    assert "CORPT0AI" in field_names

    # High-priority hints are the rule preconditions keyed by rule_id.
    high_locs = {h["location"] for h in priors["branch_priorities"]["high"]}
    assert high_locs == {"BR001", "BR003"}


def test_war_rig_to_priors_emits_seed_test_cases_from_preconditions() -> None:
    """Business rules with parseable preconditions produce seed_test_cases that
    Specter can execute directly, bypassing LLM budget for documented paths."""
    from doof_wagon.translate import war_rig_to_priors

    doc = {
        "schema_version": "1.0",
        "module": "CORPT00C",
        "round": 2,
        "producer": "war_rig",
        "business_rules": [
            {
                "rule_id": "BR001",
                "description": "First-time transaction.",
                "preconditions": "EIBCALEN = 0 AND CDEMO-PGM-REENTER NOT = 'Y'",
                "postconditions": "Initialize fields.",
            },
            {
                "rule_id": "BR002",
                "description": "Monthly report selected.",
                "preconditions": "MONTHLYI OF CORPT0AI NOT = SPACES",
                "postconditions": "Set date range to current month.",
            },
            {
                "rule_id": "BR003",
                "description": "Confirmation accepted.",
                "preconditions": "CONFIRMI = 'Y' OR CONFIRMI = 'y'",
                "postconditions": "Submit the job.",
            },
        ],
        "open_questions": [],
        "branch_priority_hints": {"high": [], "low": []},
        "dead_code_candidates": [],
        "imperator_signoff": True,
        "round_metadata": {
            "started_at": "2026-01-01T00:00:00Z",
            "completed_at": "2026-01-01T00:05:00Z",
            "war_rig_version": "0.1.0",
        },
    }
    priors = war_rig_to_priors(doc)
    seeds = priors.get("seed_test_cases", [])
    assert len(seeds) >= 3  # BR003's OR yields 2 alts; total ≥ 3

    # BR001: compound AND → one seed with both fields.
    br001_seeds = [s for s in seeds if s["source_rule_id"] == "BR001"]
    assert len(br001_seeds) == 1
    assert br001_seeds[0]["input_state"]["EIBCALEN"] == 0
    assert br001_seeds[0]["input_state"]["CDEMO-PGM-REENTER"] != "Y"

    # BR002: NOT = SPACES → non-space value.
    br002 = [s for s in seeds if s["source_rule_id"] == "BR002"][0]
    assert br002["input_state"]["MONTHLYI"] != " "

    # BR003: OR → two alternatives.
    br003_seeds = [s for s in seeds if s["source_rule_id"] == "BR003"]
    assert len(br003_seeds) == 2
    br003_values = {s["input_state"]["CONFIRMI"] for s in br003_seeds}
    assert br003_values == {"Y", "y"}

    # Every seed must have a rationale and stable seed_id.
    for s in seeds:
        assert s["rationale"]
        assert s["seed_id"].startswith("dw-seed-")


def test_war_rig_to_priors_seed_test_cases_schema_valid() -> None:
    """Priors with seed_test_cases must pass schema validation."""
    from doof_wagon.schemas import validate
    from doof_wagon.translate import war_rig_to_priors

    doc = {
        "schema_version": "1.0",
        "module": "M",
        "round": 1,
        "producer": "war_rig",
        "business_rules": [
            {
                "rule_id": "BR1",
                "description": "d",
                "preconditions": "FIELD = 'X'",
                "postconditions": "p",
            }
        ],
        "open_questions": [],
        "branch_priority_hints": {"high": [], "low": []},
        "dead_code_candidates": [],
        "imperator_signoff": True,
        "round_metadata": {
            "started_at": "2026-01-01T00:00:00Z",
            "completed_at": "2026-01-01T00:05:00Z",
            "war_rig_version": "0.1.0",
        },
    }
    priors = war_rig_to_priors(doc)
    validate("priors", priors)


def test_war_rig_to_priors_does_not_overwrite_explicit_hints() -> None:
    """Explicit branch_priority_hints win over rule-derived harvesting."""
    from doof_wagon.translate import war_rig_to_priors

    doc = {
        "schema_version": "1.0",
        "module": "M",
        "round": 1,
        "producer": "war_rig",
        "business_rules": [
            {"rule_id": "BR1", "description": "d", "preconditions": "F > 0", "postconditions": "p"},
        ],
        "open_questions": [],
        "branch_priority_hints": {
            "high": [{"location": "LINE-42", "reason": "explicit"}],
            "low": [],
        },
        "dead_code_candidates": [],
        "imperator_signoff": True,
        "round_metadata": {
            "started_at": "2026-01-01T00:00:00Z",
            "completed_at": "2026-01-01T00:05:00Z",
            "war_rig_version": "0.1.0",
        },
    }
    priors = war_rig_to_priors(doc)
    assert priors["branch_priorities"]["high"] == [
        {"location": "LINE-42", "reason": "explicit"}
    ]


def test_citadel_resolutions_propagate(specter_pass_1: dict, war_rig_pass_1: dict) -> None:
    resolutions = [
        {
            "field": "PROBATION-LIMIT",
            "source_module": "LIMITS-COPYBOOK",
            "source_location": "LIMITS-COPYBOOK:LINE-12",
            "notes": "Declared as 01 PROBATION-LIMIT PIC 9(5).",
        }
    ]
    priors = findings_to_priors(
        specter_pass_1, war_rig_pass_1, citadel_resolutions=resolutions
    )
    assert priors["citadel_resolutions"] == resolutions
