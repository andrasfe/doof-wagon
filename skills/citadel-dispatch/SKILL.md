---
name: citadel-dispatch
description: Fire asynchronous queries to Citadel for unresolved fields and PERFORM targets surfaced by Specter or War Rig. Writes citadel_query.schema.v1.json files to Citadel's watched input directory, records query IDs in the module manifest, and does not block. Use whenever Specter's unresolved_fields list is non-empty or War Rig surfaces a cross-module reference.
---

# citadel-dispatch

Fire-and-forget queries into Citadel. Each query is a small JSON file dropped in Citadel's watched input directory. Citadel writes the result to each query's `callback_path` when it's ready. Doof Wagon never waits on Citadel — by the time a callback arrives, it's treated as a `citadel_resolution` in the next round's priors.

## Inputs

- `module_name` — string.
- `unresolved_fields` — list of `{name, first_use}` objects (typically from Specter's `unresolved_fields`).
- `perform_targets` — optional list of unresolved PERFORM call targets (from War Rig).
- `copybook_fields` — optional list of fields whose copybook origin is unknown.
- `citadel_input_dir` — path, default `/tmp/citadel/in/` (or as configured).
- `callback_dir` — path, default `<work_dir>/citadel_callbacks/`.
- `work_dir` — path, default `work/<module_name>`.

## Outputs

- One `citadel_query.schema.v1.json` file per query, written to `citadel_input_dir`.
- Entries appended to `<work_dir>/citadel_manifest.json` recording each dispatched `query_id` and expected `callback_path`.
- Return value: list of dispatched `query_id`s.

## Procedure

1. Ensure `callback_dir` exists.
2. For each `unresolved_field`:
   - Generate a `query_id` (UUID4 prefixed with `fs-` for FIELD_SOURCE).
   - Build a query object:
     ```json
     {
       "schema_version": "1.0",
       "query_id": "<id>",
       "originating_module": "<module_name>",
       "query_type": "FIELD_SOURCE",
       "target": "<field_name>",
       "callback_path": "<callback_dir>/<query_id>.json",
       "created_at": "<now-iso8601>"
     }
     ```
   - Schema-validate against `citadel_query.schema.v1.json`.
   - Write atomically (tmp-and-rename) to `<citadel_input_dir>/<query_id>.json`.
3. Same pattern for `perform_targets` (query_type `PERFORM_TARGET`, id prefix `pt-`) and `copybook_fields` (`COPYBOOK_PROPAGATION`, prefix `cp-`).
4. Append dispatched query records to `<work_dir>/citadel_manifest.json` (create if absent) as a JSON array of `{query_id, query_type, target, callback_path, created_at}`.
5. Do not block waiting for callbacks. Return the list of query IDs to the caller.

## How callbacks are consumed

`orchestrate-module` does not poll Citadel. Between rounds, before invoking `translate-*-to-priors`, check `callback_dir` for any files named after dispatched query IDs. If found, load them and populate the next priors document's `citadel_resolutions` field. Queries whose callbacks haven't arrived are simply unresolved this round — they may arrive in time for the next round, or never.

## Why fire-and-forget

Citadel's resolution time is unpredictable (call-graph traversal over a large codebase). Blocking on it would destroy the orchestrator's budget for the coupled War Rig / Specter loop, which is what actually drives coverage forward. A field that Citadel can't resolve in time is a field that stays in `unresolved_fields` — the SPEC accepts that as residue.
