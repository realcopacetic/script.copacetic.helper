# Comments removed or rewritten: `resources/lib/builders/resolver.py`

Copied verbatim by cleanup batch H6; line numbers are main at 81b3963. Deleted in F1.


## (module)

- L2:
  ```
  """
  Configs and controls resolvers.
  
  Pure resolution from pre-merged template data — no IO. Loading is the
  caller's responsibility (see templates.py). Resolvers are constructed
  fresh per Dynamic Editor session and discarded with the manager that
  owns them.
  """
  ```
  → module docstring rewritten

## ConfigsResolver._resolve_one

- L165:
  ```
  # include: rule order is priority order, so a trailing `true`
  # catch-all behaves as an else branch (resolve_default takes items[0])
  ```
  → rewritten: Rule order is priority order, so a trailing true catch-all acts as an else (resolve_default takes items[0]).
