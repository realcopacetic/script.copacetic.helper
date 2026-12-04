# Comments removed or rewritten: `resources/lib/service/lyrics.py`

Copied verbatim by cleanup batch H4; line numbers are main at eff1e56. Deleted in F1.


## (module)

- L29:
  ```
  # The playing line's box (skin lyrics.xml txt_lyrics_current): two title_identity lines
  # at 660; a line that needs more is drawn a size down
  ```
  → rewritten: Matches lyrics.xml txt_lyrics_current: two title_identity lines at 660, else a size down.
- L32:
  ```
  # the visualisation's follow list, the music OSD's browse
  ```
  → rewritten: The visualisation's follow list and the music OSD's browse list.
- L33:
  ```
  # Seconds: a playhead stalled just before a line (buffering) polls up to 20 times a
  # second until it moves, not faster
  ```
  → rewritten: A playhead stalled just before a line (buffering) is polled at most 20 times a second.
- L37:
  ```
  # Seconds between passes while the visualisation shows. Kodi runs the service's
  # callbacks inside the poller's wait without ending it (Monitor::waitForAbort), so a
  # list reloaded or shown again (a new song, the OSD reopening) is put right this soon
  ```
  → rewritten: Callbacks run inside waitForAbort without ending it, so a reloaded list is fixed soon.
- L41:
  ```
  # Seconds a posted Control.Move has to land (Kodi runs it on the GUI thread) before
  # the list is read as missed and moved again
  ```
  → rewritten: Seconds a posted Control.Move has to land on the GUI thread before moving again.
- L44:
  ```
  # Written in this order: the lines before the revision that refetches them, the
  # state, which shows them, last
  ```
  → rewritten: Order matters: the lines, then the revision that refetches them, then the state.
- L57:
  ```
  # The last song's source and instrumental mark go with its state while this one is
  # looked up
  ```
  → rewritten: The last song's source and instrumental mark stay with its state during the lookup.
- L64:
  ```
  # seconds between passes while LRCLIB is asked: its answer shows soon
  ```
  → rewritten: Seconds between passes while LRCLIB is asked, as its answer shows soon.
- L65:
  ```
  # (artist, title, album, seconds)
  ```
  → rewritten: Fields: artist, title, album, seconds.
- L66:
  ```
  # (source, synced, plain, instrumental)
  ```
  → rewritten: Fields: source, synced, plain, instrumental.
- L69:
  ```
  # A library song's LRCLIB key fields (library_song), what MusicPlayer.Artist, Title,
  # Album and Duration read playing it; then its details for library()
  ```
  → rewritten: A library song's LRCLIB key: what MusicPlayer.Artist, Title, Album and Duration read.
- L73:
  ```
  # LRCLIB lookups in flight, by song
  ```
  → rewritten: LRCLIB lookups in flight, by song.
- L223:
  ```
  # Served calls' LRCLIB lookups for library songs, one at a time; the answer serves
  # their lists again
  ```
  → rewritten: Served calls' LRCLIB lookups for library songs, one at a time; answers re-serve lists.

## song

- L105:
  ```
  # Kodi's m:ss or h:mm:ss
  ```
  → rewritten: Kodi's clock reads m:ss or h:mm:ss.

## _sidecar

- L126:
  ```
  # an older file: Windows-1252, as most Western ones
  ```
  → rewritten: An older file: Windows-1252, as most Western ones are.

## find

- L156:
  ```
  # a .lrc of only tags holds none
  ```
  → rewritten: A .lrc holding only tags has no text.

## library

- L270:
  ```
  # a file's bytes: a tag that breaks the reader reads as none
  ```
  → rewritten: A tag that breaks the reader counts as no lyrics.
- L276:
  ```
  # kept until the next open: no swap
  ```
  → rewritten: The stale answer stays until the next open, so nothing swaps on screen.
- L279:
  ```
  # the pending row's landing dip masks the answer
  ```
  → rewritten: The pending row's landing dip masks the answer.
- L281:
  ```
  # a failed refresh keeps the stale answer (cache.cached)
  ```
  → rewritten: A failed refresh keeps the stale answer (cache.cached).

## Fetch.__init__

- L303:
  ```
  # Kodi is exiting: no thread for it to wait on; found stays None
  ```
  → rewritten: Kodi is exiting, so there's no thread to wait on; found stays None.

## lookup

- L397:
  ```
  # the next song's prefetch may still be out: it serves
  ```
  → rewritten: The next song's prefetch may still be out; it serves.
- L399:
  ```
  # after: the playing song's own request is never asked twice
  ```
  → rewritten: After, so the playing song's own request is never asked twice.

## Lyrics.__init__

- L419:
  ```
  # the line published
  ```
  → rewritten: The line last published.
- L420:
  ```
  # (list, item it moves to, monotonic deadline) of the last move
  ```
  → rewritten: The last move: (list, item it moves to, monotonic deadline).

## Lyrics.tick

- L437:
  ```
  # The prefetch this start took over failed: ask for it now, as a
  # start does, so a failure is cached and waited out
  ```
  → rewritten: The prefetch this start took over failed: ask now, so the failure is cached.
- L451:
  ```
  # read once: each condition waits on the GUI
  ```
  → rewritten: Read once, as each condition waits on the GUI.

## Lyrics._step

- L472:
  ```
  # Read in the topmost modal dialog: none under another one, as Control.Move
  ```
  → rewritten: Like Control.Move, these read the topmost dialog, so under another they read none.
- L484:
  ```
  # the last move is still queued: another now would add to it
  ```
  → rewritten: The last move is still queued; another now would add to it.
- L486:
  ```
  # within a list still the last song's
  ```
  → rewritten: Clamped, as the list may still hold the last song's lines.
