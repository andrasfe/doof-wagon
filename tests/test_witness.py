"""Witness classification tests."""

from __future__ import annotations

from doof_wagon.witness import (
    RoundSnapshot,
    classify,
    next_action_for,
)


def _snap(round_num: int, gaps: dict[str, str], questions: set[str] | None = None) -> RoundSnapshot:
    """Helper. `gaps` is a mapping gap_id -> gap_type."""
    return RoundSnapshot(
        round_num=round_num,
        gap_ids=set(gaps.keys()),
        gap_types=set(gaps.values()),
        open_question_ids=questions or set(),
    )


def test_no_rounds_yields_iterate() -> None:
    result = classify([], max_rounds=4)
    assert result.decision == "ITERATE"


def test_first_round_always_iterates() -> None:
    snap = _snap(1, {"G1": "UNDOCUMENTED_PATH"})
    result = classify([snap], max_rounds=4)
    assert result.decision == "ITERATE"


def test_convergence_when_residue_shrinks_and_no_new_types() -> None:
    r1 = _snap(1, {"G1": "UNDOCUMENTED_PATH", "G2": "ALIASED_INTENT"})
    r2 = _snap(2, {"G1": "UNDOCUMENTED_PATH"})
    result = classify([r1, r2], max_rounds=4)
    assert result.decision == "CONVERGED"


def test_iterate_when_new_gap_type_introduced() -> None:
    r1 = _snap(1, {"G1": "UNDOCUMENTED_PATH"})
    r2 = _snap(2, {"G1": "UNDOCUMENTED_PATH", "G3": "ALIASED_INTENT"})
    result = classify([r1, r2], max_rounds=4)
    assert result.decision == "ITERATE"


def test_max_rounds_reached_overrides() -> None:
    r1 = _snap(1, {"G1": "UNDOCUMENTED_PATH"})
    r2 = _snap(2, {"G1": "UNDOCUMENTED_PATH"})
    r3 = _snap(3, {"G1": "UNDOCUMENTED_PATH"})
    r4 = _snap(4, {"G1": "UNDOCUMENTED_PATH"})
    result = classify([r1, r2, r3, r4], max_rounds=4)
    assert result.decision == "MAX_ROUNDS_REACHED"


def test_next_action_for_converged_goes_to_synthesis() -> None:
    assert next_action_for("CONVERGED", 3) == "synthesize-module"


def test_next_action_for_iterate_points_to_next_war_rig_round() -> None:
    assert "war-rig round 3" in next_action_for("ITERATE", 3)
