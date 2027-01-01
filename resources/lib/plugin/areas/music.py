# author: realcopacetic

"""
Music rails: genre and similar music, top songs, discography, popularity words, lyrics,
a film's soundtracks and a stretch of the music queue. Mixed into PluginHandlers.
"""

from __future__ import annotations

import json
from collections import Counter
from functools import cache, partial
from operator import itemgetter
from threading import Thread
from typing import Any, Callable

import xbmc

from resources.lib.apis.cache import cache_only
from resources.lib.library.json_map import JSON_PROPERTIES
from resources.lib.library.library import (
    DirectoryItem,
    build_items,
    fetch_raw,
    title_filter,
)
from resources.lib.library.music import (
    ALBUM_SONG_PROPERTIES,
    POPULAR,
    SONG_RANK_PROPERTIES,
    WEIGHTS,
    album_credit,
    artist_albums,
    artist_identity,
    artist_places,
    deezer_match,
    details_item,
    library_item,
    library_rows,
    play_place,
    rank_albums,
    rank_songs,
    similar_artists,
    song_place,
    song_play_place,
)
from resources.lib.library.setter import apply_videoinfotag, set_items
from resources.lib.library.soundtracks import (
    SOUNDTRACK,
    claim,
    lead,
    owner,
    release_year,
    screen_key,
)
from resources.lib.shared import logger as log
from resources.lib.shared.lrc import LINES, LONG, PLAIN, ROW_NEIGHBOURS
from resources.lib.shared.music_queue import stretch_start
from resources.lib.shared.speed_dial import MUSIC_TYPES
from resources.lib.shared.text import skin_metric, wrap_text
from resources.lib.shared.utilities import (
    ADDON,
    QUEUE_STRETCH,
    fold,
    home,
    library_details,
    parse_bool,
    plugin_path,
    set_plugincontent,
    to_int,
)
from resources.lib.plugin.areas.base import SEARCH_LIMIT, _VIDEO_METHODS, _MUSIC_NAMES

_LABEL = "popularity_label"


class MusicHandlers:
    """
    The music rails, lyrics and soundtracks.
    """

    @log.duration
    def genre_music(self) -> list[DirectoryItem] | None:
        """
        Build a container of library artists, albums or songs (type=) in any of the
        genres in ``self.label`` (" / " joined) or, with id=, of that artist's albums;
        random order fixed by randomise=; exclude_value leaves one out by name.

        :return: List of directory items for Kodi, or None if empty.
        """
        if not (self._require("type") and self.dbtype in MUSIC_TYPES):
            return
        genres = {*self.label.split(" / ")}
        # A scraped artist genre may tag no library song.
        if dbid := to_int(self.dbid):
            albums = library_rows(
                "album",
                {"artistid": dbid},
                None,
                None,
                "genre_music",
                ["genre"],
            )
            genres.update(*(row["genre"] for row in albums))
        return self._random_music(
            self.dbtype,
            [
                {"field": "genre", "operator": "is", "value": sorted(genres)},
                {
                    "field": _MUSIC_NAMES[self.dbtype],
                    "operator": "isnot",
                    "value": self.exclude_value,
                },
            ],
            self.label,
            "genre_music",
        )

    @log.duration
    def similar_music(self) -> list[DirectoryItem] | None:
        """
        Build a container of library artists, albums or songs (type=) like artist id=
        (an album's or song's with seed=): its similar artists', topped up as
        genre_music; genre_music alone with no id, similar artist or source.

        :return: List of directory items for Kodi, or None if empty.
        """
        if not (self._require("type") and self.dbtype in MUSIC_TYPES):
            return
        seed = self.params.get("seed", "artist")
        if (dbid := to_int(self.dbid)) and seed != "artist":
            properties = (
                ["artistid", "compilation"] if seed == "album" else ["artistid"]
            )
            details = library_details(seed, dbid, properties, "similar_music")
            # A compilation's first artist is Various Artists, so only genres are used.
            if not details or details.get("compilation"):
                self.dbid = ""
            else:
                self.dbid = str(details["artistid"][0])
        if not (
            (dbid := to_int(self.dbid))
            and (similar := similar_artists(dbid, "similar_music"))
        ):
            return self.genre_music()
        if self.dbtype == "artist":
            set_plugincontent(content="artists", category=self.label)
            place = {fold(name): n for n, name in enumerate(similar)}
            rule = {"field": "artist", "operator": "is", "value": similar}
            rows = library_rows("artist", rule, None, None, "similar_music")
            # Kodi's "is" is a LIKE, so a "_" or "%" in a name can match another artist.
            rows.sort(key=lambda row: place.get(fold(row["artist"]), len(place)))
            items = [library_item(row, "artist") for row in rows[: self.limit]]
        else:
            by = "albumartist" if self.dbtype == "album" else "artist"
            rules = [
                {"field": by, "operator": "is", "value": similar},
                {
                    "field": _MUSIC_NAMES[self.dbtype],
                    "operator": "isnot",
                    "value": self.exclude_value,
                },
            ]
            items = (
                self._random_music(self.dbtype, rules, self.label, "similar_music")
                or []
            )
        if self.limit is None or len(items) < self.limit:
            shown = {path for path, *_ in items}
            items += [item for item in self.genre_music() or [] if item[0] not in shown]
        return items[: self.limit] or None

    @staticmethod
    def _artist_songs(artistid: int, properties: list[str], parent: str) -> list[dict]:
        """
        A library artist's songs, for ranking.

        :param artistid: Library artist id.
        :param properties: Song properties to fetch.
        :param parent: Caller name for logging.
        :return: Song rows, possibly empty.
        """
        return library_rows(
            "song", {"artistid": artistid}, None, None, parent, properties
        )

    @staticmethod
    def _deezer_tracks(
        name: str, mbid: str, songs: Callable[[], list[dict]]
    ) -> list[list[str]]:
        """
        A library artist's Deezer top tracks, matched against its songs.

        :param name: Artist name.
        :param mbid: Artist MBID; empty when untagged.
        :param songs: Gives its songs, called only when a match is checked.
        :return: ["", title, album title] rows, possibly empty.
        """
        from resources.lib.apis import deezer

        key = deezer.artist_key(mbid, name)
        return deezer.top_tracks(key, name, lambda *args: deezer_match(songs(), *args))

    def _popularity(
        self, artistid: int, properties: list[str], parent: str
    ) -> tuple[list[tuple[float, list]], list[dict]]:
        """
        A library artist's popularity rankings from the sources that are on, and its
        songs, for Top songs and Discography alike; ([], []) when none can rank.

        :param artistid: Library artist id.
        :param properties: Song properties to fetch.
        :param parent: Caller name for logging.
        :return: ((weight, rows) pairs, song rows).
        """
        from resources.lib.apis import deezer, listenbrainz

        if not (identity := artist_identity(artistid, parent)):
            return [], []
        name, mbid = identity
        on_deezer = deezer.enabled()
        listens = partial(listenbrainz.top_recordings, mbid)
        if not (mbid and listenbrainz.enabled()):
            listens = list
        # Deezer first when on (ListenBrainz may queue); else
        # ListenBrainz, so an unknown artist costs no song read.
        recordings = None if on_deezer else listens()
        if not (
            (on_deezer or recordings)
            and (songs := self._artist_songs(artistid, properties, parent))
        ):
            return [], []
        tracks = self._deezer_tracks(name, mbid, lambda: songs) if on_deezer else []
        if recordings is None:
            recordings = listens()
        # ListenBrainz ranks first, so an MBID match claims its title.
        rankings = [(WEIGHTS["listenbrainz"], recordings), (WEIGHTS["deezer"], tracks)]
        return rankings, songs

    @log.duration
    def queue(self) -> list[DirectoryItem]:
        """
        Build a container of the stretch of the music queue from start=, or around the
        playing song: the queue's own items, with the place Kodi's own listing
        (playlistmusic://) gives each, and queue_position counting it from 1.

        :return: List of directory items for Kodi.
        """
        playlist = xbmc.PlayList(xbmc.PLAYLIST_MUSIC)
        size = playlist.size()
        if start := self.params.get("start"):
            start = min(to_int(start), max(size - QUEUE_STRETCH, 0))
        else:
            start = stretch_start(playlist.getposition(), size)
        set_plugincontent(content="songs")
        items = []
        for place in range(start, min(start + QUEUE_STRETCH, size)):
            item = playlist[place]
            item.setProperties(
                {
                    "playlistposition": str(place),
                    "playlisttype": str(xbmc.PLAYLIST_MUSIC),
                    "queue_position": str(place + 1),
                }
            )
            items.append((item.getPath(), item, False))
        return items

    @log.duration
    def top_songs(self) -> list[DirectoryItem] | None:
        """
        Build a container of artist ``self.dbid``'s songs most popular on ListenBrainz
        (all-time) and Deezer (now), blended, topped up with its most played; empty
        with both off.

        :return: List of directory items for Kodi, or None if empty.
        """
        from resources.lib.apis import deezer, listenbrainz

        if not (
            (deezer.enabled() or listenbrainz.enabled())
            and self._require("id")
            and (artistid := to_int(self.dbid))
        ):
            return
        rankings, songs = self._popularity(artistid, SONG_RANK_PROPERTIES, "top_songs")
        if not songs:
            return
        set_plugincontent(content="songs")
        rows = rank_songs(rankings, songs)[: self.limit]
        return [library_item(row, "song") for row in rows] or None

    @log.duration
    def search_songs(self) -> list[DirectoryItem] | None:
        """
        Build a container of the library songs added last (limit=), or of those whose
        title, album, artist or genre holds query=. Kodi's own musicdb://songs/ reads
        every match, whatever the limit.

        :return: List of directory items for Kodi, or None if none match.
        """
        set_plugincontent(content="songs")
        rules = [
            {"field": field, "operator": "contains", "value": self.search_query}
            for field in ("title", "album", "artist", "genre")
        ]
        rows = library_rows(
            "song",
            {"or": rules} if self.search_query else None,
            {"method": "dateadded", "order": "descending"},
            SEARCH_LIMIT if self.limit is None else self.limit,
            "search_songs",
        )
        return [library_item(row, "song") for row in rows] or None

    @log.duration
    def discography(self) -> list[DirectoryItem] | None:
        """
        Build a container of artist ``self.dbid``'s library albums, most popular on
        ListenBrainz and Deezer first (blended), the rest newest first; all newest
        first with both off.

        :return: List of directory items for Kodi, or None if empty.
        """
        from resources.lib.apis import deezer, listenbrainz

        if not (self._require("id") and (artistid := to_int(self.dbid))):
            return
        albums = artist_albums(artistid, "discography")
        rankings, songs = [], []
        if albums and (deezer.enabled() or listenbrainz.enabled()):
            # Top songs' own lists and order, so the two rails agree.
            rankings, songs = self._popularity(
                artistid, ALBUM_SONG_PROPERTIES, "discography"
            )
        set_plugincontent(content="albums")
        rows = rank_albums(rankings, songs, albums)[: self.limit]
        return [library_item(row, "album") for row in rows] or None

    @log.duration
    def popularity_label(self) -> list[DirectoryItem]:
        """
        One item labelled with how popular library artist, album or song ``self.dbid``
        is, never a number: with Deezer on "Charting" or "Popular", "#2 song" or "#1
        album"; with it off, by your plays ("Your #3 artist", "Your #2 song").

        :return: List of one directory item, or none with no label.
        """
        from resources.lib.apis import deezer

        if not (
            self.dbtype in MUSIC_TYPES
            and self._require("id")
            and (dbid := to_int(self.dbid))
        ):
            return []
        if online := deezer.enabled():
            words = {
                "album": self._album_word,
                "artist": self._artist_word,
                "song": self._song_word,
            }
        else:
            words = {
                "album": self._played_album,
                "artist": self._played_artist,
                "song": self._played_song,
            }
        word = words[self.dbtype]
        if online and self.again:
            with cache_only():
                label = word(dbid)
            Thread(
                target=self._word_aside, args=(word, dbid, label), daemon=True
            ).start()
        else:
            label = word(dbid)
        if not label:
            return []
        # Names whose word it is, so a skin shows it only on that item.
        whose = {"dbid": self.dbid, "dbtype": self.dbtype}
        item = {"file": plugin_path(_LABEL), "label": label, "properties": whose}
        return set_items([item])

    def _word_aside(self, word: Callable[[int], str], dbid: int, served: str) -> None:
        """
        A served popularity word, asked again online on its own thread (Deezer and
        ListenBrainz never hold the pipeline): it renews the cache for the next visit,
        and serves the list again only when the cache had no word (never a swap).

        :param word: The item type's word function.
        :param dbid: Library id.
        :param served: The word the cache answered.
        """
        try:
            if word(dbid) and not served and self.again.current():
                self.again()
        except Exception:
            # In its own thread nothing above would log the error.
            log.exception(f"{self.__class__.__name__} → popularity_label aside {dbid}")

    @staticmethod
    def _played_artist(artistid: int) -> str:
        """
        With Deezer off, "Your #3 artist": its place by the library's plays, within
        PLACES.

        :param artistid: Library artist id.
        :return: The word, or "" for none.
        """
        if artistid not in (places := artist_places(_LABEL)):
            return ""
        return ADDON.getLocalizedString(32999) % (places.index(artistid) + 1)

    def _played_album(self, albumid: int) -> str:
        """
        With Deezer off, "Your #1 album" for the album that leads its first
        artist's albums by their songs' summed plays, clearly (play_place); none for a
        compilation (Various Artists).

        :param albumid: Library album id.
        :return: The word, or "" for none.
        """
        album = library_details("album", albumid, ["artistid", "compilation"], _LABEL)
        if not album or album["compilation"]:
            return ""
        artistid = album["artistid"][0]
        albums = artist_albums(artistid, _LABEL)
        plays = Counter(dict.fromkeys(map(itemgetter("albumid"), albums), 0))
        for song in self._artist_songs(artistid, ["albumid", "playcount"], _LABEL):
            if song["albumid"] in plays:
                plays[song["albumid"]] += song["playcount"]
        if play_place(plays, albumid) != 1:
            return ""
        return ADDON.getLocalizedString(32994)

    def _played_song(self, songid: int) -> str:
        """
        With Deezer off, "Your #2 song": its title's place among its first artist's
        song titles by plays, within PLACES and clear (song_play_place).

        :param songid: Library song id.
        :return: The word, or "" for none.
        """
        if not (song := library_details("song", songid, ["artistid", "title"], _LABEL)):
            return ""
        songs = self._artist_songs(song["artistid"][0], ["playcount", "title"], _LABEL)
        place = song_play_place(songs, song["title"])
        return ADDON.getLocalizedString(32993) % place if place else ""

    def _artist_word(self, artistid: int) -> str:
        """
        "Charting" for an artist in Deezer's artist chart today, else "Popular" with
        POPULAR Deezer fans or more; nothing below, so no artist reads as unpopular.

        :param artistid: Library artist id.
        :return: The word, or "" for none.
        """
        from resources.lib.apis import deezer

        if not (identity := artist_identity(artistid, _LABEL)):
            return ""
        name, mbid = identity
        songs = cache(lambda: self._artist_songs(artistid, ["album", "title"], _LABEL))
        key = deezer.artist_key(mbid, name)
        match = deezer.artist_match(
            key, name, lambda *args: deezer_match(songs(), *args)
        )
        if not match:
            return ""
        if match[0] in deezer.chart():
            return ADDON.getLocalizedString(32995)
        return ADDON.getLocalizedString(32996) if match[1] >= POPULAR else ""

    def _album_word(self, albumid: int) -> str:
        """
        "#1 album" for the album that leads Discography's popularity order
        alone, of two or more; none for a compilation (Various Artists).

        :param albumid: Library album id.
        :return: The word, or "" for none.
        """
        album = library_details("album", albumid, ["artistid", "compilation"], _LABEL)
        if not album or album["compilation"]:
            return ""
        artistid = album["artistid"][0]
        albums = artist_albums(artistid, _LABEL)
        rankings, songs = self._popularity(artistid, ALBUM_SONG_PROPERTIES, _LABEL)
        # Ranked over the artist's albums as Discography does: it must lead alone.
        credit = album_credit(rankings, songs, albums)
        ranked = sorted((credit[row["albumid"]] for row in albums), reverse=True)
        if len(ranked) > 1 and credit[albumid] == ranked[0] > ranked[1]:
            return ADDON.getLocalizedString(32998)
        return ""

    def _song_word(self, songid: int) -> str:
        """
        "#2 song": the song's place in its first artist's Top songs, within PLACES.

        :param songid: Library song id.
        :return: The word, or "" for none.
        """
        if not (song := library_details("song", songid, ["artistid", "title"], _LABEL)):
            return ""
        properties = [*ALBUM_SONG_PROPERTIES, "playcount"]
        rankings, songs = self._popularity(song["artistid"][0], properties, _LABEL)
        place = song_place(rankings, songs, song["title"])
        return ADDON.getLocalizedString(32997) % place if place else ""

    @log.duration
    def lyrics(self) -> list[DirectoryItem] | None:
        """
        One item per synced lyric line of the playing song, as the service published
        them, with its neighbours' indexes and long when it overflows the playing box.
        The path's revision refetches; a path per line keeps a selection by path.

        :return: List of directory items for Kodi, or None if none.
        """
        lines = json.loads(home().getProperty(LINES) or "[]")
        long = set(json.loads(home().getProperty(LONG) or "[]"))
        return (
            set_items(
                {
                    "file": plugin_path(f"lyrics/{index}"),
                    "label": text,
                    "properties": {
                        "index": index,
                        "time": ms,
                        "gap": "" if text else "true",
                        "long": "true" if index in long else "",
                    }
                    | {key: index + step for key, step in ROW_NEIGHBOURS.items()},
                }
                for index, (ms, text) in enumerate(lines)
            )
            or None
        )

    @log.duration
    def lyrics_plain(self) -> list[DirectoryItem] | None:
        """
        One item per line of the playing song's plain lyrics, or with type=song&id=
        a library song's (_song_lyrics); with wrap_width= and wrap_font=, a line Kodi
        would wrap is split there. One path for every item: a refetch opens on its first.

        :return: List of directory items for Kodi, or None if none.
        """
        if self.dbtype == "song":
            return self._song_lyrics()
        rows = self._lyric_rows(home().getProperty(PLAIN))
        return set_items(rows) or None

    def _song_lyrics(self) -> list[DirectoryItem]:
        """
        Library song id's lyrics (lyrics.library); the skin asks only while it offers
        them. A served call asks LRCLIB aside: a stale answer's lines meanwhile (the
        new one shows at the next open), else one blank row marked lyrics_pending.

        :return: List of directory items for Kodi; none for no lyrics.
        """
        from resources.lib.service import lyrics

        if not (dbid := to_int(self.dbid)):
            return []
        fields = lyrics.SONG_FIELDS
        if not (song := library_details("song", dbid, fields, "lyrics_plain")):
            return []
        if (text := lyrics.library(song, self.again)) is None:
            pending = {"label": "", "properties": {"lyrics_pending": "true"}}
            return set_items([{"file": plugin_path("lyrics/plain")} | pending])
        return set_items(self._lyric_rows(text))

    def _lyric_rows(self, text: str) -> list[dict[str, Any]]:
        """
        Plain lyrics as one row a line, a line split where Kodi would wrap it in
        wrap_font= at wrap_width=.

        :param text: The lyrics.
        :return: Item dicts, one path for all; none for no text.
        """
        lines = text.splitlines()
        if (width := to_int(self.params.get("wrap_width"))) and (
            metric := skin_metric(self.params.get("wrap_font", ""))
        ):
            lines = [
                row for line in lines for row in wrap_text(metric, line, width) or [""]
            ]
        path = plugin_path("lyrics/plain")
        return [{"file": path, "label": line} for line in lines]

    @log.duration
    def soundtracks(self) -> list[DirectoryItem] | None:
        """
        Build a container of the soundtrack albums of library film, show, season or
        episode type= id=, by title and Wikidata's links (_soundtrack_links); a season's
        own lead, other seasons' go; composers=true adds its composers' other albums.
        type=album: the film or show it's from.

        :return: List of directory items for Kodi, or None if none match.
        """
        if not (self._require("type", "id") and (dbid := to_int(self.dbid))):
            return
        if self.dbtype == "album":
            return self._soundtrack_source(dbid)
        media, season = self.dbtype, None
        if media in ("season", "episode"):
            if not (
                parent := library_details(
                    media, dbid, ["tvshowid", "season"], "soundtracks"
                )
            ):
                return
            media, dbid, season = "tvshow", parent["tvshowid"], parent["season"]
        if not (
            item := library_details(
                media,
                dbid,
                ["title", "originaltitle", "year", "uniqueid"],
                "soundtracks",
            )
        ):
            return
        names = {item["title"], item["originaltitle"]}
        keys = set(map(screen_key, filter(None, names)))
        # Only what the match reads: Kodi looks art up album by album.
        properties = [
            "title",
            "year",
            "originaldate",
            "musicbrainzalbumartistid",
            "musicbrainzreleasegroupid",
        ]
        albums = library_rows(
            "album",
            {
                "or": [
                    {"field": field, "operator": "contains", "value": SOUNDTRACK}
                    for field in ("type", "genre", "styles", "album")
                ]
            },
            None,
            None,
            "soundtracks",
            properties,
        )
        claims = {album["albumid"]: claim(album["title"]) for album in albums}
        albums = [a for a in albums if claims[a["albumid"]].fits(keys, season)]
        titled = {"or": [title_filter(names), title_filter(names, "originaltitle")]}
        rivals = cache(
            lambda: [
                (type, row)
                for type in ("movie", "tvshow")
                for row in fetch_raw(
                    f"VideoLibrary.Get{_VIDEO_METHODS[type]}s",
                    type,
                    [titled],
                    None,
                    "soundtracks",
                    properties=["title", "originaltitle", "year", "uniqueid"],
                )
            ]
        )
        albums = [
            album
            for album in albums
            if (
                found := owner(
                    claims[album["albumid"]],
                    release_year(album),
                    rivals(),
                    partial(self._rank, album),
                )
            )
            and (found[0], found[1][f"{found[0]}id"]) == (media, dbid)
        ]
        known = {album["albumid"] for album in albums}
        for album in self._soundtrack_links(
            media, item.get("uniqueid", {}), properties
        ):
            if album["albumid"] not in known and (
                linked := claim(album["title"])
            ).covers(season):
                claims[album["albumid"]] = linked
                albums.append(album)
        others, names = [], ""
        if parse_bool(self.params.get("composers")):
            others, names = self._composer_albums(media, item.get("uniqueid", {}), keys)
        if not (albums or others):
            return
        albums.sort(
            key=lambda album: (
                season not in claims[album["albumid"]].seasons,
                release_year(album),
            )
        )
        set_plugincontent(content="albums")
        items = [
            details_item("album", album["albumid"], "soundtracks") for album in albums
        ]
        items = [item for item in items if item]
        own = str(len(items) or "")
        found = [details_item("album", albumid, "soundtracks") for albumid in others]
        items += [item for item in found if item]
        if others:
            for _, li, _ in items:
                li.setProperties({"soundtrack_own": own, "soundtrack_composer": names})
        return items or None

    def _composer_albums(
        self, media: str, uniqueid: dict[str, str], keys: set[str]
    ) -> tuple[list[int], str]:
        """
        The library albums of a film's or show's composers, by the MusicBrainz ids its
        kept Wikidata details give, less any that is its own soundtrack.

        :param media: movie or tvshow.
        :param uniqueid: Its library row's uniqueid.
        :param keys: Its titles' screen_keys.
        :return: Their library ids, newest first and cut to limit=, and the names of
            the composers they are by; ([], "") for none.
        """
        from resources.lib.shared import story_links
        from resources.lib.shared import wikidata_details as wd

        found = wd.linked(wd.video_key(media, uniqueid))
        own = set(found.get("soundtracks", []))
        # No art: it costs Kodi a query per album, so only those left are read in full.
        properties = [
            "artistid",
            "musicbrainzreleasegroupid",
            "originaldate",
            "title",
            "year",
        ]
        albums, scored = {}, {}
        composers = story_links.artists(found.get("composers", []))
        for artistid in composers:
            scored[artistid] = {
                row["albumid"]: release_year(row)
                for row in artist_albums(artistid, "soundtracks", properties)
                if row["musicbrainzreleasegroupid"] not in own
                and not claim(row["title"]).fits(keys, None)
            }
            albums |= scored[artistid]
        left = sorted(albums, key=albums.get, reverse=True)[: self.limit]
        names = [
            name
            for artistid, name in composers.items()
            if not scored[artistid].keys().isdisjoint(left)
        ]
        return left, " / ".join(names)

    def _soundtrack_source(self, albumid: int) -> list[DirectoryItem] | None:
        """
        The film or show soundtrack album albumid is from: the one its kept Wikidata
        details link it to, else (a soundtrack by its tags) matched by title; a show
        carries the seasons the album names in soundtrack_seasons ("3, 4").

        :param albumid: Library album id.
        :return: List of one directory item, or None if not a soundtrack or no match.
        """
        properties = [
            "genre",
            "musicbrainzalbumartistid",
            "musicbrainzreleasegroupid",
            "originaldate",
            "style",
            "title",
            "type",
            "year",
        ]
        album = library_details("album", albumid, properties, "soundtracks")
        if not album:
            return
        album_claim = claim(album["title"])
        if not (found := self._soundtrack_film(album["musicbrainzreleasegroupid"])):
            tags = (album["type"], album["title"], *album["genre"], *album["style"])
            if not any(SOUNDTRACK in tag.casefold() for tag in tags):
                return
            # owner compares keys, so search the lead only; separators may differ.
            prefix = lead(album["title"])
            rule = {
                "or": [
                    {"field": field, "operator": "startswith", "value": prefix}
                    for field in ("title", "originaltitle")
                ]
            }
            candidates = [
                (type, row)
                for type in ("movie", "tvshow")
                for row in fetch_raw(
                    f"VideoLibrary.Get{_VIDEO_METHODS[type]}s",
                    type,
                    [rule],
                    None,
                    "soundtracks",
                    properties=[*JSON_PROPERTIES[type], "uniqueid"],
                )
            ]
            rank = partial(self._rank, album)
            if not (found := owner(album_claim, release_year(album), candidates, rank)):
                return
        type, row = found
        set_plugincontent(content=f"{type}s")
        items = build_items([row], type, apply_videoinfotag)
        named = ", ".join(map(str, sorted(album_claim.seasons)))
        for _, li, _ in items:
            li.setProperty("soundtrack_seasons", named)
        return items

    @staticmethod
    def _rank(album: dict, fit: tuple[str, dict]) -> tuple[bool, bool]:
        """
        A library film's or show's ties to an album in its kept Wikidata details: its
        soundtracks list the album's release group; its composers, the album's artist.

        :param album: AudioLibrary row with its MusicBrainz release group and artists.
        :param fit: (movie or tvshow, row with uniqueid).
        :return: (linked by id, scored by the album's artist), the link first.
        """
        from resources.lib.shared import wikidata_details as wd

        found = wd.linked(wd.video_key(fit[0], fit[1].get("uniqueid", {})))
        return (
            album["musicbrainzreleasegroupid"] in found.get("soundtracks", []),
            not set(album["musicbrainzalbumartistid"]).isdisjoint(
                found.get("composers", [])
            ),
        )

    @staticmethod
    def _soundtrack_links(
        media: str, uniqueid: dict[str, str], properties: list[str]
    ) -> list[dict]:
        """
        The library albums Wikidata links to a film or show, by their release groups
        (its P406 albums', and albums whose P9899 names it).

        :param media: movie or tvshow.
        :param uniqueid: Its library row's uniqueid.
        :param properties: The album properties to read.
        :return: AudioLibrary rows; none with the setting off or no link kept.
        """
        from resources.lib.shared import wikidata_details as wd

        found = wd.linked(wd.video_key(media, uniqueid))
        if not (groups := set(found.get("soundtracks", []))):
            return []
        rows = library_rows(
            "album", None, None, None, "soundtracks", ["musicbrainzreleasegroupid"]
        )
        return [
            library_details("album", row["albumid"], properties, "soundtracks")
            for row in rows
            if row["musicbrainzreleasegroupid"] in groups
        ]

    @staticmethod
    def _soundtrack_film(group: str) -> tuple[str, dict] | None:
        """
        The library film or show Wikidata says a soundtrack album was made for, by
        their TMDb and IMDb ids: the first one found.

        :param group: The album's MusicBrainz release group id; "" for none.
        :return: The (type, row) pair; None with the setting off or no link kept.
        """
        from resources.lib.shared import wikidata_details as wd

        found = wd.linked(("album", group) if group else None)
        if not (films := found.get("films")):
            return None
        for type in ("movie", "tvshow"):
            # JSON-RPC has no uniqueid filter: read every id, then the match's details.
            rows = fetch_raw(
                f"VideoLibrary.Get{_VIDEO_METHODS[type]}s",
                type,
                [],
                None,
                "soundtracks",
                properties=["uniqueid"],
            )
            for row in rows:
                if any(
                    kind in (type, "") and row.get("uniqueid", {}).get(name) == value
                    for kind, name, value in films
                ):
                    dbid, properties = row[f"{type}id"], JSON_PROPERTIES[type]
                    return type, library_details(type, dbid, properties, "soundtracks")
        return None
