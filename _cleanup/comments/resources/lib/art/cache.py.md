# Comments removed or rewritten: `resources/lib/art/cache.py`

Copied verbatim by cleanup batch H6; line numbers are main at 81b3963. Deleted in F1.


## CacheContext

- L27:
  ```
  # seconds a failed web source is not asked for again
  ```
  → rewritten: Seconds a failed web source is not asked for again.

## ArtworkCacheManager.prepare

- L74:
  ```
  # the URL's suffix first: equal times keep it
  ```
  → rewritten: The URL's own suffix goes first, so it wins when both copies have equal times.
- L76:
  ```
  # a copy cleared meanwhile
  ```
  → removed

## ArtworkCacheManager.with_process_variant

- L137:
  ```
  # Only need unique filenames for file-writing processes (folder is not None).
  ```
  → rewritten: Only file-writing processes (given a folder) need a unique file name.

## ArtworkCacheManager.read_lookup

- L198:
  ```
  # present and not None
  ```
  → removed

## ArtworkCacheManager.write_lookup

- L200:
  ```
  # the key holds the source's hash: a changed source misses
  ```
  → rewritten: The key holds the source's hash, so a changed source misses.
- L222:
  ```
  # Every input field, unused ones as None: a row that set more is another variant
  ```
  → rewritten: Every input field, unused ones as None: a row setting more is another variant.
- L227:
  ```
  # Will be replaced by add_entry below
  ```
  → rewritten: Replaced by add_entry below.
- L231:
  ```
  # False when Kodi failed, or the file was already gone
  ```
  → rewritten: xbmcvfs.delete is False if Kodi failed or the file was gone.
- L246:
  ```
  # its row keeps the file known: the next write retries
  ```
  → rewritten: Its row keeps the file known, so the next write retries.
