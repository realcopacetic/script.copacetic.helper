# Comments removed or rewritten: `resources/lib/shared/sqlite.py`

Copied verbatim by cleanup batch H7; line numbers are main at 81b3963. Deleted in F1.


## (module)

- L23:
  ```
  # sqlite3 refuses another thread's connection
  ```
  → rewritten: sqlite3 refuses another thread's connection, so each thread keeps its own.
- L24:
  ```
  # (handler class, db path) whose schema this process has checked
  ```
  → rewritten: (handler class, db path) pairs whose schema this process has checked.

## SQLiteHandler.__init__

- L42:
  ```
  # Once per process and table: the service builds handlers on every serve
  ```
  → rewritten: Once per process and table, as the service builds handlers on every serve.

## ArtworkCacheHandler._initialize_database

- L186:
  ```
  # an older cache: drop its pre two-pass rows, once
  ```
  → rewritten: An older cache: drop its rows from before two-pass, once.

## ApiCacheHandler._initialize_database

- L337:
  ```
  # TMDb's own, pre api_cache
  ```
  → rewritten: tmdb_cache was TMDb's own table before api_cache.
