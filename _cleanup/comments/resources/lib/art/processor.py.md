# Comments removed or rewritten: `resources/lib/art/processor.py`

Copied verbatim by cleanup batch H6; line numbers are main at 81b3963. Deleted in F1.


## ImageProcessor.crop

- L77:
  ```
  # thumbnail() is in place; measure shares it
  ```
  → rewritten: thumbnail() works in place, and measure shares the image.
- L82:
  ```
  # invalid clearlogo
  ```
  → removed

## ImageProcessor.blur

- L139:
  ```
  # resized as RGBA: no key colour at its edges
  ```
  → rewritten: Resized as RGBA, so no key colour bleeds in at its edges.

## ImageProcessor.darken

- L178:
  ```
  # resized as RGBA: no key colour at its edges
  ```
  → rewritten: Resized as RGBA, so no key colour bleeds in at its edges.
- L182:
  ```
  # colours from where the rects sit: the part the skin shows
  ```
  → rewritten: Colours from where the rects sit: the part the skin shows.
