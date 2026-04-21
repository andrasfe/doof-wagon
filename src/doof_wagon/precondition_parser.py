"""Parse COBOL-ish rule preconditions into concrete input_state dicts.

War Rig emits rule preconditions as free-form strings that follow COBOL
conventions (`MONTHLYI NOT = SPACES AND PAYMENT-AMOUNT > PROBATION-LIMIT`).
Specter needs concrete field → value assignments to seed a test case.

This parser handles the common patterns and gives up cleanly on the rest —
a partial input_state is still useful to Specter (it seeds what it knows and
lets the coverage loop mutate from there). Perfection is not the goal here;
high-signal coverage of the common cases is.

Supported patterns (per clause, joined by AND):

- ``FIELD = 'literal'``                 → {FIELD: "literal"}
- ``FIELD = "literal"``                 → {FIELD: "literal"}
- ``FIELD = literal``                   → {FIELD: literal as string}
- ``FIELD = ZERO|ZEROS|ZEROES``         → {FIELD: 0}
- ``FIELD = SPACES|SPACE``              → {FIELD: " "}
- ``FIELD = LOW-VALUES|LOW-VALUE``      → {FIELD: "\\x00"}
- ``FIELD = HIGH-VALUES|HIGH-VALUE``    → {FIELD: "\\xff"}
- ``FIELD NOT = SPACES``                → {FIELD: "Y"}       (any non-space)
- ``FIELD NOT = LOW-VALUES``            → {FIELD: "Y"}
- ``FIELD NOT = ZERO``                  → {FIELD: 1}
- ``FIELD NOT = 'literal'``             → {FIELD: "X"}       (any non-literal)
- ``FIELD > N`` / ``FIELD >= N``        → {FIELD: N + 1} / {FIELD: N}
- ``FIELD < N`` / ``FIELD <= N``        → {FIELD: N - 1} / {FIELD: N}
- OR chains (``A OR B``) produce one seed per disjunct; callers see >1 seed.
- ``FIELD OF GROUP``                    → treated as FIELD (OF qualifier dropped).

Limitations (explicitly NOT handled):

- COBOL level-88 condition names (``SET FOO TO TRUE``): requires copybook context.
- Nested parentheses beyond trivial grouping.
- IS NUMERIC / IS ALPHABETIC predicates: left to Specter's own analysis.
- Figurative value comparisons with PIC-derived edit masks.
"""

from __future__ import annotations

import re
from typing import Any

_CLAUSE_SPLIT_RE = re.compile(r"\s+AND\s+", re.IGNORECASE)
_OR_SPLIT_RE = re.compile(r"\s+OR\s+", re.IGNORECASE)

# FIELD OF GROUP qualifier — strip to bare FIELD.
_OF_QUAL_RE = re.compile(r"\s+OF\s+[A-Z][A-Z0-9\-]*", re.IGNORECASE)

# Figurative constants → concrete values.
_FIGURATIVE_EQ: dict[str, Any] = {
    "SPACE": " ",
    "SPACES": " ",
    "ZERO": 0,
    "ZEROS": 0,
    "ZEROES": 0,
    "LOW-VALUE": "\x00",
    "LOW-VALUES": "\x00",
    "HIGH-VALUE": "\xff",
    "HIGH-VALUES": "\xff",
    "NULL": "",
    "NULLS": "",
}

# Figurative constants → a concrete "not equal to this" value.
_FIGURATIVE_NEQ: dict[str, Any] = {
    "SPACE": "Y",
    "SPACES": "Y",
    "ZERO": 1,
    "ZEROS": 1,
    "ZEROES": 1,
    "LOW-VALUE": "Y",
    "LOW-VALUES": "Y",
    "HIGH-VALUE": "\x00",
    "HIGH-VALUES": "\x00",
}

# Match a COBOL identifier (allows dashes), optionally qualified with OF GROUP.
_IDENT_RE = re.compile(r"[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)*", re.IGNORECASE)


def _strip_of_qualifier(clause: str) -> str:
    """Drop `OF GROUP` qualifiers (e.g. `MONTHLYI OF CORPT0AI` → `MONTHLYI`).

    The OF qualifier is for disambiguation in COBOL's REDEFINES / group context;
    for seeding purposes we use the bare field name — Specter's test harness
    will resolve the binding via its own variable_extractor.
    """
    return _OF_QUAL_RE.sub("", clause).strip()


def _parse_literal(raw: str) -> Any:
    """Parse a literal token (quoted string, number, or figurative constant)."""
    raw = raw.strip()
    if not raw:
        return None

    # Quoted string: single or double.
    if (raw.startswith("'") and raw.endswith("'")) or (raw.startswith('"') and raw.endswith('"')):
        return raw[1:-1]

    upper = raw.upper()
    if upper in _FIGURATIVE_EQ:
        return _FIGURATIVE_EQ[upper]

    # Bare number.
    if re.fullmatch(r"-?\d+", raw):
        return int(raw)
    if re.fullmatch(r"-?\d+\.\d+", raw):
        return float(raw)

    # Otherwise treat as a bare token (could be another identifier or symbol).
    return raw


def _parse_clause(clause: str) -> dict[str, Any] | None:
    """Parse a single atomic clause (no AND/OR)."""
    clause = _strip_of_qualifier(clause).strip().rstrip(".")
    if not clause:
        return None

    # Try NOT = first (longer match wins).
    m = re.match(
        r"^(?P<field>[A-Z][A-Z0-9\-]*)\s+(?:IS\s+)?NOT\s*(?:=|EQUAL\s+TO)\s*(?P<rhs>.+)$",
        clause,
        re.IGNORECASE,
    )
    if m:
        field = m.group("field").upper()
        rhs = m.group("rhs").strip()
        # Multi-value OR on RHS (e.g., "NOT = 'Y' OR 'y'"): pick the last; we'll
        # emit separate seeds per OR split at a higher level.
        rhs_first = _OR_SPLIT_RE.split(rhs)[0].strip()
        upper = rhs_first.upper()
        if upper in _FIGURATIVE_NEQ:
            return {field: _FIGURATIVE_NEQ[upper]}
        lit = _parse_literal(rhs_first)
        # "not equal to X" → pick any non-X value; pragmatic choice:
        if isinstance(lit, str):
            return {field: "X" if lit != "X" else "Y"}
        if isinstance(lit, (int, float)):
            return {field: lit + 1}
        return None

    # = or EQUAL TO
    m = re.match(
        r"^(?P<field>[A-Z][A-Z0-9\-]*)\s+(?:IS\s+)?(?:=|EQUAL(?:\s+TO)?)\s*(?P<rhs>.+)$",
        clause,
        re.IGNORECASE,
    )
    if m:
        field = m.group("field").upper()
        rhs = m.group("rhs").strip()
        rhs_first = _OR_SPLIT_RE.split(rhs)[0].strip()
        lit = _parse_literal(rhs_first)
        return None if lit is None else {field: lit}

    # Numeric comparisons.
    m = re.match(
        r"^(?P<field>[A-Z][A-Z0-9\-]*)\s+(?P<op>>=|<=|>|<)\s*(?P<rhs>.+)$",
        clause,
        re.IGNORECASE,
    )
    if m:
        field = m.group("field").upper()
        op = m.group("op")
        rhs = _parse_literal(m.group("rhs").strip())
        if isinstance(rhs, (int, float)):
            adjust = {">": 1, ">=": 0, "<": -1, "<=": 0}[op]
            return {field: rhs + adjust}

    return None


def parse_precondition(text: str) -> list[dict[str, Any]]:
    """Parse a rule precondition string into one or more input_state dicts.

    Returns a list because top-level OR in the precondition produces multiple
    alternative seeds (each seed fulfills one disjunct). An empty list means
    nothing could be parsed — caller may skip emitting a seed.

    The parser accepts partial success: unparseable clauses are dropped, but
    the accumulated field → value assignments from parseable clauses are still
    returned. A partial seed is better than no seed.
    """
    if not text or not text.strip():
        return []

    # Normalize: collapse whitespace, strip trailing punctuation.
    text = re.sub(r"\s+", " ", text).strip().rstrip(".")

    # Detect top-level OR and emit one seed per disjunct. We split at the OUTER
    # OR only — anything inside parens is left to the clause parser.
    # Simple heuristic: if the text has OR but no AND, split on OR.
    # If it has both, we keep AND clauses intact and split on OR first, then
    # re-join the AND sub-clauses within each disjunct.
    disjuncts = _OR_SPLIT_RE.split(text) if _OR_SPLIT_RE.search(text) else [text]

    seeds: list[dict[str, Any]] = []
    for disj in disjuncts:
        state: dict[str, Any] = {}
        for clause in _CLAUSE_SPLIT_RE.split(disj):
            parsed = _parse_clause(clause)
            if parsed:
                state.update(parsed)
        if state:
            seeds.append(state)

    return seeds
