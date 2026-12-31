# Slideshow

A background slideshow for your skin. Every few seconds the service picks a random
piece of fanart from the library or from a path the user chooses. It blurs it, crops
the item's clearlogo, works out an optional darken value, and stores the results in
window properties. Your skin shows them and owns every transition.

All properties on this page are on the Home window (`10000`).

## When it runs

- The slideshow runs inside the service's [poll loop](index.md#the-poll-loop), so only
  for a skin that opts in, and not while the screensaver is active, the device sleeps
  or the display is off (see [Asleep](index.md#asleep)). The slide on screen stays
  until it resumes.
- The first slide is published as soon as the loop starts, including right after the
  user switches to your skin. After that, a new slide is published each time the
  interval passes. When Kodi starts, the last session's slide usually shows even sooner
  (see [The last session's slide](#the-last-sessions-slide)).
- Whenever the active skin changes, and when the service stops (by
  [its next start](index.md#when-the-active-skin-changes-or-the-service-stops)), every
  property below is cleared. If the new skin opts in, its first slide follows at once.
- When the source settings or the age limit change, the next slide is published at once from the new
  source, unless the slideshow is paused or held; then it waits until it resumes.
- When `slideshow_artwork_params` changes, the current slide's darken is worked out and
  published again on the loop's next pass, up to a second later, not at the next slide,
  or about a tenth of a second after your skin rings `slideshow_params` (see
  [Processing options](#processing-options)).
- The current slide stays for at least 5 seconds after `slideshow_artwork_params`
  changes, or after a pause or hold that a slide came due in, so a window never opens on
  a slide that changes at once.
- The slideshow pauses while a full-screen window is active: `fullscreenvideo`,
  `fullscreengame`, `visualisation` or `slideshow` (Kodi's picture slideshow). Under
  `visualisation` a change of `slideshow_artwork_params` still republishes the
  current slide; under the others it waits until the slideshow resumes.
- It also pauses while `Window(home).Property(slideshow_hold)` is set, so a skin can
  hold it where nothing shows it (Copacetic 2 holds it away from Home when its
  backdrop is plain). Clear the property to let it run again. As under
  `visualisation`, a change of `slideshow_artwork_params` still republishes the
  current slide while it is held.
- The next slide on the interval also waits until a second after the last key, so it
  never lands on a press, and while the condition in
  `Window(home).Property(slideshow_covered)` is true. Set that once to a condition that
  is true where your skin hides the slideshow, such as `Control.IsVisible(5307)`. The
  current slide stays published, and once the wait ends it stays 5 seconds more, as
  after a pause. The first slide and a change of source don't wait.
- [`load_profile`](../script/actions.md#load_profile) clears every property below
  before it switches profile, and no slide is published until the new profile's
  service starts, so a slide of this profile never shows in the next one. If the
  switch fails, the next slide follows at once.

There is no setting to turn it off. If your skin doesn't show the properties, they
have no visible effect.

## Window properties set

| Property | Value | Notes |
|---|---|---|
| `slideshow_fanart` | Path to the original fanart; a typed wrapper (`image://music@…/`, `image://video_…@…/`) stays wrapped | Replaced by each slide. |
| `slideshow_blur` | Path to the blurred fanart (PNG); with `background_plain=true` and no blur, the fanart's own path, as `slideshow_fanart` | Replaced by each slide. |
| `slideshow_darken` | Darken percentage, `0`–`100` | Cleared when the slide has no darken value. Written again, with `slideshow_blur`, when `slideshow_artwork_params` changes. Only set when `slideshow_artwork_params` has `background_darken=true` (see [Processing options](#processing-options)). |
| `slideshow_clearlogo` | Path to the cropped clearlogo (PNG) | Cleared when the item has no `clearlogo` art, or is music and `slideshow_artwork_params` has `music_clearlogo=false`. |
| `slideshow_title` | The item's label | Cleared when the item has no label. |
| `slideshow_clearlogo_a`, `slideshow_clearlogo_b` | As `slideshow_clearlogo`, in alternating slots | Each slide writes one slot and leaves the other holding the slide before. |
| `slideshow_title_a`, `slideshow_title_b` | As `slideshow_title`, in alternating slots | As above. |
| `slideshow_slot` | `a` or `b`: the slot the current slide wrote | Written last, after the slot. |
| `slideshow_empty` | `true` when the last fetch found nothing to show | Cleared by the next published slide. A splash can stop waiting for a first slide when it's set. |

All of them but `slideshow_empty` are written together for each slide. If the source
returns nothing, `slideshow_empty` is set, no new slide is published and the last slide
stays, unless the source itself just changed (a new source or path, the other schedule
taking over, or a path set to None): then every other property above is cleared, so the
old slide doesn't stay on screen. The service's first fetch counts as a change too, so a
source that answers nothing then shows no slide, unless it is showing
[the last session's](#the-last-sessions-slide).

If a slide fails (its fanart can't be opened, or the blur gives nothing), nothing is
published for it and the service tries another fetched item a second later, one item a
second, instead of waiting for the interval. When the last fetched item fails, it waits
for the interval before it fetches again, so a source whose items all fail is tried at
most 20 items per interval. A slide that took a second or more to fail waits a whole
interval from when it failed: a server that doesn't answer holds the first try for five
seconds, in which the service does nothing else, and the next ones not at all until it
answers. The interval also counts from when a fetch of new items ends, so a slow
fetch doesn't shorten the slide, and a fetch that finds nothing is tried again an
interval after it, not at once.

The slots are for a skin that animates the logo out and the next one in: a property a
skin reads can't keep its old value, so the outgoing logo needs its own. Show each
slot while `slideshow_slot` names it, and its `Visible` and `Hidden` animations play
on every slide, with no other trigger (see [Showing the slideshow](#showing-the-slideshow)).

## The last session's slide

The service needs a few seconds after Kodi starts before it can pick a slide (about 3 on
an Nvidia Shield). So that your window has its background straight away, it keeps the
first slide it publishes over Home in `slide.json`, in the profile's own `addon_data`
folder, and publishes it again as its very first step at the next start. The slideshow
carries on from there with another slide, an interval later (30 seconds at most).

The kept slide isn't shown when its blur is gone, or when the skin, the helper or a
built file has changed since, as a rebuild may be due. If the source has changed, the
service replaces it as soon as it can. If the source returns nothing, as from a server
that is still waking up, it stays: the source is asked again every interval (30 seconds
at most), and the first fetch that still finds nothing a minute after the first one
clears every property and deletes the file.

A slide is kept only once the service knows no build is due. It keeps a new one, the
next slide it publishes over Home, after a build, an update of the skin or the helper,
a change of source or age limit, or a [`clear_cache`](../script/actions.md#clear_cache).

## A picture for the next start

The first slide published each time a skin that opts in becomes active (not
[the last session's](#the-last-sessions-slide), shown again) is also saved,
blurred at the default radius, as
`special://masterprofile/addon_data/script.copacetic.helper/splash.jpg`. With
`splash_slide_blur=true` in `slideshow_artwork_params` the slide's own blur is saved
instead, so the splash matches the slideshow's blur and nothing is blurred twice; a
slide served plain (`background_plain`, no blur) still gets the default blur. Only that
first slide is saved: when the skin's params change mid-session (another blur, or
`splash_slide_blur` turned on or off), the splash keeps its old picture until the skin
next becomes active, usually at Kodi's next start. Kodi shows a
skin's startup window before the service runs, so a splash can show the last session's
background there. If the file can't be written, the next slide tries again. The file is
rewritten only when its picture changes, and this profile's cached copy of it is then
dropped. It sits in the master profile's add-on data, so every profile and the login
screen read the same file. The same picture is also saved per profile, as
`.../splash/<profile name>.jpg` (none for a name holding `\ / : * ? " < > |`), so a
splash can show a profile's own last picture, for example while switching into it,
rather than another profile's. Before the first session there is no file, so give the
texture a `fallback`. The login screen's profile pictures are blurred the same way: see
[`bake_profiles`](../script/actions.md#bake_profiles).

```xml
<texture fallback="common/splash.jpg">special://masterprofile/addon_data/script.copacetic.helper/splash.jpg</texture>
```

## Skin settings read

| Name | Kind | Accepted values | Default | What it does |
|---|---|---|---|---|
| `slideshow_source` | Skin string | `global`, `videos`, `movies`, `tvshows`, `artists`, `music`, `custom` | `global` | Where the fanart comes from. |
| `slideshow_path` | Skin string | Any path Kodi can list: folder, playlist, library node, plugin | empty | Used when `slideshow_source` is `custom`. Empty means no slides. |
| `slideshow_interval` | Skin string | Whole number of seconds | `5` | Time between slides. |
| `slideshow_max_age` | Skin string | Whole number | empty | The [age limit](#age-limit), for both schedules. Anything else, such as `off`, sets none. |
| `rating_system` | Skin string | As for [`similar_titles`](../plugins/library.md#similar_titles) | empty | Under an age limit, the country a rating of several goes by. |
| `slideshow2` | Skin setting (bool) | — | off | Turns on a second schedule with its own source. |
| `slideshow2_source` | Skin string | As `slideshow_source` | `global` | Source for the second schedule. |
| `slideshow2_path` | Skin string | As `slideshow_path` | empty | Path for the second schedule. |
| `slideshow_start` | Skin string | Hour `0`–`23`, or `HH:MM` | `6` | Hour the first schedule takes over. Only read when `slideshow2` is on. |
| `slideshow2_start` | Skin string | Hour `0`–`23`, or `HH:MM` | `20` | Hour the second schedule takes over. Only read when `slideshow2` is on. |

Only the hour of `slideshow_start` and `slideshow2_start` is used.

### Sources

| Value | Fanart from |
|---|---|
| `global` | Movies, TV shows and music artists |
| `videos` | Movies and TV shows |
| `movies` | Movies |
| `tvshows` | TV shows |
| `artists`, `music` | Music artists |
| `custom` | The path in `slideshow_path` (or `slideshow2_path`) |

Library sources skip any library that has no content. Items without fanart are
skipped. An item's fanart is picked at random from all its fanart art types, so
extra fanart (`fanart1`, `fanart2` …) and a parent show's or artist's fanart are
included. A movie's set fanart (`set.fanart`) is not. For `custom`, an item's `thumb`
is used when it has no fanart, and a picture file with no art at all, such as one in a
plain folder of pictures, is shown itself. A picture file is one whose name ends in one
of Kodi's picture extensions, less its archive and feed types: `.png`, `.jpg`, `.jpeg`,
`.bmp`, `.gif`, `.ico`, `.tif`, `.tiff`, `.tga`, `.pcx`, `.webp`, `.jp2`, `.apng`,
`.avif`. Pictures in subfolders aren't included.

The service fetches up to 20 random items at a time and doesn't repeat a fanart until
every fetched item has been shown. For a `custom` folder or plugin, it lists 200 random
entries of the path and picks 20 of those that have art, so a folder that also holds
videos, subfolders or other files still fills a batch. A library path (`videodb://`,
`musicdb://`, `library://` or a `.xsp` smart playlist) lists 20, as Kodi looks up each
listed item's art in the library.

### Age limit

With `slideshow_max_age` set, only films and TV shows whose age rating allows that age
are shown: `8` keeps U, G and PG, `13` adds 12A and PG-13. The rating is the library's
own text, read as `max_age` reads it for [Tonight](../plugins/library.md#tonight), so where it
names several (`UK:15 / US:R`) the one for the `rating_system` skin string counts, or the
oldest where none is for it. What has no rating, or one that isn't known, is left out.
That includes music artists and pictures, so a source of only those shows nothing.

The ratings a library uses are read again at most every ten minutes, so a film with a
rating no other film has can take that long to appear. A `custom` path of any kind
lists 200 random entries and keeps those within the limit. A path with nothing within
it is looked at again every minute, or every interval if that is longer.

When the limit or, under one, `rating_system` changes, the slide kept
[from the last session](#the-last-sessions-slide) and
[the splash's picture](#a-picture-for-the-next-start) are deleted at once, also while the
slideshow is paused or held, and the next slides take their place.

### Two schedules

With `slideshow2` on, the second schedule runs from `slideshow2_start` until
`slideshow_start`, and the first schedule runs for the rest of the day. The times can
wrap past midnight. If both hours are the same, only the first schedule runs.

## Processing options

Your skin chooses how the fanart is processed by setting the window property
`slideshow_artwork_params` on the Home window. It is a query string of `background_*`
parameters, the same ones the [artwork plugin](../plugins/artwork.md) takes. It is read
before each slide, so you can change it at any time.

The service also checks it every second, and when your skin rings it (put the ring
after the action that sets the property):

```xml
<onload>NotifyAll(script.copacetic.helper,slideshow_params)</onload>
```

When it has changed, the current slide's `slideshow_darken` and `slideshow_blur` are
worked out again by the new params and written on their own, without waiting for the
interval (the blur is usually the same cached file). The fanart, clearlogo, title and `slideshow_slot` stay as they are, so a
slot's animations don't play. Copacetic uses this to measure for its menu while the
menu shows and for the slide's clearlogo in its idle mode.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `background_blur` | `true` / `false` | `true` | Blur the fanart. With `false` no slides are published, because `slideshow_blur` is the processed image, unless `background_plain` is `true`. |
| `background_plain` | `true` / `false` | `false` | With no blur, publish the fanart itself as `slideshow_blur`. With no darken either, the fanart isn't opened at all. |
| `background_blur_radius` | Whole number of pixels | `50` | Blur strength, in pixels of a 480×270 cover (see the artwork plugin). |
| `background_edge_trim` | Percent per side | `0` | Border to cut away before blurring, to drop black bars. |
| `background_darken` | `true` / `false` | `false` | Work out a darken value. |
| `background_darken_source` | ARGB hex, e.g. `fff0efef`, or `clearlogo`, one per rectangle | `fff0efef` | Colour of the text that sits on the fanart. |
| `background_darken_rects` | One or more `x,y,w,h` rectangles | the whole frame | Areas where text sits. |
| `background_darken_surface` | `art` / `blur` | `art` | Which image the darken is measured on: the fanart or its blur. |
| `background_ratio` | decimal | `3` | Contrast ratio the darken aims for. |
| `splash_slide_blur` | `true` / `false` | `false` | Save the first slide's own blur as the next start's splash (see [A picture for the next start](#a-picture-for-the-next-start)). |
| `music_clearlogo` | `true` / `false` | `true` | With `false`, an artist, album or song is published with no clearlogo, so your skin can show its title instead. |

`background_darken_frame`, `background_darken_max`, `background_darken_label`,
`background_darken_label_font` and `background_darken_label_pitch` work too, as in the
[artwork plugin](../plugins/artwork.md#darken-background-and-icon).
Only the blur and the darken value are published, so `background_element_colors` and
`background_palette` have no effect here.

`background_url` is always set by the service and can't be overridden. The clearlogo
is always cropped and measured; `clearlogo_*` parameters are ignored. A
`background_darken_source` of `clearlogo` uses the colour of the slide's clearlogo;
when the slide has none, that rectangle uses `fff0efef` at `background_ratio`.

Example (from Copacetic, in the Home window):

```xml
<onload>SetProperty(slideshow_artwork_params,"background_blur=true&amp;background_blur_radius=20&amp;background_edge_trim=2&amp;background_darken=true&amp;background_darken_rects=0,480,1920,120&amp;background_ratio=5",home)</onload>
```

Copacetic draws `slideshow_darken` on both the sharp fanart and its blur, so it leaves
`background_darken_surface` at `art`: the sharp image has the brighter highlights, and a
darken that carries the text there carries it on the blur too.

If the property is empty, the fanart is blurred with the default radius and no darken
value is worked out.

## Showing the slideshow

A blurred background with a crossfade between slides. The first image fills in at
once when the window opens. The second, with `background="true"` and a fade time,
handles the crossfade:

```xml
<control type="group">
  <control type="image">
    <visible>!String.IsEmpty(Window(home).Property(slideshow_blur))</visible>
    <aspectratio>scale</aspectratio>
    <texture>$INFO[Window(home).Property(slideshow_blur)]</texture>
  </control>
  <control type="image">
    <visible>!String.IsEmpty(Window(home).Property(slideshow_blur))</visible>
    <aspectratio>scale</aspectratio>
    <texture background="true">$INFO[Window(home).Property(slideshow_blur)]</texture>
    <fadetime>900</fadetime>
  </control>
</control>
```

The sharp fanart, with a clearlogo on top:

```xml
<control type="image">
  <visible>!String.IsEmpty(Window(home).Property(slideshow_fanart))</visible>
  <aspectratio>scale</aspectratio>
  <texture background="true">$INFO[Window(home).Property(slideshow_fanart)]</texture>
  <fadetime>900</fadetime>
</control>
<control type="image">
  <left>120</left>
  <top>860</top>
  <width>600</width>
  <height>160</height>
  <aspectratio aligny="bottom">keep</aspectratio>
  <texture background="true">$INFO[Window(home).Property(slideshow_clearlogo)]</texture>
  <fadetime>900</fadetime>
</control>
```

A clearlogo that animates out as the next one comes in, one group per slot (the
other slot is the same with `b`):

```xml
<control type="group">
  <visible>String.IsEqual(Window(home).Property(slideshow_slot),a)</visible>
  <animation effect="fade" end="0" time="300">Hidden</animation>
  <animation type="Visible">
    <effect type="fade" start="0" end="100" time="600" delay="300" />
    <effect type="slide" start="0,-10" end="0,0" time="225" delay="375" />
  </animation>
  <left>120</left>
  <top>860</top>
  <control type="image">
    <width>600</width>
    <height>160</height>
    <aspectratio aligny="bottom">keep</aspectratio>
    <texture>$INFO[Window(home).Property(slideshow_clearlogo_a)]</texture>
  </control>
</control>
```

Use `slideshow_darken` to darken the image behind text, for example as the alpha of a
black overlay, or in a `$VAR[]` that picks an overlay texture by range.

A variable that prefers the slideshow fanart:

```xml
<variable name="background_fanart">
  <value condition="!String.IsEmpty(Window(home).Property(slideshow_fanart))">$INFO[Window(home).Property(slideshow_fanart)]</value>
</variable>
```
