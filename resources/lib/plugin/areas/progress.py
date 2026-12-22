# author: realcopacetic

"""
TV progress: info=progressbar's bar, next episode, rewatch and airing rows
for a show, season or episode. Mixed into PluginHandlers.
"""

from __future__ import annotations

import json
import math
import re
from datetime import date, datetime, timedelta
from operator import itemgetter

from xbmc import getLocalizedString

from resources.lib.library.library import DirectoryItem, fetch_raw
from resources.lib.library.setter import apply_videoinfotag, set_items
from resources.lib.shared.geometry import PlacementOpts
from resources.lib.shared.progress import (
    ProgressBarManager,
    Rewatch,
    ShowItem,
    hours_minutes,
    region_date,
    rewatch_pass,
    rewatch_stops,
)
from resources.lib.shared import logger as log
from resources.lib.shared.utilities import (
    ADDON,
    clipped,
    get_infolabels,
    library_details,
    parse_bool,
    plugin_path,
    to_int,
    window_property,
)

_SHOW_STATUS = {"Canceled": "ended", "Ended": "ended", "Returning Series": "returning"}
# After the day where a short month name ends in the word "month".
_DAY_UNITS = {"月": "日", "월": "일"}
# The progress item's properties read from TMDb (_show_context), and its wait.
_TMDB_KEYS = frozenset(
    (
        "new_episode",
        "new_episode_aired",
        "new_episode_today",
        "next_air",
        "next_air_episode",
        "next_air_today",
        "show_status",
        "tmdb_pending",
    )
)


class ProgressHandlers:
    """
    info=progressbar and the show context it reads.
    """

    @log.duration
    def progressbar(self) -> list[DirectoryItem] | None:
        """
        Compute resume/unwatched values and expose a helper item for the list.
        If focus changes before or after the bar moves, return the bare item.

        :return: List of directory items for Kodi, or None if aborted/failed.
        """
        if self.dialog and not self._info_on_top():
            return
        guard = self._guard()
        if not guard.alive():
            return

        if not self._require("target_id"):
            return

        target_id = to_int(self.params.get("target_id"), None)
        pb = ProgressBarManager(
            target=self.target_item,
            base_id=target_id,
            window_id=self.window_id,
            album_days=to_int(self.params.get("album_days"), 14),
        )
        span = to_int(self.params.get("resolution_span"))
        resume, unwatched = pb.calculate(span)
        # With rewatches on, episodes are read first: a rewatch pass is the bar's value.
        show = self._show_item(pb.infolabels)
        episodes, played = self._read_ahead(show) if show else (None, None)
        if rewatch := played and self._rewatch(played, show.show_id):
            resume, unwatched = rewatch.percent, str(rewatch.left)
        # In seconds, so the item's EndTimeResume works.
        secs = pb.runtime(resume)
        position = secs * resume / 100
        plays = (
            to_int(pb.infolabels["PlayCount"])
            if pb.infolabels["DBType"] in ("movie", "episode")
            else 0
        )
        item = {
            "file": plugin_path("progress"),
            "Duration": secs,
            "resume": (
                {"position": position, "total": secs}
                if secs
                else {"position": resume, "total": 100}
            ),
            "properties": {
                "unwatchedepisodes": str(unwatched),
                "plays": str(plays) if plays > 1 else "",
            },
        }
        # A picture's labels ride its bar, so a label never leads the fill.
        if span:
            item["properties"] |= {
                "picture_resolution": pb.picture["PictureResolution"],
                "picture_size": pb.picture["Size"],
            }
            edges = re.findall(r"\d+", pb.picture["PictureResolution"]) or ["", ""]
            if parse_bool(self.params.get("picture_edges")):
                item["properties"] |= dict(
                    zip(("picture_width", "picture_height"), edges)
                )
            aspect = parse_bool(self.params.get("picture_aspect"))
            thumb = parse_bool(self.params.get("picture_thumb"))
            path = pb.picture_path() if aspect or thumb else ""
            # EXIF orientations 5-8 are quarter turns, which swap the picture's edges.
            if aspect:
                width, height = map(to_int, edges)
                if pb.picture["PictureOrientation"].startswith(("Left", "Right")):
                    width, height = height, width
                if width and height:
                    item["properties"]["picture_aspect"] = str(
                        round(1000 * width / height)
                    )
                item["properties"]["picture_path"] = path
                item["properties"]["picture_folder"] = path and pb.picture["Path"]
            # Only once the file is confirmed: thumb and labels are one picture's.
            if thumb and path:
                item["art"] = {"thumb": pb.picture["Art(thumb)"]}
            if room := to_int(self.params.get("picture_name_chars")):
                room -= sum(map(len, edges)) + len(pb.picture["Size"])
                item["properties"]["picture_name"] = clipped(
                    pb.picture["FileName"], room
                )

        if not guard.alive():
            return set_items([item], tag_applier=apply_videoinfotag)

        # Stop rewatch shows for this item alone, so each bar serve sets or clears it.
        window_property("rewatch", value=show.dbid if rewatch else "")
        window_property("rewatch_show", value=show.show_id if rewatch else "")
        pb.update(
            percent=resume,
            opts=PlacementOpts.from_params(self.params),
            progress_id=to_int(self.params.get("progress_id"), pb.progress_id),
            btn_id=to_int(self.params.get("btn_id"), pb.btn_id),
            img_id=to_int(self.params.get("img_id"), pb.img_id),
            img_h=to_int(self.params.get("img_h"), None),
            centre_id=to_int(self.params.get("centre_id"), None),
        )
        # The bar shows only when the item returns, so it adds at most one library call.
        if guard.alive():
            item["properties"] |= {
                "time_left": (
                    hours_minutes(math.ceil((secs - position) / 60)) if secs else ""
                ),
                **(self._show_context(show, episodes, played, rewatch) if show else {}),
                **self._unwatched_new(pb, resume),
            }
            # Read by the service's song re-serve and the context menu's Mark, Resume.
            if pb.infolabels["DBType"] == "album":
                state, dbid = pb.album.state, pb.infolabels["DBID"]
                item["properties"] |= {"album": "true", **pb.album.resume}
                window_property("album_played", value=dbid if state == "played" else "")
                window_property(
                    "album_unplayed", value=dbid if state == "unplayed" else ""
                )
                window_property("album_resume", value=dbid if pb.album.position else "")
            # Last: it compares the row the item now carries.
            item["properties"]["row_flip"] = self._row_flip(pb, item["properties"])

        return set_items([item], tag_applier=apply_videoinfotag)

    @staticmethod
    def _row_flip(pb: ProgressBarManager, props: dict[str, str]) -> str:
        """
        row_flip, turned when this window's last bar was the same library item with
        other properties: a re-serve that changes its row in place (a song heard), which
        the skin can dip over. An item with no DBID, or TMDb's answer, never turns it.

        :param pb: The serve's bar, for its window and the focused item's labels.
        :param props: The progress item's properties.
        :return: The window's flip after this serve: "true" or empty.
        """
        window, labels = pb.window, pb.infolabels
        last, flip = map(window.getProperty, ("progress_row", "progress_flip"))
        if not labels["DBID"]:
            window.setProperty("progress_row", "")
            return flip
        item = f"{labels['DBType']}{labels['DBID']}"
        row = f"{item} {json.dumps(props, sort_keys=True)}"
        last_item, _, last_props = last.partition(" ")
        same = last_item == item
        was = json.loads(last_props) if same else {}
        plain = lambda p: {k: v for k, v in p.items() if k not in _TMDB_KEYS}
        # A row that reads TMDb waits out tmdb_pending, so its end alone changes none
        # in view; a library change that comes with it still turns.
        answered = (
            "tmdb_pending" in was
            and "tmdb_pending" not in props
            and plain(was) == plain(props)
        )
        if last != row and same and not answered:
            flip = "" if flip else "true"
            window.setProperty("progress_flip", flip)
        window.setProperty("progress_row", row)
        return flip

    def _show_item(self, labels: dict[str, str]) -> ShowItem | None:
        """
        The focused show or season, its ids and episode counts read from its labels.

        :param labels: The focused item's infolabels, as ProgressBarManager read them.
        :return: The item; None for other types.
        """
        if (dbtype := labels["DBType"]) not in ("tvshow", "season"):
            return None
        labels = labels | get_infolabels(
            self.target_item,
            [
                "LastPlayed",
                "Property(InProgressEpisodes)",
                "Property(WatchedEpisodes)",
                "Property(tvshowid)",
                "Season",
                "TvShowDBID",
            ],
        )
        # With no library id, tvshowid 0 would ask for every show.
        if dbtype == "tvshow":
            show_id = to_int(labels["DBID"])
        else:
            show_id = to_int(
                labels["TvShowDBID"]
                or (labels["DBID"] and labels["Property(tvshowid)"])
            )
        watched = to_int(labels["Property(WatchedEpisodes)"])
        return ShowItem(
            dbtype=dbtype,
            dbid=to_int(labels["DBID"]),
            show_id=show_id,
            # A show's Season label is its season count; "* All seasons" has none.
            season=to_int(labels["Season"], None) if dbtype == "season" else None,
            watched=watched,
            started=bool(watched or to_int(labels["Property(InProgressEpisodes)"])),
            left=to_int(labels["Property(UnwatchedEpisodes)"]),
            last_played=labels["LastPlayed"],
        )

    def _read_ahead(
        self, show: ShowItem
    ) -> tuple[list[dict] | None, list[dict] | None]:
        """
        With rewatch_days, a show's or season's episodes read before the bar moves: its
        unwatched ones while any are left, and its regular ones (_played) once each
        is watched, unwatched specials or not, but a show not played within it.

        :param show: The focused show or season.
        :return: Its unwatched episodes and its played ones; None for each not read.
        """
        if not (self._rewatch_days and show.show_id) or show.season == 0:
            return None, None
        unwatched = self._unwatched(show) if show.left else None
        if not show.watched or any(ep["season"] for ep in unwatched or ()):
            return unwatched, None
        last = region_date(show.last_played) if show.last_played else ""
        if "" < last < self._since("firstaired", self._rewatch_days):
            return unwatched, None
        return unwatched, self._played(show)

    def _unwatched(self, show: ShowItem) -> list[dict]:
        """
        A show's or season's unwatched episodes, specials too: one GetEpisodes call.

        :param show: The focused show or season.
        :return: Its unwatched episodes, unordered.
        """
        return fetch_raw(
            "VideoLibrary.GetEpisodes",
            "episode",
            [self.filter_unwatched],
            sort=None,
            parent="progressbar",
            params=show.scope,
            properties=["dateadded", "episode", "firstaired", "runtime", "season"],
        )

    def _played(self, show: ShowItem) -> list[dict]:
        """
        A watched show's or season's episodes outside the specials, in order, with
        when each was last played and any resume point: one GetEpisodes call.

        :param show: The focused show or season.
        :return: Its regular episodes.
        """
        episodes = fetch_raw(
            "VideoLibrary.GetEpisodes",
            "episode",
            [self.filter_no_specials],
            sort=None,
            parent="progressbar",
            params=show.scope,
            properties=["episode", "lastplayed", "resume", "runtime", "season"],
        )
        return sorted(episodes, key=itemgetter("season", "episode"))

    @property
    def _rewatch_days(self) -> int:
        """rewatch_days: rewatches are on (opt-in) while a pass is played within it."""
        return to_int(self.params.get("rewatch_days"))

    def _rewatch(self, played: list[dict], show_id: int) -> Rewatch | None:
        """
        A watched show's or season's rewatch (rewatch_pass), unless its latest play is
        older than rewatch_days or before its show's Stop rewatch on this device (17B):
        its share, episodes left and next.

        :param played: Its regular episodes (_played).
        :param show_id: Its show's library id, for the Stop rewatch mark.
        :return: The pass; None for no rewatch.
        """
        if not (run := rewatch_pass(played)):
            return None
        latest = max(ep["lastplayed"] for ep in played)
        stopped = rewatch_stops().get(str(show_id), "")
        if latest < self._since("lastplayed", self._rewatch_days) or latest <= stopped:
            return None
        return Rewatch(run * 100 / len(played), len(played) - run, played[run])

    def _show_context(
        self,
        show: ShowItem,
        unwatched: list[dict] | None,
        played: list[dict] | None,
        rewatch: Rewatch | None,
    ) -> dict[str, str]:
        """
        A show's or season's next airing (_next_air); a rewatch's next; unfinished,
        its next (_next), new_kind and new; a fully watched show's _show_news. A
        property that doesn't apply is left out: it reads empty.

        :param show: The focused show or season.
        :param unwatched: Its unwatched episodes if read ahead (_read_ahead); else None.
        :param played: Its regular episodes if read ahead; else None.
        :param rewatch: Its rewatch's pass; None for none.
        :return: Properties for the progress item.
        """
        props, followed = self._show_tmdb(show.dbtype == "season")
        context = self._next_air(props, show.season)
        if followed:
            context["tmdb_pending"] = "true"
        if show.dbtype == "tvshow" and show.done:
            context |= self._show_news(props, show.show_id, played)
        if rewatch:
            return context | self._next([rewatch.following]) | {"rewatch": "true"}
        if not (show.show_id and show.left):
            return context
        if unwatched is None:
            unwatched = self._unwatched(show)
        kind = self._new_kind(show.dbtype == "tvshow", show.started, unwatched)
        new = {"new": "true", "new_kind": kind} if kind else {}
        return context | self._next(unwatched) | new

    @staticmethod
    def _next(episodes: list[dict]) -> dict[str, str]:
        """
        The next of a show's or season's episodes as next_up's sort orders them:
        regular ones, by season then episode, first; specials alone, their first (8A).

        :param episodes: Its unwatched episodes, or a rewatch's next alone.
        :return: next_episode or next_special, and next_runtime; none for no episode.
        """
        regular = [ep for ep in episodes if ep["season"]]
        first = min(
            regular or episodes, key=itemgetter("season", "episode"), default=None
        )
        if not first:
            return {}
        return {
            "next_episode": (
                "{season}x{episode:02d}".format_map(first) if regular else ""
            ),
            "next_special": "" if regular else "true",
            # Seconds from JSON-RPC (0 if unknown), rounded as a runtime, not time left.
            "next_runtime": (
                hours_minutes((first["runtime"] + 30) // 60) if first["runtime"] else ""
            ),
        }

    def _new_kind(self, show: bool, started: bool, unwatched: list[dict]) -> str:
        """
        Decision 7's pill: a show added within new_days and not started; else, of its
        unwatched episodes aired within new_days, a new season's first (shows only),
        or how many (specials too). A season counts its own and is never "show".

        :param show: A show, not a season.
        :param started: Any of its episodes watched or part-watched.
        :param unwatched: Its unwatched episodes: all of them, for a show not started.
        :return: "show", "season", "episode", "episodes" or "".
        """
        if show and not started:
            added = min((ep["dateadded"] for ep in unwatched), default="")
            if added >= self._since("dateadded", self._new_days):
                return "show"
        # By air date: a back catalogue or a binge isn't new, a pre-release file is.
        since = self._since("firstaired", self._new_days)
        aired = [ep for ep in unwatched if ep["firstaired"] >= since]
        if show and any(ep["season"] > 1 and ep["episode"] == 1 for ep in aired):
            return "season"
        return ("", "episode", "episodes")[min(len(aired), 2)]

    def _unwatched_new(self, pb: ProgressBarManager, resume: float) -> dict[str, str]:
        """
        A film's, episode's or album's new: unwatched or never played, and a film or
        album added or an episode aired within new_days (one Get…Details call:
        ListItem.DateAdded and ListItem.Premiered are regional dates).

        :param pb: The focused item's ProgressBarManager.
        :param resume: Progress from ProgressBarManager.calculate: 0 for unwatched.
        :return: The new property; none for other types, or a started or watched item.
        """
        if (
            (dbtype := pb.infolabels["DBType"]) not in ("movie", "episode", "album")
            or resume
            or not (dbid := to_int(pb.infolabels["DBID"]))
        ):
            return {}
        # Episodes go by air date, so a late-added show or a binge isn't new.
        field = "firstaired" if dbtype == "episode" else "dateadded"
        if dbtype == "album" and pb.album.state != "unplayed":
            return {}
        item = library_details(dbtype, dbid, [field], "progressbar")
        new = item and item[field] >= self._since(field, self._new_days)
        return {"new": "true" if new else ""}

    @property
    def _new_days(self) -> int:
        """new_days: how long an item stays new (default 30)."""
        return to_int(self.params.get("new_days"), 30)

    @staticmethod
    def _since(field: str, days: int) -> str:
        """
        A cutoff days before now, as JSON-RPC writes the field, so string order is
        time order: the earliest still new, or a rewatch's latest play still counting.

        :param field: "firstaired" (a date), or "dateadded" / "lastplayed" (a time).
        :param days: How many days back.
        :return: The cutoff in the field's format, local time.
        """
        fmt = "%Y-%m-%d" if field == "firstaired" else "%Y-%m-%d %H:%M:%S"
        return f"{datetime.now() - timedelta(days=days):{fmt}}"

    def _show_tmdb(self, season: bool) -> tuple[dict[str, str], bool]:
        """
        The focused show's (or season's show's) TMDb properties from the cache only,
        never fetched here; served with follow_tmdb, a fetch the metadata serve asked
        aside is followed: the bar is served again once it ends (12A).

        :param season: The item is a season: its show's entry.
        :return: The tmdb_* properties (empty when not cached), and whether followed.
        """
        follow = self.again if parse_bool(self.params.get("follow_tmdb")) else None
        tmdb, followed = self._get_tmdb_item(
            append_artwork=False, cache_only=True, show=season, follow=follow
        )
        return (tmdb["properties"] if tmdb else {}), followed

    def _next_air(self, props: dict[str, str], season: int | None) -> dict[str, str]:
        """
        A show's next airing from its TMDb properties: the date in date_format
        (_air_day), the episode and whether it airs today; a season's when in it.

        :param props: The show's TMDb properties (_show_tmdb).
        :param season: A season's number; None for a show or "* All seasons".
        :return: next_air, next_air_episode and next_air_today; none if past or unknown.
        """
        iso, today = props.get("tmdb_next_air_date"), date.today()
        if not iso or (day := date.fromisoformat(iso)) < today:
            return {}
        # An entry cached before the numbers were kept (7-day TTL) has the date alone.
        airs_in = to_int(props.get("tmdb_next_air_season"), None)
        if season is not None and airs_in != season:
            return {}
        episode = props.get("tmdb_next_air_episode")
        return {
            "next_air": self._air_day(day),
            "next_air_episode": f"{airs_in}x{int(episode):02d}" if episode else "",
            "next_air_today": "true" if day == today else "",
        }

    def _show_news(
        self, props: dict[str, str], show_id: int, played: list[dict] | None
    ) -> dict[str, str]:
        """
        A fully watched show's news from its TMDb properties: its last aired episode
        if new and not in the library, with its air date (as _air_day), and whether
        the show ended.

        :param props: The show's TMDb properties (_show_tmdb).
        :param show_id: Library id of the show; 0 for a plugin's item.
        :param played: Its regular episodes if read ahead (_played); None: asked here.
        :return: show_status, and new_episode with its _aired and _today.
        """
        news = {"show_status": _SHOW_STATUS.get(props.get("tmdb_status"), "")}
        season = to_int(props.get("tmdb_last_air_season"))
        aired = props.get("tmdb_last_air_date", "")
        since = self._since("firstaired", self._new_days)
        if not (show_id and season > 0 and aired >= since):
            return news
        episode = int(props["tmdb_last_air_episode"])
        newest = played[-1:] if played is not None else self._newest(show_id)
        have = next((itemgetter("season", "episode")(ep) for ep in newest), (0, 0))
        if (season, episode) <= have:
            return news
        day = date.fromisoformat(aired)
        return news | {
            "new_episode": f"{season}x{episode:02d}",
            "new_episode_aired": self._air_day(day),
            "new_episode_today": "true" if day == date.today() else "",
        }

    def _newest(self, show_id: int) -> list[dict]:
        """
        A show's newest episode outside the specials: one GetEpisodes call.

        :param show_id: The show's library id.
        :return: It alone; none for a show with no regular episode.
        """
        # Sorting by "episode" orders by season, then episode.
        return fetch_raw(
            "VideoLibrary.GetEpisodes",
            "episode",
            [self.filter_no_specials],
            sort={"method": "episode", "order": "descending"},
            parent="progressbar",
            params={"tvshowid": show_id},
            limit=1,
            properties=["episode", "season"],
        )

    def _air_day(self, day: date) -> str:
        """
        An air date in date_format (strftime, default "%-d %b"): its %b Kodi's own
        short month (51-62), or with short_months=3 string 32618's where its language
        gives one; its %-d the day with no zero pad, as Windows' strftime has no %-d.

        :param day: The date.
        :return: E.g. "4 Nov".
        """
        three = self.params.get("short_months") == "3"
        # Only a language whose Kodi short months run longer gives twelve here.
        if three and len(months := ADDON.getLocalizedString(32618).split()) == 12:
            month = months[day.month - 1]
        else:
            month = getLocalizedString(50 + day.month)
        # By default Chinese, Japanese and Korean put the month first: 11月28日.
        if "date_format" not in self.params and (unit := _DAY_UNITS.get(month[-1:])):
            return f"{month}{day.day}{unit}"
        fmt = self.params.get("date_format", "%-d %b").replace("%-d", str(day.day))
        # Joined outside strftime: on Windows it encodes the format in the locale codec.
        return month.join(day.strftime(part) for part in fmt.split("%b"))
