---
name: orchestrate-module
description: Run the full coupled War Rig + Specter analysis loop for a single module until convergence or max rounds. Use whenever the user says "orchestrate", "run doof wagon on", "loop", or "analyze module" for a named module (e.g., a COBOL program or paragraph). Emits round-by-round artifacts under work/<module>/round_N/, fires async Citadel queries for unresolved fields, and produces a final synthesis.json.
---

# orchestrate-module

Drive coupled analysis for one module end-to-end. You are the conductor — invoke the `summon-*` skills for War Rig and Specter, translate between their outputs with the `translate-*` skills, ask `witness` whether to continue, fire `citadel-dispatch` for unresolved fields, and finish with `synthesize-module`.

## Inputs

- `module_name` — string, required.
- `max_rounds` — integer, default 4.
- `work_dir` — path, default `work/<module_name>`.

## Outputs

- `work/<module_name>/round_<N>/` directories — one per round, each containing `priors.json`, `war_rig_out.json`, `specter_priors.json`, `specter_out.json`, `round_manifest.json`.
- `work/<module_name>/synthesis.json` — final artifact conforming to `schemas/synthesis.schema.v1.json`.
- `work/<module_name>/decisions.log` — append-only human-readable Markdown log.

## Procedure

1. **Initialize.** Create `work/<module_name>/round_1/`. Create or append-init `decisions.log` with a timestamped header.
2. **Cold War Rig pass.** Invoke `summon-war-rig` with no priors. Wait for completion. Validate output against `open_questions.schema.v1.json`.
3. **Translate to Specter priors.** Invoke `translate-war-rig-to-priors` on the War Rig output. Write the result to `round_1/specter_priors.json`.
4. **Specter pass.** Invoke `summon-specter` with `specter_priors.json`. Wait for completion. Validate output against `findings.schema.v1.json`.
5. **Dispatch Citadel queries.** If Specter's `unresolved_fields` is non-empty, invoke `citadel-dispatch` with the list. Record dispatched `query_id`s in `round_manifest.json`. Do not block on Citadel.
6. **Witness.** Invoke `witness` with all round artifacts to date. Read its decision:
   - `CONVERGED` or `MAX_ROUNDS_REACHED` → go to step 8.
   - `STABLE_DISAGREEMENT` → go to step 8, setting `converged: false` and flagging the residue for HUMAN_REVIEW.
   - `ITERATE` → go to step 7.
7. **Iterate.** Create `round_<N+1>/`. Invoke `translate-findings-to-priors` on Specter's findings plus War Rig's open_questions for context, producing `round_<N+1>/priors.json` with `consumer: "war_rig"`. Re-invoke `summon-war-rig` with this priors file. Return to step 3.
8. **Synthesize.** Invoke `synthesize-module`. This writes `synthesis.json`.
9. **Append final decision** to `decisions.log` with the termination reason.

## Decision logging

Every decision in this loop — starting a round, choosing `ITERATE`, dispatching a Citadel query, terminating — appends a section to `decisions.log`. Format per SPEC §Decision Log Format: a Markdown `## Round N — <what>` header, timestamp, decision, rationale, next action. These logs are human-readable audit trails, never machine-parsed. Write them for a reviewer who wasn't present.

## Stateless orchestration invariant

Doof Wagon itself holds no in-memory state across skill invocations. If this skill is interrupted mid-round, a later invocation on the same module must be able to pick up by reading `work/<module_name>/` alone. Do not carry assumptions between rounds that aren't reflected in files.
