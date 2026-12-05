# Comments removed or rewritten: `resources/lib/apis/tmdb/transform.py`

Copied verbatim by cleanup batch H2; line numbers are main at 8d42c42. Deleted in F1.


## (module)

- L27:
  ```
  # show-level, fit an episode
  ```
  → rewritten: Show-level keys that still fit an episode.
- L29:
  ```
  # Home property: the warning logs once a session
  ```
  → rewritten: A Home property, so the refused-token warning logs once a session.
- L30:
  ```
  # items fetched aside at once, keyed by tmdb_to_canonical's args
  ```
  → removed
- L46:
  ```
  # Smallest image kept per list, at exactly its shape: TMDb's small or odd-sized
  # uploads are mostly poor (Ash, 3 Nov 2026). Logos come in every shape.
  ```
  → rewritten: TMDb's small or odd-sized uploads are mostly poor; logos come in every shape.
- L227:
  ```
  # Items fetched for served calls: tmdb_to_canonical's positional args are the key; a
  # dead network keeps the stale answer, which is no news
  ```
  → rewritten: Fetches for served calls, keyed by tmdb_to_canonical's arguments; a dead network's stale answer is no news.

## tmdb_lookup

- L100:
  ```
  # no episode lookup: never the show's Title or Plot
  ```
  → rewritten: There's no episode lookup, so an episode never takes the show's title or plot.
- L115:
  ```
  # off: not even the cache
  ```
  → rewritten: TMDb off: not even the cache is read.
- L128:
  ```
  # the art-bearing entry is a superset
  ```
  → rewritten: The art-bearing entry is a superset of the |noart one.
- L134:
  ```
  # Both stale: the art entry, which the metadata serve renews with TMDb multiart on
  # (off, it renews |noart, so an older art entry wins until that one is fresh)
  ```
  → rewritten: Both stale: the art entry wins, which the metadata serve renews when TMDb multiart is on.
- L137:
  ```
  # a served call: the network never holds the pipeline
  ```
  → rewritten: A served call: the network never holds up the pipeline.
- L139:
  ```
  # A copy: the caller changes the answer it is handed (metadata's trailers)
  ```
  → rewritten: A copy, as the caller changes the answer it is handed (metadata's trailers).
- L142:
  ```
  # A fetch that ended since the read isn't joined: no re-serve, nothing to mask
  ```
  → rewritten: A fetch that ended since the read isn't joined: nothing to re-serve or unmask.
- L158:
  ```
  # renamed: Python unbinds the except's name after it
  ```
  → rewritten: Rebound because Python unbinds the except's name after the block.
- L160:
  ```
  # Once it ends, answered or refused (one that dies is asked again): a past airing
  # waits for tomorrow's fetch (_cached)
  ```
  → rewritten: Stamped once a fetch ends, answered or refused, so a past airing waits for tomorrow.
- L166:
  ```
  # the failure the user can fix
  ```
  → removed
- L168:
  ```
  # Both stale: the art entry first, as a cache-only read (with multiart off an
  # older one can win until |noart is renewed), kept in |noart for the wait
  ```
  → rewritten: Both stale: the art entry wins, kept under this key for the wait.
- L171:
  ```
  # The stale item, else a negative entry
  ```
  → removed

## _cached

- L195:
  ```
  # YYYY-MM-DD: string order is time order
  ```
  → rewritten: ISO dates compare correctly as strings.
- L199:
  ```
  # Asked once a day: TMDb can name a past airing a day on, offline keeps it
  ```
  → rewritten: TMDb can name a past airing a day late, so ask once a day; offline the item stays.

## _build_tmdb_canonical_item

- L252:
  ```
  # fetch_tmdb_fields keeps no None
  ```
  → rewritten: fetch_tmdb_fields drops None values.

## _handle_image_list_art

- L377:
  ```
  # backdrop_path or poster_path in the list: the filtered list decides
  ```
  → rewritten: A backdrop_path or poster_path also in the list gives way to the filtered list.

## R2 (re-cut)

Line numbers from main `9c2c995`.

### tmdb_lookup (line 124) — removed

```python
        # TMDb off: not even the cache is read.
```

### tmdb_lookup (line 144) — rewritten

```python
    # Both stale: the art entry wins, which the
    # metadata serve renews when TMDb multiart is on.
```

### tmdb_lookup (line 150) — rewritten

```python
            # A copy, as the caller changes the answer
            # it is handed (metadata's trailers).
```

### tmdb_lookup (line 173) — rewritten

```python
    # Stamped once a fetch ends, answered or
    # refused, so a past airing waits for tomorrow.
```

### _cached (line 211) — rewritten

```python
            # TMDb can name a past airing a day late, so
            # ask once a day; offline the item stays.
```

### module level (line 240) — rewritten

```python
# Fetches for served calls, keyed by tmdb_to_canonical's
# arguments; a dead network's stale answer is no news.
```

### _handle_image_list_art (line 391) — rewritten

```python
            # A backdrop_path or poster_path also in
            # the list gives way to the filtered list.
```
