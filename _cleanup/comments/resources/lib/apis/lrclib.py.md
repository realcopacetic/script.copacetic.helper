# Comments removed or rewritten: `resources/lib/apis/lrclib.py`

Copied verbatim by cleanup batch H2; line numbers are main at 8d42c42. Deleted in F1.


## (module)

- L15:
  ```
  # Lyrics rarely change once posted: a long life covers replays and offline playback;
  # a song with none may gain them. A song LRCLIB doesn't know (404) waits 7 days
  ```
  → rewritten: Posted lyrics rarely change, while a song with none may gain them.
- L18:
  ```
  # seconds a search hit's length may sit from the file's
  ```
  → rewritten: Seconds a search hit's length may differ from the file's.
- L19:
  ```
  # /search's fallback query: no album or length
  ```
  → removed
- L20:
  ```
  # seconds a request waits: one fits inside Kodi's 5 s for a script's exit
  ```
  → rewritten: One request fits inside the 5 s Kodi gives a script to exit.

## _fetch

- L63:
  ```
  # Kodi waits on a script's threads at exit and kills it after 5 s
  ```
  → rewritten: Kodi waits on a script's threads at exit and kills it after 5 s.
