"""Tests for the COBOL precondition parser.

Focus on the common patterns War Rig actually produces. Partial parses are
fine — the goal is field → value pairs that Specter can seed, not full
semantic equivalence.
"""

from __future__ import annotations

from doof_wagon.precondition_parser import parse_precondition


def test_empty_returns_empty() -> None:
    assert parse_precondition("") == []
    assert parse_precondition("   ") == []


def test_simple_equality_quoted_string() -> None:
    [state] = parse_precondition("CONFIRMI = 'Y'")
    assert state == {"CONFIRMI": "Y"}


def test_simple_equality_double_quote() -> None:
    [state] = parse_precondition('FIELD = "ABC"')
    assert state == {"FIELD": "ABC"}


def test_equality_with_of_qualifier() -> None:
    """`FIELD OF GROUP` → bare FIELD."""
    [state] = parse_precondition("MONTHLYI OF CORPT0AI = 'Y'")
    assert state == {"MONTHLYI": "Y"}


def test_not_equals_spaces_yields_non_space() -> None:
    [state] = parse_precondition("MONTHLYI NOT = SPACES")
    assert state["MONTHLYI"] != " "
    assert state["MONTHLYI"].strip() != ""


def test_not_equals_low_values_yields_non_low() -> None:
    [state] = parse_precondition("CUSTOMI NOT = LOW-VALUES")
    assert state["CUSTOMI"] not in ("\x00", "")


def test_equals_zero() -> None:
    [state] = parse_precondition("EIBCALEN = ZERO")
    assert state == {"EIBCALEN": 0}


def test_equals_zeros_plural() -> None:
    [state] = parse_precondition("EIBCALEN = ZEROS")
    assert state == {"EIBCALEN": 0}


def test_and_compound() -> None:
    [state] = parse_precondition(
        "MONTHLYI NOT = SPACES AND PAYMENT-AMOUNT > 100"
    )
    assert state["MONTHLYI"] != " "
    assert state["PAYMENT-AMOUNT"] == 101  # > 100 → 101


def test_numeric_comparison_ge() -> None:
    [state] = parse_precondition("PAYMENT-AMOUNT >= 50")
    assert state == {"PAYMENT-AMOUNT": 50}


def test_numeric_comparison_lt() -> None:
    [state] = parse_precondition("FIELD < 100")
    assert state == {"FIELD": 99}


def test_or_produces_multiple_seeds() -> None:
    seeds = parse_precondition("CONFIRMI = 'Y' OR CONFIRMI = 'N'")
    assert len(seeds) == 2
    assert {"CONFIRMI": "Y"} in seeds
    assert {"CONFIRMI": "N"} in seeds


def test_real_world_compound_from_corpt00c() -> None:
    """The kind of string War Rig actually emits for CORPT00C rules."""
    [state] = parse_precondition(
        "MONTHLYI OF CORPT0AI NOT = SPACES AND LOW-VALUES"
    )
    # `AND LOW-VALUES` is a dangling compound; we at least parse MONTHLYI.
    assert "MONTHLYI" in state
    assert state["MONTHLYI"] != " "


def test_cicompoundform_dfhcommarea() -> None:
    """BR001 round 2 style: `EIBCALEN = 0 AND CDEMO-PGM-REENTER NOT = 'Y'`."""
    [state] = parse_precondition(
        "EIBCALEN = 0 AND CDEMO-PGM-REENTER NOT = 'Y'"
    )
    assert state["EIBCALEN"] == 0
    assert state["CDEMO-PGM-REENTER"] != "Y"


def test_unparseable_clause_produces_partial_state() -> None:
    """When one clause can't be parsed, the others are still useful."""
    [state] = parse_precondition(
        "MONTHLYI = 'Y' AND GARBAGE LEFT OVER NONSENSE"
    )
    # Left-hand clause should still be captured.
    assert state == {"MONTHLYI": "Y"}


def test_no_parseable_clauses_returns_empty() -> None:
    assert parse_precondition("ENTIRELY UNPARSEABLE GARBAGE") == []
