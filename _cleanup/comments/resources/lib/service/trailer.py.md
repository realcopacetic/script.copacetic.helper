# Comments removed or rewritten: `resources/lib/service/trailer.py`

Copied verbatim by cleanup batch H4; line numbers are main at eff1e56. Deleted in F1.


## enter_fullscreen

- L25:
  ```
  # trailer_return can't reopen a season: let that close end the visit
  ```
  → rewritten: trailer_return can't reopen a season, so closing one ends the visit.

## start_flight

- L40:
  ```
  # wanted again: its 5 s grace counts from now
  ```
  → rewritten: Wanted again: its 5 s grace restarts now.
- L42:
  ```
  # the service starts the waiting request when that one lands
  ```
  → rewritten: The service starts the waiting request when that one lands.
- L45:
  ```
  # Kodi < 22: YouTube sets this before a resolve, and a cancelled one strands it
  ```
  → rewritten: Kodi < 22: YouTube sets this before a resolve, and a cancelled one strands it.

## TrailerZoomController

- L65:
  ```
  # frame-fitting basis; viewport WxH is in skin coords
  ```
  → rewritten: Frame-fitting basis; the viewport's size is in skin coordinates.
- L66:
  ```
  # absorb matte variance between trailer encodes and library AR
  ```
  → rewritten: Absorbs matte differences between trailer encodes and the library's aspect ratio.

## TrailerZoomController._get_content_ar

- L147:
  ```
  # Prefer trailer AR if YouTube not reporting as 16:9
  ```
  → rewritten: Prefer the trailer's aspect ratio when YouTube doesn't report 16:9.
