# Script Actions

The helper runs one-off jobs when the skin calls it with `RunScript`. Each job is an
**action**: play a set of items, move focus, open a settings window, rebuild the
builder output, and so on. Put the call in any action list — `<onclick>`, `<onload>`,
`<onfocus>`, `<onstop>` — and the helper does the work in the background.

```xml
<onclick>RunScript(script.copacetic.helper,action=play_album,id=$INFO[ListItem.DBID])</onclick>
```

## How parameters are read

- The first parameter is always `action=<name>`. An unknown or missing name does
  nothing (a warning goes to the Kodi log).
- Every other parameter is a `key=value` pair, separated by commas. Order does not
  matter. Parameters an action does not use are ignored.
- **Every value arrives as text.** Each action converts what it needs. Where a table
  says `true`, write `true`. Some options also take `True`, or `1`, `yes` and `on`,
  and their row says so; anything else is off.
- An empty infolabel still sends its key. `key=$ESCINFO[ListItem.Label]` (or `$INFO`)
  on an item with no label reaches the action as `key` with an empty value, which is
  not the same as leaving `key` out: `user_trigger=` is off, but no `user_trigger` is
  on.
- Values are URL-decoded, so `%2C` becomes a comma and `%26` becomes `&`. A literal
  `%` followed by two hex digits is decoded too.
- Keys that start with `_` are dropped.
- If an action fails (for example a number parameter that is not a number), the error
  is written to the Kodi log and nothing else happens.

### Commas, quotes and spaces

Kodi splits `RunScript` parameters on commas before the helper sees them. Kodi does
**not** split on commas inside brackets `( )` or inside double quotes, and it removes
spaces at the start and end of each unquoted parameter.

The helper repairs most comma splits itself: a piece with no `=` is joined back on to
the value before it. So `focus_ids=3200,3201` arrives as `3200,3201`. This fails when
the text after a comma contains an `=`. Titles and paths can contain both, so wrap
the **whole** `key=value` pair in double quotes when the value comes from an
infolabel:

```xml
<onfocus>RunScript(script.copacetic.helper,action=play_trailer,"trailer=$INFO[ListItem.Trailer]","item=$INFO[ListItem.Label]")</onfocus>
```

Quote the whole pair (`"key=value"`), not only the value (`key="value"`).

### Running actions from builder controls

Actions can also run inside an open settings window, from a control's `onclick`
with `"type": "runtime_script"`. The `kwargs` there are the same parameters as
below, written as strings. See [Controls → runtime_script vs
custom](../builders/06-controls.md#runtime_script-vs-custom).

## Actions at a glance

| Action | What it does |
|---|---|
| [`art_artist`](#art_artist) | Moves the skin's artist page to another artist, or back to the one before |
| [`art_details_file`](#art_details_file) | Makes a starter `details.json` in a folder of pictures |
| [`art_details_folder`](#art_details_folder) | Marks a folder for art details look-ups on Wikidata, or unmarks it |
| [`art_details_refresh`](#art_details_refresh) | Looks one picture up on Wikidata again |
| [`art_save`](#art_save) | Saves a work on an artist page's gallery rail to Pictures, from Wikimedia Commons |
| [`bake_profiles`](#bake_profiles) | Sets the other profiles' window properties, and blurs each profile's picture again for a login screen and the splash after it |
| [`chapter_focus`](#chapter_focus) | Sets `player_chapter_focus` to one chapter's tick, for a `ranges` control |
| [`check_clashes`](#check_clashes) | Switches off the add-ons the user chose to for clashing with the skin's features, and asks about new ones |
| [`clash_answer`](#clash_answer) | Answers an add-on's clash question ahead of it, as its buttons do |
| [`clean_image_cache`](#clean_image_cache) | Removes this device's cached images no library item uses and nothing showed for 30 days |
| [`clear_api_cache`](#clear_api_cache) | Forgets every saved answer from TMDB, ListenBrainz, Deezer, TheIntroDB, LRCLIB or Wikidata |
| [`clear_art`](#clear_art) | Removes the current artwork of every artist or album in Kodi's list, ready for a refresh |
| [`clear_cache`](#clear_cache) | Deletes the helper's processed artwork, the Commons pictures it fetched and its saved web service answers |
| [`clear_label`](#clear_label) | Empties one or more fadelabel controls |
| [`close_editors`](#close_editors) | Closes the settings windows the service opened |
| [`container_reset`](#container_reset) | Selects a container's first item, or another, without focusing it |
| [`delete_orphans`](#delete_orphans) | Removes builder entries whose parent entry is gone |
| [`dialog_textviewer`](#dialog_textviewer) | Shows an infolabel's text in Kodi's text viewer |
| [`dialog_yesno`](#dialog_yesno) | Asks a yes/no question and runs builtins for the answer |
| [`dynamic_settings_window`](#dynamic_settings_window) | Opens a builder settings window |
| [`ensure_addon`](#ensure_addon) | Installs an add-on if it is missing or switches it on, or opens the settings of one that is on |
| [`focus`](#focus) | Sets focus reliably, optionally selecting an item first |
| [`import_timing`](#import_timing) | Logs the twenty modules a plugin call is slowest to import |
| [`info`](#info) | Replaces the open info dialog with a library item's info |
| [`info_back`](#info_back) | Steps back along the infoscreen trail |
| [`info_swap`](#info_swap) | Reopens the info dialog on an item Kodi swapped into it |
| [`input_setting`](#input_setting) | Opens Kodi's keyboard on an add-on's text setting and saves what is entered |
| [`library_open`](#library_open) | Opens a library window on one movie, TV show, music video or album, by its id |
| [`listenbrainz_test`](#listenbrainz_test) | Checks the ListenBrainz token |
| [`load_profile`](#load_profile) | Switches to another profile, with its own builder output put back first |
| [`lyrics_seek`](#lyrics_seek) | Seeks the playing song to a lyric line |
| [`mark_album`](#mark_album) | Marks every song on an album played or unplayed |
| [`move_pin`](#move_pin) | Moves a pinned speed dial entry up or down |
| [`open_settings`](#open_settings) | Opens an add-on's settings and waits until they close |
| [`pin`](#pin) | Pins a music item to the front of speed dial |
| [`play_album`](#play_album) | Plays an album |
| [`play_album_from_track`](#play_album_from_track) | Plays a song's album, starting at that song |
| [`play_album_resume`](#play_album_resume) | Plays an album, asking first whether to resume a part-heard one at its next track |
| [`play_item`](#play_item) | Plays one library video from its resume point |
| [`play_items`](#play_items) | Plays every item in a container |
| [`play_radio`](#play_radio) | Old name for `start_mix` |
| [`play_random`](#play_random) | Plays a random unwatched movie or episode |
| [`play_trailer`](#play_trailer) | Plays a trailer in a window, with clean-up when focus moves on |
| [`player_stream`](#player_stream) | Steps the playing video's subtitle, audio or video stream, with no notification |
| [`player_stream_refresh`](#player_stream_refresh) | Updates `player_subtitle_kind` after Kodi changed the subtitle itself |
| [`playlist_goto`](#playlist_goto) | Plays the music queue from one of its songs |
| [`queue_select`](#queue_select) | Puts a list of a long music queue's stretch on the playing song |
| [`pvr_manager_back`](#pvr_manager_back) | Kodi's channel manager save question, for Back with unsaved edits |
| [`pvr_smart_select`](#pvr_smart_select) | Kodi's guide "Smart select" for a later programme: record or switch |
| [`rails_reset`](#rails_reset) | Puts an info dialog's rails back at their first item, or one rail on a named item, as their items land |
| [`rate_song`](#rate_song) | Sets a song's user rating |
| [`ready_profile`](#ready_profile) | On the login screen, puts the focused profile's builder output in place ahead of a pick |
| [`rebuild`](#rebuild) | Rebuilds the builder output and reloads the skin |
| [`refresh_cached`](#refresh_cached) | Makes one library item's web answers and cached images come again |
| [`remove_broken_art`](#remove_broken_art) | Removes artwork links that are gone (web images and files) from the library |
| [`reset_clashes`](#reset_clashes) | Switches back on the add-ons switched off for clashing, and asks about each again |
| [`resume_last`](#resume_last) | Carries on with the video played last: resumes it, or plays the next episode |
| [`roll_seed`](#roll_seed) | Writes a fresh random number to a window property, and random genre picks |
| [`save_mix`](#save_mix) | Saves a daily mix's songs as a music playlist |
| [`search_backspace`](#search_backspace) | Rewrites `search_query` from the on-screen keys' log, deletes included |
| [`search_next`](#search_next) | Writes the letters likeliest to follow `search_query` into Home properties, for an on-screen keyboard to offer |
| [`search_speak`](#search_speak) | Search by voice on Android: opens Kodi's keyboard listening and writes what it hears to `search_query` |
| [`seed_keyboard_layout`](#seed_keyboard_layout) | Fills the `keyboard` mapping from a Kodi keyboard layout |
| [`set_edit`](#set_edit) | Writes text into an edit control |
| [`set_kodi_setting`](#set_kodi_setting) | Writes one of Kodi's own settings |
| [`set_runtime_field`](#set_runtime_field) | Writes one field of a builder mapping's entry, and waits for its skin setting |
| [`set_search_query`](#set_search_query) | Copies an edit control's text into a window property |
| [`shuffle`](#shuffle) | Plays an artist, album, genre, year or music playlist, shuffled |
| [`shuffle_artist`](#shuffle_artist) | Plays all of an artist's songs, shuffled |
| [`size_identity`](#size_identity) | Sizes the video OSD's, seek bar dialog's or full-screen info's logo control to the playing item's logo |
| [`skip_segment`](#skip_segment) | Seeks past the intro, recap or credits in play |
| [`start_mix`](#start_mix) | Plays a random mix built around a song, album, artist, genre or year, the songs heard last, or a daily mix card's |
| [`stop_rewatch`](#stop_rewatch) | Hides a TV show's rewatch on this device until its next play |
| [`subtitle_limiter`](#subtitle_limiter) | Switches to a preferred subtitle language |
| [`tmdb_test`](#tmdb_test) | Checks the TMDB token |
| [`toggle_addon`](#toggle_addon) | Enables or disables an add-on |
| [`toggle_setting`](#toggle_setting) | Turns one of the helper's on/off settings over |
| [`toggle_skin_bool`](#toggle_skin_bool) | Turns a skin's on/off setting over and waits until Kodi has |
| [`trailer_fullscreen`](#trailer_fullscreen) | Takes a window's trailer full screen without restarting it |
| [`trailer_return`](#trailer_return) | Reopens the info dialog a full-screen trailer came from |
| [`unpin`](#unpin) | Unpins a speed dial entry |
| [`waveform_background`](#waveform_background) | Makes Waveform (or Shadertoy running a skin's shader) the music visualiser, styled for a blurred background, or switches back |
| [`when_settled`](#when_settled) | Runs builtins once Home has settled after a start, a build or a reload, and any clash question |
| [`wizard`](#wizard) | Runs a skin's wizard: one yes/no question after another, read from a JSON file |

All window properties below are set on the Home window (`Window(home)`), unless the
action lets you choose another window.

## Items the helper adds to the context menu

The helper adds items to Kodi's context menu, most of them for music. They show only while a skin that
[opts in](../service/index.md#opting-in) is active (the service sets
`Window(home).Property(helper_active)` for it), on the items below, and each one runs
the action named. In any other skin they are hidden.

| Item | Shows on | Runs |
|---|---|---|
| Shuffle | Library artists, albums and genres; years in the music library; music playlists (`.xsp`, `.m3u`, `.m3u8`) | [`shuffle`](#shuffle) |
| Start mix | Library songs, artists, albums and genres; years in the music library | [`start_mix`](#start_mix) |
| Like | Library songs rated below `Skin.String(like_threshold)` | [`rate_song`](#rate_song), at the threshold |
| Unlike | Library songs rated at or above `Skin.String(like_threshold)` | [`rate_song`](#rate_song) with `rating=0` |
| Pin to speed dial | Library songs, artists and albums, and music playlists, that are not pinned in [speed dial](../plugins/speed_dial.md) | [`pin`](#pin) |
| Unpin | Library songs, artists and albums, and music playlists, that are pinned in speed dial | [`unpin`](#unpin) |
| Resume | Library albums (not disc or music video album nodes) part-heard past their first track (`album_resume`, below) | [`play_album_resume`](#play_album_resume) with `resume=true` |
| Mark as played | Library albums (not disc or music video album nodes) that aren't played through (`album_played`, below) | [`mark_album`](#mark_album) with `played=true` |
| Mark as unplayed | Library albums (not disc or music video album nodes) that aren't unplayed (`album_unplayed`, below) | [`mark_album`](#mark_album) |
| Stop rewatch | Library TV shows and seasons whose progress bar shows a [rewatch](../plugins/progressbar.md#rewatches) (`rewatch`, below) | [`stop_rewatch`](#stop_rewatch) |
| Refresh cached data | Library films, sets, TV shows, seasons, episodes, music videos, artists, albums and songs | [`refresh_cached`](#refresh_cached) |
| Look up art details | Folders in Pictures, not inside an archive nor a `multipath://` one (a source of several paths), that aren't marked, nor inside a marked one (`art_details_unmarked`, below), while the `wikidata` setting is on | [`art_details_folder`](#art_details_folder) with `mark=true` |
| Stop looking up art details | Folders in Pictures that are marked (`art_details_marked`), while the `wikidata` setting is on | [`art_details_folder`](#art_details_folder) |
| Make details file | Folders in Pictures that hold no `details.json` (`art_details_no_file`), while the `wikidata` setting is on | [`art_details_file`](#art_details_file) |
| Save to Pictures | Works on an [artist page](../plugins/art_details.md#infoart_rail)'s gallery rail (`creator`, below), while the `wikidata` setting is on | [`art_save`](#art_save) |
| Save to… | The same works | [`art_save`](#art_save) with `choose=true` |

Kodi lists the items after its own, in the order of the helper's `addon.xml`: Mark as
played, Mark as unplayed, Stop rewatch, Refresh cached data, the three art details items,
Save to Pictures, Save to…, then Shuffle, Start mix, Like, Unlike, Pin to speed dial, Unpin and Resume. A skin that
draws its own context menu can put the items from Shuffle on first and the others
last.

On [speed dial](../plugins/speed_dial.md) items, Shuffle, Start mix and Unpin come
from the item's own context rows instead, at the top of the menu.

Music playlists are the files in `special://musicplaylists/` and
`special://profile/playlists/music/`. Genres need a genre name. Years are the year
folders under `musicdb://`.

**Like** and **Unlike** need your skin to set `Skin.String(like_threshold)` to a
rating from `1` to `10`. While it is empty or `0`, neither shows.

**Pin to speed dial** and **Unpin** show only in a skin that uses speed dial: one
whose builder templates (`extras/templates/`) or `16x9/` XML name
`info=speed_dial`, for example in a widget's content path. The service checks when
the skin becomes active and again when it is updated, and sets
`Window(home).Property(helper_speed_dial)` for it. A skin that opts in without speed
dial gets the other items only.

**Pin to speed dial** and **Unpin** tell a pinned item by the speed dial window
properties (see [Is this item pinned?](../plugins/speed_dial.md#is-this-item-pinned)),
so they show the right way round in any list, not only in speed dial.

Each item passes the clicked item's database id (the year itself for a year), its
type and its path to the action.

**Look up art details** and **Stop looking up art details** need your skin to serve
[`art_details`](../plugins/art_details.md) for the focused folder, which publishes its
state (`art_details_marked`, `art_details_unmarked`); until it has, neither shows.
**Make details file** needs the same serve, which publishes `art_details_no_file`, and
the `wikidata` setting on: the starter's artist comes from kept matches, which only
look-ups make. The setting is read as the menu opens, so turning it off hides the item
at once.

**Save to Pictures** and **Save to…** show on the items of
[`info=art_rail`](../plugins/art_details.md#infoart_rail) with `kind=gallery`, whose
`creator` property holds the artist's Wikidata id, and whose path starts
`plugin://script.copacetic.helper/art_rail/`; the artists on the other rails have no
`creator`. They pass the item's path, which names the artist and the work. A work
with no English label saves as `Untitled`, its Wikidata id in the folder's
`details.json`.

---

## art_artist

Moves your [artist page](../plugins/art_details.md#the-artist-page) to another artist,
or back. The page reads its artist's Wikidata id from a Home property you name; the
artist shown before joins a Back history in `<prop>_back` (ten at most, oldest
dropped), which a call without `qid` steps back through. Showing the artist already
shown, or Back with no history, does nothing: with `<prop>_back` empty, Back is yours
to close the page. Then your served ring, if you pass one, so the page is served
again for the new artist. The helper's service takes each call's step in turn, so two
quick presses both land; the action only hands it over.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `prop` | a Home window property's name | required | The property holding the page's artist |
| `qid` | an artist's Wikidata id | none | The artist to show; none steps back |
| `ring` | a [served ring](../service/serve.md#from-python), `serve?…` with no `is` | none | Sent once the artist is set |

Open the page by setting the property yourself, its history cleared:

```xml
<onclick>SetProperty(art_artist,$INFO[Container(9000).ListItem.Property(art_artist_qid)],home)</onclick>
<onclick>ClearProperty(art_artist_back,home)</onclick>
<onclick>ActivateWindow(1192)</onclick>
```

**Sets:** `Window(home).Property(<prop>)` and `<prop>_back`.

---

## art_details_file

Makes a starter [`details.json`](../plugins/art_details.md#the-details-file) in a
folder, ready to fill in: the context menu's **Make details file** runs it. Each
picture in the folder (not in its subfolders, which keep files of their own) is listed
by its name with an empty entry, in name order; hidden files (a name starting with
`.`, such as macOS's `._` files) are left out, and so is a name that isn't valid UTF-8
(logged), which JSON can't hold. The artist comes from the pictures' kept matches, as
the serve shows them (no request is sent): when every match names the same artist,
and no picture without a match is named
`Artist - Title` for another artist (one with a `[Q…]` id in its name must give the
artist's whole name, as its id's check wants), its `artist` and `artist_qid` go in `defaults`,
once for the folder; otherwise each matched picture's entry holds its own, so a
picture named for another artist never takes the folder's (its own id's creator check
would test that artist too). A picture with no match kept (none yet, a miss, or never
looked up) has an empty entry.

```json
{
  "version": 1,
  "defaults": {"artist": "Vincent van Gogh", "artist_qid": "Q5582"},
  "files": {
    "Vincent van Gogh - 'Starry Night' (1889).jpg": {},
    "Vincent van Gogh - 'The Olive Trees' (1889).jpg": {}
  }
}
```

A `details.json` already in the folder is never written over, nor read: the toast says
**Already has a details.json**. The file is made only where the folder lists without
one and is there, and one that appears meanwhile (another device) is kept; it is
written whole, as [Save to Pictures](#art_save) writes its id (locally through a
temporary file renamed in; on a share, a part file renamed in). A folder with no
pictures gets no file (**No pictures in this folder**), and one that can't be listed or
written (a share asleep, a read-only source) gets **Couldn't make details.json**,
logged with its traceback. The folder's name is the toast's line. A folder a
[walk](#art_details_folder) can't list (a `multipath://` source, an archive, a UPnP
server or a plugin's folder) is refused, and the path is used without its user name
and password, as Kodi shows it; Kodi's password manager signs in. The new file is read
at the folder's next serve.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `path` | a folder's path | required | The folder |

**Sets:** clears `Window(home).Property(art_details_no_file)` once the folder holds a
file, so the item hides until the folder is served again.

---

## art_details_folder

Marks a folder for [art details](../plugins/art_details.md) look-ups on Wikidata, or
unmarks it. Subfolders follow a marked folder; unmarking one leaves its subfolders' own
marks. The context menu's **Look up art details** and **Stop looking up art details**
run this action.

Once a folder is marked, the action hands it to the helper's service, which walks it:
it looks up the folder's pictures, and those of every folder inside it, a folder at a
time; each picture with no verdict kept (a match or a miss, for the file as it is now)
is matched as if you had rested on it. Only folders whose subfolders are their path
and their names are walked (local, `special://`, `smb://`, `nfs://`, `dav(s)://`,
`ftp://`, `sftp://`): a multi-folder source (`multipath://`), a UPnP server or a
plugin's folder is marked but not walked, so no path is ever made up.

The service runs one walk at a time, on a thread of its own; a folder marked meanwhile
waits its turn (oldest first), kept in `art_details_walks.json` in the helper's
profile folder. A walk never bursts: one picture at a time, each request through the
helper's own queues (one request a second per host, Wikidata's query service, its API
and Wikipedia, shared with every other look-up, an item's details asked back to back, and a 429's hold waited out), and before
each picture it waits, a second at a time, while any queue is booked more than 3
seconds ahead. One walk books a slot at a time, so the picture you rest on meanwhile,
and **Refresh** (which does nothing while a queue is that busy), go next. An artist's
works are asked once and kept, so a folder of one painter costs about two requests a
picture (the painting and its summary). It stops when the folder is unmarked (**Stop
looking up art details**: it leaves the queue), when the `wikidata` setting goes off, or
at Kodi's exit. A walk cut short by Kodi's exit, the setting, a folder Kodi can't list
(a share offline or asleep: Kodi lists it as empty, so an empty listing counts only
when the folder is there), or a picture Wikidata didn't answer stays queued, and the
service walks it again at its next start, kept verdicts skipped. A folder whose walk
leaves a picture unanswered three times (one Wikidata refuses or times out every time)
leaves the queue; that picture is still asked when you rest on it. Nothing shows while
it works; each picture's details show from its next serve.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `path` | a folder's path | required | The folder; a user name and password in it are left out, as Kodi shows the path. A folder inside an archive (`zip://`, `rar://`, `archive://`) is refused: Kodi keeps the inner URL's user details, so its mark would hold a password and never match the path shown |
| `mark` | `true`, anything else | — | `true` marks it; anything else unmarks it |

**Sets:** `Window(home).Property(art_details_marked)`, `art_details_unmarked` and
`art_details_folder`, as the [serve](../plugins/art_details.md#mark-state) does.

---

## art_details_refresh

Looks one picture up on Wikidata again: its kept verdict is dropped and the answers it
came from (the artist's works, the painting, its summary; for an id in brackets, the
work's item and its creator's label) are asked afresh; its
[artist page](../plugins/art_details.md#the-artist-page) is marked stale, for its next
serve to ask again. Then, if you pass one, your served ring, so the focused item is
served again. A press while any of Wikidata's queues is busy (a `429`'s hold over 3
seconds, or other look-ups that far ahead) does nothing: the verdict stays and no ring
is sent, so try again later. Should one turn busy part-way, the action gives up rather
than wait, and the ring's serve looks the picture up again. Nothing is sent
while the `wikidata` setting is off, or for a picture neither in a marked folder nor
given a Wikidata id, nor for a file Kodi doesn't show as a picture. First, whatever
the setting, it starts a forced visit for [details files](../plugins/art_details.md#the-details-file):
each folder's `details.json` is read again at its next serve, changed or not, and the
ring is sent (the queue test above aside).

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `prop` | a Home window property's name | none | The property holding the picture's path, as you pass it to `art_details`; read as written |
| `path` | a picture's path | none | The picture, when you pass it directly (see below) |
| `ring` | a [served ring](../service/serve.md#from-python), `serve?…` with no `is` | none | Sent once the look-up ends |

Pass the path in a property. A `path` param goes through two parsers that change some
names: Kodi's builtin parser takes quotes and commas as its own (`'Madonna'` arrives
without its quotes, so the file isn't found), and the helper URL-decodes script params
(a `%20` in a name becomes a space). Set the property with `$ESCINFO`, which Kodi's
parser hands over whole:

```xml
<onclick>SetProperty(art_details_refresh,$ESCINFO[ListItem.FileNameAndPath],home)</onclick>
<onclick>RunScript(script.copacetic.helper,action=art_details_refresh,prop=art_details_refresh)</onclick>
```

---

## art_save

Saves a work on an [artist page](../plugins/art_details.md#the-artist-page)'s gallery
rail to Pictures: the context menu's **Save to Pictures** and **Save to…** run it. The
picture comes from Wikimedia Commons, 3840 pixels wide (a narrower picture whole), as
a JPEG: one Commons serves in another format (a PNG or TIFF smaller than that) is
converted. The work's title, first inception year and picture are the rail's, its
artist's English name the page's, as kept whatever their age; only one not kept at
all is asked of Wikidata.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `path` | an `art_rail` item's path | required | The work: the path ends in its artist's and its own Wikidata ids |
| `choose` | `true`, anything else | — | `true` asks for the folder and the file's name (**Save to…**) |

- **Save to Pictures** saves without asking, beside the picture the artist page was
  opened from: Kodi's current slide (`Slideshow.Path`, `Slideshow.Filename`), which
  picture info sets as well as the slideshow. Kodi keeps it after picture info closes
  and clears it only when the slideshow closes, so a skin that shows the rail anywhere
  but over picture info or a slideshow saves beside the last picture shown. When that
  picture's folder is named for its own artist (by the file's name or its match: the
  whole name, its last words such as `Munch`, `Van Gogh` or `Bruegel` for Pieter
  Bruegel the Elder, or its words in another order such as `Munch, Edvard`; initials
  written as one word count as spaced ones, so `JMW Turner` is `J. M. W. Turner`), the
  library keeps a folder per artist, so the work goes into its artist's folder beside
  it: the first one named for that artist the same way (two painters sharing a
  surname share its folder), else a new one under the artist's name. The path has no
  user name or password, as Kodi gives none in `Slideshow.Path`; Kodi's password
  manager signs in, as it does for reading the picture. When there is no current
  slide, or that folder can't be made or written (a read-only share, a source Kodi
  can't write, a share whose sign-in isn't in the password manager), it saves into the
  artist's folder under the **Save artworks to** setting (`art_save_folder`), made if
  missing; while the setting is empty, Kodi's folder browser asks for it (writable
  sources: your picture sources and local drives) and the choice is kept; a cancel
  saves nothing (after a failed folder, **Couldn't save the picture**). The picture is
  fetched once, for the first folder without the work; one Commons sends broken is no
  folder's fault, so it ends the save with **Couldn't save the picture**. The file is
  `<Artist> - '<Title>' (<Year>).jpg`, no ` (<Year>)` for a work with no year, and
  `Untitled` as `<Title>` for one with no English label, or none left once made safe
  (below); the work's Wikidata id goes into the folder's
  [`details.json`](../plugins/art_details.md#the-details-file) (below), which tells
  two untitled works apart and matches each back.
- **Save to…** opens Kodi's folder browser inside the current slide's folder (with
  none, at the setting's folder), then the keyboard with that file name, and saves
  into the folder chosen as it is, no artist folder, `.jpg` added. Kodi's browser,
  asked for the `pictures` sources from Python, always adds the local drives beside
  them at its top level (`Dialog::browseSingle`: "always append local drives"; on a
  Mac: Home, Desktop, Volumes and each disk), so it starts in the picture's folder,
  and `..` climbs through its source to that list. The setting stays as it is. A name
  cleared to nothing saves nothing; so does Cancel at the keyboard. Kodi's browser
  hands back the folder it opened at when cancelled, and the same folder when OK is
  pressed there, so Cancel there goes on to the keyboard.

**The id in `details.json`.** Before the picture is fetched, the work's id is merged
into the folder's `details.json` as its file's `qid`, the file made if missing
(`{"version": 1, "files": {"<name>.jpg": {"qid": "<id>"}}}`). A file you wrote by hand
is kept as written: only that file's `qid` is set (in an entry already there for the
same name, case and Unicode form aside), the rest written back unchanged but for its
spacing, whole (a local file through a temporary file renamed in; on a share, a part
file renamed in, the old file set aside until the new one is in where the share won't
rename over it, and put back if that fails). It writes only a file it has read and
parsed; it makes one only where the folder lists without it and is there (a share
that has just woken can say a file isn't there), and keeps one that appears
meanwhile. A `details.json` that can't be read or parsed is left alone. Where the id
can't go in (that, or a folder that won't take the file), it ends the name instead, as
`<Artist> - '<Title>' (<Year>) [<Wikidata id>].jpg`, and the toast says **Saved;
details.json not written**. A name another work already has (two untitled works with
no year) takes the id in its name too. A name with the id in brackets is still read,
as a fallback, so pictures saved before keep their match.

The name is the one [art details](../plugins/art_details.md#the-match) reads. Characters a file name can't hold on Windows or a
network share are left out (`< > : " ? *`, control characters) or become a hyphen
(`/`, `\`, `|`); a quote mark that would be read as quoting the title, and a dash
between spaces in the artist's name, are left out too, so the name reads back as
written. A name ending in a dot or space loses it. An artist's name over 150 bytes
is cut, in the file's name and its folder's alike, so the title keeps about 75 bytes
and `Untitled` always fits whole; an id in brackets still matches it back, the
creator's label cut the same way. Room is kept for the id, so a name that takes it fits. A work of such an artist saved before the cut sits in a folder
under the whole name, where **Already in your pictures** doesn't look. A title too
long for a 255-byte file name (the longest most file systems and shares take) is cut.
Both cuts fall at a word where that keeps more than half of what fits.

**Saving…** shows for a second first, before the folder is read or made, as either can
wait on a sleeping share (with no current slide and an empty setting, the folder
browser follows it); the toasts after it queue. The folder is made next: if it still isn't there (a
share offline, or a folder that can't be made), nothing is fetched. An existing
folder that is read-only fails at the write instead. A file already at that path is
left as it is and nothing is fetched: the toast says **Already in your pictures**. So
does **Save to Pictures** when the folder it saves into holds a JPEG given the work's
id under another title, by `details.json` or ending its name in `[<Wikidata id>]`
(saved under an older label, or as its id before `Untitled`); **Save to…**, which
names its own file, tests that name alone.
Otherwise the download runs, then **Saved to Pictures**, or, should anything fail,
**Couldn't save the picture** and the error with its traceback in Kodi's log. Each
toast's line is the work's title (`Untitled` for one with none). The picture is
written to a part file of its own beside it, named by a short random token
(`<random>.part`, so a name at the length limit still fits), and renamed in only
while the path is still free, so a failure, or a second press saving the same work,
leaves no torn file: the one that finds the file there drops its part and says
**Already in your pictures**.

Kodi reads a folder's files once, when the folder opens, and doesn't watch it. So
after a save, while the Pictures window is active (under any dialogs, such as the
artist page) and lists the folder the work was saved in, or the folder that one is
in (an artist's folder the save may have made; `Container.FolderPath`, compared
without user details), the action runs `Container.Refresh`, which lists the window's
folder again and keeps its selection; the new picture or folder shows without leaving
it. A save anywhere else, or a work already there, refreshes nothing: a relist
cancelled on a slow share sends Kodi back to the window's root.

Once saved, while the `wikidata` setting is on, the file is looked up at once, as a
serve would, and its verdict kept by its path (with no user name or password, as the
slideshow names it) and modification time, so opening it asks nothing. The id is the
match, read by id with no artist search
([the match](../plugins/art_details.md#the-match)): the file's artist is the
creator's own label, so a namesake, or an artist Wikidata doesn't list as a painter,
can't come between, here or on another device. A busy Wikidata queue skips the
look-up: the first serve does it instead. Given its id, the picture is read in any
folder, marked or not.

---

## bake_profiles

Sets the other profiles' window properties for a skin's profile switcher, then blurs
each profile's picture for the login screen.

The window properties are `Window(home).Property(other_profile.N.label)` (the
profile's name) and `Window(home).Property(other_profile.N.thumb)` (its picture), N
from 1, in Kodi's profile order, with the loaded profile left out. Properties past the
last profile are cleared. Pass a label to [`load_profile`](#load_profile) to switch to
that profile.

It blurs each profile's picture (radius 50, through the helper's art cache) into
`special://masterprofile/addon_data/script.copacetic.helper/login/<profile name>.jpg`, the
master profile's add-on data because a login screen runs as the master profile. A
profile gone, renamed or without a picture loses its file, and a profile whose name
holds `\ / : * ? " < > |` gets none. The service does both each time a skin that
[opts in](../service/index.md#opting-in) becomes active (Kodi's start, each login, a
switch into the skin); call it as Kodi's Profiles window closes, so a profile added,
renamed or given a new picture there shows in the switcher at once and on the login
screen at the next logout. Files are rewritten only when they change, and this profile's cached copy
of a changed file is dropped (Kodi rechecks a cached file at most once a day). No
parameters.

The service also writes `.../splash.jpg` from the first slideshow slide of each session,
the same blur, for a splash to show at the next start (see
[Slideshow](../service/slideshow.md#a-picture-for-the-next-start)). A skin reads both by path; a
missing file draws nothing, so pair them with the texture's `fallback`:

```xml
<!-- SettingsProfile.xml -->
<onunload>RunScript(script.copacetic.helper,action=bake_profiles)</onunload>
<!-- the login screen's background: the focused profile's blur, else the last session's -->
<texture fallback="special://masterprofile/addon_data/script.copacetic.helper/splash.jpg">$INFO[Container(52).ListItem.Label,special://masterprofile/addon_data/script.copacetic.helper/login/,.jpg]</texture>
```

---

## chapter_focus

Sets `player_chapter_focus` to the playing video's chapter tick for chapter `chapter`:
the pair from `Player.Chapters` whose end is where that chapter starts. A `ranges`
control with only a right texture on that property draws the one tick, for example to
light the chapter focused in Kodi's bookmarks dialog, whose chapter items carry their
number as `ListItem.Property(chapter)` (1-based, the same n; bookmark items have none,
so call it for chapter items only). Kodi lists no pair for a first chapter that starts
at 0, so that chapter and no playing video empty the property. Clear it yourself when
the list opens: a call still running as it closes can write after its unload.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `chapter` | 1 to `Player.ChapterCount` | required | Kodi's chapter number |

**Sets:**

| Property | Value |
|---|---|
| `player_chapter_focus` | `start,end` percentages ending at the chapter's start; empty without one |
| `player_chapter_focus_number` | The `chapter` it was set for (the helper runs a moment after focus moves, so compare it with the focused item's to hide a tick that lags) |

```xml
<!-- VideoOSDBookmarks.xml: a hidden button in list 11's focused layout, focused on each
     item; the Focus animation holds its onfocus until focus has stayed 150 ms. In an
     onfocus condition a bare ListItem is the window's, so name the list -->
<control type="button">
  <visible allowhiddenfocus="true">false</visible>
  <onfocus condition="!String.IsEmpty(Container(11).ListItem.Property(chapter))">NotifyAll(script.copacetic.helper,chapter_focus?chapter=$INFO[Container(11).ListItem.Property(chapter)])</onfocus>
  <animation effect="slide" end="0,0" time="150" reversible="false">Focus</animation>
</control>
<!-- the tick, while the list has focus and the property is this chapter's -->
<control type="ranges">
  <visible>Control.HasFocus(11) + String.IsEqual(Window(home).Property(player_chapter_focus_number),Container(11).ListItem.Property(chapter))</visible>
  <info>Window(home).Property(player_chapter_focus)</info>
  <righttexture>common/white.png</righttexture>
</control>
```

---

## check_clashes

Once Home settles, asks about each add-on doing a job one of the helper's features
does, while that feature is on, not asked about yet. The service applies the answers:
it switches off each add-on the user chose to switch off while such a feature is on,
and switches one back on once its features are all off. Runs only while a skin that
opts in is active; the service runs it when an add-on needs asking about, each time
one becomes active and when one of those features is turned on or off. See
[Add-ons that clash](../service/index.md#add-ons-that-clash) for the add-ons and
the rules.

No parameters.

```xml
<onclick>RunScript(script.copacetic.helper,action=check_clashes)</onclick>
```

---

## clash_answer

Gives the answer to an add-on's [clash question](#check_clashes) before Home asks it,
for a skin's own question about the same choice, such as a set-up wizard's. The
service applies it as it does a button's: `off=true` switches the add-on off while a
feature it overlaps is on (Switch off), anything else keeps both (Keep both). Turning
the feature off instead (Use … instead) needs no answer: write the feature's setting.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `id` | add-on id | required | The add-on, one of those [that clash](../service/index.md#add-ons-that-clash) |
| `off` | `true` | required | `true` switches it off; anything else keeps both. `1`, `yes` and `on` (any case) count as `true` too |

```xml
<onclick>RunScript(script.copacetic.helper,action=clash_answer,id=service.upnext,off=true)</onclick>
```

---

## clean_image_cache

Kodi keeps a cached copy of every image it shows (special://thumbnails), including
artwork the library no longer uses. This action lists the cached images that no
library item's own artwork points to (song artists and singles included) and that
Kodi hasn't recorded showing for 30 days (it saves use counts in batches), says how
many and how much space they take, and after a yes/no removes them
(`Textures.RemoveTexture`). The cache belongs to the device, so run it on each Kodi; it
doesn't touch the shared library. An image that is needed again is simply cached again
when it next shows (cast photos and add-on images included). Also in the helper's
settings, under *Library*.

No parameters.

```xml
<onclick>RunScript(script.copacetic.helper,action=clean_image_cache)</onclick>
```

---

## clear_api_cache

Asks first, then forgets every saved answer from one web service, so each is fetched
again the next time it is needed. For one item instead, use
[`refresh_cached`](#refresh_cached). Also in the helper's settings, under *Cache*.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `source` | `tmdb`, `listenbrainz`, `deezer`, `theintrodb`, `lrclib`, `wikidata` | required | Which service's answers |

```xml
<onclick>RunScript(script.copacetic.helper,action=clear_api_cache,source=listenbrainz)</onclick>
```

---

## clear_art

Asks first, then removes the current artwork (every art type of its own but covers
embedded in the music files, which a refresh never extracts again; or only the web
images) of every artist or album in Kodi's Artists or Albums list (song artists too when
Kodi's "Show song and album artists" setting is on). Kodi's scan only fills art types an
item doesn't already have, so stale or dead artwork stays until it is removed.
Afterwards refresh them all (Artists or Albums, context menu, *Change information
provider*, *Set for all … shown*, then yes to refreshing them all): art comes back from
the files in each folder first, then from the information provider.

Kodi's `AudioLibrary.SetArtistDetails` saves the whole artist, so each one also loses
its discography and its songs' music video links and their thumbnails (Omega reads
the artist without them before saving) and is marked as scraped; the refresh fills
them again. Each save also refreshes the open window and any music rows, so run it
from a screen without music rows; a large library takes a while. Image files are
not touched. Also in the helper's settings, under *Library*.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `type` | `artists`, `albums` | empty | Which list; empty asks |
| `online_only` | `true`, `false` | empty | `true` removes only web artwork, so new files in the folders take its place on the refresh and only the remaining gaps are filled online; empty asks. `1`, `yes` and `on` count as `true`; any other value as `false` |

```xml
<onclick>RunScript(script.copacetic.helper,action=clear_art,type=artists)</onclick>
```

---

## clear_cache

After a yes/no, deletes the helper's processed artwork (blurred, cropped and text
images) and the Commons pictures it fetched, and resets its artwork lookup database.
The images are kept in
`special://thumbnails/script.copacetic.helper/`, which Kodi draws as they are, with no
second copy in its texture cache; the image folders older versions kept in the
helper's `addon_data` folder are deleted too. It also empties the saved answers from web services
(TMDB, ListenBrainz, Deezer, TheIntroDB, LRCLIB, Wikidata) and the daily mix cards' kept mixes, so they are
worked out again, and the saved text truncations,
then compacts the database file (a damaged one is replaced by an empty one, as it is
whenever the helper reads it). A notification shows how much space was saved.
Images are made again the next time they are needed. The Wikimedia Commons pictures
the helper fetched for artist pages (in that folder's `commons/`) are deleted too, with
the pictures Commons refused lately: each is fetched again the next time a page
shows it ([Pictures from Commons](../plugins/art_details.md#pictures-from-commons)).

The image files go one at a time and their folders stay, so a file the service evicts
(already gone) or Kodi holds open while the clear runs is skipped and the rest still
go. Once the images are gone, the service serves its lists again: those of the window
it served last as soon as it is free (after you close a dialog over it), and every
other window's at its next ring, so blurred, cropped and text images on screen are
made again. The background slideshow moves to its next slide at once. A list the skin
gives Kodi as a plugin path shows its new images when its path next changes: put
`cache_version` in the path to have it change at once
([Artwork](../plugins/artwork.md#plugin-path)).

Each Clear also adds one to a count the helper keeps beside the images
(`cache_version.txt`), once the images are gone and before the lookup database is
emptied, and every artwork blur, crop, band and text mask made after it has the count
in its file name. Kodi doesn't try a file again while a control that failed to load it
stays on screen, so an image made again at its old path could stay blank; at a new
path it loads. One a serve named before the count went up isn't kept in the lookup
database: that serve uses it, and the next Clear deletes it.
Until the first Clear the names carry no count, and a restart keeps it. The count is
published as Home's `cache_version` once the database is emptied.

The lookup database (`_lookup.db`) and the count sit beside the images, so profiles
that share media info, and so share Kodi's Thumbnails folder, share them too; a
profile with its own media info has its own. Older helpers kept both in each
profile's `addon_data` folder. The first time the service starts after the update,
it treats those as a Clear: it empties the image folders, sets the count one higher
than the old one and deletes the old files, so every image is made again once and
the web services' answers are fetched again. A profile that shares the images and
starts later only deletes its own old files.

No parameters.

```xml
<onclick>RunScript(script.copacetic.helper,action=clear_cache)</onclick>
```

---

## clear_label

Empties a **fadelabel** control in the current window. Use it in `<onload>`, so a
window kept in memory does not show its last text for a moment when it opens again. Not
in `<onunload>`: the script runs once the next window is current.

Nothing happens for an id that is not a positive number. Each control must exist in
the current window (the window itself, also while a dialog is open). It only works on
fadelabel controls. Several ids, comma-separated, are emptied in one script run.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `id` | control ids, comma-separated | required | The fadelabels to empty |

```xml
<onload>RunScript(script.copacetic.helper,action=clear_label,id=1500,1501)</onload>
```

---

## close_editors

Closes every settings window the service opened (a
[`dynamic_settings_window`](#dynamic_settings_window) sent as a ring), as Back out of
them would: their changes are kept, and the outermost then rebuilds if there are any.
Send it as a ring too: a `RunScript` can't reach the service's windows. No parameters.

```
NotifyAll(script.copacetic.helper,close_editors)
```

---

## container_reset

Selects a container's first item, or another, in the topmost dialog (else the active
window), with no focus change and no wrap (`ControlList.selectItem`). Kodi restores each
list's last selection when a kept-in-memory window opens again, before `<onload>`; this
puts a list back at the start, or on the playing song. `Control.Move` can't for a panel
with more than one row, since it moves a column at a time and wraps. For a plain list
going to its first item, two `Control.Move`s do it with no script (below).

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `id` | container id | required | The container to reset |
| `item` | 1 and up | `1` | The item to select, counted from 1 as `MusicPlayer.PlaylistPosition` and `CurrentItem` count |

Example: a grid's first item at open.

```xml
<onload condition="Integer.IsGreater(Container(500).CurrentItem,1)">RunScript(script.copacetic.helper,action=container_reset,id=500)</onload>
```

The running service also takes it as a ring, with no interpreter start, as it takes
[`focus`](#through-the-service): the same params joined by `&`. Kodi drops a ring when
no service is listening (at Kodi start, before the service runs), which here only leaves
the list where it was; use the `RunScript` where that matters. Example from Copacetic,
the music OSD's queue grid on the playing song:

```xml
<onload>NotifyAll(script.copacetic.helper,container_reset?id=3220&amp;item=$INFO[MusicPlayer.PlaylistPosition])</onload>
```

A plain list (`list`, `fixedlist`, `wraplist`) needs neither: moving back by its
current position wraps it to its last item, and one more step wraps it to the first.
`Control.Move` acts in the topmost modal dialog, else the active window, as this action
does.

```xml
<onload condition="Integer.IsGreater(Container(4613).CurrentItem,1)">Control.Move(4613,$INFO[Container(4613).CurrentItem,-])</onload>
<onload condition="Integer.IsGreater(Container(4613).CurrentItem,1)">Control.Move(4613,1)</onload>
```

---

## delete_orphans

Removes entries from a builder mapping whose parent entry no longer exists (see
[Runtime State → Parent links](../builders/09-runtime-state.md#parent-links)). If
anything was removed, it rebuilds the builder output, and reloads the skin if that
changed an output file. While a settings window or a [wizard](#wizard) is open, the
rebuild waits until it ends. The rebuild sets [`helper_reloading`](#dynamic_settings_window), so the
skin can cover it.

Mappings without a `parent_mapping` are left alone. The removed entries' own children
go too, in any mapping whose `parent_mapping` is this one (a widget's tabs).

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `child_mapping` | mapping name | required | The mapping to clean |
| `require_parent` | `true` (any case) | off | Also remove entries that have no parent at all |

Inside a settings window, run it as a `runtime_script` control action, not with
`RunScript`. Example from Copacetic's templates:

```json
{ "type": "runtime_script", "action": "delete_orphans", "kwargs": { "child_mapping": "widgets", "require_parent": "true" } }
```

Outside a settings window:

```xml
<onclick>RunScript(script.copacetic.helper,action=delete_orphans,child_mapping=widgets)</onclick>
```

---

## dialog_textviewer

Opens Kodi's text viewer (`DialogTextViewer.xml`) on the text of an infolabel. The
helper reads the label itself, so long text with commas, quotes or `[CR]` never passes
through `RunScript`'s arguments. A bare `ListItem` reads the topmost modal dialog's item
(an info dialog's), else the active window's. Nothing opens when the text is empty.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `heading` | text | required | Dialog heading |
| `label` | an infolabel, without `$INFO[]` | required | The text to show |

```xml
<onclick>RunScript(script.copacetic.helper,action=dialog_textviewer,"heading=$LOCALIZE[24054]",label=ListItem.AddonNews)</onclick>
```

---

## dialog_yesno

Shows a Kodi yes/no dialog, then runs one list of builtins for **Yes** and another for
**No** (No also covers Back).

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `heading` | text | required | Dialog heading |
| `message` | text | required | Dialog text |
| `yes_actions` | builtins separated by `\|` | none | Run in order after **Yes** |
| `no_actions` | builtins separated by `\|` | `Null` | Run in order after **No** |

Commas inside a builtin's brackets are safe — Kodi does not split there.

```xml
<onclick>RunScript(script.copacetic.helper,action=dialog_yesno,heading=Reset view,message=Return this view to its defaults?,yes_actions=Skin.Reset(view_mode)|Notification(Done,View reset))</onclick>
```

---

## dynamic_settings_window

Opens a builder settings window as a dialog. The left-hand list shows the entries of
one mapping; the controls on the right edit the highlighted entry. Every change is
saved at once. The window loads the controls declared for `mapping`, or for `controls`
in its place, plus any from `controls_from`. When the window closes, the builder output is rebuilt if something
changed, and the skin reloads only if that changed an output file. A setting no output
file reads (one only mirrored to a skin setting, say) closes without a reload: see
[On close](../builders/09-runtime-state.md#on-close).

The full window contract — required control ids, management buttons, fixed versus
editable lists and hosting — is in
[Runtime State & Dynamic Editor](../builders/09-runtime-state.md#opening-a-settings-window).

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `mapping` | mapping name | required | The mapping this window edits. Without it, nothing opens. |
| `name` | window file name, without `.xml` | `dynamic_window` | Opens `<name>.xml` from your skin |
| `controls` | mapping names, comma separated | `mapping` | Load these mappings' controls in place of `mapping`'s own. They edit the `mapping` above. |
| `controls_from` | mapping names, comma separated | none | Also load these mappings' controls. They edit the `mapping` above. |
| `item` | a mapping item name | none | List only this mapping item's entries |
| `parent` | an entry's `runtime_id` | none | Show only the children of this entry; new entries get it as their parent |
| `pick_parent` | `true` | off | Ask first which entry of the mapping's `parent_mapping` to edit, in a list of their labels, then open as with that entry's `parent`. Back opens nothing. `1`, `yes` and `on` (any case) count as `true` too |
| `heading` | text or `$LOCALIZE[id]` | none | The heading of `pick_parent`'s list |
| `focus_item` | a mapping item name | first entry | Select the first entry of this mapping item when the window opens |
| `override` | an infolabel's name, such as `Container.FolderPath`, or `all` | none | Edit settings kept for one place instead of the mapping's own rows. With an infolabel, the window lists only `item`'s row for what the infolabel reads now, adding it from `item`'s settings when there is none; if nothing is changed, it is removed again on close. Needs `item`; when the infolabel is empty nothing opens. `all` lists every such row, or says there are none. Reset (414) becomes Remove. See [One place's own settings](../builders/09-runtime-state.md#one-places-own-settings). |
| `override_label` | an infolabel's name, such as `Container.FolderName` | `override`'s value | Names the place in the list: `Kids films • Movies` |
| `ring` | a [served ring](../service/serve.md#the-ring), `serve?…` with no `is` | none | Sent when the window opens and at each row change, or a change to the selected row, with a new token in its `mark` and the window's own id as `window`, so its served lists follow the row. Copacetic's view settings pass `serve?lists=9370:6937&mark=moved_preview&wait=225`. |
| `host` | window name | none | The real window this editor stands in for. If it is no longer active when the script runs (closed during a skin build, say), nothing opens. See [Hosting](../builders/09-runtime-state.md#hosting--binding-an-editor-to-a-real-window). |
| `open_delay` | milliseconds, whole number | `0` | Wait this long before opening, for example until a slide on the host window has ended: Kodi draws nothing while it reads the window's XML, so a slide under way would stop part-way. `host` is checked after the wait. If `host_exit_target` is set by the time the window opens (a press the host took meanwhile), the window closes at once and that window opens, as on any exit. |
| `host_focus` | control id | the list (100) | Control that gets focus when the window opens, with or without `host`. Back on it closes the window. It must be visible and able to take focus when the window opens, as the first action is handled as pressed on it. |
| `first_focus` | control id, or empty | `host_focus` | Control that gets focus when the window opens, in place of `host_focus`, which still takes Back. Empty (an empty `$INFO`) means `host_focus`. The same rules apply: visible and able to take focus at once. |
| `optional_buttons` | `reset`, `close` (lower case, comma separated) or `none` | `reset,close` | The optional buttons your window has: Reset (414) and Close (415). Only these are looked up, as Kodi logs an `EXCEPTION: Non-Existent Control` line for each one it can't find. A button left out does nothing when pressed, even if the window has it. Any other name is ignored. |

### What your window XML must have

| Control | Id | Notes |
|---|---|---|
| List | 100 | Required. Filled automatically. Hide it (`<visible>false</visible>` on the list itself) for a single-list window: Back from a control then closes the window, or goes to `host_focus` first, instead of moving to the list. Pass `first_focus` too, as focus can't land on the hidden list. |
| Textbox or label | 6 | Required. Shows the description of the focused control. |
| Your controls | as declared in the control templates | Missing ones are skipped |
| Add, Move up, Move down, Delete | 410, 411, 412, 413 | Required when a control has `role` `item_picker` or `add_action`. Otherwise never attached, and not hidden for you. |
| Reset, Close | 414, 415 | Optional: name the ones your window has in `optional_buttons`. Back from the list closes too (in a hosted window it goes to `host_focus` first). Reset asks for confirmation first. |
| Colour labels | 420, 421 | Optional hidden labels holding the focused and unfocused colour, read as `Control.GetLabel(420)` and `Control.GetLabel(421)`. Default `FFFFFFFF` and `80FFFFFF`. |

### Window properties

| Property | While the window is open |
|---|---|
| `active_editor_name` | The `name` of the open window. Cleared on close (or set back to the outer window's name for a window opened from inside another). |
| `current_mapping` | The `mapping`. With `parent`, the name becomes `current_mapping_<parent>`. Set back to its earlier value on close: cleared, or the outer window's mapping for a window opened from inside another. |
| `editor_label` | The window's `System.CurrentWindow` label when it opened. Set back to its earlier value on close. |
| `host_exit_target` | You set this (to a window name) to leave a hosted window. The helper clears it. |
| `helper_reloading` | `rebuild` while the builder outputs rebuild on close, then `reload` as the skin reload is sent (also in `rebuild` and `delete_orphans`, in the service's build check on a start, a switch into the skin or a helper restart when it builds, and `reload` alone when the service reloads for a skin update; never while a full-screen window is active: `fullscreenvideo`, `fullscreengame`, `visualisation`, `slideshow`), so the skin can cover both, for example with its splash. The skin clears it, once its window is ready after the reload; the helper clears it only when no reload follows: a failed rebuild, a rebuild on close, in `delete_orphans` or in the service's check that changed no output file (unless the editor's host window was opened again meanwhile, which still reloads), or a dropped or postponed reload. |

On close, `active_editor_name`, `current_mapping` and `editor_label` change only once
the window's close animation has ended (up to a second), so a label reading them
doesn't change as it fades out.

If the list is empty and it is an editable list, the Add dialog opens straight away.
Cancel it and the window closes. An empty fixed list closes at once, unless
`host_focus` is set.

The settings window itself also carries `Window.Property(override)`: `true` when
opened with `override`, so the skin can draw Reset as Remove; `Window.Property(page_changed)`: `true` once
the list's selection has moved to another entry, until focus reaches one of the
controls, `Window.Property(page_locked)`: `true` while the entry has no control
focus can land on, and `Window.Property(page_turning)`: `true` while a refresh that
shows or hides controls writes the labels and those controls, which can straddle a
frame, so the skin can fade the controls out at once and back in after. See [Asking
about the editor from skin XML](../builders/09-runtime-state.md#asking-about-the-editor-from-skin-xml).

Each list item also carries the entry's values as list item properties, for example
`Container(100).ListItem.Property(layout)`.

### Windows opened from inside another

A settings window opened while another is open does not rebuild on close. The
outermost window rebuilds once, when it closes. Hosting only applies to the outermost
window.

Examples from Copacetic:

```xml
<!-- the view settings, opened at the current content type -->
<onclick>RunScript(script.copacetic.helper,action=dynamic_settings_window,name=viewsettings,mapping=content_types,focus_item=$INFO[Container.Content])</onclick>

<!-- this folder's own view settings, then every place's -->
<onclick>RunScript(script.copacetic.helper,action=dynamic_settings_window,name=viewsettings,mapping=content_types,item=$VAR[label_viewmenu_focus_item],override=Container.FolderPath,override_label=Container.FolderName)</onclick>
<onclick>RunScript(script.copacetic.helper,action=dynamic_settings_window,name=viewsettings,mapping=content_types,override=all)</onclick>

<!-- skin settings: SkinSettings.xml hosts the copaceticsettings editor -->
<onload condition="String.IsEmpty(Window(home).Property(active_editor_name))">RunScript(script.copacetic.helper,action=dynamic_settings_window,name=copaceticsettings,mapping=copacetic,host=skinsettings,host_focus=4610)</onload>
```

From a builder control, use `"type": "custom"` for this action, never
`runtime_script`.

---

## ensure_addon

Makes sure an add-on the skin relies on is there and switched on:

- **Not installed:** Kodi's own install runs (`InstallAddon`): it asks first (after the
  master lock's code if one is set) and installs from any repository that offers it,
  with what it needs. The action waits until the add-on is on, or until Kodi's
  dialogs have been gone for 2 seconds. If Kodi hasn't asked within a second, a background
  progress bar (`DialogExtendedProgressBar.xml`) says "Installing add-on..." until it
  does.
- **Installed but switched off:** it is switched on, without asking.
- **Still not on:** a notification names it and says why: no repository offers it
  (Kodi asked nothing, often for want of a connection), it wasn't installed (the user
  said no, or an install failed, for example on something the add-on needs; Kodi
  shows its own error for that), or it couldn't be switched on.
- **Already on, with `settings=true`:** its settings open instead, as
  [`open_settings`](#open_settings) does, and the action returns once they close.
  Without `settings`, nothing happens.

Run from a [settings window](../builders/06-controls.md#onclick) row as a
`runtime_script` onclick, the row redraws once the action returns, so a `label2` that
reads `System.HasAddon(<id>)` or `System.AddonIsEnabled(<id>)` shows the new state.
[`waveform_background`](#waveform_background) uses the same install.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `id` | add-on id | required | The add-on |
| `settings` | `true` | off | Open the settings of one already on. `1`, `yes` and `on` (any case) count as `true` too |

```json
"onclick": { "type": "runtime_script", "action": "ensure_addon", "kwargs": { "id": "plugin.video.youtube", "settings": "true" } }
```

---

## focus

Sets focus to a control and keeps trying, every 20 ms, until focus lands or the time
runs out. Use it where a plain `SetFocus` can be lost, for example straight after a
window opens or a container fills.

It can first select an item in a container: the item whose list item property
matches a value. If no item matches, nothing happens — focus does not move either.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `target` | control id | required | The control to focus |
| `select_container` | container id | none | Container whose selection moves first |
| `select_property` | list item property name | none | Property to compare on each item |
| `select_value` | text | none | Value that identifies the item |
| `from` | control id | none | The control focused when the call was made: if focus has left it by the time the script runs, nothing moves |
| `timeout` | milliseconds | `500` | How long to keep trying |

The three `select_` parameters work only together. Focus already on `target` ends the
call without another `SetFocus`, so a select that focuses it (`select_container` is
`target`) runs the control's focus actions once. If an item above the matched one
showed or hid between the lookup and the select, so the item has moved, it is
selected again after the focus wait, without focusing: the focus actions don't run
again, and a key pressed once the right item is selected isn't undone.

A script starts a moment after the key press (an interpreter start). Pass
`from=$INFO[System.CurrentControlId]`, which Kodi fills in at the press, so that a key
that moves focus to another control meanwhile (Back, Up or Down to another rail, or the
same key's earlier call landing first) isn't undone. A key that moves within the same
control, such as Right along the rail, leaves focus where it was, so the call still
runs.

Example from Copacetic: select a menu item by its `runtime_id`, then focus its
widget list:

```xml
<onclick>RunScript(script.copacetic.helper,action=focus,target=3200,select_container=3000,select_property=runtime_id,select_value=3ad35bab-f50e-5752-be73-c515e4f6b555)</onclick>
```

Left from a widget list onto its own row of a switcher list (3299), unless focus has
moved to another control meanwhile:

```xml
<onleft>RunScript(script.copacetic.helper,action=focus,target=3299,select_container=3299,select_property=runtime_id,select_value=e5694a4a-f591-5dd8-8a1e-65b6c4909091,from=$INFO[System.CurrentControlId])</onleft>
```

### Through the service

A skin that opts in to the builder can ring the running service instead, with the
same params joined by `&`. It skips the interpreter start, so focus moves almost at
once: the service hears a ring within a millisecond
([how](../service/serve.md#how-a-ring-is-heard)). The service runs one ring at a time,
so a repeated key's ring finds focus already moved and, with `from`, moves nothing.

The service takes these actions as rings: `art_artist`, `chapter_focus`,
`close_editors`, `container_reset`, `focus`, `lyrics_seek`, `player_stream_refresh`, `playlist_goto`,
`rate_song`, `search_backspace`, `search_next`, `set_edit`, `set_search_query`,
`size_identity` and `skip_segment`;
and, each on a thread of its own as they can wait on a dialog, a player or the web,
`dynamic_settings_window`, `info`, `info_back`, `info_swap`, `load_profile`,
`play_album_resume`, `play_item`, `play_items`, `play_trailer`, `player_stream`, `queue_select`,
`rails_reset`, `search_speak`, `shuffle`, `start_mix`, `trailer_fullscreen` and `trailer_return`. Any other action needs its
`RunScript`. A settings window opened this way closes if the service stops.

```
NotifyAll(script.copacetic.helper,focus?target=<id>&select_container=<id>&…)
```

Only a service that is running hears it, and Kodi drops a ring nobody hears. So
send it only while `Window(home).Property(helper_active)` is set, which the service
sets as it starts listening and clears before it stops, and the `RunScript` otherwise.
Copacetic rings without that check where a press lost at Kodi start does no harm. A
variable can choose, as Kodi resolves `$VAR` in an action when it runs:

```xml
<variable name="action_switcher_left">
  <value condition="!String.IsEmpty(Window(home).Property(helper_active))">NotifyAll(script.copacetic.helper,focus?target=3299&amp;select_container=3299&amp;select_property=runtime_id&amp;select_value=e5694a4a-f591-5dd8-8a1e-65b6c4909091&amp;from=$INFO[System.CurrentControlId])</value>
  <value>RunScript(script.copacetic.helper,action=focus,target=3299,select_container=3299,select_property=runtime_id,select_value=e5694a4a-f591-5dd8-8a1e-65b6c4909091,from=$INFO[System.CurrentControlId])</value>
</variable>
<onleft>$VAR[action_switcher_left]</onleft>
```

Commas split a builtin's params, so write one inside a value as `%2C`, or put the whole
ring in quotes where an `$INFO` may bring one; an `&` inside a value, as in a `ring`
param, is `%26`.

---

## import_timing

A tool for comparing devices. Times every module a plugin call imports before its
handler runs (`plugin.py`'s imports, then the one handler area its `info` needs, as
the lookup loads it), as a new plugin interpreter loads them, and writes the twenty
slowest to the Kodi log at info level, with a notification once done. Each line gives the module's own time (self),
its time with what it imports (cumulative, as `python -X importtime` counts them), its
name and the module that imported it, under a line with the info, the count, the total
and the Python version:

```
Import timing, info=next_up: 120 modules in 330ms (Python 3.11.9); the 20 slowest by self time (self, cumulative, module, imported by):
    30.4ms     62.0ms  resources.lib.plugin.areas.widgets  < next_up lookup
```

The modules this script loaded for itself are dropped first and loaded again, so they
are timed as a plugin call pays for them; modules Kodi loads in every interpreter
before the add-on's code stay loaded, as they are in a plugin call. Imports inside a
handler's own code are not included: they count in the handler time of the plugin's
[step line](../plugins/plugin_helpers.md#where-a-plugin-calls-time-goes). A C
extension the service has already loaded into Kodi's process (`_sqlite3`) costs less
here than the first time Kodi loaded it, as it does in a plugin call. Times vary from
run to run: run it two or three times.

Also in the helper's settings, under *Troubleshooting → Logs*, shown while *Enable
extra debug logs* is on, timing `next_up`.

| Param | Description |
|---|---|
| `info` | The plugin call to time, by its `info=` (`cast`, `artwork` …). Default `next_up`. |

```xml
<onclick>RunScript(script.copacetic.helper,action=import_timing,info=cast)</onclick>
```

---

## info

Replaces the open info dialog with the info of a library item, for clicks inside an
info dialog: Kodi has no builtin that opens info for another item there. The helper
force-closes the open info dialogs (`movieinformation`, `musicinformation`,
`songinformation` and `addoninformation`) and opens the item's info with `xbmcgui.Dialog().info()`.

Before closing anything, the helper looks up video items and songs in the library.
Albums and artists are opened by their `musicdb://` path without a lookup.

- **The item is the one the dialog shows** (its key is `info_current`): nothing is
  reopened or focused, and `info_hop` is cleared. Handle this case in the skin, for
  example by focusing the tab row, and don't call the action.
- **The item can't be opened** (another type, or a video item or song not in the
  library): nothing is closed, and `info_hop` is cleared.
- **Kodi doesn't open the item** (it declines it, or the user cancels the busy dialog
  while music info loads): when `Dialog().info()` returns and no `<onload>` changed
  `info_stamp` (see [The trail](#the-trail)), the helper clears `info_hop`. The info
  dialogs are already closed by then, so the user is back on the window underneath.
  The closed dialog's `<onunload>` ran while `info_hop` was set, so none of the skin's
  leave steps for a real close ran: run them from a skin timer that starts once
  `info_hop` is empty with no info dialog visible.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `dbtype` | `movie`, `tvshow`, `episode`, `musicvideo`, `set`, `artist`, `album`, `song` | required | The item's `ListItem.DBType`. Any other value can't be opened. |
| `dbid` | database id | required | The item's `ListItem.DBID` |

Seasons can't be opened this way (Python can't set a season's show and season ids),
so browse to a season instead.

In this example, `3200` is a list in the info dialog, and the skin has already handled
the dialog's own item. A `focus` param from an older skin is ignored.

```xml
<onclick condition="Integer.IsGreater(Container(3200).ListItem.DBID,0) + String.IsEmpty(Window(home).Property(info_hop))">SetProperty(info_hop,forward,home)</onclick>
<onclick condition="Integer.IsGreater(Container(3200).ListItem.DBID,0) + String.IsEmpty(Window(home).Property(info_hop)) + !String.IsEmpty(Window(home).Property(helper_active))">NotifyAll(script.copacetic.helper,info?dbtype=$INFO[ListItem.DBType]&amp;dbid=$INFO[ListItem.DBID])</onclick>
<onclick condition="Integer.IsGreater(Container(3200).ListItem.DBID,0) + String.IsEmpty(Window(home).Property(info_hop)) + String.IsEmpty(Window(home).Property(helper_active))">RunScript(script.copacetic.helper,action=info,"dbtype=$INFO[ListItem.DBType]","dbid=$INFO[ListItem.DBID]")</onclick>
```

### The trail

The skin keeps a trail of the items shown, as home window properties, so Back can
step back through them. Keys are `<dbtype>:<dbid>`.

| Property | Value | Written by |
|---|---|---|
| `info_current` | Key of the item showing | the skin, in the info dialogs' `<onload>` |
| `info_trail` | Keys of the items before it, newest first, joined by `\|`, each with `@` and the page it was left on before it, if the skin names one (`@plot\|album:12`) | pushed by the skin's `<onload>`, popped by `info_back` |
| `info_page` | The page named before the key `info_back` is showing; empty if it names none | `info_back`, for the skin's `<onload>` to open on and clear |
| `info_stamp` | `1-` or `2-` and the time, new for every open | the skin, in the info dialogs' `<onload>` |
| `info_hop` | `forward` or `back` while a hop runs; `fullscreen` while the dialog is closed for its trailer's full screen | the skin, before `info` or `info_back`; the [metadata plugin](../plugins/metadata.md#in-an-info-dialog-targetitem) before `info_swap`; `info_swap`; going full screen (see [`trailer_fullscreen`](#trailer_fullscreen)); cleared by `<onload>` |

The skin's `<onunload>` clears `info_current` and `info_trail` only while `info_hop`
is empty, so a hop keeps the trail. The helper reads `info_stamp` before it opens an
item and again once that dialog closes: unchanged, Kodi never opened the item (see
above). A reopen of the same item (`trailer_return`, `info_swap`'s fallback) leaves
`info_current` as it was, so only the stamp tells. In a skin that never sets
`info_stamp`, the helper tests `info_current` against the item's key instead, which
misses a declined reopen of the same item. Kodi reads every `<onload>` condition
before it runs any row, so only one of the two `info_stamp` rows below runs. The time
keeps the stamp new when one `Dialog().info()` call opens the dialog twice (Manage >
Refresh, say), which brings the prefix back; only three opens in one second could
repeat a stamp.

Example (from Copacetic), in both info dialogs:

```xml
<onload condition="!String.IsEmpty(Window(home).Property(info_current)) + [String.IsEmpty(Window(home).Property(info_hop)) | String.IsEqual(Window(home).Property(info_hop),forward)]">SetProperty(info_trail,$INFO[Window(home).Property(info_current)]$INFO[Window(home).Property(info_trail),|,],home)</onload>
<onload>SetProperty(info_current,$VAR[info_key],home)</onload>
<onload condition="String.StartsWith(Window(home).Property(info_stamp),1)">SetProperty(info_stamp,2-$INFO[System.Time(hh:mm:ss)],home)</onload>
<onload condition="!String.StartsWith(Window(home).Property(info_stamp),1)">SetProperty(info_stamp,1-$INFO[System.Time(hh:mm:ss)],home)</onload>
<onload>ClearProperty(info_hop,home)</onload>
<onunload condition="String.IsEmpty(Window(home).Property(info_hop))">ClearProperty(info_current,home)</onunload>
<onunload condition="String.IsEmpty(Window(home).Property(info_hop))">ClearProperty(info_trail,home)</onunload>

<!-- the item's key; empty for an item outside the library -->
<variable name="info_key">
  <value condition="Integer.IsGreater(ListItem.DBID,0)">$INFO[ListItem.DBType]:$INFO[ListItem.DBID]</value>
</variable>
```

---

## info_back

Steps back to the item shown before this one. It reads `info_current` and
`info_trail`, takes the newest key in the trail that names another item and can be
opened, writes the older keys back to `info_trail` and the key's page, if it has
one, to `info_page`, and shows that item, as
[`info`](#info) does. Keys it skips (seasons, the current item, video items or songs
no longer in the library) are dropped. When there is none, it clears `info_hop` and
closes the info dialogs, so the dialog's `<onunload>` clears the trail. No
parameters.

```xml
<onback condition="!String.IsEmpty(Window(home).Property(info_trail)) + String.IsEmpty(Window(home).Property(info_hop))">SetProperty(info_hop,back,home)</onback>
<onback condition="!String.IsEmpty(Window(home).Property(info_trail)) + String.IsEmpty(Window(home).Property(info_hop)) + !String.IsEmpty(Window(home).Property(helper_active))">NotifyAll(script.copacetic.helper,info_back)</onback>
<onback condition="!String.IsEmpty(Window(home).Property(info_trail)) + String.IsEmpty(Window(home).Property(info_hop)) + String.IsEmpty(Window(home).Property(helper_active))">RunScript(script.copacetic.helper,action=info_back)</onback>
```

Copacetic puts these on a control in the dialog, with a third `<onback>` that moves
focus to another control, so Kodi doesn't close the dialog as well.

---

## info_swap

Reopens the info dialog on an item that Kodi swapped into it. Kodi's own
**Information** item in a list's context menu can change the item an open info dialog
shows without opening the dialog again, so its `<onload>` does not run and the trail
misses the item. `info_swap` turns that into a normal hop, as [`info`](#info) does.

You don't need to call it yourself. The [metadata
plugin](../plugins/metadata.md#in-an-info-dialog-targetitem) runs it, with `info_hop`
set to `forward`, when its path has `target=item`.

- **The item can be opened:** the info dialogs are closed and the item's info opens.
- **It can't** (a season, or an item not in the library): the dialog reopens on the
  item it showed before (`info_current`) instead, with `info_hop` set to `back`.
- **Neither can be opened:** `info_hop` is cleared and the info dialogs close.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `key` | `<dbtype>:<dbid>` | required | The item Kodi swapped in |

```xml
<onclick>RunScript(script.copacetic.helper,action=info_swap,key=movie:42)</onclick>
```

---

## input_setting

Opens Kodi's keyboard filled with an add-on's text setting, such as an API token, and
saves what is entered. Cancelled, or left empty, the setting stays as it was; to empty
it, use the add-on's own settings.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `id` | add-on id | required | The add-on whose setting it is |
| `setting` | setting id | required | The text setting, e.g. `tmdb_access_token` |
| `heading` | text | required | The keyboard's heading; `$LOCALIZE[id]` is expanded |

```xml
<onclick>RunScript(script.copacetic.helper,action=input_setting,id=script.copacetic.helper,setting=tmdb_access_token,heading=TMDB token)</onclick>
```

---

## library_open

Opens the Videos or Music window on a listing of one title. Kodi has no by-id path
that lists a single TV show, music video or album (nor a movie on Omega: `?movieid=`
works from Piers), so the listing matches the title's name in a smart playlist
(`?xsp=`). A skin can't build that path safely:
`$ESCINFO` only quotes, so an `&` in the name cuts the path and a `+` turns into a
space. The helper reads the name from the library and URL-encodes the playlist.

For a movie, TV show or music video the playlist also matches the year when the
library knows it, so two titles with the same name from different years aren't both
listed. An album's year can come from the date its year rule doesn't read, so an
album matches its album artists instead, each by name: a *Greatest Hits* lists only
albums credited to that artist (two of the artist's own with one name still both
show; an untagged album matches by name only). Once the title is found,
the helper runs the `onfound` builtins, closes every dialog (Kodi refuses
`ActivateWindow` while a modal dialog is open), then replaces the listing with
`Container.Update` if the window is showing, or opens it with `ActivateWindow`. The
listing is sorted by sort title.

An id that isn't in the library, or a lookup that fails, runs only the `onmissing`
builtins: an open dialog stays as it is and `onfound` doesn't run. A second call while one is still
under way does nothing, so a second press during the lookup can't open another title.
If the dialog closes or another opens during the lookup (Back, even mid-fade), the
helper does nothing, so that press isn't overridden.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `dbtype` | `movie`, `tvshow`, `musicvideo`, `album` | required | The title's `ListItem.DBType` |
| `dbid` | database id | required | The title's `ListItem.DBID` |
| `focus` | control id | none | A control to focus once the listing has loaded |
| `onfound` | builtins, separated by `\|` | none | Run once the title is found, before the dialogs close |
| `onmissing` | builtins, separated by `\|` | none | Run when the lookup finds nothing (the title left the library, or the lookup failed); not when the open is cancelled |
| `replace` | `true` | off | With the window already showing, the listing replaces its history (`Container.Update(…,replace)`), dropping the old listings: Back climbs the library tree from the new listing |

The action runs after the rest of the click, so leave `Dialog.Close` out of the
click: closing the dialog there leaves the window behind it taking keys during the
lookup. A skin step that needs the new listing goes in `focus`, and one that should
only happen when the title opens (state the window it lands on reads) goes in
`onfound`, not in another `<onclick>`. In this example, a property tells the info
dialog's next load that it was opened from a rail, and control `6001` in the Videos
and Music windows opens the info of the listing's first item:

```xml
<onclick>RunScript(script.copacetic.helper,action=library_open,dbtype=$INFO[ListItem.DBType],dbid=$INFO[ListItem.DBID],focus=6001,onfound=SetProperty(OpenedFromRail,true))</onclick>
```

---

## listenbrainz_test

Checks the ListenBrainz user token set in the helper's settings with ListenBrainz's
`/1/validate-token`. A notification says whether the token works or the request
failed. With no token set, ListenBrainz is off, and the notification says so.

No parameters.

```xml
<onclick>RunScript(script.copacetic.helper,action=listenbrainz_test)</onclick>
```

---

## load_profile

Switches to another Kodi profile, for a skin's own profile switcher. Kodi asks for the
profile's lock code first if it has one. Use it in place of Kodi's `LoadProfile`
builtin: in a skin that [opts in](../service/index.md#opting-in), the new profile then
starts without rebuilding the builder output.

Each time the builder output is built, the helper keeps a copy of the files in the
profile's own add-on data. Before the switch, `load_profile` puts the other profile's
copy into the skin, so Kodi loads that profile's files at once. It does so only when
the copy is complete and was built by this skin, helper version and templates;
otherwise the new profile builds its own at start-up, as usual.

In order, it:

1. sets `Window(home).Property(helper_profile_switching)` to `true` and clears the
   [slideshow](../service/slideshow.md) properties, so no slide of this profile shows
   in the next one;
2. in a skin that opts in, puts the other profile's copy of the output files in place;
3. if `held` is passed, waits two frames, so a cover the skin shows while that property
   is set is on screen before the load freezes the picture;
4. runs `LoadProfile(<name>,prompt)` and waits until Kodi has loaded the profile, or
   given up (the code was cancelled or wrong). For the first 3 seconds it also sends
   empty packets to Kodi's own event server (its port on this device), which saves up to
   a second as Kodi stops it.

The new profile's service clears `helper_profile_switching` when it starts. If the
profile didn't change, the helper puts this profile's own output files back, clears
the `held` property (if passed) and clears `helper_profile_switching`. While
`helper_profile_switching` is set the service shows no new slide and doesn't check
the output files; a cancelled switch gets a new slide at once.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `name` | profile name, as Kodi shows it | the value of `held` | The profile to load |
| `held` | window property name | none | A Home window property your skin sets before the call, for example to cover the screen during the switch. The helper clears it if the switch fails. On a successful switch it is left to your skin. |

The other profiles' names and pictures are in `other_profile.N.label` and
`other_profile.N.thumb` (see [`bake_profiles`](#bake_profiles)). Example, the first
item of a profile switcher:

```xml
<item>
  <label>$INFO[Window(home).Property(other_profile.1.label)]</label>
  <icon>$INFO[Window(home).Property(other_profile.1.thumb)]</icon>
  <onclick>SetProperty(profile_switch,$ESCINFO[Window(home).Property(other_profile.1.label)],home)</onclick>
  <onclick>NotifyAll(script.copacetic.helper,load_profile?held=profile_switch)</onclick>
  <visible>!String.IsEmpty(Window(home).Property(other_profile.1.label))</visible>
</item>
```

The ring (`NotifyAll`) runs it in the service, which is about a second sooner on an
Android TV box than `RunScript`. While `helper_active` is empty, use
`RunScript(script.copacetic.helper,action=load_profile,held=profile_switch)`.

---

## lyrics_seek

Seeks the playing song to a lyric line: OK on a line of the
[`info=lyrics`](../service/player.md#lyrics) list. Pass the line's `time`. A line at
0 seeks to the start. The service's lists follow on its next pass.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `time` | Milliseconds | required | Where to seek to |

```xml
<onclick>NotifyAll(script.copacetic.helper,lyrics_seek?time=$INFO[ListItem.Property(time)])</onclick>
```

---

## mark_album

Marks every song on a library album played or unplayed, as Kodi's own *Mark as
watched* does for videos. Played: each song's play count becomes at least 1 and its
last played becomes now, so the album counts as heard through in the
[progress bar](../plugins/progressbar.md#albums) and moves up Kodi's recently played
albums. Unplayed: each song's play count becomes 0. Kodi keeps a song's last played
when its play count is cleared (`CMusicDatabase::UpdateSong`), so the progress bar
reads a song as heard only with a play count.

The context menu's **Mark as played** and **Mark as unplayed** items run this action.
Each shows on a library album (not a disc node, nor a music video album node, whose id
is a video library id) unless the album is already so: the
[progress bar serve](../plugins/progressbar.md#albums) writes the focused album's id
to `album_played` or `album_unplayed`, and the item compares it with
`ListItem.DBID`. Where that serve doesn't run, both show.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `id` | album database id | `ListItem.DBID` | The album to mark |
| `played` | `true`, anything else | — | `true` marks it played; anything else, unplayed |

Each song write is a full rewrite of its row and an `AudioLibrary.OnUpdate`, so a long
album costs a moment and Home refreshes its widgets once per song.

**Sets:** `Window(home).Property(album_played)` and `album_unplayed` (the album's id,
or cleared), and clears `album_resume`. The service then sets `progress_version` once for the songs' updates
([On song updates](../service/index.md#on-song-updates)), which a skin puts in its
progress bar URL to have the bar served again.

---

## move_pin

Moves a pinned [speed dial](../plugins/speed_dial.md) entry up or down among the
pinned entries. It stops at the top and bottom. Pinned speed dial items already carry
**Move up** (except the first) and **Move down** (except the last) in their context
menu, which run this action.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `type` | `album`, `artist`, `song`, anything else | none | The entry's type. Anything else means a playlist. |
| `id` | database id | none | The album, artist or song |
| `path` | playlist path | none | The playlist, for a playlist entry |
| `offset` | whole number | `1` | How many places to move. Negative moves up. |

Nothing happens if the entry is not pinned (an error goes to the Kodi log).

```xml
<onclick>RunScript(script.copacetic.helper,action=move_pin,type=album,id=$INFO[ListItem.DBID],offset=-1)</onclick>
```

---

## open_settings

Opens an add-on's settings dialog and returns only once it closes (Kodi's
`Addon.OpenSettings` builtin returns at once). Run from a
[settings window](../builders/06-controls.md#onclick) row as a `runtime_script`
onclick, the row then redraws after the dialog closes, so a `label2` or description
that reads one of those settings (`Addon.SettingStr(<id>,<setting>)`) shows the new
value straight away. The add-on must be installed and enabled.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `id` | add-on id | required | The add-on whose settings open |

```json
"onclick": { "type": "runtime_script", "action": "open_settings", "kwargs": { "id": "script.copacetic.helper" } }
```

---

## pin

Pins an album, artist, song or music playlist to the front of
[speed dial](../plugins/speed_dial.md). Pinning an entry that is already pinned moves
it to the front. An album with only one song is pinned as that song (see
[What is in the list](../plugins/speed_dial.md#what-is-in-the-list)), and unpinning
either unpins it. The context menu's **Pin to speed dial** item runs this action.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `type` | `album`, `artist`, `song`, anything else | none | The entry's type. Anything else means a playlist. |
| `id` | database id | none | The album, artist or song |
| `path` | playlist path | none | The playlist, for a playlist entry |

```xml
<onclick>RunScript(script.copacetic.helper,action=pin,type=$INFO[ListItem.DBType],id=$INFO[ListItem.DBID])</onclick>
```

---

## play_album

Clears the playlists and plays an album from the music library, in order.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `id` | album database id | none | The album. Missing, `0` or not a number: nothing happens, and the playlists are left as they are. |

```xml
<onclick>RunScript(script.copacetic.helper,action=play_album,id=$INFO[ListItem.DBID])</onclick>
```

---

## play_album_from_track

Clears the playlists, queues the song's whole album in disc and track order, and
starts playing at that song. Kodi's shuffle is turned off, so the album plays in
order. If the song is not in the library, nothing changes: what was playing carries
on. The album is added to the [speed dial](../plugins/speed_dial.md) recent list.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `id` | song database id | required | The song to start from |

```xml
<onclick>RunScript(script.copacetic.helper,action=play_album_from_track,id=$INFO[ListItem.DBID])</onclick>
```

---

## play_album_resume

Plays a library album in disc and track order, as Kodi's own **Play** does, but picks
up a part-heard album where it was left. When the album is
[part-heard](../plugins/progressbar.md#albums) and its
[resume point](../plugins/progressbar.md#albums) is past the first track, it first
asks, with the menu Kodi uses to resume a video
(`CVideoPlayActionProcessorBase::ChoosePlayOrResume`): **Resume from track 6** (on an
album of more than one disc, **Resume from disc 2, track 6**) or **Play from
beginning**. Otherwise it plays from the start without asking. Cancelling the menu
plays nothing. Like [`play_album_from_track`](#play_album_from_track), it clears the
playlists, turns Kodi's shuffle off and adds the album to the
[speed dial](../plugins/speed_dial.md) recent list. The album is read with the
progress bar's one `AudioLibrary.GetSongs` call (with `file` added).

The context menu's **Resume** item runs this action with `resume=true`. It shows on a
library album (not a disc node, nor a music video album node) whose resume point is
past its first track: the [progress bar serve](../plugins/progressbar.md#albums)
writes the focused album's id to `album_resume`, and the item compares it with
`ListItem.DBID`. Where that serve doesn't run, it never shows.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `id` | album database id | required | The album. Not in the library, or no songs: nothing happens. |
| `album_days` | whole number | `14` | How far back a song's play counts, as the progress bar's [`album_days`](../plugins/progressbar.md#albums): give the same value. |
| `resume` | `true`, anything else | — | `true` resumes at the next track without asking |
| `close` | a dialog's name | — | A dialog to close as it starts playing (not on a cancelled menu), as Kodi's own **Play** closes its info dialog |

```xml
<onclick>RunScript(script.copacetic.helper,action=play_album_resume,id=$INFO[ListItem.DBID],album_days=14,close=musicinformation)</onclick>
```

---

## play_item

Plays one library movie, episode or music video, from its resume point if it has one,
in place of whatever is playing. Kodi makes it the only item in the video playlist, so
[Play next](../service/playnext.md) queues on from an episode. Started over JSON-RPC,
it keeps a full-screen video full screen (a list's own click goes through `PlayMedia`,
which leaves full screen first).

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `type` | `movie`, `episode`, `musicvideo` | required | The item's library type |
| `id` | library id | required | The item's database id |

Example from Copacetic, a rail in the video OSD:

```xml
<onclick>RunScript(script.copacetic.helper,action=play_item,type=episode,id=$INFO[Container(3254).ListItem.DBID])</onclick>
```

---

## play_items

Clears the playlists, queues every item in a container and starts playing. In party
mode it turns party mode off first, as it would otherwise refill the queue.

- With `type=music`, every item is queued by its path (`ListItem.FileNameAndPath`) in
  the music playlist, with its `ListItem.Title` as its label. Items with no path are
  left out. A library song
  (`ListItem.DBType` `song`) also carries its `ListItem.DBID`, so a
  [`rate_song`](#rate_song) on it while it plays shows straight away.
- Otherwise the items go in the video playlist. Library movies, episodes and music
  videos are queued by database id. Other items are queued by their path.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `id` | container id | required | The container to play |
| `method` | `from_here`, `shuffle` | none | `from_here` starts at the selected item and plays to the end. `shuffle` plays the whole container shuffled. Anything else plays the whole container in order. |
| `type` | `music` | video | `music` uses the music playlist. Anything else uses the video playlist. |
| `select` | container id | none | With `type=music`: a list of the music queue (`playlistmusic://`) to select the new queue's first song in, once that list has refetched (up to 3 s). Kodi keeps a refetched list's selection by path, which can be a later song. |

Example from Copacetic:

```xml
<onclick>RunScript(script.copacetic.helper,action=play_items,id=3201,type=music,method=from_here)</onclick>
```

---

## play_radio

The old name for [`start_mix`](#start_mix), kept so older skins still work. It takes
the same parameters. Without `type`, it starts a mix from a song.

```xml
<onclick>RunScript(script.copacetic.helper,action=play_radio,id=$INFO[ListItem.DBID])</onclick>
```

---

## play_random

Plays one random unwatched library movie or episode (specials left out), through
[`play_item`](#play_item), so a part-watched one resumes. A skin can offer it as a
"Play something random" shortcut. With nothing unwatched, a toast says
**Nothing unwatched to play**.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `type` | `movie`, `episode` | `movie` | What to pick |
| `folders` | path fragments split on `;` | none | Picks only videos whose path holds one of them, as the [library rows' `folders`](../plugins/library.md) do |
| `folders_mode` | `hide` | none | `hide` leaves those folders out instead |

Example from Copacetic, a menu shortcut that keeps to a profile's Home row folders:

```xml
<onclick>RunScript(script.copacetic.helper,action=play_random,type=movie,"folders=$INFO[Skin.String(library_folders)]",folders_mode=$INFO[Skin.String(library_folders_mode)])</onclick>
```

---

## play_trailer

Plays a trailer without switching to full screen, so the skin can show it inside a
window (a `videowindow` control). If a skin that
[opts in](../service/index.md#opting-in) is active, the helper's background service then
watches it:

- If focus moves to another item, before or during playback, the trailer is paused
  and hidden instead of stopped.
- A trailer that reaches its last 2 seconds is paused and hidden too, so it never
  ends on its own.
- A paused, hidden trailer is rewound to the start, then stopped once it has been
  hidden for 7 seconds with no input for 7 seconds, and no new request waiting. So
  Kodi never marks a trailer as watched.
- A request that never starts is dropped after 10 seconds.
- A request for the trailer already playing for the same `item` and `window` does
  nothing, so it plays on instead of restarting.
- A request made while a modal dialog is up (busy spinners aside) does nothing, so a
  request the skin made just before a dialog opened can't play under it. It clears
  `trailer_played_item` if that names its `item`, or whatever it holds when
  `trailer_info` read empty (the passed `item` then went through `RunScript`'s parsing,
  so it can differ from a stamp written with `$ESCINFO`), so the item can ask again on
  its next focus or listing refresh (closing the dialog alone doesn't refocus it). The
  info dialog's own trailer (`window=infoscreen`) is exempt.
- A request for an item focus has already left (by `focus_ids`, `item` and
  `source_prefix`, as when playback starts) does nothing and clears
  `trailer_played_item` the same way: the script takes a moment to start.
- A `plugin://` trailer whose add-on isn't enabled does nothing, as Kodi would offer
  to install the add-on over the view. Only a request with `fullscreen` set to `true`
  (or `1`, `yes`, `on`), such as a press, goes ahead and lets Kodi ask.
- If the user starts a film or song while the trailer is still on its way, that
  plays instead (a film full screen) and the request is dropped.
- With `viewport`, the service zooms the video to fill that area.
- With `measure`, the helper measures a YouTube trailer's painted-in black bars from
  YouTube's still frames, so the zoom fits that trailer rather than the film's file.
- With `zoom=ladder`, the zoom is left to your skin: the helper publishes two zoom
  steps for animations on your `videowindow` and sets Kodi's view mode to normal.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `trailer` | path or `plugin://` URL | required, or `trailer_info` | The trailer to play. Empty does nothing, but clears `trailer_played_item` when `trailer_info` read empty too, so the item can ask again. |
| `trailer_info` | an info label, such as `Container(50).ListItem.Trailer` | none | Read the trailer from this info label; when it reads a value it wins over `trailer`. Kodi's `RunScript` takes a `\` before a `\` or `"` as an escape, so `"trailer=$INFO[…]"` loses one from a UNC path (`\\NAS\…`) or a name with `"`, and the helper %-decodes every param; read here, the path arrives whole. It is read when the action runs, a moment after the skin's `<onfocus>`, from the topmost dialog as `$INFO` is: a busy dialog opened since then, or focus moved to an item with no trailer, makes it read empty, so pass `trailer` (and `item`) as well, which are used then. |
| `item` | text | none | The focused item's label when the request was made. If the item under `source_prefix` has a different label when playback starts, the trailer is treated as out of date. |
| `item_info` | an info label, such as `Container(50).ListItem.Label` | none | Read `item` from this info label, with `trailer_info`: only when `trailer_info` reads a value, so the trailer and the label are both read or both passed and name one item. Name the item of the container `trailer_info` reads. It is read first, so focus moving between the two reads gives the old label, and the service finds the trailer out of date. With `item_info` given, a request whose `trailer_info` read empty and whose passed `item` is empty (a lone `"` in the skin's tokens can lose it) does nothing and clears `trailer_played_item`, as with no item the trailer could never be found out of date. |
| `focus_ids` | control ids, comma separated | none | If none of these has focus when playback starts, the trailer is treated as out of date |
| `source_prefix` | container id, or an infolabel prefix such as `Container(50).ListItem` | none | Where to read the current item's label for the `item` check. A plain number means `Container(<id>).ListItem`. |
| `viewport` | `WxH`, in skin coordinates, with a lower-case `x` | none | Size of the area the trailer is shown in. Turns on zoom to fill it. Not checked: see [Zoom](../service/trailers.md#zoom). |
| `window` | text | none | The window or page the trailer plays in, stored in `trailer_window` so the skin can show it only there. |
| `fullscreen` | `true`, `false` | `false` | `true` (or `1`, `yes`, `on`) takes the trailer full screen as soon as it starts, as [`trailer_fullscreen`](#trailer_fullscreen) does. Each request sets this again, so a full-screen request that never started can't carry over to the next trailer. |
| `measure` | `true`, `false` | `false` | `true` (or `1`, `yes`, `on`) measures a YouTube trailer's black bars from three still frames on `i.ytimg.com`, after the trailer is requested, and keeps the answer per video. Use it with `viewport`. Without it the helper asks YouTube's picture server for nothing. See [Zoom](../service/trailers.md#zoom). |
| `zoom` | `ladder`, or empty | empty | Empty zooms with Kodi's `Player.SetViewMode`. `ladder` publishes `trailer_zoom_coarse` and `trailer_zoom_fine` instead, for zoom animations on your `videowindow`, because Kodi's own zoom doesn't reach an inset video on Android's Surface renderer (NVIDIA Shield). Use it with `viewport`. See [Zoom ladder](../service/trailers.md#zoom-ladder). |

**Sets** (while the trailer request is live):

| Property | Value |
|---|---|
| `trailer_state` | `pending` when requested. The service changes it to `playing`, `fullscreen`, or `orphaned` once paused and hidden. Cleared when playback stops. |
| `trailer_item` | What `item_info` read when `trailer_info` read a value, else the `item` param |
| `trailer_focus_ids`, `trailer_source`, `trailer_viewport`, `trailer_window`, `trailer_fullscreen`, `trailer_zoom` | The values passed (`trailer_zoom` from `zoom`) |
| `trailer_request` | What `trailer_info` read, else the `trailer` param |
| `trailer_source_ar`, `trailer_matte_ar`, `trailer_content_ar`, `trailer_zoom_coarse`, `trailer_zoom_fine` | Cleared; see [Zoom](../service/trailers.md#zoom) |
| `trailer_flight`, `trailer_pending_since` | The trailer and the time it was handed to Kodi; only when no earlier trailer is still resolving or opening, else it waits for the service to start it. A request for the trailer still resolving sets only `trailer_pending_since` again, so its 10 seconds count from the new request |

For example, show your `videowindow` only while
`String.IsEqual(Window(home).Property(trailer_state),playing)`.

Example from Copacetic (simplified). The whole `key=value` pairs are quoted because
titles and paths can contain commas. The helper reads the trailer and the label itself
(`trailer_info`, `item_info`), and falls back to the values passed. Those two go last:
a `"` in a title or path, or a path ending in `\`, leaves the quote open, and Kodi then
joins every later token into that one.

```xml
<onfocus>RunScript(script.copacetic.helper,action=play_trailer,trailer_info=Container(3200).ListItem.Trailer,item_info=Container(3200).ListItem.Label,"focus_ids=3200,3201",source_prefix=3200,viewport=1920x1080,measure=true,zoom=ladder,"trailer=$INFO[Container(3200).ListItem.Trailer]","item=$INFO[Container(3200).ListItem.Label]")</onfocus>
```

---

## player_stream

Changes the playing video's subtitle, audio or video stream, for buttons in the video
OSD. It sets the stream directly, so Kodi shows no notification, as its own
`NextSubtitle`, `AudioNextLanguage` and `VideoNextStream` actions do.

- **Audio or video:** steps to the next stream, and from the last back to the first.
  With one stream, nothing happens. When the selected subtitle is forced, shown or
  hidden, Kodi swaps it for the new audio language's forced subtitle and shows or hides
  it without telling anyone, so after every audio step the action waits about a second
  and updates `player_subtitle_kind` (not if Kodi is shutting down meanwhile). Pass the
  Subtitles button's `lang` and `kind` on the Audio button too, so the update can read
  `missing`.
- **Subtitles with `lang`:** turns the preferred stream on, or off if it is already
  showing. If another stream is showing, it switches to the preferred one. The
  preferred stream is the first in that language of the type `kind` asks for. When
  there is none, it takes the other type below. When there is none of either, it
  turns subtitles off (if they are showing) and sets `player_subtitle_kind` to
  `missing`, so the skin can say there are no preferred subtitles. With several
  languages (`eng|jpn`), each press steps to the next language's preferred stream, in
  the order given, skipping a language with none, then off; `missing` only when none
  of them has one.

  | `kind` | Looks for, in order |
  |---|---|
  | `full` | full, then hearing impaired |
  | `impaired` | hearing impaired, then full |
  | `forced` | forced only |

- **Subtitles without `lang`:** each stream in turn, then off. From off, it starts at
  the first stream.

From off, when the stream it turns on is the one Kodi keeps selected while subtitles
are hidden, the action only shows it, as Kodi's own *Show subtitles* does, so the
current line appears at once. Not for an item played through an inputstream add-on
(its `inputstream` property, other than `inputstream.ffmpeg`) or a PVR item: their
demuxer may stop reading a hidden subtitle and showing it doesn't restart it, so
those select the stream as before. Selecting a subtitle stream reopens it: Kodi then reads
its lines from where its demuxer has got to, up to 8 seconds ahead of the picture
(`VideoPlayerVideo.cpp`, `SetMaxTimeSize(8.0)`), so a switch to another stream shows
nothing until playback catches up.

A subtitle's type comes from its flags (`isforced`, `isimpaired` in JSON-RPC), then from
words in its name: `forced` is forced, unless `non` or `not` comes straight before it
(`Non-Forced`, `Not forced`; `Forced (non-English parts)` stays forced); `SDH`, `CC` or `HI` is hearing impaired. Anything else is full.
A stream whose name says `commentary` (`Director's Commentary`) is never the preferred
one, whatever its type, so a commentary listed first doesn't win; it is still one of
the streams stepped through without `lang`.

A subtitle file next to the video carries only the forced flag, so name a hearing
impaired file with `sdh` or `cc` (`Film.en.sdh.srt`). Avoid `hi` there: it is also
Hindi's language code, and Kodi reads the words from the end, so `Film.en.hi.srt` is a
Hindi subtitle. `hi` works only before the language (`Film.hi.en.srt`).

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `type` | `subtitle`, `audio`, `video` | required | The stream to change |
| `lang` | a language code or English name: `eng`, `en`, `deu`, `English`; several with `\|` between them: `eng\|jpn` | none | The preferred subtitle languages, each read as its ISO 639-2/B code: `xbmc.convertLanguage` to ISO 639-1, then to 639-2, as Kodi compares languages, so `deu`, `fra` and `zho` read as `ger`, `fre` and `chi`. Each stream's language is read the same way, so the three-letter codes Omega gives and the BCP 47 tags Kodi 22 gives (`en`, `en-AU`) both match `eng`. A language Kodi doesn't know is kept as given, so it finds nothing. Empty cycles every stream. With `type=audio`, used for the update after the step. |
| `kind` | `forced`, `full`, `impaired` | `full` | The preferred subtitle type, with `lang`. Empty counts as `full`. |

**Sets** (for `type=subtitle`, and about a second after a `type=audio` step):

| Property | Value |
|---|---|
| `player_subtitle_kind` | `forced`, `full` or `impaired` for the stream turned on. While off: `missing` when `lang` is set and none of its languages has a preferred stream (with the fallback), otherwise empty |

The service also sets it when a video starts, without a language, so never `missing`
there. When the subtitle changes some other way (Kodi's subtitle settings dialog, a
remote key), or to show `missing` before the first press, call
[`player_stream_refresh`](#player_stream_refresh) with the same `lang` and `kind`.

For example, in the video OSD, with the preferred language and type in skin strings:

```xml
<onclick>RunScript(script.copacetic.helper,action=player_stream,type=subtitle,lang=$INFO[Skin.String(subtitle_language)],kind=$INFO[Skin.String(subtitle_kind)])</onclick>
<onclick>RunScript(script.copacetic.helper,action=player_stream,type=audio,lang=$INFO[Skin.String(subtitle_language)],kind=$INFO[Skin.String(subtitle_kind)])</onclick>
```

---

## player_stream_refresh

Reads the playing video's subtitle again and updates `player_subtitle_kind`. Kodi sends
no event when the subtitle changes in its own subtitle settings dialog or from a remote
key (and changing the audio stream can swap a forced subtitle), so call this where the
property is about to be shown: when the video OSD opens, and when the subtitle or audio
settings dialog closes. Pass the same `lang` and `kind` as the Subtitles button, so
`missing` shows before the first press. With no video playing (a dialog closing as
playback stops), it empties the property.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `lang` | as [`player_stream`](#player_stream) | none | With subtitles off, `missing` when none of these languages has a preferred stream |
| `kind` | as [`player_stream`](#player_stream) | `full` | The preferred type, with `lang` |

**Sets:**

| Property | Value |
|---|---|
| `player_subtitle_kind` | As [`player_stream`](#player_stream): the type of the subtitle showing; `missing` or empty while off; empty with no video |

```xml
<!-- VideoOSD.xml -->
<onload>NotifyAll(script.copacetic.helper,player_stream_refresh?lang=$INFO[Skin.String(subtitle_language)]&amp;kind=$INFO[Skin.String(subtitle_kind)])</onload>
<!-- DialogSettings.xml, which Kodi also uses for the subtitle and audio settings -->
<onunload condition="Window.IsVisible(videoosd)">NotifyAll(script.copacetic.helper,player_stream_refresh?lang=$INFO[Skin.String(subtitle_language)]&amp;kind=$INFO[Skin.String(subtitle_kind)])</onunload>
```

---

## playlist_goto

Plays the music queue from one of its songs, through JSON-RPC `Player.GoTo`, so the queue
stays as it is. A list showing the queue (`playlistmusic://`) would otherwise play the
clicked song on its own, through `PlayMedia`.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `position` | 1 and up | required, or `index` | The song's place in the queue, as the `CurrentItem` of a list of the whole queue gives it |
| `index` | 0 and up | — | The same counted from 0, used instead of `position`: the item's `Property(playlistposition)`, which is right in a list of the whole queue and in one of a [stretch](../plugins/library.md#queue) of it |

Example from Copacetic, the music OSD's Playlist rail:

```xml
<onclick>NotifyAll(script.copacetic.helper,playlist_goto?index=$INFO[Container(3220).ListItem.Property(playlistposition)])</onclick>
```

---

## queue_select

For a window that opens on a list of [`info=queue`](../plugins/library.md#queue): moves
the stretch to the playing song if it has fallen behind, then selects that song in the
list, once Kodi has listed the stretch (up to 10 seconds). It looks in the topmost
window. For a list of the whole queue use [`container_reset`](#container_reset).

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `id` | container id | required | The list |

```xml
<onload>NotifyAll(script.copacetic.helper,queue_select?id=3220)</onload>
```

---

## pvr_manager_back

Kodi's channel manager (`DialogPVRChannelManager.xml`) asks "Save changes?" before it
switches between TV and radio or opens the group manager, but Back closes it and
discards the edits without a word (`OnDeinitWindow` only clears the list). Run from the
skin's Back while there are edits, this asks Kodi's own question, in Kodi's words
(heading 20052, lines 19212 and 20103, as `PromptAndSaveList`), and answers through the
dialog's own buttons:

| Answer | Then |
|---|---|
| Yes | `SendClick(4)`: Kodi's OK saves and closes |
| No | `SendClick(6)`: Kodi's Cancel closes without saving |
| Back | `SetFocus(focus)`: the dialog stays, edits kept |

Kodi enables its Apply button (5) only while there are unsaved edits, so the skin can
gate on `Control.IsEnabled(5)`. The `onback` also needs a control id to move to: with
builtins alone Kodi's Back carries on and closes the dialog before the question opens.

A second press before the question opens would start a second run, so the skin sets a
property on the manager with the first and gates on it; the action clears it as it ends,
and acts on the answer only while the manager is still the topmost dialog. Gate the id
on `Control.IsEnabled(5)` alone: Kodi reads it after the builtins have set the property.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `focus` | a control id | required | Focused again when the question is cancelled |
| `busy` | a property name | required | Set by the skin on `pvrchannelmanager` for this run; cleared as it ends |

Example from Copacetic (4609 is a hidden button that only takes the move):

```xml
<expression name="channelmanager_ask">Control.IsEnabled(5) + String.IsEmpty(Window(pvrchannelmanager).Property(pvrmanager_asking))</expression>

<onback condition="$EXP[channelmanager_ask]">SetProperty(pvrmanager_asking,true,pvrchannelmanager)</onback>
<onback condition="$EXP[channelmanager_ask]">RunScript(script.copacetic.helper,action=pvr_manager_back,focus=20,busy=pvrmanager_asking)</onback>
<onback condition="Control.IsEnabled(5)">4609</onback>
```

---

## pvr_smart_select

Kodi's TV guide "Smart select" for a programme that hasn't started, for a list of
programmes Kodi doesn't hold, such as [`info=broadcasts`](../plugins/broadcasts.md). Kodi's
programme info can't open for those. The question and its buttons are Kodi's own strings,
so they follow the user's language:

| The programme | Dialog (heading "Smart select", 19096) | No button | Yes button |
|---|---|---|---|
| No timer, its client records | "Do you want to record the selected programme or to switch to the current programme?" (19302) | Record (264): `PVR.AddTimer` | Switch (19165) |
| No timer, its client doesn't record | "Do you want to set a reminder for the selected programme or to switch to the current programme?" (19344) | Set reminder (826): `PVR.AddTimer` with `reminder` | Switch |
| A timer or reminder already | "There is already a timer set for this event" (19034) | Delete timer (19060) / Delete reminder (827): `PVR.ToggleTimer` | Switch |

- **On air by the time it runs:** it switches without asking, as Kodi's smart select does
  for a current programme (`GUIWindowPVRGuide.cpp:473-477`).
- **Back** does nothing.
- **A timer a rule made** asks Kodi's next question first: "Do you only want to delete this
  timer or also the timer rule that has scheduled it?" (840). "Only this" (841) or "All"
  (593); Back cancels. Kodi asks it only when the rule allows deletion, which JSON-RPC
  doesn't show. So "All" on a rule the backend won't delete ends in the next point's error.
- **A failed delete** shows Kodi's "Could not delete the timer…" (19110).
- **Adding:** Kodi itself shows any error from adding (`PVR.AddTimer` runs Kodi's own
  add). A programme no timer type fits fails silently here, where Kodi's guide would
  show "Timer creation failed. Unsupported timer type." (19094): JSON-RPC answers the same
  failure for both.
- **Editing a timer:** Kodi's own smart select opens the timer's settings here. JSON-RPC
  can't, so this offers deleting it instead, never a second timer.
- **"Can record"** is Kodi's `CPVRChannel::CanRecord`: the programme's client supports
  recordings and timers (`PVR.GetClients`).
- **Switch** runs the skin's builtins while `when` holds. Otherwise (the list moved on,
  or the panel closed while the question was up) it plays `channelid` with
  `Player.Open`, which switches channel through Kodi's PVR playback.
- **One run at a time:** while one run's yes/no is up, a second run's yes/no returns No
  at once, which would record or delete unasked. Have the skin set `busy` before the
  `RunScript` and only run while it's empty; the action clears it as it ends, after the
  wait for the timer.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `id` | a broadcastid | required | The programme (`ListItem.Property(broadcastid)` on `info=broadcasts` rows) |
| `switch` | builtins separated by `\|` | required | Run in order after **Switch** while `when` holds |
| `channelid` | a channel id | required | Played by **Switch** when `when` doesn't hold |
| `when` | a condition | `true` | Whether the skin's builtins still reach the programme's channel |
| `stamp` | a property name | none | Set to a fresh value once Kodi's timers show the change (it waits up to 10 s for the backend), so a list whose URL carries it refetches |
| `busy` | a property name | none | Cleared as the run ends, whatever the answer |
| `window_id` | a window id | `10000` | The window holding `stamp` and `busy` |

Example from Copacetic, the live channel list's guide (4719; 10608 is `pvrosdchannels`):

```xml
<onclick condition="String.IsEmpty(Container(4719).ListItem.Property(on_air)) + String.IsEmpty(Window(pvrosdchannels).Property(pvrosd_smart_select))">SetProperty(pvrosd_smart_select,1,pvrosdchannels)</onclick>
<onclick condition="String.IsEmpty(Container(4719).ListItem.Property(on_air)) + String.IsEmpty(Window(pvrosdchannels).Property(pvrosd_smart_select))">RunScript(script.copacetic.helper,action=pvr_smart_select,id=$INFO[Container(4719).ListItem.Property(broadcastid)],channelid=$INFO[Container(4719).ListItem.Property(channelid)],switch=ClearProperty(pvrosd_guide,pvrosdchannels)|SetFocus(11)|Action(Select,pvrosdchannels),when=Window.IsModalDialogTopmost(pvrosdchannels) + String.IsEqual(Window(pvrosdchannels).Property(pvrosd_guide),$INFO[Container(4719).ListItem.Property(channelid)]) + String.IsEqual(Container(11).ListItem.Property(channelid),$INFO[Container(4719).ListItem.Property(channelid)]),stamp=pvrosd_guide_timers,busy=pvrosd_smart_select,window_id=10608)</onclick>
```

---

## rails_reset

Puts an info dialog's rails back at their first item for each new item, as their items
land. A selection on an empty list does nothing, and Kodi keeps a list's place through
an empty list; when new items land it selects the old selected item again wherever it
finds it by path. So a reset at `<onload>` alone misses a rail still waiting on its
fetch, and one that shares items with the last dialog item opens part-way along.

For 30 s with the dialog on top it selects item 0 (`ControlList.selectItem`, no focus
change) of any rail that isn't fetching, hasn't focus and rests past it, five times a
second; a rail once seen focused is left alone. A rail you leave again within one of
those polls may be snapped back.

The `match` rail goes to its item whose `DBID` is `dbid` instead, found by reading
`ListItemAbsolute` down the list, or to item 0 when no item has it; its items should
all be one type, since database ids repeat across types. Kodi lets a list take focus
while it is still fetching, and the new items keep the old index, so a `match` rail
focused while fetching or empty is still moved once on the first poll after its items
land if still focused, and left alone from then on. That first poll can come after a
quick local fetch has already landed, so a rail focused then is moved too; one focused
after a poll has seen its items, a later re-list included, is the user's.

It reads its window once at the start (the topmost info dialog, else one a menu or
busy dialog covers) and waits, without counting, while another dialog is on top,
since a condition reads the topmost modal dialog (`ModuleXbmc.cpp`,
`getCondVisibility`). It ends when that dialog closes or reopens on another item (its
`info_key` window property changes), or after 5 minutes in all.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `ids` | container ids joined by `\|` | empty | The rails the dialog's item shows |
| `match` | one of `ids` | empty | A rail that opens on the item with `dbid`, not its first |
| `dbid` | database id | empty | The item `match` opens on |

Example from Copacetic: each shown rail adds its id to the dialog's `rail_ids`, then
an episode's season rail (3200) opens on the episode, and every other rail on its
first item:

```xml
<onload condition="!Window.Is(addoninformation) + !String.IsEqual(ListItem.DBType,episode)">NotifyAll(script.copacetic.helper,rails_reset?ids=$INFO[Window.Property(rail_ids)])</onload>
<onload condition="String.IsEqual(ListItem.DBType,episode)">NotifyAll(script.copacetic.helper,rails_reset?ids=$INFO[Window.Property(rail_ids)]&amp;match=3200&amp;dbid=$INFO[ListItem.DBID])</onload>
```

---

## rate_song

Sets a song's user rating in the music library. If that song is playing,
`MusicPlayer.UserRating` shows the new rating straight away; Kodi updates it itself.
That includes songs the helper queues by file path ([`start_mix`](#start_mix),
[`shuffle`](#shuffle) a year, [`play_album_from_track`](#play_album_from_track),
[`play_items`](#play_items) `type=music`): each one carries its song id, which is how
Kodi matches the playing song to the update. Kodi also copies the update over the
song's queue entry and resets its place in the play order, so turning shuffle on or
off after a like can lose the queue's place (a Kodi bug, for any library song).

The context menu's **Like** and **Unlike** items run this action (see
[Items the helper adds to the context menu](#items-the-helper-adds-to-the-context-menu)).

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `id` | song database id | `ListItem.DBID` | The song to rate |
| `rating` | whole number, `0`–`10` | `Skin.String(like_threshold)` | The rating. `0` removes it. |

A value that is empty or not a whole number counts as `0`. So with no `rating` and an
empty `like_threshold`, the song's rating is removed.

**Sets:** `Window(home).Property(liked_songs_version)` — a new token on every call.
Put it in a liked songs list's path (for example as an extra key in its `xsp`) so the
list refetches after a like: Kodi skips the library's update for a list that was empty.

Example: like and unlike the playing song from a button in the music OSD:

```xml
<onclick>NotifyAll(script.copacetic.helper,rate_song?id=$INFO[MusicPlayer.DBID])</onclick>
<altclick>NotifyAll(script.copacetic.helper,rate_song?id=$INFO[MusicPlayer.DBID]&amp;rating=0)</altclick>
```

---

## ready_profile

For Kodi's login screen (`LoginScreen.xml`) in a skin that
[opts in](../service/index.md#opting-in). Puts the focused profile's copy of the
builder output files into the skin (see [`load_profile`](#load_profile)), so picking
that profile needs no rebuild. Run it each time focus moves to another profile.

Your skin first writes the focused profile's name to a Home window property and passes
that property's name. Copying the files takes a moment, so before they go in the
helper checks that the login screen is still open and the property still holds
`name`. If focus has moved on, or the screen has closed, nothing changes, and the
profile builds its own files at start-up if it needs to. A profile with no complete
copy from this skin, helper version and templates is also left to build its own.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `name` | profile name, as Kodi shows it | required | The focused profile |
| `property` | window property name | required | The Home window property your skin keeps the focused profile's name in |

Example, with the login screen's profile list (52):

```xml
<onfocus>SetProperty(login_profile,$INFO[Container(52).ListItem.Label],home)</onfocus>
<onfocus>RunScript(script.copacetic.helper,action=ready_profile,"name=$INFO[Container(52).ListItem.Label]",property=login_profile)</onfocus>
```

---

## rebuild

Rebuilds all builder output (includes, variables, expressions), adds entries for any
new mappings, refreshes the resolver cache and reloads the skin. Every template is
built again: unlike a settings window's rebuild or the service's checks, which reuse
the template groups that haven't changed, it reuses nothing from the last build. User settings are
kept unless you ask for a reset. A notification confirms it, or says the build failed,
with no reload. A failed build leaves the skin as it was: the settings file, the one a
reset set aside and the output files are put back as they were just before the build,
with their modified times, and the skin settings that mirror the settings file follow.
It runs one at a time, under a progress
bar, and a call while one runs does nothing. As Kodi puts a skin reload off until every
dialog has closed, it first closes them all, settings windows included. The rebuild sets
[`helper_reloading`](#dynamic_settings_window), so the skin can cover it.
`Window(home).Property(helper_rebuilding)` is set from the start of the call, the reset
question included, until the skin has reloaded. See [Runtime State →
Reset vs rebuild](../builders/09-runtime-state.md#reset-vs-rebuild).

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `reset` | `true` | off | Ask first, then set the settings file aside and delete the resolver cache, so everything is rebuilt from your template defaults. The output files stay until the build replaces them. |
| `undo` | `true` | off | Swap the settings file with the one the last reset set aside, then rebuild. A second undo swaps them back; with no reset to undo, only a notification says so. |

```xml
<onclick>RunScript(script.copacetic.helper,action=rebuild)</onclick>
<onclick>RunScript(script.copacetic.helper,action=rebuild,reset=true)</onclick>
<onclick>RunScript(script.copacetic.helper,action=rebuild,undo=true)</onclick>
```

---

## refresh_cached

Makes what was saved for one library item come again when next shown, and refreshes
the list in a media window (on Home a widget fetches again when its content next
loads). The context menu's **Refresh cached data** item runs it. A notification says
whether anything was cached for the item. Checking the sources takes up to six
seconds.

- **Web answers** are marked out of date rather than deleted: a film's TMDB details
  and TheIntroDB skip times;
  for a TV show, season or episode, the show's and all its seasons'; for an artist,
  its ListenBrainz answers (by its MusicBrainz id: top songs and similar artists) and
  its Deezer match, top tracks and related artists, so the next open searches Deezer
  again (an album has no ListenBrainz or Deezer answers of its own); for a song, its
  LRCLIB lyrics, asked again the next time it starts; for a TV show, season or
  episode, also TheIntroDB's skip times for all the show's episodes. For a film, TV
  show (a season's or episode's: its show's), artist or album, its
  [Wikidata details](../plugins/metadata.md) and every Wikidata answer they were
  built from: the searches by its ids, its own item, and the items and labels it
  names (a composer, a place, an award), so the next open of its information asks
  Wikidata again (with the helper's `wikidata` setting on). An item or label another
  item names too is asked again with it; other items' details stay as they are.
  Sets, music videos and songs have no Wikidata details. Each is fetched again when
  next needed, and the old answer still shows if that fetch fails (offline, service
  down). For Wikidata that open then keeps the old details as new for another 30
  days (7 for an item Wikidata lacks): if Wikidata couldn't be reached, run
  **Refresh cached data** again once it is back. (A busy Wikidata, a `429`, is
  waited out and asked again instead.)
- **Processed artwork** (blurred, cropped) of the item's own artwork that was made
  before Kodi had cached the image is forgotten, so it is made again. The rest is
  keyed by the image's content, so it is made again by itself once the image changes.
- **This device's cached copies** of that artwork (`Textures.RemoveTexture`) are
  removed, so an image file replaced under the same name is read again when next
  loaded rather than after Kodi's daily check. An image on screen
  at the time keeps its copy in memory: move focus off it for a few seconds (Kodi
  frees a large image two seconds after it leaves the screen) and it reloads. A
  source that can't be read right now keeps its copy, as it may be the only one
  left: a missing file, a share or web address that doesn't answer within a few
  seconds, or one that answers with anything but an image.

It doesn't change the library: art links and information stay as they are (for
those, Kodi's *Refresh* in the information dialog). Art a parent lends the item
(`tvshow.poster` on an episode) is the parent's, so refresh the parent for that.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `id` | database id | required | The item |
| `type` | `movie`, `set`, `tvshow`, `season`, `episode`, `musicvideo`, `artist`, `album`, `song` | required | Its type (`ListItem.DBType`) |

```xml
<onclick>RunScript(script.copacetic.helper,action=refresh_cached,id=$INFO[ListItem.DBID],type=$INFO[ListItem.DBType])</onclick>
```

---

## remove_broken_art

Reads the artwork of every artist (song artists too), album (singles
too), film, set, TV show and season, checks each link once (eight at a time), and lists
the dead ones:

- a web image that answers 404 or 410 to both a HEAD and a one-byte GET;
- a file on an smb:// or nfs:// share that answers, which is missing and absent from its
  folder's listing (or whose folder is absent from its parent's). A share that is asleep
  or refuses this device checks nothing, and local paths are never checked: the library
  is shared, and a path can exist on one device and not another;
- a web server whose name doesn't exist, looked up again after the check. These are
  listed by name in a second question, as a name only your network knows (`.local`,
  a VPN) would look the same; `.local`, `.lan`, `.home`, `.internal`, `.arpa` and
  single-word names are never offered.

Anything uncertain (a timeout, a server refusing the check) counts as fine, a server
that times out or refuses three times in a row has its other images skipped for the run, and images Kodi
makes itself (embedded art, video thumbnails) are skipped; the log counts what was
skipped. Run it on a device whose share login can read every art folder: a server that
hides folders a login can't read makes them look missing. It needs a working
internet connection before and after the check. After a yes/no it removes the dead
links from the library and logs each item it changed.

Artists and albums get new art from a refresh of them all (see [`clear_art`](#clear_art));
an artist it changes also loses its discography and music video links until then, and a
song-only artist comes back on the refresh-all only with Kodi's "Show song and album
artists" setting on. A film or show shows its other art until you refresh it or choose
art for it; a TV show is saved whole (Omega's `SetTVShowDetails` rewrites its details
from the library's own copy). Each save refreshes the open window. Also in the helper's
settings, under *Library*.

No parameters.

```xml
<onclick>RunScript(script.copacetic.helper,action=remove_broken_art)</onclick>
```

---

## reset_clashes

Has the service switch back on every add-on the helper switched off for
[clashing](../service/index.md#add-ons-that-clash) and forget every answer, and shows
a notification; in a skin that opts in, each is asked about again once Home settles.
Also in the helper's settings, under *Troubleshooting*.

No parameters.

```xml
<onclick>RunScript(script.copacetic.helper,action=reset_clashes)</onclick>
```

---

## resume_last

Carries on with the library video played last that has more to watch, through
[`play_item`](#play_item):

- A part-watched movie or episode resumes where it was left. Only part-watched
  movies count, as a finished one has nothing to carry on with. An episode stopped
  too early for Kodi to keep a resume point, and never finished, plays again from
  the start.
- A finished episode plays the first unwatched episode after it, else its show's
  first unwatched one (skipped earlier), specials left out. A show with none left
  gives way to the next newest video. Each show counts by its latest episode among
  the last 10 played, so a show watched to its end doesn't hide another show's next
  episode.

While a video plays (Home open over it), it brings that video back full screen
instead: Kodi records a play's resume point only once it stops. A trailer that is
playing (`Window(home).Property(trailer_file)`) is not brought back: it is replaced
by the video carried on with. With nothing to carry on with, a toast says
**Nothing to carry on with**. A skin can offer it as a "Resume last played"
shortcut.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `folders` | path fragments split on `;` | none | Looks only at videos whose path holds one of them |
| `folders_mode` | `hide` | none | `hide` leaves those folders out instead |

```xml
<onclick>RunScript(script.copacetic.helper,action=resume_last,"folders=$INFO[Skin.String(library_folders)]",folders_mode=$INFO[Skin.String(library_folders_mode)])</onclick>
```

---

## roll_seed

Writes a new random whole number (0 to 2147483647) to a window property. Use it to
make random choices in XML that stay the same until you roll again.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `prop` | property name | required | The window property to write |
| `window_id` | window id | `10000` (Home) | The window that holds the property. Not a number falls back to `10000`. |
| `genres` | `type:count` pairs joined by `\|`, types `movie`, `tvshow` | none | Also pick that many genres of each type, as [`random_genre`](../plugins/library.md#random_genre) does for slots `0` to `count - 1` with the new seed, so no plugin call is needed. A count left empty picks none; a pair of another type is logged and skipped. |
| `min_items` | whole number | `10` | Fewest items a genre must hold to be picked |
| `folders`, `folders_mode` | as in [`in_progress`](../plugins/library.md#in_progress) | none | Count genres within those folders (or outside them, with `hide`), and add the same rule to each `_options` playlist |
| `folders_rule` | skin string name | none | Also keep that folder rule in this skin string, URL-encoded, for your own `videodb://` paths. Written only when it changes, and cleared without `folders`. |

The seed is written first, so lists keyed on it don't wait for the genre reads. With
`genres`, each pick then goes to `random_genre_{type}_{slot}` (the genre's name, for
labels), and right after it to `random_genre_{type}_{slot}_options`: the whole option
tail of a `videodb://` path, `xsp=` (a smart playlist on that genre, URL-encoded) and
`seed=` the new seed. One write changes a list's path, so it fetches once a roll, and its
items' `ListItem.FolderPath` carries the seed that names their genre. With fewer genres
than slots, the slots start again from the first genre; with none, the name is cleared
and the playlist's genre is `""`, which matches nothing. A smart playlist path ignores
an option it doesn't know, so `seed=` gives a new path, and a new random order, on
every roll:

```xml
<onload>RunScript(script.copacetic.helper,action=roll_seed,prop=random_seed,genres=movie:2|tvshow:1)</onload>
<content sortby="random" limit="20">$INFO[Window(home).Property(random_genre_movie_0_options),videodb://movies/titles/?]</content>
```

`folders_rule` holds one smart playlist rule. Put it in the `and` list of a path's own
`xsp=`, after another rule (here, unwatched). With no folders the string is empty, so the
path stays as it was. A separate `filter=` option also works, but Kodi treats that as a
filter the viewer set, so Back clears it before it leaves a show opened from the list:

```xml
<content>videodb://movies/titles/?xsp=%7B%22type%22%3A%22movies%22%2C%22rules%22%3A%7B%22and%22%3A%5B%7B%22field%22%3A%22playcount%22%2C%22operator%22%3A%22is%22%2C%22value%22%3A%220%22%7D$INFO[Skin.String(my_rule),%2C]%5D%7D%7D</content>
```

Example from Copacetic, on window load:

```xml
<onload>RunScript(script.copacetic.helper,action=roll_seed,prop=random_seed,genres=movie:$VAR[random_genre_slots_movie]|tvshow:$VAR[random_genre_slots_tvshow])</onload>
```

While a skin that [opts in](../service/index.md#opting-in) is active, the call is handed
to the running service, which has the helper loaded already, so the seed and genres are
written sooner, with the same params. As with
[rows](../plugins/plugin_helpers.md#where-a-plugin-calls-time-goes), a call that comes
before the service is ready waits for it, 10 seconds at most. If the service can't take
it, the call runs as before.

---

## save_mix

Saves a [`daily_mixes`](../plugins/library.md#daily_mixes) card's songs as a music
playlist: the list its click plays, in the same order. The card's context menu item
**Save as playlist** runs this action. The playlist is an `.m3u8` in Kodi's music
playlists folder, as Kodi saves a queue, named for the card and the day, such as
"Rock mix 2026-12-24". It never replaces another: the same songs saved again are left
as they are, and other songs under that name get "Rock mix 2026-12-24 (2)". A
notification says which happened.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `id` | genre database id | required | The card's genre, its `ListItem.Property(mix_genreid)` |

```xml
<onclick>RunScript(script.copacetic.helper,action=save_mix,id=$INFO[ListItem.Property(mix_genreid)])</onclick>
```

---

## search_backspace

For an on-screen keyboard whose keys append to `Window(home).Property(search_query)`
in XML rather than typing into an edit control. XML can't remove a character, so the
delete key needs the helper, which runs a moment after the click (up to 0.1 s as a ring
through the service, longer as a script). Until its first write the deleted character is still
in the query, and anything reading the query, such as search rails, sees it.

So every key also appends to a log, `Window(home).Property(search_log)`, in the same
click: a letter key its text, the delete key `←`. This action replays the log (each `←`
removes the character before it) and writes the result to `search_query`. It reads the
log again after the write and repeats until the log hasn't changed. The write is a
`SetProperty` builtin run with `wait`, which Kodi runs on its main thread between
frames, never in the middle of a click. So keys pressed while the script runs, and
several delete scripts in any order, end on the log's text. Removing the only character
leaves the property empty.

The property holds the text itself: letters, digits and spaces as the keys wrote them,
not the encoded text [`set_search_query`](#set_search_query) writes. A letter or digit,
in any alphabet, needs no encoding in a search path's xsp, and a space only needs its
quotes kept. Keep key values to those characters (Copacetic's key editor uses
`plain_text`, see [Controls → edit](../builders/06-controls.md#edit--free-text)): `"`
breaks the keys' `SetProperty` (this action escapes `"` and `\` in its own), and `&`,
`+`, `%` and `|` change a library path's options.

Clear `search_log` whenever you clear `search_query` by other means, and clear a
`search_query` that has no log, so the two always agree.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `hold` | a Home property name | none | Written with each query, back to back with it (almost always the same frame), when it equals the query at that moment: a property the skin compares with `search_query` stays equal through the delete. Clear it in the click to let it go |
| `hold_while` | a Kodi condition, such as `Control.IsVisible(id)` of a probe | none | Checked with `getCondVisibility` at each write `hold` would make: the write is skipped once it is false, so a state that ended after the click (a fetch that landed) lets the property go |
| `ring` | a [served ring](../service/serve.md#the-ring), `serve?…` with no `is` | none | Sent once the query is written, as [`set_search_query`](#set_search_query)'s |

**Sets:** `Window(home).Property(search_query)` (and `hold`'s property, as above), then
sends `ring` if given.

Examples from Copacetic:

```xml
<!-- a letter key: $INFO resolves when the click runs, and the quotes keep a trailing space -->
<onclick>SetProperty(search_query,"$INFO[Window(home).Property(search_query)]a",home)</onclick>
<onclick>SetProperty(search_log,"$INFO[Window(home).Property(search_log)]a",home)</onclick>
<!-- delete key -->
<onclick>SetProperty(search_log,"$INFO[Window(home).Property(search_log)]←",home)</onclick>
<onclick>NotifyAll(script.copacetic.helper,search_backspace)</onclick>
```

---

## search_next

For an on-screen keyboard that offers the letters likeliest to come next. It reads
`Window(home).Property(search_query)` and looks at every library film and show where
the query starts a word of the title (accents, punctuation and a leading *The*, *A* or
*An* don't count). Each such title counts towards the character that follows the
query in it, more for more votes. The titles are read once and kept in the service for
ten minutes, or until a library scan or clean, so send it as a ring after every key.

The letter just typed comes first whenever it can follow again (`gre` offers `e` first,
for *Green Book*), so a quick second press of the same key lands on it. The rest follow,
likeliest first.

Once a whole word is typed, the next key is a space with the letter after it (`toy`
gives ` s` for *Toy Story*): append the property's value to the query as it is, and
show `.label`.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `prefix` | a Home property name stem | required | Properties `<prefix>.1` up are written |
| `slots` | a number | required | How many are written; those past the last key are cleared |
| `focus` | a control id | none | Focused at its first item when at least one key is written |
| `fallback` | a control id | none | Focused instead when none is (a list with no items can't keep the focus) |
| `if` | a Kodi condition, `+` as `%2B`, `,` as `%2C` | none | Either focus move happens only while it holds, so a cursor moved since the click stays put |

**Sets:** `Window(home).Property(<prefix>.N)` (what to append) and
`Window(home).Property(<prefix>.N.label)` (what to show), likeliest first.

```xml
<!-- after a letter key's own SetProperty lines -->
<onclick>NotifyAll(script.copacetic.helper,search_next?prefix=search_next&amp;slots=5&amp;focus=216&amp;if=Control.HasFocus(215))</onclick>
```

---

## search_speak

For a Speak key beside an on-screen keyboard. Kodi listens only inside its own keyboard
dialog, so this opens that dialog, starts its speech-to-text and accepts what it hears,
with no second press. The text replaces `Window(home).Property(search_query)` and
`Window(home).Property(search_log)`, so the keys carry on from it and
[`search_backspace`](#search_backspace) deletes from it.

It is written in lower case, with `&`, `+`, `%`, `|`, `?`, `#`, `"` and `\` as spaces, as
they would end or change the query in a library path. Spaces in a row become one,
and a full stop or space at either end is dropped.

If nothing is heard, or the device has no speech service or microphone permission, Kodi
says so and the keyboard stays open to type in; its own microphone key listens again.
Back leaves the query as it was. A single letter heard needs OK.

Show the key only where `System.Platform.Android` is true. Kodi has no speech-to-text on
Linux or Windows, and on a Mac or iPhone it sends each word as it is heard, so the first
would be taken as the whole.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `heading` | text | empty | The keyboard's heading |
| `ring` | a [served ring](../service/serve.md#the-ring), `serve?…` with no `is` | none | Sent once the query is written, as [`set_search_query`](#set_search_query)'s |
| `prefix`, `slots` | as [`search_next`](#search_next)'s | none | The likely next letters are written after the query; focus doesn't move |

It waits on the dialog, so send it as a ring, which the service runs on its own thread.

```xml
<onclick>NotifyAll(script.copacetic.helper,search_speak?heading=$LOCALIZE[137]&amp;prefix=search_next&amp;slots=5)</onclick>
```

---

## seed_keyboard_layout

Fills the builder mapping called `keyboard` with the letters and then the digits of a
Kodi keyboard layout, one entry per character (at most 48). Each entry's `value`
field holds its character. Use it to build an on-screen keyboard from templates.

Your skin must define a mapping named `keyboard` whose items are `slot1`, `slot2`, …
with at least as many items as the layout has characters. If there are too few, the
action fails and nothing is written.

Where a language has several layouts, one whose letters run in code-point order (the
alphabetical one, for English-style layouts) is used, even if you name another;
otherwise the one you name, or the language's first layout if none has that name. A
language Kodi doesn't have, or one with only coding-table layouts, falls back to
English ABC.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `layout` | `<language> <layout>`, as in Kodi's keyboard layout files (for example `English ABC`, `Russian АБВ`) | ask | Without it, a dialog lists every layout to choose from, except the coding-table ones (Chinese, Japanese and Korean input), with every layout that gives the keys the mapping holds now marked selected (`ListItem.IsSelected`; one language's layouts often give the same keys). Cancel writes nothing. |

It does not rebuild by itself. Run it from a control inside a settings window, so
the rebuild happens when the window closes. Example from Copacetic's templates:

```json
{ "type": "runtime_script", "action": "seed_keyboard_layout" }
```

---

## set_edit

Writes text into an edit control, as if the user typed it. Use it to build your own
on-screen keyboard from buttons.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `id` | edit control id | required | The edit control |
| `mode` | `set`, `append`, `backspace`, `space`, `clear` | `set` | `set` replaces the text with `text`. `append` adds `text` to the end. `backspace` removes the last character. `space` adds a space. `clear` empties it. Any other value works like `set`. |
| `text` | text | empty | The text for `set` and `append` |
| `return_id` | control id | none | Control to focus again afterwards |

The edit control is focused while the text is written, which fires its
`<ontextchange>`. Focus moves when the script runs, a moment after the click, so a
move the user makes in between is undone. Sent as a ring through the running service
([Through the service](#through-the-service)), it runs within a moment instead of after
the interpreter starts: use that to empty an edit control as its window opens, before
the user can type into it. For a search box, the keys can write the query property
themselves instead (see [`search_backspace`](#search_backspace)).

Example from Copacetic, the view menu's clear button, which empties the filter box:

```xml
<onclick>RunScript(script.copacetic.helper,action=set_edit,id=19,return_id=19)</onclick>
```

The same as a ring, in a window's `<onload>` (an example):

```xml
<onload>NotifyAll(script.copacetic.helper,set_edit?id=19&amp;mode=clear)</onload>
```

---

## set_kodi_setting

Writes one of Kodi's own settings (JSON-RPC `Settings.SetSettingValue`), so a skin can
offer it in a [wizard](#wizard) step or a row of its own settings. The value is read as
the type the setting holds now: on/off, a whole number, a number or text. It isn't for
settings that hold a list. Read an on/off one back with `System.GetBool(<id>)`.
Kodi saves its settings straight after, so the value survives a forced stop.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `id` | a Kodi setting's id | required | The setting, e.g. `filelists.showparentdiritems` |
| `value` | text | required | The value to store. For an on/off setting, `true`, `1`, `yes` and `on` (any case) switch it on, anything else off |

```json
{ "type": "runtime_script", "action": "set_kodi_setting", "kwargs": { "id": "filelists.showparentdiritems", "value": "false" } }
```

---

## set_runtime_field

Writes one field of a builder mapping's entry in the skin's runtime state, as a
settings window row does, so a skin can switch a field from anywhere: a row in
another category of the same window, or a button outside any window. The entry is the
first one of `item`. If the mapping mirrors the field to a skin setting
([`skin_mirrors`](../builders/02-mappings.md#skin_mirrors--let-skin-xml-read-a-runtime-value)), the mirror is written with it,
and the action waits (up to a second) until Kodi has done that, so a row's `label2`
that reads the skin setting redraws with the new value. Nothing is rebuilt until the
next start, or a settings window's close: use it for fields only skin settings read.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `mapping` | mapping name | required | The mapping, e.g. `copacetic` |
| `item` | a mapping item name | required | The entry, e.g. `player` |
| `field` | a field the entry carries | required | The field, e.g. `endless_queue` |
| `value` | text | empty | The value to store. Empty turns a true/false field over: `true` becomes `false`, anything else `true`. |

In a settings window, run it as a `runtime_script` onclick, so the window reads the
new state before it redraws:

```json
"onclick": { "type": "runtime_script", "action": "set_runtime_field", "kwargs": { "mapping": "copacetic", "item": "player", "field": "endless_queue" } }
```

Elsewhere, write the value, as a bare `Skin.SetBool` would be undone by the next start
(mirrors are written again from runtime state each time the skin becomes active):

```xml
<onclick>RunScript(script.copacetic.helper,action=set_runtime_field,mapping=copacetic,item=player,field=lyrics,value=true)</onclick>
```

---

## set_search_query

Copies an edit control's text into a window property, ready to use in a search
path: JSON-escaped and URL-encoded, so it drops between `$ESCINFO[…]`'s quotes in an
xsp value and `&`, `+` and `%` survive. It isn't meant for a label (a space shows as
`%20`). Text shorter than `min_length` empties the property instead. The write is a
`SetProperty` builtin run with `wait`, as [`search_backspace`](#search_backspace)'s.
Each key starts a run, and runs overlap when you type fast, so an older run can write
after a newer one: each reads the edit again after its write and repeats until the text
hasn't changed, so the property ends on what the edit shows. It stops when the edit is
no longer visible to it: Python reads the topmost modal dialog's controls first, so
under a dialog, or once Back has closed the window, the read is not the edit's.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `id` | edit control id | required | The edit control to read |
| `min_length` | whole number | `3` | Fewest characters before the text is copied |
| `hold` | a Home property name | none | Written with the query, back to back with it (almost always the same frame), when it equals `search_query` at that moment: a property the skin compares with `search_query` stays equal through the edit. Clear it in the `<ontextchange>` to let it go |
| `hold_while` | a Kodi condition, such as `Control.IsVisible(id)` of a probe | none | Checked with `getCondVisibility` before the write `hold` would make: the write is skipped when it is false, so a state that ended after the key (a fetch that landed) lets the property go |
| `ring` | a [served ring](../service/serve.md#the-ring), `serve?…` with no `is` | none | Sent once the query is published, with a new token in its `mark`, so the served lists follow the results |

**Sets:** `Window(home).Property(search_query)` (and `hold`'s property, as above), then
sends `ring` if given.

Example from Copacetic:

```xml
<!-- on the edit control: typing and Kodi's keyboard -->
<ontextchange>NotifyAll(script.copacetic.helper,set_search_query?id=4200&amp;min_length=1)</ontextchange>
<!-- on a results container: movies whose title contains the query -->
<content>videodb://movies/titles/?xsp=%7B%22rules%22%3A%7B%22and%22%3A%5B%7B%22field%22%3A%22title%22%2C%22operator%22%3A%22contains%22%2C%22value%22%3A%5B$ESCINFO[Window(home).Property(search_query)]%5D%7D%5D%7D%2C%22type%22%3A%22movies%22%7D</content>
```

---

## shuffle

Clears the playlists and plays an artist, album, genre, year or music playlist in
random order. The context menu's **Shuffle** item runs this action.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `type` | `artist`, `album`, `genre`, `year`, anything else | `artist` | What to play. Anything else plays the folder or playlist in `path`. |
| `id` | database id, or the year itself for `year` | none | The artist, album, genre or year |
| `path` | a music playlist or folder path | none | What to play when `type` is not one of the four above |

A `year` plays every song from that year, queued in random order with Kodi's shuffle
turned off. The others play the whole artist, album, genre or playlist with Kodi's
shuffle turned on.

Except for a genre or a year, what was played is added to the
[speed dial](../plugins/speed_dial.md) recent list.

```xml
<!-- an album -->
<onclick>RunScript(script.copacetic.helper,action=shuffle,type=album,id=$INFO[ListItem.DBID])</onclick>
<!-- a playlist: quote the pair, as paths can hold commas -->
<onclick>RunScript(script.copacetic.helper,action=shuffle,type=playlist,"path=$INFO[ListItem.FolderPath]")</onclick>
```

---

## shuffle_artist

Plays all of an artist's songs, shuffled. It is the same as
[`shuffle`](#shuffle) with `type=artist`, kept so older skins still work.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `id` | artist database id | none | The artist |

```xml
<onclick>RunScript(script.copacetic.helper,action=shuffle_artist,id=$INFO[ListItem.DBID])</onclick>
```

---

## start_mix

Replaces what is playing with a random mix of up to 50 songs from your music
library. The context menu's **Start mix** item runs this action. The mix is chosen
first, so music or video that is playing carries on until the new songs are ready.
Then the playlists are cleared and the mix plays in order from its first song, with
Kodi's shuffle turned off.

Every mix grows the same way from one or more seed songs. Part of it is by the
artists the seeds belong to: an artist's songs are those on their own albums, so a
guest spot, or a song they only wrote or produced, doesn't count as theirs (on a
compilation or soundtrack, a song counts for all its artists). Each artist gets a
fair share of that part. The rest are random songs by their
[similar artists](../plugins/library.md#similar_music) in your library, at most six
by any one of them, then songs by other artists that share the seeds' genres, at most
three by any one of them; what they leave short is the seeds' artists' own songs, then
more of the genres'. The songs are then shuffled with each artist's spread evenly
through the rest from a random start, so the same artist rarely plays twice in a row
(the artist with most songs never does). Songs you heard in the last three
days (from the start of the day three days back, as Kodi counts it) come in only when
the others run short, so a mix doesn't replay yesterday's; a song you skipped or never
reached isn't counted as heard. A seed with no genre takes the
genres of its artists' albums. A mix starts playing from the similar artists the
helper has saved; Deezer and ListenBrainz are asked once it plays, for the next mix.
So the first mix for an artist has no similar artists' songs.

- **Song, album or artist:** the seed is one song, played first. For a song, that is
  the song itself. For an album, or the artist's own albums (any song they're
  credited on, for an artist with no album of their own), it is one of its ten most
  played songs, picked at random from those you haven't heard in the last three days
  while any are left. About a quarter of the mix (a song's) or a third (an album's or
  artist's) is by its artists, and a similar artist who is also one of them gets no
  second share.
- **Genre:** the seeds are the songs of the genre you played in the last 30 days,
  and every song of the mix is of the genre. About 15 of the 50 are by the artists
  you played in it, the first half of those the seeds themselves, drawn at random
  with the ones you played most lately the likeliest (a play's weight halves every
  seven days) and those heard in the last three days last; the similar
  artists are those of the three you played most. With nothing played in it, the
  mix is the genre's songs alone. It is drawn afresh each time. Its songs carry
  `ListItem.Property(mix_genres)`, the genre as a JSON list, so the
  [endless queue](../service/player.md#endless-queue) keeps to the genre.
- **Daily:** a [`daily_mixes`](../plugins/library.md#daily_mixes) card's mix, by its
  genre's id: the mix of that genre's bucket as the card drew it, so it plays what
  the card names, even past midnight or after the mix was marked for a redraw: only
  the list loading again draws the card anew. With none kept (the cache was
  cleared), it draws the bucket's mix, a genre mix on every library genre in the
  bucket, and keeps it for the card. Its songs carry the bucket's genres in
  `mix_genres`.
- **Year:** 50 random songs of that year, at most three by any one artist while
  others have songs.
- **Recent:** the seeds are the three library songs played last (Kodi counts a
  play at 90 % of a song), as many as the
  [endless queue](../service/player.md#endless-queue) grows from, and they aren't
  played again. Kodi's play counts are shared by profiles that share the library. About a third of the mix is by their artists, and the similar
  artists are those of the song played last. A song with a play count but no last
  played date (one imported with its counts) isn't a seed. It takes no `id`, and
  doesn't add to the speed dial. With no song played, nothing plays and a toast
  says **No songs played yet**.

A genre gone from the library
since its item or card loaded plays nothing.

If the album or artist has no songs (or the artist is no longer in the library), or the
song is not found, nothing changes: what
was playing carries on. A genre, year or daily mix with no songs changes nothing too.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `type` | `song`, `album`, `artist`, `recent`, `genre`, `year`, `daily` | `song` | What the mix is built around |
| `id` | database id (a genre's for `daily`), or the year itself for `year` | `ListItem.DBID` (not for `recent`, `genre`, `year` or `daily`) | The item |

A mix from a song, album or artist adds that item to the
[speed dial](../plugins/speed_dial.md) recent list.

```xml
<onclick>RunScript(script.copacetic.helper,action=start_mix,type=artist,id=$INFO[ListItem.DBID])</onclick>
```

---

## stop_rewatch

Ends a TV show's [rewatch](../plugins/progressbar.md#rewatches) on this device: its
bars (the show's and its seasons') show it fully watched again until one of its
episodes is played after this. Nothing is written to the library, so other devices
sharing it keep their own rewatch. The mark is the time, per show, in the add-on's
own `rewatch_stopped.json` (`special://profile/addon_data/script.copacetic.helper/`).

The context menu's **Stop rewatch** item runs this action. It shows on a library TV
show or season while its bar shows a rewatch: the
[progress bar serve](../plugins/progressbar.md#rewatches) writes the focused item's id
to `Window(home).Property(rewatch)` (and its show's to `rewatch_show`), or clears
both, and the item compares `rewatch` with `ListItem.DBID`. The action marks the show
in `rewatch_show`; a skin button can run it too, passing `id=$INFO[ListItem.DBID]`.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `id` | the item's database id | — | Must equal `rewatch` (the item the last bar served), or nothing is done. The context item passes it |

A part-play of the next episode moves its last play, so it brings a stopped rewatch
back.

**Sets:** clears `rewatch` and `rewatch_show`, then the service serves the bar again
(the window's served progress bar, and `progress_version` for a plugin bar).

```xml
<onclick>RunScript(script.copacetic.helper,action=stop_rewatch,id=$INFO[ListItem.DBID])</onclick>
```

---

## subtitle_limiter

[`player_stream`](#player_stream) replaces this action: it also picks a subtitle type
and shows no notification. This one stays for skins that call it.

Turns on subtitles in a preferred language, so one button skips the other subtitle
streams. If that language is not available, it steps to the next subtitle stream
instead (`Action(NextSubtitle)`). If subtitles in that language are already on,
pressing again turns subtitles off.

Does nothing if the playing video has no subtitles.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `lang` | a language code or English name, as for [`player_stream`](#player_stream): `eng`, `en`, `English` | required | The preferred language |
| `user_trigger` | `false` | on | When on, a stream already in the preferred language is turned on if hidden, and off if showing. `false` leaves a stream already in that language as it is, shown or hidden. `true`, `1`, `yes` and `on` count as on; any other value, empty included, as off. |

What `false` does not change: when the current stream is in another language, the
action still switches, and switching to the preferred stream always makes subtitles
visible. When no stream is in that language, `Action(NextSubtitle)` still runs: Kodi
shows its subtitle notification, turns hidden subtitles on, and after the last stream
turns them off.

`lang` and each stream's language are compared as ISO 639-2/B codes, read as for
`player_stream`, so `eng` and `en` find a stream Omega reports as `eng` and one Kodi 22
reports as `en` or `en-AU`.

Example from Copacetic, in the video OSD:

```xml
<onclick condition="Skin.String(Subtitle_Limiter)">RunScript(script.copacetic.helper,action=subtitle_limiter,lang=$INFO[Skin.String(Subtitle_Limiter)])</onclick>
```

---

## size_identity

Sizes the logo control `id` in the video OSD, the seek bar dialog or full-screen info to
the playing item's logo fitted in the box `fit` (full-screen info's by height), as the
service does when a video starts, then sets `player_identity_<window>`. The id and box
are kept in `player_identity_id_<window>` and `player_identity_fit_<window>` (Home), so
the service sizes only windows whose action has run.
See [Identity and clean names](../service/player.md#identity-and-clean-names).

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `fit` | `W,H` in skin pixels | Required | The logo control's box: the logo keeps its aspect inside it |
| `id` | A control id | Required | The window's logo control |
| `window` | `videoosd`, `seekbar`, `fullscreeninfo` | `videoosd` | Which window's logo control |

Examples from Copacetic. The video OSD sizes only when it isn't sized for this logo yet;
the seek bar dialog, opened when video goes full screen (and after a skin reload), sizes
itself and has the OSD size again on its next open:

```xml
<onload condition="!String.IsEqual(Window(home).Property(player_identity_videoosd),Window(home).Property(player_clearlogo))">NotifyAll(script.copacetic.helper,size_identity?fit=600%2C90&amp;id=4045)</onload>
```

```xml
<onload>ClearProperty(player_identity_videoosd,home)</onload>
<onload condition="String.IsEmpty(Window(home).Property(helper_active))">RunScript(script.copacetic.helper,action=size_identity,fit=600,90,id=4045,window=seekbar)</onload>
<onload condition="!String.IsEmpty(Window(home).Property(helper_active))">NotifyAll(script.copacetic.helper,size_identity?fit=600%2C90&amp;id=4045&amp;window=seekbar)</onload>
```

---

## skip_segment

Seeks to the end of a skip segment (see
[Skip segments](../service/player.md#skip-segments)), exactly. Pass
`player_skip_seek`. The service moves on to the next segment as one ends, so check
first that the segment is still the one the button opened on (hold
`player_skip_start` when it opens and compare). Don't send `PlayerControl(Next)` for a
segment ending on a chapter: with a playlist of two or more (Play next's queued
episode), Kodi's playlist takes Next first and plays the next file.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `seek` | Seconds | required | Where to seek to |

Example from Copacetic, the skip button's OK (`skip_live` compares the held start and
checks the playhead is still inside):

```xml
<onclick condition="$EXP[skip_live]">NotifyAll(script.copacetic.helper,skip_segment?seek=$INFO[Window(home).Property(player_skip_seek)])</onclick>
```

---

## tmdb_test

Checks the TMDB token set in the helper's settings with a test request. A
notification says whether the token works or the request failed. With no token set,
TMDB is off, and the notification says so.

No parameters.

```xml
<onclick>RunScript(script.copacetic.helper,action=tmdb_test)</onclick>
```

---

## toggle_addon

Enables an add-on if it is disabled, or disables it if it is enabled. A notification
shows the new state.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `id` | add-on id | required | The add-on to switch |

```xml
<onclick>RunScript(script.copacetic.helper,action=toggle_addon,id=script.module.example)</onclick>
```

---

## toggle_setting

Turns one of the helper's own on/off settings over (on becomes off, off becomes on),
so a skin can offer it as a row of its own settings without opening the helper's.
Read the setting back with `Addon.SettingBool(script.copacetic.helper,<id>)`. In a
[settings window](../builders/06-controls.md#onclick) row, run it as a
`runtime_script` onclick (`"action": "toggle_setting"`, `"kwargs": {"id": "lrclib"}`):
it then runs before the row redraws, so a `label2` that reads the setting shows the
new value at once.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `id` | a bool setting's id in the helper's settings, e.g. `lrclib` | required | The setting to turn over |

```xml
<onclick>RunScript(script.copacetic.helper,action=toggle_setting,id=lrclib)</onclick>
```

---

## toggle_skin_bool

Turns one of the skin's own on/off settings over, as `Skin.ToggleSetting(<id>)` does,
but waits until Kodi has done it. Read it back with `Skin.HasSetting(<id>)`. A
[settings window](../builders/06-controls.md#onclick) row's `custom` onclick runs its
builtin without waiting, so a `label2` that reads the setting keeps the old value until
focus moves; run this as a `runtime_script` onclick instead
(`"action": "toggle_skin_bool"`, `"kwargs": {"id": "show_weather"}`) and the row redraws
with the new value at once. For a bool a mapping mirrors from runtime state
(`skin_mirrors`), use [`set_runtime_field`](#set_runtime_field) instead: the next start
writes the mirror again, undoing a toggle made here.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `id` | a skin bool's name, e.g. `show_weather` | required | The setting to turn over |

```xml
<onclick>RunScript(script.copacetic.helper,action=toggle_skin_bool,id=show_weather)</onclick>
```

---

## trailer_fullscreen

Takes the trailer that a window or page plays full screen. It takes the same
parameters as [`play_trailer`](#play_trailer), but `window` is required, and
`fullscreen` is always on. `window` says whose trailer it is:

- Its trailer is `playing`: it goes full screen at once and carries on from where it
  is (`Action(FullScreen)`, no new `PlayMedia`).
- Its trailer is `pending`: it goes full screen as soon as it starts.
- Otherwise: the trailer is requested now and goes full screen as soon as it starts.

Without `window`, the trailer never counts as this window's, so every press starts
it again from the beginning.

Going full screen sets `trailer_state` to `fullscreen`, sets the view mode to normal
and copies `info_current` into `trailer_return`, the info dialog to reopen when full
screen closes (see [`trailer_return`](#trailer_return)). Kodi closes the video info
dialog first (`CGUIWindowManager::SwitchToFullScreen`). Unless the item is a season,
which can't be reopened, `info_hop` is set to `fullscreen` first, so the close is a
hop: the trail survives and the window underneath stays covered until the reopen. Within 2 seconds of its end,
the service rewinds and stops a full-screen trailer.

```xml
<onclick>RunScript(script.copacetic.helper,action=trailer_fullscreen,trailer_info=Container(9000).ListItem.Trailer,item_info=Container(9000).ListItem.Label,focus_ids=4611,source_prefix=ListItem,viewport=16x9,window=infoscreen,"trailer=$INFO[Container(9000).ListItem.Trailer]","item=$INFO[Container(9000).ListItem.Label]")</onclick>
```

---

## trailer_return

Run it once full screen has closed on a trailer that
[`trailer_fullscreen`](#trailer_fullscreen) took there. It clears `trailer_return`
and reopens the info dialog it names, as [`info`](#info) does. If the trailer is
still playing, it gets its zoom back first (the same zoom, or with `zoom=ladder` the
same two steps, which full screen leaves set); your skin's `<onload>` sets
`trailer_state` back to `playing`. With no dialog to reopen, `info_hop` is cleared and
the trailer is stopped.

No parameters. Copacetic runs it from a skin timer:

```xml
<start reset="true">[!String.IsEmpty(Window(home).Property(trailer_return)) | String.IsEqual(Window(home).Property(trailer_state),fullscreen)] + !Window.IsActive(fullscreenvideo) + !System.HasActiveModalDialog</start>
<onstart>RunScript(script.copacetic.helper,action=trailer_return)</onstart>
```

---

## unpin

Unpins a [speed dial](../plugins/speed_dial.md) entry. If it was played recently, it
stays in speed dial among the recent entries. The context menu's **Unpin** item runs
this action. It shows on any pinned item.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `type` | `album`, `artist`, `song`, anything else | none | The entry's type. Anything else means a playlist. |
| `id` | database id | none | The album, artist or song |
| `path` | playlist path | none | The playlist, for a playlist entry |

```xml
<onclick>RunScript(script.copacetic.helper,action=unpin,type=playlist,"path=$INFO[ListItem.FolderPath]")</onclick>
```

---

## waveform_background

For a skin that draws Kodi's Waveform visualiser over its own blurred background, or
a line of its own: given `shader`, Shadertoy (`visualization.shadertoy`) runs that
shader file instead (*With a shader* below).

**On** (`enabled=true`):

1. Waveform (`visualization.waveform`) is installed if it is missing (Kodi asks
   first, after the master lock's code if one is set) or enabled if it is turned off.
   If it still isn't enabled (the user said no, the install failed, or no repository
   offers it), a notification says so and nothing else changes.
2. Waveform's own settings are kept in the skin string `waveform_look`, then written:
   calm curves (*Points per line* 250, the fewest), a thin line (*Line thickness* 2)
   in the skin's near-white `ghosted` (Waveform draws without blending, so the line
   can't be see-through: the skin dims it under a veil of its blur) and no background
   colour, so whatever is behind the visualisation shows through.
3. The current visualiser (Kodi's *Settings › Player › Music › Visualisation*) is
   kept in the skin string `waveform_restore`, and Waveform becomes the visualiser.

**Off** (anything else): if Waveform is still the visualiser, the one kept in
`waveform_restore` comes back (empty means none, and so does one that has since been
removed or disabled); if the user has picked another
visualiser since, it is left alone. Either way, Waveform's own settings go back to
those kept in `waveform_look` while Waveform is still installed and enabled, and
`waveform_look` is then emptied. The same goes for Shadertoy: it counts as still the
visualiser too, and its settings come back from `shadertoy_look`.

**With a shader** (`enabled=true`, `shader=<path>`): as above with Shadertoy in
Waveform's place. The helper writes a presets file of its own,
`addon_data/script.copacetic.helper/shadertoy.json`, whose only preset is a copy of the
skin's shader (`shadertoy.glsl`, beside it) fed the audio. A line `#include "file.glsl"` in
the shader is replaced by that file, from the shader's own folder. The line must start
with `#include` and hold only that; the name is a file name, with no folder. The
included file's own `#include` lines stay as written. A file it names that can't be read
counts as a shader that can't be read (below). The files are joined before any
`#define` is set, so a `#define` in an included file takes an artwork call's value too.
An artwork call's
[`shader`](../plugins/artwork.md) gives the copy each song's colour, cover size and
darken, which a change of
shader keeps (the `shader_defines` property). One that reads `iChannel1` gets a picture
there, `shadertoy.png` in the same folder: black until an artwork call's `shader_picture`
fills it. Shadertoy's *Use own shader* and *Presets
file* settings are kept in the skin string `shadertoy_look`, then set to off and that
file. *Use own shader* can't be used: Kodi drops Shadertoy's hidden `lastpresetfile` setting (an empty
default with no `allowempty`), so every start plays preset 0 of the presets file
instead (`src/main.cpp`, Omega and Piers). Shadertoy draws every pixel opaque, so
the skin covers it as it would Waveform's lines. If Shadertoy can't be switched on, is
older than 22.1.2 (those can turn parts of the skin dark red or black), or
the shader can't be read, Waveform is tried as without a shader. Switching on again only
swaps the shader while Shadertoy already runs one, and changes nothing while Waveform
stands in for it: once Shadertoy is updated, switch off and on.

Each change of visualiser, on or off, is saved by Kodi straight away, as
[`set_kodi_setting`](#set_kodi_setting) does, so it survives a forced stop.

It runs once per switch, nothing is enforced afterwards. A visualiser reads its
settings when it starts, so a visualisation already on screen keeps its old look
until it next opens.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `enabled` | `true`, anything else | required | On or off. `1`, `yes` and `on` (any case) count as `true` too |
| `shader` | a `.glsl` path, `special://` included | empty | Run this Shadertoy shader instead of Waveform |

From a builder radiobutton, `{waveform_background}` is the field's new value:

```json
"onclick": { "type": "custom", "action": "RunScript(script.copacetic.helper,action=waveform_background,enabled={waveform_background})" }
```

---

## when_settled

Runs builtins once the skin has settled, for something to open by itself, such as a
first-run page, without landing over the helper's start-up build or the skin reload
after it, or under one of its questions. It waits until all of these have held for 2
seconds, checked every half second:

- Home is the active window, with no modal dialog over it and no screensaver;
- the helper is active in the skin (`helper_active` set);
- no build or reload is under way: `helper_reloading` empty (an editor's rebuild,
  `rebuild`, a start's build) and `helper_building` empty (any check of the service's
  outputs and the build it runs, a skin update's included, until the reload after it
  is sent; see
  [the service's properties](../service/index.md#window-properties-the-service-sets));
- no [clash check](#check_clashes) is waiting or asking (`helper_clashes_asking` empty);
- `quiet`, if given: a condition of the skin's own, such as its splash being gone.

Then, if `when` is given, it reads it once more: false runs nothing (the call has
become unwanted while it waited). Otherwise it runs `then`'s builtins in order. It
waits as long as it takes, and stops without running anything if Kodi exits or the
skin is left first.

One call waits at a time: a new call takes over, and the one waiting stops. So it can
sit in Home's `<onload>`, which runs again on every return to Home and after every
skin reload (a running script survives the reload), and still runs once. While a call
waits, `Window(home).Property(helper_when_settled)` holds its token; it is cleared
when that call ends.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `then` | builtins separated by `\|` | required | Run in order once settled |
| `when` | a Kodi condition | none | Read just before `then` runs; false runs nothing |
| `quiet` | a Kodi condition | none | Must hold for the 2 seconds too, with the rest |

Kodi doesn't split a parameter on commas inside brackets, so builtins and conditions
with arguments need no quotes. Don't quote the value alone (`then="…"`): Kodi cuts a
`key="value"` parameter to `key=` (`SplitParams`); quote the whole pair if you must.

Copacetic runs its set-up [wizard](#wizard) once after install. Home's onload calls
this while the skin string `setup_revision` is behind, and the wizard's first answer
(Later and Back included) writes it, so `when` stops a call whose wizard ran meanwhile,
from the settings button say. The splash is waited out with `quiet`, and the wizard's
own `when` stops it if Home was left while it loaded:

```xml
<onload condition="!String.IsEqual(Skin.String(setup_revision),2)">RunScript(script.copacetic.helper,action=when_settled,when=!String.IsEqual(Skin.String(setup_revision),2),quiet=String.IsEmpty(Window(home).Property(splash)),then=RunScript(script.copacetic.helper,action=wizard,file=extras/wizards/setup.json,when=Window.IsActive(home) + !System.HasActiveModalDialog))</onload>
```

---

## wizard

Runs a wizard the skin describes in a JSON file: one Kodi yes/no dialog per step, in
order, each answer running a list of [onclick](../builders/06-controls.md#onclick)
entries; a step with `options` is a select dialog instead. Kodi's own dialogs draw it,
so the skin's `DialogConfirm.xml` and `DialogSelect.xml` style it. Back
answers `back` (no entries unless the step has `on_back`); there is no going back a
step. A dialog closed as Kodi exits or the helper reloads the skin
(`helper_reloading` set) ends the wizard without running that answer's entries. So
that a real No isn't read that way, each step waits until `helper_reloading` is empty
(after an entry's reload, until your skin clears it) before it is asked. Any other
close with no button (a `ReloadSkin` or `Dialog.Close` from elsewhere) reads as No, as
Kodi reports it so.

One wizard runs at a time. While it runs, `Window(home).Property(helper_wizard)` is
set: `loading` until its first dialog, then `asking`, so a skin can cover the screen
from then on (Copacetic's `custom_wizard.xml`). A second call waits up to 5 seconds for
one to finish (one still loading may give up on its `when`), then does nothing. The
[clash question](#check_clashes) waits for it to clear, and for any reload.

When it ends, if it changed the [runtime state](../builders/09-runtime-state.md), the
builder output is rebuilt and the skin reloads, as a settings window does on close;
`helper_wizard` clears only once `helper_reloading` is set, so one cover hands over to
the other. Run from inside a settings window, it leaves that to the window, which
rebuilds as it closes.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `file` | path | required | The wizard's JSON file, relative to the skin's folder |
| `when` | condition | none | Read once loaded, just before the first dialog: false asks nothing, e.g. Home left meanwhile |
| `tag` | text | none | Asks only the steps with this `tag`, after the file's `intros` for it. None asks every step |

The file holds a `steps` list, and optionally `progress`: text with `{step}` and
`{steps}` (`$LOCALIZE[id]` is expanded), published before each step as
`Window(home).Property(helper_wizard_progress)`, e.g. "Step 2 of 7", with the numbers
alone in `helper_wizard_step` and `helper_wizard_steps` (for a track, say), for the
skin's dialog to show. It is set once the last dialog has closed, so the label never changes
on screen. The total counts the steps asked so far and those still to come whose
condition holds now, so it can grow when a step's condition turns true.
With a `tag`, only that run's steps count.

The file can also hold `intros`: an object of tag to a list of steps, asked first in
that tag's run and never in the full one, e.g. a welcome of its own. Copacetic asks
its set-up wizard's `music` steps again once music first appears in the library.

Each step:

| Key | What it does |
|---|---|
| `condition` | A Kodi condition, read as the step comes up: false skips it |
| `heading`, `message` | The dialog's text; `$LOCALIZE[id]` is expanded |
| `no`, `yes`, `custom` | Button labels. `custom` adds a third button, between the other two in most skins. A step with none of them is an OK dialog, answered `yes` |
| `focus` | `no` (default), `yes` or `custom`: the button focused as it opens |
| `on_no`, `on_yes`, `on_custom`, `on_back` | Entries run in order for that answer |
| `end` | Answers that end the wizard once their entries have run, e.g. `["no", "back"]` |
| `group` | Steps with the same group share one number in `progress`, e.g. an add-on's install, switch-on and sign-in |
| `tag` | A name for a part of the wizard: `tag=` runs only the steps that carry it. A full run asks them too |
| `counted` | `false` leaves the step out of `progress` (the property is cleared for it), e.g. a welcome |
| `options` | Makes the step a select dialog, under `heading`: an object of value to label, listed in order. Picking one answers `select` |
| `current` | With `options`: an infolabel read as the step comes up; the option with that value is focused, else the first |
| `on_select` | With `options`: entries run for a pick, each `{value}` in them replaced by the picked value |

An entry is a `custom` builtin (`action`) or a `runtime_script` action (`action` and
`kwargs`), run in the wizard's own script, so it returns once a window or dialog it
opens has closed. Two extra keys:

- `condition`: a Kodi condition read just before it runs; false skips it.
- `wait: true` (a `custom` builtin): wait for the dialogs it opens to close, as a
  `RunPlugin` returns at once. It waits up to 10 seconds for a dialog to open over the
  one beneath (none on Home, the settings window when run from one), then until none
  has been for 2 seconds.

A `dynamic_settings_window` entry that changes something rebuilds on close, the
wizard's earlier changes included, so those count as built; one closed with no change
leaves them to the wizard's own rebuild.

```json
{
  "steps": [
    {
      "heading": "Which age rating flags?",
      "options": { "BBFC": "BBFC (UK)", "MPAA": "MPAA (US)", "FSK": "FSK (Germany)" },
      "current": "Skin.String(rating_system)",
      "on_select": [ { "type": "runtime_script", "action": "set_runtime_field", "kwargs": { "mapping": "copacetic", "item": "views", "field": "rating_system", "value": "{value}" } } ]
    },
    {
      "heading": "Endless queue",
      "message": "Keep the music going with songs like the one playing?",
      "condition": "Library.HasContent(Music)",
      "no": "$LOCALIZE[351]",
      "yes": "$LOCALIZE[16041]",
      "focus": "yes",
      "on_no": [ { "type": "runtime_script", "action": "set_runtime_field", "kwargs": { "mapping": "copacetic", "item": "player", "field": "endless_queue", "value": "false" } } ],
      "on_yes": [ { "type": "runtime_script", "action": "set_runtime_field", "kwargs": { "mapping": "copacetic", "item": "player", "field": "endless_queue", "value": "true" } } ]
    }
  ]
}
```

```xml
<onclick>RunScript(script.copacetic.helper,action=wizard,file=extras/wizards/setup.json)</onclick>
<onclick>RunScript(script.copacetic.helper,action=wizard,file=extras/wizards/setup.json,tag=music)</onclick>
```
