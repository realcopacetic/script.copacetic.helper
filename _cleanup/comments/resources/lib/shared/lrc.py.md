# Comments removed or rewritten: `resources/lib/shared/lrc.py`

Copied verbatim by cleanup batch H8; line numbers are main at 81b3963. Deleted in F1.


## (module)

- L6:
  ```
  # Home property: the service's synced lines as JSON, for plugins
  ```
  → rewritten: Home properties: synced lines and those too long for the box as JSON; the plain text.
- L7:
  ```
  # Home property: those too long for the playing line's box, JSON
  ```
  → removed
- L8:
  ```
  # Home property: the plain text, for the skin and plugins
  ```
  → removed
- L9:
  ```
  # A line's neighbours by offset, for the skin's distance fade: the service publishes
  # the playing line's as lyrics_<key>, the info=lyrics items carry their own
  ```
  → rewritten: Neighbour offsets for the skin's distance fade, published as lyrics_<key>.
- L13:
  ```
  # A line's leading time stamps: [mm:ss], [mm:ss.xx] or [mm:ss.xxx], some writers' colon
  ```
  → rewritten: Leading time stamps: [mm:ss], [mm:ss.xx] or [mm:ss.xxx], some writers using a colon.
- L17:
  ```
  # enhanced LRC's word stamps
  ```
  → rewritten: Enhanced LRC's word stamps.
- L18:
  ```
  # LRC's tags ([ar:...], [offset:...]: lowercase keys) and stamps, timed or not; a
  # lyric's own [Chorus] or [Verse 1: Name] has neither form
  ```
  → rewritten: LRC tags ([ar:...]) and stamps; a lyric's own [Chorus] or [Verse 1: Name] is neither.
