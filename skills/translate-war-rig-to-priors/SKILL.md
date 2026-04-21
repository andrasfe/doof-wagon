---
name: translate-war-rig-to-priors
description: Convert War Rig's open_questions.json into Specter priors for the next coverage round, by mapping business rules to branch locations, propagating priority hints, and promoting DATA_SOURCE questions to fields_of_interest. Use after a War Rig round completes and before the next Specter round is summoned. Produces a priors document with consumer="specter".
---

# translate-war-rig-to-priors

Turn War Rig's open questions and priority hints into a Specter-consumable priors file. Specter then uses `branch_priorities` to order Z3 queries and `fields_of_interest` to preserve concrete values for those fields in every reported path.

## Inputs

- `open_questions_path` — path to a `open_questions.schema.v1.json` document (War Rig's output).
- `output_path` — path to write the resulting priors document.

## Outputs

- A `priors.schema.v1.json` document at `output_path` with:
  - `consumer: "specter"`
  - populated `branch_priorities` (propagated from War Rig's `branch_priority_hints`)
  - populated `fields_of_interest` (derived from `open_questions` with `hint: DATA_SOURCE`)
  - `citadel_resolutions` copied from any available Citadel callbacks (or omitted if none)

## Procedure

1. Load and schema-validate `open_questions_path`.
2. Copy `branch_priority_hints.high` → `branch_priorities.high`, `branch_priority_hints.low` → `branch_priorities.low`, preserving both `location` and `reason` fields.
3. For each entry in `open_questions` with `hint: DATA_SOURCE`:
   - For each field in `target_fields` (or the question text itself if `target_fields` is absent), add an entry to `fields_of_interest` with `name: <field>` and `reason: <question text>`.
   - Deduplicate: if multiple questions reference the same field, merge their reasons with a semicolon.
4. Business-rule-to-branch mapping heuristic (best-effort): if any business rule's description explicitly names a field and that field appears in War Rig's priority hints, the mapping is already captured. Do not attempt deep parsing — Specter will produce its own branch enumeration, and the priors here are *hints*, not constraints.
5. Write the priors document. Set `round` to the *next* round (open_questions.round + 1). Do not populate `challenger_inputs` — those apply only to War Rig consumers.
6. Schema-validate the written file before returning.

## Notes

- Empty `branch_priority_hints` from War Rig are legitimate (especially on round 1). Write `branch_priorities: {"high": [], "low": []}` if empty; the schema does not require non-empty lists.
- Open questions with `hint: INTENT` or `hint: BRANCH_COVERAGE` do not translate to Specter priors directly. They stay resident in War Rig's own output and are addressed in the next round's Challenger translation.
