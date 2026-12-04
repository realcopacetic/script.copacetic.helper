# Comments removed or rewritten: `resources/lib/art/darken.py`

Copied verbatim by cleanup batch H6; line numbers are main at 81b3963. Deleted in F1.


## (module)

- L18:
  ```
  # alpha to a paste mask: any alpha shows
  ```
  → rewritten: Maps alpha to a paste mask: any alpha shows.
- L19:
  ```
  # ramp's sampling step, px
  ```
  → rewritten: The ramp's sampling step, in px.
- L20:
  ```
  # smoothstep of 1 - r, by r squared in 1024 steps
  ```
  → rewritten: Smoothstep of 1 - r, indexed by r squared in 1024 steps.

## ramp

- L50:
  ```
  # Where the right-hand fade starts; it ends as before
  ```
  → rewritten: The inset moves where the right-hand fade starts, not where it ends.
- L71:
  ```
  # solid to the fade's start, however sampled
  ```
  → rewritten: Solid up to the fade's start, however it was sampled.

## ramp.centres

- L52:
  ```
  # sampled: the fade is smooth
  ```
  → rewritten: Sampled every RAMP_STEP px, as the fade is smooth.
- L54:
  ```
  # where each sample lands at full size
  ```
  → rewritten: Where each sample lands at full size.

## ramp.column

- L61:
  ```
  # the oval's height above the box at x
  ```
  → rewritten: The oval's height above the box at x.
- L62:
  ```
  # soft floor
  ```
  → rewritten: A smooth max of f and half (a soft floor), capped at margin.

## pull_table

- L102:
  ```
  # bisection: luminance is monotonic in the pull
  ```
  → rewritten: Bisection works because luminance is monotonic in the pull.

## ColorDarken.band

- L208:
  ```
  # ramp divides by it
  ```
  → rewritten: At least 1, as ramp divides by it.
- L210:
  ```
  # the fade and one clear sample: ramp's edge rows are 0
  ```
  → rewritten: The fade plus one clear sample, as ramp's edge rows are 0.
- L220:
  ```
  # the change's fade starts inside the label's end: gentler there
  ```
  → rewritten: The change's fade starts inside the label's end, so it is gentler there.
- L227:
  ```
  # black wherever it's clear: a small PNG
  ```
  → rewritten: Black wherever the band is clear, which keeps the PNG small.

## ColorDarken.band.local

- L214:
  ```
  # the band and its fade: all it touches
  ```
  → rewritten: The band and its fade: all the band touches.

## ColorDarken._change

- L280:
  ```
  # repeated: a channel that clips at white lifts less than a grey
  ```
  → rewritten: Repeated, as a channel that clips at white lifts less than a grey.
