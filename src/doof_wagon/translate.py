"""Translation helpers for converting between War Rig and Specter IPC documents.

These functions back the `translate-findings-to-priors` and `translate-war-rig-to-priors`
skills. Skills call them; skills can also read this code to understand the exact shape
transformations they're meant to produce.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape

from .schemas import validate

TEMPLATES_DIR = Path(__file__).resolve().parent.parent.parent / "prompts" / "challenger_templates"

_TEMPLATE_BY_GAP_TYPE = {
    "ALIASED_INTENT": "aliased_intent.md",
    "UNDOCUMENTED_PATH": "undocumented_path.md",
    "UNREACHABLE_RULE": "unreachable_rule.md",
}


def _jinja_env() -> Environment:
    return Environment(
        loader=FileSystemLoader(str(TEMPLATES_DIR)),
        autoescape=select_autoescape(enabled_extensions=()),
        trim_blocks=False,
        lstrip_blocks=False,
    )


def _render_challenger_prompt(gap: dict[str, Any], war_rig_context: dict[str, Any] | None) -> str:
    """Render the prompt for a single gap. Falls back to a plain-text prompt for
    EXTERNAL_DEPENDENCY_UNRESOLVED (handled via citadel-dispatch, not a template)."""
    gap_type = gap["type"]
    if gap_type == "EXTERNAL_DEPENDENCY_UNRESOLVED":
        field = gap.get("evidence", {}).get("field", "<unknown>")
        first_use = gap.get("evidence", {}).get("first_use", gap.get("location", ""))
        return (
            f"Specter cannot resolve the external dependency at {gap['location']}: "
            f"field `{field}` first used at {first_use}. Citadel has been queried for "
            "the source; in the meantime, please document any intent constraints you "
            "expect on this field."
        )

    template_name = _TEMPLATE_BY_GAP_TYPE.get(gap_type)
    if template_name is None:
        return f"Unknown gap type {gap_type!r} at {gap.get('location', '')}: {gap.get('description', '')}"

    env = _jinja_env()
    template = env.get_template(template_name)
    evidence = gap.get("evidence", {})

    context: dict[str, Any] = {
        "location": gap.get("location", ""),
        "evidence": evidence,
        "gap_id": gap.get("gap_id", ""),
        "description": gap.get("description", ""),
        "module": (war_rig_context or {}).get("module", ""),
    }

    if gap_type == "UNDOCUMENTED_PATH":
        # Specter's gap evidence uses `condition_text` / `condition_category` /
        # `direction`; the synthetic fixtures in this repo use `constraint` /
        # `outcome`. Accept both so the rendered prompt always has concrete text.
        context["path_constraint"] = (
            evidence.get("constraint")
            or evidence.get("condition_text")
            or ""
        )
        direction = evidence.get("direction")
        outcome = evidence.get("outcome")
        if not outcome and direction:
            outcome = f"direction={direction}"
        context["outcome"] = outcome or ""
    elif gap_type == "ALIASED_INTENT":
        paths = evidence.get("paths", [])
        context["paths"] = paths
        context["path_count"] = len(paths)
    elif gap_type == "UNREACHABLE_RULE":
        rule_id = evidence.get("rule_id", "")
        context["rule_id"] = rule_id
        if war_rig_context:
            rules = {r["rule_id"]: r for r in war_rig_context.get("business_rules", [])}
            rule = rules.get(rule_id, {})
            context["rule_description"] = rule.get("description", "")
            context["rule_preconditions"] = rule.get("preconditions", "")
        else:
            context["rule_description"] = evidence.get("rule_description", "")
            context["rule_preconditions"] = evidence.get("rule_preconditions", "")

    return template.render(**context)


def findings_to_priors(
    findings: dict[str, Any],
    open_questions: dict[str, Any] | None = None,
    *,
    citadel_resolutions: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Translate a Specter findings document into War Rig priors for the next round.

    Produces a `consumer: "war_rig"` priors document with one challenger_input per gap.
    Does not populate branch_priorities or fields_of_interest (those are Specter-only).
    """
    validate("findings", findings)
    if open_questions is not None:
        validate("open_questions", open_questions)

    challenger_inputs: list[dict[str, Any]] = []
    existing_question_locations: dict[str, str] = {}
    if open_questions is not None:
        for q in open_questions.get("open_questions", []):
            for field in q.get("target_fields", []):
                existing_question_locations[field] = q["question_id"]

    for gap in findings["gaps"]:
        prompt = _render_challenger_prompt(gap, open_questions)
        evidence = dict(gap.get("evidence", {}))

        field_ref = evidence.get("field")
        if field_ref and field_ref in existing_question_locations:
            evidence["matched_question_id"] = existing_question_locations[field_ref]

        challenger_inputs.append(
            {
                "finding_id": gap["gap_id"],
                "finding_type": gap["type"],
                "location": gap["location"],
                "evidence": evidence,
                "prompt": prompt,
            }
        )

    priors: dict[str, Any] = {
        "schema_version": "1.0",
        "module": findings["module"],
        "round": findings["round"] + 1,
        "consumer": "war_rig",
        "challenger_inputs": challenger_inputs,
    }

    if citadel_resolutions:
        priors["citadel_resolutions"] = citadel_resolutions

    validate("priors", priors)
    return priors


# Match any COBOL-ish uppercase identifier: starts with a letter, 4+ chars, may
# contain digits and dashes. Captures both dashed (CUSTOMER-STATUS) and undashed
# (EIBCALEN, CORPT0AI) identifiers. Post-filtered against a reserved-word set.
_COBOL_IDENT_RE = __import__("re").compile(r"\b[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)*\b")

# Common COBOL prefix conventions for working-storage / linkage fields. The
# bridge can't know which one a given program uses, so when a War Rig paragraph
# mentions "DALYTRAN-STATUS" we try several possibilities — the AST binds
# against whichever matches.
_COBOL_PREFIXES = ("WS-", "LK-", "FS-", "MW-", "GW-", "DFH-")


def _name_variants(field: str) -> list[str]:
    """Produce plausible AST-name variants for a War Rig-emitted field name.

    Returns `field` itself plus any prefix-strip and common-prefix-add variants
    that differ. The list is deduplicated while preserving order so the
    original name is tried first.
    """
    field = (field or "").strip().upper()
    if not field:
        return []

    variants: list[str] = [field]

    # Strip any recognized prefix.
    for prefix in _COBOL_PREFIXES:
        if field.startswith(prefix) and len(field) > len(prefix):
            stripped = field[len(prefix):]
            if stripped not in variants:
                variants.append(stripped)
            break

    # Add each recognized prefix if the field doesn't already start with one.
    already_prefixed = any(field.startswith(p) for p in _COBOL_PREFIXES)
    if not already_prefixed:
        for prefix in _COBOL_PREFIXES:
            candidate = prefix + field
            if candidate not in variants:
                variants.append(candidate)

    return variants

# COBOL reserved words and common figurative constants / operators that the
# field harvester should NOT treat as data fields. Kept small on purpose — this
# isn't a full COBOL lexer; it's a filter for noise that repeatedly trips false
# positives in rule preconditions. Add to it when real-world runs surface new
# false positives rather than trying to be exhaustive up front.
_COBOL_RESERVED = frozenset({
    "SPACES", "SPACE", "ZERO", "ZEROS", "ZEROES", "LOW-VALUE", "LOW-VALUES",
    "HIGH-VALUE", "HIGH-VALUES", "QUOTE", "QUOTES", "NULL", "NULLS",
    "AND", "OR", "NOT", "TRUE", "FALSE", "ALL", "ANY",
    "PIC", "PICTURE", "VALUE", "REDEFINES", "OCCURS", "COMP", "COMP-3",
    "DISPLAY", "MOVE", "IF", "ELSE", "END-IF", "EVALUATE", "WHEN", "END-EVALUATE",
    "PERFORM", "GOBACK", "EXIT", "CONTINUE", "EXEC", "END-EXEC",
    "SECTION", "DIVISION", "PROCEDURE", "WORKING-STORAGE",
    # CICS system fields that ARE valid data but are ubiquitous and typically
    # not what Specter should prioritize (EIBCALEN/EIBAID are the exception —
    # they're common enough to always be relevant, so we keep them harvestable).
    "DFHENTER", "DFHCLEAR", "DFHPF1", "DFHPF3", "DFHPF4", "DFHPF12",
})


def _harvest_fields_from_rules(
    business_rules: list[dict[str, Any]],
    fields_of_interest: dict[str, dict[str, Any]],
) -> None:
    """Populate `fields_of_interest` from business-rule preconditions/descriptions.

    War Rig emits rule preconditions like `CUSTOMER-STATUS = 'PROBATION' AND
    PAYMENT-AMOUNT > PROBATION-LIMIT`. Each dashed identifier is a field Specter
    should preserve concrete values for — these are the fields the documented
    logic actually branches on, so they belong in `fields_of_interest` even when
    War Rig didn't explicitly call them DATA_SOURCE questions.
    """
    for rule in business_rules or []:
        blob = " ".join(
            str(rule.get(k, ""))
            for k in ("preconditions", "postconditions", "description")
        )
        for m in _COBOL_IDENT_RE.findall(blob):
            if len(m) < 4:
                continue
            if m in _COBOL_RESERVED:
                continue
            reason = f"Referenced in rule {rule.get('rule_id','?')}"
            existing = fields_of_interest.get(m)
            if existing is None:
                fields_of_interest[m] = {"name": m, "reason": reason}
            else:
                prior = existing["reason"]
                if reason not in prior:
                    existing["reason"] = f"{prior}; {reason}" if prior else reason


def _rule_precondition_locations(business_rules: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Elevate branches tied to documented rules into high-priority exploration
    targets. Location text is the rule_id; reason is the precondition itself.

    Specter's priors-aware ordering isn't wired yet (deferred), but emitting
    these hints means when it IS wired, round N+1 will immediately benefit
    without re-running War Rig.
    """
    out: list[dict[str, Any]] = []
    for rule in business_rules or []:
        pre = (rule.get("preconditions") or "").strip()
        if not pre:
            continue
        out.append({
            "location": rule.get("rule_id", "?"),
            "reason": pre[:200],
        })
    return out


def war_rig_to_priors(
    open_questions: dict[str, Any],
    *,
    citadel_resolutions: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Translate a War Rig open_questions document into Specter priors.

    Produces a `consumer: "specter"` priors document. Four signal sources feed
    into the priors, in order of most-explicit to least-explicit:

    1. War Rig's own `branch_priority_hints` (explicit hints from the model).
    2. DATA_SOURCE open_questions with target_fields (explicit field-level).
    3. Business rule preconditions — any COBOL identifier mentioned in a
       documented rule becomes a field_of_interest, and each rule's preconditions
       become high-priority branch hints keyed by rule_id. This is load-bearing
       when War Rig emits rules but no explicit hints (common when running
       Doof-Wagon-seeded rounds — Scribe focuses on answering questions rather
       than surfacing DATA_SOURCE hints).
    """
    validate("open_questions", open_questions)

    hints = open_questions.get("branch_priority_hints", {"high": [], "low": []})
    branch_priorities = {
        "high": [dict(entry) for entry in hints.get("high", [])],
        "low": [dict(entry) for entry in hints.get("low", [])],
    }

    fields_of_interest: dict[str, dict[str, Any]] = {}
    for q in open_questions.get("open_questions", []):
        if q.get("hint") != "DATA_SOURCE":
            continue
        reason = q.get("question", "")
        target_fields = q.get("target_fields") or []
        if not target_fields:
            continue
        for field in target_fields:
            existing = fields_of_interest.get(field)
            if existing is None:
                fields_of_interest[field] = {"name": field, "reason": reason}
            else:
                merged = existing["reason"]
                if reason and reason not in merged:
                    merged = f"{merged}; {reason}" if merged else reason
                existing["reason"] = merged

    # Harvest business-rule-derived signal. Done after DATA_SOURCE so the
    # question-authored reason wins if both sources reference the same field.
    business_rules = open_questions.get("business_rules") or []
    _harvest_fields_from_rules(business_rules, fields_of_interest)

    # Rule preconditions become high-priority hints when War Rig didn't emit
    # any explicit ones. We don't overwrite existing hints — additive only.
    if not branch_priorities["high"]:
        branch_priorities["high"] = _rule_precondition_locations(business_rules)

    # Additional hint source: paragraph names from paragraph_literals. These
    # are the paragraphs WR's prose documented with specific literal codes
    # — precisely the paragraphs Specter's target selector should prioritize,
    # because they carry status-check branches the fault-injection strategy
    # can unlock if pointed at them. Paragraph names are actionable to
    # Specter's per-branch selector in a way rule_ids are not.
    existing_locations = {h.get("location") for h in branch_priorities["high"]}
    for entry in open_questions.get("paragraph_literals") or []:
        para = entry.get("paragraph")
        if not para or para in existing_locations:
            continue
        literals = entry.get("literals") or []
        branch_priorities["high"].append({
            "location": para,
            "reason": f"Paragraph documents literal codes: {', '.join(literals[:6])}",
        })
        existing_locations.add(para)

    # Seed test cases: one per rule, with input_state derived by parsing the
    # precondition. This is the holistic feedback Specter can't compute from the
    # AST alone — compound per-rule preconditions and alternative disjuncts
    # become concrete input assignments that bypass LLM budget for known paths.
    from .precondition_parser import parse_precondition

    seed_test_cases: list[dict[str, Any]] = []
    for rule in business_rules:
        rule_id = rule.get("rule_id") or f"BR{len(seed_test_cases) + 1}"
        pre = rule.get("preconditions") or ""
        states = parse_precondition(pre)
        for idx, input_state in enumerate(states):
            suffix = "" if len(states) == 1 else f"-alt{idx + 1}"
            seed_test_cases.append({
                "seed_id": f"dw-seed-{rule_id}{suffix}",
                "input_state": input_state,
                "source_rule_id": rule_id,
                "rationale": (rule.get("description") or pre)[:200],
            })

    priors: dict[str, Any] = {
        "schema_version": "1.0",
        "module": open_questions["module"],
        "round": open_questions["round"] + 1,
        "consumer": "specter",
        "branch_priorities": branch_priorities,
        "fields_of_interest": list(fields_of_interest.values()),
    }

    # Paragraph-literal seeds: War Rig's paragraph prose names specific status /
    # response-code literals bound to specific fields (e.g., "WS-XREFFILE-STATUS
    # = '23' means record not found"). Each (field, literal) pair becomes a
    # seed test case — Specter couldn't compute these binds from the AST alone
    # because the documented semantic is what pairs the field with the code.
    #
    # Name-alignment mitigation: War Rig's prose often abbreviates field names
    # ("DALYTRAN-STATUS") while the AST carries the full identifier
    # ("WS-DALYTRAN-STATUS"). Emit each seed in several name variants so at
    # least one matches the variable Specter's injector actually binds to.
    # Non-matching variants are silent no-ops at injection time, so the
    # over-emission cost is negligible.
    for entry in open_questions.get("paragraph_literals") or []:
        para = entry.get("paragraph") or "UNKNOWN"
        literals = entry.get("literals") or []
        fields = entry.get("associated_fields") or []
        if not literals or not fields:
            continue
        for field in fields:
            for variant in _name_variants(field):
                for lit in literals:
                    seed_test_cases.append({
                        "seed_id": f"dw-seed-{para}-{variant}-{lit}",
                        "input_state": {variant: lit},
                        "target_paragraph": para,
                        "rationale": f"Paragraph {para} documents {field}={lit!r} (variant {variant})",
                    })

    if seed_test_cases:
        priors["seed_test_cases"] = seed_test_cases

    if citadel_resolutions:
        priors["citadel_resolutions"] = citadel_resolutions

    validate("priors", priors)
    return priors
