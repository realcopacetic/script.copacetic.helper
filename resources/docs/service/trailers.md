# Trailers

Plays a trailer for the focused item inside your skin, and cleans up after it. Your
skin starts the trailer with `action=play_trailer`. The service then watches the
trailer: it zooms the picture to fit your video window, pauses the trailer if the user
moves on, and stops it once the user has settled somewhere else.

All properties on this page are on the Home window (`10000`).

## How it works

A trailer session moves through these states, stored in
`Window(home).Property(trailer_state)`:

| State | Set by | Meaning |
|---|---|---|
| *(empty)* | Service | No trailer session. |
| `pending` | `action=play_trailer` | A trailer was requested and has not started yet. |
| `cancelled` | Your skin | The user left the window while the request was `pending`. The service parks or stops the trailer as it starts. |
| `playing` | Service | The requested trailer is playing and still belongs to the focused item. |
| `interrupted` | Your skin or service | The user moved away. Your skin sets this, or the service does when an unwanted trailer lands on Home, Videos or info; the service pauses it and later stops it. |
| `orphaned` | Service | The trailer no longer belongs to the focused item. It is paused and waiting to be stopped. |
| `fullscreen` | `action=trailer_fullscreen`, or the service when a request made with `fullscreen=true` starts | The trailer left its window for full screen and keeps playing. The service only stops it near its end. |

1. Your skin runs `action=play_trailer`. The action sets `trailer_state` to `pending`
   and stores the request properties below. A YouTube trailer is
   [looked up in the background](#youtube-lookups) first, where that works; the rest
   of this step is for its start once found, and for every other trailer.
   A paused trailer still in the player is
   stopped first: Kodi unpauses it just before opening the next, so a sliver of its
   sound would be heard. Then the action hands the trailer to Kodi, unless
   an earlier trailer is still resolving: Kodi resolves a plugin path on its main
   thread, inside the busy dialog's wait, and a second `PlayMedia` would run inside
   that wait. The trailer Kodi is resolving is `trailer_flight`; a newer request waits
   until it lands, and only one ever flies. Handing one over also clears the YouTube
   add-on's `plugin.video.youtube-busy` flag: before Kodi 22 the add-on sets it at
   each resolve and clears it only when playback starts, so a resolve cancelled as hung
   leaves it set, and the add-on then ends every later call early.
2. When playback starts, the service checks whether it is the flight
   (`Player.Filenameandpath` equals `trailer_flight`). If it is, `trailer_file` is set
   at once; `trailer_flight` stays until its audio and video are up, so a request made
   while its stream opens still waits. If the stream fails to open, the flight ends
   there: a request that waited behind it is handed to Kodi while still wanted, else
   the request is retired. Anything else is media the user started inside the flight's
   wait: when it finishes, Kodi would play the trailer in its
   place, so the service sends `Action(Back,busydialog)` to drop the resolve. This is
   the one cancel left, and it stalls Kodi until the add-on's script stops (up to 5
   seconds). A video started that way inherits the request's windowed start, so it is
   taken full screen. It then plays as normal, sets the
   [player properties](player.md), and the session is cleared. Kodi also keeps that
   windowed start after a flight that never played (its stream failed to open, or it
   was cancelled as hung, below), so the next video that isn't a trailer the skin
   requested is taken full screen too. A game is left alone: it opens full screen in
   its own window.
   When the flight's audio and video are up, `trailer_flight` is cleared and the
   service decides what to do with it:
   - `trailer_state` isn't `pending` (focus left its rail, the window was left, or the
     request was retired): with Home, Videos or an info dialog on top it is paused and
     becomes `interrupted`, as a stop just after a start holds Kodi's GUI thread ~0.4 s;
     elsewhere it is stopped.
   - Not wanted any more (see [Stale trailers](#stale-trailers)): the trailer is paused
     and `trailer_state` becomes `orphaned`.
   - A newer request is waiting (`trailer_request` is another trailer): this one is
     paused, then stopped as the waiting one flies.
   - Still wanted and `trailer_fullscreen` on (`true`, `1`, `yes` or `on`): the trailer
     goes full screen (see [Full screen](#full-screen)).
   - Still wanted otherwise: the zoom is applied, then `trailer_state` becomes
     `playing`, so a skin that shows the video on `playing` never shows it unzoomed.
3. Once a second, the poll loop checks the session:
   - No trailer is flying and the request is `cancelled`, or `pending` for 10 seconds:
     its lookup is unwanted, late or failed, so the request is retired as below.
   - The flight is 10 seconds old and hasn't started, and it is the request's own
     trailer, still `pending` or `cancelled`: the request is retired, so a trailer
     slower than 10 seconds doesn't play (a YouTube resolve on a Shield can take 5). The resolve is left to finish and is parked
     or stopped when it lands. If an older paused trailer is still playing, it goes back to
     `orphaned`; otherwise the session is cleared.
   - The flight is 15 seconds old and hasn't started: the resolve is taken to be hung
     and cancelled (`Action(Back,busydialog)`, the same stall as above). On the next
     poll, never in the same one, a request that waited behind it is handed to Kodi if
     its item still has focus, else it is retired.
   - Requesting the flight's own trailer again restarts its clock, for both ages.
   - `cancelled`, and the trailer has started and is playing (your skin's cancel came
     just as it started, after the service had read `pending`): the trailer is paused
     and becomes `interrupted`.
   - `playing` and stale: your skin gets 0.2 seconds to pause it itself and set
     `interrupted`. If `trailer_state` is still `playing` after that, the trailer is
     paused and becomes `orphaned`.
   - `playing` and within 2 seconds of its end: the trailer is paused and becomes
     `orphaned`.
   - `fullscreen` and within 2 seconds of its end: the trailer is paused, rewound
     and stopped.
   - `interrupted` or `orphaned`, and the trailer is still the video that is
     playing: if it is not paused, the service pauses it. If it is past its first
     second and Kodi can seek in it, the service rewinds it to the start. Once it
     has been hidden, and the user idle (`System.IdleTime(7)`), for 7 seconds, the
     service sets `trailer_reaped` and runs `PlayerControl(Stop)`: a loaded trailer
     slows scrolling even while hidden.
4. When playback stops, ends or fails, the session is cleared. A newer `pending`
   request is left alone.
5. Kodi's sleep (`System.OnSleep`; Android TV's off) stores what is playing, a
   paused hidden trailer included, then stops it; its wake (`System.OnWake`) plays
   it again. So the sleep sets a `pending` request to `cancelled`, and the wake stops
   the file it replays if it is the trailer the sleep's stop ended (checked at the
   wake, or at the replay's start if Kodi names it later). A trailer that was
   `fullscreen` is left to resume.

The service only watches trailers while a skin that [opts in](index.md#opting-in) is
active. When the active skin changes, or the service stops (by
[its next start](index.md#when-the-active-skin-changes-or-the-service-stops)), it stops
the trailer it started (rewound first) and clears the session.

If a video starts that the skin did not request as a trailer, any trailer session is
cleared and the video is treated as normal playback.

A trailer never plays to its natural end, and a stopped trailer is always rewound
first, so Kodi does not mark the trailer as watched.

The service only pauses, rewinds or stops a video whose path matches `trailer_file`.
It never acts on a film the user started.

## YouTube lookups

Kodi stops drawing and answers to nothing else while it resolves a plugin path (3 to 5
seconds for YouTube on a Shield), and can't drop one that is no longer wanted. So with
version 8 or later of the YouTube add-on, which serves its own manifests on this device
(`Window(home).Property(youtube.port)`), the helper looks a trailer up in the background:

- It runs the add-on for the trailer with JSON-RPC's `Files.GetDirectory`, off Kodi's main
  thread. No busy dialog opens. Two lookups run at most, so a new item's needn't wait for
  the last one's; a third waits for either.
- The add-on leaves a manifest in `special://temp/plugin.video.youtube/`. If the request
  is still wanted, the trailer plays from it, with the add-on's own quality settings.
  `Player.Filenameandpath` is still the trailer's plugin path, and `Player.Title` is the
  request's `item`. If the item has lost focus, nothing opens.
- A manifest under an hour old plays again with no new lookup.
- A trailer whose lookup ends without a manifest, or whose manifest fails to play, is
  handed to Kodi as others are until a later lookup finds one. After three such trailers
  in a row, all are until the service restarts (some of the add-on's settings play
  without manifests). When a lookup fails, the request is retired.
- Other media started during a lookup clears the session, so the trailer never replaces it.

## Starting a trailer

Run the `play_trailer` action. See [script actions](../script/actions.md) for the
full action reference.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `trailer` | Player path or plugin URL | *(required, or `trailer_info`)* | The trailer to play. Nothing happens if empty. |
| `trailer_info` | An info label, e.g. `Container(50).ListItem.Trailer` | empty | Read the trailer from this info label, so `RunScript`'s escapes can't change the path (`\\NAS\…`, a `"` in a name). It wins over `trailer` when it reads a value; pass both, as a busy dialog opened since the request, or focus moved to an item with no trailer, makes it read empty, and then `trailer` and `item` are used. |
| `item` | Any text, usually `$INFO[ListItem.Label]` | empty | Label of the item the trailer is for. Used to detect that focus moved to another item. |
| `item_info` | An info label, e.g. `Container(50).ListItem.Label` | empty | Read `item` from this info label, only when `trailer_info` reads a value: both read or both passed, so they name one item. Name the container `trailer_info` reads. It is read first, so focus moving between the two reads gives the old label, and the trailer is found stale. With it given, a request whose `trailer_info` read empty and whose `item` is empty does nothing. |
| `focus_ids` | Comma-separated control ids | empty | Controls that must keep focus while the trailer plays. Empty means no focus check. |
| `source_prefix` | A container id (e.g. `50`) or an infolabel prefix (e.g. `ListItem`) | empty | Where to read the item's label and aspect ratio. A number becomes `Container(<id>).ListItem`. |
| `viewport` | `WxH` in skin coordinates, e.g. `1088x612` | empty | Size of the video window the trailer plays in. Turns on zoom. |
| `window` | Any name, e.g. `home` | empty | The window or page the trailer plays in, so your skin can show it only there. |
| `fullscreen` | `true`, `false` | `false` | `true` (or `1`, `yes`, `on`): the trailer goes full screen as soon as it starts. |
| `measure` | `true`, `false` | `false` | `true` (or `1`, `yes`, `on`): measure a YouTube trailer's black bars from its still frames, for the zoom. See [Zoom](#zoom). |
| `zoom` | `ladder`, or empty | empty | `ladder`: the skin zooms the inset video itself, from two steps the helper publishes. See [Zoom ladder](#zoom-ladder). |

Quote any `key=value` token whose value can contain a comma, such as titles and paths,
and put those last: a `"` in the value, or a path ending in `\`, leaves the quote open
and Kodi joins every later token into it.

```xml
<control type="button" id="5100">
  <onfocus condition="!Player.HasMedia + !String.IsEmpty(ListItem.Trailer)">RunScript(script.copacetic.helper,action=play_trailer,trailer_info=Container(50).ListItem.Trailer,item_info=Container(50).ListItem.Label,focus_ids=50,source_prefix=50,viewport=1088x612,"trailer=$INFO[Container(50).ListItem.Trailer]","item=$INFO[Container(50).ListItem.Label]")</onfocus>
</control>
```

The action sets these properties, which the service reads:

| Property | Value |
|---|---|
| `trailer_state` | `pending` |
| `trailer_request` | What `trailer_info` read, else the `trailer` param |
| `trailer_item` | What `item_info` read when `trailer_info` read a value, else the `item` param |
| `trailer_source` | The `source_prefix` param |
| `trailer_focus_ids` | The `focus_ids` param |
| `trailer_viewport` | The `viewport` param |
| `trailer_window` | The `window` param |
| `trailer_fullscreen` | The `fullscreen` param |
| `trailer_zoom` | The `zoom` param |
| `trailer_source_ar`, `trailer_matte_ar`, `trailer_content_ar`, `trailer_zoom_coarse`, `trailer_zoom_fine` | Cleared |

## Full screen

[`trailer_fullscreen`](../script/actions.md#trailer_fullscreen) takes a playing
trailer full screen without restarting it, or a requested one as soon as it starts
(`trailer_fullscreen` property). Going full screen:

- sets `trailer_state` to `fullscreen` and clears `trailer_fullscreen`;
- copies `info_current` into `trailer_return`, the info dialog to reopen afterwards;
- sets `info_hop` to `fullscreen`, unless `info_current` is empty or names a season
  (a season can't be reopened);
- reads the content aspect ratio of the item (see [Zoom](#zoom)) while the info dialog
  is still open, when `trailer_viewport` is set;
- sets the view mode to normal, then runs `Action(FullScreen)`. With `zoom=ladder` the
  ladder's steps stay set: they only scale your inset `videowindow`, not full screen.

Kodi closes the info dialog when it goes full screen. Because `info_hop` is set, the
close is a hop: the trail is kept, and the window underneath stays covered.

When full screen closes, your skin runs
[`trailer_return`](../script/actions.md#trailer_return). It reopens the info dialog
named in `trailer_return` and gives a still-playing trailer its zoom back.

## Stale trailers

A trailer is stale when any of these is true:

- `trailer_focus_ids` is set and none of those controls has focus.
- A modal dialog is open, such as the context menu, and it is not Kodi's busy dialog
  (`busydialog` or `busydialognocancel`). With `trailer_focus_ids` set, the focus
  check covers this instead: Kodi reads focus in the topmost modal dialog, so a
  trailer requested inside a dialog that holds those controls is not stale.
- `trailer_item` and `trailer_source` are both set, no modal dialog is open, and
  `<source>.Label` is not empty and differs from `trailer_item`.

The busy dialog itself doesn't make a trailer stale, because it shows while a trailer
resolves, and the label check is skipped while it is open. Controls beneath a topmost
dialog don't read as focused, though, so `focus_ids` can fail under it.

## Zoom

When a trailer starts playing, the service sets the player's view mode:

- **`trailer_viewport` set:** the service works out a zoom that fills the viewport
  in both directions, so burned-in black bars are cropped. It adds a 4% overshoot.
  The content aspect ratio comes from, in order:
  1. the trailer itself (`Player.Process(VideoDAR)`), unless it reports 16:9;
  2. the trailer's measured bars (`trailer_matte_ar`), when the request was made with
     `measure`, the trailer is on YouTube and the measure was ready when it started;
  3. `<source>.VideoAspect`;
  4. the library's stream details, by `<source>.DBID`: a movie's or episode's own
     aspect ratio, or a TV show's first episode's. Plugin rails leave stream details
     out, so their items reach this step.

  Steps 3 and 4 are read once per trailer and kept in `trailer_source_ar`, so the
  zoom given back after full screen uses the item the trailer was asked for, not
  whatever has focus once the info dialog has closed. The chosen ratio is kept in
  `trailer_content_ar`, so the zoom never changes while that trailer plays.

  **Measured bars.** YouTube reports 16:9 for a trailer with black bars painted into
  the picture, and the bars often differ from the film's file (an IMAX edition, a
  full-frame trailer for a scope film). With `measure`, `play_trailer` fetches the
  video's three still frames (`https://i.ytimg.com/vi/<id>/mq1.jpg` to `mq3.jpg`,
  320×180) once the trailer is requested, and finds the black rows and columns at
  their edges (brightest pixel below 24). The six top and bottom edges vote (the
  side edges likewise): the largest group within 2 pixels of each other wins if it
  holds at least as many edges as there are stills, and its thinnest bar counts. So a
  title burned into one bar, a dark shot or a title card is outvoted, and a trailer
  that changes shape fills for its most common one. A shape outside 1.2 to 2.8, or no
  winning group, is no measure, and the zoom falls back to steps 3 and 4. A trailer with no bars
  measures 1.78, so it gets the 4% overshoot only. The answer is kept per video id
  in `_lookup.db`'s `api_cache` as `youtube:matte2:<id>` (only when all three frames
  arrived), so each trailer is measured once. A measure that is not ready when the
  trailer starts is not used for that play, only kept for the next one. kodi.log's
  `play_trailer → matte →` lines (debug) give each measure or kept answer.

  If no aspect ratio is found, no zoom is applied.
- **`trailer_viewport` empty:** the view mode is set to normal. This overrides any
  zoom Kodi stored for the file.
- **Full screen:** the view mode is set to normal, whatever `trailer_viewport` says.
- **`trailer_zoom` is `ladder`:** the zoom is worked out the same way, but the view mode
  is set to normal and the zoom goes to your skin as two steps (see
  [Zoom ladder](#zoom-ladder)).

`trailer_viewport` must be two numbers joined by a lower-case `x`, e.g. `1088x612`.
Only the ratio counts, so `16x9` works too. The value is not checked: anything else
(an upper-case `X`, a missing number) puts an error in kodi.log when the trailer
starts, and no zoom is set.

### Zoom ladder

On Android's Surface renderer (`CRendererMediaCodecSurface`, e.g. the NVIDIA Shield)
Kodi ignores the view mode's zoom for a video in a `videowindow`:
`CBaseRenderer::CalcNormalRenderRect` clips the destination rect to the window and
crops the source rect to match, but the Surface renderer only uses the destination
rect, so the whole frame, bars and all, is drawn into the window. Kodi does apply a
control's animations to the video window (`CGraphicContext::SetViewWindow` scales by
the control's transform), so a `zoom` animation on the `videowindow` enlarges the
video on every platform.

With `zoom=ladder` the service rounds the zoom up to the next step of a two-part
ladder and publishes the parts, so the skin needs only 12 fixed animations:

| Property | Values (percent) |
|---|---|
| `trailer_zoom_coarse` | `109`, `118`, `127` or `136`; empty for 100 |
| `trailer_zoom_fine` | `101` to `108`; empty for 100 |

Their product is the smallest at or above the zoom, in steps of at most 1%, up to
×1.469 (136 × 108); a larger zoom gets ×1.469. A zoom of 1.0 or less publishes
neither. Stack one conditional zoom animation per value on the `videowindow`, with
`center="auto"`; Kodi multiplies stacked animations, and one with no `time` applies at
once:

```xml
<animation effect="zoom" end="109" center="auto" condition="String.IsEqual(Window(home).Property(trailer_zoom_coarse),109)">Conditional</animation>
<animation effect="zoom" end="101" center="auto" condition="String.IsEqual(Window(home).Property(trailer_zoom_fine),101)">Conditional</animation>
```

The steps are set before `trailer_state` becomes `playing`, once per trailer (from
`trailer_content_ar`), and full screen leaves them set, so
[`trailer_return`](../script/actions.md#trailer_return) gives back the same ones. The
enlarged video draws past the window's rect on every renderer (a grouplist's clip
doesn't reach video): draw an opaque mask over the overflow, after the `videowindow`.
Without `zoom`, the helper zooms with `Player.SetViewMode` as before, ready for when
Kodi fixes the Surface renderer.

## Window properties set

| Property | Value | Set when | Cleared when |
|---|---|---|---|
| `trailer_state` | `playing` | The requested trailer starts and is still wanted | Playback stops, ends or fails; a real video starts, or the user's own media starts during a request; the active skin changes or the service stops |
| `trailer_state` | `orphaned` | The trailer goes stale or nears its end, or a newer request never started | As above |
| `trailer_state` | `interrupted` | A cancelled or retired request lands with Home, Videos or an info dialog on top, or is still `cancelled` once its trailer plays | As above |
| `trailer_state` | `fullscreen` | A request made with `fullscreen` starts and is still wanted | As above |
| `trailer_file` | `Player.Filenameandpath` of the trailer | The flight's playback starts | As above |
| `trailer_return` | `info_current` at the moment the trailer goes full screen | As `fullscreen` | By `trailer_return` |
| `trailer_source_ar` | The source item's aspect ratio (steps 3 and 4 under [Zoom](#zoom)); `0.0` for none | The first zoom that reads it, or going full screen | Each `play_trailer` request; when the session is cleared |
| `trailer_matte_ar` | The measured shape and the request it is for, e.g. `2.192\|plugin://…` (step 2 under [Zoom](#zoom)) | A `play_trailer` request with `measure` for a YouTube trailer, when the measure succeeds while that request is still the latest | As `trailer_source_ar` |
| `trailer_content_ar` | The aspect ratio the zoom uses and the request it is for, e.g. `2.192\|plugin://…`; `0.0` for none | The first zoom in a viewport | As `trailer_source_ar` |
| `trailer_zoom_coarse`, `trailer_zoom_fine` | The zoom ladder's steps (see [Zoom ladder](#zoom-ladder)) | The zoom in a viewport, with `zoom=ladder` | As `trailer_source_ar` |
| `trailer_reaped` | The focused item's label, else `true` | The service stops a paused, hidden trailer. Kodi reloads some lists when playback stops, so a skin that hides a list while it updates can keep it shown while this is set | 2 to 3 seconds later, or the active skin changes or the service stops |
| `info_hop` | `fullscreen` | As `fullscreen`, when `info_current` is set and is not a season | The info dialog's `<onload>`, or `trailer_return` when there is no dialog to reopen |

When a session is cleared, the service clears `trailer_state`, `trailer_request`,
`trailer_item`, `trailer_source`, `trailer_source_ar`, `trailer_matte_ar`,
`trailer_content_ar`, `trailer_focus_ids`,
`trailer_window`, `trailer_fullscreen`, `trailer_viewport`, `trailer_zoom`,
`trailer_zoom_coarse`, `trailer_zoom_fine` and `trailer_file`. `trailer_return` is
left for [`trailer_return`](../script/actions.md#trailer_return). A flight still
resolving outlives the session: when it lands it is parked as `interrupted` if Home,
Videos or an info dialog is on top (a stop would hold Kodi's GUI thread ~0.4 s), else stopped.

The flight has two properties of its own:

| Property | Value | Set when | Cleared when |
|---|---|---|---|
| `trailer_flight` | The trailer Kodi is resolving or opening | A request is handed to Kodi | Its audio and video are up, its stream fails to open, other media starts during its resolve, or the poll after it is cancelled as hung |
| `trailer_pending_since` | Time of the request, then of its lookup or flight's start (seconds since the epoch), restarted when its trailer is requested again | Each `play_trailer` request, and as its lookup or flight starts, unless another trailer is flying | Never |

Both outlive a change of skin or a service restart, so the next session can still stop
a flight that lands late, or cancel it as hung.

### `trailer_played_item`

The service never sets `trailer_played_item`. Your skin can set it to the label of
the item whose trailer it just started, so the trailer doesn't start again on the
next focus. The service clears it when a trailer fails to play or a request is
retired, so the item can try again. A retired request clears it only while it still
names that request's item: a newer item may have set it before its own request
arrived. Likewise a trailer that fails while a newer request waits behind it leaves
the stamp, which is that request's. `action=play_trailer` clears it too when it drops
a request made just before a modal dialog opened or focus left its item, again only
while it names that request's item, or whatever it holds when `trailer_info` read empty: the passed `item`
then went through `RunScript`'s parsing, so a title with `\` or `"` differs from a
stamp written with `$ESCINFO`. It also clears it when it drops a request that passed
`item_info` but whose `trailer_info` read empty and whose `item` is empty, or one
whose `trailer_info` read empty with no `trailer` passed.

## What your skin should do

- Set `trailer_state` to `interrupted` when the user moves away from a playing
  trailer. The service pauses it, rewinds it and stops it once it has been hidden, and the user idle, for 7 seconds.
- Show the video window only while the trailer is playing. Compare `trailer_file`
  with the playing file, so a paused trailer stays hidden.
- Stop the trailer when the window closes, and set a `pending` request to `cancelled`
  so it is stopped or parked as soon as it starts. Do the same wherever a request stops being wanted
  that the [stale check](#stale-trailers) can't see, such as focus leaving for another
  part of the window.
- Never cancel a resolve yourself (`Action(Back,busydialog)`): Kodi stalls until the
  add-on's script stops, up to 5 seconds. Leave it to land; the service parks or stops
  it.
- Let your rest trigger request a trailer while the player holds your own trailer
  (`trailer_file` or `trailer_request` is the playing file), not only when nothing
  plays: the service holds the request until the one ahead of it lands.

Example (from Copacetic):

```xml
<expression name="trailer_file_match">String.IsEqual(Player.Filenameandpath,Window(home).Property(trailer_file))</expression>
<expression name="trailer_playing">String.IsEqual(Window(home).Property(trailer_state),playing) + Player.HasVideo + $EXP[trailer_file_match]</expression>
<expression name="trailer_zombie">Player.HasVideo + $EXP[trailer_file_match] + [String.IsEqual(Window(home).Property(trailer_state),interrupted) | String.IsEqual(Window(home).Property(trailer_state),orphaned)]</expression>

<!-- in the list's onfocus: the user scrolled away from a playing trailer -->
<onfocus condition="[Container(50).OnPrevious | Container(50).OnNext] + $EXP[trailer_playing]">SetProperty(trailer_state,interrupted,home)</onfocus>

<!-- in the window: stop the trailer on close -->
<onunload condition="$EXP[trailer_playing] | $EXP[trailer_zombie]">PlayerControl(Stop)</onunload>
<onunload condition="String.IsEqual(Window(home).Property(trailer_state),pending)">SetProperty(trailer_state,cancelled,home)</onunload>

<!-- video window fades in only while the trailer is playing -->
<control type="videowindow">
  <animation effect="fade" start="0" end="100" time="300" condition="$EXP[trailer_playing]">Conditional</animation>
  <animation effect="fade" start="100" end="0" time="0" condition="!$EXP[trailer_playing]">Conditional</animation>
</control>
```

Kodi's busy dialog opens while a trailer resolves, and takes all input. To keep the user
scrolling, close it as it opens while a trailer request is `pending` or `cancelled`: add
these to `DialogBusy.xml` (from Copacetic), one for each of the two busy dialogs that use
that file:

```xml
<onload condition="!String.IsEmpty(Window(home).Property(trailer_flight))">Dialog.Close(busydialog,true)</onload>
<onload condition="!String.IsEmpty(Window(home).Property(trailer_flight))">Dialog.Close(busydialognocancel,true)</onload>
```

Don't use a window-level `<visible>` for this. Kodi can read one that is true while the
dialog is open once more just after closing it, open the dialog again, and leave it up
for good.
