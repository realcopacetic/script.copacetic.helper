# Comments removed or rewritten: `resources/lib/shared/genres.py`

Copied verbatim by cleanup batch H8; line numbers are main at 81b3963. Deleted in F1.


## (module)

- L11:
  ```
  # Genres a later, shorter keyword would mis-file (dancehall and dance, rave hardcore
  # and punk hardcore, wassoulou and soul): their bucket, or None for the fallback
  ```
  → rewritten: Genres a shorter keyword would mis-file (dancehall as dance); None is the fallback.
- L49:
  ```
  # Each bucket's keywords; narrow buckets before the broad one they split from (Blues
  # before Rock, Techno before Electronic), Rock and Pop near the end as the broadest
  ```
  → rewritten: Narrow buckets go before their broad ones; Rock and Pop, the broadest, go last.
- L175:
  ```
  # Kodi's music itemseparator by default, joining ListItem.Genre
  ```
  → rewritten: Kodi's default music itemseparator, joining ListItem.Genre.
