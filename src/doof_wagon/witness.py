"""Witness: classify a module's round-over-round progress.

Backs the `witness` skill. This is a best-effort rules-based helper — the SPEC is
explicit that witness decisions are judgment calls, so the skill's reasoning takes
precedence. This code produces a default classification and exposes the inputs a
human reviewer would want to see in the rationale.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

Decision = str  # one of: CONVERGED, ITERATE, STABLE_DISAGREEMENT, MAX_ROUNDS_REACHED


@dataclass
class RoundSnapshot:
    round_num: int
    gap_ids: set[str]
    gap_types: set[str]
    open_question_ids: set[str]

    @classmethod
    def from_paths(
        cls,
        round_num: int,
        war_rig_out_path: Path,
        specter_out_path: Path,
    ) -> RoundSnapshot:
        open_qs_ids: set[str] = set()
        if war_rig_out_path.exists():
            data = json.loads(war_rig_out_path.read_text())
            open_qs_ids = {q["question_id"] for q in data.get("open_questions", [])}

        gap_ids: set[str] = set()
        gap_types: set[str] = set()
        if specter_out_path.exists():
            data = json.loads(specter_out_path.read_text())
            for g in data.get("gaps", []):
                gap_ids.add(g["gap_id"])
                gap_types.add(g["type"])

        return cls(round_num, gap_ids, gap_types, open_qs_ids)


@dataclass
class WitnessResult:
    decision: Decision
    rationale: str
    snapshots: list[RoundSnapshot]


def classify(
    snapshots: list[RoundSnapshot],
    *,
    max_rounds: int,
) -> WitnessResult:
    """Apply the SPEC's four-state classification."""
    if not snapshots:
        return WitnessResult(
            decision="ITERATE",
            rationale="No rounds yet; a first round is required.",
            snapshots=[],
        )

    latest = snapshots[-1]
    if latest.round_num >= max_rounds:
        return WitnessResult(
            decision="MAX_ROUNDS_REACHED",
            rationale=(
                f"Round {latest.round_num} reached max_rounds={max_rounds}. "
                f"Residue: {len(latest.gap_ids)} gap(s), {len(latest.open_question_ids)} open question(s)."
            ),
            snapshots=snapshots,
        )

    if len(snapshots) == 1:
        return WitnessResult(
            decision="ITERATE",
            rationale=(
                "First round complete; coupling loop has not yet had a chance to produce feedback. "
                f"Round 1 gaps: {sorted(latest.gap_ids)}. Round 1 open questions: {sorted(latest.open_question_ids)}."
            ),
            snapshots=snapshots,
        )

    prior = snapshots[-2]
    introduced = latest.gap_ids - prior.gap_ids
    resolved = prior.gap_ids - latest.gap_ids
    persisted = latest.gap_ids & prior.gap_ids
    new_types = latest.gap_types - prior.gap_types

    if len(snapshots) >= 3:
        prior2 = snapshots[-3]
        stale_across_three = persisted & prior2.gap_ids - (prior2.gap_ids - prior.gap_ids)
        if stale_across_three and not introduced and not resolved:
            return WitnessResult(
                decision="STABLE_DISAGREEMENT",
                rationale=(
                    f"Gaps {sorted(stale_across_three)} have persisted unchanged across 3+ rounds. "
                    "Neither War Rig nor Specter has produced new signal. Escalating to human review."
                ),
                snapshots=snapshots,
            )

    if not new_types and (len(latest.gap_ids) <= len(prior.gap_ids)):
        return WitnessResult(
            decision="CONVERGED",
            rationale=(
                f"Round {latest.round_num} introduced no new gap types; residue is stable or shrinking. "
                f"Resolved: {sorted(resolved) or '(none)'}. Persisted: {sorted(persisted) or '(none)'}. "
                f"Introduced: {sorted(introduced) or '(none)'}."
            ),
            snapshots=snapshots,
        )

    return WitnessResult(
        decision="ITERATE",
        rationale=(
            f"Round {latest.round_num} generated new signal. "
            f"Introduced gaps: {sorted(introduced) or '(none)'}; "
            f"new gap types: {sorted(new_types) or '(none)'}; "
            f"resolved: {sorted(resolved) or '(none)'}. "
            "Another round can plausibly act on this."
        ),
        snapshots=snapshots,
    )


def snapshots_from_work_dir(work_dir: Path) -> list[RoundSnapshot]:
    """Build snapshots from all round_* directories under a work_dir."""
    round_dirs = sorted(
        (p for p in work_dir.iterdir() if p.is_dir() and p.name.startswith("round_")),
        key=lambda p: int(p.name.split("_", 1)[1]),
    )
    snapshots: list[RoundSnapshot] = []
    for rd in round_dirs:
        round_num = int(rd.name.split("_", 1)[1])
        snapshots.append(
            RoundSnapshot.from_paths(
                round_num,
                rd / "war_rig_out.json",
                rd / "specter_out.json",
            )
        )
    return snapshots


def format_decision_log_entry(
    round_num: int,
    result: WitnessResult,
    next_action: str,
    timestamp_iso: str,
) -> str:
    """Format a decision-log section per SPEC §Decision Log Format."""
    return (
        f"## Round {round_num} — witness decision\n"
        f"**Timestamp:** {timestamp_iso}\n"
        f"**Decision:** {result.decision}\n"
        f"**Rationale:** {result.rationale}\n"
        f"**Next action:** {next_action}\n"
    )


def next_action_for(decision: Decision, next_round: int) -> str:
    if decision == "CONVERGED":
        return "synthesize-module"
    if decision == "MAX_ROUNDS_REACHED":
        return "synthesize-module (budget exhausted)"
    if decision == "STABLE_DISAGREEMENT":
        return "synthesize-module with HUMAN_REVIEW residue"
    return f"translate-findings-to-priors → war-rig round {next_round}"


def _noop() -> Any:
    return None
