Specter found {{ path_count }} distinct paths mapping to your single intent node at {{ location }}:

{% for path in paths -%}
- Path `{{ path.path_id }}`: `{{ path.constraint }}` → {{ path.outcome }}
{% endfor %}

Are these truly one rule, or should they be differentiated into separate rules?

If they are one rule, please confirm and add the distinguishing precondition that makes them all equivalent. If they are separate rules, please split your documentation so each path has its own rule_id with distinct preconditions.

Evidence: {{ evidence | tojson }}
