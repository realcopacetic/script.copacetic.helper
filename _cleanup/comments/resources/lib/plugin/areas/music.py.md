# Comments removed or rewritten: `resources/lib/plugin/areas/music.py`

Copied verbatim by cleanup batches; deleted in F1.


## R1 (re-cut)

Line numbers are main at ed1207e.

### MusicHandlers.similar_music

- L146:
  ```
  # Kodi's "is" is a LIKE, so "_" or "%" in a name
  # can match another artist too.
  ```
  → rewritten: Kodi's "is" is a LIKE, so a "_" or "%" in a name can match another artist.

### MusicHandlers._word_aside

- L360:
  ```
  # In its own thread nothing above would log the error.
  ```
  → moved into the block below, unchanged

### MusicHandlers._soundtrack_film

- L773:
  ```
  # JSON-RPC has no uniqueid filter, so read every
  # id, then the match's details.
  ```
  → rewritten: JSON-RPC has no uniqueid filter: read every id, then the match's details.
