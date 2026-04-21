Your documented rule `{{ rule_id }}` has no satisfying path in Specter's coverage of {{ module }}.

Rule: {{ rule_description }}
Preconditions: {{ rule_preconditions }}

Possible causes:

1. **Dead code** — the code implementing this rule is unreachable given current data constraints. If so, mark the implementation location as a dead_code_candidate.
2. **Missing precondition context** — the rule's stated preconditions don't match the actual guard on the implementing branch. Please review and tighten or broaden the preconditions.
3. **Rule is incorrect** — the documented postcondition doesn't match any observable path outcome. Review and correct, or remove.

Evidence: {{ evidence | tojson }}
