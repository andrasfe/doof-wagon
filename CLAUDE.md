# Doof Wagon — Project Context

## What This Is

Doof Wagon is a **Claude Code skills repository** that orchestrates iterative, feedback-coupled analysis rounds between three sibling tools:

- **War Rig** (`$WAR_RIG_HOME`) — LangGraph-based semantic documentation for COBOL/JCL/copybooks. Uses typer CLI, OpenRouter LLM.
- **Specter** (`$SPECTER_HOME`) — concolic branch coverage with GnuCOBOL hybrid mode and Z3. Uses argparse CLI, has its own `.venv`.
- **Citadel** (`$CITADEL_HOME`, often `$WAR_RIG_HOME/citadel`) — call-graph / field provenance. Click CLI.

Doof Wagon itself is **stateless**: all state lives in files under `work/<module>/`. See `SPEC.md` for the formal contract, including JSON schemas for IPC and the skill definitions.

Path conventions used throughout the repo:

- `$DOOF_WAGON_HOME` — this checkout
- `$WAR_RIG_HOME`, `$SPECTER_HOME`, `$CITADEL_HOME` — sibling tool checkouts
- `$CARDDEMO_ROOT` — the AWS CardDemo sample (canonical demo input for `CORPT00C`)

## Core Design Principles

1. **Stateless orchestration, stateful artifacts.** Any session can resume any module by reading `work/<module>/`.
2. **File-based IPC.** JSON schemas under `schemas/` version the contract. War Rig and Specter each ship a copy under `<tool>/doof_wagon/schemas/` to stay self-contained.
3. **Additive retrofits.** The three downstream tools have `doof_wagon` subpackages that add new CLI flags; absent those flags, each tool behaves exactly as before.
4. **Judgment over thresholds.** The `witness` skill uses rule-based classification but the SKILL.md prose makes clear the expectation is a Claude-authored rationale, not a fixed cutoff.

## Layout

```
schemas/    JSON Schema Draft 2020-12 IPC contracts (priors, findings, open_questions, synthesis, citadel_query)
skills/     SKILL.md files: orchestrate-module, summon-war-rig, summon-specter, translate-*, witness, citadel-dispatch, synthesize-module, run-coordinated-system
prompts/    Jinja2 Challenger templates (aliased_intent, undocumented_path, unreachable_rule)
src/        Python helpers backing the skills (schemas, translate, witness, atomic_io, precondition_parser)
fixtures/   Hand-authored sample module fixtures (PROCESS-PAYMENT-ELIGIBILITY)
scripts/    validate_schemas.py, capture_fixture.py
tests/      pytest suites for schemas, translate, witness, precondition_parser
work/       Per-module runtime artifacts (gitignored)
```

## Common Commands

```bash
cd "$DOOF_WAGON_HOME"

# Install (uv)
uv sync --extra dev

# All tests
uv run pytest -q

# Validate everything under fixtures/ and work/ against the schemas
uv run python scripts/validate_schemas.py

# Translate a War Rig doc to Specter priors (from the Python helper)
uv run python -c "
import json
from doof_wagon.translate import war_rig_to_priors
wr = json.load(open('work/M/round_1/war_rig_out.json'))
print(json.dumps(war_rig_to_priors(wr), indent=2))
"

# Run the coordinated pipeline — see skills/run-coordinated-system/SKILL.md
```

## Integration State (What's Wired Where)

**Specter → War Rig direction (full wiring):**
- Specter's gaps translate to `challenger_inputs` via `doof_wagon.translate.findings_to_priors`.
- `war_rig/doof_wagon/bridge.py` + CLI convert those into `ChallengerQuestion` seed objects.
- `war_rig/orchestration/state.py::create_initial_state` primes `challenger_questions` + `current_round_questions` with them.
- Scribe answers them on iteration 1 alongside Challenger-generated questions.
- **Proved working:** on CORPT00C, round 2 added 3 rules (DFHCOMMAREA first-time, no-confirm init, invalid-confirm) in direct response to Specter's gap prompts.

**War Rig → Specter direction (partially wired):**
- `war_rig_to_priors` extracts from WR output:
  - `branch_priorities.high` from rule_id + precondition (status: **emitted but Specter ignores**, Z3 ordering deferred)
  - `fields_of_interest` from rule preconditions + DATA_SOURCE questions (status: **wired**, injected into Specter's per-target JIT allowlist via `priors_fields_of_interest` kwarg to `run_cobol_coverage`)
  - `seed_test_cases` via `precondition_parser` (status: **wired**, Specter executes each seed before the agentic loop via `_execute_and_save`; 3/8 hit new coverage immediately on CORPT00C)

**Citadel integration (stub):**
- Dispatches citadel_query JSON files to an input dir.
- `citadel watch --input-dir <dir> --once` processes them with a **PENDING-stub resolver**; real call-graph resolution deferred.

## Known Limitations and Why

- **WR doesn't accumulate rules across rounds.** Each round regenerates the rule set focused on that round's priors. Fix: the synthesis stage unions rules across rounds with token-Jaccard ≥ 0.55 dedup. See `work/CORPT00C/_synthesize.py` for the pattern (local-only; gitignored).
- **Specter's `HeuristicSelector` ignores priors `branch_priorities`.** Wiring that into strategy priority is non-trivial; marked as the next real leverage point.
- **Seed test cases have a ceiling effect, not a raising effect.** On cold starts with tight budgets, seeds save LLM time (A/B on CORPT00C: 78 s → 58 s, −25 %). On loose budgets the LLM catches up anyway. Seeds replace LLM discovery for known rules; they don't unlock new branches.
- **CORPT00C plateau at ~57/145 (≈ 57 % of business-logic branches).** The remaining 42 uncovered are CICS mock edge cases (DFHENTER/DFHCLEAR AID chains) that need precise mock_op sequencing the swarm agent can't produce.

## Tech Stack

- Python 3.11+, `uv`
- `jsonschema` (Draft 2020-12), `jinja2`
- `pytest`, `ruff`

## Conventions

- JSON schema files are versioned (`*.schema.v1.json`). Additive changes only within v1.
- Every IPC write goes through `doof_wagon.atomic_io.atomic_write_json` / `atomic_write_text` (tmp-and-rename).
- When editing a schema, sync the copies in `$WAR_RIG_HOME/war_rig/doof_wagon/schemas/`, `$SPECTER_HOME/specter/doof_wagon/schemas/`, and `$CITADEL_HOME/src/citadel/doof_wagon/schemas/`. The bundled copies are what the downstream tools load via `importlib.resources`.
- Decision logs (`work/<module>/decisions.log`) are append-only Markdown intended for humans, not machines.
- Skills (`skills/<name>/SKILL.md`) use YAML frontmatter (`name`, `description`) per the skill-creator plugin conventions.
- Public docs do not hardcode local filesystem paths. Use `$DOOF_WAGON_HOME`, `$WAR_RIG_HOME`, `$SPECTER_HOME`, `$CITADEL_HOME`, `$CARDDEMO_ROOT` instead.
