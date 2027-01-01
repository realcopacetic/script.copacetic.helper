# author: realcopacetic

"""
Widget lists: in progress, next up, seasons, random and rediscover rails, tonight's
picks, film, TV and daily mixes, speed dial, search's best matches and PVR broadcasts.
Mixed into PluginHandlers.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from datetime import datetime, timezone
from functools import cache, partial
from heapq import merge
from itertools import chain, islice
from operator import itemgetter
from typing import Any
from urllib.parse import quote, urlencode

from xbmc import getLocalizedString
from xbmcgui import ListItem
from xbmcplugin import SORT_METHOD_LASTPLAYED

from resources.lib.apis.cache import cache_only, cached
from resources.lib.library.json_map import HEAVY_FIELDS, trim_properties
from resources.lib.library.library import (
    DirectoryItem,
    build_items,
    enrich_with_tvshow,
    fetch_and_add,
    fetch_raw,
    random_rows,
    seeded_genres,
    seeded_sort,
    title_filter,
    video_genre_sizes,
)
from resources.lib.library.music import (
    artist_names,
    dial_item,
    library_item,
    library_rows,
    mix_cards,
)
from resources.lib.library.pvr import BROADCAST_FIELDS, broadcast_items
from resources.lib.library.setter import apply_videoinfotag, set_items
from resources.lib.shared import logger as log
from resources.lib.shared import watch
from resources.lib.shared.logger import ADDON_ID
from resources.lib.shared.mix import (
    card,
    genre_ids,
    kept_mix,
    leading_cards,
    played_songs,
)
from resources.lib.shared.speed_dial import SpeedDial
from resources.lib.shared.utilities import (
    ADDON,
    condition,
    infolabel,
    json_call,
    parse_bool,
    set_plugincontent,
    song_item,
    to_int,
)
from resources.lib.plugin.areas.base import SEARCH_LIMIT, _VIDEO_METHODS, _MUSIC_NAMES

_TITLES = "videodb://tvshows/titles/"
# A mix card's list keeps its row's folders, age and rating system.
_WATCH_PARAMS = ("folders", "folders_mode", "max_age", "rating_system")
# Titles a mix card's plot names, and Kodi's word for its kind.
_MIX_TITLES = 4
_MIX_KIND = {"movie": 342, "tvshow": 20343}
# The picks whose art a card slides through, and what it takes from the first.
_MIX_SLIDES = 6
_MIX_ART = ("poster", "fanart", "landscape")
_TITLES_PATH = re.compile(rf"{_TITLES}(\d+)/(?:(-?\d+)/)?")


class WidgetHandlers:
    """
    The home screen's and library's widget rails.
    """

    @log.duration
    def in_progress(self) -> list[DirectoryItem] | None:
        """
        Build a container of in-progress movies and episodes: movies, then episodes,
        or with merged=true one list by last played, cut to limit.

        :return: List of directory items for Kodi, or None if none.
        """
        from concurrent.futures import ThreadPoolExecutor

        set_plugincontent(
            content="videos",
            category=ADDON.getLocalizedString(32601),
            sort_method=SORT_METHOD_LASTPLAYED,
        )
        filters = [self.filter_inprogress, *self.filter_folders]

        def fetch(media_type: str) -> list[tuple[str, DirectoryItem]]:
            played = []

            def keep(rows: list[dict[str, Any]]) -> None:
                if media_type == "episode":
                    enrich_with_tvshow(rows, parent="in_progress")
                played.extend(row.get("lastplayed", "") for row in rows)

            items = fetch_and_add(
                method=f"VideoLibrary.Get{media_type.title()}s",
                media_type=media_type,
                filters=filters,
                sort=self.sort_lastplayed,
                limit=self.limit,
                parent="in_progress",
                tag_applier=apply_videoinfotag,
                postprocess=keep,
                properties=trim_properties(media_type, HEAVY_FIELDS),
            )
            return list(zip(played, items))

        kinds = (("movie", "tvshow"), ("episode", "movie"))
        types = [media_type for media_type, other in kinds if self.dbtype != other]
        with ThreadPoolExecutor(max_workers=len(types)) as pool:
            fetched = list(pool.map(fetch, types))

        if parse_bool(self.params.get("merged")):
            # Each list is newest first, so merging keeps that order across both.
            pairs = islice(merge(*fetched, key=itemgetter(0), reverse=True), self.limit)
        else:
            pairs = chain.from_iterable(fetched)
        return [item for _, item in pairs] or None

    @log.duration
    def next_up(self) -> list[DirectoryItem] | None:
        """
        Build a container of "next up" TV episodes — the lowest unwatched
        non-special episode for each in-progress show.

        :return: List of directory items for Kodi, or None if none.
        """
        set_plugincontent(
            content="episodes",
            category=ADDON.getLocalizedString(32600),
            sort_method=SORT_METHOD_LASTPLAYED,
        )
        # Without "end", Kodi returns every show, as it does for a start past the end.
        page = self.limit
        rounds = [{"start": 0, "end": page}, {"start": page}] if page else [None]
        ordered_episodes, seen = [], set()
        for limits in rounds:
            fetched = fetch_raw(
                "VideoLibrary.GetTVShows",
                "tvshow",
                [self.filter_inprogress, *self.filter_folders],
                sort=self.sort_lastplayed,
                parent="next_up",
                params=limits and {"limits": limits},
                properties=[
                    "title",
                    "studio",
                    "mpaa",
                    "lastplayed",
                    "episode",
                    "watchedepisodes",
                    "art",
                ],
            )
            if shows := [s for s in fetched if s["tvshowid"] not in seen]:
                ordered_episodes += self._next_up_cards(shows)
                seen.update(s["tvshowid"] for s in shows)
            if not page or len(fetched) < page or len(ordered_episodes) >= page:
                break

        if not ordered_episodes:
            log.debug(f"{self.__class__.__name__} → next_up: No next up episodes.")
            return None

        return build_items(
            ordered_episodes[:page], "episode", tag_applier=apply_videoinfotag
        )

    def _next_up_cards(self, shows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """
        Lowest unwatched non-special episode per show, in the shows' order: a light
        read of every unwatched one to pick from, then the picks' details.

        :param shows: In-progress shows from VideoLibrary.GetTVShows.
        :return: Episode dicts carrying show-level studio, mpaa and art.
        """
        pending_ids = {s["tvshowid"] for s in shows}

        bulk_episodes = fetch_raw(
            "VideoLibrary.GetEpisodes",
            "episode",
            [
                self.filter_unwatched,
                self.filter_no_specials,
                title_filter((s["title"] for s in shows), field="tvshow"),
            ],
            sort={"order": "ascending", "method": "episode"},
            parent="next_up",
            properties=["tvshowid", "season", "episode"],
        )

        # The bulk result is sorted by episode, so the first hit per show wins.
        first_per_show = {}
        for ep in bulk_episodes:
            sid = ep.get("tvshowid")
            if sid in pending_ids and sid not in first_per_show:
                first_per_show[sid] = ep
        if not first_per_show:
            return []

        # JSON-RPC can't filter by id: these narrow it (numbers first, as they're
        # quicker to test), the id then decides.
        picks = [
            {
                "and": [
                    {"field": "season", "operator": "is", "value": str(ep["season"])},
                    {"field": "episode", "operator": "is", "value": str(ep["episode"])},
                    title_filter([s["title"]], field="tvshow"),
                ]
            }
            for s in shows
            if (ep := first_per_show.get(s["tvshowid"]))
        ]
        details = fetch_raw(
            "VideoLibrary.GetEpisodes",
            "episode",
            [{"or": picks}],
            sort=None,
            parent="next_up",
            properties=trim_properties("episode", HEAVY_FIELDS | {"art"}),
        )
        by_id = {ep["episodeid"]: ep for ep in details}

        cards = []
        for s in shows:
            pick = first_per_show.get(s["tvshowid"])
            if pick is None or (ep := by_id.get(pick["episodeid"])) is None:
                # Only unwatched specials remain, which the bulk query leaves out.
                continue
            ep["studio"] = s.get("studio", [])
            ep["mpaa"] = s.get("mpaa", "")
            ep["art"] = {f"tvshow.{k}": v for k, v in s.get("art", {}).items()}
            cards.append(ep)
        return cards

    def seasons(self) -> list[DirectoryItem] | None:
        """
        The seasons of the show listed at ``path`` (a library titles path) for the
        season tabs: All first, where Kodi shows it, and Specials last. The listed
        season carries property current; a flattened listing gets none.

        :return: One item per season, or None for a path that is no show's.
        """
        found = _TITLES_PATH.match(self.params.get("path", ""))
        # -2: the show is flattened, with no season folders.
        if not found or found[2] == "-2":
            return None
        show, listed = found.groups()
        rows = (
            json_call(
                "VideoLibrary.GetSeasons",
                properties=["season"],
                params={"tvshowid": int(show)},
                parent="seasons",
            )
            .get("result", {})
            .get("seasons", [])
        )
        seasons = [
            (row["season"], row["label"])
            for row in sorted(rows, key=lambda r: (r["season"] == 0, r["season"]))
        ]
        # Kodi's All item rule; its count takes linked movies, which GetSeasons omits.
        if listed == "-1" or (
            len(seasons) > 1 and condition("System.GetBool(videolibrary.showallitems)")
        ):
            seasons.insert(0, (-1, getLocalizedString(20366).lstrip("* ")))
        return set_items(
            {
                # Kodi's own season paths, so Back finds the season in its list.
                "file": f"{_TITLES}{show}/{season}/?tvshowid={show}",
                "label": label,
                "properties": {"current": "true" if str(season) == listed else ""},
            }
            for season, label in seasons
        )

    @log.duration
    def random_movies(self) -> list[DirectoryItem] | None:
        """
        Build a seed-stable randomised container of movies.
        exclude_played_days=N leaves out movies played in the last N days.
        """
        days = to_int(self.params.get("exclude_played_days"))
        played = {
            "field": "lastplayed",
            "operator": "notinthelast",
            "value": f"{days} days",
        }
        return self._random_video(
            method="VideoLibrary.GetMovies",
            media_type="movie",
            content="movies",
            category=ADDON.getLocalizedString(32605),
            parent="random_movies",
            filters=([played] if days else []) + self.filter_folders,
        )

    @log.duration
    def random_tvshows(self) -> list[DirectoryItem] | None:
        """Build a seed-stable randomised container of TV shows."""
        return self._random_video(
            method="VideoLibrary.GetTVShows",
            media_type="tvshow",
            content="tvshows",
            category=ADDON.getLocalizedString(32606),
            parent="random_tvshows",
            filters=self.filter_folders,
        )

    @log.duration
    def random_albums(self) -> list[DirectoryItem] | None:
        """Build a seed-stable randomised container of library albums."""
        return self._random_music(
            "album", [], ADDON.getLocalizedString(32610), "random_albums"
        )

    @log.duration
    def rediscover(self) -> list[DirectoryItem] | None:
        """
        Build a seed-stable randomised container of songs not played in 90 days
        that you played five times or more, or liked (Skin.String(like_threshold)).
        """
        missed = [{"field": "playcount", "operator": "greaterthan", "value": "4"}]
        if (threshold := to_int(infolabel("Skin.String(like_threshold)"))) > 0:
            missed.append(
                {
                    "field": "userrating",
                    "operator": "between",
                    "value": [str(threshold), "10"],
                }
            )
        stale = {"field": "lastplayed", "operator": "notinthelast", "value": "90"}
        return self._random_music(
            "song",
            [stale, {"or": missed}],
            ADDON.getLocalizedString(32836),
            "rediscover",
        )

    @log.duration
    def daily_mixes(self) -> list[DirectoryItem] | None:
        """
        A card per genre bucket you played most lately (shared.mix.leading_cards), its
        mix drawn once a day and kept (kept_mix), similar artists from the cache alone;
        the skin's click plays it (start_mix type=daily).
        """
        set_plugincontent(category=ADDON.getLocalizedString(32837))
        owned = cache(partial(artist_names, "daily_mixes", album_artists=True))
        ids = genre_ids()
        with cache_only():
            drawn = (
                (key, kept_mix(key, seeds, owned, library=ids))
                for key, seeds in leading_cards(played_songs())
            )
            # A card left with no genres by a clean opens nothing; the next replaces it.
            live = ((key, mix) for key, mix in drawn if ids.keys() & mix["genres"])
            mixes = [*islice(live, self.limit)]
        return mix_cards(mixes, ids) if mixes else None

    @log.duration
    def daily_mix(self) -> list[DirectoryItem] | None:
        """
        A daily mix card's songs in play order, the list its click plays: what Kodi's
        own Play, Queue and Browse read. id= is the card's genre id.
        """
        if not self._require("id"):
            return None
        # None when the genre left the library since its card loaded.
        genre = {v: k for k, v in genre_ids().items()}.get(to_int(self.dbid))
        if not genre:
            return None
        set_plugincontent(
            content="songs", category=ADDON.getLocalizedString(32838) % genre
        )
        with cache_only():
            mix = kept_mix(card(genre), stale=True)
        genres = json.dumps(mix["genres"])
        return [
            (song["file"], song_item(song, mix_genres=genres), False)
            for song in mix["songs"]
        ]

    @log.duration
    def tonight(self) -> list[DirectoryItem] | None:
        """
        One film or episode for this evening (shared.watch): the one shown today
        while still unwatched, else the first of the day's shortlist that ends in time,
        its reason the item's `reason`. max_age=N keeps to age ratings that allow age N.
        """
        set_plugincontent(content="videos", category=ADDON.getLocalizedString(32869))
        scope = self._watch_scope
        picks = watch.kept(*scope)["tonight"]
        pick = watch.showing(*scope, picks)
        while pick := pick or watch.fitting(picks, datetime.now()):
            kind, *named = pick[:4]
            if items := self._watch_items(kind, [named], episodes=True):
                watch.note_shown(*scope, pick)
                return items
            picks.remove(pick)
            pick = None
        return None

    @log.duration
    def watch_mixes(self) -> list[DirectoryItem] | None:
        """
        A card per film or TV mix of the day (shared.watch.mixes), with its first
        picks' art, its titles as the plot and its count as `reason`; a card opens
        its list (watch_mix). max_age=N keeps to age ratings that allow age N.
        """
        set_plugincontent(category=ADDON.getLocalizedString(32873))
        kept = watch.kept(*self._watch_scope)
        mixes = kept["mixes"][: self.limit]
        rows = {
            kind: {
                row[f"{kind}id"]: row
                for row in self._watch_rows(
                    kind,
                    [
                        pick
                        for mix in mixes
                        if mix["kind"] == kind
                        for pick in mix["picks"]
                    ],
                    ["art", played],
                )
            }
            for kind, played in watch.PLAYED.items()
        }
        # The day keeps Kodi from opening a card on yesterday's saved list.
        scope = {"day": kept["day"]}
        scope |= {key: self.params[key] for key in _WATCH_PARAMS if key in self.params}
        cards = []
        for mix in mixes:
            live = [
                (title, rows[mix["kind"]][dbid]["art"])
                for dbid, title, _ in mix["picks"]
                if dbid in rows[mix["kind"]]
            ]
            if not live:
                continue
            titles, arts = zip(*live)
            # Fanart holds no title for a square to cut.
            slides = [
                art.get("fanart") or art.get("poster", "") for art in arts[:_MIX_SLIDES]
            ]
            li = ListItem(mix["label"], offscreen=True)
            li.setArt(
                {key: arts[0][key] for key in _MIX_ART if key in arts[0]}
                | {
                    f"square{n or ''}": url
                    for n, url in enumerate(filter(None, slides))
                }
                | {"icon": "DefaultVideoPlaylists.png"}
            )
            if titles[_MIX_TITLES:]:
                plot = ADDON.getLocalizedString(32841) % ", ".join(titles[:_MIX_TITLES])
            elif titles[1:]:
                *first, last = titles
                plot = ADDON.getLocalizedString(32840) % (", ".join(first), last)
            else:
                plot = titles[0]
            li.getVideoInfoTag().setPlot(plot)
            kind = getLocalizedString(_MIX_KIND[mix["kind"]])
            li.setProperty("reason", f"{len(titles)} {kind}")
            query = {"info": "watch_mix", "key": mix["key"]} | scope
            query = urlencode(query, quote_via=quote)
            cards.append((f"plugin://{ADDON_ID}/?{query}", li, True))
        return cards or None

    @log.duration
    def watch_mix(self) -> list[DirectoryItem] | None:
        """
        One of the day's mixes as a list (key=, as watch_mixes' cards give it), each
        title's reason its `reason`; those watched since the draw are left out.
        """
        mixes = watch.kept(*self._watch_scope)["mixes"]
        mix = next((mix for mix in mixes if mix["key"] == self.params.get("key")), None)
        if not mix:
            return None
        set_plugincontent(content=f"{mix['kind']}s", category=mix["label"])
        return self._watch_items(mix["kind"], mix["picks"]) or None

    @property
    def _watch_scope(self) -> tuple[list[dict[str, Any]], int | None, str]:
        """What a tonight or mixes row draws from: its folders' rules, age and system."""
        return (
            self.filter_folders,
            to_int(self.params.get("max_age"), None),
            self.params.get("rating_system", ""),
        )

    def _watch_rows(
        self, kind: str, picks: list[list], properties: list[str], begun: bool = False
    ) -> list[dict[str, Any]]:
        """
        Kept picks' library rows, in the picks' order; one gone from the library or
        watched since has none.

        :param kind: movie or tvshow.
        :param picks: [id, title, reason] lists.
        :param properties: Fields to read, the kind's watch.PLAYED among them.
        :param begun: Keep a show with episodes watched.
        :return: Row dicts.
        """
        if not picks:
            return []
        order = {dbid: n for n, (dbid, *_) in enumerate(picks)}
        titles = title_filter(title for _, title, _ in picks)
        rows = fetch_raw(
            watch.METHODS[kind], kind, [titles], None, "watch", properties=properties
        )
        return sorted(
            (
                row
                for row in rows
                if row[f"{kind}id"] in order and (begun or not row[watch.PLAYED[kind]])
            ),
            key=lambda row: order[row[f"{kind}id"]],
        )

    def _watch_items(
        self, kind: str, picks: list[list], episodes: bool = False
    ) -> list[DirectoryItem]:
        """
        Kept picks still unwatched as items, in the picks' order, with their reasons.

        :param kind: movie or tvshow.
        :param picks: [id, title, reason] lists.
        :param episodes: A show gives its next episode, not itself.
        :return: (path, ListItem, is_folder) per pick.
        """
        next_up = episodes and kind == "tvshow"
        fields = trim_properties(kind, HEAVY_FIELDS)
        if not (rows := self._watch_rows(kind, picks, fields, begun=next_up)):
            return []
        owner = f"{kind}id"
        if next_up:
            kind, rows = "episode", self._next_up_cards(rows)
        reasons = {dbid: reason for dbid, _, reason in picks}
        items = build_items(rows, kind, tag_applier=apply_videoinfotag)
        for row, (_, li, _) in zip(rows, items):
            li.setProperty("reason", reasons[row[owner]])
        return items

    @log.duration
    def random_genre(self) -> list[DirectoryItem] | None:
        """
        Build a seed-stable randomised container from one genre of type=: the
        slot=-th, in seeded order, of the genres holding min_items= or more.
        Items carry the genre and seed as ListItem.Property(genre_pick/genre_seed).
        """
        video = self.dbtype in ("movie", "tvshow")
        if not (
            self._require("type") and (video or self.dbtype in ("album", "artist"))
        ):
            return
        least = to_int(self.params.get("min_items"), 10)
        slot = to_int(self.params.get("slot"), 0)
        method = f"VideoLibrary.Get{_VIDEO_METHODS[self.dbtype]}s" if video else ""
        if video:
            sizes = video_genre_sizes(
                method, self.dbtype, "random_genre", self.filter_folders
            )
        else:
            sizes = self._music_genre_sizes()
        genres = seeded_genres(sizes, least, self.randomise, self.dbtype)
        if not genres:
            return
        genre = genres[slot % len(genres)]
        rule = [{"field": "genre", "operator": "is", "value": genre}]
        items = (
            self._random_video(
                method=method,
                media_type=self.dbtype,
                content=f"{self.dbtype}s",
                category=genre,
                parent="random_genre",
                filters=rule + self.filter_folders,
            )
            if video
            else self._random_music(self.dbtype, rule, genre, "random_genre")
        )
        for _, li, _ in items or ():
            li.setProperties({"genre_pick": genre, "genre_seed": self.randomise})
        return items

    def _music_genre_sizes(self) -> Counter:
        """
        Library albums or artists (type=) per genre, kept with the genre ids for
        later loads: an hour, or until a library scan or clean ends.

        :return: Item count per genre name.
        """
        from resources.lib.shared.chips import GENRE_IDS, GENRE_IDS_TTL

        def count() -> Counter:
            rows = library_rows(
                self.dbtype, None, None, None, "random_genre", ["songgenres"]
            )
            listed = json_call("AudioLibrary.GetGenres", parent="random_genre")
            # The songgenres titles swap commas for hyphens; the rule needs the label.
            labels = {
                row["genreid"]: row["label"]
                for row in listed.get("result", {}).get("genres", [])
            }
            # Kodi left-joins genres: an artist's song with no genre comes back as id 0.
            return Counter(
                labels[genre["genreid"]]
                for row in rows
                for genre in row["songgenres"]
                if genre["genreid"] in labels
            )

        # An empty count is asked again, as the library may only have been busy.
        ttl = (GENRE_IDS_TTL, 0)
        return Counter(cached(f"{GENRE_IDS}:sizes:{self.dbtype}", count, ttl))

    def _random_music(
        self, media_type: str, filters: list[dict[str, Any]], category: str, parent: str
    ) -> list[DirectoryItem] | None:
        """Seed-stable random container of library albums, artists or songs."""
        set_plugincontent(content=f"{media_type}s", category=category)
        rows = random_rows(
            lambda filters, properties: library_rows(
                media_type,
                # An "and" needs at least one rule.
                {"and": filters} if filters else None,
                None,
                None,
                parent,
                properties,
            ),
            filters,
            (f"{media_type}id", _MUSIC_NAMES[media_type]),
            self.randomise,
            self.limit,
        )
        return [library_item(row, media_type) for row in rows] or None

    def _random_video(
        self,
        *,
        method: str,
        media_type: str,
        content: str,
        category: str,
        parent: str,
        filters: list[dict[str, Any]],
    ) -> list[DirectoryItem] | None:
        """
        Seed-stable random container in two queries: an id+label pool fetch,
        then one title-filtered details fetch for the seeded slice.
        """
        set_plugincontent(content=content, category=category)
        rows = random_rows(
            partial(fetch_raw, method, media_type, sort=None, parent=parent),
            filters,
            (f"{media_type}id", "title"),
            self.randomise,
            self.limit,
            properties=trim_properties(media_type, HEAVY_FIELDS),
        )
        return build_items(rows, media_type, tag_applier=apply_videoinfotag) or None

    @log.duration
    def search_best(self) -> list[DirectoryItem] | None:
        """
        Build a container of the films and shows that answer query= best: the title
        itself, then titles starting with it, then a later word, then any holding it.
        new_days= puts the films added in that many days first within each.

        :return: List of directory items for Kodi, or None if none match.
        """
        from resources.lib.shared.find import best

        picks = best(
            self.search_query,
            SEARCH_LIMIT if self.limit is None else self.limit,
            to_int(self.params.get("new_days")),
        )
        if not picks:
            return
        set_plugincontent(content="videos")
        built = {}
        for media_type in ("movie", "tvshow"):
            wanted = {p.dbid for p in picks if p.media_type == media_type}
            if not wanted:
                continue
            rows = fetch_raw(
                f"VideoLibrary.Get{_VIDEO_METHODS[media_type]}s",
                media_type,
                [title_filter(p.title for p in picks if p.media_type == media_type)],
                sort=None,
                parent="search_best",
                properties=trim_properties(media_type, HEAVY_FIELDS),
            )
            rows = [row for row in rows if row[f"{media_type}id"] in wanted]
            items = build_items(rows, media_type, tag_applier=apply_videoinfotag)
            built |= {
                (media_type, row[f"{media_type}id"]): item
                for row, item in zip(rows, items)
            }
        return [built[key] for p in picks if (key := (p.media_type, p.dbid)) in built]

    @log.duration
    def shuffled(self) -> list[DirectoryItem] | None:
        """
        Any folder's items, as plain folders in one order per randomise= seed, for a
        row of tabs. path= comes last: all after it is the folder's, options included.
        """
        path = self.query.partition("path=")[2]
        if not path:
            return
        listed = json_call(
            "Files.GetDirectory",
            ["genre"],
            params={"directory": path},
            parent="shuffled",
        )
        items = []
        for item in listed.get("result", {}).get("files", []):
            li = ListItem(item["label"], offscreen=True)
            url = item["file"]
            if item.get("type") == "tvshow" and "id" in item:
                # Kodi gives a show's folder on disk as its file.
                url = f"{_TITLES}{item['id']}/"
                li.getVideoInfoTag().setGenres(item["genre"])
            elif path.startswith(("musicdb://", "library://music/")):
                # With no thumb, Kodi opens the music database again for each item.
                li.setArt({"thumb": "DefaultFolder.png"})
            items.append((url, li, True))
        return seeded_sort(items, self.randomise, key=itemgetter(0))

    @log.duration
    def speed_dial(self) -> list[DirectoryItem] | None:
        """
        Pinned music entries in pin order, then the sources played most recently.
        Skins add &v=$INFO[Window(home).Property(speed_dial_version)] to refetch.

        :return: List of directory items for Kodi, or None if empty.
        """
        from concurrent.futures import ThreadPoolExecutor

        set_plugincontent(category=ADDON.getLocalizedString(32826))
        with ThreadPoolExecutor(max_workers=8) as pool:
            items = pool.map(lambda pair: dial_item(*pair), SpeedDial().items())
        return [item for item in items if item][: self.limit] or None

    @log.duration
    def broadcasts(self) -> list[DirectoryItem] | None:
        """
        Build a container of PVR channel ``channelid``'s programmes from the one on
        air, for the live channel list's guide: Kodi's own lists the playing one's.

        :return: List of directory items for Kodi, or None if none.
        """
        if not self._require("channelid"):
            return
        if (channelid := to_int(self.params["channelid"], None)) is None:
            return
        params = {"channelid": channelid}
        broadcasts = (
            json_call(
                "PVR.GetBroadcasts",
                properties=BROADCAST_FIELDS,
                params=params,
                parent="broadcasts",
            )
            .get("result", {})
            .get("broadcasts")
        )
        if not broadcasts:
            return
        logo = (
            json_call(
                "PVR.GetChannelDetails",
                # Not thumbnail: on Kodi 22 that's the picture of what's on now.
                properties=["icon"],
                params=params,
                parent="broadcasts",
            )
            .get("result", {})
            .get("channeldetails", {})
            .get("icon", "")
        )
        items = broadcast_items(
            broadcasts, params["channelid"], logo, datetime.now(timezone.utc)
        )
        return set_items(items[: self.limit]) or None
