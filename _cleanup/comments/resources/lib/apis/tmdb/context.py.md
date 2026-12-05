# Comments removed or rewritten: `resources/lib/apis/tmdb/context.py`

Copied verbatim by cleanup batch H2; line numbers are main at 8d42c42. Deleted in F1.


## (module)

- L8:
  ```
  # The library types whose details carry a TMDb uniqueid worth looking up
  ```
  → removed
- L11:
  ```
  # A library movie's or show's TMDb id once found, kept for the process until this
  # Kodi's next library update of it: a season's bar and metadata serve look it up once
  ```
  → rewritten: Kept until Kodi next updates the item, so a season's bar and metadata serve look it up once.

## resolve_tmdb_context

- L61:
  ```
  # "* All seasons" node: no season number — skip the uniqueid lookup.
  ```
  → rewritten: The "* All seasons" node has no season number.
- L75:
  ```
  # its UniqueID(tmdb) is the episode's: look up the show
  ```
  → rewritten: An episode's UniqueID(tmdb) is its own, not the show's.

## R2 (re-cut)

Line numbers from main `9c2c995`.

### module level (line 15) — rewritten

```python
# Kept until Kodi next updates the item, so a
# season's bar and metadata serve look it up once.
```
