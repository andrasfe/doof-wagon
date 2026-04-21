---
name: synthesize-module
description: Produce the final synthesis artifact when a module's orchestration loop terminates. Merges War Rig's final intent with Specter's final coverage, classifies residual gaps with recommended actions, computes a resonance score, and for HUMAN_REVIEW residues invokes War Rig's ticketing system to assign tickets. Use once per module at the end of orchestrate-module.
---

# synthesize-module

Close out a module. Merge everything, classify what's left, open tickets for human-review residues, write `synthesis.json`.

## Inputs

- `module_name` — string.
- `work_dir` — path, default `work/<module_name>`.
- `converged` — boolean, from the witness decision.
- `max_rounds` — integer, passed through from orchestrate-module for logging context.

## Outputs

- `<work_dir>/synthesis.json` — conforms to `schemas/synthesis.schema.v1.json`.

## Procedure

1. Identify the latest round's `war_rig_out.json` and `specter_out.json`. These are the "final" artifacts for the module.
2. **Derive `war_rig_intent`.** Construct a brief natural-language summary from War Rig's `business_rules` — one paragraph describing the module's intent as documented. Prefer the rule descriptions in rule_id order.
3. **Copy `specter_coverage`** from the final findings' `coverage` (just `paths_total` and `paths_covered`).
4. **Resolve gaps.** A gap from any round is `resolved` if it no longer appears in the final round's `gaps`. For each resolved gap, write a short resolution note describing what happened (e.g., "War Rig added rule R3 in round 2 covering this path"). If you can't reconstruct the exact resolution, say so.
5. **Classify residue.** For each gap in the final round:
   - `EXTERNAL_DEPENDENCY_UNRESOLVED` with an unresolved Citadel query → `recommended_action: CITADEL_TRACE`.
   - `ALIASED_INTENT` or `UNREACHABLE_RULE` with HIGH severity → `recommended_action: HUMAN_REVIEW`.
   - Otherwise → `recommended_action: DEFER`.
6. **Open tickets for HUMAN_REVIEW residues.** For each such residue, write a small JSON file describing it to a temporary location, invoke War Rig's ticketing hook via `war-rig doof-wagon-create-ticket <residue.json>`, capture the returned `ticket_id` from stdout, and populate `residue[i].ticket_id`. If ticketing fails, set `ticket_id: null` and note the failure in the decision log.
7. **Compute resonance score.** `resonance_score = war_rig_complexity × specter_branch_density`, both normalized to [0,1]:
   - `war_rig_complexity = min(1.0, len(business_rules) / 20)` — a heuristic; 20 rules = fully complex module.
   - `specter_branch_density = paths_total / max(1, paths_total + len(dead_code_candidates))` — fraction of branches that are live.
8. **Record Citadel dependencies.** From `<work_dir>/citadel_manifest.json`, list each dispatched query: status `RESOLVED` if its callback file exists, `PENDING` otherwise. `FAILED` is reserved for callbacks that explicitly return an error result.
9. **Write the synthesis document.** Schema-validate before writing. Set `decision_log_path` to the relative path of `decisions.log`.
10. Append a final decision-log entry summarizing the synthesis (rounds executed, residue count, tickets opened).

## Notes on the ticketing hook

War Rig's ticketing hook is defined by its existing ticket system (`.war_rig_tickets.json`). `--create-ticket` accepts a JSON body describing the residue and returns `ticket_id` on stdout. Do not invent a parallel ticket schema — reuse whatever War Rig returns.

## Why resonance matters

Resonance is a rough signal for queue prioritization: highly rule-rich modules with dense live branches are where the coupled loop pays back most. It's *not* used as a convergence threshold (see `witness`) — it's an output signal for future cross-module scheduling, which is out of scope for v1.
