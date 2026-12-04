# Comments removed or rewritten: `resources/lib/service/segments.py`

Copied verbatim by cleanup batch H4; line numbers are main at eff1e56. Deleted in F1.


## (module)

- L16:
  ```
  # seconds a TheIntroDB time may sit from a chapter mark and take it
  ```
  → rewritten: Seconds a TheIntroDB time may sit from a chapter mark and still snap to it.
- L17:
  ```
  # a release within 2 % of the file's length is the same cut
  ```
  → rewritten: A release within 2 % of the file's length is the same cut.
- L18:
  ```
  # a film's file up to 5 % longer is too: a tail after the credits
  ```
  → rewritten: A film's file up to 5 % longer is too: a tail after the credits.
- L19:
  ```
  # the tick pattern's windows; shorter: no pattern
  ```
  → rewritten: The chapter-tick pattern's windows; a shorter file has no pattern.
- L20:
  ```
  # seconds between the pattern's two early marks
  ```
  → rewritten: Seconds between the pattern's two early marks.
- L21:
  ```
  # chapter names (case folded) that name a segment; "prologue" is a cold open
  ```
  → rewritten: Chapter names (case-folded) that mark a segment; "prologue" is a cold open.

## Segments.__init__

- L98:
  ```
  # chapter starts by number, read once Kodi has them
  ```
  → rewritten: Chapter starts by number, read once Kodi has them.
- L99:
  ```
  # (start, end, kind)
  ```
  → rewritten: Each span is (start, end, kind).
- L100:
  ```
  # where credits run to the end: Play next opens there
  ```
  → rewritten: Where credits run to the end; Play next opens there.
- L103:
  ```
  # the start of the span the playhead is in
  ```
  → rewritten: The start of the span the playhead is in.
- L104:
  ```
  # the playhead at the last publish
  ```
  → rewritten: The playhead at the last publish.

## Segments.tick

- L113:
  ```
  # a second in: Kodi has the chapters by now
  ```
  → rewritten: A second in, Kodi has the chapters by now.

## Segments._add

- L146:
  ```
  # credits ending where it starts join it
  ```
  → rewritten: Credits ending where this span starts join it.

## Segments._named

- L216:
  ```
  # Keep an earlier start of the same kind: a dismissal names that start
  ```
  → rewritten: Keep an earlier start of the same kind, as a dismissal names that start.

## Segments._publish

- L231:
  ```
  # A dismissal ends on leaving its span (played or skipped past, a seek before
  # it) and on any seek back, within it too (to 0 in an intro at 0); 1 s spare
  ```
  → rewritten: A dismissal ends on leaving its span or on any seek back, even within it.
