# Background Service

The helper runs a background service from the moment Kodi starts. It does work your
skin doesn't have to ask for: it builds the skin's generated XML files, watches the
player, plays and tidies up trailers, queues the next episode, tops up the music
queue, follows the playing song's lyrics, and runs a background slideshow. It talks to
your skin through window properties on the Home window and reads skin settings and
skin strings that your skin owns.

This page is the overview and the full list of everything the service sets and reads.
Each feature has its own page:

- [Trailers](trailers.md) — the trailer session that `action=play_trailer` starts.
- [Player properties](player.md) — window properties for the item that is playing,
  and its [lyrics](player.md#lyrics).
- [Play next](playnext.md) — queues the next episode of a TV show.
- [Games](games.md) — the playing game's emulator and system, and a blurred picture
  of the game for the game OSD.
- [Slideshow](slideshow.md) — a background slideshow of library fanart.
- [Served lists](serve.md) — fills the focused item's helper lists (details, artwork,
  progress bar, typewriter) when the skin rings, in place of a plugin call per list.

- [Rows](../plugins/plugin_helpers.md#where-a-plugin-calls-time-goes) — fills the
  helper's lists of library items for their plugin calls, over a socket only this
  device can reach.

The handlers it runs are the plugin paths' own ([artwork](../plugins/artwork.md),
[metadata](../plugins/metadata.md) and the rest): a list your skin keeps on
`<content>` is still a plugin call.

## Opting in

The service only works for a skin that opts in; in any other skin it does nothing
and the helper's context menu items stay hidden. A skin opts in by shipping the
builder folder structure: at least one of these folders inside
`extras/templates/` in the skin:

| Folder | Used for |
|---|---|
| `mappings/` | Builder mappings |
| `configs/` | Builder configs |
| `controls/` | Builder controls |
| `variables/` | Variables builder |
| `includes/` | Includes builder |
| `expressions/` | Expressions builder |

The folders can be empty. See the [builder docs](../builders/01-overview.md) for what
goes in them.

The service checks again whenever the active skin changes or is updated in place
(same folder, new version), so the user can switch to your skin (or away from it) at
any time without restarting Kodi.

## What runs when

### When the service starts

Kodi starts the service at its own start, at each profile load and after a helper
update. Its first step, before it has loaded its own code, is to show
[the last session's slide](slideshow.md#the-last-sessions-slide) and clear
`helper_started` and `helper_rows`. Before the service looks at the skin, it clears `scan_version_video` and
`scan_version_music` (see [On library scans](#on-library-scans)) and
`helper_profile_switching` (see [Other profiles](#other-profiles)), empties the images as a
Clear does the first time after the update that moved the lookup database beside them
([clear_cache](../script/actions.md#clear_cache)), sets `cache_version`
to the count of Clears the helper keeps (cleared if none), and takes up a sleep the
last service flagged and whether the display is off, setting `helper_asleep` from them
(see [Asleep](#asleep)). While the helper's `wikidata`
setting is on, it also carries on with the marked Pictures folders whose walk Kodi's
exit or an unanswered picture cut short (see
[`art_details_folder`](../script/actions.md#art_details_folder)). Folder walks and
[`art_artist`](../script/actions.md#art_artist)'s steps run in any skin: those actions
hand their work to the service.

### When a skin that opts in becomes active

This happens at start-up and each time the user switches to such a skin. After an
in-place update (same folder, new version, once Kodi has registered it) only step 1
runs again: the player monitor and slideshow keep running, so playback isn't
interrupted. First it starts listening for the helper's own plugin calls
(`helper_rows`), so rows fill while the check runs. Then, in order:

1. The build check runs on the skin's own runtime state and resolver cache
   ([one pair per skin](../builders/09-runtime-state.md#life-of-the-file); in
   Copacetic 2 it first takes over the pair older helpers shared, while it has no
   runtime state of its own):
   - **Dev mode off (default):** the service seeds the runtime state if needed. It
     rebuilds every output if the runtime state was just seeded, or the resolver
     cache is missing or was built for another skin, another version of the skin
     or helper, or template files since changed (a file's size or time), or the
     runtime state changed since that build (a settings window whose close never
     built, as Kodi was killed, or [`set_runtime_field`](../script/actions.md#set_runtime_field)),
     or an output on disk isn't the one its build wrote: Kodi profiles
     share the skin's folder, but each keeps its own runtime state and cache, so a
     switch to a profile whose choices differ rebuilds, unless its own copy of the
     files was put back first ([Other profiles](#other-profiles)). Otherwise it only builds
     outputs that are missing. A file is written
     only when its content changed; if one was, it then runs `ReloadSkin()`, so the
     skin loads the new files at once. The reload first waits until Kodi has run the
     commands already queued, and repeats that until no yes/no dialog showed
     meanwhile: a skin still loading, or a *Yes* to an install's switch prompt, would
     otherwise get the reload inside the next *Keep this skin?* dialog, which a reload
     answers no. It also waits while a settings window of the builder is open, up to
     its rebuild's end, since a reload closes every window, for ten minutes at most.
     Otherwise the wait gives up after a minute. If the user switched skin since the
     check began, the reload is dropped; if the skin started updating, it waits for
     the next check. For a skin update it first sets `helper_reloading` to `reload`
     (again just before the reload if a long wait let it lapse), so the skin can cover
     the reload, and clears it if the reload is dropped or postponed. Kodi 22 can crash
     if an infolabel or a boolean condition is read while it loads a skin, so through
     every reload the helper runs itself (this one and those its
     [actions](../script/actions.md) run), each part of the helper holds its reads
     until the skin has loaded (15 seconds at most) and for 2 seconds after. A plugin
     call or action that reads in that time answers that much later. On a start, a
     switch into the skin or a helper restart, it instead sets `helper_reloading` to
     `rebuild` as soon as the check knows it will build, before anything else (the
     first slide included), and moves it on to `reload` just before the reload, so
     the skin can keep its start-up splash up through the build and the reload; it
     clears it if the build fails, writes nothing, or the reload is dropped or
     postponed, or if a full-screen window is active at the reload (the reload then
     goes uncovered). A check with nothing to build doesn't set it. It doesn't set it
     while a full-screen window is active (`fullscreenvideo`, `fullscreengame`,
     `visualisation`, `slideshow`; a screensaver doesn't count), nor over a settings
     window's own rebuild: a skin that shows it should stay off those windows too. If
     nothing was written, the skin is not reloaded. The output files are generated, not for editing: a hand
     edit lasts until the next check or rebuild. Output files replaced or removed
     from outside while the skin is active, as reinstalling a zip of the same
     version does (its factory files, or none in a zip made by `git archive`), are
     checked too: see [Outputs changed from outside](#outputs-changed-from-outside).
   - **Dev mode on:** the service rebuilds every output, then runs `ReloadSkin()`,
     waiting, dropped or postponed as above, with the same `helper_reloading`.

   Dev mode (`dev_mode`) is a setting of the helper add-on, in its *Developers*
   category: one switch for every skin in the profile, so it applies to whichever
   skin is active. *Reset and rebuild*, beside it, asks, then runs `rebuild`
   with `reset=true` for the active skin; *Undo last reset* brings its settings back.

   Unless the device sleeps or the display is off, the first
   [slide](slideshow.md) shows once the check knows what it will build and before
   it builds, so the skin has a backdrop through the build; a slide that fails is
   logged and the check goes on, and so does the slide if the check fails.

   If the build raises an exception, the service logs the traceback at error level,
   shows a notification, doesn't reload, and carries on with the steps below on
   whatever XML is there. That may be none after a first install or a skin update,
   which leaves the skin degraded until a build succeeds. The next start tries again.
2. The service attaches the player monitor, which handles playback from now on (see
   [Player properties](player.md) and [Play next](playnext.md)). It sets the
   [speed dial](../plugins/speed_dial.md#window-properties) pinned-item properties and,
   if something is already playing, that file's player properties. It starts
   listening for the skin's [served list](serve.md) and
   [focus](../script/actions.md#through-the-service) rings, and serves the load ring
   left in `serve_load` (or `serve_load_dialog`) once it can hear them. It sets the
   other profiles' `other_profile.N.label` and `other_profile.N.thumb`, then blurs each
   profile's picture for a login screen, in the background (see
   [`bake_profiles`](../script/actions.md#bake_profiles)).
3. It sets `helper_active`, which shows the helper's
   [context menu items](../script/actions.md#items-the-helper-adds-to-the-context-menu),
   and, if the skin's templates or `16x9/` XML name `info=speed_dial`,
   `helper_speed_dial`, which shows Pin to speed dial and Unpin among them. A skin
   update checks for `info=speed_dial` again. Then it applies the answers about
   [add-ons that clash](#add-ons-that-clash) and, if one needs asking about,
   queues `action=check_clashes` behind any reload.
4. The poll loop starts, and with it the slideshow.

An error in one step of the poll loop is logged with its traceback, once for each kind
and place (50 at most), and the other steps still run. If a step above fails, the
service tries the steps after the check again a second later, then every 30 seconds;
a failed `check_clashes` alone doesn't stop the rest.

### When the active skin changes, or the service stops

Whenever the active skin changes (to any skin, even another that opts in, or one whose
`addon.xml` the helper can't read, which then stays inactive), the service releases
what it set. When the service stops (Kodi exits, the profile changes, the helper is
updated or disabled), it makes no GUI calls, as Kodi may hold the GUI lock while it
waits for scripts to stop (a log off from a key press does, which held it for 5 s);
the next start of the service releases the same things instead, before it does
anything else. A helper that is disabled has no next start, so until Kodi restarts
`helper_active` stays set: a skin can test `System.AddonIsEnabled(script.copacetic.helper)`
as well. Releasing clears `helper_rows`, `helper_active` and
`helper_speed_dial`, so the context menu items hide. It stops the trailer it started,
whether it is playing, paused or full screen (rewound first, so nothing is marked
watched), clears the trailer,
player, lyrics, speed dial and slideshow properties, stops serving lists, and detaches the player monitor. If the
new skin opts in, everything [starts again](#when-a-skin-that-opts-in-becomes-active)
for it; otherwise the add-ons the helper switched off for
[clashing](#add-ons-that-clash) are switched back on, and nothing else runs until a
skin that opts in is active.

When the user switches skin while the service runs, the service first waits, with the
helper's reads held as during its own reloads (see step 1 above): until the new skin has
loaded and drawn its first frames, then while Kodi's *Keep this skin?* dialog is open
(30 seconds at most), then, after a *Yes*, through the load of Home that follows. After
a *No*, Kodi goes back to the skin it had, and the service carries on as if nothing had
changed. This wait doesn't happen when Kodi starts.

### The poll loop

While the skin opts in and the screensaver is not active, the service runs a loop
once a second; while a song's synced [lyrics](player.md#lyrics) play, at each line's
time, and every 0.2 seconds while the visualisation shows or LRCLIB is being asked.
Each pass it:

1. checks the trailer session (see [Trailers](trailers.md));
2. clears `player_seek_offset` and `player_seek_chapter` once Kodi's seek display is over (see
   [Seek offset](player.md#seek-offset));
3. removes the episode [Play next](playnext.md) queued, if `playnext_enabled` was
   turned off during the episode;
4. publishes the playing video's skip segment in play or next (see
   [Skip segments](player.md#skip-segments)), adds the songs looked up for the
   [endless queue](player.md#endless-queue), and sets `player_game_blur` while the
   game OSD is open (each poll until a blur is made; none while the skin sets
   `game_blur_off`) and clears it when the OSD closes
   (see [Games](games.md#when-the-game-osd-opens));
5. moves the slideshow on if the interval has passed, except while the device sleeps
   or the display is off (see [Asleep](#asleep) and [Slideshow](slideshow.md)), or
   while [`load_profile`](../script/actions.md#load_profile) switches profile;
6. moves a held speed dial update from `speed_dial_held` to `speed_dial_version` once
   focus is no longer on a speed dial item (see
   [Speed dial](../plugins/speed_dial.md#plays-dont-reload-a-focused-list));
7. once a day, starting with the first pass, deletes saved TMDB, ListenBrainz,
   Deezer, TheIntroDB, LRCLIB and Wikidata answers in the add-on's `_lookup.db` that expired
   more than 30 days ago. If the database is busy, it tries again an hour later.
   Otherwise it tidies the Wikimedia Commons pictures the helper fetched for
   artist pages (`special://thumbnails/script.copacetic.helper/commons/`): it deletes
   those fetched more than 30 days ago, then the oldest until the folder holds 200 MB at
   most. A picture deleted is fetched again the next time it is shown;
8. when a feature an add-on clashes with is turned on or off, or one of those
   add-ons is switched on or off or updated, applies the answers again and, if one
   needs asking about, queues `action=check_clashes` (see
   [Add-ons that clash](#add-ons-that-clash));
9. publishes the playing song's current lyric line and moves the lyric list in view
   to it, or looks the song's lyrics up if the skin's `lyrics` setting was just
   turned on, or clears them if it was turned off (see [Lyrics](player.md#lyrics));
10. after a build check, once Kodi has been idle for 30 seconds with no video playing
    (asked every 10 seconds), builds in the background the
    [other profiles' copies](#other-profiles) of the output files that an update left
    out of date;
11. likewise once Kodi is idle, for a skin whose files name `story_paths=true`, reads
    which library films and shows share a place, subject, universe or award, and which
    artists an award, from Wikidata if the library has changed or a day has passed
    (`story_paths` in [metadata](../plugins/metadata.md)), so the first page to show
    them needn't wait.
    Asked once a minute, not while the device sleeps or the display is off. After a
    look, even a refused one, the next waits an hour, unless a film or TV show is
    added or removed or a library scan or clean ends.

When the screensaver starts, the loop pauses; when it stops, the loop resumes. While
paused, only the endless queue and lyrics carry on, while a song plays (a dim
screensaver leaves lyrics in view). Otherwise, while paused or while the skin doesn't opt in, the service checks
again every 2 seconds.

### Outputs changed from outside

On every pass, paused or not, while a skin that opts in is active, the service reads
the size and modified time of each builder output file. When they differ from what
the last check left, and two passes in a row agree (so a file still being written is
not read), it runs the build check as a skin update does (step 1 of
[When a skin that opts in becomes active](#when-a-skin-that-opts-in-becomes-active)):
it rebuilds and reloads, with `helper_reloading` set to `reload`. Files written by a
settings window's own rebuild are on record in the resolver cache, so they start no
check; a missing output file always does. Nothing is read while `helper_reloading` is
set, as a script's rebuild (`rebuild`, a settings window) records what it wrote only
when it ends, nor while `helper_profile_switching` is set (see
[Other profiles](#other-profiles)). A change found while the screensaver or Kodi's
login screen is active waits until both have gone, as
[`ready_profile`](../script/actions.md#ready_profile) changes the files on the login
screen.

### Other profiles

Kodi profiles share the skin's folder, so the builder output files are those of the
profile that built last. After each build the helper keeps a copy of the files in the
profile's own add-on data folder. [`load_profile`](../script/actions.md#load_profile)
and [`ready_profile`](../script/actions.md#ready_profile) put a profile's copy back
before Kodi loads it, so it starts without a rebuild. A copy is used only when it is
complete and was built by this skin, helper version and templates.

An update of the skin, the helper or the templates leaves the other profiles' copies
out of date. So after a build check, once Kodi has been idle for 30 seconds with no
video playing, the service builds a fresh copy for each profile that has used the skin
and whose copy is out of date, one at a time, in the background. A new build check,
leaving the skin, the service stopping or a video starting stops it; it tries again
the next time Kodi is idle.

For a skin's profile switcher, the service also sets `other_profile.N.label` and
`other_profile.N.thumb` (see the table below and
[`bake_profiles`](../script/actions.md#bake_profiles)).

### Asleep

Kodi's sleep (`System.OnSleep`, on the Shield when Android goes to sleep) starts no
screensaver: it stops the screensaver's timer, so the poll loop runs on, and the
library (a shared database, a network share) may be out of reach. From
`System.OnSleep` to `System.OnWake`, and while Kodi has turned the display off (*Put
display to sleep when idle*, which also starts no screensaver), only the slideshow
rests: it keeps the slide it shows and moves on at the first pass after. The rest of
the poll loop runs as usual. Each sleep, wake, display off and display on is logged at
info level (`System.OnSleep: slideshow rests`, `Display on: slideshow resumes`).

From `System.OnSleep` to `System.OnWake`, and while the display is off, the service
also sets `helper_asleep` on Home, in any skin, so a skin can hold its own timed work
(a widget autoscroll that starts trailers, say) while the device sleeps or the screen
is dark: `!String.IsEmpty(Window(home).Property(helper_asleep))`. It clears once the
device is awake and the display on, whichever comes last. Kodi's add-on updates can
run while the device sleeps or the display is off, and Kodi sends neither
`System.OnSleep` nor the display off again to the restarted service. So the service
also keeps a flag of its own on Home from `System.OnSleep` to `System.OnWake`, and a
service that starts takes the sleep from that flag and the display from
`System.DPMSActive`: asleep, it rests until `System.OnWake`, whenever the display
comes on; with only the display off, until the display comes on.

### The GUI's scale

Kodi gives skins no condition for its skin zoom or screen calibration. A skin whose
drawing depends on neither being used can test
`!String.IsEmpty(Window(home).Property(helper_gui_unscaled))`. The service looks again
within about a second of Kodi saving its settings or changing the screen's mode, so the
property follows with no restart. Kodi never saves the calibration of a window, so that
goes unseen.

### On music queue edits

While a skin that opts in is active, each addition, removal, clear or shuffle of the
music queue that the service handles sets `playlist_revision` to a new number (see
the table below). Kodi delivers these events late; those handled while the helper
refills the queue are skipped, and those handled after it still count.

Each song that starts from the queue, and each shuffle, also brings `queue_start` up to
date, for a list of a [stretch of a long queue](../plugins/library.md#queue).

### On song updates

While a skin that opts in is active, library song updates outside a library scan, and
each library song closing (stopped, ended, or giving way to the next), set
`progress_version` to a new number, once for a burst, unless the progress bar on top
then serves another item's bar (see the table below), and serves a
[served](serve.md) bar again itself. A skin puts the number in a plugin progress
bar's URL, so an album's bar is served again after one of its songs is heard, also on
a return from the OSD: Kodi's own refresh of a plugin container doesn't follow music
library updates when its item is video-tagged, as the progress bar's item is. Kodi
counts a heard song however it was queued (it finds the song by its path), but
announces it only for a library path (`musicdb://`), so the player monitor reports
the close of the songs the helper queues by file path (mixes, speed dial,
`play_items`).

With the same bump, if a closed song's play count is no longer what it was when the
song started, `played_version` gets a new number too. Kodi counts a play only past
`playcountminimumpercent` of the song (90 by default, `advancedsettings.xml`'s
`<audio>`), so a skipped song changes neither. A skin puts it in the path of a list
ordered by play count or last played (On repeat), which Kodi doesn't refetch after a
song the helper queued.

### On library scans

While a skin that opts in is active, the end of a video library scan
(`VideoLibrary.OnScanFinished`) sets `scan_version_video` to a new number, and the end
of a music library scan (`AudioLibrary.OnScanFinished`) sets `scan_version_music`.
Kodi refetches a list after a video scan only if its last fetch held video items, and
after a music scan only if it held music items (`CDirectoryProvider::Announce` checks
the item types it holds), so a list that was empty, such as *Recently added* on a new
install, stays empty until its path changes. A clean's end sets neither, as a clean
only removes items.

A skin puts its library's number in the path of a list only while that list is empty:
in the path of one with items, it would fetch the list a second time after Kodi's own
refresh. Only a path whose protocol reads `?` options can take it: `videodb://`,
`musicdb://` and `plugin://` (as `?scanned=…`, or `&scanned=…` after a query). Kodi
reads no options on `library://` or `special://` paths (`CURL::Parse`), so the number
would become part of the node or file name and the list would fail to load (the
content browser's `db_paths` saves a node that only groups, such as Genres, as its
`videodb://` or `musicdb://` list instead: [Controls](../builders/06-controls.md#onclick)). Both are
cleared just before each `ReloadSkin()` the helper runs, and when the service starts (a
profile load restarts services and reloads the skin): the reloaded lists start empty,
and a number left set would make each fetch twice. Kodi's other reloads (a change of
language, theme, colours or fonts) leave them set, so after a scan each list on that
reloaded skin fetches twice, once. A helper restart (an add-on update, say) forgets a
scan Home hasn't seen yet: if the scan ended while Home was closed or the list hidden
(a container reads its path only while shown, `CGUIBaseContainer::UpdateVisibility`),
the start clears the number before the list reads it, so an empty list that last
fetched with no number sees its old path and stays empty until the next scan.

In any skin, the end of a scan or clean of either library also makes the helper forget
some answers it keeps from the library, so the next list that needs them reads them
again:

- the genre ids behind [metadata](../plugins/metadata.md)'s `genre_N_path`, as a scan
  or clean can add or remove genres. A refresh of one video item ends no scan, so its
  library update (`VideoLibrary.OnUpdate` with `added`) does the same;
- the music genres' sizes [`random_genre`](../plugins/library.md#random_genre) picks from;
- after a music scan or clean, the library's most played artists, which
  [`popularity_label`](../plugins/library.md#popularity_label)'s places are counted
  from;
- after a music clean, the [daily mix cards](../plugins/library.md#daily_mixes)' kept
  mixes, as a clean can remove their songs. Each card draws its mix again.

### On video library updates

While a skin that opts in is active, a library video update outside a scan
(`VideoLibrary.OnUpdate` for an item with a database id and no `transaction`: a watched
toggle, a play's saved state), and the end of a video library scan or clean, serve
again the lists the window on top last served with the progress bar and metadata, one
second after the last of a burst. See [Served lists](serve.md#the-services-own-news).

### On playback events

The player monitor handles playback start, stop, end and error, seeks, chapter jumps
and speed changes while a skin that opts in is active, including while the screensaver pauses the poll loop.

## Add-ons that clash

Some add-ons do a job the helper's features do, and with both on, both show:

| Add-on | What it does twice | Feature (skin setting) |
|---|---|---|
| CU LRC Lyrics (`script.cu.lrclyrics`) | Opens its own lyrics window | [Lyrics](player.md#lyrics) (`lyrics`) |
| Up Next (`service.upnext`) | Shows its own next episode prompt; it also covers other add-ons' episodes, which Play next doesn't | [Play next](playnext.md) (`playnext_enabled`) |
| TheIntroDB (`plugin.video.tidb`) | Shows its own skip and next episode buttons, or skips on its own | [Skip segments](player.md#skip-segments) (`skip_segments`) or Play next |

The helper never switches one off without asking. Each time a skin that opts in
becomes active, the service applies the answers given (below) and, if an add-on needs
asking about, runs `action=check_clashes`, queued behind any reload of the skin. The
service alone switches add-ons and writes the answers, one change at a time: the
check (each answer as it is clicked) and *Ask again* hand theirs to it
(`JSONRPC.NotifyAll`, sent as the helper). For each add-on that is enabled while a
feature it clashes with is on:

- **Not asked about yet:** once Home has been on top for 2 seconds with no dialog over
  it or the screensaver, a yes/no names the add-on and the skin. *Switch off* switches
  it off (Kodi stops its service with it); *Keep both* leaves it. For Up Next,
  *Use Up Next instead* takes *Keep both*'s place: it turns Play next off and leaves
  Up Next on, recording no answer, so turning Play next on again asks again. It writes
  the skin's runtime state where a mapping mirrors `playnext_enabled` (see
  [`set_runtime_field`](../script/actions.md#set_runtime_field)), so the next start
  keeps it off, and else resets the skin setting. *Not now*, Back, or
  the question closing without a click (Kodi quitting, a skin reload) asks again the
  next time, as does an answer clicked after the skin is left. If the skin is left
  first, nothing is asked; if it is left during a question (a switch from outside,
  by JSON-RPC, too), or the helper restarts, no further question is asked. One check runs at a time: one started while another
  waits for Home or asks (*Ask again* pressed twice, a feature turned on) does
  nothing. The running one reads the add-ons again once Home settles; one that needs
  asking about after its questions open waits for the next check.
- ***Switch off* chosen:** it is switched off again without asking at each entry, after
  a skin that gave it back. One the user (or Kodi, for an add-on that needs it) switched
  back on while it was off for the skin is left on, and counts as *Keep both* from then.
  One found on at another version than when it was switched off is switched off again:
  Kodi switches a disabled add-on back on when it installs or updates it (an update by
  hand or a reinstall; automatic updates skip disabled add-ons). A reinstall of the
  same version can't be told apart and counts as *Keep both*.
- ***Keep both* chosen:** it is never asked about again.

A skin can ask the same question its own way, in a set-up [wizard](../script/actions.md#wizard)
say, and hand the answer to the service with
[`clash_answer`](../script/actions.md#clash_answer); the add-on is then not asked about.

The [poll loop](#the-poll-loop) checks once a minute, and applies the answers again when one of these features
is turned on or off, so a feature turned on mid-session asks once Home settles again,
and when one of these add-ons is switched on or off or updated, so one switched on by
hand is kept (and one an update switched on goes off again) within a minute. An add-on the helper switched off is switched
back on as soon as its features are all off, even while a check waits for Home, and
whenever a skin that doesn't opt in becomes active. Kodi exiting leaves it off for
the next start. A switch Kodi refuses (one it won't switch off) is logged and tried
again at the next check; an add-on uninstalled while switched off is forgotten. The
answers and what is switched off, with each one's version then, are kept in
`clashes.json` in the add-on's profile folder. *Ask again about add-ons that clash*
in the helper's settings (*Troubleshooting*) runs
[`reset_clashes`](../script/actions.md#reset_clashes): it switches them back on,
forgets every answer and asks again.

## Full contract

All window properties are on the Home window (`10000`). In XML, read them with
`Window(home).Property(name)`.

### Window properties the service sets

Whenever the active skin changes, and when the service starts (for what a stop left),
the service also clears
`helper_active`, `helper_rows`, `helper_speed_dial` and the trailer session, `player_*`, `lyrics_*`,
`speed_dial_*` and `slideshow_*` properties below; `trailer_return`, `info_hop` and
`trailer_played_item` are left, though a start also clears `info_hop`, as one left set
by a hop rung while the last service stopped would swallow every Back. If the new skin opts in, `helper_active`,
`helper_speed_dial` (if it uses speed dial), the pinned-item properties and, if
something is playing, the `player_*` properties are set again at once. The others come
back with the next play, speed dial change or slide.

| Property | Set when | Value | Cleared when | Page |
|---|---|---|---|---|
| `helper_active` | A skin that opts in becomes active | `true` | The active skin changes, or the service stops | [Opting in](#opting-in) |
| `helper_speed_dial` | As `helper_active`, when the skin's templates or `16x9/` XML name `info=speed_dial`; checked again on a skin update | `true` | As `helper_active`; a skin update that drops `info=speed_dial` | [Context menu items](../script/actions.md#items-the-helper-adds-to-the-context-menu) |
| `helper_gui_unscaled` | A skin that opts in becomes active, and each time Kodi saves its settings (on leaving a settings page or Screen calibration) or changes the screen's mode, if the GUI fills the screen exactly: no skin zoom, and no calibration of the screen's mode. Never on a Mac, iPhone or iPad, where Kodi keeps the GUI clear of a notch and no add-on can tell | `true` | A later look finds the GUI zoomed or calibrated; as `helper_active` | [The GUI's scale](#the-guis-scale) |
| `helper_reloading` | Just before the service reloads the skin after an in-place update; on a start, a switch into the skin or a helper restart, as soon as the check knows it will build (before the first slide), if it's empty. Never while `fullscreenvideo`, `fullscreengame`, `visualisation` or `slideshow` is active | `reload` after an update; `rebuild` through a start's build, then `reload` just before its reload | Your skin clears it once its window is ready after the reload; the service clears it if the reload is dropped or postponed, or a start's build fails or writes nothing | [Script actions](../script/actions.md#dynamic_settings_window) |
| `helper_building` | Each time the service checks its outputs: on a start, a switch into the skin, a helper restart, a skin update or outputs replaced from outside, from the start of the check (while it plans the build) until the reload after a build has been sent (or no build or reload follows), in any window | `true` | When the check, its build and its reload are done, or any of them fails; so every check clears one left set | [`when_settled`](../script/actions.md#when_settled) |
| `helper_rows` | A skin that opts in becomes active | The port and key the helper's own plugin calls ask at; not for skins | As `helper_active` | [Rows](../plugins/plugin_helpers.md#where-a-plugin-calls-time-goes) |
| `helper_started` | The service has looked at the active skin for the first time, or failed to start; until then the helper's own plugin calls wait for it. Not for skins | `true` | The service starts again | [Rows](../plugins/plugin_helpers.md#where-a-plugin-calls-time-goes) |
| `helper_asleep` | Kodi announces `System.OnSleep` or turns the display off, in any skin | `true` | Kodi announces `System.OnWake` with the display on, or turns the display on while awake | [Asleep](#asleep) |
| `helper_reload_quiet`, `helper_reload_loaded` | Just before each `ReloadSkin()` the helper runs, and when the user switches skin. Not for skins | A time until which the helper's reads wait; `true` once the skin has loaded | `helper_reload_loaded` as the next reload starts; `helper_reload_quiet` never, as it is out of date once its time has passed | [What runs when](#when-a-skin-that-opts-in-becomes-active) |
| `helper_settle` | Just before each `ReloadSkin()` the service runs, through `SetProperty` | A number that changes each time | Cleared once the last number has landed, just before the `ReloadSkin()`; left set if the wait gives up after a minute | [What runs when](#when-a-skin-that-opts-in-becomes-active) |
| `helper_profile_restored` | [`load_profile`](../script/actions.md#load_profile) or [`ready_profile`](../script/actions.md#ready_profile) puts back a profile's own output files, in a skin that opts in | That profile's name. When it names the active profile, that profile started with no rebuild, so a skin can lift a cover at once | Each time either starts to put back a profile's files (so it stays empty when that fails) | [Other profiles](#other-profiles) |
| `helper_profile_switching` | Set by [`load_profile`](../script/actions.md#load_profile) as it starts a switch, in any skin | `true` | When the service starts (in the new profile, or after a stop); by `load_profile` when the profile didn't change | [Other profiles](#other-profiles) |
| `other_profile.N.label`, `other_profile.N.thumb` | A skin that opts in becomes active; [`bake_profiles`](../script/actions.md#bake_profiles) | Each other profile's name and picture, N from 1 in Kodi's profile order, the loaded profile left out | Those past the last profile, when they are set again | [Other profiles](#other-profiles) |
| `helper_clashes_asking` | While [`check_clashes`](../script/actions.md#check_clashes) runs (waiting for Home, then asking), so a second check at the same time does nothing; a check that finds another's value there while it waits stops | A value unique to the running check | When it ends, if it still holds that check's value; also when a skin that opts in becomes active | [Add-ons that clash](#add-ons-that-clash) |
| `playlist_revision` | Songs are added to, removed from or cleared out of the music queue (`Playlist.OnAdd`, `OnRemove`, `OnClear` for playlist 0), or it is shuffled or unshuffled (`Player.OnPropertyChanged` `shuffled`, player 0), while a skin that opts in is active. A move announces nothing: bump it from the skin where songs are moved. Not while the helper itself refills the queue (`playlist_replacing`, set by its play actions until the songs are in): the play that follows refetches the lists, and a refill of over 100 songs sets it once they are in, for a list of a [stretch](../plugins/library.md#queue), which a play doesn't refetch | A number that changes each time: put it in a queue list's path (`playlistmusic://?revision=…`), as Kodi's list providers refresh on play, resume and stop, not when the queue changes | Never | [On music queue edits](#on-music-queue-edits) |
| `queue_start` | A song starts, or the music queue is shuffled or unshuffled, while a skin that opts in is active, and by [`queue_select`](../script/actions.md#queue_select), once the playing song is within 10 songs of an end of the 100 listed (or outside them) that isn't the queue's own end | The place in the music queue, from 0, of the first song of the stretch [`info=queue`](../plugins/library.md#queue) lists | Never | [`queue`](../plugins/library.md#queue) |
| `progress_version` | Half a second after the last of a burst of library song updates outside a scan (`AudioLibrary.OnUpdate`, type `song`, no `transaction`) or library song closes (a song's stop, end, or the next song's start: Kodi saves the play count only once the song has drained, so a close waits the crossfade plus 2 seconds, which an update meanwhile doesn't cut), unless, when it fires, the bar on top (the list the topmost window last [served](serve.md) its progress bar in, else container 9010 of the topmost dialog, else of the active window) serves a bar for something other than an album (its item has a `plugin://` path and no `ListItem.Property(album)`): a song heard, however it was queued, a Like, [`mark_album`](../script/actions.md#mark_album) | A number that changes each time | Never | [Progress bar: albums](../plugins/progressbar.md#albums) |
| `played_version` | When `progress_version` is due (whether or not it is set), if a library song closed since the last time has a play count other than the one Player.GetItem gave at its start: Kodi counted the play (past `playcountminimumpercent`, 90 by default) | A number that changes each time | Never | [On song updates](#on-song-updates) |
| `cache_version` | When the service starts, in any skin, and by [`clear_cache`](../script/actions.md#clear_cache) once it has deleted the images: the count of Clears, which the helper keeps in a file and puts in the names of the images it makes. Put it in a plugin path whose list shows the helper's images, so the path changes with each Clear and Kodi lists it again | A whole number, 1 or more | When the service starts, if its images have never been cleared | [Artwork: plugin path](../plugins/artwork.md#plugin-path) |
| `scan_version_video`, `scan_version_music` | A video or music library scan ends (`OnScanFinished`), while a skin that opts in is active: that library's | A number that changes each time | Just before each `ReloadSkin()` the helper runs, and when the service starts | [On library scans](#on-library-scans) |
| `trailer_state` | A trailer starts, goes stale, nears its end or is retired | `playing`, `orphaned`, `fullscreen` | Playback stops, ends or fails; a real video starts, or the user's own media starts during a request | [Trailers](trailers.md) |
| `trailer_file` | A requested trailer starts | The trailer's `Player.Filenameandpath` | As `trailer_state` | [Trailers](trailers.md) |
| `trailer_flight` | A request that waited behind an earlier trailer is handed to Kodi (`play_trailer` sets it too) | The trailer Kodi is resolving or opening | Its audio and video are up, its stream fails to open, other media starts during its resolve, or the poll after it is cancelled as hung | [Trailers](trailers.md) |
| `trailer_return` | A trailer requested with `fullscreen` starts and goes full screen | The `info_current` key at that moment | By the `trailer_return` action | [Trailers](trailers.md#full-screen) |
| `info_hop` | As `trailer_return`, when `info_current` is set and is not a season | `fullscreen` | The info dialog's `<onload>`, or the `trailer_return` action; when the service starts | [Trailers](trailers.md#full-screen) |
| `trailer_played_item` | Never set by the service | — | A trailer fails to play with no newer request waiting, or a request for the item it names never starts; `play_trailer` drops a request for the item it names because a modal dialog is up | [Trailers](trailers.md) |
| `player_set`, `player_set_path` | A library movie in a set starts | The set's name, and a `videodb://` URL of its other films | Playback stops, ends or fails and nothing else starts; the next file replaces it | [Player properties](player.md) |
| `player_next_path`, `player_season_path` | A library episode starts, not a special | `videodb://` URLs of the next 20 episodes and of the season's unwatched, less the playing file | As above | [Player properties](player.md) |
| `player_subtitle_kind` | A video starts; the `player_stream` and `player_stream_refresh` actions update it | `forced`, `full` or `impaired`; while off, `missing` (no preferred stream for the language an action was given) or empty | As above | [Player properties](player.md#subtitle-type) |
| `player_video_count` | A video starts | Number of video streams | As above | [Player properties](player.md) |
| `player_genre_query`, `player_genre`, `player_director` | A video with a genre or director starts | One genre (as named, and cleaned) and one director, picked once per video and session | As above | [Player properties](player.md#genre-and-director-picks) |
| `player_start` | A video starts | The playing file's path | As above, or the skin clears it | [Player properties](player.md) |
| `player_clearlogo`, `player_clearlogo_width`, `player_clearlogo_height` | A video with a clearlogo starts | The logo cropped, and its width and height in pixels | As above | [Player properties](player.md#identity-and-clean-names) |
| `player_identity_seekbar`, `player_identity_videoosd`, `player_identity_fullscreeninfo` | A video starts; `size_identity` for the OSD and full-screen info | The logo the window's logo control (the `id` its `size_identity` passed) is sized for | Never cleared; compare with `player_clearlogo` | [Player properties](player.md#identity-and-clean-names) |
| `player_clean_title`, `player_clean_year`, `player_clean_tvshowtitle`, `player_clean_episode` | A video outside the library starts whose title is its file name | Its clean name: title and year, or show, `1x07` and episode title | As above | [Player properties](player.md#identity-and-clean-names) |
| `player_skip_kind`, `player_skip_start`, `player_skip_end`, `player_skip_seek`, `player_credits` | A video plays with the skin's `skip_segments` on | The intro, recap or credits in play or next, and where credits run to the end | Each second; when the video stops | [Player properties](player.md#skip-segments) |
| `player_artist` | A song starts | Artist (all artists in one string) | As above | [Player properties](player.md) |
| `player_artist_1` … `player_artist_3` | A song starts | First, second and third artist | As above | [Player properties](player.md) |
| `player_artistid_1` … `player_artistid_3` | A library song starts | First, second and third artist's database id | As above | [Player properties](player.md) |
| `player_albumartist` | A song starts | Album artist | As above | [Player properties](player.md) |
| `player_album` | A song starts | Album title | As above | [Player properties](player.md) |
| `player_albumid` | A song starts | Album database id | As above | [Player properties](player.md) |
| `player_album_path` | A song starts | The album's songs, every disc in one list, `musicdb://songs/?albumid=<id>`; empty outside the library or when the music queue is exactly this album's songs | As above | [Player properties](player.md) |
| `player_disc` | A song starts | Disc number | As above | [Player properties](player.md) |
| `player_genres` | A song starts | The song's genres, joined with ` / ` | As above | [Player properties](player.md) |
| `player_songid` | A song starts | Song database id, for matching the others to `MusicPlayer.DBID` | As above | [Player properties](player.md) |
| `player_title`, `player_title_name`, `player_title_version` | A song starts | The title as `MusicPlayer.Title` read it, and that title split into its name and a version at its end (`Live`), or the whole title and an empty version | As above | [Player properties](player.md) |
| `player_emulator`, `player_system` | A game starts | The game add-on's emulator name, and the system your skin's emulators mapping gives it (empty if none) | As above | [Games](games.md) |
| `player_game_blur` | The game OSD opens, or the first poll after that with a picture it can read | The game's newest save picture, blurred; empty until there is one | The game OSD closes; as above; the next game's start | [Games](games.md#when-the-game-osd-opens) |
| `player_seek_offset` | A seek with a jump finishes | The jump, signed (`+10:00`, `-00:30`) | 4 seconds after the seek once `Player.HasPerformedSeek(4)` is false; a chapter jump or speed change; a new file starts; playback stops, ends or fails | [Player properties](player.md#seek-offset) |
| `player_seek_chapter` | A chapter jump finishes | The chapter it went to (`4`) | 4 seconds after the jump once `Player.HasPerformedSeek(4)` is false; any other seek or a speed change; a new file starts; playback stops, ends or fails | [Player properties](player.md#seek-offset) |
| `lyrics_state`, `lyrics_source`, `lyrics_revision`, `lyrics_plain`, `lyrics_instrumental` | A song starts with the skin's `lyrics` on, or it is turned on mid-song | `searching`, then what was found, where from, and a new revision for the `info=lyrics` path | The setting is turned off; a video starts; playback stops, ends or fails and nothing else starts; the next song's replace them | [Lyrics](player.md#lyrics) |
| `lyrics_index`, `lyrics_m2`, `lyrics_m1`, `lyrics_p1` … `lyrics_p5` | Synced lyrics play, at each line | The current line's index (`-1` before the first) and its neighbours' | As above | [Lyrics](player.md#lyrics) |
| `lyrics_lines`, `lyrics_long` | As `lyrics_state`, for synced lyrics | The lines as JSON, and the indexes of the long ones, read by the `info=lyrics` path; not for the skin | As above | [Lyrics](player.md#lyrics) |
| `speed_dial_version` | A song starts and the play changes what speed dial shows, or the poll loop releases `speed_dial_held` | A new number each time | Only when the active skin changes or the service stops | [Player properties](player.md#speed-dial) |
| `speed_dial_held` | As `speed_dial_version`, but focus is on a speed dial item | The next `speed_dial_version` | The poll loop moves it to `speed_dial_version` | [Speed dial](../plugins/speed_dial.md#window-properties) |
| `speed_dial_album1` … `speed_dial_album7`, `speed_dial_artist1` … `speed_dial_artist7`, `speed_dial_song1` … `speed_dial_song7`, `speed_dial_playlist` | The skin becomes active | Pinned ids by type and number of digits, or pinned playlist paths, joined with `\|` | Set again on every pin, unpin or move; empty when nothing matches | [Speed dial](../plugins/speed_dial.md#window-properties) |
| `slideshow_fanart` | Each slide | Path to the original fanart; a typed wrapper (`image://music@…/`, `image://video_…@…/`) stays wrapped | Only when the active skin changes or the service stops (replaced by the next slide) | [Slideshow](slideshow.md) |
| `slideshow_blur` | Each slide | Path to the blurred fanart | Only when the active skin changes or the service stops (replaced by the next slide) | [Slideshow](slideshow.md) |
| `slideshow_darken` | Each slide | Darken percentage, `0`–`100` | The slide has no darken value | [Slideshow](slideshow.md) |
| `slideshow_clearlogo` | Each slide | Path to the cropped clearlogo | The slide has no clearlogo | [Slideshow](slideshow.md) |
| `slideshow_title` | Each slide | Item label | The slide has no title | [Slideshow](slideshow.md) |
| `slideshow_clearlogo_a`, `slideshow_clearlogo_b`, `slideshow_title_a`, `slideshow_title_b` | Each slide, one slot at a time | As `slideshow_clearlogo` and `slideshow_title` | As those | [Slideshow](slideshow.md) |
| `slideshow_slot` | Each slide | `a` or `b`, the slot just written | Only when the active skin changes or the service stops | [Slideshow](slideshow.md) |
| `slideshow_empty` | A fetch finds nothing to show | `true` | The next slide; the active skin changes or the service stops | [Slideshow](slideshow.md) |

The service also clears the trailer request properties that `action=play_trailer`
sets (`trailer_request`, `trailer_item`, `trailer_source`, `trailer_source_ar`,
`trailer_focus_ids`, `trailer_window`, `trailer_fullscreen`, `trailer_viewport`)
when a trailer session ends. It clears `trailer_fullscreen` as the trailer goes full screen, too.
It also clears `player_skip_dismissed`, a property your skin may set when the user
dismisses a skip button, as described under [Skip segments](player.md#skip-segments).

### What the service reads from the skin

| Name | Kind | Read when | Page |
|---|---|---|---|
| `extras/templates/<folder>/` | Skin folder | Start-up and skin change | This page |
| `addon.xml` (`id`) and `System.AddonVersion(<id>)` | Skin file and infolabel | Every pass of the service loop, to notice a skin change or an in-place update | [Opting in](#opting-in) |
| `trailer_state` | Window property | On playback start, stop, end and error, and each poll | [Trailers](trailers.md) |
| `trailer_request` | Window property | When the flight's trailer starts, and each poll | [Trailers](trailers.md) |
| `trailer_item` | Window property | When checking if a trailer is stale | [Trailers](trailers.md) |
| `trailer_source` | Window property | Staleness check and trailer zoom | [Trailers](trailers.md) |
| `trailer_focus_ids` | Window property | When checking if a trailer is stale | [Trailers](trailers.md) |
| `trailer_viewport` | Window property | When a trailer starts | [Trailers](trailers.md) |
| `trailer_fullscreen` | Window property | When a trailer starts | [Trailers](trailers.md#full-screen) |
| `info_current` | Window property | When a trailer goes full screen | [Trailers](trailers.md#full-screen) |
| `trailer_flight`, `trailer_pending_since` | Window property | On playback start, and each poll | [Trailers](trailers.md) |
| `trailer_file` | Window property | Each poll | [Trailers](trailers.md) |
| `playnext_enabled` | Skin setting (bool) | When a library episode starts, and each poll while the episode it queued is due; when the skin becomes active ([add-ons that clash](#add-ons-that-clash)) | [Play next](playnext.md) |
| `skip_segments` | Skin setting (bool) | When a video starts; when the skin becomes active ([add-ons that clash](#add-ons-that-clash)) | [Player properties](player.md#skip-segments) |
| `endless_queue` | Skin setting (bool) | When a library song starts | [Player properties](player.md#endless-queue) |
| `lyrics` | Skin setting (bool) | When a song starts, and each poll while one plays; when the skin becomes active ([add-ons that clash](#add-ons-that-clash)) | [Lyrics](player.md#lyrics) |
| `extras/templates/mappings/mappings_emulators.json` | Skin file | When a game starts | [Games](games.md#the-emulators-mapping) |
| `Window.IsActive(gameosd)` | Boolean condition | Each poll while a game plays | [Games](games.md#when-the-game-osd-opens) |
| `game_blur_off` | Window property | When the game OSD opens | [Games](games.md#when-the-game-osd-opens) |
| `title_identity` | Font in `Font.xml` (the fontset the user has picked, else the first) | When a song's synced lyrics are found, to mark the long lines | [Lyrics](player.md#lyrics) |
| `lyrics_list` | Window property, on `visualisation` and `musicosd` | At each lyric line, in the visualisation and the music OSD | [Lyrics](player.md#lyrics) |
| The lists `lyrics_list` names | Container (`NumItems`, `CurrentItem`, focus) | At each lyric line, in the visualisation and the music OSD | [Lyrics](player.md#lyrics) |
| `queue_list` | Window property, on `musicosd` | When a song start or a shuffle moves the queue's stretch | [`queue`](../plugins/library.md#queue) |
| The list `queue_list` names | Container (`IsUpdating`, its first and focused items' `playlistposition`, focus) | Then too, for up to 10 seconds in the music OSD | [`queue`](../plugins/library.md#queue) |
| `slideshow_source`, `slideshow2_source` | Skin string | Each poll | [Slideshow](slideshow.md) |
| `slideshow_path`, `slideshow2_path` | Skin string | Each poll | [Slideshow](slideshow.md) |
| `slideshow_max_age` | Skin string | Each poll | [Slideshow](slideshow.md#age-limit) |
| `slideshow_unrated` | Skin setting (bool) | Each poll, when `slideshow_max_age` is a number | [Slideshow](slideshow.md#age-limit) |
| `slideshow2` | Skin setting (bool) | Each poll | [Slideshow](slideshow.md) |
| `slideshow_start`, `slideshow2_start` | Skin string | Each poll, when `slideshow2` is on | [Slideshow](slideshow.md) |
| `slideshow_interval` | Skin string | After each slide | [Slideshow](slideshow.md) |
| `slideshow_artwork_params` | Window property | Before each slide | [Slideshow](slideshow.md) |
| `slideshow_covered` | Window property | When a slide is due | [Slideshow](slideshow.md#when-it-runs) |
| `slideshow_hold` | Window property | Each poll | [Slideshow](slideshow.md#when-it-runs) |
| `helper_profile_switching` | Window property | Each poll (slideshow), before each slide is published, and before the output files are read | [Other profiles](#other-profiles) |
| `Window.IsActive(loginscreen)` | Boolean condition | When the output files have changed, before they are checked | [Outputs changed from outside](#outputs-changed-from-outside) |
| `serve_load`, `serve_load_dialog` | Window property | When the service starts listening for rings | [Served lists](serve.md#the-service-starting) |
| `serve?…` rings | `NotifyAll` message | When the skin sends one; the lists and probes it names are read then | [Served lists](serve.md) |
| `focus?…` rings | `NotifyAll` message | When the skin sends one, in turn; the controls it names are read then | [`focus`](../script/actions.md#through-the-service) |
| `container_reset?…` and the other action rings | `NotifyAll` message | When the skin sends one, in turn with the focus rings (the long ones on threads of their own) | [Through the service](../script/actions.md#through-the-service) |

The service expects no control ids of its own but a plugin progress bar's container
(`9010`, read for `progress_version`). The trailer feature uses the control ids your
skin passes in `focus_ids`, served lists the ids your skin passes in each ring, and
lyrics the lists each window names in its `lyrics_list` property
([Lyrics](player.md#lyrics)). The music OSD's `queue_list` names its list of the queue
([`queue`](../plugins/library.md#queue)).
