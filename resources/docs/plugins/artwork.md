# Artwork Plugin Handler

The artwork helper prepares artwork for the focused item and returns the results on a
single list item. It can:

- **crop** a clearlogo to its visible area and report its size;
- **blur** a background image (and a second image, the icon);
- work out how much to **darken** an image so that text on top stays readable;
- make an **element on art** readable (a label over a poster): pick its colour, and
  say whether it needs a band of blur behind it, or a tinted band;
- return a **palette** in the art's own colours, at a fixed light level;
- collect a family of numbered artwork (`fanart`, `fanart1`, `fanart2` …) under one
  set of keys, and optionally load it into a FadeLabel for a slideshow.

The helper works in two passes. **Prepare** crops, blurs and measures each image (its
colours, and how dark and bright it is where your elements sit); this is cached, and
when the source image changes it is processed again. After a helper update that
measures differently, each image is measured again the next time it is asked for.
**Compose** then works out the darken, the element colour and band, and the palette
from those measurements, once per call and never cached, so changing a compose
parameter (the ratio, the colours, the surface) costs nothing. The one exception is a
band (steps 2 and 3 of [Element on art](#element-on-art)): it is a new image, so it is
made again.

A large JPEG (a photo) is decoded at a half, quarter or eighth of its size when a call
only blurs and measures it, never below what the blur is resized to; a call that crops
it or reads its size (`clearlogo_crop`, `icon_shape`) decodes it whole.

---

## Plugin path

```xml
<control type="list" id="9300"><!-- hidden helper container; id is an example -->
  <itemlayout />
  <focusedlayout />
  <content>plugin://script.copacetic.helper/?info=artwork&amp;target=50&amp;focus_guard=$INFO[Container(50).CurrentItem]&amp;clearlogo_url=$INFO[Container(50).ListItem.Art(clearlogo)]&amp;clearlogo_crop=true&amp;background_url=$INFO[Container(50).ListItem.Art(fanart)]&amp;background_blur=true</content>
</control>

<control type="image">
  <texture>$INFO[Container(9300).ListItem.Art(clearlogo)]</texture>
</control>
<control type="image">
  <texture background="true">$INFO[Container(9300).ListItem.Art(background)]</texture>
</control>
```

Kodi lists a plugin path again only when the path changes, so after
[`clear_cache`](../script/actions.md#clear_cache) deletes the images, such a list keeps
pointing at the deleted files. To have it made again at once, put the helper's
`cache_version` in the path, before the art URLs:
`$INFO[Window(home).Property(cache_version),&amp;cache_version=]`. It is empty until
the first Clear, so the path stays the same until then
([Window properties the service sets](../service/index.md#window-properties-the-service-sets)).

### Served

The same call can be a [served list](../service/serve.md) (Copacetic's `9300` with
probe `6930`, `9301` with `6931`): the probe holds these params without the `plugin://…?` prefix,
and the service binds the items. What changes:

- A settle's cursor and visit come from the ring, so a served row needs no `visit`,
  held count or modal test, and the helper writes no cursor. A serve that stops binds
  nothing, so the list keeps what it shows: no held item.
- Each image is read by its `<prefix>_source`, with the window on top, so the
  `<prefix>_url` copies can go. For a variable, pass `background_source=Control.GetLabel(<id>)`
  of a hidden label holding it rather than `background_var` (see
  [the probe](../service/serve.md#the-probe)).
- The bind's `current` names the ring it answers; `identity` keeps this call's value.
- With `multiart` and `slides=<list>:<probe>`, the service turns the family on that
  list itself, each slide made from that probe's params
  ([multiart](../service/serve.md#the-services-own-news)): no `multiart_fadelabel`.
- With `ahead=3`, the service then makes the same images for the items on either side,
  so the next arrival finds them cached ([neighbours](../service/serve.md#the-services-own-news)).
- TMDb's extras are fetched aside, and the list is served again when they land (below).

## The three images

The helper works on up to three images in one call. Each has its own parameters,
named after it:

| Image | Prefix | What it can do |
|---|---|---|
| Clearlogo | `clearlogo_` | crop; its colour is measured when a darken names `clearlogo` as a source or a palette is asked for |
| Background | `background_` | blur, darken, element on art, palette |
| Icon | `icon_` | blur, darken, element on art, palette, shape |

An image is only processed when you pass its URL (`clearlogo_url`, `background_url`,
`icon_url`). With no URL at all, the call returns nothing, not even multiart (with
`target=item` it returns one empty list item, so you can tell it has run). With
`target=item` or `target=player`, a call with no URL also empties the
`multiart_fadelabel` and clears the `background_blur`, `background_darken` and
`icon_darken` [window properties](#window-properties), so an item or song with no art
doesn't keep the last one's backdrop. Processes are off unless
you turn them on, and an image with none on is not looked up at all: a clearlogo passed
with no crop, darken source or palette costs nothing. A call with URLs but no process
on still returns its item (its identity, no art), unlike one with no URL. The background is prepared first, then
the clearlogo and the icon, so a served call a newer ring stops has cached its blur,
the image every view shows. Compose runs once every image is prepared, so the background and
icon can use the clearlogo's colour whatever order they come in.

Kodi ends a plugin path's options at its first `|`, so an art URL carrying headers
(`…|User-Agent=…`, from an add-on) loses its headers and cuts every param after it.
Put the fixed options first, the art URLs after them (the most needed first) and free
text last. The helper also splits options at every `&name=`, so a web URL's own query
(`?w=500&h=750`, Plex's `&X-Plex-Token=`) is cut too. `clearlogo_source` names the
infolabel the logo comes from (`Container(50).ListItem.Art(clearlogo)`; empty to keep
`clearlogo_url`), as a fixed option: the helper reads the logo from it, whole and with its
headers, in place of `clearlogo_url`. `background_source` and `icon_source` do the same for
their URLs, and `<prefix>_var` names a skin variable instead (`background_var=texture_details`
reads `$VAR[texture_details]`; Kodi would expand a `$VAR` written in the URL). Keep the URL
too: a read stands only when it is the URL's value, or that value carried on from an `&` or
`|` where it was cut (the same image, uncut), as Python reads in the topmost dialog's context
and later than Kodi built the URL. A URL passed empty is no image, whatever the read gives.
A URL cut off the path altogether is read only while the call's window is topmost: with a
dialog on top, a call cut before its URLs goes on without them. With `icon_source`, a call with no `icon_darken_label` (left out, or cut off)
measures the item's own label (`ListItem.Label` of `target`'s item, `Player.Title` for
`target=player`) in its place. Art URLs reach the helper as Kodi passed them, never
URL-decoded: that is the form Kodi's texture cache keys a web URL by.

A URL can be any image Kodi can draw: a library or local path, a web URL, or art
embedded in a music or video file (`image://music@…/`, `image://video@…/`, as an
album's `ListItem.Art(thumb)` gives it when the cover is in its songs). Pass it
straight from the infolabel. The helper uses Kodi's cached copy when there is one,
and otherwise reads the image from the file. A JPEG or WebP photo with an EXIF
orientation (a phone picture taken upright) is turned the way Kodi turns it, so the blur
matches the image. Kodi doesn't turn other formats by their tag, and the helper leaves
them as stored too, except a TIFF: Pillow turns that itself as it reads it, so its blur
comes out turned where Kodi draws it as stored.

If the background can't be read (a dead remote URL), the helper tries once more with
the item's own fanart, when that is a different image. That is its `fanart`, else its
`tvshow.fanart`, else its `artist.fanart`, else its `thumb`. An item with a `thumb`
whose `fanart` is missing or is the same as its `tvshow.fanart` (most episodes) uses
its `thumb`. The icon has no such second try.

A web image (`http://`, `https://`) that Kodi hasn't cached (or whose cached file was
deleted: the helper removes that texture row, which Kodi would otherwise trust and fail
on) is never downloaded by the helper: it asks Kodi's own texture cache to fetch it (by
opening its `image://` form), so a draw of the same URL meanwhile waits for that one
fetch instead of making its own, and the helper reads Kodi's copy (scaled to at most
1920×1080). A served call (a list the
[service serves](../service/serve.md#the-services-own-news)) has it fetched aside:
it asks for every such image at once, prepares its images up to the first of them,
then stops, binding nothing, and is served again once the fetch ends. Any other call
waits for the fetch, up to five seconds.

A server that doesn't answer (a NAS asleep, a connection that hangs) holds up one served
call only: 1.5 seconds for a share, three for a web image. That call and those after it
return without the picture, so a skin's text still shows, and are served again once the
server answers.

A web image that fails to download is asked for again after a minute, as the connection
may be what failed. If it fails again, and its server has sent something since the last
failure, it is left for 15 minutes, so a dead logo costs few requests rather than
holding up every call. Changed art has a new URL, so it is fetched as
usual. An outage counts the same way (the network still waking, a 429 or 503, a
sleeping server): on a device waking from sleep before its network is back, web
images asked for in that time come back on the next serve after a minute, or
sooner if Kodi caches the image itself when it draws it.

"Icon" is just a name for a second image. Use it for anything: a poster, a thumbnail,
or a second copy of the background with a lighter blur.

---

## Parameters

### Per image

Replace `<prefix>` with `clearlogo`, `background` or `icon`.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `<prefix>_url` | image path or URL | — | The image to process. Required for anything to happen to this image. |
| `clearlogo_source` | an infolabel, e.g. `Container(50).ListItem.Art(clearlogo)`; empty to keep `clearlogo_url` | — | Where the logo is read, headers kept, in place of `clearlogo_url` (which still changes the path when the logo changes). Put it before the art URLs; see above for a dialog on top. |
| `icon_source` | an infolabel, e.g. `Container(50).ListItem(0).Art(poster)`; empty to keep `icon_url` | — | As `clearlogo_source`, for `icon_url`. A call with no `icon_darken_label` (left out, or cut off) uses the item's own label as the band label. |
| `background_source` | an infolabel, e.g. `ListItem.EpgEventIcon`; empty to keep `background_url` | — | As `clearlogo_source`, for `background_url`. |
| `<prefix>_var` | a skin variable's name, e.g. `art_background_primary` | — | As `<prefix>_source`, read as `$VAR[<name>]`. A `<prefix>_source` given wins. |
| `clearlogo_crop` | `true`, `false` | `false` | Crop the clearlogo to its visible (non-transparent) area. |
| `clearlogo_fit` | `W,H` | — | The box the cropped logo is drawn in. Sets the height of the `clearlogo_fit_ids` controls to the logo's height in that box, as [reposition](reposition.md)'s `fit`: `round(W × clearlogo_height ÷ clearlogo_width)`, never more than `H`; the width is not changed. It is set before the result is returned, while the container still shows its old items: a logo that blanks while the container updates (`Container(id).IsUpdating`) never draws in the wrong box, but one that keeps the last result's logo draws it in the new box until the call lands. Needs `clearlogo_crop=true`. A superseded call still runs to the end, so nothing is sized when the call aborts, has no crop, or at its end fails the focus guard, has a `visit` that is no longer live, or (with no `focus_ids` and no `target=item`) has focus on another control than when it started (its item then has the property `unsized`, `true`, and a served call is served again by its arrival's next ring, see [serve](../service/serve.md)), or the window it started in (the active window; its info dialog with `target=item` or `dialog=true`) is not topmost when the call ends: another window took over, or a modal dialog is over it, whenever it opened (the busy spinner and a closing dialog included). See also `clearlogo_fit_key`. |
| `clearlogo_fit_key` | `<DBType>:<DBID>` of the call's item, e.g. `$INFO[ListItem.DBType]:$INFO[ListItem.DBID]` | — | Size only if the item (`target`'s, or the window's own with `target=item`) still has this key when the call ends. A `target=item` call has no focus guard, so this is its only item check. Items with no DBType or DBID (keyed `:`) are not told apart. |
| `clearlogo_fit_ids` | control id, or ids separated by commas | — | The controls `clearlogo_fit` sizes, on the window the call started in (see `clearlogo_fit`). |
| `background_blur`, `icon_blur` | `true`, `false` | `false` | Blur the image. |
| `<prefix>_plain` | `true`, `false` | `false` | When no process makes the art (no blur, no crop), return its source URL as the art (`background`, `icon`, `clearlogo`), so a skin that skips the blur still reads one art. |
| `icon_shape` | `true`, `false` | `false` | Measure the icon so the skin can choose its frame: its size and whether its corners are opaque. Measured once per image, then read from the cache. |
| `shader` | a `.glsl` path, `special://` included | — | The Shadertoy shader [`waveform_background`](../script/actions.md#waveform_background) runs, on a `target=player` call with `icon_shape=true`: the helper sets its `#define ACCENT` to the song's `icon_palette_strong` (with `icon_palette=true`; a cover with no colour keeps the shader's own) and `#define COVER_SMALL` to `1.0` or `0.0`, as the `cover_small` property. On a call with `background_darken=true` it also sets `#define DARKEN` to `background_darken` as a fraction (`0.35`). If that or `shader_picture` changes anything while the visualisation window shows, it is reloaded, which stalls Kodi for a tenth of a second or more. A line the shader lacks is left out. |
| `shader_picture` | `background` or `icon` | — | The art of this call that a `shader` reading `iChannel1` draws there. It must be a PNG, as a blur is (Shadertoy reads no other kind here); black for a song without it. |
| `background_blur_radius`, `icon_blur_radius` | whole number | `50` | Blur strength. Applied after the image is scaled down (never up) to cover 480×270, in pixels of that 480×270 box: smaller art blurs in proportion, so it looks the same once Kodi zooms it. Or, when `<prefix>_darken_frame` is passed, in pixels of that frame, which the image is scaled to cover and cropped to (centred). |
| `background_edge_trim`, `icon_edge_trim` | decimal (percent) | `0` | Cut this percentage from each side before blurring. Hides black bars and dark edges. |
| `background_ratio`, `icon_ratio` | decimal | `3` | Contrast ratio the darken, the element on art and the palette aim for (WCAG: 3 for large text and graphics, 4.5 for body text). |

Booleans accept `true`, `1`, `yes` or `on` (any case). Anything else is false.
Transparent art is composited on `ff121217` (Copacetic's `squidink`) before it is
blurred or its darkness is measured. Its colours, for the palette and the clearlogo
colour, come from its opaque pixels only. Transparent means an alpha channel or, in an
image without one, a transparent colour the file declares: a PNG's `tRNS` chunk (alpha
per palette entry, or one RGB or grey value, which Pillow matches against 8-bit pixels
by its low byte) or a GIF's transparent index.

A blurred image is cached by its source, radius, `_edge_trim` and `_darken_frame`:
the same art blurred for two frames is two files, each made once.

### Darken (background and icon)

Replace `<prefix>` with `background` or `icon`. See [Darken](#darken) for what the
values mean.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `<prefix>_darken` | `true`, `false` | `false` | Work out how much to darken the image. |
| `<prefix>_darken_rects` | `x,y,w,h` or `(x,y,w,h),(x,y,w,h),…` | the whole frame | Where your elements sit, in frame coordinates. The element on art and the palette are measured here too. |
| `<prefix>_darken_frame` | `w,h` | `1920,1080` | Size of the frame the rectangles are measured in: the image is scaled to cover it and centred, like `<aspectratio>scale</aspectratio>`. A value that isn't whole numbers (`wide`) makes the call return no art. |
| `<prefix>_darken_source` | ARGB or RGB hex (`fff0efef`, `#f0efef`), or `clearlogo`, each with an optional `:ratio`; comma-separated, one per rectangle | `fff0efef` | Colour of the element in each rectangle, in rectangle order; the last carries on for the rest. `clearlogo` uses the clearlogo's colour (it needs `clearlogo_url` in the same call, else the default is used). `:ratio` gives that rectangle its own contrast target in place of `_ratio`: `clearlogo:1.5,fff0efef` asks less of a logo than of the text under it; with no logo, that rectangle falls back to the default colour at `_ratio`. |
| `<prefix>_darken_surface` | `art`, `blur` | `art` | The image you draw the darken over: the image itself or its blur. The helper measures that one. With `blur` on an image that is not blurred, it measures the image itself. |
| `<prefix>_darken_max` | whole number | none | A cap on the darken: the value returned is never higher. Bright art may then fall short of the ratio. The value is not checked, so keep it between `0` and `100`. |
| `<prefix>_darken_label` | any text | — | The text in the first rectangle; other rectangles are used as passed. Pass the label's whole text box as its rectangle: the helper wraps the label at the box's width as Kodi does (at plain spaces; a no-break space holds) and shrinks the rectangle to the widest line, left edge kept, never widened. Needs `<prefix>_darken_label_font`; without it the rectangles are used as passed. With no `<prefix>_darken_rects`, the label's box is the whole frame. |
| `<prefix>_darken_label_font` | a font name from your `Font.xml`, e.g. `description_l` | — | The font the label is drawn in. The helper reads its file and size from `16x9/Font.xml`, in the fontset the user has picked (else the first), and measures at your skin's own size (frame pixels are skin pixels). `<style>` (e.g. uppercase) is not applied. A name that is not in `Font.xml`, or a font file that can't be read, logs a warning and the rectangles are used as passed. Measurements are cached by the font's file and size, so a new font in `Font.xml`, or another fontset, is measured again. |
| `<prefix>_darken_label_pitch` | whole number, signed | — | The label's line pitch in frame pixels. The rectangle also shrinks to whole lines of this from the side the sign names: negative for text that hangs from the bottom of its box and wraps upward (`-41`), positive for text that starts at the top. At most the box's height in lines. Without it the rectangle keeps its height. |

### Element on art and palette (background and icon)

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `<prefix>_element_colors` | ARGB or RGB hex, comma-separated, e.g. `fff0efef,ff312124` | none | Candidate colours for an element drawn on the image (a label). Turns on [Element on art](#element-on-art). |
| `<prefix>_band_feather` | whole number | `120` | How far the band fades out past its solid core, in frame pixels (see [the band's shape](#element-on-art)). |
| `<prefix>_band_inset` | whole number | `0` | How far inside the label's end, at its top and bottom edges, the tinted band's change starts to fade, in frame pixels (a little later between them, on the band's curve). The fade still ends where the feather does, so it is gentler, not longer; the last characters read a little under the ratio. |
| `<prefix>_palette` | `true`, `false` | `false` | Return the image's [palette](#palette). |
| `<prefix>_palette_ratio` | decimal | none | The palette's own contrast target, e.g. `3` for an accent in large text or graphics. With it, `_palette_darken` is the accent's floor: see [Palette](#palette). |

The rectangles, frame and label in the darken table set where these are measured;
`<prefix>_darken` itself need not be on. The palette's colours come from the smallest
box that holds every rectangle, so they are the colours of the part of the image you
show; with no rectangles that is the part of the image the frame shows.

### Multiart

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `multiart` | an art type, e.g. `fanart`, `poster`, `keyart`, `tvshow.fanart`, or several separated by commas | — | The family to collect. Several types are read in turn and joined into one family, each image once: `thumb,artist.thumb,artist.fanart` gives a playing song's album cover, then its artist's art. `get_extra_multiart` adds nothing to a joined family. |
| `multiart_max` | whole number, `0`–`50` | `15` | Highest number to look for (`fanart1` … `fanart15`). |
| `multiart_first` | an art type, e.g. `thumb`, `fanart`, `fanart4`, `poster7` | — | The image the family opens on: that art of the call's own item (never `multiart_target`'s) goes first, and out of its place later in the family. Only leads a family of two or more images; empty, a skin icon or `thumb://`, it changes nothing. See [Multiart](#multiart). |
| `multiart_target` | container id | — | Read the family, and its TMDB item, from that container's focused item instead of the call's own: a stand-in such as a favourite whose library item another container lists. When the family has more than one image (so the FadeLabel rotates), its first image is also the background, so each slide's blur continues the base's. Focus, position and the FadeLabel's bookkeeping stay the call's own item. |
| `multiart_target_key` | `dbtype:dbid` | — | With `multiart_target`: the item the call is for. If given and the target reads as another item (it hasn't landed yet, or a modal dialog is up), the call returns the held item instead of seeding or clearing. Not given: no check. |
| `get_extra_multiart` | `true`, `false` | `false` | Add TMDB artwork of the same type, after the library artwork. See [Multiart](#multiart). |
| `language` | TMDB language, e.g. `en-US` | add-on setting | Language of the TMDB artwork to add. |
| `type`, `id`, `tmdb_id`, `tvshowid` | | | With `get_extra_multiart`: how the TMDB item is found. See [TMDB lookups](metadata.md#tmdb-lookups). |
| `multiart_fadelabel` | control id | — | A FadeLabel to fill with the family, in display order. See [Multiart in a FadeLabel](#multiart-in-a-fadelabel). |
| `slide_check` | `open` | — | In a `slides` probe's params: a slide binds once Python opens it (its header read, nothing processed) instead of once its `background` is made, so a skin that draws no blur behind its slides needn't ask `background_blur` for one. Without it, a slide binds only with a background. See [Multiart](../service/serve.md#the-services-own-news). |
| `trailer_hold` | `true`, `false` | `false` | With `slides`: while the helper's own trailer request is on its way (`trailer_state` `pending`), no slide binds; once it plays, fails or is reaped, the next slide waits a full dwell, so the art never changes as an autoplay trailer opens. See [Multiart](../service/serve.md#the-services-own-news). |
| `ahead` | `0`–`3` | `0` | Served lists only: how many neighbours' images to make once this row is bound: the next item the way focus came, the one after it, then the one behind. In a grid, where focus came down or up a row: the item on the next row, then the items either side. An item made before is skipped. Each image is read by the art key the item's own came from. |
| `rest` | whole number | `0` | With `ahead`, served lists only: once the row has rested 3 s with nothing playing, make the images of this many more items each way, and of this many items of each of the window's other artwork lists, fetching art Kodi has not cached first. See Rest under [the service's own news](../service/serve.md#the-services-own-news). |

### Other

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `target` | container id, `item` or `player` | — | Container whose focused item this call is for; `item` is the window's own item (an info dialog's); `player` is the playing song (its art is `Player.Art(...)`; a song's `thumb` is its album cover). See [Plugin Helpers](plugin_helpers.md#the-focus-guard). With `player` the guard is the song: pass `song=$INFO[MusicPlayer.DBID],$INFO[MusicPlayer.PlaylistPosition],$INFO[MusicPlayer.Duration]` (its id, which also tells apart the tracks of a CUE sheet, and its place in the queue and length for songs outside the library; a radio stream has none of the three, so two stations are told apart only by their art; not the file or the title, as a stream's path can carry its own `&…=` and a stream's title a `\|`, either of which cuts a plugin URL). A call whose song is no longer playing when it starts or at any step after, or whose window (the visualisation) is no longer the active one, changes nothing; focus plays no part, and `focus_guard` and `identity_labels` are not read. The param also makes Kodi rerun the call for every song, the songs of one album and a call cut short by a skip included. Without it the call checks the song playing as it starts. Give the call its own `prop_key`: a song with no art (a radio stream) empties the `multiart_fadelabel` and clears the window properties below, so nothing of the last song stays. |
| `clean_label` | an infolabel's name, e.g. `ListItem.AddonNews` | — | Read this label's text and return it cleaned of markdown as `ListItem.Property(clean_label)`: `#` headings bold, `-` list lines `•`, line breaks `[CR]`; inline markdown stays as written. The helper reads the label, so its text never has to survive the URL, where a `\|` would end the options. Kodi reruns a path only when it changes, so make the path differ per item (`focus_guard` with `identity_labels` does). Not returned on the held item. |
| `clean_label_color` | a Kodi colour, by name or hex | — | Colour for `clean_label`'s headings. |
| `art_details` | `true`, `false` | `false` | Also return the background picture's details on the same item, as [`art_details`](art_details.md#the-item) serves a picture's: `art_found`, `art_artist`, `art_title` … and `art_path`, `art_pending`, so a slideshow's text lands with its blur in one call. The same rules: the folder's [`details.json`](art_details.md#the-details-file) entry over a kept Wikidata verdict, the verdict read only while the `wikidata` setting is on and the picture may be looked up. A plain plugin call reads kept verdicts only and asks nothing, so it is never pending; a served call asks aside as `art_details` does. The picture is `background_url` as read (`background_source`, `background_var`); a path that isn't a picture gets none, and a held item carries none. An error reading them (a `details.json` or the cache) is logged and costs only the details: the art is still made and returned. Its `art_details` params (`chip_row`, `summary_lines`, `story_bio` …) apply too. |
| `prop_key` | the id of the list this path is in, e.g. `9300` | — | Suffix for the window properties the helper sets, and the list an aborted call reads to hold what it shows, while the call's window is on top (see [Window properties](#window-properties)). Any text that isn't a number works as a suffix only: the hold then uses the properties. |
| `cursor_key` | any text | — | Name of the window property that marks the focused item (`artwork_cursor_<cursor_key>`). See [Is this result for the focused item?](#is-this-result-for-the-focused-item). |
| `hold_key` | any text | — | With `target` and `focus_guard`, for a list with no `cursor_key`: a held call names its position in `artwork_held_<hold_key>` and counts it in `artwork_holds_unstamped`, as below, so only a return to that row serves again. |
| `visit` | any text | — | A value that changes once per focus change. See the same section. A new value also refills the multiart FadeLabel. If passed (even empty) and not equal to `Window(home).Property(artwork_visit)`, the call is a superseded or replayed path (the live one fires anyway) and returns the held item (see [Window properties](#window-properties)). |
| `focus_guard`, `focus_ids`, `identity_labels`, `identity_container` | | | Focus guard. See [Plugin Helpers](plugin_helpers.md#3-guarding-against-fast-scrolls-and-container-moves). |

---

## What you get back

All values are on the helper container's list item, as `ListItem.Art(...)`.

| Art key | When | Value |
|---|---|---|
| `clearlogo` | `clearlogo_crop=true` | Path to the cropped PNG. |
| `clearlogo_width`, `clearlogo_height` | `clearlogo_crop=true` | Size of the cropped logo in pixels. The logo is first scaled down to fit 1600×620, and the crop then to fit 1280×720, the most Kodi's own cached copy would keep. |
| `icon_width`, `icon_height`, `icon_opaque` | `icon_shape=true` | The icon's size in pixels, read from Kodi's texture-cache copy when it has one (the newer, when an image replaced at the same path left Kodi holding both a `.png` and a `.jpg` copy; Kodi scales that to `imageres`, 720 by default, so a larger image can read smaller), and `1` when all four corner pixels are fully opaque, else `0`. |
| `background`, `icon` | `<prefix>_blur=true` | Path to the blurred PNG. It covers 480×270; with `<prefix>_darken_frame` it has that frame's shape but not its pixels: it is stored at the small size it was blurred at (526×296 for a 1404×790 frame at radius 4), and Kodi stretches it if you draw it. |
| `background_blur_radius`, `icon_blur_radius` | `<prefix>_blur=true` | The radius used. |
| `<prefix>_darken` | `<prefix>_darken=true` | How much to darken the image: the exact % black, `0`–`100`. |
| `<prefix>_element_color` | `<prefix>_element_colors` is passed | The candidate colour to draw the element in. |
| `<prefix>_band` | `<prefix>_element_colors` is passed, the image is blurred and a band is needed | PNG to draw behind the element, the size of `<prefix>_darken_frame` (the blur's when it isn't passed), with its own alpha: the blur, or a copy of it with the clashing pixels tinted. Empty when no band is needed. |
| `<prefix>_palette_primary` | `<prefix>_palette=true` | The palette's main colour. |
| `<prefix>_palette_secondary` | `<prefix>_palette=true`, and the image has a colour | A lighter, softer colour of the same hue. Empty for a neutral image. |
| `<prefix>_palette_darken` | `<prefix>_palette=true` | The % black the darken surface needs for `_palette_primary` to read at the ratio; with `<prefix>_palette_ratio`, the accent's floor (see [Palette](#palette)). |
| `<prefix>_palette_logo` | `<prefix>_palette=true`, and the clearlogo has a colour | The clearlogo's hue at the palette's light level. |
| `<prefix>_palette_logo_secondary` | as `_palette_logo` | A lighter, softer colour of the clearlogo's hue, as `_palette_secondary` is of the image's. |
| `<prefix>_palette_logo_darken` | as `_palette_logo` | The % black the darken surface needs for `_palette_logo` to read at the ratio. |
| `<prefix>_palette_strong` | `<prefix>_palette=true`, art with colour | A vivid version of the art's colour (the accent, else the dominant, else its biggest colour family), for light drawn behind a blur, which would wash `_palette_primary` out. |
| `multiart`, `multiart1`, `multiart2` … | `multiart` is passed, and the family has two images or more | The collected family, numbered without gaps. |

The list item also carries some properties; see
[Is this result for the focused item?](#is-this-result-for-the-focused-item),
`clean_label` when that param is passed, and the picture's `art_*` with `art_details`.

## Window properties

The helper also sets these on the home window. With `prop_key`, each name ends in
`_<prop_key>` (for example `background_blur_9300`). With `cursor_key`, it sets them
only while `Window(home).Property(artwork_cursor_<cursor_key>)` still holds the value
it had when the call started: once the cursor has moved on, they would be another
item's or another window's. A window's call (not `dialog=true`, `target=item` or
`target=player`, whose song no dialog answers for) while
an info dialog is open (`movieinformation`, `musicinformation`, `songinformation` or
`addoninformation` visible, its close included) writes none of them and reads no
`multiart` family: Python's container reads can answer for the info dialog's rails,
which share the window's ids. Its art is still returned.
A call whose background is served plain (`background_plain=true`, nothing processed)
publishes no blur: it clears them, or with `dialog=true` or `target=item` leaves them
alone, so an info dialog's blur stays under its rails.

| Property | Value |
|---|---|
| `background_blur` | Path of the blurred background. Cleared when there is none. |
| `background_darken` | The background darken value, % black. Cleared when there is none or it is `0`. |
| `icon_darken` | The icon darken value, % black. Cleared when there is none or it is `0`. |
| `cover_small`, `cover_file` | A `target=player` call with `icon_shape=true` only, set the moment it measures, whatever the cursor: `cover_small` is `True` when the song's icon is under 500 px on its short side or there is none (no art), cleared otherwise; then `cover_file` is the song's `Player.Filenameandpath`, so the skin can tell whose size it is. Not once the song playing is another file or the guard fails, so a late call never stamps the next song. Give only one call per song `icon_shape`, so two calls can't answer differently. |
| `artwork_scope` | The scope the values above were written for: `item` for an info dialog's own item, `player` for the playing song, the `target`, or the cursor's or focused control's id. |
| `artwork_holds` | How many held items (below) have been returned; never suffixed. Append it to the `visit` stamp so the first stamp after a hold is a new visit: a quick return to an item whose call was held, inside the same clock second, would otherwise repeat that call's path, and Kodi fires nothing for an unchanged path. |
| `artwork_held_<cursor_key>` or `artwork_held_<hold_key>`, `artwork_holds_unstamped` | For a hold on a move that stamped no new `visit` (a jump bar), or any hold of a call with `hold_key` and `target` (a list with no cursor, whose container is `target`): the held item's position (its `focus_guard`), then a count of such holds; never suffixed. Only when the focus guard failed because another item was under the cursor (its read, not a fresh one: the cursor may be back already), the call's window is on top, its `visit` is still live, `focus_guard` is a position (no `identity_labels`) and the cursor's container (`artwork_cursor_<cursor_key>`'s scope; with `hold_key`, `target`) is in this window. `hold_key` wins when both are passed. Put the count in the path only while `<container>.CurrentItem` equals the named position: a return to the held item then changes the path, so it serves again, and no other item's path changes. One exception: a later hold names another position while the cursor sits on the named one, so its path drops the count and it serves once more (a quick there-and-back around a held item). A hold under a dialog or with focus elsewhere names nothing, as the new call would be held too. |

Use them when something outside the helper container's window needs the values, or
to keep the last background on screen while the next one is processed.

**Aborted calls hold what the list shows.** A call that stops early (its `visit` is no
longer live, the focus guard fails, or `multiart_target_key` no longer matches) returns
one item whose `background`, `background_darken` and `icon_darken` art are those of
`Container(<prop_key>).ListItem`, with `ListItem.Property(current)` =
`held/<scope>/<prop_key>`, the scope taken from that item's own `current`. The list is
read only when `prop_key` is a number and the call's window is on top. A call takes its
window once (see [Plugin Helpers](plugin_helpers.md#the-focus-guard)): the active
window, or with `target=item` or `dialog=true` its info dialog, whatever menu is over
it. Kodi reads any other text as id 0, the focused container, and a dialog over that
window would answer with its own control of that id. When the list isn't read, or
shows no background (it is empty), the art is these three properties as they stand
and the scope is `artwork_scope`. Kodi replaces a container's items with whatever a
listing returns, so returning nothing would empty the list; the held item keeps its
picture and darken until the next call lands. Its `current` never equals a cursor
value, so currency checks stay false, and it carries no
`previous`, `next` or position properties. The `visit` and focus guard checks come first, so a stale
call returns the held item even with no image URL. A live call with no image URL
still returns nothing.

---

## Darken

Darken tells you how much to dim an image so the elements on it stay readable. It
measures the image; nothing in the image changes. Apply the value in the skin with a
`fadediffuse` animation.

In each rectangle the helper measures the darkest and brightest 10 % of the surface you
darken (`_darken_surface`). For each rectangle it works out the least black that brings
that rectangle's element colour (`_darken_source`) to the ratio (`_ratio`, or the
rectangle's own `:ratio`) against its brightest part. The largest is `<prefix>_darken`,
as one value has to carry every rectangle. An element too dark for any floor to carry
(relative luminance below `0.05 × (ratio − 1)`, `0.1` at 3:1) asks for nothing, and so
does one the rectangle's darkest part already reads against from above (a mid-tone logo
on pale art): darkening would only pull the art down into the element's own tone.

The value is the exact % black for a `fadediffuse` to the grey `255 × (1 − %/100)`.
`fadediffuse` multiplies the encoded colour, so keeping `k` of the grey keeps about
`k^2.2` of the light: pure white art under `fff0efef` needs 47 % at 3:1. Map it to a
ladder of fixed greys in the skin, each row taking the grey of its darker end, so the
ratio still holds:

```xml
<include name="DarkenBackground">
  <animation effect="fadediffuse" end="ffd9d9d9" time="300" condition="Integer.IsGreater(Container(9300).ListItem.Art(background_darken),10) + Integer.IsLessOrEqual(Container(9300).ListItem.Art(background_darken),15)">Conditional</animation>
  <animation effect="fadediffuse" end="ffcccccc" time="300" condition="Integer.IsGreater(Container(9300).ListItem.Art(background_darken),15) + Integer.IsLessOrEqual(Container(9300).ListItem.Art(background_darken),20)">Conditional</animation>
  <!-- … one row per 5 % … -->
</include>
```

```xml
<content>plugin://script.copacetic.helper/?info=artwork&amp;target=50&amp;background_url=$INFO[Container(50).ListItem.Art(fanart)]&amp;background_blur=true&amp;background_darken=true&amp;background_darken_surface=blur&amp;background_darken_rects=(120,660,960,300),(1710,960,90,60)</content>
```

## Element on art

For an element drawn straight on the image (a label over a poster), pass its candidate
colours in `<prefix>_element_colors`. Each candidate is scored against both ends of each
rectangle (its worst ratio), and the first step that works wins:

1. **Nothing.** A candidate reads on the image and the area isn't busy (its own darkest
   and brightest parts are less than the ratio apart). `_band` is empty.
2. **Blur band.** The area is busy, or no candidate reads on the image but one reads on
   its blur. `_band` is the blur, which removes the detail behind the letters.
3. **Tinted band.** No candidate reads on the blur either. For each candidate the helper
   works out how far each pixel of the blur must move to read: under dark text it is
   lightened by adding the same amount to red, green and blue, so it keeps its hue and
   colourfulness (a dark navy becomes a muted light blue, not grey); under light text it
   moves toward the darkest colour of the blur, measured from the top of the highest
   rectangle down. The candidate that changes the rectangles least wins, decided from
   their brightness histogram before any image is made. `_band` is a copy of the blur
   with only the clashing pixels moved: full strength inside the rectangles (narrowed
   to the label), fading out over `_band_feather` frame pixels around them, in the
   band's shape below; `_band_inset` starts the fade that far inside the label's end.

Steps 2 and 3 need the blur. If the image is not blurred, the helper always stops at
step 1 and returns the candidate that reads best, even if it falls short of the ratio.

**The band's shape.** At steps 2 and 3 `_band` is a PNG the size of
`<prefix>_darken_frame` (the blur's when no frame is passed). Its alpha is solid over
each rectangle as the label shrinks it (its widest line, at its lines), and on out
to a superellipse (power 2.5, between an ellipse and a rectangle)
drawn through the rectangle's corners; from there it falls smoothly to 0 on a second
superellipse reaching `_band_feather` further on each side, and is clear everywhere
else. So the band's corners are round and its sides bow: the fade reaches furthest
over the middle of each side, and the solid core reaches a little past it there (in
frame pixels, about 12 for one short line on a poster, 36 for three lines, more on
wider labels: 59 for a full-width panorama). With `_band_inset`, the change's inner
curve runs its right half through the rectangle's corners that far in. Draw it in a
control with the art's own size, position and `<aspectratio>`, through the art's own
diffuse: it then lines up with the art at any screen shape and takes the art's corners,
and needs no mask of its own.

`_element_color` is the winning candidate. The band is a file of its own beside the
blur, so the image control sees a new path; it is cached with the blur and replaced
when the ratio, the candidates, the rectangles, the frame, the label, its font or
pitch, the feather, the inset or the blur change.

## Palette

`<prefix>_palette=true` returns colours in the image's own hue at a fixed relative
luminance (`0.45`), so they keep their colour on any art: the accent when it has colour
(HLS chroma at least `0.15`), else the dominant colour, both taken where the rectangles
sit (see [above](#element-on-art-and-palette-background-and-icon)). With neither, the
image is neutral: `_palette_primary` is `fff0efef`, `_palette_secondary` is empty and
`_palette_darken` is the image's darken. `_palette_logo` is the clearlogo's hue at the
same level, empty when the logo is white, grey or black. The logo's hue is one of its
colour families: its 8-colour palette's swatches with colour (greys, near-blacks and
near-whites left out), joined while their hues lie within about 22°, so shaded letters
count as one colour. Of the families covering 5 % of the logo or more, it is the
biggest whose hue is 30° or more from each of the image's colours with colour (its
accent and dominant), so it stands apart from the art; when none is, the biggest. With
no family that big (a white, grey or black logo with a coloured speck), it is the
logo's dominant colour, so such a logo still gives no `_palette_logo`.
(Spider-Man: Brand New Day: the red letters' family is 45 % against a navy edging's
17 %, but on its red and gold keyart the navy is the one apart.)

Each colour comes with the % black it needs (`_palette_darken`, `_palette_logo_darken`),
at the ratio or at `<prefix>_palette_ratio` when you pass it. Compare them in the skin with
the darken you apply, for example to colour an element in the logo's hue only when
`Integer.IsLessOrEqual(…palette_logo_darken,…background_darken)`.

With `<prefix>_palette_ratio`, `_palette_darken` is instead the accent's floor: the
larger of `<prefix>_darken` and the accent's darken at the palette's ratio, the accent
being the logo's hue when it has a colour (`_palette_logo_darken`), else
`_palette_primary`. A surface darkened to it carries both your elements at the ratio and
the accent, with no comparison. `<prefix>_darken` itself is unchanged.

---

## Multiart

Kodi stores extra artwork as numbered keys: `fanart`, `fanart1`, `fanart2` …
Multiart reads `Art(<type>)` and `Art(<type>1)` to `Art(<type><multiart_max>)` from
the focused item (or `multiart_target`'s), skips the empty ones, and returns them as
`multiart`, `multiart1`, `multiart2` … with no gaps.

`multiart_first=<art type>` opens the family on another image: the call's own item's
art of that type becomes `multiart`, and the same image (the same URL, or a TMDB copy
at another size) is dropped from later in the family. Use it where the layout draws
that art under the FadeLabel, so the first slide matches it and the family fades in
after the first dwell: a favourite's tile shows the favourite's own `thumb`, while its
family comes from `multiart_target`. It only leads a family of two or more images: a
family of one or none is returned as without it, and so is an art that is empty, a
skin icon (`Default…`) or Kodi's `thumb://` placeholder. With `multiart_target`, the
background then blurs this image (see that param).

Because the keys are always the same, your layouts can read `multiart*` and switch
the family with one variable:

```xml
<variable name="MultiartType">
  <value condition="!String.IsEmpty(Container(50).ListItem.Art(keyart1))">keyart</value>
  <value condition="!String.IsEmpty(Container(50).ListItem.Art(poster1))">poster</value>
  <value>fanart</value>
</variable>
```

```xml
<content>plugin://script.copacetic.helper/?info=artwork&amp;target=50&amp;focus_guard=$INFO[Container(50).CurrentItem]&amp;background_url=$INFO[Container(50).ListItem.Art(fanart)]&amp;background_blur=true&amp;multiart=$VAR[MultiartType]&amp;multiart_max=15</content>
```

With `get_extra_multiart=true`, TMDB artwork of the same type is added after the
library artwork:

- Only when the item has its own image of that type, so the first image is always the
  item's (or `multiart_first`'s).
- Without duplicates: a TMDB image already in the library artwork in another size is
  skipped.
- Backdrops (`fanart`, `landscape`) at width 1280 and posters (`poster`, `keyart`) at
  width 780, not TMDB's original size, as each new image downloads the first time it
  shows.
- Only TMDB backdrops of exactly 16:9 at 1920×1080 or larger, and posters of exactly
  2:3 at 1000×1500 or larger: smaller or odd-sized uploads are left out. TMDB's main
  backdrop or poster (`backdrop_path`, `poster_path`) follows the same rule when it is
  in those lists, and stays first when it isn't (a poster in a third language). An item
  cached earlier keeps its lists until it is next fetched from TMDB; *Clear add-on
  cache* applies the rule at once.
- From the TMDB cache only, which [`metadata`](metadata.md#metadata) with
  `tmdb_art=true` fills for the same item and language. An item not cached yet gets its
  library artwork only, and its next serve adds the extras. A serve the helper's
  service runs (a served list, not a plugin call) also fetches a missing or stale item
  from TMDB on a thread of its own, and serves the list again once it lands, if that
  item is still the one focused.
- For movies and TV shows with a TMDB id. Episodes use their show's artwork.
- A `tvshow.` type adds TMDB artwork of the plain type: `tvshow.fanart` adds TMDB
  `fanart`.

### Multiart in a FadeLabel

Pass `multiart_fadelabel=<id>` to load the family into a FadeLabel. Each label is an
image path. Read the label that is showing with `Control.GetLabel(<id>)` and use it
as an image texture to get a slideshow.

- The main image comes first. The rest are shuffled.
- The returned `multiart*` keys stay in library order (library artwork, then TMDB
  artwork). Only the FadeLabel is shuffled.
- A family with fewer than two images is not loaded: the FadeLabel is emptied.
- Refiring for the same item, the same `visit` and the same images leaves a running
  FadeLabel alone. A new item, or a new `visit`, always starts again from its main
  image.

The FadeLabel must be in the serve's window: its dialog's with `dialog=true` or
`target=item`, else the current window. The helper also uses these home window
properties, with `<id>` the FadeLabel id; such a dialog call's seed keys end in
`<id>_<dialog window id>` (`multiart_seed_sig_3400_10120`), as the window under it
fills the same id:

| Property | What it holds |
|---|---|
| `multiart_seed_scope_<id>` | Which container and folder the FadeLabel was last filled for. |
| `multiart_seed_sig_<id>` | Which item and image set it was last filled with. |

A window's call that finishes after its window is no longer the active one (another
window opened meanwhile) writes neither seed key, since the new window may use the
same id. So does a call whose `visit` is no
longer `Window(home).Property(artwork_visit)` (you left the window and came back to
it while the call ran): it leaves the FadeLabel and its keys to the new visit's call.

The focus guard is checked just before the FadeLabel is filled. A call for an item
that is no longer focused never refills it.

---

## `multiart_tiles`

Fills several FadeLabels in an info dialog, one per art type, with the dialog item's
artwork. The FadeLabels take turns: only one changes at a time, in the order you list
them, and each starts on the item's main image unless another FadeLabel already shows
it (see below). Use it for a grid of artwork tiles that should not all change at once.

```xml
<control type="list" id="9401"><!-- hidden helper container; ids are examples -->
  <itemlayout />
  <focusedlayout />
  <content>plugin://script.copacetic.helper/?info=multiart_tiles&amp;tiles=3402:poster,3403:fanart,3404:keyart&amp;multiart_max=15&amp;visit=$INFO[Window(home).Property(infoscreen_gallery_visit)]</content>
</control>
```

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `tiles` | `<id>:<art type>,<id>:<art type>,…` | — | **Required.** Each FadeLabel id and the art family it shows, as for `multiart` above (`fanart`, `poster`, `keyart` …). |
| `multiart_max` | whole number, `0`–`50` | `15` | Highest number to look for in each family. |
| `visit` | any text | — | Must equal `Window(home).Property(infoscreen_gallery_visit)` (see below). |

- The artwork is read from the window's own item (`ListItem.Art(...)`), the item an
  info dialog shows. There is no `target`.
- The FadeLabels must be in the info dialog (as `target=item` takes it, see
  [Plugin Helpers](plugin_helpers.md#the-focus-guard)), or in the topmost dialog or the
  current window when no info dialog is open. The call first waits, up to a second,
  for that dialog to be topmost, and stops if it never is. Give the FadeLabels all the
  same scroll speed and delay.
- Library artwork only; no TMDB artwork is added. The main image comes first and the
  rest are shuffled.
- An image is shown in one FadeLabel where it can be. When several art types hold the
  same image (the same URL, or the same TMDB file in another size), the FadeLabels take
  turns claiming their shuffled images, and the others leave it out. The first
  FadeLabel in `tiles` order keeps a shared main image; a later one starts on an image
  no other FadeLabel holds, or keeps the shared main when none is free.
- With `k` FadeLabels that have more than one image, each image stays for `k` steps,
  and the FadeLabels change one after another. A FadeLabel with one image stays still.
- A FadeLabel whose art type the item does not have is left as it is.
- After the main images are set, the helper compares `visit` with
  `Window(home).Property(infoscreen_gallery_visit)`. If they differ, the other images
  are not added and nothing is returned. Leave out `visit` and that property, or set
  both to the same value.

When it is done, the path returns one list item with
`ListItem.Property(visit)` set to `visit`. Compare it with the property to tell that
the FadeLabels are filled for this visit.

There is no focus guard.

---

## `multiart_family`

Lists one art family of an info dialog's item, one list item per image, so a viewer
can step through it with `Control.Move` (a list wraps round at its ends). Use it for a
full-screen view of a `multiart_tiles` tile.

```xml
<control type="list" id="9402"><!-- hidden helper container; ids are examples -->
  <itemlayout />
  <focusedlayout />
  <content>plugin://script.copacetic.helper/?info=multiart_family&amp;art=poster&amp;multiart_max=15&amp;register=3402</content>
</control>
```

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `art` | an art type, or several joined by `,` | — | **Required.** The family to list, as for `multiart` above. |
| `multiart_max` | whole number, `0`–`50` | `15` | Highest number to look for in the family. |
| `register` | a control id | — | A FadeLabel (a `multiart_tiles` register) whose current image the list opens on. |

- The artwork is read from the window's own item, as `multiart_tiles` reads it, and
  the call waits for the info dialog to be topmost in the same way. Library artwork
  only.
- Each item has the image as `ListItem.Art(multiart)`. The first item is the image
  `Control.GetLabel(<register>)` reads, when the family holds it; the rest follow in
  the family's order, wrapping round, so `Control.Move(<id>,1)` shows the next one.
  Otherwise, or with no `register`, the main image comes first.
- Each item's path names its place in the list, so a reload leaves the list on the
  place it was on. Move the list back to its first item before the path changes.
- An item with one image in the family gets one list item.

There is no focus guard.

---

## Is this result for the focused item?

A plugin call can take a moment. While it runs, focus may move on, and the old result
stays on screen until the new one arrives. These list item properties tell you which
item a result is for, so you can hide results that are out of date.

When the container position is known, the list item carries:

| Property | Value |
|---|---|
| `current` | Which item this result is for (see below). |
| `identity` | The same value as `current`. A served list's bind replaces `current` with the arrival it answers, so readers that compare the item and its visit read `identity`. |
| `current_pos` | The container position (`CurrentItem`) this result is for. |
| `previous`, `next` | `<container>/<position>` of the items either side. Positions wrap around when the container has more than one item. |
| `previous_pos`, `next_pos` | The positions either side, on their own. |

The container is `target` when passed. Without `target`, it is the first `/`
segment of `Window(home).Property(artwork_cursor_<cursor_key>)`, or the id of the
focused control when that property is empty. With `target=item` there is no position,
so none of these properties are set. With `target=player` there is none either, but
`current` (and `identity`) is set, to `player//<file><id>` (the playing file and `MusicPlayer.DBID`): two
calls for the same song carry the same value, so a slide's serve can be matched to the
song's. When a modal dialog is over the window as a container call starts, the
position is not read (Python's reads would answer for the dialog): `current` is then
the cursor property's value as the call started (rule 2 below), the helper writes no
cursor, and the position properties name no position.

### The value of `current`

It uses one format: `<container>/<position>/<dbid>/<visit>`. The container part is
left out when empty. Other parts keep their `/` even when empty.

1. **With `cursor_key` and `visit`**: the helper builds `<container>/<position>/<dbid>/<visit>`
   from the item it ran for, and `current` is that value. If
   `Window(home).Property(artwork_cursor_<cursor_key>)` held a different value when
   the call started, has not changed during the call, and the focus guard still
   passes, the helper also writes the value into that property.
2. **With `cursor_key` but no `visit`**: `current` is the property's value, or
   `<container>/<position>/<dbid>` when the property is empty.
3. **With no `cursor_key`**: `current` is `<container>/<position>/<dbid>`.

To hide out-of-date results, write the same format into the property from the skin,
at the moment focus changes (for example in an `<onfocus>`), and compare:

```xml
<onfocus>SetProperty(artwork_cursor_main,50/$INFO[Container(50).CurrentItem]/$INFO[Container(50).ListItem.DBID]/$INFO[Window(home).Property(artwork_visit)],home)</onfocus>
```

```xml
<expression name="ArtworkIsCurrent">String.IsEqual(Container(9300).ListItem.Property(current),Window(home).Property(artwork_cursor_main))</expression>
```

Writing the property at focus time matters. It is what makes the old result
out of date at once, while the new call is still running. If the skin writes a value
in a different format, the helper replaces it with its own whenever `visit` is
passed.

Set `visit` from `Window(home).Property(artwork_visit)`, and have the skin change
that property once per focus change. The helper compares the two: a call whose
`visit` is not the property's current value only returns the held item, so any other
property here would make every call a held one. Do not put a live clock straight
into the path: the path would change all the time and the helper would keep firing.

---

## Skin contract

The helper reads these when you use the matching parameters:

| What | Used with | Set by |
|---|---|---|
| `Window(home).Property(artwork_cursor_<cursor_key>)` | `cursor_key` | The skin, at focus time. The helper may also write it (see above). |
| A FadeLabel control with id `multiart_fadelabel` in the serve's window: the dialog's for `dialog=true`, else the current window | `multiart_fadelabel` | The skin. |
| `Window(home).Property(artwork_visit)`, changed once per focus change and passed as `visit` | `visit` | The skin. |
| `Window(home).Property(infoscreen_gallery_visit)` | `multiart_tiles` with `visit` | The skin, once each time the dialog shows the artwork. |
| FadeLabel controls with the ids in `tiles`, in the info dialog | `multiart_tiles` | The skin. |
| A FadeLabel control with id `register`, in the info dialog | `multiart_family` with `register` | The skin (or `multiart_tiles`). |
