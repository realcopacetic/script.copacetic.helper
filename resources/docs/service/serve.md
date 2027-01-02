# Served Lists

The service can fill a skin's per-focus helper lists itself, in place of a plugin call
per list. The handlers, their params and the items they return are the same as the
plugin paths' (each handler page lists them); what changes is who starts the work and
how the result lands. A plugin call starts an interpreter for every list on every
focus change and queues behind the skin's other plugin listings; a served list costs
one notification and runs in the service, which is already warm.

Both transports stay. A list you don't move keeps its `<content>` and works as before,
beside the served ones.

## How it works

1. The skin **rings**: `NotifyAll(script.copacetic.helper,serve?…)`, once an item has
   come to rest, or when a selection changed without a focused-layout arrival. The ring
   names the lists to fill and, for each, its **probe**: a hidden label beside it
   holding that list's params.
2. The service hears it on a thread of its own and fills the lists one after another,
   in the order given. For each it reads the probe and runs the handler it names.
3. It **binds** the handler's items to the list: the list's items are replaced in one
   go, with no `<content>` and no job.

A newer ring stops the serve in flight before its next bind; a list that was stopped
binds nothing and keeps what it showed.

The helper knows none of your ids: every list, probe and dialog comes in the ring, so
adding a served list is a change to your skin alone.

## The list and its probe

A served list must have **no `<content>` element** at all: an empty one still makes a
provider, which ignores the bind. Its probe is a hidden label in the same window:

```xml
<control type="label" id="6930">
  <visible>false</visible>
  <label>$VAR[MyArtworkParams]</label>
</control>
<control type="list" id="9300">
  <itemlayout />
  <focusedlayout />
</control>
```

Ring the lists in the order they read each other: a list whose probe reads an earlier
list (a favourite's rows read its library item; the typewriter's label reads the
details) then finds it already bound. A line answers at once, so ring it as soon as
what it reads is bound (the typewriter's colour comes from the artwork), ahead of lists
it doesn't read. Its probe's `wait` still holds the lists after it.

## The probe

The service reads a probe with `Control.GetLabel(<id>)` when its list's turn comes, so
Kodi works out the label's text at that moment, in the probe's own window. It says one
of four things:

| Probe text | The service |
|---|---|
| empty | skips the list (not mounted here) |
| `info=<handler>&…` | runs that handler with those params, as a plugin path would (a `plugin://script.copacetic.helper/?` prefix is dropped). An unknown handler, or one that raises an error (logged), binds the blank item, as `none` does |
| `none` | binds one blank item: nothing for this item, but the list answered |
| `wait` | looks again every 20 ms for the first 100 ms, then every 100 ms, while the ring is the newest, and holds the lists after it; after 5 s it counts as `none` (the net serves it once the probe says more, see [the net](#the-net)) |

Use `wait` for a state that has no event of its own: art Kodi hasn't filled in yet
(`ListItem.Property(libraryartfilled)`), a rail still loading, a dwell your layout
wants. End the variable in `none`, so a mounted list always answers.

Leave out of a probe's rows what only a watched URL needed: `visit`, the held count,
the version bumps. A probe is read off the main thread, and the net compares it with
what was served, so keep its rows to settled state (the view, a setting, the item),
not a short-lived property the skin sets and clears within a frame or two.

Art URLs: name each image by its source (`clearlogo_source`, `icon_source`,
`background_source`, see [artwork](../plugins/artwork.md#the-three-images)) and leave
the `*_url` copies out; a served call is always read with its window on top, so the
read stands alone. For art a variable picks, put the variable in a hidden label of its
own and pass `background_source=Control.GetLabel(<id>)`: the read then parses no `$VAR`
on the service's thread.

An artwork call served in a dialog over the window it reads as its own (it passes no
`dialog=true`, a settings dialog's preview) has its reads never on top. Keep
`background_var` and its `background_url` copy on that row: only a read the copy vouches
for stands.

A list that names every row of another ([clean_names](../plugins/clean_name.md#every-name-of-a-list))
passes that list's id as `cursor_of`: it stays bound while its probe's text does, and each
ring only moves it to the other's place.

An artwork row whose family should turn names the list it turns on and that list's own
probe: `slides=<list>:<probe>` (see [multiart](#the-services-own-news)).

A served call that masks a late answer's wait ([metadata](../plugins/metadata.md)'s
`tmdb_pending` and `wikidata_pending`, a painter's `art_portrait_pending`) is served
again once the answer lands, news or not, so the flag clears. Name a Home property in
its probe, `settled=<name>`, and an answer with nothing new binds nothing: that property takes the
arrival (the list's `Property(current)`) instead, and so does a fetch that fails with an
error or isn't made because the window or dialog has closed (without the property, that
serves nothing, as serving again would ask again: the flag stays until your own
time-out). This covers every masked wait of that
list, so pass it only where you read each one this way. Read the wait as over when the
flag is empty or
`String.IsEqual(Container(<list>).ListItem.Property(current),Window(home).Property(<name>))`:
nothing on screen changed, so nothing masked need play again. News is served again as
before. Where one serve masks two TMDb entries (a season's own and its show's), the
re-serve or the property comes once both have answered. The Wikidata details settle in
`<name>_wikidata`, so a TMDb wait never waits on them. The property clears when a
re-ask of the same arrival sends a request (after a 429's hold or the day's end); a
re-ask answered from the cache, or skipped for a busy queue, leaves it; otherwise the
next settle overwrites it. So give each arrival
its own `is`, and each window its own name.

## The ring

`NotifyAll(script.copacetic.helper,serve?<fields>)`, from an `<onfocus>`, `<onload>`,
`<onclick>` or a timer. The fields are a query string; nothing in it may be a comma or a
quote, which Kodi's builtin parser acts on:

| Field | Means |
|---|---|
| `lists` | the lists to fill and their probes, `<list>:<probe>` pairs, dot-separated, in serving order |
| `mark` | the Home property naming this arrival: a cursor the skin writes at each arrival, or a token it writes for a move |
| `is` | the mark's value at the ring. The serve goes on only while `Window(home).Property(<mark>)` still is it, and each bind names it |
| `wait` | milliseconds a newer ring may come before the service serves (a move's own settle); absent, at once |
| `window` | the ids of the dialogs the lists are in, dot-separated: served in the one on top; under any other dialog (a menu, the spinner) the serve waits until one is (or none is open); absent, the active window |
| `item` | a container whose item each bind names, read at the serve (a cursor's value names its list); absent, the part of `is` before its last `/` |
| `echo` | text bound back as `Property(echo)` (an info dialog's open token on its rails' rings) |
| `follow` | lists served again with another when its late answer lands, as their probes read it: `<list>:<reader>` pairs, dot-separated (a painter's details, then the blur of its portrait). Without it such a list waits for [the net](#the-net) |

With no `lists`, the ring serves the window's last request again under its own mark (an
info dialog closing back to its window). With no `mark` (bare `serve`), the ring is
[the net](#the-net), whatever else it carries.

### How a ring is heard

The service listens on Kodi's local JSON-RPC socket (127.0.0.1:9090), where Kodi writes
each notification as it happens, so a ring is heard in under a millisecond and the
listener uses no CPU while nothing rings. On connecting it asks for `Other`
notifications only (rings). Once Kodi answers, it rings a one-off word and waits up to
3 s to hear it back: two Kodis on one machine share the port, and a socket that answers
but never rings the word is another program's, left alone for the session.

Without the socket the service hears through an `xbmc.Monitor`, whose callbacks Kodi
runs only every 100 ms: a ring then waits 50 ms on average. That happens when *Settings
> Services > Control > Allow remote control from applications on this system*
(`services.esenabled`, on by default) is off, when `advancedsettings.xml` moves the port
(`jsonrpc/tcpport`), and after Kodi closes the socket. The service tries the socket
again every 60 s. Only one of the two listens at a time, so no ring is heard twice;
what the Monitor heard before a connection is served first, and what the socket heard
before the word is served after it.

### Two rings in one dialog

A window's own rings (no `window=`) keep one arrival per window: its newest ring,
whatever its mark, since its probes follow one focus. A dialog's rings (`window=`) are
kept one per mark, so a dialog can serve
two things at once: an info dialog's own item, rung under one mark when it opens, and
its rails, whose settle rings under another. Both stand: a late answer for the item's
lists is served while a rail has focus, and [the net](#the-net) serves both. A list
both rings name (a floor, a bar on a probe of each) is the newer ring's; ringing the
item again (its tabs taking focus back) takes it back. Give each such ring's probes
reads that stand whatever has focus in the dialog (the dialog's own `ListItem`, a
`Container(<id>)`), and a mark of their own. The rails' probes may read empty, `none`
or a reset row while no rail has focus: their arrival still stands, so the net or a late
answer serves what they read then.

### An item comes to rest

Put the ring on a hidden button in the container's focused layout with a `Focus`
animation of the settle time, so its `<onfocus>` runs once, that long after the last
item change:

```xml
<control type="button">
  <visible allowhiddenfocus="true">false</visible>
  <onfocus>NotifyAll(script.copacetic.helper,serve?lists=9000:6900.9010:6910.9300:6930&amp;mark=artwork_cursor_primary&amp;is=$INFO[Window(home).Property(artwork_cursor_primary)])</onfocus>
  <animation effect="slide" end="0,0" time="225" reversible="false">Focus</animation>
</control>
```

The mark here is a cursor the skin writes at each arrival, as
`<list>/<position>/<dbid>/<visit>` (see
[artwork](../plugins/artwork.md#the-value-of-current)), so a serve stops once the cursor
changes. A list already bound for this `is` from the same probe text is not served
again (a layout rebuilt on the same item), unless its artwork item says `unsized`: a
logo left unsized because focus moved off as it was served is served again by the
arrival's next ring (focus back, its visit kept), though not by the net.

### A selection changes with no arrival

A jump to a letter, a tab, a typed search, a window opening on a control that isn't a
list. Write a new token to a Home property first, then ring with it as the mark, a
`wait` and the container that moved:

```xml
<onclick>SetProperty(moved_primary,m$INFO[System.Time(hh:mm:ss)]$INFO[Container(50).CurrentItem],home)</onclick>
<onclick>NotifyAll(script.copacetic.helper,serve?lists=9000:6900.9010:6910&amp;mark=moved_primary&amp;is=$INFO[Window(home).Property(moved_primary)]&amp;wait=225&amp;item=50)</onclick>
```

Clear the token at the next arrival, when the cursor is written.

### The service starting

Kodi may start the service after the window's own ring (Kodi's start, an add-on
update). Leave the window's load ring, without its `is`, in
`Window(home).Property(serve_load)` and ring from it, so it is written once; the
service, when it starts, serves what it finds there under a new token it writes to
the mark:

```xml
<onload>SetProperty(serve_load,serve?lists=9000:6900.9010:6910&amp;mark=moved_primary&amp;wait=225,home)</onload>
<onload>SetProperty(moved_primary,m$INFO[System.Time(hh:mm:ss)]Load,home)</onload>
<onload>NotifyAll(script.copacetic.helper,$INFO[Window(home).Property(serve_load)]&amp;is=$INFO[Window(home).Property(moved_primary)])</onload>
```

A dialog served over the window (`window=`) does the same in
`Window(home).Property(serve_load_dialog)`, with a mark of its own. If that dialog is
still open when the service starts, its ring is served instead, and the window's is
kept as the window's last request, so the [net](#the-net) serves it once the dialog
closes. A dialog closed since leaves the window's ring alone, so the property needn't
be cleared.

### From Python

[`set_search_query`](../script/actions.md#set_search_query) and
[`search_backspace`](../script/actions.md#search_backspace) take a `ring` param, sent
once the query is published; [`art_artist`](../script/actions.md#art_artist) once
the artist is set, [`art_details_refresh`](../script/actions.md#art_details_refresh)
once the picture is found again; and the
[`dynamic_settings_window`](../script/actions.md#dynamic_settings_window)'s `ring` is
sent at each row change, in the editor's own window. Each is a ring with no `is`: the
helper writes a new token to its mark and adds it.

## The net

A probe is read once, at its list's turn. When what it would say changes with no
arrival (art Kodi fills late, a rail landing after the backstop, a setting changed at
rest), ring `serve` bare: the service serves the window on top's last request again
(a dialog's, each mark's, newest first), for the lists whose probe no longer reads as
their `Property(params)`. It is let be
while a serve is waiting or in hand, and for a list whose handler stopped on that same
text; a net ring that binds nothing lets that window's net be until its next ring, or
until one of its probes reads differently. Let a skin timer watch for it:

```xml
<timer>
  <name>serve_net</name>
  <start>Control.IsVisible(6939)</start>
  <stop>true</stop>
  <onstart>NotifyAll(script.copacetic.helper,serve)</onstart>
</timer>
```

with a hidden group (here `6939`) in each served window whose `<visible>` is, per served
list,
`!String.IsEmpty(Control.GetLabel(<probe>)) + !String.IsEqual(Control.GetLabel(<probe>),wait) + !String.IsEqual(Control.GetLabel(<probe>),none) + !String.IsEqual(Control.GetLabel(<probe>),Container(<list>).ListItem.Property(params))`,
OR-ed: a probe that names a handler and no longer reads as what its list holds. A
`none` never rings (a `none` that becomes params still does). A timer reads the topmost
dialog first, so a menu over the window reads false. Kodi tests it twice a second; no
Python runs until a probe has changed.

**The rule.** A list that is in no ring of a window (one for another part of the
window, say, while its rail has no focus) must have its probe read empty or `none` there, or guard its term
with the same condition: the net only serves lists of the window's last ring (a
dialog's last ring of each mark), so any other probe that names a handler would ring
for ever. Put the group outside anything
that hides while the window rests: a hidden group stops updating its children's
visibility.

## The bind

The first bound item carries four properties the skin compares to tell whether the
list answers what is on screen. A bind selects that item, so `Container(id).ListItem`
reads them; for a list on screen the user scrolls (a served page of lyrics), read
`Container(id).ListItemAbsolute(0)`, as the service does to see whether a list still
holds its answer:

| Property | Value |
|---|---|
| `current` | The ring's `is`: a cursor, visit and all, or a move's token |
| `item` | The item served, `<list>/<position>/<dbid>/`; empty for a move with no `item` |
| `echo` | The ring's `echo`, so a kept dialog's last item never matches this open's |
| `params` | The probe's text the list was served from (`none` for the blank item) |

`Container(id).IsUpdating` is always false for a served list. A readiness expression
in its place, for a window's list:

```xml
<expression name="DetailsReady">[!String.IsEmpty(Container(9000).ListItem.Property(item)) + String.IsEmpty(Window(home).Property(moved_primary)) + String.StartsWith(Window(home).Property(artwork_cursor_primary),Container(9000).ListItem.Property(item))] | [!String.IsEmpty(Container(9000).ListItem.Property(current)) + String.IsEqual(Container(9000).ListItem.Property(current),Window(home).Property(moved_primary))]</expression>
```

The item leaves the visit out, so a kept window's list reads as answered on return.

## A row's fit

A served list's labels are the skin's own: it composes them from the bound item, so
only once the bind has landed can they be measured. A probe that names `row_texts`
asks the service to do that: right after the bind, on a thread of its own, it waits
for the list to hold this bind (at most 3 s), reads each label named, measures its text
in its font as Kodi lays it out (the skin's `Font.xml`, the GUI's scale, no kerning),
and says on the window whether the row fits. Any handler's probe can carry it; the
[progress bar](../plugins/progressbar.md) is its first use.

| Param | Value |
|---|---|
| `row_texts` | Comma-separated `<label id>:<font>:<px>[:upper]`: a hidden label in the same window composing one of the row's texts (from the bound item, so the variable it shows is the row's own), the `Font.xml` font it shows in, the px it adds beside its text when it has any (gaps, an icon, a pill's caps), and `upper` for a font whose style is `uppercase`. A label reading empty adds nothing |
| `row_fixed` | px the row takes with no text (a bar and its gap); default `0` |
| `row_width` | The row's room in px; a row wider than this is short |

| Read | Value |
|---|---|
| `Container(id).ListItem.Property(row_fit)` | A token naming this item's measure, set before Kodi has it. A re-serve of the same item that isn't an again (same probe text, `is` and item: the net's, when the list doesn't hold that bind: not yet landed, or lost) keeps the last one. Its handler runs again, so its text is the same unless what that reads changed meanwhile. Once a measure was written under the token, the row shows at once with it and is measured again, keeping it if that fails; until one was, it waits as a new item's does. A late answer's (an again: TMDb's, a song heard; or one owed to its arrival, served by its next ring) always takes a new one, as its text can change |
| `Container(id).ListItem.Property(row_fit_was)` | On a late answer whose last bind (same probe text, `is` and item) waited on `tmdb_pending`, when the item's `row_flip` is as that bind's (no library change came with it): the token that bind carried. A row the skin showed through the wait reads no TMDb, so it hasn't changed: it may keep that measure (`Window.Property(row_fit)` still equal to it) until its own is written, never blinking out. A row that waited needs the new measure. Empty otherwise |
| `Window.Property(row_fit)` | The token last measured in this window: equal to the item's once its row is measured |
| `Window.Property(row_short)` | `true` when that row is wider than `row_width`, else empty; written before `row_fit` |

Every served item also carries `bind`, a token naming that bind alone: the service
waits for it to tell that Kodi holds the bind.

So a row that should change when it doesn't fit tests both, and can wait for the
measure so it never shows the full row first; a row it showed through a TMDb wait
(here `RowTmdbFree`: one with a next episode, which reads no TMDb) can keep that wait's measure:

```xml
<expression name="RowTmdbFree">!String.IsEmpty(Container(9010).ListItem.Property(next_episode))</expression>
<expression name="RowKept">!String.IsEmpty(Container(9010).ListItem.Property(row_fit_was)) + String.IsEqual(Window.Property(row_fit),Container(9010).ListItem.Property(row_fit_was)) + $EXP[RowTmdbFree]</expression>
<expression name="RowShort">String.IsEqual(Window.Property(row_short),true) + [String.IsEqual(Window.Property(row_fit),Container(9010).ListItem.Property(row_fit)) | $EXP[RowKept]]</expression>
<expression name="RowMeasured">String.IsEmpty(Container(9010).ListItem.Property(row_fit)) | String.IsEqual(Window.Property(row_fit),Container(9010).ListItem.Property(row_fit)) | $EXP[RowKept]</expression>
```

What the skin drops on a short row is its own choice. Only the list's latest bind
writes: a measure that ends after a newer bind into the same list writes nothing, and
a wait stops as soon as one comes; of one bind's measures, the one that read last
wins. Measure what the row would show whole: a label the skin shortens on
`row_short` must not be the one it names, or the next measure finds it fitting. A row
that can't be measured (the bind not seen within 3 s, as a menu or a dialog opened over
the window makes Python's reads take the topmost dialog's; or an error) keeps the last
measure written under its token; a late answer's new token takes the same item's last
measure; otherwise it is written as fitting (`row_short` empty), so a skin that waits
for it never waits for ever. A late answer bound into the same window (an again, or
one owed to its arrival: a popularity word the row's pill shows) measures the window's
last row again, under its token, once that bind lands; if it can't, it writes nothing
(the last measure stands, or the row's own measure, still to come, writes). A service
that stops mid-wait writes nothing: the row waits for the next bind. Plugin paths
(`<content>`) bind in Kodi, so they can't be measured: served lists only.

## Under a dialog

A list is served only while its window is on top: Python reads the topmost modal
dialog's controls. While a menu, the busy spinner or another dialog covers it, the
serve waits (a look every 100 ms) and runs once the window is back on top; a ring
under the dialog is owed the same way. A window's ring that comes under a dialog the
service serves (a move's, late, as info opened) steps aside instead: the net serves
the dialog, and the window once it closes. A dialog that opens during a probe's read, or
during an artwork call's art reads, is waited out and the list read again.

## The service's own news

- **A late answer.** A served [metadata](../plugins/metadata.md) or artwork call reads
  TMDb from the cache only and fetches on a thread of its own, only while the window or
  dialog it serves is open (one that closes asks nothing, its masked wait settles as a
  failure's does, and its next opening asks again); when the answer lands with news
  (a metadata serve carrying `tmdb_pending`: whatever it is, so that clears,
  unless its probe names [`settled`](#the-probe)), that list is served again for the
  same arrival, if no newer ring has the list or the window (in a dialog, a ring under another mark that names other lists leaves it be:
  [two rings in one dialog](#two-rings-in-one-dialog)). So does music info's
  popularity word when Deezer answers. Wikidata (metadata's `wikidata` details,
  [art details](../plugins/art_details.md)' look-ups and artist page) is asked the
  same way, only while the window or dialog is open. A serve still running reaches the list itself
  if it hasn't yet; anything else waits until the serve in hand ends, never cutting it,
  though a list whose probe says `wait` gives way, as it can wait for the answer itself:
  its serve ends at once, and the list is served again with the answer's lists.
  One that lands while another ring has the list or the window is served by its
  arrival's next ring. The line follows, as its label can change. A served [progress bar](../plugins/progressbar.md)
  of a show or season with `follow_tmdb=true` asks nothing itself, but follows a fetch
  the metadata serve asked for the same show (with art or not): it carries
  `tmdb_pending` meanwhile and is served again when that fetch ends, news or not, so
  the skin can hide its rows for the wait and fade them in once. It follows only a
  fetch already asked, so name the metadata list before the bar's in `lists=`.
- **A web picture.** A served [artwork](../plugins/artwork.md) call whose web image
  Kodi hasn't cached stops as a moved-on serve does (it binds nothing, so the list
  keeps its last art) and asks Kodi's texture cache to fetch the image on a thread of
  its own (two at most, one per URL); a newer ring no longer waits for the download.
  When the fetch ends, landed or failed, the list is served again for the same arrival
  as for a late answer: with the arrival's other lists, as the stop cut its serve
  short. Until then the net serves the lists after it but not the line, so a line
  never types in the colour of the art it replaces; lists after the line still go.
- **An album's play counts.** A song heard serves again the list the window on top
  last served with the [progress bar](../plugins/progressbar.md).
- **A cleared cache.** Once [`clear_cache`](../script/actions.md#clear_cache) has
  deleted the helper's images, every list served is served again for the arrival that
  answers it: the window rung last's once the worker is free (on top again, if a dialog
  covers it), and each other window's or dialog's by its arrival's next ring. The
  images are made at new paths (their names carry `cache_version`), so Kodi loads them
  even where it failed to load the deleted file meanwhile.
- **A video library update.** Outside a scan, one second after the last of a burst (a
  watched toggle, a play's saved state), the lists the window on top last served with
  the [progress bar](../plugins/progressbar.md) and [metadata](../plugins/metadata.md)
  are served again: a listing rebuilt within its visit's second rings a repeat. A scan or
  clean marks every update made meanwhile, a watched toggle's too, so its end serves
  them once.
- **Neighbours.** When an artwork row that names `ahead=<n>` binds, the service makes
  the same images (blur, crop, measures) for the next items, on a thread of its own,
  while no list is being served. It starts 60 ms after the bind and leaves 50 ms
  between items, so Kodi draws the bound item first. The first is the way focus came, so
  a steady scroll finds each item cached; an item made before, or served last, is
  skipped (see the made items under Rest). A serve, a move or a dialog stops it before
  the next image. Art Kodi hasn't cached yet is left to the item's own serve.
- **Rest.** When that row also names `rest=<n>` and nothing has rung or played for 3 s,
  the service goes on, one item at a time with as long a pause after each: first the
  item each of the window's other artwork lists stands on (lists it served in this
  session or an earlier one, kept in `addon_data/art_recipes.json`), then `n` items
  each way along the rested list, nearest first, then `n` items of each other list.
  Here art Kodi hasn't cached is fetched first, through Kodi's own texture cache; a
  server that doesn't answer in 5 s ends the run, and an item whose fetch failed is
  tried again at the next rest. A ring, playback or a dialog ends it before the next
  image, and 3 s after a playback's stop it starts over. Each list's made items are
  remembered until the list reads differently (its count, its first or last item, or
  the images asked for) or the cache is cleared, so a later rest costs six reads a
  list, and a few more for an item with no art, which Kodi may still be reading. Nothing
  is made once the helper's images fill 256 MB.
- **Multiart.** When an artwork row that names `slides=<list>:<probe>` binds a family
  (`multiart`, `multiart1` …, two images or more), the service turns it on that list:
  every 5 s it makes the next slide with the params in that probe and binds one item
  carrying the slide (`Art(slide)`), its blur and band, the arrival's `current` and the
  artwork list's `Property(identity)`, so picture and blur change together. A slide
  binds once its background is made, or, with `slide_check=open` in the probe's params,
  once Python opens it (a skin that draws no blur). With `trailer_hold=true` in the
  artwork row, no slide binds while a trailer request is pending, and the next waits a
  dwell from when it plays or fails. The turn stops at the next ring that
  names its list or is served in another window, or once another arrival answers that
  list, or once the slide probe
  reads other than the params a slide was made with, and holds
  while another window is on top; a ring that finds the list still holding its answer
  (the same arrival rung again) turns the family again if its turn had ended. The
  skin needs no fadelabel to turn the pictures.
- **The line.** The [typewriter](../plugins/typewriter.md) answers at once and types on
  a thread of its own, so the lists after it aren't held; the skin's lease
  (`Window(home).Property(typewriter_current_<target_id>)`) stops it at the next move. A
  ring leaves a line that still stands alone.

## What stays a plugin call

Every list you keep on `<content>`. Copacetic 2 keeps its visualisation's lists, the
music OSD's playing song under its rails, the TV guide's, and the dialogs with a single
blur as plugin calls: they follow the player or rarely change, so a run per change
costs little. The music OSD's rails are served, in the OSD (`window=10120`), as an info
dialog's are, and the artist page's in its custom dialog (`window=11192`): a
`dialog=true` path served in a ring that names its window uses that window.

## Log lines

With the helper's debug logging on, each bind logs
`Server → 9300 served: 62ms ring to start, 14ms handler, 1ms bind, artwork_cursor_primary 50/3/12/v`,
and a list that already held its answer `Server → repeat, not served: …`.
