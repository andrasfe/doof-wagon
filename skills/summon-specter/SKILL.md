---
name: summon-specter
description: Execute one Specter concolic-coverage round as a subprocess, with optional priors input and a schema-validated findings output. Use when orchestrate-module asks for a Specter pass, or when the user says "run specter on <module>" with an explicit priors file. Symmetric to summon-war-rig.
---

# summon-specter

Invoke Specter's CLI as a short-lived subprocess for a single round. Validate its output against `schemas/findings.schema.v1.json`. Timeout behavior mirrors `summon-war-rig`.

## Inputs

- `module_name` — string, required.
- `round_num` — integer, required.
- `priors_path` — path to a `priors.schema.v1.json` file with `consumer: "specter"`, optional.
- `timeout_seconds` — integer, default 1800.
- `work_dir` — path, default `work/<module_name>`.

## Outputs

- `<work_dir>/round_<N>/specter_out.json` — findings output.
- Exit status: `OK`, `FAILED`, or `WAITING_TIMEOUT`.

## Procedure

1. Ensure `<work_dir>/round_<N>/` exists.
2. Build the Specter command:
   ```
   python -m specter <ast-target> \
     --doof-wagon-output <work_dir>/round_<N>/specter_out.json
   ```
   If `priors_path` is set, append `--priors <priors_path>`.
3. Run the subprocess with the given timeout. Stream stdout/stderr into `<work_dir>/round_<N>/specter.log`.
4. On success: validate output against `schemas/findings.schema.v1.json`. On validation failure, record error and return `FAILED`.
5. On timeout: return `WAITING_TIMEOUT`. Do not kill Specter — concolic runs can legitimately exceed budget, and a later round may reuse partial outputs once written atomically.
6. On non-zero exit: record exit code and return `FAILED`.

## Notes

- Specter's priors-aware branch ordering is part of a later delivery; for the current version priors are loaded and validated but coverage exploration may not yet prioritize them. The output still conforms to the findings schema.
- `<ast-target>` is Specter's native input (an AST JSON file or equivalent). Caller supplies it.
