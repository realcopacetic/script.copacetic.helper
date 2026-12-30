# author: realcopacetic

"""
Credits rails: an item's cast and the actor, artist, creator, director,
genre, studio and writer credits lists. Mixed into PluginHandlers.
"""

from __future__ import annotations

from functools import partial
from heapq import merge
from itertools import islice
from typing import Any

from resources.lib.library.json_map import JSON_PROPERTIES
from resources.lib.library.library import (
    DirectoryItem,
    build_items,
    closest_by_genre,
    enrich_with_tvshow,
    fetch_raw,
    role_endpoint,
    title_filter,
)
from resources.lib.library.setter import apply_videoinfotag, set_items
from resources.lib.shared import logger as log
from resources.lib.shared.utilities import (
    ADDON,
    library_details,
    parse_bool,
    plugin_path,
    set_plugincontent,
    to_int,
)

# Titles story_titles asks for in one call.
TITLES_ASKED = 500
METHODS = {"movie": "VideoLibrary.GetMovies", "tvshow": "VideoLibrary.GetTVShows"}


class CreditHandlers:
    """
    info=cast and the *_credits rails.
    """

    @log.duration
    def cast(self) -> list[DirectoryItem] | None:
        """
        Build a container of library video ``self.dbid``'s (type=) cast in Kodi's
        billing order: the name as label, the role as label2, the actor's thumb.

        :return: List of directory items for Kodi, or None if empty.
        """
        if not (self._require("type", "id") and (dbid := to_int(self.dbid))):
            return
        item = library_details(self.dbtype, dbid, ["cast"], "cast") or {}
        set_plugincontent(content="actors")
        actors = [
            {
                "file": plugin_path("cast"),
                "label": actor["name"],
                "label2": actor["role"],
                "art": {
                    "icon": "DefaultActor.png",
                    "thumb": actor.get("thumbnail", ""),
                },
            }
            for actor in item.get("cast", [])[: self.limit]
        ]
        return set_items(actors) or None

    @role_endpoint(
        field="actor",
        category_id=32603,
        sources=[
            ("VideoLibrary.GetMovies", "movie"),
            ("VideoLibrary.GetTVShows", "tvshow"),
        ],
        parent="actor_credits",
    )
    def actor_credits(self) -> list[DirectoryItem] | None:
        """
        Build a container of movies and TV shows featuring ``self.label``.
        """
        pass

    @role_endpoint(
        field="artist",
        category_id=32609,
        sources=[("VideoLibrary.GetMusicVideos", "musicvideo")],
        parent="artist_credits",
    )
    def _music_videos(self) -> list[DirectoryItem] | None:
        """artist_credits' music videos by artist ``self.label``."""
        pass

    @log.duration
    def artist_credits(self) -> list[DirectoryItem] | None:
        """
        Build a container of music videos by artist ``self.label``; with screen=true,
        then the library films and shows artist id= scored, is the subject of or acts
        in (_screen_titles), each item's credits_kind telling what the list holds.

        :return: List of directory items for Kodi, or None if empty.
        """
        videos = self._music_videos() or []
        if not parse_bool(self.params.get("screen")):
            return videos or None
        titles = self._screen_titles()
        kind = ("mixed" if videos else "screen") if titles else "musicvideo"
        for _, li, _ in videos + titles:
            li.setProperty("credits_kind", kind)
        return videos + titles or None

    def _screen_titles(self) -> list[DirectoryItem]:
        """
        The library films, then shows, that Wikidata's kept links tie to library artist
        id= by its MusicBrainz id, each newest first and cut to limit=.
        """
        from resources.lib.library.music import artist_identity
        from resources.lib.shared import story_links
        from resources.lib.shared.wikidata_details import wanted

        artist = artist_identity(to_int(self.dbid, 0), "artist_credits")
        if not (wanted() and artist and artist[1]):
            return []
        found = story_links.titles(story_links.ARTIST, artist[1])
        sort = {"method": "year", "order": "descending"}
        items = []
        for kind, titles in found.items():
            if self.limit and len(titles) > self.limit:
                # Art costs Kodi a query per title: only those left are read in full.
                rows = self._titled(kind, titles, None, ["year"])
                rows.sort(key=lambda row: row["year"], reverse=True)
                left = [row[f"{kind}id"] for row in rows[: self.limit]]
                titles = {dbid: titles[dbid] for dbid in left}
            items += build_items(
                self._titled(kind, titles, sort), kind, apply_videoinfotag
            )
        return items

    @staticmethod
    def _titled(
        kind: str,
        titles: dict[int, str],
        sort: dict[str, Any] | None,
        properties: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        """
        Library films or shows by id: JSON-RPC has no id filter, so match by title, then
        by id; in lots, as SQLite takes no more than 1,000 ORs.

        :param kind: movie or tvshow.
        :param titles: Each one's title by its library id.
        :param sort: The JSON-RPC sort; None for Kodi's order.
        :param properties: Properties to fetch; None for all a listing shows.
        :return: Their rows, each lot sorted.
        """
        names = sorted({*titles.values()})
        return [
            row
            for start in range(0, len(names), TITLES_ASKED)
            for row in fetch_raw(
                METHODS[kind],
                kind,
                [title_filter(names[start : start + TITLES_ASKED])],
                sort,
                "story_titles",
                properties=properties,
            )
            if row[f"{kind}id"] in titles
        ]

    @role_endpoint(
        field="director",
        category_id=32602,
        sources=[
            ("VideoLibrary.GetMovies", "movie"),
            ("VideoLibrary.GetMusicVideos", "musicvideo"),
        ],
        parent="director_credits",
    )
    def director_credits(self) -> list[DirectoryItem] | None:
        """
        Build a container of movies and music videos directed by ``self.label``.
        """
        pass

    @log.duration
    def creator_credits(self) -> list[DirectoryItem] | None:
        """
        Build a container of the library films and TV shows by the creators of TV show
        ``self.dbid`` (or tmdb_id=; a season's or episode's show), less itself: the
        shows TMDb credits them as Creator, and the films and shows they wrote.

        :return: List of directory items for Kodi, or None if empty.
        """
        from resources.lib.apis.tmdb.client import tmdb_token
        from resources.lib.apis.tmdb.context import resolve_tmdb_context
        from resources.lib.apis.tmdb.transform import creator_shows, tmdb_to_canonical

        if not tmdb_token():
            return
        ctx = resolve_tmdb_context(self.params, target=self.target_item)
        if not (show_id := to_int(ctx["tmdb_id"], 0)):
            return
        show = tmdb_to_canonical(
            "tvshow",
            show_id,
            language=self.params.get("language"),
            append_artwork=False,
        )
        if not (writers := show.get("Writers")):
            return
        # An entry cached before the ids were kept (7-day TTL) has none.
        people = show.get("properties", {}).get("tmdb_creator_ids", "")
        created = {
            show["id"]: show["names"]
            for person in filter(None, people.split(","))
            for show in creator_shows(person)
        }
        created.pop(show_id, None)
        wrote = title_filter(writers, "writers")
        sort = {"method": self.params.get("sort", "year"), "order": "descending"}
        movies = fetch_raw(
            "VideoLibrary.GetMovies",
            "movie",
            [wrote],
            sort,
            "creator_credits",
            limit=self.limit,
        )
        # Kodi keeps no writers on shows, only on their episodes.
        episodes = fetch_raw(
            "VideoLibrary.GetEpisodes",
            "episode",
            [wrote],
            None,
            "creator_credits",
            properties=["tvshowid", "showtitle"],
        )
        written = {episode["tvshowid"] for episode in episodes}
        names = [
            *(name for names in created.values() for name in names),
            *(episode["showtitle"] for episode in episodes),
        ]
        # JSON-RPC has no uniqueid filter, so match by name, then by id.
        shows = names and fetch_raw(
            "VideoLibrary.GetTVShows",
            "tvshow",
            [{"or": [title_filter(names), title_filter(names, "originaltitle")]}],
            sort,
            "creator_credits",
            properties=[*JSON_PROPERTIES["tvshow"], "uniqueid"],
        )
        shows = [
            row
            for row in shows
            if (tmdb := to_int(row.get("uniqueid", {}).get("tmdb"), 0)) in created
            or (row["tvshowid"] in written and tmdb != show_id)
        ]
        method = sort["method"]
        # Vote counts arrive as strings.
        rank = float if method == "votes" else (lambda value: value)
        ranked = merge(
            ((row, "movie") for row in movies),
            ((row, "tvshow") for row in shows),
            key=lambda pair: rank(pair[0].get(method, 0)),
            reverse=True,
        )
        set_plugincontent(content="videos", category=ADDON.getLocalizedString(32617))
        return [
            item
            for row, kind in islice(ranked, self.limit)
            for item in build_items([row], kind, apply_videoinfotag)
        ] or None

    @role_endpoint(
        field="genre",
        category_id=32607,
        sources=[
            ("VideoLibrary.GetMovies", "movie"),
            ("VideoLibrary.GetTVShows", "tvshow"),
        ],
        parent="genre_credits",
    )
    def genre_credits(self) -> list[DirectoryItem] | None:
        """
        Build a container of movies and TV shows in genre ``self.label``.
        """
        pass

    @log.duration
    def similar_titles(self) -> list[DirectoryItem] | None:
        """
        Build a container of library movies or TV shows (type=) like title id=
        (tvshowid= for an episode's show): TMDb's recommendations, then the closest by
        genre; family_apart=true keeps children's titles and the rest apart (audience.py).

        :return: List of directory items for Kodi, or None if empty.
        """
        from resources.lib.apis.tmdb.transform import recommended
        from resources.lib.shared.audience import same_audience

        if not (self._require("type") and (method := METHODS.get(self.dbtype))):
            return
        dbid = to_int(self.params.get("tvshowid") or self.dbid, 0)
        # An add-on's title has no id: its genres and TMDb id are in the path.
        title = {
            "genre": [name for name in self.label.split(" / ") if name],
            "mpaa": "",
            "uniqueid": {"tmdb": self.params.get("tmdb_id")},
        }
        if dbid:
            fields = [*title]
            title |= library_details(self.dbtype, dbid, fields, "similar_titles") or {}
        key = f"{self.dbtype}id"
        fetch = partial(
            fetch_raw, method, self.dbtype, sort=None, parent="similar_titles"
        )
        rows = fetch([], properties=["genre", "mpaa", "rating"])
        kept = rows
        if parse_bool(self.params.get("family_apart")):
            kept = same_audience(title, rows)
        # By name with no id only: a remake shares the name.
        labels = {
            row[key]: row["label"]
            for row in kept
            if (row[key] != dbid if dbid else row["label"] != self.exclude_value)
        }
        picks = []
        if titles := recommended(self.dbtype, title["uniqueid"]):
            place = {}
            for n, (uid, *named, year) in enumerate(titles):
                place |= {uid: n} | {(name, year): n for name in named}
            names = [name for _, *named, _ in titles for name in named]
            # JSON-RPC has no uniqueid filter, so match by name, then by id, or by name
            # and year with no TMDb id.
            rule = {"or": [title_filter(names), title_filter(names, "originaltitle")]}
            owned = {
                row[key]: place[own]
                for row in fetch([rule], properties=["uniqueid", "year"])
                if (
                    own := to_int(row.get("uniqueid", {}).get("tmdb"), 0)
                    or (row["label"], str(row["year"]))
                )
                in place
            }
            picks = sorted(owned, key=owned.get)
        picks += [row[key] for row in closest_by_genre(title["genre"], rows)]
        # A dict keeps the order, each title once.
        picks = [*dict.fromkeys(pick for pick in picks if pick in labels)][: self.limit]
        if not picks:
            return
        rows = fetch([title_filter(labels[pick] for pick in picks)])
        found = {row[key]: row for row in rows}
        set_plugincontent(content=f"{self.dbtype}s")
        return build_items(
            [found[pick] for pick in picks if pick in found],
            self.dbtype,
            apply_videoinfotag,
        )

    @log.duration
    def story_titles(self) -> list[DirectoryItem] | None:
        """
        Build a container of the library films and TV shows that share a place, subject,
        universe or award (kind=, value=), as metadata's story_paths names them; or of
        the artists that share an award (kind=artist_award).

        :return: List of directory items for Kodi, or None if empty.
        """
        from xbmcplugin import (
            SORT_METHOD_DATEADDED,
            SORT_METHOD_TITLE_IGNORE_THE,
            SORT_METHOD_VIDEO_RATING,
            SORT_METHOD_VIDEO_YEAR,
        )

        from resources.lib.shared import story_links

        if not self._require("kind", "value"):
            return
        found = story_links.titles(self.params["kind"], self.params["value"])
        if self.params["kind"] == story_links.ARTIST_AWARD:
            return self._story_artists(found.get("artist", {}))
        sort = {"method": "title", "ignorearticle": True}
        items, counts = [], {}
        for kind, titles in found.items():
            rows = self._titled(kind, titles, sort)
            items += build_items(rows, kind, apply_videoinfotag)
            counts[f"{kind}s"] = len(rows)
        # A mix is laid out as what most of it is, as a library list would be.
        content = max(counts, key=counts.get, default="movies")
        set_plugincontent(content=content, category=self.label)
        for method in (
            SORT_METHOD_TITLE_IGNORE_THE,
            SORT_METHOD_VIDEO_YEAR,
            SORT_METHOD_VIDEO_RATING,
            SORT_METHOD_DATEADDED,
        ):
            set_plugincontent(sort_method=method)
        return items or None

    def _story_artists(self, artists: dict[int, str]) -> list[DirectoryItem] | None:
        """story_titles' library artists, by id and name; None for none."""
        from xbmcplugin import SORT_METHOD_LABEL_IGNORE_THE

        from resources.lib.library.music import library_item, library_rows

        names = sorted({*artists.values()})
        items = [
            library_item(row, "artist")
            for start in range(0, len(names), TITLES_ASKED)
            for row in library_rows(
                "artist",
                title_filter(names[start : start + TITLES_ASKED], "artist"),
                {"method": "artist", "ignorearticle": True},
                None,
                "story_titles",
            )
            if row["artistid"] in artists
        ]
        set_plugincontent(content="artists", category=self.label)
        set_plugincontent(sort_method=SORT_METHOD_LABEL_IGNORE_THE)
        return items or None

    @role_endpoint(
        field="studio",
        category_id=32608,
        sources=[
            ("VideoLibrary.GetMovies", "movie"),
            ("VideoLibrary.GetTVShows", "tvshow"),
        ],
        parent="studio_credits",
    )
    def studio_credits(self) -> list[DirectoryItem] | None:
        """
        Build a container of movies and TV shows from studio ``self.label``.
        """
        pass

    @role_endpoint(
        field="writers",
        category_id=32604,
        sources=[
            ("VideoLibrary.GetMovies", "movie"),
            ("VideoLibrary.GetEpisodes", "episode"),
        ],
        parent="writer_credits",
        postprocess=lambda eps: enrich_with_tvshow(eps, parent="writer_credits"),
    )
    def writer_credits(self) -> list[DirectoryItem] | None:
        """
        Build a container of movies and episodes written by ``self.label``.
        """
        pass
