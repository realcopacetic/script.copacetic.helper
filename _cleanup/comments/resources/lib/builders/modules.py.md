# Comments removed or rewritten: `resources/lib/builders/modules.py`

Copied verbatim by cleanup batch H6; line numbers are main at 81b3963. Deleted in F1.


## (module)

- L20:
  ```
  # Tokens Kodi's CGUIInfoLabel::Parse matches literally ($INFO/$ESCINFO/
  # $VAR/$ESCVAR) — must survive URL-encoding to resolve at runtime.
  ```
  → rewritten: Tokens Kodi's CGUIInfoLabel::Parse matches literally must survive URL-encoding.
- L23:
  ```
  # Escaped variants supply their own quotes via CInfoPortion::Get (Paramify),
  # so the JSON string quotes around them must be stripped post-encoding.
  ```
  → rewritten: Escaped variants supply their own quotes (CInfoPortion::Get, Paramify), so the JSON quotes around them are stripped after encoding.
- L27:
  ```
  # A ``true`` conjunct opening a term or closing one.
  ```
  → rewritten: A ``true`` conjunct opening or closing a term.

## BaseBuilder.process_elements

- L115:
  ```
  # An item's ``also`` metadata: a pass more per row, its fields over the item's
  ```
  → rewritten: An item's ``also`` metadata adds a pass per row, its fields over the item's.

## ExpressionsBuilder.resolve_values

- L561:
  ```
  # short-circuit with override
  ```
  → removed

## VariablesBuilder._expand_cluster

- L819:
  ```
  # With zero subs a name still emits if it needs no row (constant, or
  # filled by mapping tokens and template items), with token-free rows only.
  ```
  → rewritten: With no subs a name still emits if it needs no row (a constant, or filled by mapping tokens and template items), with token-free rows only.
