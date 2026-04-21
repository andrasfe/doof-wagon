---
name: run-coordinated-system
description: Execute the Doof Wagon coordinated pipeline (War Rig + Specter + Citadel) end-to-end on a single COBOL module. Use whenever the user asks to "run the coordinated system", "run doof wagon for <module>", or wants a concrete round-1 demonstration against a real module. Covers directory setup, the exact CLI invocations per tool, how to feed the doof-wagon bridge flags, and where outputs land. This is the recipe an operator needs — do not reinvent it from SPEC.md each time.
---

# run-coordinated-system

Concrete invocation recipe for running the full Doof Wagon pipeline on a real COBOL module. Keeps a human operator honest about what subprocess gets called with what flags, and where every artifact lands. If you're scripting a fresh run, start here before consulting `orchestrate-module`.

## Prerequisites (one-time checks)

Confirm all three downstream tools are installed and doof-wagon-aware:

```bash
# War Rig must show doof-wagon flags on `analyze`
cd /home/andras/war_rig && uv run war-rig analyze --help | grep -E "doof-wagon|priors|await-signal"
# Specter must show doof-wagon flags
cd /home/andras/specter && .venv/bin/python -m specter --help 2>&1 | grep -E "doof-wagon|priors|await-signal"
# Citadel must have the watch subcommand
cd /home/andras/war_rig/citadel && uv run citadel watch --help | head -3
```

If any is missing, the doof-wagon bridge hasn't been wired into that tool yet — see the repo's SPEC.md §Integration Requirements and the `doof_wagon/bridge.py` module inside that tool's source tree.

LLM keys: War Rig reads `/home/andras/war_rig/.env`, Specter reads `/home/andras/specter/.env`. Both expect `OPENROUTER_API_KEY` (or `ANTHROPIC_API_KEY`) plus `LLM_PROVIDER`.

## Inputs (what the operator supplies)

- `<module_name>` — a COBOL program ID (e.g., `CORPT00C`).
- `<cbl_path>` — path to the `.cbl` source.
- `<ast_path>` — path to the matching `.cbl.ast` file (produced by the `cobalt` parser, not by this skill). Must match the `.cbl` line numbers — mismatched ASTs cause Specter to emit nonsense locations.
- `<copybook_dirs>` — one or more directories containing `*.cpy` copybooks. For the CardDemo sample: `/home/andras/aws-mainframe-modernization-carddemo/app/cpy` and `.../app/cpy-bms`.
- `<max_rounds>` — default 4 per SPEC.

## Step 0 — Wipe temp dirs and create the work dir

Always start from scratch when demonstrating. Residue from a prior run (Specter's `.specter_build_<MODULE>` build dir, old test stores, old `work/<MODULE>/round_N`) confuses both the tools and the reviewer.

```bash
MODULE=CORPT00C
# Specter's per-run working dirs (you may have named them corpt00c_*, cbtrn02c_*, etc.)
rm -rf /home/andras/specter/run/${MODULE,,}_*
# Specter's compile artifacts inside the source tree
rm -rf /home/andras/aws-mainframe-modernization-carddemo/app/cbl/.specter_build_${MODULE}
# Doof Wagon work dir for this module
rm -rf /home/andras/doof-wagon/work/${MODULE}
mkdir -p /home/andras/doof-wagon/work/${MODULE}/round_1
mkdir -p /home/andras/doof-wagon/work/${MODULE}/citadel_callbacks
mkdir -p /home/andras/doof-wagon/work/${MODULE}/citadel_in
touch /home/andras/doof-wagon/work/${MODULE}/decisions.log
```

## Step 1 — War Rig round 1 (cold pass, no priors)

War Rig's `analyze` subcommand accepts `--doof-wagon-output` to emit a SPEC-conformant open_questions.v1 alongside its native `.doc.json` / `.md` files. The native outputs land in War Rig's configured `output/` directory (default `/home/andras/war_rig/output/`) and are not affected by the doof-wagon flag.

```bash
cd /home/andras/war_rig && uv run war-rig analyze \
  <cbl_path> \
  --doof-wagon-output /home/andras/doof-wagon/work/${MODULE}/round_1/war_rig_out.json \
  --module-name ${MODULE} \
  --round-num 1 \
  --verbose
```

Typical runtime: 2–6 minutes for a single mid-sized COBOL program against OpenRouter. Watch for:
- `Decision: WITNESSED` (or `VALHALLA`/`CHROME`/`FORCED`) — analysis completed.
- `doof-wagon: open_questions emitted at <path>` — the bridge fired.

Validate the output:

```bash
cd /home/andras/doof-wagon && uv run python -c "
import json, sys
from doof_wagon.schemas import validate
data = json.load(open('work/${MODULE}/round_1/war_rig_out.json'))
validate('open_questions', data)
print(f'ok: {len(data[\"business_rules\"])} rules, {len(data[\"open_questions\"])} questions')
"
```

## Step 2 — Translate War Rig → Specter priors

Use `translate-war-rig-to-priors` (via the Python helper) to produce a Specter-consumer priors file. This maps War Rig's branch_priority_hints directly and promotes DATA_SOURCE questions into fields_of_interest.

```bash
cd /home/andras/doof-wagon && uv run python -c "
import json
from doof_wagon.translate import war_rig_to_priors
wr = json.load(open('work/${MODULE}/round_1/war_rig_out.json'))
priors = war_rig_to_priors(wr)
json.dump(priors, open('work/${MODULE}/round_1/specter_priors.json', 'w'), indent=2)
print(f'wrote specter priors: high={len(priors[\"branch_priorities\"][\"high\"])}, '
      f'fields={len(priors[\"fields_of_interest\"])}')
"
```

## Step 3 — Specter round 1

Specter's `__main__` accepts the same doof-wagon flags. For a real run with GnuCOBOL hybrid coverage:

```bash
cd /home/andras/specter && .venv/bin/python -m specter \
  <ast_path> \
  --cobol-coverage \
  --cobol-source <cbl_path> \
  --copybook-dir <copybook_dir_1> \
  --copybook-dir <copybook_dir_2> \
  --coverage-budget 200 \
  --coverage-timeout 300 \
  --test-store /home/andras/specter/run/${MODULE,,}_doof1/tests.jsonl \
  --priors /home/andras/doof-wagon/work/${MODULE}/round_1/specter_priors.json \
  --doof-wagon-output /home/andras/doof-wagon/work/${MODULE}/round_1/specter_out.json \
  --module-name ${MODULE} \
  --round-num 1
```

**Budget tuning**: `--coverage-budget 200` + `--coverage-timeout 300` is suitable for a first-demo run (~5 min wall clock). Bump to `5000 / 1800` for a production pass. Multi-loop coverage (`for i in 1..5; specter ... --test-store <same_path>`) accumulates across invocations — useful for plateau-breaking on stubborn programs (see specter/AGENTS.md §Multi-loop coverage).

**Current priors behavior**: Specter logs a warning and validates priors but does NOT yet prioritize Z3 branches by them — that wiring is deferred. The findings output is still schema-conformant; the difference is that branch exploration order follows Specter's native heuristic, not the priors.

Validate Specter's output:

```bash
cd /home/andras/doof-wagon && uv run python -c "
import json
from doof_wagon.schemas import validate
data = json.load(open('work/${MODULE}/round_1/specter_out.json'))
validate('findings', data)
print(f'ok: coverage {data[\"coverage\"]}, {len(data[\"gaps\"])} gap(s)')
"
```

### Recovery when Specter runs long or is interrupted

Specter's swarm/agent phases may exceed `--coverage-timeout` when stubborn branches trigger long streaming LLM calls. If the process is killed (SIGTERM or Ctrl-C) before emit_findings runs, `specter_out.json` will be missing but the test store and uncovered report are already atomically written. Reconstruct findings directly from those artifacts:

```bash
cd /home/andras/specter && .venv/bin/python -c "
from pathlib import Path
from datetime import datetime, timezone
from specter.doof_wagon.bridge import build_findings_from_run, emit_findings
fields = build_findings_from_run(
    test_store_path=Path('/home/andras/specter/run/${MODULE,,}_doof1/tests.jsonl'),
    uncovered_json_path=Path('/home/andras/specter/run/${MODULE,,}_doof1/tests.uncovered.json'),
)
emit_findings(
    Path('/home/andras/doof-wagon/work/${MODULE}/round_1/specter_out.json'),
    module='${MODULE}', round_num=1, **fields,
    started_at='<original-start-iso>',
    completed_at=datetime.now(timezone.utc).isoformat(),
)
"
```

This is safe to run any time after Specter touches `tests.uncovered.json` — it only reads from the run dir and writes once to the work dir.

## Step 4 — (Optional) Dispatch Citadel queries

If Specter's `unresolved_fields` is non-empty, fire async Citadel queries:

```bash
cd /home/andras/doof-wagon && uv run python -c "
import json, uuid
from datetime import datetime, timezone
from pathlib import Path
from doof_wagon.schemas import validate
findings = json.load(open('work/${MODULE}/round_1/specter_out.json'))
in_dir = Path('work/${MODULE}/citadel_in')
cb_dir = Path('work/${MODULE}/citadel_callbacks').resolve()
in_dir.mkdir(parents=True, exist_ok=True)
cb_dir.mkdir(parents=True, exist_ok=True)
for f in findings.get('unresolved_fields', []):
    qid = 'fs-' + uuid.uuid4().hex[:8]
    q = {
        'schema_version': '1.0',
        'query_id': qid,
        'originating_module': '${MODULE}',
        'query_type': 'FIELD_SOURCE',
        'target': f['name'],
        'callback_path': str(cb_dir / f'{qid}.json'),
        'created_at': datetime.now(timezone.utc).isoformat(),
    }
    validate('citadel_query', q)
    (in_dir / f'{qid}.json').write_text(json.dumps(q, indent=2))
    print(f'dispatched {qid} -> {f[\"name\"]}')
"

# Then, process them in one shot (stub resolver for now):
cd /home/andras/war_rig/citadel && uv run citadel watch \
  --input-dir /home/andras/doof-wagon/work/${MODULE}/citadel_in \
  --once
```

## Step 5 — Witness

```bash
cd /home/andras/doof-wagon && uv run python -c "
from datetime import datetime, timezone
from pathlib import Path
from doof_wagon.witness import (
    snapshots_from_work_dir, classify, format_decision_log_entry, next_action_for,
)
wd = Path('work/${MODULE}')
snaps = snapshots_from_work_dir(wd)
result = classify(snaps, max_rounds=4)
latest_round = snaps[-1].round_num if snaps else 1
entry = format_decision_log_entry(
    latest_round, result,
    next_action_for(result.decision, latest_round + 1),
    datetime.now(timezone.utc).isoformat(),
)
(wd / 'decisions.log').open('a').write(entry + '\n')
print(result.decision)
print(result.rationale)
"
```

## Step 6 — Iterate OR synthesize

- If witness says `ITERATE`: produce War Rig priors for round 2, re-run War Rig with `--priors`, then re-run Specter. Loop until CONVERGED, STABLE_DISAGREEMENT, or MAX_ROUNDS_REACHED.
- If witness says `CONVERGED`, `MAX_ROUNDS_REACHED`, or `STABLE_DISAGREEMENT`: run `synthesize-module` (see that skill). For each HUMAN_REVIEW residue, this invokes `war-rig doof-wagon-create-ticket <residue.json>` and captures the returned ticket_id.

## Why the `work/<module>/` layout matters

Every artifact for a module lives under `doof-wagon/work/<module>/`. Nothing persists in orchestrator memory; nothing lives in a tool's native output dir that the orchestrator needs to know about (War Rig and Specter write their native outputs in their own configured locations — those are human-facing, not orchestration-facing). This invariant is load-bearing for the stateless-orchestration design in SPEC §Design Principles.

If you find yourself needing to keep state outside `work/<module>/`, you're probably doing it wrong — write the state to a file inside `work/<module>/` and read it back on resume.

## Common pitfalls

- **Stale AST file**. If `<cbl_path>` line numbers don't match `<ast_path>`'s `line_start`/`line_end` attributes, Specter's gap `location` strings will be wrong. Regenerate the AST via the `cobalt` parser (outside this system) before a fresh run.
- **Missing copybooks**. If any `COPY` in the COBOL source references a copybook not in any `--copybook-dir`, Specter's Phase 1 compile fails. Check both `cpy/` and `cpy-bms/` in CardDemo-style projects.
- **Budget too low**. `--coverage-budget 50` finishes fast but covers almost nothing. `--coverage-budget 5000 --coverage-timeout 1800` is the SPEC default; drop it for demos only.
- **Priors cross-wiring**. War Rig rejects a priors file with `consumer: "specter"` and vice versa. The translate-* helpers set the right consumer; if you hand-edit priors, match the target.
- **Concurrent runs on the same module**. The per-round lock is `round_N/` existing. Two orchestrator invocations on the same module will race for `round_1/`. Serialize runs per module, or use separate `work_dir` paths.

## Canonical example: CORPT00C

`CORPT00C` is a CICS transaction program in the CardDemo sample that submits batch jobs via TDQ. It exercises the pipeline's non-trivial paths (multiple report types with date-range validation) without being so large that a demo run takes hours.

```bash
MODULE=CORPT00C
CBL=/home/andras/aws-mainframe-modernization-carddemo/app/cbl/CORPT00C.cbl
AST=/home/andras/aws-mainframe-modernization-carddemo/app/cbl/CORPT00C.cbl.ast
CPY1=/home/andras/aws-mainframe-modernization-carddemo/app/cpy
CPY2=/home/andras/aws-mainframe-modernization-carddemo/app/cpy-bms
```

Use these as the concrete values for steps 1–6 above.
