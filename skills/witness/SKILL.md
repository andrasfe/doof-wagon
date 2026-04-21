---
name: witness
description: Decide whether a module has converged, needs another round, or should escalate to human review. Reads all round artifacts for a module and applies judgment (not thresholds) to classify the module state. Use after every round completes, before deciding whether to loop or synthesize. Writes rationale to decisions.log.
---

# witness

Look at everything the module has produced so far and call the round: converge, iterate, or escalate. This is a judgment call, not a threshold check. Read the artifacts carefully and write a rationale that a human reviewer could defend months later.

## Inputs

- `module_name` — string.
- `work_dir` — path, default `work/<module_name>`.

## Outputs

- A decision string: one of `CONVERGED`, `ITERATE`, `STABLE_DISAGREEMENT`, `MAX_ROUNDS_REACHED`.
- An appended section in `<work_dir>/decisions.log` documenting the decision.

## Classification

- **CONVERGED** — no new gap *types* were introduced this round AND the residue (remaining gaps) is stable or shrinking compared to the prior round. Stability of *set of gaps* matters more than count; a round that resolves two gaps and introduces none is convergence even if the count dropped by two.
- **ITERATE** — this round generated new signal that the other system can plausibly act on. Examples: Specter found a new UNDOCUMENTED_PATH that War Rig hasn't seen, or War Rig added a new branch priority hint that Specter hasn't yet consumed. Another round has a real chance of resolving something.
- **STABLE_DISAGREEMENT** — the same gaps have persisted across 2+ rounds unchanged. The two systems have said what they're going to say. Escalate to a human — further rounds will waste budget.
- **MAX_ROUNDS_REACHED** — the orchestrator has hit `max_rounds` for this module. Synthesize with whatever we have.

## Procedure

1. List all `round_*/` directories under `<work_dir>`. Read each `war_rig_out.json` and `specter_out.json`.
2. For each round, extract: the set of gap `type`s, the set of gap `gap_id`s, the War Rig `open_questions` IDs, the branch priority hints.
3. Compare the latest round to the previous round:
   - Set-diff gap_ids: how many resolved, how many introduced, how many persist?
   - Set-diff gap types: any *new* types this round?
   - Has either side produced signal the other hasn't yet consumed?
4. Apply classification. If max_rounds is reached regardless, classify `MAX_ROUNDS_REACHED` and override other classifications.
5. Append a decision-log section in the format:
   ```markdown
   ## Round N — witness decision
   **Timestamp:** <ISO-8601>
   **Decision:** <CONVERGED | ITERATE | STABLE_DISAGREEMENT | MAX_ROUNDS_REACHED>
   **Rationale:** <2-4 sentences explaining what changed or didn't, with specific gap IDs or question IDs>
   **Next action:** <concrete next skill invocation, or "synthesize-module">
   ```
6. Return the decision string.

## Why judgment over thresholds

A threshold like "converge if <2 new gaps" is easy to write and almost always wrong — two gaps could be trivial or catastrophic depending on severity and type. The SPEC deliberately pushes this decision to the model so that context (severity of gaps, nature of residue, budget remaining) informs the call. Read the artifacts. Decide. Write the rationale like a human who'll have to defend it in review.
