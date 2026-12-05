# Comments removed or rewritten: `resources/lib/shared/helpers.py`

Copied verbatim by cleanup batch H7; line numbers are main at 81b3963. Deleted in F1.


## (module)

- L50:
  ```
  # Music genres are single names ("Drum & Bass"); " & " joins TMDb's video ones
  ```
  → rewritten: Music genres are whole names ("Drum & Bass"); in TMDb's video ones " & " joins two.
- L52:
  ```
  # Lossless audio by file extension; an .m4a (ALAC or AAC) by its bitrate, kbps
  ```
  → rewritten: Lossless audio by file extension; an .m4a (ALAC or AAC) by its bitrate in kbps.
- L57:
  ```
  # MusicBrainz's artist id
  ```
  → rewritten: MusicBrainz's artist id for Various Artists.
- L58:
  ```
  # a compilation's track artists named, the rest counted (+N)
  ```
  → rewritten: A compilation's track artists named before the rest are counted (+N).
- L59:
  ```
  # Each type's genre listing: its library's VideoLibrary.GetGenres type, "" for music's
  ```
  → rewritten: The VideoLibrary.GetGenres type of each type's genres; "" for the music library.
- L71:
  ```
  # Home properties a library's scan end moves (service), cleared before each ReloadSkin
  # and at the service's start: a reloaded skin's lists start empty, so a set one would
  # fetch each twice. Kodi's own reloads for a setting change leave them set
  ```
  → rewritten: Moved by the service at a scan's end; cleared before each ReloadSkin and at service start, so a reloaded skin's empty lists don't fetch each one twice.
- L78:
  ```
  # library_genres' cache keys: a scan's end drops them
  ```
  → rewritten: library_genres' cache key; the service drops it at a scan's end.
- L79:
  ```
  # Seconds they stay fresh: a scan on another device sharing the library announces
  # nothing here (a one-item video refresh drops its library's: service)
  ```
  → rewritten: Seconds: a scan on another device sharing the library sends no notice here.
- L86:
  ```
  # The identity lockup's logo (osd.xml blk_osd_identity) and its box, W x H; full-screen
  # info's logo (DialogFullScreenInfo.xml, same id) fits its own box by height instead
  ```
  → rewritten: osd.xml's blk_osd_identity logo and its W x H box; DialogFullScreenInfo.xml's logo (same id) fits its own box by height.
- L91:
  ```
  # The windows that mount it: id, and the logo side sized (player_clearlogo_<side>)
  ```
  → rewritten: Windows that mount it: id, and the logo side sized (player_clearlogo_<side>).

## reposition_control

- L137:
  ```
  # Probe first: a getControl miss logs an engine error even when caught.
  # Control.IsEnabled reads the same window and is false for a missing control.
  ```
  → rewritten: Probe first: a getControl miss logs an engine error even when caught, and Control.IsEnabled is false for a missing control.
- L145:
  ```
  # keep: the window holds the control's only native ref
  ```
  → rewritten: Kept bound: the window holds the control's only native reference.
- L148:
  ```
  # a named window not loaded, or a skin without the control
  ```
  → removed

## size_identity

- L176:
  ```
  # w= or h=
  ```
  → removed
- L178:
  ```
  # unsized: the label stays hidden rather than beside the wrong width
  ```
  → rewritten: Unsized, the label stays hidden rather than sit beside the wrong width.

## DataHandler.fetch_data

- L318:
  ```
  # dbid: whose metadata
  ```
  → removed
- L327:
  ```
  # its moods, as its genres
  ```
  → removed
- L338:
  ```
  # One pick per item and Kodi session, so a refire (closing info, back
  # from a rail) keeps the rails it fed. The genre is drawn first, so a
  # genre-only pick matches a full one's; genre_query is the whole pick.
  ```
  → rewritten: Seeded per item and Kodi session, so a refire keeps the rails it fed; drawing the genre first makes a genre-only pick match a full one's.
- L349:
  ```
  # whole, for credits queries
  ```
  → rewritten: Directors stay whole names, for the credits queries.

## DataHandler._most_played

- L432:
  ```
  # the top two, sorted and cut in the database
  ```
  → removed

## album_resume

- L707:
  ```
  # Songs marked played together share a last played: the latest track wins
  ```
  → rewritten: Songs marked played together share a last played, so the latest track wins.
- L714:
  ```
  # disc 0: untagged, the same disc
  ```
  → rewritten: Disc 0 is untagged, so it counts as the same disc.

## album_progress

- L746:
  ```
  # An error answer: no state, so both menu items show
  ```
  → rewritten: An error answer has no state, so both menu items show.
- L750:
  ```
  # Unplayed songs keep their last played (CMusicDatabase::UpdateSong), so the
  # play count gates it; JSON-RPC's date strings sort as times
  ```
  → rewritten: An unplayed song keeps its last played (CMusicDatabase::UpdateSong), so the play count gates it; JSON-RPC's date strings sort as times.

## (module)

- L765:
  ```
  # artists the artist page's Back steps through
  ```
  → rewritten: How many artists the artist page's Back steps through.
- L766:
  ```
  # art_artist's word to the service: take this step
  ```
  → rewritten: The word art_artist sends the service to take this step.

## step_artist

- L782:
  ```
  # a first artist, set this way, has none before it
  ```
  → rewritten: A first artist, set this way, has none before it.

## (module)

- L794:
  ```
  # This device's Stop rewatch marks (rewatch_stops), in the add-on's own storage
  ```
  → rewritten: Stop rewatch marks are this device's own, kept in the add-on's storage.
- L796:
  ```
  # the action's word to the service: serve the bar
  ```
  → rewritten: The word the action sends the service to serve the bar.

## region_date

- L830:
  ```
  # getRegion gives the format as strftime's, Kodi's D and M as %-d and %-m (%#d and
  # %#m on Windows): %d and %m read a day or month with or without its zero
  ```
  → rewritten: getRegion gives strftime's format with Kodi's D and M as %-d and %-m (%#d, %#m on Windows); %d and %m read a day or month with or without its zero.

## ShowItem

- L850:
  ```
  # an episode watched or part-watched
  ```
  → rewritten: Any episode watched or part-watched.
- L852:
  ```
  # a show's ListItem.LastPlayed; "" for a season, which has none
  ```
  → rewritten: A show's ListItem.LastPlayed; "" for a season, which has none.

## rewatch_pass

- L886:
  ```
  # The first episode alone is no pass: a start by mistake, or shown to a visitor
  ```
  → rewritten: The first episode alone is no pass: a start by mistake, or shown to a visitor.

## ProgressBarManager.calculate

- L943:
  ```
  # Kodi's "1920 x 1520"; empty for a file it can't read
  ```
  → rewritten: Kodi's label reads "1920 x 1520", or "" for a file it can't read.

## ProgressBarManager.update

- L1098:
  ```
  # Position/sizing
  ```
  → removed
- L1125:
  ```
  # opt-in: a pill on the bar, at any bar's width
  ```
  → removed

## TypewriterAnimation

- L1230:
  ```
  # control id → the token this process's last run took for it
  ```
  → rewritten: Control id to the token this process's last run took for it.
- L1231:
  ```
  # a claim and a stopped run's hand-back, one at a time
  ```
  → rewritten: A claim and a stopped run's hand-back take it one at a time.

## TypewriterAnimation.update

- L1326:
  ```
  # Ownership lease. Isolated typewriter instances share prop
  ```
  → rewritten: Separate typewriter instances share this Home property as the control's lease.

## TypewriterAnimation.update._retire

- L1335:
  ```
  # a claim can't land in between
  ```
  → rewritten: Held so a claim can't land between the check and the hand-back.

## TypewriterAnimation.update

- L1397:
  ```
  # Animate: add line_h per wrap, up to max_lines
  ```
  → removed
- L1450:
  ```
  # Step wait: paces the typing. The lockless reads below can land before
  # Kodi lays out sub, so _pages skips the check until the box holds it.
  ```
  → rewritten: The lockless reads below can land before Kodi lays out sub, so _pages skips the check until the box holds it.
- L1466:
  ```
  # The last character's check was skipped: give its layout up to four steps.
  # A dialog over the window answers the reads, so those wait for it to close,
  # at a slower pace: under a dialog each guard check waits for a frame.
  ```
  → rewritten: The last character's check was skipped: allow its layout four steps, slower under a dialog, which answers the reads and makes each guard wait a frame.
