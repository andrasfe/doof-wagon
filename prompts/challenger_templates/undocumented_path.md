Specter reached this path at {{ location }} with no business rule covering it:

Path constraint: `{{ path_constraint }}`
Outcome: {{ outcome }}

Is this intentional silent handling, a missing rule, or dead code?

- If **intentional silent handling**, please document why the path is deliberately unspecified (e.g., "default pass-through, no business effect").
- If a **missing rule**, add a rule_id with the precondition matching this constraint and its intended postcondition.
- If **dead code**, mark it as a dead_code_candidate with confidence level so Specter stops reporting it.

Evidence: {{ evidence | tojson }}
