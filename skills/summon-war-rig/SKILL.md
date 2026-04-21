---
name: summon-war-rig
description: Execute one War Rig analysis round as a subprocess, with optional priors input and a schema-validated open_questions output. Use when orchestrate-module asks for a War Rig pass, or when the user says "run war rig on <module>" with an explicit priors file. Handles timeouts cleanly without killing War Rig.
---

# summon-war-rig

Invoke War Rig's CLI as a short-lived subprocess for a single round. Validate its output against `schemas/open_questions.schema.v1.json`. On timeout, mark the round as `WAITING_TIMEOUT` and exit cleanly — do not kill the War Rig process; it may still be writing output.

## Inputs

- `module_name` — string, required.
- `round_num` — integer, required (used to name the round directory).
- `priors_path` — path to a `priors.schema.v1.json` file with `consumer: "war_rig"`, optional. Omit on the cold first pass.
- `timeout_seconds` — integer, default 1800.
- `work_dir` — path, default `work/<module_name>`.

## Outputs

- `<work_dir>/round_<N>/war_rig_out.json` — the open_questions output.
- Exit status: `OK`, `FAILED`, or `WAITING_TIMEOUT`.

## Procedure

1. Ensure `<work_dir>/round_<N>/` exists.
2. Build the War Rig command:
   ```
   war-rig analyze <module-target> \
     --doof-wagon-output <work_dir>/round_<N>/war_rig_out.json
   ```
   If `priors_path` is set, append `--priors <priors_path>`.
3. Run the subprocess with the given timeout. Stream stdout/stderr into `<work_dir>/round_<N>/war_rig.log`.
4. On success (exit 0 and output file present): validate output against `schemas/open_questions.schema.v1.json`. If validation fails, record the validation error in the log and return status `FAILED`.
5. On timeout: return status `WAITING_TIMEOUT`. Do not send SIGTERM to War Rig — the SPEC guarantees War Rig writes output atomically via tmp-and-rename when it eventually completes, so a later invocation can pick up the result.
6. On non-zero exit: record the exit code and return `FAILED`.

## Notes

- War Rig's `--doof-wagon-output` flag is additive. When absent, War Rig's own `.doc.json`/`.md` outputs are produced normally. This skill relies on the flag being present in the installed War Rig version.
- The `<module-target>` argument shape is War Rig-specific (often a path to a COBOL file). Caller supplies it; this skill does not translate module names.
