# Plugin Helpers — Architecture

This page explains how the helper's plugin paths work and how to use them well in your skin.

> A plugin helper is a **dynamic data source** you call from skin XML via a `plugin://` path.
> It runs **on demand**, returns data tailored to the current item or view, and **re-fires whenever its parameters change**.

---

## 1) What is a plugin helper?

- A lightweight helper invoked from skin XML (`<content>plugin://…</content>`).
- Give the container an id, so you can read its item (`Container(9000).ListItem.Art(background)`).
- Runs **only when needed** and produces per-item results (reducing reliance on multiple window properties).
- Each invocation is **isolated** — parameters are part of the path, so **changing them re-runs the helper**.
- Infolabels and variables can be used inside parameters to make paths dynamic.
- You can also wrap plugin paths in variables to create multiple conditions or behaviours.

This approach enables **highly responsive plugin calls** with minimal overhead.

The same handlers can also fill a list with no plugin call: the service serves it when
the skin rings ([served lists](../service/serve.md)). This page is the plugin path's;
the focus guard below protects a served run too.

**Example XML**
```xml
<control type="list" id="9000">
  <itemlayout />
  <focusedlayout />
  <content>plugin://script.copacetic.helper/?info=artwork&amp;background_url=$INFO[ListItem.Art(fanart)]&amp;background_blur=true</content>
</control>
```

### Available plugin paths

| `info=` | What it does | Page |
|--------|--------------|------|
| `artwork` | Crops clearlogos, blurs backgrounds, works out darken values, element colours and palettes, collects multiart and can fill a FadeLabel with it. | [Artwork](artwork.md) |
| `multiart_tiles` | Fills several FadeLabels in an info dialog with the item's artwork, so they change one at a time. | [Artwork](artwork.md#multiart_tiles) |
| `multiart_family` | Lists one art type of an info dialog's item, one image an item, for a viewer to step through. | [Artwork](artwork.md#multiart_family) |
| `metadata` | Returns tidied details of the focused item, with optional TMDB details. | [Metadata](metadata.md) |
| `progressbar` | Works out watched (or, for an album, heard) progress and context labels (time left, next episode, new, next air date, new episode, show status) and places a progress bar. | [Progress Bar](progressbar.md) |
| `epg_time_left` | Works out the time left of the TV guide's focused programme while it is on air. | [Progress Bar](progressbar.md#epg_time_left) |
| `typewriter` | Types a label into a textbox one character at a time. | [Typewriter](typewriter.md) |
| `text` | Draws text into a PNG image. | [Text Image](text.md) |
| `reposition` | Sets the position or size of controls. | [Reposition](reposition.md) |
| `clean_name` | Returns a file's readable name: a film's title and year, or an episode's show, code and title. | [Clean name](clean_name.md) |
| `clean_names` | Names every item of a list on screen, for rows drawn outside it. A served list only. | [Clean name](clean_name.md#every-name-of-a-list) |
| `folder_trail` | Returns the path above a file listing's folder: its source's name and the folders between. | [Folder trail](folder_trail.md) |
| `art_details` | Matches a picture named `Artist - Title (Year)` to its painting on Wikidata, in folders the user marks: artist, year, medium, collection, size, summary. | [Art details](art_details.md) |
| `art_search` | Finds looked-up pictures in marked folders for a search rail, by title, artist, details or file name; never asks Wikidata. | [Art details](art_details.md#search) |
| `art_artist`, `art_rail` | A matched painting's artist from Wikidata: details and biography, and rails of its works, similar painters and those it influenced. | [Art details](art_details.md#the-artist-page) |
| `favourite` | Returns the library item a favourite points to, with its details and artwork. | [Favourite](favourite.md) |
| `in_progress`, `next_up`, `seasons`, `shuffled`, `random_movies`, `random_tvshows`, `random_albums`, `rediscover`, `daily_mixes`, `daily_mix`, `tonight`, `watch_mixes`, `watch_mix`, `random_genre`, `cast`, `actor_credits`, `director_credits`, `writer_credits`, `genre_credits`, `studio_credits`, `artist_credits`, `creator_credits`, `genre_music`, `queue`, `similar_music`, `similar_titles`, `top_songs`, `search_songs`, `discography`, `soundtracks` | Fill a container with library items. | [Library Listings](library.md) |
| `speed_dial` | Fills a container with pinned and recently played music. | [Speed Dial](speed_dial.md) |
| `popularity_label` | Returns a word for how popular a library artist, album or song is ("Charting", "#2 song", "Your #3 artist"). | [Library Listings](library.md#popularity_label) |
| `lyrics` | Fills a container with the playing song's synced lyric lines, one item per line. | [Lyrics](../service/player.md#lyrics) |
| `lyrics_plain` | Fills a container with the playing song's plain lyrics, or a library song's (`type=song&id=`), one item per line, wrapped to a width if asked. | [Lyrics](../service/player.md#lyrics) |
| `broadcasts` | Fills a container with one PVR channel's programmes, from the one on air. | [Broadcasts](broadcasts.md) |

`progressbar` and `typewriter` share the [placement options](placement.md).

An unknown `info=` value returns an empty list. With no `info=` at all, the add-on
lists its own folders (see [Library Listings](library.md#the-add-ons-own-directory)).

---

## 2) The plugin path

A minimal static path:

```xml
<content>plugin://script.copacetic.helper/?info=artwork</content>
```

This will fire only once, because it never changes.

To make it dynamic, add a parameter that updates as the user scrolls:

```xml
<content>plugin://script.copacetic.helper/?info=artwork&amp;current=$INFO[Container.CurrentItem]</content>
```

Now, because `Container.CurrentItem` changes whenever the user scrolls, the artwork helper re-fires automatically for each focused item.

> Use `$INFO[...]` or `$VAR[...]` expressions in your path parameters to tie plugin updates to focus, content type, or visibility conditions.

The helper ignores parameters it does not read, so a parameter like `current=` above
can be added just to make the path change.

Parameter values are URL-decoded (`%20` becomes a space). A value may contain a plain
`&`: the path is only split where `&` is followed by `name=`. In XML, write `&amp;`
between parameters.

Several `&` in a row before a `name=`, or at the end of the path, count as one
separator. So a `$VAR[]` that resolves empty, leaving `&&` or a trailing `&`, does no
harm. The other side of this: a `&` at the very end of a value is dropped, so
`label=Rock &` gives `Rock `. Write it as `%26` to keep it.

**Important:** infolabels and variables in parameters are **resolved at dispatch time**. The helper receives plain values (`focus_guard=5`), never live references. Anything the helper must re-check *during* its run has to be reconstructible plugin-side — this is what the guard parameters below are for.

### Where a plugin call's time goes

With the helper's debug logging on, each plugin call logs its steps:
`plugin random_genre steps: 412ms imports, 1830ms handler (JSON-RPC 1210ms over 14 calls), 95ms hand-back, GUI locks: 3 door (4ms), 2 gfx (12ms)`.

- **imports**: from `plugin.py`'s first line to the handler's start. Kodi starts a new
  Python interpreter for every plugin call before that; with Kodi's own debug log on,
  its `CPythonInvoker(<id>, …/plugin.py): start processing` line marks that start, so
  the gap to the helper's `initialized` line, less the imports, is the interpreter's. A
  call imports only the handler area its `info` lives in (`plugin/areas/`), not all
  of them.
- **handler**: the handler's own run, JSON-RPC included. JSON-RPC is the time spent
  on Kodi's library answers, parsing included, summed over the handler's threads, so
  a handler that asks several at once (speed dial) can show more than its own time.
- **hand-back**: giving the items to Kodi.
- **GUI locks**: the calls that had to wait for one of Kodi's GUI locks, and their
  time. `door` calls (a condition check, or setting a control's position, size,
  visibility or image) hold up Kodi's drawing for a moment. `gfx` calls (window
  properties, `getControl`, the focused control, the current window or dialog) wait
  for the frame to end. A call that took 20 ms or more is named in `[slow: …]`. With
  none, the line ends `0 GUI-locked calls`.

A handler that raises logs its traceback and hands back an empty list; Kodi's red
error notice shows only with the helper's debug logging on.

**Rows the service fills.** In a skin that has [opted in](../service/index.md#opting-in),
the lists of library items (the credits, music and widget rails, `cast`, `seasons`,
`lyrics` and the like) skip most of this: the call asks the running service, which has
everything imported, and the service gives Kodi the items. Your paths stay the same.
Such a row logs `plugin random_genre filled by the service in 1830ms`, with its GUI locks, instead. The call
runs the handler itself, with the steps above, if the service isn't running or the
handler fails there. While Kodi starts, a call that comes before the service is ready
waits for it, 10 seconds at most: loading the helper once for all your rows is quicker
than once for each, side by side.

To see which modules the imports are, run [`import_timing`](../script/actions.md#import_timing).

---

## 3) Guarding against fast scrolls and container moves

> **Problem:** scrolling quickly — or moving focus to a different container — can leave earlier plugin invocations still in flight. Without protection, a slow invocation can deliver its results *after* the UI has moved on, overwriting fresh state with stale data.

There are two complementary safeguards: **debouncing** (don't fire calls that will be wasted) and **focus guards** (calls that did fire refuse to deliver into a world that has moved on).

### Division of responsibility

A guard prevents stale data **arriving late**; it cannot make old data **disappear early**. Plugin round-trips take anywhere from ~15 ms (cache hit) to seconds (fresh network fetch), so anything that must vanish instantly on a focus change — hiding a label, clearing a FadeLabel, stopping playback — belongs in skin XML (`onfocus` actions, visibility conditions), on the skin's clock. The guards below are the other half of the contract: they make sure a slow invocation can never repopulate what the skin just cleared.

---

### Debouncing on the plugin container

Containers only refire content while they're visible. Exploit that to create a small **invisibility window** during rapid scrolling, so intermediate items never spawn invocations at all.

**Example XML**
```xml
<control type="list" id="9000">
  <visible>!Control.IsVisible(5900)</visible>
  <itemlayout />
  <focusedlayout />
  <content>$VAR[artwork_helper]</content>
</control>

<control type="group" id="5900"><!-- debouncer for plugin calls -->
  <visible>Container.OnPrevious | Container.OnNext</visible>
  <animation effect="slide" end="0,0" time="128" reversible="false">Hidden</animation>
</control>
```

**How it works**
- Group `5900` becomes visible for 128 ms after a scroll event.
- While visible, container `9000` is hidden → the plugin path cannot refire.
- Once scrolling stops, the group hides again and the plugin updates exactly once.

Debouncing is **economics, not correctness**: it prevents wasted invocations, but offers no protection against the ones that do fire. That is the guards' job.

A [served list](../service/serve.md) needs no debouncer: its settle ring fires once, a
settle after the last move.

---

### The focus guard

Every guarded helper builds a guard object at startup and re-checks it at key points throughout its run (`guard.alive()`). The guard enforces up to **two independent checks**, both declared by the skinner through URL parameters:

| Parameter | What it declares | Check performed |
|-----------|------------------|-----------------|
| `focus_ids` | Comma-separated control ids forming one perceptual unit | **Focus check** — at least one of the listed controls must currently hold focus. |
| `focus_guard` | Snapshot of the focused item's identity, resolved at dispatch | **Identity check** — the live identity must still equal the snapshot exactly. |
| `identity_labels` | *(optional)* Comma-separated infolabel paths defining the live side of the identity | Overrides the default live identity source. |
| `identity_container` | *(optional)* Container id | The container whose `CurrentItem` is the default live identity. Defaults to `target`. |

`target` (a container id) is read by most paths. It sets which container's focused
item the path works on. Without it, `Container` (the current container) is used.
`target=item` reads the window's own item instead (bare `ListItem.*`), which in an
info dialog is the item the dialog shows; a `Container` read there lands on the
focused list (for example the cast list). The item never scrolls, but a hop or a
forced reopen can change it under a running serve: a serve that acts on the dialog
passes `focus_guard` with `identity_labels` naming the item's own infolabels (`text`
with `target_id` does). `focus_ids` still works, and artwork returns no position
properties.

`progressbar` and `typewriter` move controls. They use the current window, even when
a dialog is open on top of it. `dialog=true` (and `target=item`, which implies it)
means the path belongs to an info dialog (`movieinformation`, `songinformation`,
`musicinformation`, `addoninformation`, `pvrguideinfo`, `pvrrecordinginfo`) or the
music OSD (`musicosd`): it uses that dialog instead, the topmost dialog when it is
one of these, else the one a context menu, Select or busy dialog covers. A
[served](../service/serve.md) list's path uses the dialog its ring names (`window=`)
instead, so a custom dialog of your own serves alike. With none of
them up (its close outran the path, or another dialog replaced it, such as Play's
resume menu or Refresh's prompts) the path stops, never reading another window's
controls. Every path takes its window once. `artwork`, `metadata`, `progressbar`,
`text`, `multiart_tiles` and `multiart_family` first wait for that dialog to be topmost, for up to a
second, plus up to five behind the busy dialog (Kodi's own Information shows it while it swaps the item), since under a menu a bare
`ListItem` read answers for the window under the info dialog. If it never is, or the
dialog closes meanwhile, the path stops (`artwork` returns its held item). It stops
too after a wait behind the busy dialog when its identity was read at the start
(`identity_labels` with no `focus_guard`, see [Custom identities](#custom-identities--identity_labels)):
the item may have swapped, and the guard would then hold the new one. A busy dialog
shown while `Window(home).Property(trailer_state)` is `pending` (the service
resolving a trailer, which swaps nothing) doesn't count. Pass `dialog=true` when the controls are
in an info dialog and the path reads a list in it (`target=<id>`). On every path the
focus check reads that same window: the dialog's focus with `dialog=true` or
`target=item`, else the current window's. A dialog run also aborts once its dialog has
closed, since a closed info dialog still reports the control it closed on as focused;
a modal opened over it, such as the context menu, does not stop the run.

Three cases always pass: when no control has focus at all, when the live identity
reads as empty, and when a modal dialog is over the current window the run reads
(not a dialog run's own dialog). Python's reads would answer for that dialog's
controls, and nothing under a modal dialog takes input, so the item is still the one
the path was built for. Kodi's picture slideshow (`slideshow`, a modal dialog) is one
exception, for its own serve only: a run guarded by exactly
`identity_labels=Slideshow.SlideIndex` (with `focus_guard=$INFO[Slideshow.SlideIndex]`;
a picture's path can hold a `|` or `&`) is checked by that identity alone while the
slideshow is the topmost modal, since its picture moves. Every other run still passes
under it. An info dialog is the other exception: Copacetic's info rails share the
windows' container ids, so a run would read the dialog's rails as its own. While
an info dialog is open (`movieinformation`, `musicinformation`, `songinformation` or
`addoninformation` visible, from the moment Kodi registers it to the end of its close),
a window's run under a modal dialog aborts; only `artwork` carries on, and it reads
nothing from the dialog's rails (no multiart family, no window properties, see
[artwork](artwork.md)). A `target=player` run is outside all of this: its guard is the
song and its window, and it reads the `Player` infos, which no dialog answers for.

Either check can be disabled by omission: no `focus_ids` skips the focus check; an empty `focus_guard`, or an absent one without `identity_labels`, skips the identity check. With `identity_labels` and no `focus_guard` at all, the helper reads the identity when the run starts and guards that. A handler with neither check runs unguarded.

The addon imposes **no skin topology**. Which controls form a unit, and what constitutes an item's identity, are entirely skinner-declared. The addon only implements the semantics: *any-of-these-has-focus* and *snapshot-equals-live*.

#### Identity check — `focus_guard`

```xml
<content>
  plugin://script.copacetic.helper/?info=artwork&amp;target=3100&amp;focus_guard=$INFO[Container(3100).CurrentItem]
</content>
```

- Kodi resolves the snapshot at dispatch: if item 5 is focused, the helper receives `focus_guard=5`.
- By default, the live side is derived as `Container(<identity_container>).CurrentItem` (`identity_container` defaults to `target`; with neither, `Container.CurrentItem`) — so only the snapshot needs passing.
- At every checkpoint, the helper compares snapshot to live. Any mismatch aborts (`artwork` then returns its held item, see [Window properties](artwork.md#window-properties)).

`CurrentItem` is the right default identity for **scrolling within one container** — it changes on every item move. It is **not** sufficient across containers: `Container(3202).CurrentItem` and `Container(3206).CurrentItem` can both be `1`. That is what the focus check is for.

#### Focus check — `focus_ids`

```xml
<content>
  plugin://script.copacetic.helper/?info=artwork&amp;target=3202&amp;focus_guard=$INFO[Container(3202).CurrentItem]&amp;focus_ids=3202
</content>
```

At every checkpoint, the helper verifies that at least one control in `focus_ids` holds focus (`Control.HasFocus`). The moment focus leaves the declared set — to another widget, a list, a menu — every in-flight invocation for this unit aborts at its next checkpoint, even if its identity snapshot still happens to match.

#### Custom identities — `identity_labels`

When `CurrentItem` of one container isn't discriminating enough, declare the identity explicitly. `identity_labels` takes literal infolabel paths (no `$INFO[...]` wrapper — they must reach the helper unresolved); the helper reads each live and joins the values with `,`. The matching snapshot is built by joining the corresponding `$INFO[...]` expressions with `,` in `focus_guard`. The two sides never need parsing — they only need to be constructed the same way.

Kodi ends a plugin path's options at its first `|`. So a label holding one (a title, a plot) cuts the path there:

- In `focus_guard` itself, the snapshot arrives cut at the `|`. The helper cuts the live identity at its first `|` too, so the two still match.
- In a parameter before `focus_guard`, the whole guard is lost. The helper then reads the identity from `identity_labels` when the run starts (see above); without `identity_labels`, the run has no identity check. Put `focus_guard` early in the path, before any free text.

#### Recipe: treating two containers as one

A paired tab list (`32020`) and content list (`3202`) should behave as a single unit: moving between them must not abort or refire anything, but leaving the pair — or scrolling the tab, which swaps the content underneath — must invalidate in-flight calls. Both requirements are declared in one value:

```xml
<value>target=3202&amp;focus_guard=$INFO[Container(32020).CurrentItem],$INFO[Container(3202).CurrentItem]&amp;identity_labels=Container(32020).CurrentItem,Container(3202).CurrentItem&amp;focus_ids=3202,32020</value>
```

- `focus_ids=3202,32020` — focus anywhere in the couple keeps calls alive; focus elsewhere kills them.
- The composite identity includes the **tab's** position, so a tab scroll changes the identity even when the new content lands back on item 1.

### How guards are enforced inside handlers

Guarded handlers don't check once at startup — they re-check before every stage that is expensive or has visible side effects:

- **`artwork`** checks at the start, before each image step that isn't cached yet (a crop, blur or measurement: the steps already done stay cached for the item's next call, the rest are skipped), after image processing, after multiart resolution, and immediately **before filling the multiart FadeLabel** — so a stale invocation can never refill a FadeLabel the skin has just cleared. A guard that still passes at the end also lets the helper write `artwork_cursor_<cursor_key>` itself when the property does not match the item it ran for (see [Is this result for the focused item?](artwork.md#is-this-result-for-the-focused-item)).
- **`metadata`** checks before reading the item, after the TMDB lookup, and before returning the item.
- **`text`** checks before and after drawing the image.
- **`typewriter`** receives the guard's `alive` callable and checks it **after every 25 ms wait** (each wait until the cleared textbox shows, then after each character), alongside a supersession lease (`typewriter_current_<id>` window property): each run claims the property with a unique token, and any later writer — a newer run, or the skin writing `scroll` into it on a reset — aborts the older one. The skin-side reset lines are therefore part of the contract, not just visual plumbing.
- **`progressbar`** checks before calculating, before moving UI controls, and after moving them (the progress value is still returned; what remains, the UI update or the context values, is skipped).
- **`favourite`** checks before looking the favourite up and before returning the item.
- **`reposition`**, `multiart_tiles`, `multiart_family`, `clean_name`, `clean_names`, `folder_trail`, `epg_time_left`, the `art_*` paths, the library listings, `popularity_label`, `lyrics`, `lyrics_plain`, `speed_dial` and `broadcasts` are unguarded. `multiart_tiles` has its own check instead (see [Artwork](artwork.md#multiart_tiles)).

---

## 4) Wrapping plugin paths in variables

Wrapping your plugin paths inside a **variable** gives you more control and flexibility than a single static `<content>` call. A variable can contain **multiple values**, each with its own condition, so the helper switches behaviour automatically with the active layout, focused container, or skin setting.

It also keeps guard parameters in one place. Define the focus/identity declaration once per group of containers and compose it into every consumer:

```xml
<variable name="params_focus_secondary">
  <value>target=3100&amp;focus_guard=$INFO[Container(3100).CurrentItem]&amp;focus_ids=3100</value>
</variable>

<variable name="artwork_helper">
  <value condition="$EXP[layouts_fanart_visible]">
    plugin://script.copacetic.helper/?info=artwork&amp;$VAR[params_focus_secondary]&amp;background_url=$INFO[Container(3100).ListItem.Art(fanart)]&amp;background_blur=true
  </value>
  <value condition="$EXP[layouts_poster_visible]">
    plugin://script.copacetic.helper/?info=artwork&amp;$VAR[params_focus_secondary]&amp;clearlogo_url=$INFO[Container(3100).ListItem.Art(clearlogo)]&amp;clearlogo_crop=true&amp;multiart=poster&amp;multiart_max=10
  </value>
  <value>plugin://script.copacetic.helper/?info=artwork&amp;$VAR[params_focus_secondary]&amp;background_url=$INFO[Container(3100).ListItem.Art(fanart)]&amp;background_palette=true</value>
</variable>
```

Then reference the variable in your container:

```xml
<control type="list" id="9300">
  <visible>!Control.IsVisible(5900)</visible>
  <itemlayout />
  <focusedlayout />
  <content>$VAR[artwork_helper]</content>
</control>
```

> **Caution:** every `$VAR`/`$INFO` nested in the path is part of the invocation's identity — if any of them resolves differently between two states the skin considers equivalent (e.g. focus moving within a paired unit), the path changes and the helper refires. Keep every nested reference **focus-stable across the unit** the path serves.

---

## 5) See also

- [Artwork](artwork.md)
- [Metadata and TMDB details](metadata.md)
- [Progress Bar](progressbar.md)
- [Typewriter](typewriter.md)
- [Text Image](text.md)
- [Reposition](reposition.md)
- [Favourite](favourite.md)
- [Library Listings](library.md)
- [Speed Dial](speed_dial.md)
- [Placement Options](placement.md)