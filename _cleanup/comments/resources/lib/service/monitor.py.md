# Comments removed or rewritten: `resources/lib/service/monitor.py`

Copied verbatim by cleanup batch H4; line numbers are main at eff1e56. Deleted in F1.


## (module)

- L50:
  ```
  # Set while an opted-in skin is active; addon.xml's context items test it.
  ```
  → rewritten: Set while an opted-in skin is active; addon.xml's context items test it.
- L52:
  ```
  # Set with it while that skin names speed dial; addon.xml's Pin/Unpin test it instead.
  ```
  → rewritten: Set with it while the skin names speed dial; addon.xml's Pin/Unpin test it instead.
- L54:
  ```
  # Token _settle posts through Kodi's builtin queue to see when the queue has run.
  ```
  → rewritten: A token _settle posts through Kodi's builtin queue to see when the queue has run.
- L56:
  ```
  # Time for the skin to draw helper_reloading's dots before ReloadSkin freezes the frame.
  ```
  → rewritten: Time for the skin to draw helper_reloading's dots before ReloadSkin freezes the frame.
- L58:
  ```
  # A plugin progress bar's container, the id its page asks a skin to give it for the skip
  ```
  → rewritten: The id the helper's page asks a skin to give a plugin progress bar's container.
- L60:
  ```
  # Wait after a video update's burst: the listing it rebuilds rings in the landing's
  # second, so a re-serve this late reads the rebuilt item, past a ring dropped as repeat
  ```
  → rewritten: A video update's rebuilt listing rings in the same second, so re-serve this late.
- L63:
  ```
  # Edits to a queue: Kodi's list providers refresh on play, resume and stop, not on these
  # (nor on a shuffle, a Player.OnPropertyChanged; a move announces nothing).
  ```
  → rewritten: Kodi refreshes list providers on play, resume and stop, not on queue edits or shuffles.
- L66:
  ```
  # A scan's or clean's end: its library's genres may have come or gone (a clean deletes
  # unused ones, and a new one can take a deleted one's id)
  ```
  → rewritten: A scan's or clean's end can add or delete genres, and a new one may reuse a deleted id.

## Monitor.__init__

- L99:
  ```
  # wall-clock time of the next API cache prune
  ```
  → rewritten: Wall-clock time of the next API cache prune.
- L102:
  ```
  # served focus calls (serve.py)
  ```
  → removed
- L103:
  ```
  # a pending album bar re-serve
  ```
  → rewritten: A pending album bar re-serve.
- L104:
  ```
  # a pending bar and details re-serve
  ```
  → rewritten: A pending bar and details re-serve.
- L105:
  ```
  # songs closed since the last bump: id → start play count
  ```
  → rewritten: Songs closed since the last bump: id → play count at its start.
- L106:
  ```
  # clashes.features() after the last apply
  ```
  → rewritten: What clashes.features() returned after the last apply.
- L107:
  ```
  # A profile load restarts services and reloads the skin (LangInfo.cpp
  # SetLanguage): its lists start empty, so a number left set fetches each twice
  ```
  → rewritten: A profile load restarts services and reloads the skin: a number left set fetches twice.

## Monitor._run

- L128:
  ```
  # A dim screensaver leaves the visualisation's lyrics in view
  ```
  → rewritten: A dim screensaver leaves the visualisation's lyrics in view.
- L132:
  ```
  # A profile switch keeps Home's properties: release the active state too.
  ```
  → rewritten: A profile switch keeps Home's properties, so release the active state too.

## Monitor._follow

- L146:
  ```
  # keyed by special://skin, which follows the skin
  ```
  → rewritten: Cached by special://skin, which follows the skin.
- L155:
  ```
  # An update may add or drop speed dial.
  ```
  → rewritten: An update may add or drop speed dial.

## Monitor._activate

- L179:
  ```
  # a check killed mid-run would block the rest
  ```
  → rewritten: A check killed mid-run would block the rest.

## Monitor._check_clashes

- L190:
  ```
  # after: its own switches aren't news
  ```
  → rewritten: After applying, so its own switches don't count as news.
- L191:
  ```
  # the check handing answers over asked the rest
  ```
  → rewritten: The check handing answers over asked the rest.

## Monitor._check_outputs

- L221:
  ```
  # first, so a dev reset clears what it adopts
  ```
  → rewritten: First, so a dev reset clears what it adopts.
- L224:
  ```
  # One turned on outside a builder skin, or before this helper: only a
  # check that can use it claims it.
  ```
  → rewritten: Only a check that can use it claims one turned on elsewhere or before this helper.
- L246:
  ```
  # Fresh ids, or a resolver cache that is missing or stale: full
  # rebuild so every output bakes the same state generation.
  ```
  → rewritten: Fresh ids or a missing or stale resolver cache: full rebuild, one state for all.
- L255:
  ```
  # The skin loaded before this build; reload so it reads the new outputs.
  ```
  → rewritten: The skin loaded before this build; reload so it reads the new outputs.

## Monitor._reload

- L264:
  ```
  # No monitors: a start, a switch in or a helper restart, each left as it was.
  # Nor over a film. The dots need a frame drawn: ReloadSkin holds the last one.
  ```
  → rewritten: No cover without monitors (start, switch-in, restart) or over a film; dots need a frame.
- L284:
  ```
  # a dev rebuild may have changed a font in place
  ```
  → rewritten: A dev rebuild may have changed a font in place.
- L285:
  ```
  # the reloaded lists start empty
  ```
  → rewritten: The reloaded lists start empty.

## Monitor._settle

- L300:
  ```
  # a dropped Home property or a stuck dialog
  ```
  → rewritten: Backstop for a dropped Home property or a stuck dialog.
- L317:
  ```
  # the last token landed: none pending
  ```
  → rewritten: The last token landed, so none is pending.

## Monitor.onNotification

- L340:
  ```
  # the skin left meanwhile: asked again on return
  ```
  → rewritten: The skin left meanwhile; it is asked again on return.
- L345:
  ```
  # checked next pass: reads this frame are cached
  ```
  → rewritten: Checked next pass, as reads this frame are cached.
- L347:
  ```
  # in any skin: a public action
  ```
  → rewritten: In any skin, as it's a public action.
- L350:
  ```
  # the action's mark is down
  ```
  → rewritten: The action's mark is set.
- L351:
  ```
  # None once the skin has left
  ```
  → rewritten: None once the skin has left.
- L355:
  ```
  # Music updates don't reach 9010's video-tagged item (DirectoryProvider.cpp
  # Announce): re-serve an album's bar once per burst, as Kodi queues them
  ```
  → rewritten: Music updates don't reach 9010's video item (DirectoryProvider): re-serve per burst.
- L362:
  ```
  # a close's wait, for its write, bumps them too
  ```
  → rewritten: A close's wait for its write bumps them too.
- L368:
  ```
  # an announced item's, or AnnounceUpdate's
  ```
  → rewritten: An announced item's, or AnnounceUpdate's own.
- L369:
  ```
  # a rescrape's new id
  ```
  → rewritten: A rescrape may give a new id.
- L370:
  ```
  # A plugin list refetches itself; a served one is rebound only on an
  # arrival, and the rebuilt listing's ring repeats its visit (same second).
  # A library item's only: a file's saved state announces id -1
  ```
  → rewritten: Served lists rebind only on arrival; library items only (a file announces id -1).
- L379:
  ```
  # A one-item refresh's scrape ends no scan (VideoInfoScanner.cpp AddVideo):
  # its library's genre ids go now, as a scan's end drops them all
  ```
  → rewritten: A one-item refresh ends no scan (VideoInfoScanner AddVideo): drop its genre ids now.
- L386:
  ```
  # A scan's or clean's updates carry transaction, a watched toggle's too
  # (VideoDatabase.cpp SetPlayCount): catch them all up once it ends
  ```
  → rewritten: Scan, clean and watched-toggle updates carry transaction: catch up once it ends.
- L390:
  ```
  # Kodi refreshes a list after a scan only if it holds that library's items
  # (DirectoryProvider.cpp Announce): an empty one takes this in its path
  ```
  → rewritten: After a scan Kodi refreshes only lists holding that library's items (DirectoryProvider).
- L395:
  ```
  # genre_paths reads them afresh
  ```
  → rewritten: genre_paths reads them afresh.
- L400:
  ```
  # A clean deletes artists, and a new one can take an id: places go too.
  # A clean deletes songs a kept mix queues: mixes go then, not on a scan
  ```
  → rewritten: A clean deletes artists (ids reused) and songs kept mixes queue: mixes go only then.
- L411:
  ```
  # play_files is filling the queue: its play refetches the lists
  ```
  → rewritten: play_files is filling the queue; its play refetches the lists.

## Monitor._album_bump

- L455:
  ```
  # None once the skin has left
  ```
  → rewritten: None once the skin has left.
- L463:
  ```
  # a started Timer can't be cancelled
  ```
  → rewritten: Swapped, as a started Timer can't be cancelled.

## Monitor._video_bump

- L477:
  ```
  # None once the skin has left
  ```
  → rewritten: None once the skin has left.
- L478:
  ```
  # a bar follows metadata's fetch
  ```
  → rewritten: A bar follows metadata's fetch.

## Monitor.poller

- L506:
  ```
  # runs on through suspend
  ```
  → rewritten: Wall-clock, so it runs on through suspend.
- L509:
  ```
  # locked past its timeout
  ```
  → rewritten: Locked past its timeout.
- L523:
  ```
  # last: it times the wait
  ```
  → rewritten: Last, as it times the wait.
