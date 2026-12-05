# author: realcopacetic

"""
Widget lists: in progress, next up, seasons, random and rediscover rails,
daily mixes, speed dial and PVR broadcasts. Mixed into PluginHandlers.
"""

from __future__ import annotations

import re
from collections import Counter
from datetime import datetime, timezone
from functools import cache, cached_property, partial
from itertools import islice
from typing import Any

from xbmc import getLocalizedString
from xbmcplugin import SORT_METHOD_LASTPLAYED

from resources.lib.apis.cache import cache_only
from resources.lib.library.json_map import HEAVY_FIELDS, trim_properties
from resources.lib.library.library import (
    DirectoryItem,
    build_items,
    enrich_with_tvshow,
    fetch_and_add,
    fetch_raw,
    random_rows,
    seeded_sort,
    title_filter,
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
from resources.lib.shared.mix import genre_ids, kept_mix, leading_cards, played_songs
from resources.lib.shared.speed_dial import SpeedDial
from resources.lib.shared.utilities import (
    ADDON,
    condition,
    infolabel,
    json_call,
    set_plugincontent,
    to_int,
)
from resources.lib.plugin.areas.base import _VIDEO_METHODS, _MUSIC_NAMES

_TITLES = "videodb://tvshows/titles/"
_TITLES_PATH = re.compile(rf"{_TITLES}(\d+)/(?:(-?\d+)/)?")


class WidgetHandlers:
    """
    The home screen's and library's widget rails.
    """

    @cached_property
    def randomise(self) -> str:
        """
        The order seed: randomise= (empty for a fresh order), else Copacetic's live
        one, so a path saved without it follows the rails' seed.
        """
        seed = self.params.get("randomise")
        return infolabel("Window(home).Property(random_seed)") if seed is None else seed

    @log.duration
    def in_progress(self) -> list[DirectoryItem] | None:
        """
        Build a container of in-progress movies and episodes.

        :return: List of directory items for Kodi, or None if none.
        """
        from concurrent.futures import ThreadPoolExecutor

        set_plugincontent(
            content="videos",
            category=ADDON.getLocalizedString(32601),
            sort_method=SORT_METHOD_LASTPLAYED,
        )
        filters = [self.filter_inprogress]
        jobs = []
        if self.dbtype != "tvshow":
            jobs.append(
                lambda: fetch_and_add(
                    method="VideoLibrary.GetMovies",
                    media_type="movie",
                    filters=filters,
                    sort=self.sort_lastplayed,
                    limit=self.limit,
                    parent="in_progress",
                    tag_applier=apply_videoinfotag,
                    properties=trim_properties("movie", HEAVY_FIELDS),
                )
            )

        if self.dbtype != "movie":
            jobs.append(
                lambda: fetch_and_add(
                    method="VideoLibrary.GetEpisodes",
                    media_type="episode",
                    filters=filters,
                    sort=self.sort_lastplayed,
                    limit=self.limit,
                    parent="in_progress",
                    tag_applier=apply_videoinfotag,
                    postprocess=lambda eps: enrich_with_tvshow(
                        eps, parent="in_progress"
                    ),
                    properties=trim_properties("episode", HEAVY_FIELDS),
                )
            )

        with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
            futures = [pool.submit(job) for job in jobs]
            results = [item for f in futures for item in f.result()]

        return results or None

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
        # Without "end" Kodi returns every show, and a start
        # past the end returns them all again.
        page = self.limit
        rounds = [{"start": 0, "end": page}, {"start": page}] if page else [None]
        ordered_episodes, seen = [], set()
        for limits in rounds:
            fetched = fetch_raw(
                "VideoLibrary.GetTVShows",
                "tvshow",
                [self.filter_inprogress],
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
        Lowest unwatched non-special episode per show, in the shows' order.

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
            properties=trim_properties("episode", HEAVY_FIELDS | {"art"}),
        )

        # The bulk result is sorted by episode, so the first hit per show wins.
        first_per_show = {}
        for ep in bulk_episodes:
            sid = ep.get("tvshowid")
            if sid in pending_ids and sid not in first_per_show:
                first_per_show[sid] = ep

        cards = []
        for s in shows:
            ep = first_per_show.get(s["tvshowid"])
            if ep is None:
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
        # Specials sort last; All is added below as Kodi does.
        seasons = [
            (row["season"], row["label"])
            for row in sorted(rows, key=lambda r: (r["season"] == 0, r["season"]))
        ]
        # Kodi's own All item rule; its count also takes linked
        # movies, which GetSeasons leaves out.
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
            filters=[played] if days else [],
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
            filters=[],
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
                (key, kept_mix(key, seeds, owned))
                for key, seeds in leading_cards(played_songs())
            )
            # A card whose genres a clean removed has nothing to
            # open, so the next one takes its place.
            live = ((key, mix) for key, mix in drawn if ids.keys() & mix["genres"])
            mixes = [*islice(live, self.limit)]
        return mix_cards(mixes, ids) if mixes else None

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
        # One read sizes every genre, from the same tables Kodi's genre rule reads.
        if video:
            rows = fetch_raw(
                method, self.dbtype, [], None, "random_genre", properties=["genre"]
            )
            sizes = Counter(genre for row in rows for genre in row["genre"])
        else:
            rows = library_rows(
                self.dbtype, None, None, None, "random_genre", ["songgenres"]
            )
            listed = json_call("AudioLibrary.GetGenres", parent="random_genre")
            # The songgenres titles swap commas for hyphens,
            # but the rule needs the label.
            labels = {
                row["genreid"]: row["label"]
                for row in listed.get("result", {}).get("genres", [])
            }
            # Kodi left-joins genres, so an artist's song with
            # no genre comes back as id 0.
            sizes = Counter(
                labels[genre["genreid"]]
                for row in rows
                for genre in row["songgenres"]
                if genre["genreid"] in labels
            )
        genres = seeded_sort(
            (genre for genre, size in sizes.items() if size >= least),
            self.randomise,
            self.dbtype,
        )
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
                filters=rule,
            )
            if video
            else self._random_music(self.dbtype, rule, genre, "random_genre")
        )
        for _, li, _ in items or ():
            li.setProperties({"genre_pick": genre, "genre_seed": self.randomise})
        return items

    def _random_music(
        self, media_type: str, filters: list[dict[str, Any]], category: str, parent: str
    ) -> list[DirectoryItem] | None:
        """Seed-stable random container of library albums, artists or songs."""
        set_plugincontent(content=f"{media_type}s", category=category)
        rows = random_rows(
            lambda filters, properties: library_rows(
                media_type,
                {"and": filters} if filters else None,  # "and" needs at least one rule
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
                properties=["thumbnail"],
                params=params,
                parent="broadcasts",
            )
            .get("result", {})
            .get("channeldetails", {})
            .get("thumbnail", "")
        )
        items = broadcast_items(
            broadcasts, params["channelid"], logo, datetime.now(timezone.utc)
        )
        return set_items(items[: self.limit]) or None
