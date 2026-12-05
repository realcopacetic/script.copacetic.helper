# Comments removed or rewritten: `resources/lib/plugin/areas/base.py`

Copied verbatim by cleanup batches; deleted in F1.


## R1 (re-cut)

Line numbers are main at ed1207e.

### (module)

- L52:
  ```
  # The slideshow is a modal dialog; a run guarded by
  # SLIDESHOW_PICTURE carries on under it.
  ```
  → rewritten: The slideshow is a modal dialog; a run guarded by SLIDESHOW_PICTURE goes on under it.

### _FocusGuard.alive

- L137:
  ```
  # The visualisation takes no focus, so its window and the
  # song decide; a stop clears the song.
  ```
  → rewritten: The visualisation takes no focus: window and song decide; a stop clears it.
- L160:
  ```
  # A modal dialog on top answers the reads below, and an info
  # dialog shares the window's rail ids.
  ```
  → rewritten: A modal on top answers the reads below; info dialogs share the rail ids.

### BaseHandlers.__init__

- L242:
  ```
  # A bare ListItem prefix reads the window's own item; a
  # Container one reads the focused list.
  ```
  → rewritten: A bare ListItem reads the window's own item; Container's the focused list.

### BaseHandlers._guard

- L295:
  ```
  # A "|" ends a plugin URL's options, so the live
  # identity is cut there to match the URL's.
  ```
  → rewritten: A "|" ends a plugin URL's options, so the live identity is cut there too.
- L300:
  ```
  # With no guard in the URL (a "|" in an earlier param can
  # cut it off), use the live identity.
  ```
  → rewritten: With no guard in the URL (an earlier "|" cuts it), use the live identity.

### BaseHandlers._info_window

- L339:
  ```
  # Never another window, whose same-id controls a late
  # serve would read; 9999 fails the guards.
  ```
  → rewritten: Never another window: a late serve would read its same-id controls.

### BaseHandlers._info_on_top

- L352:
  ```
  # Kodi's Information shows the busy dialog and swaps the
  # item; a trailer resolve swaps nothing.
  ```
  → rewritten: Information swaps the item behind the busy dialog; a trailer doesn't.
- L365:
  ```
  # The item may have swapped behind the busy dialog, which
  # a guard cut by "|" can't see: stop.
  ```
  → rewritten: The item may have swapped behind the busy dialog, unseen by a "|"-cut guard.
