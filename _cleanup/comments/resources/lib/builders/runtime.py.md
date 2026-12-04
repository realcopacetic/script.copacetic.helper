# Comments removed or rewritten: `resources/lib/builders/runtime.py`

Copied verbatim by cleanup batch H6; line numbers are main at 81b3963. Deleted in F1.


## (module)

- L2:
  ```
  """
  Runtime state management for dynamic editor windows.
  
  RuntimeStateManager owns the skin's runtime state read/write lifecycle and
  holds references to ConfigsResolver and ControlsResolver. The resolvers
  themselves live in resolver.py; loading lives in templates.py.
  """
  ```
  → module docstring rewritten
- L33:
  ```
  # Namespace for deterministic default-entry ids: clean reseeds reproduce
  # identical runtime_ids, keeping baked XML references valid across seeds.
  ```
  → rewritten: Deterministic default-entry ids: a clean reseed reproduces the same runtime_ids, so baked XML references stay valid.
- L37:
  ```
  # Fields every entry carries; a row with nothing else holds no user choice.
  ```
  → rewritten: Fields every entry carries; a row with nothing else holds no user choice.

## RuntimeStateManager._write_and_invalidate

- L149:
  ```
  # The file is there but holds no object: keep it rather than overwrite it,
  # beside any earlier backup (.bak, .bak1, …).
  ```
  → rewritten: The file holds no object: keep it, beside any earlier .bak, .bak1, …

## RuntimeStateManager.initialize_runtime_state

- L437:
  ```
  # Users can't reorder a fixed list: rows follow items, orphans last.
  ```
  → rewritten: Users can't reorder a fixed list: rows follow items, orphans last.
- L447:
  ```
  # This state won't seed again: with the cache gone, a build that fails
  # after this point retries next start.
  ```
  → rewritten: This state won't seed again: with the cache gone, a build that fails after this retries next start.

## RuntimeStateManager._carry_moved_fields

- L469:
  ```
  # not global, nor an item no row is kept for
  ```
  → rewritten: Not global, nor an item no row is kept for.

## RuntimeStateManager.format_metadata

- L658:
  ```
  # Again after formatting, for a $LOCALIZE inside a substituted value
  ```
  → rewritten: Again after formatting, for a $LOCALIZE inside a substituted value.

## RuntimeStateManager.reset_runtime_state_for

- L904:
  ```
  # Metadata parents name parent_mapping items: only those children fall back
  ```
  → rewritten: Metadata parents name parent_mapping items: only those children fall back.
- L913:
  ```
  # A parent no longer in the defaults hands over to the item's own
  ```
  → rewritten: A parent no longer in the defaults hands over to the item's own.
