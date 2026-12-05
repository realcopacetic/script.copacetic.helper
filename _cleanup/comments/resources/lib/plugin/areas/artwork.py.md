# Comments removed or rewritten: `resources/lib/plugin/areas/artwork.py`

Copied verbatim by cleanup batches; deleted in F1.


## R1 (re-cut)

Line numbers are main at ed1207e.

### ArtworkHandlers._artwork_held

- L127:
  ```
  # Kodi reads a non-numeric id as 0, the focused container,
  # which another window on top answers.
  ```
  → rewritten: Kodi reads a non-numeric id as 0, the focused container of the window on top.

### ArtworkHandlers._name_unstamped_hold

- L162:
  ```
  # The cursor's container must be in this window, else the
  # guard read another window's item.
  ```
  → rewritten: The cursor's container must be in this window, or the guard read elsewhere.
- L175:
  ```
  # Name first, so a URL read in between never pairs a new
  # count with the cursor's position.
  ```
  → rewritten: Name first, so no URL read in between pairs a new count with the old position.

### ArtworkHandlers._multiart_dict

- L194:
  ```
  # Cache only, so the seed never waits on the network;
  # the metadata serve fills the cache.
  ```
  → rewritten: The metadata serve fills the cache, so the seed never waits on the network.
- L204:
  ```
  # Read from the serve's own item; a skin icon or a
  # thumb:// pseudo-path is no drawable image.
  ```
  → rewritten: From the serve's own item: a skin icon or thumb:// pseudo-path can't be drawn.

### ArtworkHandlers.artwork

- L245:
  ```
  # Read before the image jobs: a seeded family's first
  # slide is the backdrop the blur uses.
  ```
  → rewritten: Before the image jobs: a seeded family's first slide is the blur's backdrop.
- L249:
  ```
  # A target reading as another item (not landed, or under
  # a modal) holds: no seed or clear.
  ```
  → rewritten: A target reading another item (not landed, under a modal) is left alone.
- L261:
  ```
  # A dialog that opened during the reads answered them:
  # stop, and the service re-reads later.
  ```
  → rewritten: A dialog opened during the reads answered them: stop; the service re-reads.
- L278:
  ```
  # An info dialog's rails share this window's ids, so
  # nothing is written under one.
  ```
  → rewritten: An info dialog's rails share this window's ids: nothing is written under one.
- L292:
  ```
  # A serve whose visit ended (A, B, then A again) leaves
  # the live visit's register alone.
  ```
  → rewritten: An ended visit's serve (A, B, then A again) leaves the live register alone.
- L310:
  ```
  # Skip under an info dialog, or once the cursor has moved on:
  # the properties belong to another item.
  ```
  → removed

### ArtworkHandlers._art_snapshot

- L339:
  ```
  # The window's own item or the playing song has no
  # position, and a modal would answer for it.
  ```
  → rewritten: The window's item and the playing song have no position; a modal would answer.
- L368:
  ```
  # Scope comes before seeding: the seeder must know if the
  # register's content is same-container.
  ```
  → rewritten: Scope before seeding: the seeder must know if the register is same-container.

### ArtworkHandlers._art_params

- L396:
  ```
  # Kodi ends a plugin URL's options at the first "|", so
  # each art URL is read whole by its label.
  ```
  → rewritten: A "|" ends a plugin URL's options, so each art URL is read by its label.

### ArtworkHandlers._fit_clearlogo

- L436:
  ```
  # A cancelled job still sizes, but only for its own item and
  # window while topmost (ids are shared).
  ```
  → removed

### ArtworkHandlers._served_art

- L477:
  ```
  # With no skin-side cursor write this run, a passed guard
  # proves currency; a writer mid-run wins.
  ```
  → rewritten: No cursor write yet this run: a passed guard proves currency; a writer wins.
