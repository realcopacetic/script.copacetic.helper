# Art Details

Looks up a picture file on [Wikidata](https://www.wikidata.org) as a painting and
returns its standard fields: artist, year, medium, genre, collection, dimensions, what
it depicts and the English Wikipedia summary; a [`details.json`](#the-details-file)
beside the pictures corrects or adds to them, field by field, and works on its own,
with no look-up. The look-ups are for folders of paintings named
`Artist - Title (Year)`, the user's own choice of folders, or for pictures given a
Wikidata id, and run only on demand: for the item you serve it for, and for each
picture of a folder the user has just marked, its subfolders' too (below).

Three things must be true before anything is sent:

1. **Look up details on Wikidata** is on in the helper's settings (setting
   `wikidata`, on by default; your skin can test
   `Addon.SettingBool(script.copacetic.helper,wikidata)`).
2. The picture is given a Wikidata id (its `details.json` entry's `qid`, else
   `[Q…]` ending its name), in any folder; or it is in a folder the user marked, or
   under one, which lets its name be searched: the context menu's
   **Look up art details** on a folder in Pictures (see
   [Items the helper adds to the context menu](../script/actions.md#items-the-helper-adds-to-the-context-menu)).
   The marks are kept in `art_details_folders.json` in the helper's profile folder.
   A folder inside an archive (`zip://`, `rar://`, `archive://`) can't be marked, nor
   a `multipath://` folder (a source of several paths, or folders of the same name in
   them that Kodi shows as one): no picture's path starts with it.
   An entry whose `qid` is `null` is never looked up.
3. Your skin asks, by serving `info=art_details` for the focused item, or the user
   has just marked the folder: [**Look up art details**](../script/actions.md#art_details_folder)
   then has the service look up each of its pictures with no verdict kept, and those of
   the folders inside it, one at a time, one folder after another. Only pictures are looked up: a file whose extension Kodi lists as a picture
   (`xbmc.getSupportedMedia("picture")`), not `.cbz`, `.cbr`, `.zip`, `.rar` or `.rss`.

The setting, the mark and the id are tested again before every request, so nothing is
sent once one is undone, even for a picture already waiting its turn.

```xml
<content>plugin://script.copacetic.helper/?info=art_details&amp;folder=$INFO[Container.FolderPath]&amp;path=$INFO[ListItem.FileNameAndPath]</content>
```

Served, it is a row of a details list's probe ([served lists](../service/serve.md)): the
same params without the `plugin://…?` prefix. Pass `folder` and `path` last, with
`$INFO` and not URL-encoded, as [`clean_name`](clean_name.md)'s `path`.

An [artwork](artwork.md) call with `art_details=true` returns the same item properties
for its background picture, with its blur: no second call where a window already
blurs the picture (a slideshow's paused pill).

## The match

The file name is read as `Artist - Title (Year)`: quotes around the title are optional,
the year may be a range (`(1894-1895)`, `(1894-95)`), and words after a quoted title's
`from` are dropped (`'Behind the Great Wave at Kanagawa' from Cycle '36 Views…'`).
A `qid` in the picture's [`details.json`](#the-details-file) entry is the match, by id,
in any folder and with any name, or none: the file states it, so any of the work's
creators will do (the one the entry's or the name's artist names, else the first),
and an id that names no item is a miss. Failing that, a Wikidata id in square
brackets at the end of the name is the match, whatever the
title, when one of its work's creators (*creator*, P170) is the file's artist: their
names compared with case, accents and punctuation aside (a label over 150 bytes also
as [Save to Pictures](../script/actions.md#art_save) cuts it). It is for a work the
title can't pick out, such as one version of a series:
`Edvard Munch - 'Madonna' (1894) [Q18890420].jpg`. The work and its creators' labels
(English, else any language) are read by id from the wiki's API (two short requests,
kept 30 days), with no artist search, so a namesake the search would find first, or
an artist Wikidata doesn't list as a painter, can't come between. The artist shown
is that creator's label: the file's name, in Wikidata's case and accents, never
another language's name for it. Of a work by two hands, the creator the file names
is the artist; an *anonymous* creator matches only a file that says so, and is
credited with no `art_artist_qid`, as it names no artist to open (Wikidata's
*anonymous* and *unknown*). An old id
of a merged item still works: Wikidata answers it with the item it went into, whose
details are shown. The name must still read as `Artist - Title`.

Any other id (a typo naming another artist's work, no such item, an item that isn't
a work) is the match only when the name's search finds the painter and the id is one
of their works; otherwise it is ignored. The name is searched only in a marked folder:
elsewhere such an id is a miss.

Without an id that holds, in a marked folder, the artist is the first painter (occupation *painter*)
Wikidata's search finds for the name, else, in a second request, for each word searched
fuzzily, so a typo such as `Kandinksy` still finds Wassily Kandinsky. Its works come in
a request of their own, kept by the painter's id, so two spellings of one name share
them. Each work is scored against the title, on its labels and aliases in English,
German, French, Spanish, Italian, Russian, Japanese, Dutch and Norwegian, accents, case,
punctuation and small words (*the*, *of*, *off* …) aside, numbers to twenty as Roman
numerals (`Composition Seven` is *Composition VII*):

- how alike the two titles are; but a label whose words are only some of the title's
  scores by the share of the title it covers: at three words or more covering half of
  it, at least 0.75, more the more it covers; else that share, 0.6 at most, which no
  year bonus lifts to a match. So *The Great Wave off Kanagawa*
  matches `Behind the Great Wave at Kanagawa`, while *Green Forest* doesn't match
  `Yellow and Green Forest`, nor *Self-Portrait* `Self-Portrait with Bandaged Ear and
  Pipe`;
- plus 0.15 for an inception year in the file's years, 0.05 for one a year off, less
  0.1 for one further off;
- equal scores go to the work with the most Wikipedia sitelinks, the famous version.

A score of 0.8 or more is a match; anything less shows nothing. A title of `Untitled`
alone matches no work, as an artist may have dozens labelled so: such a file matches
only by the id in brackets, as Save to Pictures names it.

## When it asks

Each file's verdict, a match or a miss, is kept by its path and modification time for
a year, with the id it was given: a file is looked up once, and again only when it
changes, its given id changes (a `qid` added to or changed in its `details.json`), it
is refreshed
([`art_details_refresh`](../script/actions.md#art_details_refresh)) or a year has
passed (so a moved or deleted file's verdict goes in time). The answers it came from
(an artist's works, a painting, a summary) are kept 30 days; a painting saved by a
helper version whose look-up answered differently counts as missing when a file is
next looked up, while a verdict already kept stands until then.

Look-ups run in the service only. A served call reads the verdict from the cache; a
file not looked up yet is looked up on a thread of its own, one file at a time, and its
list is served again when the verdict lands, as long as that arrival is still the
window's last; meanwhile the item has no `art_*` properties. It asks only while the
window or dialog that served it is open: one that closes asks nothing more, and its
next opening asks again. A plugin call reads kept verdicts only and starts no look-up.

Every request waits its turn, a second apart, in its host's queue: the Wikidata query
service's, the wiki's API's (an id in brackets) or Wikipedia's (the summary). The query
service allows each client 60 seconds of query time a minute, so its next request also
waits as long as the last query took (8 seconds after an 8-second query), keeping to
half of that. It limits clients hard when it is busy: a `429` holds that host's
requests for its `Retry-After`, while the info screens' [Wikidata
details](metadata.md), asked of the wiki's API, go on. A request with a fresh answer
cached waits for nothing; any other waits a busy queue out before asking, a second at
a time while its list is still wanted. After a `429`'s hold it asks again: a served
call's, after each hold, one request per hold, while its window or dialog is open;
any other (a marked folder's walk, Save to Pictures), once more. A look-up stopped,
or refused, keeps no verdict, so the next visit asks again. A
[refresh](../script/actions.md#art_details_refresh) waits for nothing: pressed while a
queue is busy, it leaves the verdict as it is. Requests carry the helper's contact
User-Agent; no key is needed.

## Params

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `folder` | the listing's folder | none | Published as `art_details_checked`, and as `art_details_folder` while it is marked; leave it out where there is no listing (picture info over the slideshow), and both stay as they are |
| `path` | a picture's or folder's path | none | The file to look up; a folder (its path ends in a separator) publishes its mark state. Without it the item has no properties, and only `folder` is published |
| `chip_row` | pixels | none | Fit the chips to a row this wide: `art_chip1` … hold only the chips that fit, from the first; one too wide for the room left is left out, and the next tried |
| `chip_font` | a font in your `Font.xml` | none | The chips' font, measured as Kodi lays it out |
| `chip_padding` | pixels | `0` | A chip's `textoffsetx`: its text is this far in from each end |
| `chip_gap` | pixels | `0` | The row's `itemgap` |
| `chip_max` | pixels | none | A chip's widest (`<width max="…">auto</width>`) |
| `chip_upper` | `true` | — | The chips' font draws capitals (`<style>uppercase</style>`) |
| `summary_lines` | lines | none | Cut `art_summary` to fit this many lines, at a sentence where one ends in them, else with `...` |
| `summary_width` | pixels | — | The summary's width |
| `summary_font` | a font in your `Font.xml` | — | The summary's font |
| `story_bio` | `true` | — | With `story_width` and `story_chip_font`: the painting's band (`wikidata_depicts_*`, `wikidata_collection_1`), fitted as [`art_artist`](#infoart_artist)'s Biography band, in the same `story_*` params (captions `story_caption_depicts`, `story_caption_collection`) |
| `camera_make`, `camera_model`, `exposure_time`, `focal_length` | `$INFO[Slideshow.CameraMake]`, `$INFO[Slideshow.CameraModel]`, `$INFO[Slideshow.ExposureTime]`, `$INFO[Slideshow.FocalLength]` | none | Kodi's labels for the picture on screen, for the item's tidied ones. Before `path`, like every other param |

## The item

One item. On a match, or a [`details.json`](#the-details-file) entry, it carries these
properties, each field the entry gives over the match's (one it sets to `null` or
`""` empty); with neither (no match, not looked up yet, the setting off, and no
entry) it carries none. A field neither gives is empty: your skin falls back to
Kodi's own labels (`ListItem.PictureHeadline` …) for it.

| Property | Value |
|---|---|
| `art_found` | `true` on any answer, a match or an entry; test it, not `art_qid`, as an entry need not have an id, and `art_qid` can come from an entry alone (no match yet, or the setting off) |
| `art_pending` | `true` while the picture's look-up runs and its entry's fields are served meanwhile ([below](#mark-state)) |
| `art_path` | The `path` param: the picture or folder the answer is for |
| `art_kind` | What the picture is, so your skin can caption the artist (*Photographer*): the entry's `kind` (empty for `null`); else `photograph` for an entry with a photograph's own field (`published_in`, `issue`, `commissioned_by`, `print_type`); else the match's Wikidata type: `painting`, `photograph`, `print` or `drawing`, a subclass of one counting as it (a woodblock print is a `print`, a colour photograph a `photograph`), the first of those four in that order for a work of several; else `painting` for any other match, and for an entry with an id (its `qid` or the file name's `[Q…]`) and no match: not answered, not found, or the setting off (the name search finds painters' works); else empty: neither the entry, an id nor a match says, so your skin can go by Kodi's tags (a camera in the EXIF, say) |
| `art_title` | The painting's English title, else the file's; `Untitled` for none, and for a file titled by its own Wikidata id (`'Q910202' [Q910202]`, as [Save to Pictures](../script/actions.md#art_save) once named a work with no English label) |
| `art_artist` | The artist's English name |
| `art_year` | The earliest inception year, else the file's |
| `art_medium` | Paint on its surface, as `Oil on canvas` from *oil paint* and *canvas* (the painting surface, or a support such as canvas, panel, wood or paper); else the materials in turn |
| `art_genre` | The first genre, as Wikidata names it (`landscape art`) |
| `art_collection` | The current collection with an English name; *Private collection* where Wikidata knows only that every one is unknown |
| `art_dimensions` | Height by width, as `73.7 × 92.1 cm` |
| `art_depicts` | Up to three things it depicts, comma-separated |
| `art_summary` | The English Wikipedia summary (cut to `summary_lines`) |
| `art_published_in`, `art_issue`, `art_commissioned_by`, `art_print_type` | A photograph's fields, from its entry, served while `art_kind` is `photograph` or empty; its `print_type` is its `art_medium` too |
| `art_extra_1_label`, `art_extra_1` … `_4` | The entry's own chips (`extra`), in order: each one's label (`""` for none) and value |
| `art_<field>_hidden` | `true` for each field the entry sets to `null` (`art_summary_hidden` …): leave out your fallback to Kodi's labels for it too |
| `art_chip1` … | Medium, genre, collection and dimensions, then a photograph's published in (with its issue, as `Life • Vol. 1, No. 1`, or alone while that doesn't fit) and commissioned by, then the entry's own chips as `Label: value` (the value alone with no label), empty ones left out (with `chip_row`, those that fit) |
| `art_qid`, `art_artist_qid` | The painting's and the artist's Wikidata ids; no artist id for an *anonymous* or *unknown* creator |
| `art_enwiki` | The English Wikipedia article's title |
| `camera`, `exposure_time`, `focal_length` | Returned with or without a match: the make and model, the make left out where the model opens with it (`Canon EOS R6`), `1/250 s` for Kodi's `0.0040s (1/250)`, and `23 mm` for its `23.00mm`. A time over a quarter of a second is given in seconds, to one decimal place (`0.5 s`, `2 s`). None for a label you don't pass. Only `info=art_details` returns these: an artwork call with `art_details=true` has none |
| `wikidata_depicts_1`, `_2`, `wikidata_collection_1` | With `story_bio`: the band, the first two things it depicts and its collection (*Private collection* as `art_collection`), two chips a column, no count; while they overflow, Collection goes first, then Depicts' second chip (`wikidata_{column}_caption_wide` too) |

### Mark state

The serve also sets Home window properties, which the context menu's items and
your skin compare with paths (`art_details_marked` and `_unmarked` while the setting
is on):

| Property | Value |
|---|---|
| `art_details_checked` | The `folder` param: the last listing served |
| `art_details_folder` | The `folder` param while an answer may come: it is marked or under a marked folder (the setting on), or it holds a `details.json`; else cleared |
| `art_details_marked` | The served folder's path while it is marked itself |
| `art_details_unmarked` | The served folder's path while neither it nor a folder above it is marked |
| `art_details_no_file` | The served folder's path while it holds no `details.json` (one that doesn't parse counts as one) and its subfolders are its path and names (not a `multipath://` source, an archive, a UPnP server or a plugin's folder) |

So **Look up art details** shows on a folder only once your skin has served it, and
neither item shows on a folder inside a marked one: it follows its parent. **Make
details file** ([`art_details_file`](../script/actions.md#art_details_file)) shows
only on a served folder with no `details.json`, so it never writes over yours, and
only while the `wikidata` setting is on (the property is published either way).

A skin can hold a picture's text until the serve answers where it may match, so its
own labels never show first and change: while `art_details_checked` isn't the
listing (a listing not served yet) or `art_details_folder` is. A picture given an id
in an unmarked folder with no `details.json` isn't held: its answer comes a moment
later, so show it behind a fade.

A picture with a `details.json` entry whose look-up is still running is served with
the entry's fields and `art_pending` `true`; the look-up's end is always served again,
answered or not, without `art_pending`. So hold its text while `art_pending` is set,
up to your short hold, then show the entry's fields, and swap to the answer behind a
dip (two copies of the text taking turns by alpha). A look-up that ends unanswered
isn't asked again for that picture until the next visit, so no late answer changes
it in view. `art_path` holds the `path` the answer is for: compare it with the
focused item's, so the text hides on the frame focus moves on.

Served for a folder (its path ends in a separator), the item carries that folder's
own entry, the `folder` block of the `details.json` inside it (not its `defaults`),
as the item's properties above: a painter's folder can show the painter.

## The details file

A `details.json` in a folder of pictures holds what the helper shows for them, beyond
what Kodi reads from the files: a title, an artist, a year, a medium, a note longer
than a tag's 255 bytes, a Wikidata id, or chips of your own. It is read locally, so it
works whatever the `wikidata` setting, in any folder, marked or not. It never repeats
Kodi's own fields: those stay in the pictures' tags ([Tagging pictures for any
skin](#tagging-pictures-for-any-skin)).

```json
{
  "version": 1,
  "folder": {"artist": "Franz Marc", "artist_qid": "Q44054"},
  "defaults": {"artist": "Franz Marc", "artist_qid": "Q44054", "kind": "painting"},
  "files": {
    "Franz Marc - 'Tiger' (1912).jpg": {
      "qid": "Q2358487",
      "collection": null,
      "extra": [{"label": "Seen", "value": "Lenbachhaus, 2019"}]
    },
    "Franz Marc - 'Blue Horse I' (1911).jpg": {
      "title": "Blue Horse I",
      "year": "1911",
      "medium": "Oil on canvas",
      "summary": "A longer note than an IPTC caption can hold."
    }
  }
}
```

**The format** (a public contract: keys are only ever added, and a key's meaning never
changes within a `version`):

- Plain JSON in UTF-8 (a byte-order mark is fine). There are no comments: a key
  starting with `_` is a note and is ignored.
- At the top: `version` (`1`), and any of `folder` (the folder itself, shown on its
  tile in the folder above), `defaults` (laid under every file's entry: a painter's
  name and id once for the folder) and `files` (each file's entry, by its name with
  its extension). `defaults` never flow into `folder`.
- A file's name matches as written, else with case and Unicode form aside (macOS
  writes accented names decomposed). An entry for a file that isn't there is ignored.
- An entry's keys are the served properties' names without `art_`. A field the entry
  leaves out has no say: Wikidata's value stands (else your skin's fallback to Kodi's
  tags). `null` or `""` hides it, chip included, whatever Wikidata or the tags hold;
  in a file's entry it hides a default too.
- Values are text, written as they should read (`"c. 1912"`, `"1911–12"`,
  `"73.7 × 92.1 cm"`); a number is read as its text. `depicts` is a list; a single
  text is a list of one. `kind` is read in any case.
- `qid` and `artist_qid` are Wikidata ids, `Q` and digits (in any case); anything
  else is ignored and never sent. `qid` names one work, so an id is read only in a
  file's own entry: one in `defaults` is ignored. `"qid": null` in `defaults` does
  apply: none of the folder's pictures is looked up (a subfolder of a marked folder
  opting out), unless a file's own entry gives an id.
- An unknown key (at the top or in an entry), and a newer `version`, are ignored
  (logged at debug), never an error, so a file written for a newer helper still
  reads. A value of the wrong kind (a list where text goes, an object, `true`) drops
  only that field, and an entry that isn't an object only that entry, logged at
  debug. A file that doesn't parse is logged with its traceback and read as none
  until it changes.

| Key | What it does |
|---|---|
| `qid` | The work's Wikidata id: the match, looked up in any folder while the setting is on (it beats `[Q…]` in the name, which stays a fallback); `null` asks nothing of Wikidata for the file |
| `kind` | `painting`, `drawing`, `print`, `photograph` …: served as `art_kind`, over Wikidata's type; `photograph` turns its own fields on, and any other kind turns them off. Left out, an entry with a photograph's own field is a photograph, else the match decides ([`art_kind`](#the-item)); a `kind` from `defaults` gives way to a photograph's field in the file's own entry; `null` leaves `art_kind` empty and keeps a photograph's fields |
| `title`, `artist`, `artist_qid`, `year`, `medium`, `genre`, `collection`, `dimensions`, `depicts`, `summary`, `enwiki` | As [the item](#the-item)'s; `artist_qid` `null` gives no artist page |
| `published_in`, `issue`, `commissioned_by`, `print_type` | A photograph's: with no `kind`, any of them makes the picture one (in the file's own entry, even over a `kind` from `defaults`); `print_type` takes the medium's place |
| `extra` | Chips of your own after the standard ones, up to four: `[{"label": "…", "value": "…"}]`; one with no value is left out; `null` hides the defaults' |

**Who wins**, field by field: the details file, then Wikidata, then Kodi's own tags
(your skin's), then the file's name. **When it is read:** each folder's file is kept
in the service by its path and modification time, a folder with none too, and its time
is checked once a visit: a listing's first serve (`folder` changed) starts a visit, and
[Save to Pictures](../script/actions.md#art_save) starts one, so an edited file shows
at the next listing and scrolling asks nothing more;
[`art_details_refresh`](../script/actions.md#art_details_refresh) has every file read
again, changed or not (an edit within the same second as the last read). A file that
isn't there is tested with `xbmcvfs.exists`, never stat'ed. A plain plugin call reads
the file each time. Shares are read through Kodi's file system.
[Save to Pictures](../script/actions.md#art_save) writes a saved work's `qid` into the
folder's file, keeping everything else as you wrote it. It writes only a file it has
read and parsed, or makes one where the folder lists without it; if one appears
meanwhile it is kept. Two saves into one folder at the same moment (two devices) can
lose one id: that work then saves again under its `[Q…]` name. To start a file, the
context menu's **Make details file**
([`art_details_file`](../script/actions.md#art_details_file)) lists a folder's
pictures with empty entries and their matches' artist.

## Tagging pictures for any skin

Kodi shows a picture's own details only from **JPEG** files (`.jpg`, `.jpeg`), and
only with *Settings › Media › Pictures › Show EXIF picture information* on (the
default). It reads two kinds of tag and ignores the rest:

- **IPTC (IIM)**: Headline (the title), By-line (the artist or photographer),
  Caption/Abstract (a description, 255 bytes at most), Keywords, Date Created, City,
  Sub-location, Province/State, Country, Copyright Notice, Credit, Source.
- **EXIF**: Date/Time Original (date taken), Image Description (a longer
  description, up to 2000 bytes), camera, exposure and GPS.

**XMP is ignored**, and so are EXIF Artist and Copyright: a tool that writes only XMP
(as many do by default) leaves Kodi with nothing. Write IPTC in UTF-8, as Kodi passes
the bytes through unconverted. With ExifTool:

```
exiftool -codedcharacterset=utf8 -IPTC:Headline="Tiger" -IPTC:By-line="Franz Marc" -IPTC:Caption-Abstract="Oil on canvas, 1912." Tiger.jpg
```

PNG, WebP, HEIC and TIFF files show their name, date and size only. For anything
longer, or for fields Kodi has no tag for, use a [`details.json`](#the-details-file)
beside the pictures.

## Search

`info=art_search&query=…` finds pictures for a search rail, from what is already kept
and nothing else: each looked-up picture's verdict, in folders marked now or given an
id, with its `details.json` entry laid over it. It never sends a request and lists no
folder, so a picture shows only once a serve has looked it up (one with an entry and
no look-up isn't found).

```xml
<content>plugin://script.copacetic.helper/?info=art_search&amp;limit=30&amp;query=$INFO[Window(home).Property(search_query)]</content>
```

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `limit` | a number | `30` | The most pictures listed, the best first |
| `query` | search text, last | none | The words to find; none lists every match, and text with no word in it (emoji alone) nothing |

Kodi passes a plugin URL's options as written, still percent-encoded, so `query` is
decoded once, then its JSON escapes are read (`ô`), as
[`set_search_query`](../script/actions.md#set_search_query) writes them; plain text
works too. Two things plain text can't carry: a `|` ends a plugin URL's options in Kodi,
and text such as `&limit=` inside the query starts a param of its own. Both pass
percent-encoded, as `set_search_query` writes them. Pass the query last.

Every word of the query (case, accents and punctuation aside) must be in one of these,
tried in turn; the first that holds them all ranks the picture:

1. the painting's title;
2. its artist;
3. its details: title, artist, collection, what it depicts, and the artist's movements
   where the [artist page](#the-artist-page) has been kept;
4. the file's name (a picture with no match too).

Within a rank, matches come before misses, then by artist, year and title. With no
query, every match, by artist, year and title. Each item's path is the picture, so
Kodi's own select shows it full screen; it is labelled with the title (else the file
name), `label2` the artist, the picture as `thumb`, and the [item's](#the-item)
`art_*` properties but `art_summary`. Only pictures are listed (as the look-ups), and
nothing while the `wikidata` setting is off.

The best `limit` matches are checked against the disk, and no others: one moved or
deleted is left out, and the list isn't filled up past it, so it may hold fewer than
`limit`. Its verdict is kept until it ages out (a year); a visit to its new place looks
it up there.

## The artist page

A matched painting's `art_artist_qid` opens its artist: `info=art_artist` for the
details and biography, `info=art_rail` for three rails of pictures. Both take the
artist's `qid` and ask only while the `wikidata` setting is on; no folder needs
marking, as the artist comes from a match.

```xml
<label>info=art_artist&amp;qid=$INFO[Window(home).Property(art_artist)]</label>
<label>info=art_rail&amp;kind=gallery&amp;qid=$INFO[Window(home).Property(art_artist)]</label>
```

Served, each reads the answers kept for it, whatever their age; one missing or older
than 30 days is asked on a thread of its own, one request at a time with the look-ups,
waiting out a busy queue or a `429`'s hold as they do, and only while the page is open
(one closed, portrait included, asks nothing more; its next opening asks again); its
list is served again when the answer differs. A plugin call reads kept answers only.
An artist's page or rail saved by a helper version whose look-up answered differently
counts as missing. The setting is tested again before each request.

> **Serve these calls.** A plain `plugin://` call (a list's `<content>`, a path) asks
> nothing, of Wikidata or of Commons: it lists only the answers and the pictures the
> service has already fetched for a [served](../service/serve.md) call. A skin that
> only ever makes plugin calls gets an empty page and rails, or tiles with no picture.
> Serve `art_artist` and each `art_rail` into a hidden list of your own; a visible
> rail may then be a plugin call built from that list (its `rail` and `tiles`), which
> lists what the serve fetched.

[`art_artist`](../script/actions.md#art_artist) moves the page to another artist (a
Similar artists or Influenced tile) and keeps a short Back history.

### info=art_artist

One item, labelled with the artist's English name, its portrait (Wikidata's image,
960 pixels wide, as a [picture the helper fetched](#pictures-from-commons)) as
`thumb`, fetched with the page so both land together; empty until the picture is in.
Until its answer lands, a blank item with no properties.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `qid` | an artist's Wikidata id | required | The artist |
| `story_bio` | `true`, `false` | `false` | Also return the Biography line (`wikidata_member_of`) and band (below) |
| `based_on_font`, `based_on_width` | a font in your `Font.xml`, pixels | — | With `story_bio`: cut `wikidata_member_of` to one line of that width, as [metadata](metadata.md#parameters) cuts Based on |
| `story_width`, `story_chip_font`, `story_chip_padding`, `story_chip_max`, `story_chip_upper`, `story_gap`, `story_chip_gap`, `story_scroll`, `story_caption_font`, `story_caption_known_for`, `story_caption_genre`, `story_caption_worked_in` | as [metadata](metadata.md#parameters)'s | as there | With `story_bio`: fit the band, as the metadata serve fits its story band; no band without `story_width` and `story_chip_font` |
| `heading_font`, `heading_width` | a font in your `Font.xml`, pixels | — | Return `heading_lines` for the artist's name |

| Property | Value |
|---|---|
| `art_name` | The artist's English name |
| `art_occupation` | *Painter* where Wikidata lists it, else the first occupation |
| `art_life` | Birth and death years, as `1775–1851` (a decade or century where Wikidata knows no more: `1650s–1688`); the birth year alone for a living artist, `–1851` with only the death known |
| `art_born`, `art_died` | The date to Wikidata's precision (`23 April 1775`, `April 1775`, `1775`, `1770s`, `18th century`; `15 March 44 BC`, `5th century BC` before year 1), a date entered as Julian in its own calendar (`6 March 1475`), then the place |
| `art_teacher`, `art_teacher_more` | The first two teachers (*student of*), and how many more |
| `art_movement`, `art_movement_more` | The first movement, and how many more |
| `art_nationality` | The first country of citizenship's English demonym (the one with no start date, else the earliest: `Russian` for Kandinsky), the adjective (`British`) where Wikidata lists a noun (`Briton`) too |
| `art_paintings` | How many paintings Wikidata credits to the artist |
| `art_influence`, `art_influence_more` | The first two the artist was influenced by, and how many more |
| `art_biography` | The English Wikipedia summary, whole: pass it to [`text`](text.md) to draw it as a page |
| `wikidata_member_of` | With `story_bio`: the artist's memberships (P463), `Royal Academy of Arts`, cut as the [metadata](metadata.md) serve cuts it (`based_on_font`, `based_on_width`) |
| `wikidata_known_for_1`, `_2`, `wikidata_genre_1`, `_2`, `wikidata_worked_in_1`, `_2` | With `story_bio`, `story_width` and `story_chip_font`: its Biography band, Known for: the artist's notable works (P800) of which it is creator (P170), architect (P84) or illustrator (P110), not an event such as Turner's *Battle of Trafalgar*, and its three works with the most Wikipedia sitelinks, ranked together by sitelinks (a notable work can be a minor version: Munch's names a *Scream* with 2 sitelinks, not the famous one), genres (P136) and work places (P937), fitted as the metadata serve's story band (the same `story_*` params, captions `story_caption_known_for`, `_genre`, `_worked_in`; `wikidata_{column}_caption_wide` too): two chips a column, no count; while they overflow, Worked in goes first, then Genre's chips, then Known for's second |
| `heading_lines` | With `heading_font` and `heading_width`: the lines, 1 or 2, the name takes, as the metadata serve's |
| `wikidata_pending` | `true` on a served page whose saved answer was stale and is being asked again: the page is served again when it lands, so a skin can hide it for that serve |
| `art_portrait_pending` | `true` on a served page whose portrait is being fetched (a Commons `429` held it back): the page is served again when the fetch ends, with `thumb` or, if the picture was refused, without this property, so a skin can hold or fade in the backdrop rather than swap it in |

An item with no English label, and an unknown value, is left out; an empty field is
an empty property. Pages saved before the Biography band was added have none of it
until they are asked again.

### info=art_rail

| Param | Accepted values | What it does |
|---|---|---|
| `qid` | an artist's Wikidata id | The artist |
| `kind` | `gallery`, `similar`, `influenced` | Which rail |
| `ask` | `true` (default), `false` | `false`: a served rail lists what is kept and asks nothing, of Wikidata or Commons. For a rail that can't be seen yet (below the fold): pass `false` until it can come into view, then `true`, which serves it again and asks. Each rail's query costs the query service's time limit, so an artist page asking only what can be seen leaves room for the next page |
| `focused` | `true` (default), `false` | `false`: a served rail fetches the pictures of its first two screens (12) only. Pass `false` until the rail first takes focus, then `true`, which serves it again and fetches the rest: a rail nobody scrolls costs 12 pictures, not 30 |
| `list` | a control id | The list in your skin that shows the rail (not the hidden one it is served into). While it has focus its pictures are fetched first, from its cursor outwards, so a fast scroll fills where it stops. Without it, in the rail's order |

- `gallery`: the artist's works with a picture, its Known for works (as `art_artist`
  ranks them: notable or among its three most-sitelinked) first, then by Wikipedia
  sitelinks;
- `similar`: painters of the artist's movements born within 35 years of it, the 60
  with the most sitelinks, of whom those with five paintings or more on Wikidata (an
  occupation and a painting let in a writer who also painted), by sitelinks;
- `influenced`: those whose *influenced by* names the artist, by sitelinks.

Up to 30 items, each labelled with its English name (a work with none is `Untitled`,
as [Save to Pictures](../script/actions.md#art_save) names it; an artist always has
one), `label2` a
work's earliest inception year, its picture 960 pixels wide as `thumb` once
[fetched](#pictures-from-commons) (until then `DefaultPicture.png` for a work or
`DefaultActor.png` for an artist, so the item shows your fallback icon), a path of the artist's own (`art_rail/<artist>/<item>`, so a list doesn't
follow its selected item into another artist's rail), and:

| Property | Value |
|---|---|
| `qid` | The work's or artist's Wikidata id |
| `full` | The picture 1920 pixels wide, Commons' URL, for `ShowPicture` |
| `rail` | The rail's own params, `info=art_rail&kind=…&qid=…`, without `ask`, `focused` or `list`: build a plugin call that lists a served rail from it (`plugin://script.copacetic.helper/?$INFO[Container(…).ListItemAbsolute(0).Property(rail)]`), so flipping those params serves the hidden list again without re-listing the visible one |
| `tiles` | How many of the rail's pictures are in: a list whose path reads it (`&tiles=$INFO[Container(…).ListItemAbsolute(0).Property(tiles)]`) is listed again as they land |
| `creator` | On a work (`gallery`): its artist's Wikidata id, which the context menu's **Save to Pictures** and **Save to…** test ([`art_save`](../script/actions.md#art_save)) |
| `hide_add_remove_favourite` | `true`: Kodi leaves out its **Add to favourites**, which would keep a helper path that opens nothing |

`ShowPicture` takes the URL as a path: Kodi asks the server for its type, then loads
it as any picture, in a slideshow of one that replaces the one running. The slideshow
opens as a dialog over what is open, so close your own dialogs first, at once
(`Dialog.Close(…,true)`), keeping the URL in a property for the call after them.

[`art_details_refresh`](../script/actions.md#art_details_refresh) marks the artist's
page stale too: its next serve asks again.

### Pictures from Commons

The portrait and the rails' pictures are fetched by the helper, never by Kodi: each
once, with the helper's contact User-Agent, into
`special://thumbnails/script.copacetic.helper/commons/`, and served as that local
file, which a blur of it reads too. Kodi asks a web picture's server again on every
draw that fails, which Wikimedia answers with `429 Too Many Requests`; a local file
never asks. A served call lists the pictures already in and asks the rest aside while
its page is open, one at a time, a second apart, in the rail's order: a turn ends once
six (a screenful) have landed, twelve once the rail has some, and the list is served
again after each turn that landed any; with `focused=false`, past the first twelve none
is asked. Rails wait on each other, the one asked first going first; the artist's
portrait, and a rail without `list=`, go before a rail with it. With `list=`, on every rail, the
rail whose list has focus goes before the others and fetches the pictures nearest its
cursor first; a turn then also ends, so the list is served again, once the cursor's
picture, its neighbours' or its screen's are all in and one of them landed in this
turn. That is checked after each picture, so moving the cursor to a picture the turn
fetched earlier shows it with the next one. A plugin call lists those in and asks nothing.
[`clear_cache`](../script/actions.md#clear_cache) deletes them all, and the
service's daily tidy the old ones; either way a picture is fetched again the next
time a page shows it.

A `429` holds every picture request for its `Retry-After`, waited out while the page
is open, and the picture it refused is asked once more after it; Wikidata's queues are
its own. A picture refused otherwise (a `404` for a week; a failure, or a file that
isn't a picture, for 5 minutes) is passed over: a rail's item keeps its fallback icon
and the portrait stays empty. A
picture is fetched again 30 days after it was fetched (the daily prune deletes it),
and the same prune trims the folder to 200 MB, deleting the pictures fetched longest
ago first (between prunes it can grow past that). Kodi draws a picture under
`Thumbnails` as it is, so it keeps no second copy of its own; the helper keeps each no
larger than that copy would be (1280×720, or 1920×1080 for a 16:9 picture), so it
takes no more memory on screen.
