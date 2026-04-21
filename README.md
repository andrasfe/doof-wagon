# Doof Wagon

> *Orchestration for coupled semantic + coverage analysis of legacy code.*

Doof Wagon is a Claude Code skills repository that drives iterative feedback loops between **War Rig** (semantic documentation) and **Specter** (concolic branch coverage), with asynchronous dispatch to **Citadel** (call graph / field provenance). It isn't a runtime service — it's a library of skills, JSON schemas, prompts, and decision logs that an interactive Claude Code session uses to run coupled analysis rounds.

The design premise: a single LLM documentation pass is shallow, and a single coverage pass plateaus on the paths the LLM doesn't know to care about. When you loop them — Specter's uncovered branches become Challenger prompts for War Rig; War Rig's documented rules become seed test cases and field-of-interest hints for Specter — each round compensates for the other's blind spot.

## Status

Alpha. The pipeline runs end-to-end on real COBOL (demonstrated on `CORPT00C` from the AWS CardDemo sample). See `SPEC.md` for the formal contract and `skills/run-coordinated-system/SKILL.md` for the operational recipe.

**What's wired:**

| Direction | Payload | Consumed by |
|---|---|---|
| Specter → War Rig | `challenger_inputs` (gap-derived prompts) | `ChallengerQuestion` seeds for Scribe |
| War Rig → Specter | `fields_of_interest` | per-target JIT value-inference allowlist |
| War Rig → Specter | `seed_test_cases` (from rule preconditions) | executed before the agentic loop via `_execute_and_save` |
| Doof Wagon → Citadel | `citadel_query.json` files | directory-watched stub resolver (real resolver deferred) |

**What's deferred:**
- Priors-aware Z3 branch ordering in Specter's `HeuristicSelector`
- Real Citadel field-provenance resolution (currently returns `PENDING`)
- Atomic-write retrofit inside War Rig's and Specter's native output paths

## Repository Layout

```
schemas/     JSON Schema Draft 2020-12 IPC contracts
skills/      9 Claude Code skills (SKILL.md each)
prompts/     Jinja2 Challenger templates
src/         Python helpers backing the skills
fixtures/    Hand-authored sample-module fixtures
scripts/     validate_schemas.py, capture_fixture.py
tests/       pytest suites (56 tests)
work/        Per-module runtime artifacts (gitignored)
```

## Quickstart

```bash
uv sync --extra dev
uv run pytest                              # 56 passing
uv run python scripts/validate_schemas.py  # validates fixtures + any work/ artifacts
```

## Running the coordinated pipeline

See `skills/run-coordinated-system/SKILL.md` for the complete recipe. The short version, for a module named `CORPT00C`:

```bash
# 1. Wipe temp dirs, create the work tree
MODULE=CORPT00C
rm -rf /home/andras/specter/run/${MODULE,,}_*  \
       /home/andras/aws-mainframe-modernization-carddemo/app/cbl/.specter_build_${MODULE}  \
       /home/andras/doof-wagon/work/${MODULE}
mkdir -p /home/andras/doof-wagon/work/${MODULE}/round_1

# 2. War Rig round 1 (cold) — writes an open_questions.v1 doc
cd /home/andras/war_rig && uv run war-rig analyze \
  /path/to/${MODULE}.cbl \
  --doof-wagon-output /home/andras/doof-wagon/work/${MODULE}/round_1/war_rig_out.json \
  --module-name ${MODULE} --round-num 1

# 3. Translate WR → Specter priors (fields + seeds + branch hints)
cd /home/andras/doof-wagon && uv run python -c "
import json
from pathlib import Path
from doof_wagon.translate import war_rig_to_priors
wr = json.load(open('work/${MODULE}/round_1/war_rig_out.json'))
Path('work/${MODULE}/round_1/specter_priors.json').write_text(
    json.dumps(war_rig_to_priors(wr), indent=2)
)
"

# 4. Specter round 1 with --priors — consumes seeds + fields
cd /home/andras/specter && .venv/bin/python -m specter \
  /path/to/${MODULE}.cbl.ast \
  --cobol-coverage --cobol-source /path/to/${MODULE}.cbl \
  --copybook-dir /path/to/cpy --copybook-dir /path/to/cpy-bms \
  --coverage-budget 500 --coverage-timeout 600 \
  --test-store /home/andras/specter/run/${MODULE,,}_doof1/tests.jsonl \
  --priors /home/andras/doof-wagon/work/${MODULE}/round_1/specter_priors.json \
  --doof-wagon-output /home/andras/doof-wagon/work/${MODULE}/round_1/specter_out.json \
  --module-name ${MODULE} --round-num 1

# 5. Iterate or synthesize — see the skills.
```

## Canonical demo result (CORPT00C, 4 coupled rounds)

| Round | WR rules (unique, cumulative) | Specter coverage | New TCs |
|---|---|---|---|
| 1 (cold) | 4 | 52/145 (36%) | 11 |
| 2 (WR consumes 12 gaps as seed questions) | 7 | 55/145 (38%) | +8 |
| 3 (next 12 gaps, enriched priors) | 7 | 55/145 (38%) | +1 |
| 4 (Specter consumes seeds + fields) | — | **57/145 (39%)** | +8 |

Final synthesis: **10 unioned rules** across rounds (Specter docs all three report types + first-time vs return + confirm/decline/error + numeric date validation). The 42 residual uncovered branches are CICS mock edge cases (DFHENTER/DFHCLEAR AID chains) — engine-limited, not priors-limited.

Seeds + fields wiring: in a cold-start A/B test on CORPT00C (100 TC budget):
- A (no priors): 51/151 covered in **78 s**
- B (priors+seeds): 51/151 covered in **58 s** (**−25 %**) — same ceiling, 3 seeds hit new branches before a single LLM call.

## Design Reference

`SPEC.md` has the full specification: schemas, skill contracts, integration requirements for each tool, and the decision log format.

`CLAUDE.md` has the context a Claude Code session needs when operating on this repo — design principles, integration state, known limitations, and conventions.
