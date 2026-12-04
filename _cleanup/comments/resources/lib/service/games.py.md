# Comments removed or rewritten: `resources/lib/service/games.py`

Copied verbatim by cleanup batch H4; line numbers are main at eff1e56. Deleted in F1.


## (module)

- L20:
  ```
  # The skin's map of game add-on ids to systems, relative to the skin's folder.
  ```
  → removed
- L22:
  ```
  # Kodi's saves, a folder per game file's name: each save with a picture beside it.
  ```
  → rewritten: Kodi keeps saves in a folder per game file, each save with a picture beside it.
- L24:
  ```
  # the blur's file name in BLURS, before its picture's time
  ```
  → rewritten: Start of the blur's file name in BLURS; the picture's time follows.

## identity

- L49:
  ```
  # none in a skin without one
  ```
  → rewritten: Empty in a skin without the mapping.

## autosave_blur

- L75:
  ```
  # a save deleted between the listing and the read
  ```
  → rewritten: A save deleted between the listing and the read.
- L78:
  ```
  # the OSD opened again before the next autosave
  ```
  → rewritten: Already made: the OSD opened again before the next autosave.
- L80:
  ```
  # a new picture only
  ```
  → rewritten: Imported only when a new picture needs blurring.
- L88:
  ```
  # Kodi is still writing it
  ```
  → rewritten: Kodi is still writing the picture.
- L90:
  ```
  # the decode failed: usually Kodi still writing its body
  ```
  → rewritten: The decode failed, usually because Kodi is still writing the picture.
- L95:
  ```
  # Kodi's cached copies of them
  ```
  → removed
