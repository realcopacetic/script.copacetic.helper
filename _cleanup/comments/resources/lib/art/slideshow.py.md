# Comments removed or rewritten: `resources/lib/art/slideshow.py`

Copied verbatim by cleanup batch H6; line numbers are main at 81b3963. Deleted in F1.


## Slideshow

- L44:
  ```
  # a listing's limit comes before the art test: sample from more
  ```
  → rewritten: A listing's limit comes before the art test, so sample from more.
- L46:
  ```
  # or .xsp: art per item
  ```
  → rewritten: These paths, or an .xsp, have art per item.
- L47:
  ```
  # seconds: a slower failed slide (a dead share) waits the interval
  ```
  → rewritten: Seconds: a slower failed slide (a dead share) waits the full interval.
- L55:
  ```
  # Kodi's own picture extensions, less the archive and feed types
  ```
  → rewritten: Kodi's own picture extensions, less the archive and feed types.

## Slideshow.__init__

- L81:
  ```
  # the current slide's (item, fanart)
  ```
  → removed

## Slideshow.tick

- L82:
  ```
  # the params its darken was measured by
  ```
  → rewritten: The params its darken was measured by.
- L83:
  ```
  # the session's first slide is the next splash's
  ```
  → rewritten: The session's first slide becomes the next splash.

## Slideshow._advance

- L124:
  ```
  # after the fetch: a slow source eats no interval
  ```
  → rewritten: Taken after the fetch, so a slow source eats no interval.
- L127:
  ```
  # a new source with nothing to show (e.g. path set to None)
  ```
  → removed
- L130:
  ```
  # the splash needn't wait
  ```
  → rewritten: Tells the splash it needn't wait.
- L142:
  ```
  # rest a whole interval after it
  ```
  → removed

## Slideshow._fetch_batch

- L211:
  ```
  # full cycle shown — start over
  ```
  → removed

## Slideshow._fetch_custom

- L272:
  ```
  # wrapped like Kodi's own art
  ```
  → rewritten: Wrapped like Kodi's own art.

## Slideshow._process

- L294:
  ```
  # declaration absent: plain blur
  ```
  → removed
- L303:
  ```
  # crop and colour
  ```
  → removed
- L309:
  ```
  # a multiimage needs the plain path
  ```
  → rewritten: A multiimage needs the plain path.
