# Comments removed or rewritten: `resources/lib/apis/theintrodb.py`

Copied verbatim by cleanup batch H2; line numbers are main at 8d42c42. Deleted in F1.


## (module)

- L12:
  ```
  # home property: epoch of the next free slot
  ```
  → removed
- L13:
  ```
  # Times rarely change: a long life covers rewatches and offline playback; an episode
  # with none yet gains them within days
  ```
  → rewritten: Segment times rarely change, while an episode with none yet gains them within days.
- L16:
  ```
  # tried in turn: a TMDb id reads TMDb's numbering
  ```
  → rewritten: Tried in turn; with a TMDb id, seasons follow TMDb's numbering.
- L18:
  ```
  # a null end runs to the media's end
  ```
  → rewritten: A null end on these runs to the media's end.

## segments

- L121:
  ```
  # confidence, and the answering release's length
  ```
  → rewritten: Adds each segment's confidence and the answering release's length.
- L130:
  ```
  # an answer, or a failure (the other ids would fail alike)
  ```
  → rewritten: An answer or a failure ends the loop: the other ids would fail alike.
