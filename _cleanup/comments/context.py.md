# Comments removed or rewritten: `context.py`

Copied verbatim by cleanup batch H3; line numbers are main at 0af9588. Deleted in F1.


## module

- L9:
  ```
  # A context item gets [addon_id, args] and the clicked item as sys.listitem;
  # args uses RunScript's comma syntax, so action=rate_song,rating=0 works.
  ```
  → rewritten: Kodi passes a context item [addon_id, args], args in RunScript's comma syntax.
- L14:
  ```
  # year or originalyear nodes
  ```
  → rewritten: Year nodes report a media type of year or originalyear.
