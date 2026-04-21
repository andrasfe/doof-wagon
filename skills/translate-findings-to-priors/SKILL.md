---
name: translate-findings-to-priors
description: Convert Specter's findings.json into War Rig Challenger priors for the next round, by rendering each gap through the appropriate challenger template. Use after a Specter round completes and before the next War Rig round is summoned. Produces a priors document with consumer="war_rig" and populated challenger_inputs.
---

# translate-findings-to-priors

Turn Specter's gaps into War Rig Challenger prompts. Each gap becomes one entry in `challenger_inputs`, with evidence drawn from the gap and prompt text rendered from the matching template in `prompts/challenger_templates/`.

## Inputs

- `findings_path` — path to a `findings.schema.v1.json` document (Specter's output).
- `open_questions_path` — path to the prior round's War Rig `open_questions.schema.v1.json`, used for context when matching gaps to existing questions. Optional.
- `output_path` — path to write the resulting priors document.

## Outputs

- A `priors.schema.v1.json` document at `output_path` with:
  - `consumer: "war_rig"`
  - populated `challenger_inputs` (one per gap)
  - `citadel_resolutions` copied from any available Citadel callbacks (or omitted if none)
  - `module`, `round`, `schema_version` set correctly

## Procedure

1. Load and schema-validate `findings_path`.
2. If `open_questions_path` is provided, load it for cross-referencing.
3. For each gap in `findings.gaps`:
   a. Select the template from `prompts/challenger_templates/` by gap `type`:
      - `ALIASED_INTENT` → `aliased_intent.md`
      - `UNDOCUMENTED_PATH` → `undocumented_path.md`
      - `UNREACHABLE_RULE` → `unreachable_rule.md`
      - `EXTERNAL_DEPENDENCY_UNRESOLVED` → emit a Citadel-style challenger prompt referencing the field; dispatcher may handle this via `citadel-dispatch` instead.
   b. Render the template with the gap's evidence as template variables (Jinja2).
   c. Build a `challenger_inputs` entry: `finding_id = gap.gap_id`, `finding_type = gap.type`, `location = gap.location`, `evidence = gap.evidence`, `prompt = rendered`.
4. Attempt to match each gap against an entry in the prior `open_questions`. When a gap covers the same location/field as an existing open question, note the match in the evidence under `matched_question_id`. This helps War Rig recognize which open questions Specter is responding to.
5. Write the priors document. Set `round` to the *next* round number (i.e., findings.round + 1). Do not populate `branch_priorities` or `fields_of_interest` — those apply only to Specter consumers.
6. Schema-validate the written file before returning.

## Notes

- Challenger prompts are addressed to War Rig (a documentation tool reasoning about intent). Keep them concise and specific. The template files contain the tone; don't paraphrase.
- Do not invent evidence. If the gap's `evidence` object is empty, render the template with what's available and note in the evidence that details were not provided.
