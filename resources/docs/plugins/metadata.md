# Metadata Helpers

The `metadata` plugin path returns a cleaned-up copy of the focused item's details on a
single list item. It reads the item's infolabels, tidies them, can add details from
TMDB, and can cut a long plot to fit a set number of lines.

---

## `metadata`

```xml
<control type="list" id="9100"><!-- hidden helper container; id is an example -->
  <itemlayout />
  <focusedlayout />
  <content>plugin://script.copacetic.helper/?info=metadata&amp;target=50&amp;focus_guard=$INFO[Container(50).CurrentItem]&amp;type=$INFO[Container(50).ListItem.DBType]&amp;id=$INFO[Container(50).ListItem.DBID]&amp;random_pick=true</content>
</control>
```

Then read it with `Container(9100).ListItem.Genre`, `Container(9100).ListItem.Studio`
and so on.

**Served.** As a [served list](../service/serve.md) (Copacetic's `9000` with probe
`6900`, `9100` with `6901`, or an info dialog's own), the probe holds these params without
the `plugin://…?` prefix. TMDb is then read from the cache only and fetched on a thread
of its own; the list is served again once the answer lands, if the item is still the
one served.

### Parameters

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `target` | container id, or `item` | — | Container whose focused item is read. Omit to use `Container` (the current container); `item` reads the window's own item (an info dialog's). |
| `type` | `movie`, `tvshow`, `season`, `episode`, `set`, … | — | The item's `DBType`. Used for TMDB lookups and for sets (see Studio below). |
| `id` | number | — | The item's `DBID`. Used for TMDB lookups, for album artists and set studios and years (see below), and to keep the `random_pick` choice. |
| `random_pick` | `true`, `false`, `genre`, `director`, or both, comma-separated | `false` | Return one director and one genre picked at random, instead of all of them. `genre` picks the genre alone and keeps every director (for a rail that follows them all, as [`director_credits`](library.md#actor_credits-director_credits-writer_credits-genre_credits-studio_credits-artist_credits) can); `director` the director alone; `director,genre` both, as `true`. The same item gets the same pick until Kodi restarts, and `genre` picks the same genre as `true`. |
| `genre_aliases` | `text:name,text:name,…` | — | With a `random_pick` that picks the genre (`true`, `genre`, `director,genre`): if the picked genre contains `text`, it becomes `name`. URL-encode spaces (`Hip-Hop:Hip%20Hop`). |
| `genre_chips` | number | — | Also return the genres as chips in `genre_first`, `genre_second` and `genre_more` (below): two chips while the two names, and the second's ` +N` when more are left, hold this many characters together, else one. For a monospaced chip font, the characters that fit the space two chips get. An episode with no genre (a served one: Kodi's library episodes carry their show's) takes its show's. |
| `mood_chips` | number | — | With `type=artist`: also return its moods (`ListItem.Property(artist_mood)`) as chips in `mood_first`, `mood_second` and `mood_more`, fitted as `genre_chips` fits the genres. |
| `genre_row` | number | — | Also return the first this many genres one by one, in `genre_1`, `genre_2` … (below), for a row of chips that shows them all. With `chip_font` (and `chip_padding`, `chip_gap`, `chip_upper`, `chip_max`, as `info=art_details` takes them), also each chip's start in the row, from the first chip's, as bits (below), so a skin can slide the row to put any chip where the first one starts. |
| `genre_paths` | `true`, `false` | `false` | With `genre_row`: also return each of those genres' listing in the item's library, in `genre_N_path` (below), for a chip that opens it. |
| `album_format` | `true`, `false` | `false` | With `type=album` and `id`: also return the album's most common audio format across its songs, in `format_codec` and `format_samplerate` or `format_bitrate` (below). |
| `most_played` | `true`, `false` | `false` | With `type=album` or `type=artist` and `id`: also return the song of the album, or of the artist, with the most plays, in `most_played` (below). From Kodi's own play counts, in one library call that returns two songs however many the artist has. |
| `compilation_artists` | `true`, `false` | `false` | With `type=album` and `id`: for a compilation, also return its main track artists in `compilation_artists` (below), from your library alone. |
| `one_track_album` | `true`, `false` | `false` | With `type=song` and `id`: also say whether the song is its album's only song (a one-track single, which Kodi stores as an album of one song), in `one_track_album` (below). One library call that returns two songs however many the album has. |
| `artist_links` | number | — | With `type=album` or `type=song` and `id`: also return up to this many of its artists, and a song's album, in `artist_1`, `artist_2` … and `album_1` (below), each with its library id, for buttons that open them. |
| `name_counts` | `true`, `false` | `true` | `false`: `compilation_artists`, `wikidata_labels` and `wikidata_instruments` name their values with no count of the rest (`Ed Banger Records, Because Music`, not `… +2`). |
| `wikidata` | `true`, `false` | `false` | With the helper's `wikidata` setting on: also return Wikidata details of a movie or TV show (found by its TMDB id, else its IMDb id; a season or episode by its show's, from the library by `ListItem.TvShowDBID`), an artist (its MusicBrainz id) or an album (its MusicBrainz release group), in the `wikidata_*` properties (below). An item with none of those ids is never looked up. Only answers already saved are returned; in a served list a missing or stale one is asked for on a thread of its own, only while the list's window or dialog is open (one that closes asks nothing more; its next opening asks again), and the list is served again when it lands. Details saved by a helper version that looked up fewer values count as stale: returned (without the newer values) and asked for again. |
| `place_chips` | number | — | With `wikidata=true` on an artist: the characters its date chip and its `wikidata_place` chip hold together; a longer place is cut to the rest and ends with `…`. The date is a person's or character's Born (else Formed), any other type's Formed (else Born), as MusicBrainz's type (`ListItem.Property(artist_type)`) has it. As `genre_chips`, for a monospaced chip font. |
| `based_on_font`, `based_on_width` | a font name from your `Font.xml`, number (skin pixels) | — | With `wikidata=true` on a movie or TV show: `wikidata_based_on` cut to one line of that width, at a word, ending `...`, measured as Kodi draws the font (as `truncate_font`). Without both, or with a name not in `Font.xml`, it is returned whole. |
| `story_width` | number (skin pixels) | — | With `wikidata=true` and `story_chip_font` on a movie, TV show, season or episode (a season's or episode's is its show's, worded by the show's title and year): return its story band, chips in columns (Set in, About, Universe, Part of, Filmed in, Original language, Awards; see `wikidata_set_in_1` below), fitted to this width as Kodi sizes the chips. While they overflow, Awards goes first, then Original language, then Filmed in, then the universe, then the About chips from the last, then the second place, then the period. With no width (or `0`) there is no band. |
| `story_gap`, `story_chip_gap` | number (skin pixels) | `0` | With `story_width`: the gap between two columns, and between two chips of a column. |
| `story_caption_font`, `story_caption_set_in`, `story_caption_about`, `story_caption_universe`, `story_caption_part_of`, `story_caption_filmed_in`, `story_caption_original_language`, `story_caption_awards` | a font name from your `Font.xml`, text | — | With `story_width`: the columns' captions as you draw them over the chips, so a column whose caption is wider than its chips is fitted at the caption's width. Without the font, columns are as wide as their chips. |
| `story_chip_font`, `story_chip_padding`, `story_chip_max`, `story_chip_upper` | font name, number, number, `true` | —, `0`, none, `false` | With `story_width`: the chips' font (required), their text offset on each side, their widest, and whether the font draws capitals (a `Font.xml` style of `uppercase`). |
| `story_bio` | `true`, `false` | `false` | With `wikidata=true` on an artist: also return its Biography tab's line (`wikidata_members` or `wikidata_member_of`, cut as `based_on_font` cuts Based on) and, with `story_width` and `story_chip_font`, its band (`wikidata_awards_1`, `wikidata_influences_1` …), fitted as the story band: two chips a column, no count; while they overflow, Influenced by goes first, then the second award. Captions: `story_caption_awards`, `story_caption_influences`. On an album or song (with or without `wikidata=true`), with `story_width` and `story_chip_font`: its About tab's band, fitted the same way (below). Captions: `story_caption_original_date`, `_mood`, `_theme`, `_lyricist`, `_producer`, `_awards`. |
| `original_language` | `true`, `false` | `false` | With `wikidata=true`, `story_width` and `story_chip_font` (and the helper's `wikidata` setting on) on a movie, TV show, season or episode: also put its original language in the band (`wikidata_original_language_1`), from its TMDb entry (a season's or episode's show's; with a TMDb key in the add-on's settings). A movie's or episode's entry is read for it unless `enrich_with_tmdb` (a season: `show_creators`) reads it, a missing or stale one asked aside and served again once TMDB answers, with `tmdb_pending` as a show's. |
| `story_scroll` | `true`, `false` | `false` | With `story_width`: the band scrolls, so nothing is cut while it overflows (a column still holds its usual number of chips at most). `wikidata_band_overflow` says whether it is wider than `story_width`. |
| `story_info` | `true`, `false` | `false` | With a band (`story_width`): also return, beside each chip that names something in your library, what it opens (`wikidata_{column}_{n}_dbtype` and `_dbid`, below): an artist for Lyricist, Producer and Influenced by, a movie's set for Part of. Other columns have none. |
| `story_paths` | `true`, `false` | `false` | With `wikidata=true` and a story band (`story_width`) on a movie, TV show, season or episode: also return, beside each chip whose value another movie or TV show in your library shares, the path of the list of them (`wikidata_{column}_{n}_path`, below), for Set in, About, Universe, Filmed in and Awards; About's chips that have one come first. With `story_bio` on an artist, its Awards chips have one where another artist in your library won the same award. The library's links are read from Wikidata in the background, once Kodi has been idle for 30 seconds or else by a served list: one query for up to 300 titles or 100 artists, once a month each, and new titles after a library scan (the library is checked once a day too, for a scan on another device; after five minutes if the video or music library read as empty when it had titles before, as it may have been out of reach). Each query's titles count as they land, and the list is served again when its chips' paths change. |
| `heading_font`, `heading_width` | a font name from your `Font.xml`, number (skin pixels) | — | Return in `heading_lines` how many lines, 1 or 2, the item's tagline (else its title, else its label: an artist has no title) takes in a textbox of that font and width, as Kodi wraps it. For a skin that sizes what sits under a heading of up to two lines. |
| `set_suffix` | text | — | Return a movie's collection (`ListItem.Set`) without that last word in `set_name`: `Collection` turns `Planet of the Apes (Reboot) Collection` into `Planet of the Apes (Reboot)`. Case aside; a name that is the word alone, or doesn't end with it, is returned whole. |
| `years_present` | text | — | With `type=artist`: return its years active in `artist_years` (below), this word ending a span with no end yet. |
| `album_count` | `true`, `false` | `false` | With `type=artist` and `id`: return its number of library albums in `album_count` (below). One library call. |
| `recap_after` | number (days) | — | With `type=tvshow`, `season` or `episode` and `id`: a show (a season's or episode's show) last played at least this many days ago counts as left, for `recap` and `recap_previously`. One library call, for its last played episodes alone: watched ones, and one left part-way. No unwatched episode is read. |
| `recap` | `true`, `false` | `false` | With `recap_after`, for a left show: return where it was left, in `recap`, `recap_ago` and `recap_stopped` (below). Only watched episodes with a plot are told. |
| `recap_episodes` | number | `3` | With `recap_after`: the most watched episodes `recap` tells, newest first. |
| `recap_weeks`, `recap_months` | text with `{}` | — | Your wording of the time away, `{}` its number: `Last watched {} weeks ago`. Weeks, then months from 60 days, so no singular is needed while `recap_after` is 14 or more. |
| `recap_episode` | text with `{season}`, `{episode}`, `{title}` | `{season}x{episode:02} {title}` | How an episode is named in the recap. |
| `recap_resume` | text with `{minutes}`, `{episode}` | — | Your wording of an episode left part-way: `{minutes} min into {episode}`. |
| `recap_previously` | text with `{title}`, `{episode}`, `{plot}` | — | With `recap_after`, for an unwatched episode a left show goes on with (the one left part-way, else the one after the last watched): the returned plot, and so `truncated_label`, is this line in place of the episode's own plot, `{title}` being its own title, `{episode}` and `{plot}` those of the last watched episode with a plot: `Previously, in {episode}: {plot}`. `recap_ago` (below) is returned with it. `truncate_label_id` is ignored for it. Any other episode keeps its plot. |
| `tagline_quotes` | `single` | — | Also return the tagline ready to sit inside your own double quote marks, in `ListItem.Property(clean_tagline)`: its double quotes become curly single ones (`"criminal"` and `“criminal”` both read `‘criminal’`), and a pair that wraps the whole tagline (its only double quotes) is dropped. Off by default, and `ListItem.TagLine` is never changed. |
| `enrich_with_tmdb` | `true`, `false` | `false` | Add details from TMDB. TMDB values replace the library values, except the plot, title, tagline and trailer, which TMDB only fills when the item has none (a season takes TMDB's plot where it has one: Kodi gives seasons their show's). See [TMDB lookups](#tmdb-lookups). |
| `prefer_tmdb_trailer` | `true`, `false` | `false` | With `enrich_with_tmdb`: TMDB's trailer replaces a library trailer that is a link (`plugin://`, `http://`, `https://`), such as the one Kodi's TMDB scraper saves. A library trailer that is a file always stays. |
| `random_trailer` | `true`, `false` | `false` | With `enrich_with_tmdb`: when TMDB's trailer is used, pick one at random from its best-ranked trailers instead of the newest. The same item gets the same pick until Kodi restarts. |
| `tmdb_trailer_only` | `true`, `false` | `false` | With `enrich_with_tmdb`: take only the trailer from TMDB, by the rules above; every other field stays the library's. For a view that wants TMDB's trailer without TMDB's plot, title or details. |
| `tmdb_art` | `true`, `false` | `false` | With `enrich_with_tmdb`: fetch TMDB's image lists too, so the artwork helper's `get_extra_multiart` can read them from the cache. The returned item still carries no TMDB artwork. |
| `show_creators` | `true`, `false` | `false` | With `type=season`: `ListItem.Writer` is its show's TMDB creators, as a TV show's is with `enrich_with_tmdb` (Kodi keeps no writer for a show or season). Read from the show's cached TMDB entry, so a season opened from its show asks TMDB nothing; else fetched as `enrich_with_tmdb` is. It changes nothing else of the season. |
| `tmdb_id`, `tvshowid`, `season`, `language` | | | TMDB lookup inputs. See [TMDB lookups](#tmdb-lookups). |
| `truncate_*` | | | See [Cutting the plot to fit](#cutting-the-plot-to-fit). |
| `focus_guard`, `focus_ids`, `identity_labels`, `identity_container` | | | Focus guard. See [Plugin Helpers](plugin_helpers.md#3-guarding-against-fast-scrolls-and-container-moves). |

### What you get back

| Infolabel | Value |
|---|---|
| `ListItem.Label`, `ListItem.Label2` | The focused item's `Label`. |
| `ListItem.Title` | The focused item's `Title`, which a list's label may not be (a search node, Files with library titles off): use it where a library title is compared, such as the `exclude_value` of [`genre_credits`](library.md). With TMDB, the TMDB title is used only when the item has none. |
| `ListItem.TVShowTitle` | The focused item's show title (a show, season or episode), to leave its show out of a TV rail, such as `genre_credits` with `type=tvshow`. |
| `ListItem.Property(dbid)` | The `id` it was read for. With `Label`, it tells a skin whose metadata the container holds while the next item's is still loading. |
| `ListItem.Director` | All directors, or one at random with `random_pick=true` or `director`, whole, as the library names them. |
| `ListItem.Genre` | All genres, or one at random with `random_pick=true` or `genre`, cleaned for display (below). |
| `ListItem.Property(genre_query)` | With `random_pick=true` or `genre`: the same pick, whole, as the library names it (`Action & Adventure`, `R&B`). Pass this, not `ListItem.Genre`, to [`genre_credits`](library.md). |
| `ListItem.Studio` | The first studio, as the library names it (`Disney+`). Kodi sets have no studio: with `type=set` it is the first studio of the set's earliest movie, in a list and in the set's own info dialog alike. |
| `ListItem.Property(set_count)` | With `type=set` and `id`: how many of the set's movies are in the library, whatever filter the list it was opened from has. Empty for other types. |
| `ListItem.Property(set_first_year)`, `ListItem.Property(set_last_year)` | With `type=set` and `id`: the years of the set's earliest and latest movies (those with a year), for a year span; `set_last_year` is empty when both are the same year. Empty for other types. Reading `Container(id).ListItem(0)` and `ListItem(-1)` of a set's movies instead gives the years around the list's cursor, not the span. |
| `ListItem.Writer` | The first writer. |
| `ListItem.Plot`, `ListItem.PlotOutline`, `ListItem.TagLine` | As on the focused item. With TMDB, the TMDB plot and tagline are used only when the library has none; a season takes the TMDB season overview where it has one, as Kodi gives seasons their show's plot. |
| `ListItem.Trailer` | The library trailer. With TMDB, the TMDB trailer is used when the library has none, or with `prefer_tmdb_trailer=true` when the library's is a link. |
| `ListItem.Property(truncated_label)` | The cut-down text, when `truncate_width` is passed. |
| `ListItem.Property(truncated_title)` | The cut-down title, when `truncate_title_width` is passed and the title overflows; empty when it fits. |
| `ListItem.Property(recap)` | With `recap=true`, for a left show: its last watched episodes, newest first, each as its name (`recap_episode`), a `[CR]`, its plot, on one line, with `[CR][CR]` between two. Made for [`info=text`](text.md) with `text_headings`. Empty for a show played within `recap_after` days, never played, or with no watched plot. |
| `ListItem.Property(recap_ago)` | With `recap`, or with the `recap_previously` line: the time since the show's last play, in your wording (`Last watched 6 weeks ago`). |
| `ListItem.Property(recap_stopped)` | With `recap`: when the last episode played was left part-way, your `recap_resume` wording of it (`18 min into 2x04 The Long Way Round`); else empty. Its plot is never returned. |
| `ListItem.Property(clean_tagline)` | With `tagline_quotes=single`: the tagline (the returned `ListItem.TagLine`) with its double quotes single, for a skin that adds its own: `Putting the "criminal" in "criminal lawyer."` becomes `Putting the ‘criminal’ in ‘criminal lawyer.’`, and `"Winter is coming."` becomes `Winter is coming.`. A straight quote opens at the start or after a space, bracket or dash, and closes anywhere else. Empty when there is no tagline. |
| `ListItem.Property(genre_first)`, `ListItem.Property(genre_second)`, `ListItem.Property(genre_more)` | With `genre_chips`: the first genre; the second, only when the two fit as two chips; and how many genres neither chip names, for a `+N` (empty for none). With `genre_second` empty, put `+N` on the first chip: `$INFO[ListItem.Property(genre_more), +]`. |
| `ListItem.Property(mood_first)`, `ListItem.Property(mood_second)`, `ListItem.Property(mood_more)` | With `mood_chips` on an artist: its moods, as `genre_first`, `genre_second` and `genre_more` name its genres. |
| `ListItem.Property(genre_1)` … `genre_N`, `ListItem.Property(genre_N_shift_bB)` | With `genre_row=N`: the first N genres in order. With `chip_font` too: `genre_N_shift_bB` is `1` for each bit B set in chip N's start (rounded pixels from the first chip's start, chips `chip_gap` apart), so sliding the row left by 2^B for each set bit puts chip N where chip 1 starts. Chip 1 has none. |
| `ListItem.Property(genre_N_path)` | With `genre_row` and `genre_paths=true`: genre N's listing in the item's library, by the genre's id: `videodb://movies/genres/{id}/` for a movie or set, `videodb://tvshows/genres/{id}/` for a TV show, season or episode, `videodb://musicvideos/genres/{id}/` for a music video, `musicdb://genres/{id}/` (its artists) for an album, artist or song. A genre that isn't one of the library's own but is part of one (an artist's `Indie` beside the library's `Indie Rock`; plain ASCII names only) gets a filtered listing instead: the library's titles of the same kind whose genre holds it (`videodb://movies/titles/`, `tvshows/titles/` or `musicvideos/titles/`, or for music the item's own type, `musicdb://albums/`, `artists/` or `songs/`, with a smart playlist filter). Empty for a genre no library genre holds (names are matched in any case) and for other types. The library's genre ids are read once an hour, and again after a library scan or clean on this device, or after one of that video library's items is refreshed on this device (*Refresh* in its information dialog, say). |
| `ListItem.Property(format_codec)`, `ListItem.Property(format_samplerate)`, `ListItem.Property(format_bitrate)` | With `album_format=true` on an album: the most common file extension (`flac`, `mp3`) with, for a lossless format, the sample rate in kHz as `ListItem.SampleRate` gives it (`44.1`), or for a lossy one the bitrate in kbps (`320`). An `.m4a` (ALAC or AAC) counts as lossless above 320 kbps. Empty for other types, or an album with no rates. |
| `ListItem.Property(most_played)`, `ListItem.Property(most_played_artist)` | With `most_played=true` on an album or artist: the title of its song with the most plays, when that is two or more (one play isn't a favourite) and no other song has as many (an album played through twice has no favourite). An artist's songs are those Kodi lists under them: songs they are an artist of, and songs on their albums. On an album, `most_played_artist` is the song's artists when none of them is an album artist (a compilation's song), for `$INFO[ListItem.Property(most_played_artist), • ]`; else empty. Both empty for other types. |
| `ListItem.Property(tagline)` | With `enrich_with_tmdb` on a TV show the library has no tagline for: TMDB's tagline. Kodi Omega keeps no TV show tagline; a skin can read `$INFO[ListItem.TagLine]$INFO[Container(id).ListItem.Property(tagline)]`, which stays right where Kodi has its own. |
| `ListItem.Property(tmdb_pending)` | With `enrich_with_tmdb` in a served list, on a TV show: `true` while its TMDB entry is missing or stale and being asked for, as `wikidata_pending` is for the Wikidata details. Once TMDB answers, news or not, the list is served again without it (an unchanged entry, or the stale one kept while TMDB is unreachable, is fresh then, so nothing is asked again), so its tagline, writers (the creators), genres and studio (the network) may change on the frame it goes empty. On a season with `show_creators`, the same for its show's entry: its writers (the show's creators) may change. On a movie, season or episode with `original_language`, the same for its entry (a season's or episode's show's): the band's original language may change. With `settled=<name>` in the list's probe, an answer with nothing new, a fetch that fails with an error, or one not made because its window or dialog has closed, serves nothing: `tmdb_pending` stays and the Home property `<name>` takes the list's `Property(current)` instead, so the wait is over when either says so; it clears if the same arrival asks again ([served lists](../service/serve.md#the-probe)). |
| `ListItem.Property(compilation_artists)` | With `compilation_artists=true` on a compilation (Kodi's compilation flag, or an album by MusicBrainz's Various Artists): its track artists, those on the most tracks first, two named and the rest counted (`Glorilla, Travis Scott +18`). Empty for other albums. |
| `ListItem.Property(one_track_album)` | With `one_track_album=true` on a song: `true` when it is its album's only song, for a skin that leaves out the track number there (`01. Flower in a Hurricane` reads `Flower in a Hurricane`). Empty for a song with others on its album (a single with a B-side), and for other types. Kodi has no info label for an album's number of songs. |
| `ListItem.Property(artist_1)`, `artist_2` … | With `artist_links` on an album or song: the names of its artists in the library. An album's album artists; a song's own artists, not its album's. Various Artists and Kodi's artist for untagged music are left out, and an album with no other has its track artists, those on the most tracks first. Each comes with `artist_1_dbtype` (`artist`) and `artist_1_dbid`, as `action=info` takes them. |
| `ListItem.Property(album_1)` | With `artist_links` on a song: its album's name, with `album_1_dbtype` (`album`) and `album_1_dbid`. |
| `ListItem.Property(wikidata_music_by)` | With `wikidata=true` on a movie: its composers (P86), ` / ` between them. Not returned for a TV show. |
| `ListItem.Property(wikidata_based_on)` | With `wikidata=true` on a movie or TV show: the written work it is based on (P144: a novel or novel series, novella, short story, poem, play, book or book series, biography, comic or manga; never a game, toy, character or film), as the work alone: `Slow Horses, novel by Mick Herron`, `American Prometheus, biography by Kai Bird and Martin J. Sherwin`; its authors with ` and `, none named when Wikidata has none. The first such work only; cut to a line with `based_on_font`. |
| `ListItem.Property(wikidata_set_in_1)` … `_3` | With `story_width`: the story band's Set in column. Where it is set (P840): its first two places, in Wikidata's order; then when (P2408), told by its label: a named period (`World War II`) before a year (`1940`), a year before a decade (`1940s`), a decade before a century (`20th century`, `20. century`, `XX century`), after leaving out any year or decade within 5 years of the item's year (its own time): a 2023 film set in `2023` and the `1940s` shows `1940s`. The band asks Wikidata nothing of its own: its values' labels come with the look-up's other labels. |
| `ListItem.Property(wikidata_about_1)` … `_3` | With `story_width`: what it is about (P921), in Wikidata's order, by label: leaving out a subject that its title holds or that holds its title (word by word, case and punctuation aside: `J. Robert Oppenheimer` on Oppenheimer), and a year, decade or century. |
| `ListItem.Property(wikidata_universe_1)` | With `story_width`: its fictional universe (P1434), else its media franchise (P8345), unless the name, without words such as `universe` or `collection`, holds or is held by its title or a movie's collection (`Despicable Me universe` on Despicable Me 4). |
| `ListItem.Property(wikidata_part_of_1)` | With `story_width` on a movie: its collection (`ListItem.Set`), only when the band would otherwise hold one chip or none. |
| `ListItem.Property(wikidata_filmed_in_1)`, `_2` | With `story_width`: where it was filmed (P915), its first two places in Wikidata's order, by label, leaving out a place Set in names. |
| `ListItem.Property(wikidata_original_language_1)` | With `original_language` (and what it needs): its original language (TMDb's `original_language`) by Kodi's English name for it (`Korean`; TMDb's own `cn`, which Kodi doesn't know, is `Cantonese`); none when it is English, unknown to Kodi, or TMDb's entry was saved before this was added. |
| `ListItem.Property(wikidata_awards_1)`, `_2` (story band) | With `story_width`: its awards (P166), each once, as many as fit the request for its other names (30 to 50 as a rule), by family: a category's name up to `Award`, `Awards` or `Prize` before ` for ` (`Academy Award for Best Picture` is an `Academy Award`), any other award whole, each family once (case and a plural aside: `Academy Awards` is the same family), the major awards first (Academy Award, Primetime Emmy, Golden Globe, BAFTA, Palme d'Or, Golden Lion, Golden Bear), then in Wikidata's order; never counted, as Wikidata's lists are incomplete. |
| `ListItem.Property(wikidata_set_in_caption_wide)`, `wikidata_about_caption_wide`, `wikidata_universe_caption_wide`, `wikidata_part_of_caption_wide`, `wikidata_filmed_in_caption_wide`, `wikidata_original_language_caption_wide`, `wikidata_awards_caption_wide` | With `story_width` and `story_caption_font`: `true` on a drawn column whose caption is wider than its chips, the width it was fitted at, so the skin can lay that column out at its caption's width (a Kodi grouplist only adds its children's widths: it can't take the wider of two). |
| `ListItem.Property(wikidata_band_overflow)` | With `story_width`: `true` while the band, as fitted, is still wider than `story_width` (often, with `story_scroll`). |
| `ListItem.Property(wikidata_members)`, `wikidata_member_of` | With `story_bio` on an artist: a group's members (P527), or a person's or character's memberships (P463), by MusicBrainz's type (`ListItem.Property(artist_type)`), the first six labelled: `A, B and C`, or `A, B, C` (commas alone) when there are more. Details saved before this was added have none until they are asked again. |
| `ListItem.Property(wikidata_awards_1)`, `_2`, `wikidata_influences_1`, `_2` | With `story_bio` and `story_width` on an artist: its Biography band, its awards (P166, labelled and by family as the story band's, the Grammys ahead of the story band's major ones, then the Brits, the Mercury Prize and MTV's awards) and those it was influenced by (P737, the first two labelled, in Wikidata's order); `wikidata_{column}_caption_wide` as the story band's. |
| `ListItem.Property(wikidata_original_date_1)`, `wikidata_mood_1`, `_2`, `wikidata_theme_1`, `_2`, `wikidata_awards_1`, `_2` | With `story_bio` and `story_width` on an album: its About band, a chip a value, two a column at most: `ListItem.OriginalDate` where it isn't the release date (compared as stored, so a year-only original date `1984` matches a release date `1984-10-16`; with no release date it shows), `ListItem.Mood`, `ListItem.Property(album_theme)`, and with `wikidata=true` its awards (as an artist's). While they overflow, Awards goes first, then the second theme, Themes, the second mood. `wikidata_{column}_caption_wide` as the story band's. |
| `ListItem.Property(wikidata_lyricist_1)`, `_2`, `wikidata_producer_1`, `_2`, `wikidata_mood_1`, `_2` | With `story_bio` and `story_width` on a song: its About band, as an album's: `ListItem.Property(Role.Lyricist)`, `Role.Producer`, `ListItem.Mood`. No awards: a song has no Wikidata look-up. While they overflow, the second mood goes first, then Moods, the second producer, the second lyricist. |
| `ListItem.Property(wikidata_lyricist_1_dbtype)`, `wikidata_lyricist_1_dbid` … | With `story_info=true`: what a band chip names in your library, beside it (`wikidata_{column}_{n}_dbtype`, `_dbid`), for `RunScript(script.copacetic.helper,action=info,dbtype=…,dbid=…)`. Lyricist, Producer and Influenced by: `artist` and its id, an artist of any role, the one with the influence's MusicBrainz id (P434) where Wikidata has one, else the only one of exactly that name not tagged with another id. Part of: `set` and the movie's set id (`ListItem.SetId`). Empty otherwise. An artist's influences saved before this was added have no MusicBrainz ids until they are asked again, so they are matched by name. |
| `ListItem.Property(wikidata_set_in_1_path)`, `wikidata_awards_1_path` …, `ListItem.Property(wikidata_band_links)` | With `story_paths=true`: the list of your library's movies and TV shows that share that chip's value, this one included ([`story_titles`](library.md#story_titles)); empty for a chip no other title shares (a second copy of the same movie isn't another title). An artist's award lists artists alone. `wikidata_band_links` is `true` when the first such chip shows whole before the band scrolls, so it can take focus first. |
| `ListItem.Property(heading_lines)` | With `heading_font` and `heading_width`: `1` or `2`; empty with no tagline, title or label. |
| `ListItem.Property(set_name)` | With `set_suffix` on an item with a collection: the collection's name without that word. |
| `ListItem.Property(artist_years)` | With `years_present` on an artist: Kodi's years active (`ListItem.Property(artist_yearsactive)`, which only AllMusic fills). Else, for any type but a person or character (MusicBrainz's type: a lifespan isn't years active), its formation (else birth) to its disbanding (else death), or to `years_present`; the year alone from a full date (`1997–2019`, `2003–present`). Empty for a person or character without Kodi's, or with no first year. |
| `ListItem.Property(album_count)` | With `album_count=true` on an artist: how many albums its library folder lists (albums it only features on count with Kodi's *Show song and album artists* on, as they do there). Read from the library on every call. Empty for an artist with none. Kodi has no info label for it. |
| `ListItem.Property(wikidata_instruments)` | With `wikidata=true` on a person or character (MusicBrainz's type) Kodi lists no instruments for (`ListItem.Property(artist_instrument)` empty): the instruments it plays (P1303), capitalised, two named and the rest counted (`Guitar, Voice +3`; not with `name_counts=false`). None for a group or an artist of no type. Details saved before this was added have none until they are asked again. |
| `ListItem.Property(wikidata_created_by)` | With `wikidata=true` on a TV show the returned `ListItem.Writer` names no creators for (TMDB has none, or isn't asked): its creators on Wikidata (P170), ` / ` between them. A season gets its show's, and no other Wikidata detail (with `show_creators`, only where its show's TMDB entry names none), from the show's saved answer: asked for only when that is missing or stale, as the show's own would be. Details saved before this was added have none until they are asked again. |
| `ListItem.Property(wikidata_labels)` | With `wikidata=true` on an artist: its record labels (P264), two named and the rest counted (`Ed Banger Records, Because Music +2`; not with `name_counts=false`). |
| `ListItem.Property(wikidata_place)` | With `wikidata=true` on an artist: where a group formed (P740), else where a person was born (P19), `Paris`; cut to fit with `place_chips`. |
| `ListItem.Property(wikidata_producer)` | With `wikidata=true` on an album: its producers (P162), ` / ` between them. |
| `ListItem.Property(wikidata_pending)` | With `wikidata=true` in a served list: `true` while the item's details are missing or stale and being asked for. Once they land, news or not, the list is served again without it, so the frame it goes empty is the frame the `wikidata_*` values may change: hide what shows them for that frame to mask the change. A look-up left unanswered (refused, or its window closed) serves nothing, as serving again would ask again: the flag stays. With `settled=<name>` in the list's probe, details with nothing new or none serve nothing, as for `tmdb_pending`, but the Home property is `<name>_wikidata`, so neither wait holds the other: `wikidata_pending` stays and `<name>_wikidata` takes the list's `Property(current)`. Empty when the kept details are fresh, and on a plugin call. |
| `ListItem.Property(albumartist_id)`, `ListItem.Property(albumartist)` | With `type=album` or `type=song` and `id`: the first album artist's music library id and name, for `musicdb://albums/?artistid=` paths and [`artist_credits`](library.md#actor_credits-director_credits-writer_credits-genre_credits-studio_credits-artist_credits). Empty for other types. |

Wikidata names a label in English, else in its multilingual label, else in any
language it has. Each `wikidata_*` property is empty when Wikidata has no such value;
the details are kept for 30 days (an item Wikidata lacks, 7). **Refresh cached
data** on an item (a season or episode: its show) marks its details and the answers
they were built from out of date, so its next open asks again
([`refresh_cached`](../script/actions.md#refresh_cached)).

The random pick is fixed per item (`type`, `id` and label) for the Kodi session, so a
refire, for example after closing an info dialog, gives the same director and genre.
The helper keeps a random seed for the session in the Home window property
`session_salt`. Don't set or clear it from the skin.

With a genre pick, a compound genre such as `Action & Adventure` is split on
` & ` (spaced, so `R&B` stays whole) and one part is kept for `ListItem.Genre`. Music
types (`album`, `artist`, `song`, `musicvideo`) are not split: their genres are single
names (`Drum & Bass`). `genre_aliases` and full stops (which become spaces) apply to
`ListItem.Genre` for every type.
`Property(genre_query)` keeps the whole pick.

With `enrich_with_tmdb=true`, the [TMDB fields](#tmdb-fields) are added too (artwork is not); the item's own title,
plot, tagline and trailer are kept where it has them (the trailer only if it is a file,
with `prefer_tmdb_trailer=true`).

The guard is checked before reading, after the TMDB lookup and before the item is
returned.

### Where you left off

For someone coming back to a TV show after a while, `metadata` can remind them where
they left it: the plots of the last episodes they watched, how long ago that was, and the
episode they stopped part-way through. Only watched episodes' plots are shown, and the
part-way one is only named, so nothing unwatched is given away. Pass `recap_after` with
`type=tvshow`, `season` or `episode` and its `id`, then `recap=true` (the params are in
the table above):

```xml
<content>plugin://script.copacetic.helper/?info=metadata&amp;target=50&amp;type=$INFO[Container(50).ListItem.DBType]&amp;id=$INFO[Container(50).ListItem.DBID]&amp;recap_after=14&amp;recap=true&amp;recap_weeks=Last%20watched%20{}%20weeks%20ago&amp;recap_months=Last%20watched%20{}%20months%20ago&amp;recap_resume={minutes}%20min%20into%20{episode}</content>
```

Then show `ListItem.Property(recap_ago)` and `ListItem.Property(recap_stopped)` as
labels, and draw `ListItem.Property(recap)` with [`info=text`](text.md) and
`text_headings`, so each episode's name is a heading over its plot. On a show watched
in the last `recap_after` days the three properties are empty.

### In an info dialog (`target=item`)

Kodi's own **Information** item in a context menu can swap the item an open info
dialog shows, without opening the dialog again. The dialog's `<onload>` does not run,
so the skin never records the new item. `metadata` with `target=item` catches this.
When all of these are true, it returns no item and runs the helper's `info_swap`
action, which reopens the dialog on the new item as if the user had clicked it in a
list (see [`info_swap`](../script/actions.md#info_swap)):

- `Window(home).Property(info_current)` is not empty.
- It is not this item's `<DBType>:<DBID>`.
- `Window(home).Property(info_hop)` is empty.

The helper sets `info_hop` to `forward` first. Skins that don't set `info_current`
never see this.

| What | Set by |
|---|---|
| `Window(home).Property(info_current)` | The skin, in the info dialogs' `<onload>` (see [`info`](../script/actions.md#info)). |
| `Window(home).Property(info_hop)` | The skin before `info` or `info_back`, and the helper here. Cleared by the skin's `<onload>`. |

---

## TMDB lookups

`metadata` finds the TMDB id like this. Each value comes from the parameter when
passed, else from the focused item.

| Param | Falls back to | Notes |
|---|---|---|
| `type` | `ListItem.DBType` | |
| `id` | `ListItem.DBID` | |
| `tmdb_id` | `ListItem.UniqueID(tmdb)` | Used directly when set. Otherwise looked up from the library with `id` (a season's or episode's show with `tvshowid`): one `GetMovieDetails` or `GetTVShowDetails` call, kept once found until Kodi restarts or this Kodi's next library update of the item (a rescrape can change it; another device's, on a shared library, announces nothing here), so the progress bar and later focuses don't ask again. |
| `tvshowid` | `ListItem.TvShowDBID`, then `ListItem.Property(tvshowid)` | For seasons and episodes: the show to look up. |
| `season` | `ListItem.Season` | For seasons. A season with no number (the "All seasons" item) is skipped, `show_creators` too. |
| `language` | add-on setting **TMDB language**, else `en-US` | TMDB language, for example `de-DE`. |

A season with `enrich_with_tmdb` also reads its show's entry (asked on a thread of its
own in a served list when missing or stale), so the show's next airing stays current
for its [progress bar](progressbar.md#how-the-context-values-are-worked-out).

Episodes look up their show, as TMDB has no episode lookup here, and take only what
fits an episode: the show's trailer, artwork and `tmdb_*` properties. The episode's
own title, plot and year are kept.

### TMDB fields

With `enrich_with_tmdb=true`, these come from TMDB:

| Infolabel | Movies | TV shows (and episodes) | Seasons |
|---|---|---|---|
| `ListItem.Title` | title | name | — |
| `ListItem.Plot` | overview | overview | season overview |
| `ListItem.TagLine` | tagline | tagline | — |
| `ListItem.Writer` | — | creators | — (its show's creators with `show_creators`) |
| `ListItem.Property(tmdb_creator_ids)` | — | the creators' TMDB person ids, joined by `,`, for [`creator_credits`](library.md#creator_credits) | — |
| `ListItem.Trailer` | best YouTube trailer, as a `plugin://plugin.video.youtube/…` path: trailers, then teasers, then other video types; official over unofficial; then the newest | same | — |
| `ListItem.Property(tmdb_next_air_date)` | — | next episode air date | — |
| `ListItem.Property(tmdb_next_air_season)`, `ListItem.Property(tmdb_next_air_episode)` | — | next episode's season and episode number | — |
| `ListItem.Property(tmdb_last_air_date)` | — | last aired episode air date | — |
| `ListItem.Property(tmdb_last_air_season)`, `ListItem.Property(tmdb_last_air_episode)` | — | last aired episode's season and episode number | — |
| `ListItem.Property(tmdb_status)` | — | status as TMDB writes it, e.g. `Returning Series`, `Ended`, `Canceled` | — |

With `tmdb_art=true`, TMDB's image lists are cached with these numbered art keys:

| Art keys | Source | Most |
|---|---|---|
| `poster`, `poster1…` | posters in your language | 10 |
| `keyart`, `keyart1…` | posters with no language | 10 |
| `fanart`, `fanart1…` | backdrops with no language | 10 |
| `landscape`, `landscape1…` | backdrops in your language | 10 |
| `clearlogo`, `clearlogo1…` | logos in your language, else logos with no language | 5 |

Backdrops must be exactly 16:9 at 1920×1080 or larger and posters exactly 2:3 at
1000×1500 or larger; others are left out. TMDB's main poster and backdrop follow the
same rule when they are in the lists, and stay first when they aren't (so `poster` or
`fanart` can then lead 10 more).

Results are cached for 7 days, an id TMDB doesn't know for a day, a "too many
requests" answer for as long as TMDB asks, and any other failed request (offline,
timeout, server error, a refused token) for 5 minutes; until the retry, the last
details fetched are still returned. A TV show's entry is also stale once the next
episode's air date it names is past (from the day after), however young it is, so the
episode after is fetched; asked once a day, as TMDB can still name the past airing a
day on, or the request fails. *Clear add-on cache* empties it. The art is then
available to the artwork helper's `get_extra_multiart`
(see [Artwork](artwork.md#multiart)).

**Add-on settings needed:** the user pastes their own TMDB v3 API key or v4 read access
token into **TMDB access token** (setting id `tmdb_access_token`, empty by
default). There is no separate on/off setting: the token is the user's consent.
Without it, nothing is fetched or read from the cache, nothing is logged above debug,
and `metadata` adds nothing from TMDB. **Test TMDB access** checks the token.
**TMDB language** (`tmdb_language`) sets the default `language`.

This product uses the TMDB API but is not endorsed or certified by TMDB.

---

## Cutting the plot to fit

`metadata` can return a version of a text cut to fit a number of lines in a given
width and font. It is cut at the end of the last full sentence that fits. If no
sentence fits, the last word that fits gets an ellipsis. The text is returned in
`ListItem.Property(truncated_label)`, with a `[CR]` at the end of each line, so Kodi
breaks the lines exactly where the helper measured them.

The width is measured the way Kodi draws the font at the current screen resolution,
with sizes in 1920×1080 skin pixels, and lines break where Kodi breaks them: at plain
spaces (a no-break space holds), with a word wider than the label cut after the last
letter that fits. The helper keeps 1% of the width spare, as Kodi's text shaping can
draw some letter pairs a little wider than the font's own widths say. Results are
cached by the font's file and size, so a font changed in `Font.xml` is measured again.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `truncate_width` | whole number (skin pixels) | `0` | Width of the label. `0` turns cutting off. |
| `truncate_font` | a font name from your `Font.xml`, e.g. `description_l` | — | Font of the label. The helper reads its file and size from `16x9/Font.xml`, in the fontset the user has picked (else the first). Required with `truncate_width`: without it the label is not cut and a warning is logged. A name that is not in `Font.xml` logs a warning and the text is returned uncut. |
| `truncate_lines` | whole number | `3` | Most lines to keep. |
| `truncate_label` | any text | — | Text to cut. |
| `truncate_label_id` | control id | — | Read the text from this label control instead (`Control.GetLabel`). It is read when the call starts, before any TMDB wait, so a label that follows the focus still gives this item's text. |
| `truncate_probe` | `true`, `false`, a `DBType` such as `season` | `true` | `false`: every type but `album`, `artist` and `song` ignores `truncate_label_id` (below); a `DBType`: items of that type ignore it. |

The text used is the first that is not empty: `truncate_label`, the label of
`truncate_label_id`, the returned plot, then `ListItem.Plot` of the focused item.
`truncate_probe` skips `truncate_label_id` where that label reads something else:
`season` for a season, whose Kodi plot is its show's, so the returned plot (TMDB's
season overview when there is one) is cut; `false` for a favourite read with `target=`,
whose caption may be its action text, so the returned plot (the library's, else TMDB's)
is cut. Music keeps the label: an album's or artist's caption is its description.
An item with no plot of its own skips the label whenever TMDB returned one, so TMDB's
plot is cut directly. This matters when your label falls back to the last returned
plot, which can be another item's.

```xml
<content>plugin://script.copacetic.helper/?info=metadata&amp;target=50&amp;truncate_width=720&amp;truncate_lines=3&amp;truncate_font=font_plot</content>
```

A title is cut the same way, separately, from these params. It always ends in an
ellipsis, never at a sentence, and `truncated_title` is set only when the title
overflows, so a title that fits stays the skin's own label and doesn't change.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `truncate_title_width` | whole number (skin pixels) | `0` | Width of the title. `0` turns it off. |
| `truncate_title_font` | a font name from your `Font.xml` | — | Font of the title. Required with `truncate_title_width`: without it the title is not cut and a warning is logged. |
| `truncate_title_lines` | whole number | `3` | Most lines to keep. |
| `truncate_title_id` | control id | — | The label control to read the title from, when the call starts. Required with `truncate_title_width`. |
