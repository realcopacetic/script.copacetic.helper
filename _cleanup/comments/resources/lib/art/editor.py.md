# Comments removed or rewritten: `resources/lib/art/editor.py`

Copied verbatim by cleanup batch H6; line numbers are main at 81b3963. Deleted in F1.


## (module)

- L36:
  ```
  # suffix: the format the process writes, whatever the source's
  ```
  → rewritten: The suffix is the format a process writes, whatever the source's.
- L48:
  ```
  # the measurement row compose reads; named before the two passes
  ```
  → rewritten: The measurement row compose reads; named before the two passes.
- L52:
  ```
  # in the row's key: raise it when the measure changes
  ```
  → rewritten: Part of the row's key: raise it when the measure changes.
- L55:
  ```
  # the blur (step 2) or its tinted copy (step 3) with alpha, by compose
  ```
  → rewritten: The blur (step 2) or its tinted copy (step 3) with alpha, by compose.
- L64:
  ```
  # in the band's cache token: raise it when its output changes
  ```
  → rewritten: Part of the band's cache token: raise it when its output changes.
- L67:
  ```
  # EXIF tag Kodi turns a picture upright by, to draw and cache it
  ```
  → rewritten: The EXIF tag Kodi turns a picture upright by, to draw and cache it.
- L68:
  ```
  # the formats whose tag Kodi's decoder reads
  ```
  → rewritten: The formats whose orientation tag Kodi's decoder reads.
- L69:
  ```
  # orientation: its Image.transpose method, as Pillow's exif_transpose
  ```
  → rewritten: Orientation to its Image.Transpose value, the table in Pillow's exif_transpose; numbers, so PIL isn't imported here.
- L70:
  ```
  # FLIP_LEFT_RIGHT
  ```
  → removed
- L71:
  ```
  # ROTATE_180
  ```
  → removed
- L72:
  ```
  # FLIP_TOP_BOTTOM
  ```
  → removed
- L73:
  ```
  # TRANSPOSE
  ```
  → removed
- L74:
  ```
  # ROTATE_270
  ```
  → removed
- L75:
  ```
  # TRANSVERSE
  ```
  → removed
- L76:
  ```
  # ROTATE_90
  ```
  → removed

## ImageEditor

- L78:
  ```
  # the processes that read a source at its own size
  ```
  → removed

## ImageEditor.image_processor

- L122:
  ```
  # opened sources by URL: one open per source per serve
  ```
  → removed
- L126:
  ```
  # a bad frame param raises
  ```
  → removed
- L149:
  ```
  # freed now, not at a plugin's exit: the service lives on (finding 13)
  ```
  → rewritten: Freed now, not at exit, as the service process lives on.

## ImageEditor._drafts

- L172:
  ```
  # another art type's, of this source
  ```
  → rewritten: Another art type's draft of the same source, if any.

## ImageEditor._handle_jobs

- L211:
  ```
  # one hash per source per serve
  ```
  → rewritten: One context, and so one hash, per source per serve.
- L239:
  ```
  # a row's key fields are inputs: only its results merge
  ```
  → rewritten: A row's key fields are inputs: only its results merge.
- L270:
  ```
  # however passed
  ```
  → rewritten: Decoded, however the URL was passed in.

## ImageEditor._compose

- L307:
  ```
  # "colour:ratio": that rect's own target
  ```
  → rewritten: Each source is "colour:ratio": that rect's own target.
- L309:
  ```
  # no logo: the default colour and target
  ```
  → rewritten: With no logo, the rect takes the default colour and target.
- L325:
  ```
  # the accent's floor: logo hue, else art's
  ```
  → rewritten: The accent's floor: the logo's hue, else the art's.
- L336:
  ```
  # step 3 changes the blur toward each candidate's tint
  ```
  → rewritten: Step 3 changes the blur toward each candidate's tint.

## ImageEditor._band

- L370:
  ```
  # fade and version are in the token: a new band is a new file Kodi loads
  ```
  → rewritten: Fade and version are in the token, so a new band is a new file Kodi loads.
- L389:
  ```
  # PIL: a cache miss only
  ```
  → rewritten: Imported here, as only a cache miss needs PIL.

## ImageEditor._run_processor

- L499:
  ```
  # only the call that opens the source resolves and deletes it
  ```
  → rewritten: Only the call that opens the source resolves and deletes it.
- L533:
  ```
  # a temp copy left behind is only a leak: each copy has its own name
  ```
  → rewritten: A temp copy left behind only leaks: each copy has its own name.

## ImageEditor._image_open

- L583:
  ```
  # before the first load; other formats ignore it
  ```
  → rewritten: Before the first load; formats other than JPEG ignore it.
- L586:
  ```
  # a bad EXIF header: as stored
  ```
  → rewritten: A bad EXIF header leaves the picture as stored.
