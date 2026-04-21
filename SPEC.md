# Doof Wagon — Specification

## Purpose

Doof Wagon is a Claude Code skills repository that orchestrates iterative, feedback-coupled analysis rounds between **War Rig** (semantic documentation) and **Specter** (concolic branch coverage), with asynchronous dispatch to **Citadel** (call graph / field provenance). It is not a runtime service. It is a library of skills, schemas, prompts, and decision logs that Claude Code uses to drive the coupled analysis pipeline.

## Design Principles

1. **Stateless orchestration, stateful artifacts.** Doof Wagon itself holds no runtime state. All state lives in files (manifests, decision logs, round artifacts) so any Claude Code session can resume any module.
2. **File-based IPC.** War Rig and Specter communicate with Doof Wagon through versioned JSON schemas written to known paths. No sockets, no queues.
3. **Subprocess-per-round.** Doof Wagon invokes War Rig and Specter as short-lived subprocesses per round. Long-running daemons are out of scope for v1.
4. **Fixtures before live.** All skills must be developable and testable against captured fixtures without requiring live War Rig or Specter runs.
5. **Judgment over rules.** Convergence and translation decisions are made by Claude Code reading structured outputs, not by static thresholds.

---

## Repository Layout

```
doof-wagon/
├── README.md
├── pyproject.toml                      # uv-managed, ruff + pytest
├── schemas/
│   ├── priors.schema.v1.json
│   ├── findings.schema.v1.json
│   ├── open_questions.schema.v1.json
│   ├── synthesis.schema.v1.json
│   └── citadel_query.schema.v1.json
├── skills/
│   ├── orchestrate-module/
│   │   └── SKILL.md
│   ├── summon-war-rig/
│   │   └── SKILL.md
│   ├── summon-specter/
│   │   └── SKILL.md
│   ├── translate-findings-to-priors/
│   │   └── SKILL.md
│   ├── translate-war-rig-to-priors/
│   │   └── SKILL.md
│   ├── witness/
│   │   └── SKILL.md
│   ├── citadel-dispatch/
│   │   └── SKILL.md
│   └── synthesize-module/
│       └── SKILL.md
├── prompts/
│   └── challenger_templates/
│       ├── aliased_intent.md
│       ├── undocumented_path.md
│       └── unreachable_rule.md
├── fixtures/
│   └── <module_name>/
│       ├── war_rig_pass_1.json
│       ├── specter_pass_1.json
│       └── expected_priors_pass_2.json
├── work/                               # gitignored; per-module runtime artifacts
│   └── <module_name>/
│       ├── round_<N>/
│       │   ├── priors.json
│       │   ├── war_rig_out.json
│       │   ├── specter_priors.json
│       │   ├── specter_out.json
│       │   └── round_manifest.json
│       ├── decisions.log
│       └── synthesis.json
├── scripts/
│   ├── capture_fixture.py              # capture real outputs into fixtures/
│   └── validate_schemas.py
└── tests/
    └── test_schemas.py
```

---

## Schemas

All schemas are JSON Schema Draft 2020-12, versioned. War Rig and Specter import these as a dependency. Schema evolution is additive within a major version; breaking changes require a new version file.

### `priors.schema.v1.json`

Input to War Rig or Specter at the start of round N>1. Same schema used for both; the `consumer` field disambiguates.

```json
{
  "schema_version": "1.0",
  "module": "PROCESS-PAYMENT-ELIGIBILITY",
  "round": 2,
  "consumer": "war_rig",                   // or "specter"
  "branch_priorities": {                   // consumer=specter only
    "high":   [{"location": "string", "reason": "string"}],
    "low":    [{"location": "string", "reason": "string"}]
  },
  "fields_of_interest": [                  // consumer=specter only
    {"name": "PROBATION-LIMIT", "reason": "string"}
  ],
  "challenger_inputs": [                   // consumer=war_rig only
    {
      "finding_id": "string",
      "finding_type": "ALIASED_INTENT | UNDOCUMENTED_PATH | UNREACHABLE_RULE | EXTERNAL_DEPENDENCY_UNRESOLVED",
      "location": "string",
      "evidence": { },                     // finding-type specific
      "prompt": "string"                   // rendered from prompts/challenger_templates/
    }
  ],
  "citadel_resolutions": [                 // applies to both consumers
    {
      "field": "PROBATION-LIMIT",
      "source_module": "string",
      "source_location": "string",
      "notes": "string"
    }
  ]
}
```

### `findings.schema.v1.json`

Specter's round output.

```json
{
  "schema_version": "1.0",
  "module": "string",
  "round": 1,
  "producer": "specter",
  "coverage": {
    "paths_total": 7,
    "paths_covered": 7,
    "paths_unsat": 0
  },
  "paths": [
    {
      "path_id": "PATH-01",
      "constraint": "string",
      "outcome": "string",
      "mapped_war_rig_rule_ids": ["R1"]
    }
  ],
  "gaps": [
    {
      "gap_id": "string",
      "type": "UNDOCUMENTED_PATH | ALIASED_INTENT | UNREACHABLE_RULE | EXTERNAL_DEPENDENCY_UNRESOLVED",
      "severity": "HIGH | MEDIUM | LOW",
      "location": "string",
      "evidence": { },
      "description": "string"
    }
  ],
  "unresolved_fields": [
    {"name": "string", "first_use": "string"}
  ],
  "round_metadata": {
    "started_at": "ISO-8601",
    "completed_at": "ISO-8601",
    "specter_version": "string"
  }
}
```

### `open_questions.schema.v1.json`

War Rig's round output (supplementing its existing documentation output).

```json
{
  "schema_version": "1.0",
  "module": "string",
  "round": 1,
  "producer": "war_rig",
  "business_rules": [
    {
      "rule_id": "R1",
      "description": "string",
      "preconditions": "string",
      "postconditions": "string"
    }
  ],
  "open_questions": [
    {
      "question_id": "string",
      "question": "string",
      "hint": "INTENT | DATA_SOURCE | BRANCH_COVERAGE",
      "target_fields": ["string"]
    }
  ],
  "branch_priority_hints": {
    "high": [{"location": "string", "reason": "string"}],
    "low":  [{"location": "string", "reason": "string"}]
  },
  "dead_code_candidates": [
    {"location": "string", "confidence": "HIGH | MEDIUM | LOW"}
  ],
  "imperator_signoff": true,
  "round_metadata": {
    "started_at": "ISO-8601",
    "completed_at": "ISO-8601",
    "war_rig_version": "string"
  }
}
```

### `synthesis.schema.v1.json`

Doof Wagon's final artifact per module.

```json
{
  "schema_version": "1.0",
  "module": "string",
  "rounds_executed": 2,
  "converged": true,
  "war_rig_intent": "string",
  "specter_coverage": { "paths_total": 7, "paths_covered": 7 },
  "gaps_resolved": [ { "gap_id": "string", "resolution": "string" } ],
  "residue": [
    {
      "gap_id": "string",
      "type": "string",
      "severity": "string",
      "description": "string",
      "recommended_action": "HUMAN_REVIEW | CITADEL_TRACE | DEFER",
      "ticket_id": "string | null"
    }
  ],
  "resonance_score": 0.82,
  "citadel_dependencies": [ { "field": "string", "status": "RESOLVED | PENDING | FAILED" } ],
  "decision_log_path": "string"
}
```

### `citadel_query.schema.v1.json`

Async query fired by Doof Wagon to Citadel.

```json
{
  "schema_version": "1.0",
  "query_id": "string",
  "originating_module": "string",
  "query_type": "FIELD_SOURCE | PERFORM_TARGET | COPYBOOK_PROPAGATION",
  "target": "string",
  "callback_path": "string",
  "created_at": "ISO-8601"
}
```

---

## Skills

Each skill is a directory with a `SKILL.md` defining trigger conditions, inputs, outputs, and procedure. Skills are invoked by `orchestrate-module` or by the human operator directly.

### `orchestrate-module`

**Purpose:** Run the full coupled analysis loop for a single module to convergence or max rounds.

**Inputs:** `module_name`, `max_rounds` (default 4), `work_dir` (default `work/<module_name>`).

**Procedure:**
1. Create `work/<module_name>/round_1/`.
2. Invoke `summon-war-rig` with no priors (cold pass).
3. Invoke `summon-specter` with War Rig output as prior via `translate-war-rig-to-priors`.
4. Invoke `citadel-dispatch` for any `unresolved_fields` in Specter output (non-blocking).
5. Invoke `witness` to decide: converged, another round, or escalate.
6. If another round: create `round_<N+1>/`, run `translate-findings-to-priors`, re-invoke War Rig.
7. If converged or max rounds: invoke `synthesize-module`.
8. Append every decision with rationale to `decisions.log`.

**Outputs:** `synthesis.json`, `decisions.log`.

### `summon-war-rig`

**Purpose:** Execute one War Rig round as a subprocess.

**Inputs:** `module_name`, `priors_path` (optional), `round_num`, `timeout_seconds` (default 1800).

**Procedure:** Invoke War Rig CLI with `--module`, `--priors`, `--output`. Wait for completion or timeout. Validate output against `open_questions.schema.v1.json`. On timeout, mark round as `WAITING_TIMEOUT` and exit cleanly — do not kill War Rig.

**Outputs:** `war_rig_out.json` at the round path; exit status.

### `summon-specter`

Symmetric to `summon-war-rig`. Invokes Specter with `--module`, `--priors`, `--output`. Validates output against `findings.schema.v1.json`.

### `translate-findings-to-priors`

**Purpose:** Convert Specter findings into War Rig Challenger inputs for the next round.

**Inputs:** `findings.json`, `war_rig_open_questions.json` (for context).

**Procedure:**
1. For each gap, select the appropriate Challenger template from `prompts/challenger_templates/`.
2. Render the prompt with gap-specific evidence.
3. Match gaps against War Rig's existing open questions where possible; mark matched ones as candidates for resolution.
4. Produce `priors.json` with `consumer: "war_rig"` and populated `challenger_inputs`.

**Outputs:** `priors.json` conforming to schema.

### `translate-war-rig-to-priors`

**Purpose:** Convert War Rig output into Specter priors.

**Inputs:** `open_questions.json`.

**Procedure:**
1. Map business rules to likely branch locations (heuristic: rule language mentions field names, fields map to branch predicates).
2. Propagate War Rig's `branch_priority_hints` directly.
3. Translate `open_questions` with `hint: DATA_SOURCE` into `fields_of_interest`.
4. Produce `priors.json` with `consumer: "specter"`.

**Outputs:** `priors.json` conforming to schema.

### `witness`

**Purpose:** Decide whether the module has converged, needs another round, or should escalate to human.

**Inputs:** All round artifacts to date for the module.

**Procedure:** Read the latest findings and open_questions. Apply judgment (not thresholds) to classify the module as:
- `CONVERGED`: no new gap types introduced this round AND residue is stable or shrinking
- `ITERATE`: new signal was generated this round that the other system can plausibly act on
- `STABLE_DISAGREEMENT`: same gaps persist across 2+ rounds unchanged — escalate to human
- `MAX_ROUNDS_REACHED`: budget exhausted — synthesize and escalate

Write rationale to `decisions.log` in human-readable form.

**Outputs:** Decision string; appended decision log entry.

### `citadel-dispatch`

**Purpose:** Fire async queries to Citadel for unresolved fields and PERFORM targets.

**Inputs:** `unresolved_fields` list, `module_name`.

**Procedure:** For each item, write a `citadel_query.schema.v1.json` file to Citadel's watched input directory. Record `query_id` and expected callback path in the module's manifest. Do not block.

**Outputs:** List of dispatched query IDs.

### `synthesize-module`

**Purpose:** Produce the final synthesis artifact when a module completes.

**Inputs:** All round artifacts for the module.

**Procedure:**
1. Merge War Rig's final intent with Specter's final coverage.
2. Classify each residual gap with a recommended action.
3. Compute resonance score: `war_rig_complexity × specter_branch_density` (both normalized 0–1).
4. For `HUMAN_REVIEW` residues, invoke War Rig's ticketing system (via War Rig CLI `--create-ticket` or equivalent) and record the returned `ticket_id`.
5. Write `synthesis.json`.

**Outputs:** `synthesis.json`.

---

## Challenger Prompt Templates

Each template takes gap-specific evidence and produces a War Rig Challenger prompt. Templates live in `prompts/challenger_templates/` as Markdown with Jinja2 variable substitution.

Templates required for v1:
- `aliased_intent.md` — "Specter found N distinct paths mapping to your single intent node: {evidence}. Are these truly one rule or should they be differentiated?"
- `undocumented_path.md` — "Specter reached this path with no business rule covering it: {path_constraint}. Is this intentional silent handling, a missing rule, or dead code?"
- `unreachable_rule.md` — "Your documented rule {rule_id} has no satisfying path in Specter's coverage. Possible causes: dead code, missing precondition context, or rule is incorrect."

---

## War Rig Integration Requirements

War Rig must expose:
- CLI flag `--priors <path>` accepting a `priors.schema.v1.json` file (optional).
- CLI flag `--output <path>` producing an `open_questions.schema.v1.json` file.
- CLI flag `--await-signal <path>` that blocks after output is written until the signal file exists, then exits. Timeout configurable via `--signal-timeout-seconds` (default 3600).
- Atomic output writes (write to `.tmp`, rename).
- Ticketing hook: when Doof Wagon calls `--create-ticket <residue.json>`, return `ticket_id` on stdout.

Wait point is after Imperator sign-off for v1.

## Specter Integration Requirements

Specter must expose:
- Identical CLI surface: `--priors`, `--output`, `--await-signal`, `--signal-timeout-seconds`.
- Output conforming to `findings.schema.v1.json`.
- Atomic output writes.
- Priors-aware branch prioritization: when `branch_priorities.high` is non-empty, order Z3 queries accordingly; when `fields_of_interest` is non-empty, preserve concrete values for those fields in all reported paths.

---

## Citadel Integration Requirements

Citadel must:
- Watch an input directory for `citadel_query.schema.v1.json` files.
- Write results to the `callback_path` specified in each query.
- Operate fully asynchronously — no round coordination required.

---

## Decision Log Format

`decisions.log` is append-only Markdown per module. Each decision is a section:

```markdown
## Round 2 — witness decision
**Timestamp:** 2026-04-21T14:32:10Z
**Decision:** ITERATE
**Rationale:** Specter round 2 resolved 2 of 3 open questions from War Rig round 1,
but introduced one new ALIASED_INTENT gap in APPLY-REWARDS-CHECK. War Rig has not
yet had a chance to respond to this. Another round is warranted.
**Next action:** translate-findings-to-priors → war-rig round 3
```

Logs are human-readable audit trails, not machine-parsed.

---

## Testing Strategy

1. `tests/test_schemas.py` validates every fixture against its schema.
2. Each skill has a corresponding test fixture in `fixtures/<module>/` and a test that runs the skill against the fixture and asserts output shape.
3. No test requires live War Rig or Specter to pass.
4. `scripts/capture_fixture.py` captures real subprocess outputs into the fixture tree for later skill development.

---

## Out of Scope for v1

- Cross-module signal propagation.
- Long-running daemon mode for War Rig or Specter.
- Parallel module processing.
- A web UI or dashboard. Decision logs and `synthesis.json` are the interface.
- Resonance-based module queue prioritization (defer until single-module loop is proven).

---

## Delivery Order

1. Schemas + schema validation tests.
2. Fixture capture script + 3 captured module fixtures.
3. `translate-*` and `witness` skills against fixtures.
4. `summon-*` skills with subprocess invocation.
5. `orchestrate-module` skill tying it all together.
6. `citadel-dispatch` and `synthesize-module`.
7. End-to-end run on one real module.
