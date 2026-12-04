# Comments removed or rewritten: `resources/lib/builders/templates.py`

Copied verbatim by cleanup batch H6; line numbers are main at 81b3963. Deleted in F1.


## (module)

- L2:
  ```
  """
  Template loading and caching for the resolver layer.
  
  The build pipeline writes a consolidated cache to disk after a successful
  build. The Dynamic Editor reads it on open instead of walking source
  folders. Falls back to source on cache miss.
  """
  ```
  → module docstring rewritten

## cache_is_current

- L75:
  ```
  # none before outputs were recorded
  ```
  → rewritten: Empty before outputs were recorded.
