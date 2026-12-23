# author: realcopacetic

"""
An item's metadata for info=metadata (DataHandler): its labels, chips, a set's years,
an album's format, most played song and compilation artists, a one-track single's
song; TMDb's merged into the library's (merge_metadata). Called by
plugin/areas/metadata.py.
"""

from __future__ import annotations

import posixpath
import random
from collections import Counter
from functools import cached_property
from typing import Any, Collection, Iterable, Mapping

from resources.lib.shared.chips import chip_names
from resources.lib.shared.utilities import (
    get_infolabels,
    infolabel,
    json_call,
    library_details,
    lone_song,
    named,
    plugin_path,
    session_salt,
    split,
    split_random,
    to_int,
)

# Music genres are whole names ("Drum & Bass"); in TMDb's video ones " & " joins two.
_WHOLE_GENRES = frozenset({"album", "artist", "song", "musicvideo"})
# Lossless audio by file extension; an .m4a (ALAC or AAC) by its bitrate in kbps.
LOSSLESS_EXTENSIONS = frozenset(
    {"aif", "aiff", "alac", "ape", "dff", "dsf", "flac", "tta", "wav", "wv"}
)
M4A_LOSSLESS_KBPS = 320
# MusicBrainz's artist id for Various Artists.
VARIOUS_ARTISTS = "89ad4ac3-39f7-470e-963a-56509c546377"
# A compilation's track artists named before the rest are counted (+N).
COMPILATION_NAMES = 2


def has_value(value: Any) -> bool:
    """Whether a value should be preserved and not overwritten."""
    return value not in (None, "", [], {})


def merge_metadata(
    base: dict[str, Any],
    incoming: Mapping[str, Any],
    *,
    prefer_incoming: bool = False,
    fill_only: Collection[str] = (),
    ignore_keys: Collection[str] = ("art", "file"),
) -> dict[str, Any]:
    """Merge incoming metadata into a base metadata dict.
    Mutates ``base`` in place using has_value rules and overwrite policy.

    :param base: Local metadata dict to update in place.
    :param incoming: Metadata dict to merge values from.
    :param prefer_incoming: If true, prefer incoming over non-empty base.
    :param fill_only: Keys incoming only fills when empty, whatever prefer_incoming.
    :param ignore_keys: Top-level keys to skip entirely when merging.
    :return: Updated base metadata dict.
    """

    def _merge(dst: dict, src: Mapping, skip: Collection[str] = ()) -> None:
        for key, value in src.items():
            if (
                key not in skip
                and has_value(value)
                and (
                    (prefer_incoming and key not in fill_only)
                    or not has_value(dst.get(key))
                )
            ):
                dst[key] = value

    if isinstance(props := incoming.get("properties"), Mapping):
        _merge(base.setdefault("properties", {}), props)
    _merge(base, incoming, skip=("properties", *ignore_keys))
    return base


class DataHandler:
    """Extracts metadata for a Kodi ListItem and prepares a normalized dict."""

    def __init__(
        self,
        target: str,
        dbtype: str,
        dbid: str,
    ) -> None:
        """
        Initialize the handler with listitem, dbtype and dbid.

        :param target: InfoLabel prefix (e.g. "Container(3100).ListItem").
        :param dbtype: Database content type (e.g. video or tvshow).
        :param dbid: Database ID for the given item.
        """
        self.target = target
        self.dbtype = dbtype
        self.dbid = dbid
        self.infolabels = get_infolabels(
            self.target,
            [
                "Label",
                "Director",
                "Writer",
                "Genre",
                "Studio",
                "Plot",
                "PlotOutline",
                "Tagline",
                "Title",
                "Trailer",
                "TVShowTitle",
            ],
        )

    def fetch_data(
        self,
        *,
        random_pick: Collection[str] = (),
        genre_aliases: Iterable[tuple[str, str]] = (),
        genre_chips: int = 0,
        genre_row: int = 0,
        mood_chips: int = 0,
        album_format: bool = False,
        most_played: bool = False,
        compilation_artists: bool = False,
        name_counts: bool = True,
        one_track_album: bool = False,
        artist_links: int = 0,
    ) -> dict[str, object]:
        """
        Build a normalized metadata dictionary.

        :param random_pick: Fields ("director", "genre") to publish one random pick of.
        :param genre_aliases: (substring, name) pairs renaming the picked genre.
        :param genre_chips: Characters two genre chips may hold (chip_names).
        :param genre_row: Genres to name one by one (genre_1 …), as a row of chips.
        :param mood_chips: Characters two of an artist's mood chips may hold.
        :param album_format: An album's most common audio format (audio_format).
        :param most_played: An album's or artist's most played song (_most_played).
        :param compilation_artists: A compilation's main track artists (its own).
        :param name_counts: Whether compilation_artists counts the rest (+N).
        :param one_track_album: Whether a song is its album's only one (a single).
        :param artist_links: Artists to link an album or song to (_artist_links).
        :return: Dictionary with art, resume, contributors, etc.
        """
        label = self.infolabels["Label"]
        directors, genres = self.infolabels["Director"], self.infolabels["Genre"]
        pick_genre, pick_director = "genre" in random_pick, "director" in random_pick
        properties = self._albumartist() | self._set_span() | {"dbid": self.dbid}
        if genre_chips or genre_row:
            names = self._genres(genres)
            if genre_chips:
                properties |= chip_names(names, genre_chips, "genre")
            properties |= {
                f"genre_{n}": name for n, name in enumerate(names[:genre_row], 1)
            }
        if mood_chips and self.dbtype == "artist":
            moods = infolabel(f"{self.target}.Property(artist_mood)")
            names = moods.split(" / ") if moods else []
            properties |= chip_names(names, mood_chips, "mood")
        if album_format and self.dbtype == "album":
            properties |= self._album_format()
        if most_played and self.dbtype in ("album", "artist"):
            properties |= self._most_played()
        if compilation_artists and self.dbtype == "album":
            properties |= self._compilation_artists(name_counts)
        if one_track_album and self.dbtype == "song":
            properties |= self._one_track_album()
        if artist_links and self.dbtype in ("album", "song"):
            properties |= self._artist_links(artist_links)
        if pick_genre or pick_director:
            # Seeded per item and Kodi session, so a refire keeps the rails it fed;
            # drawing the genre first makes a genre-only pick match a full one's.
            rng = random.Random(f"{session_salt()}:{self.dbtype}:{self.dbid}:{label}")
            if pick_genre:
                properties["genre_query"], genres = split_random(
                    genres,
                    rng=rng,
                    aliases=genre_aliases,
                    parts=self.dbtype not in _WHOLE_GENRES,
                )
            # Directors stay whole names, for the credits queries.
            if pick_director:
                directors, _ = split_random(directors, rng=rng)
        return {
            "file": plugin_path("metadata"),
            "label": label,
            "label2": label,
            "Directors": [directors] if pick_director else directors.split(" / "),
            "Genres": [genres] if pick_genre else genres.split(" / "),
            "Studios": self._studio(),
            "Writers": split(self.infolabels["Writer"]),
            "Plot": self.infolabels["Plot"],
            "PlotOutline": self.infolabels["PlotOutline"],
            "TagLine": self.infolabels["Tagline"],
            "Title": self.infolabels["Title"],
            "TvShowTitle": self.infolabels["TVShowTitle"],
            "Trailer": self.infolabels["Trailer"],
            "properties": properties,
        }

    def _albumartist(self) -> dict[str, str]:
        """
        First album artist of an album or song, by id and name, so music rails
        can use musicdb ?artistid= paths and name-safe plugin paths.

        :return: albumartist_id and albumartist, or {} for other types.
        """
        if self.dbtype not in ("album", "song"):
            return {}
        song = self.dbtype == "song"
        ids, names = (
            ("albumartistid", "albumartist") if song else ("artistid", "artist")
        )
        found = self._music_details
        if not found.get(ids):
            return {}
        return {"albumartist_id": str(found[ids][0]), "albumartist": found[names][0]}

    @cached_property
    def _music_details(self) -> dict[str, Any]:
        """
        An album's or song's library details for _albumartist, _one_track_album and
        _artist_links, in one call: its album artists, and a song's artists and album.

        :return: The details; {} for an id Kodi no longer has.
        """
        fields = (
            ["albumartistid", "albumartist", "albumid", "artistid", "artist", "album"]
            if self.dbtype == "song"
            else ["artistid", "artist"]
        )
        return (
            library_details(
                self.dbtype, to_int(self.dbid), fields, self.__class__.__name__
            )
            or {}
        )

    def _genres(self, genres: str) -> list[str]:
        """
        The item's genres; an episode with none (a served one) takes its show's.

        :param genres: The item's Genre infolabel.
        :return: Genre names, in the library's order.
        """
        if self.dbtype == "episode" and not genres:
            show = library_details(
                "tvshow",
                to_int(infolabel(f"{self.target}.TVShowDBID")),
                ["genre"],
                self.__class__.__name__,
            )
            return (show or {}).get("genre", [])
        return genres.split(" / ") if genres else []

    def _album_format(self) -> dict[str, str]:
        """
        The album's most common audio format across its songs (audio_format).

        :return: format_codec with format_samplerate or format_bitrate; {} for none.
        """
        songs = json_call(
            "AudioLibrary.GetSongs",
            properties=["file", "samplerate", "bitrate"],
            params={"filter": {"albumid": to_int(self.dbid)}},
            parent=self.__class__.__name__,
        )
        formats = Counter(
            audio_format(s["file"], s["samplerate"], s["bitrate"])
            for s in songs.get("result", {}).get("songs", [])
        )
        formats.pop(None, None)
        return dict(formats.most_common(1)[0][0]) if formats else {}

    def _most_played(self) -> dict[str, str]:
        """
        The album's or artist's song with the most plays: two or more, and more than
        any other's (an album played through has none). An album's names the song's
        artists when none of them is an album artist (a compilation's song).

        :return: most_played, with most_played_artist as above; {} for none.
        """
        response = json_call(
            "AudioLibrary.GetSongs",
            properties=[
                "title",
                "playcount",
                "displayartist",
                "artistid",
                "albumartistid",
            ],
            sort={"method": "playcount", "order": "descending"},
            query_filter={f"{self.dbtype}id": to_int(self.dbid)},
            limit=2,
            parent=self.__class__.__name__,
        )
        songs = response.get("result", {}).get("songs", [])
        plays = [song["playcount"] for song in songs] + [0]
        if plays[0] < 2 or plays[0] == plays[1]:
            return {}
        top = songs[0]
        found = {"most_played": top["title"]}
        if self.dbtype == "album" and set(top["artistid"]).isdisjoint(
            top["albumartistid"]
        ):
            found["most_played_artist"] = top["displayartist"]
        return found

    def _one_track_album(self) -> dict[str, str]:
        """
        Whether the song is its album's only song: a one-track single.

        :return: one_track_album "true"; {} for a song with others on its album.
        """
        albumid = self._music_details.get("albumid")
        if not (albumid and lone_song(albumid, self.__class__.__name__)):
            return {}
        return {"one_track_album": "true"}

    @cached_property
    def _track_artists(self) -> list[tuple[int, str]]:
        """
        The album's track artists, those on the most tracks first (ties in Kodi's order).

        :return: Id and name pairs.
        """
        songs = json_call(
            "AudioLibrary.GetSongs",
            properties=["artistid", "artist"],
            query_filter={"albumid": to_int(self.dbid)},
            parent=self.__class__.__name__,
        )
        tracks = Counter(
            credit
            for song in songs.get("result", {}).get("songs", [])
            for credit in zip(song["artistid"], song["artist"])
        )
        return [credit for credit, _ in tracks.most_common()]

    def _artist_links(self, limit: int) -> dict[str, str]:
        """
        The library items an album or song leads to: its artists (a song's own, then
        its album's; a Various Artists album's track artists) and a song's album.

        :param limit: Most artists to return.
        :return: artist_1 … and album_1, each with its _dbtype and _dbid.
        """
        found = self._music_details
        credits = [*zip(found.get("artistid", []), found.get("artist", []))]
        links = {}
        if self.dbtype == "song":
            credits += zip(found.get("albumartistid", []), found.get("albumartist", []))
            if found.get("album"):
                links["album_1"] = ("album", found["albumid"], found["album"])
        # Kodi files untagged music under an artist with no name.
        skipped = ("", "various artists")
        artists = [c for c in dict.fromkeys(credits) if c[1].casefold() not in skipped]
        if not artists and self.dbtype == "album":
            artists = [c for c in self._track_artists if c[1].casefold() not in skipped]
        for n, credit in enumerate(artists[:limit], 1):
            links[f"artist_{n}"] = ("artist", *credit)
        return {
            key: value
            for name, (dbtype, dbid, label) in links.items()
            for key, value in (
                (name, label),
                (f"{name}_dbtype", dbtype),
                (f"{name}_dbid", str(dbid)),
            )
        }

    def _compilation_artists(self, counts: bool) -> dict[str, str]:
        """
        A compilation's track artists, those on the most tracks first (ties in Kodi's
        order): "Glorilla, Travis Scott +18". One by Kodi's flag or Various Artists.

        :param counts: Whether the rest are counted (+18).
        :return: compilation_artists; {} for an album that isn't one.
        """
        found = (
            library_details(
                "album",
                to_int(self.dbid),
                ["compilation", "musicbrainzalbumartistid"],
                self.__class__.__name__,
            )
            or {}
        )
        if not (
            found.get("compilation")
            or VARIOUS_ARTISTS in found.get("musicbrainzalbumartistid", [])
        ):
            return {}
        if not (names := [name for _, name in self._track_artists]):
            return {}
        shown = names[:COMPILATION_NAMES]
        more = len(names) - len(shown) if counts else 0
        return {"compilation_artists": named(shown, more)}

    def _studio(self) -> str:
        """
        Returns first studio name, as the library has it, so studio queries match.
        Sets carry none, so a set takes its earliest movie's.

        :return: Studio string or empty string.
        """
        if self.dbtype == "set":
            movies = self._set_movies
            return next(iter(movies[0]["studio"]), "") if movies else ""
        return split(self.infolabels["Studio"])

    def _set_span(self) -> dict[str, str]:
        """
        A set's number of films and their first and last years, the last only when it
        differs. Kodi's ListItem(-1) reads relative to the set rail's cursor.

        :return: set_count, set_first_year and set_last_year; {} for other types.
        """
        if self.dbtype != "set" or not self._set_movies:
            return {}
        count = {"set_count": str(len(self._set_movies))}
        if not (years := [m["year"] for m in self._set_movies if m["year"]]):
            return count
        last = "" if years[-1] == years[0] else str(years[-1])
        return count | {"set_first_year": str(years[0]), "set_last_year": last}

    @cached_property
    def _set_movies(self) -> list[dict[str, Any]]:
        """
        The set's movies by year, with their studios and years (one call for both).

        :return: Movie rows, earliest first; [] for an empty set.
        """
        details = json_call(
            "VideoLibrary.GetMovieSetDetails",
            params={
                "setid": to_int(self.dbid),
                "movies": {
                    "properties": ["studio", "year"],
                    "sort": {"method": "year"},
                },
            },
            parent=self.__class__.__name__,
        )
        return details.get("result", {}).get("setdetails", {}).get("movies", [])


def audio_format(path: str, samplerate: int, bitrate: int) -> tuple | None:
    """
    A file's format as the info screen names it: lossless by its sample rate (kHz,
    as ListItem.SampleRate), lossy by its bitrate (kbps).

    :param path: The file, whose extension is the codec.
    :param samplerate: Sample rate in Hz.
    :param bitrate: Bitrate in kbps.
    :return: Hashable (property, value) pairs; None without an extension or rate.
    """
    if not (codec := posixpath.splitext(path)[1][1:].lower()):
        return None
    if codec in LOSSLESS_EXTENSIONS or (codec == "m4a" and bitrate > M4A_LOSSLESS_KBPS):
        detail = samplerate and ("format_samplerate", f"{samplerate / 1000:.5g}")
    else:
        detail = bitrate and ("format_bitrate", str(bitrate))
    return (("format_codec", codec), detail) if detail else None
