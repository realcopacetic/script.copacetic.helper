# Library Listings

These plugin paths fill a container with items from your video library (`random_albums`,
`rediscover`, `similar_music`, `daily_mixes`, `daily_mix`, `genre_music`, `random_genre` with a music type, `top_songs`, `search_songs`, `discography`: your music library; `queue`: whatever is queued; `soundtracks`: both). Use them as widgets or in any list. Each item carries the usual
library infolabels and artwork, so your existing layouts work with them.

| `info=` | What it lists |
|---|---|
| `in_progress` | Movies and episodes you have started but not finished. |
| `next_up` | The next unwatched episode of each TV show you are watching. |
| `seasons` | The seasons of the library TV show a listing shows, for season tabs over its episodes. |
| `shuffled` | The items of any folder, in random order. |
| `random_movies` | Movies in random order. |
| `random_tvshows` | TV shows in random order. |
| `random_albums` | Music library albums in random order. |
| `rediscover` | Library songs you haven't played in 90 days that you played five times or more, or liked, in random order. |
| `tonight` | One movie or episode for this evening, with the reason it was picked. |
| `watch_mixes` | Today's movie and TV mixes from what you watched, a card each. |
| `watch_mix` | The movies or TV shows of one of those cards. |
| `daily_mixes` | Today's mixes from your listening: one card per leading genre. |
| `daily_mix` | The songs of one of those cards, in play order. |
| `random_genre` | Movies, TV shows, albums or artists from one genre, the genre itself picked at random. |
| `cast` | A library movie's, TV show's or episode's cast, in billing order. |
| `actor_credits` | Movies and TV shows with a given actor. |
| `director_credits` | Movies and music videos by a given director. |
| `writer_credits` | Movies and episodes by a given writer. |
| `genre_credits` | Movies and TV shows in a given genre. |
| `studio_credits` | Movies and TV shows from a given studio or network. |
| `artist_credits` | Music videos by a given artist, and on request the movies and TV shows it scored, is the subject of or acts in. |
| `creator_credits` | The other TV shows a TV show's creators created (TMDB) or wrote for, and the films they wrote. |
| `story_titles` | Movies and TV shows that share a place, subject, universe or award with the one a story band's chip is on, or artists that share an award. |
| `genre_music` | Library artists, albums or songs in any of the given genres. |
| `similar_music` | Library artists, albums or songs by an artist's similar artists (Deezer, ListenBrainz), then in its genres. |
| `similar_titles` | Library movies or TV shows like a given one: TMDB's recommendations, then the closest by genre. |
| `queue` | The part of the music queue around the playing song, for a queue too long to list whole. |
| `top_songs` | A library artist's most popular songs (ListenBrainz all-time, Deezer now, blended), then its most played. |
| `search_best` | Library films and shows that answer a search best, the title itself first. |
| `search_songs` | Library songs matching a search, or the songs added last. |
| `discography` | A library artist's albums, most popular (ListenBrainz and Deezer, blended) first. |
| `soundtracks` | A movie's, TV show's or season's soundtrack albums, and on request its composers' other albums; or the movie or TV show an album is from. |

```xml
<control type="list" id="5000"><!-- id is an example -->
  <itemlayout />
  <focusedlayout />
  <content>plugin://script.copacetic.helper/?info=next_up&amp;limit=20</content>
</control>
```

---

## The items

- Every item has its `DBType` set (`movie`, `episode`, `tvshow` or `musicvideo`),
  its `DBID`, and the usual infolabels: `Title`, `Plot`, `Year`, `Genre`, `Rating`,
  `PlayCount`, `LastPlayed`, `PercentPlayed` (from the resume point) and so on.
- `ListItem.Art(...)` holds the library artwork. When an item has no `icon`, Kodi's
  default icon for its type is used. A missing `thumb` stays empty for Kodi to fill
  (local, embedded or extracted art), as on Kodi's own library items.
- Episodes and TV shows also have `ListItem.Property(tvshowid)`. Episodes carry the
  show's `Studio` and `MPAA`.
- TV shows carry the episode counts Kodi's own library items have:
  `ListItem.Property(TotalSeasons)`, `TotalEpisodes`, `WatchedEpisodes`,
  `UnWatchedEpisodes` and `WatchedEpisodePercent`.
- `in_progress`, `next_up`, `random_movies`, `random_tvshows` and `random_genre` leave out stream
  details, directors and writers to keep them fast. So `ListItem.Director`,
  `ListItem.Writer` and the `ListItem.VideoResolution` family are empty on those
  lists.
- TV shows are folders, with the path `videodb://tvshows/titles/<DBID>/`, so
  selecting one opens the show as in the library. Other video items are not folders;
  their path is the library file path.
- Music albums (`random_albums`, `genre_music`, `similar_music`, `discography`, `soundtracks`) carry
  the album's artist credit in `ListItem.Artist`, as Kodi's own album items do, for
  example `JAY-Z & Kanye West`. So it matches `ListItem.AlbumArtist` on the album's
  songs. Songs carry their artist names joined with ` / `.
- Music artists (`random_genre`, `genre_music` and `similar_music` with artists) carry the details Kodi's
  own artist items carry as properties: `ListItem.Property(artist_type)` (for example
  `Person` or `Group`), `artist_born`, `artist_died`, `artist_formed`,
  `artist_disbanded` and `artist_yearsactive`. Use `artist_type` to choose between born
  and died, or formed and disbanded.

---

## `in_progress`

Movies and episodes that are part-watched. Movies come first, then episodes, unless
you add `merged=true`. The list offers Kodi's "last played" sort method.

With `merged=true` the list is already in last-played order, so the container can use
`sortby="userpreference"` instead of `lastplayed`. Kodi reloads a list sorted by none,
last played, play count or last used whenever any playback starts, resumes or stops,
a trailer included; a `userpreference` list skips those. While it holds items it still
reloads when a stop updates the library (a new resume point or a watched item), but Kodi
skips library updates for a list that came back empty. So sort by `lastplayed` while the
list is empty, for example `Integer.IsEqual(Container(id).NumItems,0)` in a variable,
and the next stop fills it; the switch to `userpreference` then costs one more call.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `type` | `movie`, `tvshow`, anything else | — | `movie`: movies only. `tvshow`: episodes only. Anything else, or none: both. |
| `limit` | whole number | — | Most movies, and most episodes, to fetch. The limit applies to each on its own, so the list can hold up to twice this; with `merged=true` the whole list is cut to it. |
| `merged` | `true` | — | One list, movies and episodes mixed, most recently played first. |
| `folders` | path fragments joined by `;` | — | Only items whose path holds one of them, for example `/kids/;/kids movies/` (Kodi's "path contains" rule, as in a smart playlist; any case, and `_` and `%` match any character). A `|` would end the plugin path's options, so leave it out. Empty: every item. |
| `folders_mode` | `hide` | — | `hide`: leave out the items under `folders` instead. |

```xml
<content>plugin://script.copacetic.helper/?info=in_progress&amp;limit=20</content>
```

## `next_up`

For each TV show you are part-way through, the lowest-numbered unwatched
episode, leaving out specials (season 0). Shows are ordered by when you last watched
them. A show with only unwatched specials left is skipped. The list offers Kodi's
"last played" sort method.

The episodes carry the **show's** artwork, as `ListItem.Art(tvshow.poster)`,
`ListItem.Art(tvshow.fanart)` and so on. Kodi adds the episode's own library artwork
when it loads the item, so `ListItem.Art(thumb)` is the episode's thumbnail (empty
if it has none; `ListItem.Icon` is then `DefaultTVShows.png`). `ListItem.Art(fanart)`
is empty unless the episode has fanart of its own: use `tvshow.fanart`.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `limit` | whole number | — | Most episodes to return, one per show. A show with only specials left gives no episode, so more shows are read until the list is full or there are no more. Without it, every show you are part-way through is read. |
| `folders`, `folders_mode` | as in [`in_progress`](#in_progress) | — | Matched on the show's folder. |

```xml
<content>plugin://script.copacetic.helper/?info=next_up&amp;limit=20</content>
```

## `seasons`

The seasons of one library TV show, for a row of season tabs over the show's
episodes. Pass the path of the listing, and the list holds one item per season, in
season order, with Specials (season 0) last. An *All seasons* item leads them where
Kodi's own list of seasons shows one: when Kodi's setting `videolibrary.showallitems`
is on and the show has more than one season, and always when `path` is the *All
seasons* listing itself (season `-1`). Its label is Kodi's own (string 20366) without
the leading `* `.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `path` | a library show's path, `videodb://tvshows/titles/<id>/`, or one of its seasons', `videodb://tvshows/titles/<id>/<season>/` | required | The show whose seasons are listed, and the season it lists. Pass `$INFO[Container.FolderPath]` of the episodes listing. A show listed without season folders (season `-2`) and any other path (a TV show genre's, a file's) return no items. |

These are not library items like the others on this page: they carry no `DBType`,
`DBID` or library artwork, and they are not folders.

| Infolabel | Value |
|---|---|
| `ListItem.Label` | The season's name as Kodi's library gives it, for example `Season 1` or `Specials`; `All seasons` for the *All seasons* item. |
| `ListItem.FileNameAndPath` | The season's path, `videodb://tvshows/titles/<id>/<season>/?tvshowid=<id>` (season `-1` for *All seasons*), in the form of Kodi's own season items, so Back from it finds the season in the show's list of seasons. |
| `ListItem.Property(current)` | `true` on the season `path` lists, *All seasons* included; empty on the others. Empty on every item when `path` is the show's own, with no season. |
| `ListItem.Icon`, `ListItem.Art(thumb)` | `DefaultVideo.png`. |

To open a season, update the window's listing with its path. With `replace`, Kodi
resets the window's history to that path's parents, so Back goes up from the new
season, not back through each season opened before it.

```xml
<control type="list" id="5100"><!-- id is an example -->
  <visible>Container.Content(episodes) + String.StartsWith(Container.FolderPath,videodb://tvshows/titles/)</visible>
  <orientation>horizontal</orientation>
  <itemlayout />
  <focusedlayout />
  <content>plugin://script.copacetic.helper/?info=seasons&amp;path=$INFO[Container.FolderPath]</content>
  <onclick>Container.Update($INFO[Container(5100).ListItem.FileNameAndPath],replace)</onclick>
</control>
```

The path changes with the listing, so the list reloads each time a season opens and
`current` moves to it. The call makes one `VideoLibrary.GetSeasons` request and is
not guarded.

## `shuffled`

The items of any folder Kodi can list, in random order: genres, film sets or TV shows
for a row of tabs, say. The order holds for as long as `randomise` stays the same, and an
item added or removed moves no other.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `randomise` | any text | — | A seed. The same seed gives the same order. Without it, as in [`random_movies`](#random_movies); an empty seed changes the order on every call. |
| `path` | a folder's path, such as `videodb://movies/genres/` | required | The folder to list. Put it **last**: everything after `path=` belongs to it, its own options included. |

Each item has only its label and path, a TV show its `ListItem.Genre` too, and opens as a
folder. In a music folder (a `musicdb://` or `library://music/` path) each item's
`ListItem.Art(thumb)` is `DefaultFolder.png`, which keeps Kodi from looking for a picture
of its own for every item. For a new order each day:

```xml
<content>plugin://script.copacetic.helper/?info=shuffled&amp;randomise=$INFO[System.Date(dd)]&amp;path=videodb://movies/genres/</content>
```

## `random_movies`

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `limit` | whole number | — | Most movies to return. |
| `randomise` | any text | — | A seed. The same seed gives the same order, and a movie added to or removed from the list moves no other. A path with other parameters gets its own order from the same seed; `limit` only cuts it. Without it, the seed is `Window(home).Property(random_seed)` (Copacetic's own, which its rails use; any skin may set it). An empty seed, passed or read, changes the order on every call. |
| `exclude_played_days` | whole number | — | Leave out movies played in the last N days. |
| `folders`, `folders_mode` | as in [`in_progress`](#in_progress) | — | Keep to some folders, or leave them out. |

```xml
<content>plugin://script.copacetic.helper/?info=random_movies&amp;limit=20&amp;exclude_played_days=14&amp;randomise=$INFO[Window(home).Property(my_random_seed)]</content>
```

Change the seed property when you want a new order, for example once per visit to
the home screen. A plugin path that never changes is only called once.

## `random_tvshows`

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `limit` | whole number | — | Most TV shows to return. |
| `randomise` | any text | — | A seed. The same seed gives the same order, and a show added to or removed from the library moves no other. Without it, as in [`random_movies`](#random_movies). |
| `folders`, `folders_mode` | as in [`in_progress`](#in_progress) | — | Matched on the show's folder. |

```xml
<content>plugin://script.copacetic.helper/?info=random_tvshows&amp;limit=20&amp;randomise=$INFO[Window(home).Property(my_random_seed)]</content>
```

## `random_albums`

Music library albums, as in [`genre_music`](#genre_music): `DBType` `album`, opening
as `musicdb://` folders. The container's content is `albums`.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `limit` | whole number | — | Most albums to return. |
| `randomise` | any text | — | A seed. The same seed gives the same order, and an album added to or removed from the library moves no other. Without it, as in [`random_movies`](#random_movies). |

```xml
<content sortby="userpreference">plugin://script.copacetic.helper/?info=random_albums&amp;limit=20&amp;randomise=$INFO[Window(home).Property(my_random_seed)]</content>
```

`sortby="userpreference"` keeps the helper's order, as for
[`genre_music`](#genre_music).

## `rediscover`

Library songs not played in the last 90 days that you played five times or more, or
rated at or above `Skin.String(like_threshold)` (when that is `1` to `10`); a liked
song never played counts too. Songs are not folders: their path is the file. The container's
content is `songs`.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `limit` | whole number | — | Most songs to return. |
| `randomise` | any text | — | A seed, as for [`random_albums`](#random_albums). |

```xml
<content sortby="userpreference">plugin://script.copacetic.helper/?info=rediscover&amp;limit=20&amp;randomise=$INFO[Window(home).Property(my_random_seed)]</content>
```

## `tonight`

One movie you haven't watched, or the next episode of a TV show you are watching, that
ends by 23:30 (00:30 on Friday and Saturday) if started as the list loads; before 18:00
it counts from 20:00. When nothing ends in time it is the shortest. `ListItem.Property(reason)` says why, in the
user's language: "Because you watched Heat", "New this week", "Yours since 2019, never
watched", "Carry on with Severance". It is empty for a movie picked only for its rating.

A shortlist is drawn from the library's own play dates, genres, people and ratings the
first time the list loads in a day, and kept until 04:00. The first load picks from it by
the clock, and every later load gives the same title until 04:00, even once it would end
too late. When a movie is watched or leaves the library, the next is picked by the time it
is then; a TV show moves on to its next episode. A movie shown isn't picked again for a week while there are
others. When movies were watched lately, children's movies are only picked if one of those
was a children's movie; with none watched lately, any movie can be. A day with nothing
to pick stays empty until 04:00 or the next library scan. Nothing is sent anywhere.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `max_age` | whole number | — | Leave out titles whose age rating is above this age, and titles with none. A rating is read as for [`similar_titles`](#similar_titles)' `family_apart`. Anything else, such as `off`, leaves nothing out. |
| `rating_system` | `ACB`, `BBFC`, `CHVRS`, `DJCTQ`, `EIRIN`, `FSK`, `KIJKWIJZER`, `MPAA` | — | For a rating of several countries, go by this system's. See [`similar_titles`](#similar_titles). |
| `folders`, `folders_mode` | path fragments; `hide` | — | Keep to some folders, as [`in_progress`](#in_progress) does. |

```xml
<content sortby="userpreference">plugin://script.copacetic.helper/?info=tonight&amp;day=$INFO[System.Date(dd)]</content>
```

## `watch_mixes`

Up to five mix cards, drawn and kept with [`tonight`](#tonight)'s pick: "Because you
watched …" for movies and a TV show watched in the last 60 days, and "Forgotten gems"
(rated 7 or more, yours for over a year, never watched). A mix holds 4 to 12 titles
when drawn; those watched or removed since are left out. Each card opens its list
([`watch_mix`](#watch_mix)). `ListItem.Property(reason)` is its length ("12
Movies") and the plot names its first titles. Its art is the first title's poster, fanart
and landscape, with the first six titles' fanart as square multiart (`square`, `square1` …).

Takes `limit` (most cards) and [`tonight`](#tonight)'s params.

```xml
<content>plugin://script.copacetic.helper/?info=watch_mixes&amp;limit=5&amp;day=$INFO[System.Date(dd)]</content>
```

## `watch_mix`

The titles of one [`watch_mixes`](#watch_mixes) card, the best match first, each with its
own `ListItem.Property(reason)` ("Also by Michael Mann"). A card's path holds the `key` it
needs and the row's params, so don't build it yourself.

## `daily_mixes`

Up to six mix cards made from the songs you played in the last 30 days. Each card is
one genre bucket (Hip Hop, Post-rock, Ambient …: the buckets of a skin's genre icons,
[`music_genres`](../builders/02-mappings.md#music_genres--the-helpers-genre-buckets)),
with songs by at least three artists; a genre in no bucket is a card of its own. A
song counts for its genres' buckets by how
lately you played it: fully today, half as much a week ago, a quarter two weeks ago. The six
buckets with the most make the cards, and the one you played last comes first, so
something new you've been playing leads over what you played for years. A bucket most
of whose weight already makes a card is passed over, so the cards differ.

Each card's mix is a [`start_mix`](../script/actions.md#start_mix) on all the
library's genres in its bucket, drawn
the first time the card is listed in a day and kept in the helper's cache until
midnight (or a music library clean on this device, which can delete its songs), one
entry for each bucket. So the card names what will play, and a click
plays exactly that. Which cards there are, and their order, is worked out again on
every call, so a genre you start playing today gets its card the next time the list
loads. A call makes no network requests: the similar artists are the ones already
saved (from a Start mix, the endless queue or an info screen). When a click finds a
lead artist's similar artists have changed since (it asks Deezer and ListenBrainz
once playback has started), the card's mix is drawn again on the next load; until
then the card and its click keep the list it named.

The card's context menu starts with **Save as playlist**, which keeps the day's songs
as a music playlist ([`save_mix`](../script/actions.md#save_mix)).

Each card is named by the genre of its bucket you played most: its label is *Genre*
mix and its `Genre` that genre, so a skin's genre icon shows the bucket's.
`ListItem.Property(eyebrow)` is a short heading with the mix's real length, "Daily mix ·
50 songs". `ListItem.Property(Artist_Description)` names its first eight artists, in
the order they play, as "A, B and C." or "A, …, H and more.". Its art is those
artists' thumbs as square multiart (`square`, `square1` …, up to 25), in the same
order, with `DefaultMusicGenres.png` as the icon.
`ListItem.Property(mix_bucket)` names the card's bucket (empty for a genre in none),
so a skin can show its icon by name, `icons/genres/$INFO[ListItem.Property(mix_bucket)].png`,
without testing the genre. A card whose genres have all left the library (a clean)
is left out until the next draw, and the next card takes its place.
`ListItem.Property(mix_genreid)` holds that genre's id. A card's path lists its songs
([`daily_mix`](#daily_mix)), so Kodi's own Play and Queue (the P key, a remote's play
button, the context menu) take the mix. To play it on a click too, give the list one
that runs [`start_mix`](../script/actions.md#start_mix) with `type=daily`. Put the day
in the path, so the list refetches after midnight:

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `limit` | whole number | — | Most cards to return. |

```xml
<content sortby="userpreference">plugin://script.copacetic.helper/?info=daily_mixes&amp;day=$INFO[System.Date(dd)]</content>
<onclick>RunScript(script.copacetic.helper,action=start_mix,type=daily,id=$INFO[ListItem.Property(mix_genreid)])</onclick>
```

## `daily_mix`

The songs of one [`daily_mixes`](#daily_mixes) card, in the order its click plays them:
the card's own path. Each carries `ListItem.Property(mix_genres)`, as
[`start_mix`](../script/actions.md#start_mix)'s do, so the
[endless queue](../service/player.md#endless-queue) keeps to the mix's genres. Empty
when the genre has left the library.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `id` | genre database id | required | The card's genre, its `ListItem.Property(mix_genreid)` |

For example, a list of the songs on the card focused in container `5000`:

```xml
<content>plugin://script.copacetic.helper/?info=daily_mix&amp;id=$INFO[Container(5000).ListItem.Property(mix_genreid)]</content>
```

## `random_genre`

One genre's movies, TV shows, albums or artists in random order, with the genre itself
picked at random by the same seed. So one seed gives one genre and one order: a refetch
(a trailer ending, a library update) keeps both, and a new seed picks again. Only
genres with at least `min_items` items are picked. Albums and artists are counted by
their songs' genres, which Kodi's genre rule then lists (never fewer), not by an
album's own genre text.

Every item carries the genre as `ListItem.Property(genre_pick)`, so the list can name
itself: `$INFO[Container(5000).ListItem.Property(genre_pick)]`. Items also carry the
seed that picked it as `ListItem.Property(genre_seed)`, so a skin can tell the last
visit's items, still showing while the new seed's list loads, from the new ones. The
container's plugin category is the genre too, but Kodi only shows that in a media window
(`Container.PluginCategory`).

The items are as in [`random_movies`](#random_movies) and
[`random_tvshows`](#random_tvshows) for video, and as in [`genre_music`](#genre_music)
for music. The container's content is `movies`, `tvshows`, `albums` or `artists`.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `type` | `movie`, `tvshow`, `album`, `artist` | required | What to list |
| `limit` | whole number | all | Most items, picked at random |
| `min_items` | whole number | `10` | Fewest items a genre must hold to be picked |
| `slot` | whole number | `0` | Which pick to take: `0` the first genre in the seeded order, `1` the second, and so on. Give lists of the same type slots `0`, `1`, `2` … and they show different genres, as long as that many genres qualify; past that, it counts round again from the first. |
| `randomise` | any text | — | A seed. The same seed gives the same genre and the same order. A different `type` gets its own genre order from the same seed. Without it, as in [`random_movies`](#random_movies); an empty seed changes the genre and order on every call. |
| `folders`, `folders_mode` | as in [`in_progress`](#in_progress) | — | Movies and TV shows only: the genres are counted, and the items listed, within those folders. |

```xml
<content sortby="userpreference">plugin://script.copacetic.helper/?info=random_genre&amp;type=movie&amp;limit=20&amp;slot=0&amp;randomise=$INFO[Window(home).Property(my_random_seed)]</content>
<content sortby="userpreference">plugin://script.copacetic.helper/?info=random_genre&amp;type=movie&amp;limit=20&amp;slot=1&amp;randomise=$INFO[Window(home).Property(my_random_seed)]</content>
```

Picking the genre costs one query that reads every item's genres (and one for the genre
names, for music), then the two queries [`random_movies`](#random_movies) makes. For
music the count is kept for an hour, or until a library scan or clean ends on this
device, so several lists, and new seeds, share it.

For movies and TV shows, the [`roll_seed`](../script/actions.md#roll_seed) action's
`genres` picks the same genres, slot for slot, into window properties once per roll, so
a skin can list each with a `videodb://` smart playlist path and Kodi's own `random`
sort instead of a plugin call per list.

## `cast`

The cast of one library item, as Kodi's own info dialog lists it (an episode's guest
stars, then its show's cast). Each item's label is the actor's name, `Label2` the role,
`Art(thumb)` the actor's picture (empty without one) and `Art(icon)` `DefaultActor.png`.
Items are not library items (no `DBType`) and their path is a placeholder, so give
the list its own `<onclick>`. Pass a focused actor's
`ListItem.Label` on to [`actor_credits`](#actor_credits-director_credits-writer_credits-genre_credits-studio_credits-artist_credits).

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `type` | `movie`, `tvshow`, `episode` | required | The library type of the item. |
| `id` | a library id | required | The item's `DBID`. Without `type` and `id`, nothing is returned. |
| `limit` | whole number | all | Most actors, from the top of the billing. |

```xml
<!-- the playing film's cast, in a video OSD -->
<content>plugin://script.copacetic.helper/?info=cast&amp;type=movie&amp;id=$INFO[VideoPlayer.DBID]&amp;limit=25</content>
```

One JSON-RPC call (`VideoLibrary.Get…Details` with `cast`).

## `actor_credits`, `director_credits`, `writer_credits`, `genre_credits`, `studio_credits`, `artist_credits`

Everything in the library credited to one person, genre, studio or artist. Each kind
of item is sorted by `sort` (newest first by default) and cut to `limit`, and the kinds
follow each other in the order below.

| `info=` | Searches |
|---|---|
| `actor_credits` | movies, then TV shows |
| `director_credits` | movies, then music videos |
| `writer_credits` | movies, then episodes |
| `genre_credits` | movies, then TV shows |
| `studio_credits` | movies, then TV shows |
| `artist_credits` | music videos; with `screen=true`, then movies and TV shows |

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `label` | a name, or names joined by ` / ` | — | The person, genre, studio or artist to search for, as the library names it; joined names match any of them. |
| `type` | `movie`, `tvshow`, `episode`, `musicvideo` | — | Search that kind only, e.g. `movie` for movies only. A kind the path does not search (see the table) gives an empty list. |
| `exclude_value` | any text | — | Leave out items whose `exclude_key` field equals this. Use it to hide the item you came from. |
| `exclude_key` | a Kodi library filter field | `title` | The field `exclude_value` is compared with. |
| `sort` | a JSON-RPC sort method (`year`, `votes` …), or `random` | `year` | The order Kodi fetches in, descending. `random` is ordered by the helper, by `randomise`. |
| `randomise` | any text | — | With `sort=random`: a seed, as in [`random_movies`](#random_movies). The same seed gives the same order, so a refetch keeps it, and a title added to or removed from the library moves no other. A different `label` or `exclude_value` gets its own order from the same seed. |
| `limit` | whole number | all | Most items of each kind, after the sort. The kinds add up, so the list can hold up to twice this (three times with `screen`). |
| `screen` | `true`, `false` | `false` | `artist_credits` only: add the library movies and TV shows the artist `id` scored, is the subject of or acts in, newest first. |
| `id` | an artist's `DBID` | — | With `screen`: the artist. |

```xml
<content>plugin://script.copacetic.helper/?info=director_credits&amp;label=$INFO[ListItem.Director]&amp;exclude_value=$INFO[ListItem.Title]&amp;limit=25</content>
```

Pass one name in `label`, or several joined by ` / ` as Kodi joins them
(`ListItem.Director` of a film with two directors, `Chris Renaud / Patrick Delage`):
the list matches items with any of them. The
[`metadata`](metadata.md#metadata) path with `random_pick=true` gives one director
(`ListItem.Director`), one genre (`ListItem.Property(genre_query)`) and always one
studio (`ListItem.Studio`), each as the library names it; `random_pick=genre` keeps
every director, for a rail that follows them all. Names and titles may hold `&` (`Action &
Adventure`): the helper splits its parameters only where `&name=` follows, where a
`videodb://` filter in the path would cut the value at the `&`. Pass the container's
own `limit` and order as `limit` and `sort`, so Kodi never fetches a whole genre or
studio for the container to cut.

With `screen=true` the artist's movies and TV shows come from Wikidata's composer (P86),
main subject (P921) and cast (P161), by the artist's MusicBrainz id and the title's TMDB
or IMDb id, never a name; an artist with no MusicBrainz id in its tags gets none. They
are read from the links kept on the device ([`story_titles`](#story_titles)), so the list
never waits on the internet; it holds music videos alone before the links are first read,
or with the helper's `wikidata` setting off. The service reads them only for a skin whose
files name `story_paths=true`. Every item then carries
`ListItem.Property(credits_kind)`, for a heading: `musicvideo`, `screen` (movies and TV
shows alone) or `mixed`.

## `creator_credits`

The library TV shows and films by a TV show's creators: on *Pluribus*, Vince Gilligan's
*Breaking Bad* and *Better Call Saul*. Kodi keeps no creators, so they come from TMDB:
the show's *Created by* people, then each one's TV credits as *Creator*. To those come
the library's own credits: every TV show with an episode one of them wrote, and every
film one of them wrote (Kodi's *writers*, matched by name). A season or episode stands
for its show. The show itself is left out. Items are films and TV shows, as in
[The items](#the-items), in one list newest first by default (each kind fetched in the
`sort` order, then merged); the container's content is `videos`.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `type`, `id`, `tmdb_id`, `tvshowid`, `language` | | | The show, found as [`metadata`](metadata.md#tmdb-lookups) finds it: `tmdb_id` when passed, else looked up from the library with `type` and `id`. |
| `sort` | a JSON-RPC sort method (`year`, `votes` …) | `year` | The order Kodi fetches in, and the merged list's, descending. |
| `limit` | whole number | all | Most items, films and shows together. |

```xml
<content>plugin://script.copacetic.helper/?info=creator_credits&amp;type=tvshow&amp;id=$INFO[ListItem.DBID]&amp;tmdb_id=$INFO[ListItem.UniqueID(tmdb)]&amp;limit=50</content>
```

Kodi can't filter the library by TMDB id, so the TMDB shows are asked for by their TMDB
name or original name and kept only if their TMDB id (`ListItem.UniqueID(tmdb)`)
matches: shows scraped without one, or titled in the library under neither name, never
appear by that path. The written shows need no TMDB id: their episodes name them, and
the same query fetches them by title, kept by library id. Three JSON-RPC calls in all,
one per kind (films, episodes, shows); films and episodes are asked for with every
creator's name at once. Needs the TMDB token (see [TMDB
lookups](metadata.md#tmdb-lookups)); without it the list is empty and nothing is asked.
The show comes from the same cache as `metadata`'s TMDB details (a show cached before
this path existed has no creator ids until it is fetched again, within 7 days, or *Clear
add-on cache*: until then only the written titles show). Each creator's credits are
cached for 7 days (none as *Creator* for a day), a failed request for 5 minutes. Once
cached, a refetch costs the three JSON-RPC calls and no request.

## `story_titles`

The library films and TV shows that share a value of the story band: those set on
Arrakis, filmed in Budapest or with an Academy Award. The
[`metadata`](metadata.md#metadata) path with `story_paths=true` gives each chip's path
whole, so a skin never builds one. Items are as in [The items](#the-items), by title,
with sort methods for title, year, rating and date added. The content is `movies` or
`tvshows`, whichever most of the list is, and the category is `label`.

With `kind=artist` it lists the movies and TV shows an artist scored, is the subject of
or acts in, by its MusicBrainz id. With `kind=artist_award` it lists the library artists who won an award instead, by name:
the content is `artists`, and each opens its folder as Kodi's own do. Kodi's *Show song
and album artists* setting decides which artists there are, as in its own lists.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `kind` | `set`, `about`, `universe`, `filmed`, `award`, `artist`, `artist_award` | — | What they share. Required. |
| `value` | a Wikidata id (`Q940030`), for an award its family's name in lower case (`academy award`), or for an artist its MusicBrainz id | — | The value. Required. |
| `label` | text | — | The list's name. |

A place counts every place inside it, as Wikidata has them: a film shot in Budapest is
in Hungary's list, but one shot elsewhere in Hungary isn't in Budapest's. An award
counts any of its categories. Titles are matched by their TMDB or IMDB ids, and artists
by their MusicBrainz id, so one with none never appears. The list is read from the links kept on the device, so it works
offline; it is empty before they are first read.

## `similar_music`

Library artists, albums or songs (`type=`) like an artist, or an album's or song's
first artist (`seed=album` or `seed=song`, `id=` its `DBID`). Its similar artists come
from Deezer's related artists (`/artist/<id>/related`, in Deezer's order, on the Deezer
artist `top_songs` found) and ListenBrainz's (LB Radio, `/1/lb-radio/artist/<MBID>`,
its closest "easy" mode, 20 artists). LB Radio picks its artists at random from
similarity bands and returns them unordered, so each counts as if at the middle place
of its list. They are blended as `top_songs` blends (Deezer counts four times) and matched
to the library's artists by name (case, accents and punctuation aside), the artist
itself left out.

- `type=artist`: those artists, closest first.
- `type=album`: albums whose album artist is one of them; `type=song`: songs any of
  them is credited on. Random order, as [`random_albums`](#random_albums)
  (`randomise=`), `exclude_value` left out.

Fewer than `limit` (or any number, with no `limit`) are topped up from [`genre_music`](#genre_music) with the same
`label`, `exclude_value` and `randomise`, and the artist's album genres. With no `id`
(an item outside the library), an `id` no longer in the library, a compilation album,
no similar artist in the
library, or neither source on, it is `genre_music` alone. The
answers are cached as `top_songs`' (`deezer:related:<id>`,
`listenbrainz:similar-artists:<MBID>`): related artists a week, ListenBrainz's two
weeks. [`start_mix`](../script/actions.md#start_mix) and the endless queue use the
same similar artists.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `type` | `artist`, `album`, `song` | required | What to list |
| `id` | the seed's `DBID` | — | The artist (album or song with `seed`). Without it, `genre_music` alone |
| `seed` | `artist`, `album`, `song` | `artist` | What `id` is |
| `label` | genres, ` / ` joined | — | Genres for the top-up |
| `exclude_value` | a name | — | Leaves one out of the top-up |
| `limit` | whole number | all | Most items |
| `randomise` | any text | — | A seed for the random order |

```xml
<content sortby="userpreference">plugin://script.copacetic.helper/?info=similar_music&amp;type=artist&amp;id=$INFO[ListItem.DBID]&amp;limit=20&amp;label=$INFO[ListItem.Genre]&amp;exclude_value=$INFO[ListItem.Artist]</content>
```

## `similar_titles`

The library's movies or TV shows most like one title. TMDB's recommendations for it that
are in the library come first, in TMDB's order (its first page, about 20 titles). Then
the titles closest to it by genre: all its genres are compared, not one, and a genre few
titles hold counts for more, so a horror comedy brings up horror comedies, then horror.
The better rated comes first among equals. A title sharing no genre is left out, and so
is the title itself. Items are as in [The
items](#the-items); the container's content is `movies` or `tvshows`.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `type` | `movie`, `tvshow` | required | What the title is, and what to list. |
| `id` | a library id | — | The title's `DBID`. |
| `tvshowid` | a library id | — | The title's id in place of `id`, when not empty: an episode's or season's show (`TvShowDBID`). |
| `tmdb_id`, `label` | a TMDB id; genres joined by ` / ` | — | The title's TMDB id and genres, used where the library has none, such as for an add-on's item. |
| `exclude_value` | a title | — | The title's own name, left out of the list where the library has no id for it. |
| `family_apart` | `true`, `false` | `false` | With `true`, children's titles and the rest are kept apart, TMDB's recommendations too: see below. |
| `rating_system` | `ACB`, `BBFC`, `CHVRS`, `DJCTQ`, `EIRIN`, `FSK`, `KIJKWIJZER`, `MPAA` | — | With `family_apart`: for a rating of several countries, go by this system's. |
| `limit` | whole number | all | Most items. |

```xml
<content sortby="userpreference">plugin://script.copacetic.helper/?info=similar_titles&amp;type=movie&amp;id=$INFO[ListItem.DBID]&amp;family_apart=true&amp;limit=25</content>
```

`family_apart=true` goes by genre and age rating together, as either can be missing:

- A children's title is one with the genre *Family* or *Kids* (in the languages TMDB's
  scrapers name them), or an *Animation* with a rating, that isn't *Horror* and isn't
  rated 12 or over. Its list has no *Horror* and only titles rated under 12, or unrated
  *Family* and *Kids* ones; a PG title's list has *Family* and *Kids* titles rated 12 to
  14 too.
- Any other title's list leaves out children's *Family* and *Kids* titles, and nothing
  else, whatever the ratings.

A rating is read as the age it names (`UK:12A`, `Rated PG-13`, `U`, `TV-MA`, `FSK-16`),
the oldest where it names several; one it can't read counts as none. India's `U/A 7+`,
`U/A 13+` and `U/A 16+` read as 7, 13 and 16; a plain `U/A` names no age, so it counts as
none. With `rating_system`, a rating of several countries goes by that system's part:
`UK:15 / US:R` is 15 for `BBFC`, 17 for `MPAA`, and the oldest, 17, where that system names none.

The recommendations need the TMDB token (see [TMDB
lookups](metadata.md#tmdb-lookups)); without it the list is the genre match alone. They
are cached for 7 days (none for a day, a failed request for 5 minutes) and found in the
library as [`creator_credits`](#creator_credits) finds shows: by name, kept only if the
TMDB id matches, or the year for a title with no TMDB id. A movie with no TMDB id is
asked for by its IMDb id. Costs up to four JSON-RPC calls: the title, every title's
genres and ratings, the recommendations' names, and the listed titles' details.

## `genre_music`

Library artists, albums or songs in any of the given genres, in random order (fixed by
`randomise`, as in [`random_movies`](#random_movies)). Pass the item's own `ListItem.Genre`, so a genre that holds only this item still leaves the
others. The items are music library items: `DBType` `artist`, `album` or `song` and
their `DBID`; artists and albums open as `musicdb://` folders, songs play their file. They carry their library
artwork, `Genre`, `Artist`, `Year` and so on; artists also carry the dates Kodi's own
artist items do (`ListItem.Property(Artist_Born)`, `Artist_Formed`, `Artist_YearsActive`,
`Artist_Disbanded`, `Artist_Died`). `Art(icon)` is always Kodi's default icon
for the type. The container's content is `artists`, `albums` or `songs`.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `type` | `artist`, `album`, `song` | required | What to list |
| `label` | genres, ` / ` joined | — | The genres, as the library names them (`R&B` is fine); items in any of them |
| `id` | an artist's `DBID` | — | Add the genres of that artist's albums. An artist's own `ListItem.Genre` is the scraper's (TheAudioDB's "Alternative"), while Kodi matches an artist's genre through its songs' tags, so pass it for an artist |
| `exclude_value` | a name | — | Leave out the artist, album or song (by title) with this name |
| `limit` | whole number | all | Most items, picked at random |
| `randomise` | any text | — | A seed. The same seed gives the same items in the same order, and a title added to or removed from the library moves no other. A different `label`, `id` or `exclude_value` gets its own order from the same seed. |

```xml
<content sortby="userpreference">plugin://script.copacetic.helper/?info=genre_music&amp;type=artist&amp;id=$INFO[ListItem.DBID]&amp;label=$INFO[ListItem.Genre]&amp;exclude_value=$INFO[ListItem.Artist]&amp;limit=20</content>
<content sortby="userpreference">plugin://script.copacetic.helper/?info=genre_music&amp;type=album&amp;label=$INFO[ListItem.Genre]&amp;exclude_value=$INFO[ListItem.Album]&amp;limit=20&amp;randomise=$INFO[Window(home).Property(my_random_seed)]</content>
```

`sortby="userpreference"` keeps the helper's order. Kodi refetches a list sorted
`none` on every play and stop, and `random` re-draws its own order on every fetch.

## `queue`

A stretch of 100 songs of the music queue, for a long queue. Kodi looks up the artwork
of every song in a list before it shows any, so a list of a whole queue of 2,000
(`playlistmusic://`) can stay empty for over a minute, longest with the library on
another computer. This one takes as long as 100 songs do, whatever the queue's length.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `start` | 0 and up | around the playing song | The place of the first song to list, from 0: pass Home's `queue_start`. A place too near the end lists the last 100 songs |
| `revision` | any text | — | Not read. Home's `playlist_revision`, so Kodi lists the songs again when the queue changes |

```xml
<content sortby="userpreference">plugin://script.copacetic.helper/?info=queue&amp;start=$INFO[Window(home).Property(queue_start)]&amp;revision=$INFO[Window(home).Property(playlist_revision)]</content>
```

The items are the queue's own, so `ListItem.IsPlaying` is true for the playing one
alone, even with the same song queued twice. Each has:

- `ListItem.Property(playlistposition)`: its place in the queue from 0, as in Kodi's own
  list. Play it with [`playlist_goto`](../script/actions.md#playlist_goto)`?index=`.
- `ListItem.Property(queue_position)`: the same from 1, to show beside
  `Playlist.Length(music)`. `CurrentItem` and `NumItems` count the stretch.

While a skin that opts in is active, the service keeps `queue_start` on Home: the stretch
has the playing song in its middle, or starts or ends with the queue, and moves once a
song starts with fewer than 10 left on one side. Its list then keeps showing the old
songs until the new ones are ready.

When the stretch moves, Kodi leaves the list on the song it was on, if it still holds it.
To put it on the playing song, call [`queue_select`](../script/actions.md#queue_select) as
its window opens.

Use Kodi's own list for a short queue: Copacetic does up to 200 songs
(`Integer.IsGreater(Playlist.Length(music),200)`).

## `top_songs`

One library artist's songs, most popular first, then the artist's other played songs,
most played first. Two sources rank them, each used when it is on:

- [ListenBrainz](https://listenbrainz.org) (MetaBrainz's free popularity API,
  `/1/popularity/top-recordings-for-artist/<artist MBID>`): listens since
  ListenBrainz began, so an artist's early peak leads and a new album barely shows.
- [Deezer](https://www.deezer.com) (`/artist/<id>/top`, its top 100 tracks): what is
  streamed now, so a new album shows within days.

With both on, each source's list becomes places among the songs the library has
(a source's songs the library lacks take no place; a title listed twice counts once,
at its first place), and a song scores `weight / (10 + place)` in each list that has
it, summed (reciprocal rank fusion). Deezer's weight is 4, ListenBrainz's 1: what is
streamed now counts four times all-time listening, which put the result closest to
YouTube Music's own top 10s in a comparison over six artists (41 of 55 titles, rank
correlation .71; weight 2 matched 40, .66; coding-notes
`audits/2026-11-17-deezer.md`). Equal scores go by play count. With one on, its order
stands.

**When a source is missing.** Each source counts only when it is on and answers:

| Situation | Top songs | Discography |
|---|---|---|
| Both rank library songs | The blend | The blend, then unranked albums newest first |
| One is off, unreachable with nothing saved, or ranks none of the library's songs | The other source's order | The other source's order, then newest first |
| Neither ranks any | Nothing (a skin hides the list; its *Most played* list stays) | Newest first |

An unreachable source still counts with its saved answer, however old (a saved answer
expired over 30 days and unread since is pruned). It is asked again after five
minutes; after a "too many requests" answer, after the wait it gives (a minute when it
gives none). Neither source on sends nothing.

**Add-on settings** (with neither on, the path returns nothing, sends nothing and
reads no cache):

- **ListenBrainz user token** (`listenbrainz_token`, empty by default): the token from
  the user's free ListenBrainz account (listenbrainz.org/settings). ListenBrainz
  refuses this endpoint without one; every request sends it as
  `Authorization: Token <token>` with the artist's MusicBrainz ID.
  **Test ListenBrainz access** checks it. A skin can test for it with
  `!String.IsEmpty(Addon.SettingStr(script.copacetic.helper,listenbrainz_token))`.
- **Rank music with Deezer** (`deezer`, on by default since 12 Nov 2026; Kodi resets
  a value saved at the old default, so existing installs switch it on too): Deezer
  needs no account; the
  helper sends the artist's name (a search) and a Deezer artist id, nothing else, and
  keeps only ids, an artist's fan count, titles and album titles (no images or audio). A skin can test for
  it with `Addon.SettingBool(script.copacetic.helper,deezer)`.

A song matches a ListenBrainz recording by its MusicBrainz recording id
(`musicbrainztrackid`, Picard's "MusicBrainz Track Id"), else by title: case, accents,
punctuation and a trailing `(feat. …)`, `[Remaster]` or ` - Live` part are ignored.
Deezer has no MusicBrainz ids, so its tracks match by title (Deezer's title without
its version, such as "(Album Version)"); a title Deezer censored ("Ni\*\*as in Paris")
matches the one library title it fits, each `*` one letter, and none when two fit. A
title many albums share (Intro, Interlude, Outro, Prelude, Skit, Untitled) matches by
recording id, or by title with its album title, never by title alone, so a new album's
"Intro" never ranks an older one. Each title
appears once, from its earliest
dated release (a single, with fewer than four different songs, after an album of the
same year; two same-year albums in the order the library returns them) unless a
recording id matched another. The path returns nothing when
no source answers for the artist or no song matches, so a list never holds the play
counts alone. The items are music library songs, as in [`genre_music`](#genre_music);
the container's content is `songs`.

**Finding the Deezer artist.** The helper searches Deezer for the library artist's
name, keeps the artists whose name is the same (case, accents and punctuation
aside), and tries up to three, most followed first: the first whose top tracks share
three song titles with the library artist's songs (all of them, for an artist with
fewer), or one song title and an album title, is taken. When none is and the library
artist has fewer than three song titles, too few to tell, the most followed is taken
if it has more than ten times the fans of the next same-named artist and more than
1,000: a library artist with a song or two that aren't among its top tracks still
gets its Deezer lists, at the risk of a namesake's for one Deezer doesn't have.
Failing both, when the most followed one's top tracks share a song title, its releases
(`/artist/<id>/albums`, its first 100) are read, one request: their titles count with
its top tracks' albums, so that title and a library album among its releases take it
(a library holding only an album outside the artist's top tracks); an album alone
never does. Singles, compilations, a release named like the artist (a namesake's
self-titled album) and one named like a library song are left out. An
artist whose name has no letters or digits ("!!!") isn't looked up. Its id is kept, keyed by the artist's
MusicBrainz id, else by its name, so later opens skip the search; **Refresh cached
data** on the artist searches again (a different pick needs a changed library or
Deezer answer: the check is the same).

Answers are kept in the add-on's `_lookup.db` (`api_cache`):

- ListenBrainz: two weeks for a list, three days for an empty one, a week when
  ListenBrainz refuses the id, as long as it asks after "too many requests", and five
  minutes when it refuses the token (logged as a warning) or is unreachable.
- Deezer: 90 days for the matched artist (a week when none was found), a week for
  its top tracks (a day when empty), a week when Deezer has no data or rejects the
  query, a minute after a quota answer, and five minutes when it is busy,
  unreachable or answers in a shape the helper doesn't expect.

An older answer is shown while a source is unreachable. **Clear add-on cache** forgets
them all; each source's *Clear … data* button under *Cache* forgets that source's, and
**Refresh cached data** one artist's.
ListenBrainz requests are spaced at least a second apart across all plugin calls, as
ListenBrainz asks: a call inside that second waits its turn, then takes the answer if
another call has stored it by then (Top songs and Discography ask the same list).
When the queue is more than three seconds long, the call shows the saved answer or
nothing, and the next open fetches. Deezer needs no spacing: a first open of an
artist makes two requests (search and top tracks) for each rail that asks before the
other has stored them, later opens none until the week is up. The log has one
`api_cache →` line per lookup (miss, fresh, stale or stored, with its size); with the
add-on setting **Include json call/response logs** on, the payload follows it.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `id` | an artist's `DBID` | required | The artist |
| `limit` | whole number | all | Most songs |

```xml
<content sortby="userpreference">plugin://script.copacetic.helper/?info=top_songs&amp;id=$INFO[ListItem.DBID]&amp;limit=10</content>
```

## `search_best`

The library films and shows that answer the search text best, in one list: the title
itself first, then titles starting with the text, then those with a later word starting
with it, then any holding it; most voted first within each, then newest. Accents,
punctuation and a leading *The*, *A* or *An* needn't be typed (`amelie` finds *Amélie*,
`spiderman` *Spider-Man*). It matches titles only; with no text the list is empty.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `limit` | a number | `30` | The most titles listed |
| `new_days` | a number | `0` (off) | Films added in this many days come first within each group above, so a new film with few votes shows early. Shows keep their place |
| `query` | search text, last | none | The text to find, as [`set_search_query`](../script/actions.md#set_search_query) writes it, or plain |

```xml
<content sortby="userpreference">plugin://script.copacetic.helper/?info=search_best&amp;limit=12&amp;query=$INFO[Window(home).Property(search_query)]</content>
```

## `search_songs`

The library songs whose title, album, artist or genre holds the search text, added last
first. With no text, the songs added last. Kodi ignores a limit in a `musicdb://songs/`
path and builds every match before the list shows any, seconds of work in a library of
tens of thousands; this path asks Kodi for the limit alone.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `limit` | a number | `30` | The most songs listed |
| `query` | search text, last | none | The text to find, as [`set_search_query`](../script/actions.md#set_search_query) writes it, or plain; none lists the songs added last |

```xml
<content sortby="userpreference">plugin://script.copacetic.helper/?info=search_songs&amp;limit=30&amp;query=$INFO[Window(home).Property(search_query)]</content>
```

## `discography`

One library artist's albums (the same albums as the artist's folder: those it only
features on as a song artist only with Kodi's *Show song and album artists* on),
most popular first, then the albums no source ranks, newest first. It ranks with
`top_songs`' sources, settings and blend: each song's `top_songs` score counts for the
album holding the song `top_songs` would show (the earliest release, unless a
ListenBrainz MBID matched), and albums go by their total, so the two rails agree.
A later edition of an album, or a later live album, gets credit only through a
matched MBID, or when the listed albums hold no other copy. One from the same year
can take it (the first the library returns, and ahead of a single: Deezer's rows
match by title only). Only the listed albums' songs count: a hit first released on a
compilation the list leaves out credits the listed album that holds it.

With neither source on, no MusicBrainz id for ListenBrainz alone, or no answer, all
albums come newest first (with ListenBrainz alone, the artist's songs aren't read);
with neither on nothing is sent. Same answers, cache and spacing as `top_songs`: once
one rail has stored them, the other asks nothing.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `id` | an artist's `DBID` | required | The artist |
| `limit` | whole number | all | Most albums |

```xml
<content sortby="userpreference">plugin://script.copacetic.helper/?info=discography&amp;id=$INFO[ListItem.DBID]</content>
```

## `soundtracks`

Links your music library's soundtrack albums to your movies and TV shows by title,
and by Wikidata while the helper's `wikidata` setting is on.
For a movie, TV show, season or episode it lists the soundtrack albums; for an album
it lists the movie or TV show the album is from (nothing if it isn't a soundtrack).

The albums are music library albums, as in [`genre_music`](#genre_music), oldest
first; the container's content is `albums`. The movie or TV show is one video item,
as in [The items](#the-items); the container's content is `movies` or `tvshows`.

**What counts as a soundtrack.** An album whose type, genre, style or title says
"soundtrack". MusicBrainz Picard writes the type (`Album / Soundtrack`), so a tagged
library needs nothing else.

**How titles match.** The album's title must be the movie's or show's title or
original title, either whole (*Black Swan*) or followed only by soundtrack wording
after a `:`, a dash with a space each side (` - `, ` – ` or ` — `), a `,` or a
bracket (*Batman Begins: Original Motion Picture Soundtrack*, *Halt and Catch Fire,
Vol. 2 (Original Television Series Soundtrack)*).
Case, accents, punctuation and `&`/`and` don't matter, but "The" does: *The Batman*'s
album isn't *Batman*'s. A subtitle that isn't soundtrack wording keeps the whole name,
so *Batman: Arkham Asylum: Original Video Game Score* doesn't match *Batman*.

From an album, the helper first asks Kodi for movies and TV shows whose title or
original title starts with the album's title up to its first `:`, spaced dash, `,`
or bracket (*Mission* for *Mission: Impossible – Fallout (Music from the Motion
Picture)*), then matches those as above. That search compares the spelling as
written, so accents, punctuation and `&`/`and` in that first part must be the same in
both libraries.

**Same-titled movies and shows.** When the library has more than one (*The Lion King*
1994 and 2019, or a *Watchmen* movie and show), the album goes to the one its wording
names ("Motion Picture", "Film" or "Movie" for a movie; "Television", "TV", "Series",
"Season", "HBO", "Netflix" or "Channel" for a show), then to the one nearest its first release year. The year is the album's
original date when the tags have one, so a reissue still finds its movie. With only
one candidate the year is never checked. With the `wikidata` setting on, before the
year, the album goes to the one Wikidata links it to (below), else the one whose
composers (P86) include its album artist, by MusicBrainz id (*Dune* 1984 and 2021),
so a movie's list and the album's own agree.

**Wikidata's links.** With the `wikidata` setting on, an album also counts when
Wikidata links it to the movie or show, whatever its tags or title say: the movie's
or show's soundtrack albums (P406), or an album "made for" it (P9899), matched to your
library by the album's MusicBrainz release group; the movie or show by its TMDB id,
else its IMDb id. From an album, a linked movie or show comes first. A season keeps
the seasons rule below. With the setting off, or Wikidata unreachable, the title
matching works as above alone. This list never asks Wikidata itself (it would hold
one of the three threads Kodi loads plugin lists on): it reads the details kept by
`info=metadata&wikidata=true` for the movie, show or album (its info screen), so an
item's links count once its details have been looked up there. They are kept for 30
days.

**Seasons.** An album's title can name seasons: "Season 3", "Season One", "Seasons 3 &
4", "Seasons 1–3", "Series 2". A season (or episode) lists the albums naming it first,
then the albums naming no season (volumes, a limited series), oldest first; albums
naming other seasons are left out, so specials (season 0) list only the albums naming
no season. A TV show lists all of them, oldest first. For an
album, the movie or TV show item carries the seasons the album names in
`ListItem.Property(soundtrack_seasons)` (`3, 4`); it is empty when the album names
none.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `type` | `movie`, `tvshow`, `season`, `episode`, `album` | required | The item's type |
| `id` | the item's `DBID` | required | The item. An item no longer in the library gives no items. |
| `composers` | `true`, `false` | `false` | For a movie, TV show, season or episode: its composers' other albums after its own. |
| `limit` | whole number | all | With `composers`: most of those other albums. |

```xml
<content sortby="userpreference">plugin://script.copacetic.helper/?info=soundtracks&amp;type=$INFO[ListItem.DBType]&amp;id=$INFO[ListItem.DBID]</content>
```

**Composers' other albums.** With `composers=true`, the library's albums by the title's
composers (P86) follow its own, newest first, matched by the composer's MusicBrainz id,
never a name. They need the title's details and the library's links
([`story_titles`](#story_titles)) kept, so they show from the next time the list is
opened; the title's own albums never wait for them. When there are any, every item
carries `ListItem.Property(soundtrack_composer)` (the composers those albums are by, ` / `
between them) and `ListItem.Property(soundtrack_own)` (how many of the title's own albums
lead the list; empty for none), for a heading that stays true to the list.

## `popularity_label`

Not a listing: one item whose `ListItem.Label` says how popular a library artist,
album or song is, in a word or a place, never a number. With nothing to say there is
no item, so a missing label never reads as a verdict. Its
`ListItem.Property(dbid)` and `ListItem.Property(dbtype)` name the item the word is
for: a container keeps the last item's word until the new answer lands (seconds,
cold), so show it only while they match `ListItem.DBID` and `ListItem.DBType`.

Served in an info dialog (Copacetic's `9030` with probe `6903`, see
[served lists](../service/serve.md)), it answers from its cache and asks Deezer on a
thread of its own. A fresh word renews the cache for the next visit; the list is served
again only when the cache had no word, so a shown word never changes in place.

With **Rank music with Deezer** on:

| Item | Label | When |
|---|---|---|
| Artist | *Charting* | Its Deezer artist is in Deezer's artist chart today (`/chart/0/artists`, 100 places) |
| Artist | *Popular* | Otherwise, with 1,000,000 Deezer fans or more (`nb_fan`, from the artist search `top_songs` already makes) |
| Song | *#2 song* | Its place in its first artist's [`top_songs`](#top_songs), within the first 10; songs only topping the list up by play count take no place |
| Album | *#1 album* | It leads its first artist's [`discography`](#discography) by popularity, alone, ahead of at least one other album of the artist's (a compilation never) |

With Deezer off, the library's play counts speak instead, summed over each one's
songs:

| Item | Label | When |
|---|---|---|
| Artist | *Your #3 artist* | Its place among the library's artists, within the first 10 |
| Album | *Your #1 album* | It leads its first artist's albums (as its folder lists them), ahead of at least one other (a compilation never) |
| Song | *Your #2 song* | Its title's place among its first artist's song titles, a title's versions summed, within the first 10 |

An album or song needs at least one play and a place no other holds: a tie on plays
gives no label.

It uses `top_songs`' own lists and cache, so on an artist whose Top songs or
Discography has loaded it sends nothing. The chart is one request a day for the
whole library (`deezer:chart:artists`), asked only for an artist Deezer matched; the
artists' places are worked out once a day (`library:artist-places`) and again after a
music library scan or clean on this device, an album's and a song's when asked, from
the artist's songs.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `type` | `artist`, `album`, `song` | required | The item's type |
| `id` | the item's `DBID` | required | The item. An item no longer in the library gives no item. |

```xml
<content>plugin://script.copacetic.helper/?info=popularity_label&amp;type=$INFO[ListItem.DBType]&amp;id=$INFO[ListItem.DBID]</content>
```

---

## The add-on's own directory

Opening `plugin://script.copacetic.helper/` with no `info=` lists two folders, Videos
(`?group=video`) and Music (`?group=music`), or one group's folders (below). Each holds a plain folder per listing
that needs no input, on the path Copacetic's Home rail for it reads, so users can
browse them or add them as widgets from Kodi's add-on browser. Neither level runs a
listing until a folder is opened. The random rows take the rails' default length
(`limit=20`) and no `randomise=`, so they follow Copacetic's live seed and a widget
saved from them changes with the rails. Each folder sets only an icon, no thumb, so a
skin draws that icon: `DefaultVideo.png` and `DefaultAudio.png` for the groups, and
its rail's glyph for a listing, `icons/<name>.png` from the skin's own media (for
example `icons/SpinnerGap.png` for Continue watching).

| Group | Folder | Path (after `?`) |
|---|---|---|
| Videos | Continue watching | `info=in_progress` |
| Videos | Next up | `info=next_up` |
| Videos | Random movies | `info=random_movies&exclude_played_days=14&limit=20` |
| Videos | Random TV shows | `info=random_tvshows&limit=20` |
| Videos | Random genre - movies | `info=random_genre&type=movie&limit=20` |
| Videos | Random genre - TV shows | `info=random_genre&type=tvshow&limit=20` |
| Videos | Tonight | `info=tonight` |
| Videos | For you | `info=watch_mixes` |
| Music | Speed dial | `info=speed_dial` |
| Music | Rediscover | `info=rediscover&limit=20` |
| Music | Random albums | `info=random_albums&limit=20` |
| Music | Random genre - albums | `info=random_genre&type=album&limit=20` |
| Music | Random genre - artists | `info=random_genre&type=artist&limit=20` |

The add-on provides `video audio`, so it is listed under both Video and Music
add-ons, and Kodi opens each in its own window with `?content_type=video` or
`?content_type=audio`: the root then lists that group's folders directly. Opened
without one, the root lists the group of the window it opens in: the Add-ons window's
Open takes the Videos window (Kodi picks video before audio), so it lists the video
folders. Anywhere else (a widget picker, Home) it lists both groups. Daily mixes is not
offered: a card plays only from the skin's rail.

A plugin path with an `info=` or a `group=` the add-on does not know returns an empty
list.
