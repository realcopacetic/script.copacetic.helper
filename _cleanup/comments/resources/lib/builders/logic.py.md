# Comments removed or rewritten: `resources/lib/builders/logic.py`

Copied verbatim by cleanup batch H6; line numbers are main at 81b3963. Deleted in F1.


## RuleEngine

- L15:
  ```
  # Regex to match conditions in the form: "[not] EvaluatorKeyword(param1, param2)"
  ```
  → rewritten: Matches "[not] EvaluatorKeyword(param1, param2)".

## RuleEngine._evaluate_condition

- L63:
  ```
  # Constants, bare or negated (a token substituted into "not {flag}")
  ```
  → rewritten: Constants, bare or negated (a token substituted into "not {flag}").
- L67:
  ```
  # Native Kodi XML boolean expression in format xml()
  ```
  → removed
- L76:
  ```
  # focused(123) → Control.HasFocus(123) / useful as builders can substitute rules
  # in the format focused("string") into focused("id") with simple substitution
  ```
  → rewritten: focused(123) becomes Control.HasFocus(123), so a builder can substitute a name for the id.
- L83:
  ```
  # Non-numeric focused() args (e.g. "movies_item") are resolved
  # at runtime by the Dynamic Editor, not at build time.
  ```
  → rewritten: Non-numeric focused() args are resolved at runtime by the dynamic editor.
- L87:
  ```
  # Compound expressions: '|' (OR) binds looser than '+' (AND).
  ```
  → rewritten: '|' (OR) binds looser than '+' (AND).
- L95:
  ```
  # Use regex matching for all other conditions.
  ```
  → removed

## RuleEngine.invert

- L117:
  ```
  # "true" entries are filtered because they represent unconditional visibility;
  # the fallback system assumes at most one expression per group is "true".
  ```
  → rewritten: "true" entries mean unconditional, and fallback allows at most one per group.
