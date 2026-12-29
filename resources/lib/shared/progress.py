# author: realcopacetic

"""
The progress bar: an item's progress and its controls placed (ProgressBarManager),
an album's part heard and where it resumes, a show's rewatch pass and this device's
Stop rewatch marks, and durations as the bar's labels show them. Called by
plugin/areas (progress, labels), library/pvr.py and script/actions.py.
"""

from __future__ import annotations

import json
import re
import time
from datetime import datetime, timedelta
from functools import cached_property
from operator import itemgetter
from pathlib import Path
from typing import NamedTuple

from xbmc import getRegion
from xbmcgui import Control, Window

from resources.lib.shared.geometry import (
    PlacementOpts,
    align_y,
    compute_rect,
)
from resources.lib.shared import logger as log
from resources.lib.shared.json import read_json, write_json
from resources.lib.shared.placement import move, resize
from resources.lib.shared.utilities import (
    ADDON,
    ADDONDATA,
    clamp,
    get_infolabels,
    infolabel,
    json_call,
    library_details,
    replace_file,
    to_int,
)


def hours_minutes(minutes: int) -> str:
    """
    A duration as the progress bar's labels show it, in the language's units.

    :param minutes: The duration in whole minutes.
    :return: "1h 23m", "1h" or "48m" in English.
    """
    h, m = ADDON.getLocalizedString(32615), ADDON.getLocalizedString(32616)
    hours, mins = divmod(minutes, 60)
    if not hours:
        return f"{mins}{m}"
    return f"{hours}{h} {mins}{m}" if mins else f"{hours}{h}"


# When each song was last started from its album, on this device: Kodi's own last
# played can't tell an album's play from a mix's.
ALBUM_STARTS = Path(ADDONDATA, "album_starts.json")
ALBUM_STARTS_DAYS = 90


def _days_ago(days: int) -> str:
    """
    A time days before now, as JSON-RPC writes lastplayed, so string order is time's.

    :param days: How many days back; 0 for now.
    :return: "YYYY-MM-DD HH:MM:SS".
    """
    return f"{datetime.now() - timedelta(days=days):%Y-%m-%d %H:%M:%S}"


def album_song_started(songid: int) -> None:
    """
    Note a song started from its album, for album_progress; drops notes over
    ALBUM_STARTS_DAYS old.

    :param songid: The song's library id.
    """
    since = _days_ago(ALBUM_STARTS_DAYS)
    starts = {k: v for k, v in read_json(ALBUM_STARTS, {}).items() if v >= since}
    write_json(ALBUM_STARTS, starts | {str(songid): _days_ago(0)}, indent=None)


def album_song_elsewhere(songid: int) -> None:
    """
    Drop the note of a song now starting in a mix or a playlist if it was skipped on
    its album, or this play would count as the album's.

    :param songid: The song's library id.
    """
    starts = read_json(ALBUM_STARTS, {})
    if not (started := starts.pop(str(songid), "")):
        return
    fields = ["lastplayed", "playcount"]
    song = library_details("song", songid, fields, "album_song_elsewhere")
    if song and not (song["playcount"] and song["lastplayed"] >= started):
        write_json(ALBUM_STARTS, starts, indent=None)


class AlbumProgress(NamedTuple):
    """
    An album's seconds heard lately, its length, its state, its resume point and that
    track's index in its songs (0 for none), which are in disc and track order.
    """

    heard: int
    total: int
    state: str
    resume: dict[str, str]
    position: int
    songs: list[dict]


def album_resume(order: list[dict], heard: list[dict]) -> tuple[int, dict[str, str]]:
    """
    Where to pick a part-heard album up: the track after the one heard last, or after
    the album's last track the first not heard. None for a track numbered 0 (untagged).

    :param order: The album's songs from AudioLibrary.GetSongs, by disc and track.
    :param heard: The songs heard lately, some but not all, as album counts them.
    :return: Its index, album_next_track and album_next_title (+ album_next_disc).
    """
    after = order.index(max(heard, key=itemgetter("started"))) + 1
    if after == len(order):
        after = next(i for i, s in enumerate(order) if s not in heard)
    if not (song := order[after])["track"]:
        return 0, {}
    resume = {"album_next_track": str(song["track"]), "album_next_title": song["title"]}
    # Disc 0 is untagged, so it counts as the same disc.
    if len({s["disc"] for s in order} - {0}) > 1:
        resume["album_next_disc"] = str(song["disc"])
    return after, resume


def album_progress(album_id: int, days: int, *fields: str) -> AlbumProgress:
    """
    An album's seconds heard from the album itself (album_song_started) in the last
    days, its length, "played" or "unplayed" (every song or none ever played) unless
    part-heard, its resume point.

    :param album_id: The album's library id.
    :param days: How far back a song's last play counts.
    :param fields: More song properties for its songs, e.g. file to play them.
    :return: The album's progress; heard 0 unless some but not all is recent.
    """
    response = json_call(
        method="AudioLibrary.GetSongs",
        params={
            "filter": {"albumid": album_id},
            "properties": [
                "disc",
                "duration",
                "lastplayed",
                "playcount",
                "title",
                "track",
                *fields,
            ],
        },
        parent="album_progress",
    )
    if not (songs := response.get("result", {}).get("songs")):
        # An error answer has no state, so both menu items show.
        return AlbumProgress(0, 0, "", {}, 0, [])
    since, starts = _days_ago(days), read_json(ALBUM_STARTS, {})
    for song in songs:
        song["started"] = starts.get(str(song["songid"]), "")
    songs.sort(key=itemgetter("disc", "track"))
    # An unplayed song keeps its last played (CMusicDatabase::UpdateSong), so the
    # play count gates it; JSON-RPC's date strings sort as times.
    played = [s for s in songs if s["playcount"]]
    recent = [s for s in played if s["lastplayed"] >= s["started"] >= since]
    heard = sum(s["duration"] for s in recent)
    total = sum(s["duration"] for s in songs)
    # Every song played lately, however it was, is heard through (Mark as played).
    through = all(s["playcount"] and s["lastplayed"] >= since for s in songs)
    if 0 < heard < total and not through:
        position, resume = album_resume(songs, recent)
        return AlbumProgress(heard, total, "", resume, position, songs)
    if not played:
        return AlbumProgress(0, total, "unplayed", {}, 0, songs)
    state = "played" if len(played) == len(songs) else ""
    return AlbumProgress(0, total, state, {}, 0, songs)


# Stop rewatch marks are this device's own, kept in the add-on's storage.
REWATCH_STOPS = Path(ADDONDATA, "rewatch_stopped.json")


def rewatch_stops() -> dict[str, str]:
    """
    This device's Stop rewatch marks: when each show's rewatch was stopped, as
    JSON-RPC writes lastplayed ("YYYY-MM-DD HH:MM:SS"), so string order is time's.

    :return: The times by show dbid; none before the first stop.
    """
    return (
        json.loads(REWATCH_STOPS.read_text("utf-8")) if REWATCH_STOPS.exists() else {}
    )


def stop_rewatch(show_id: int) -> None:
    """
    Mark a show's rewatch stopped now on this device: its bars show none until an
    episode is played after this (decision 17B). Never written to the library.

    :param show_id: The show's library id.
    """
    stops = rewatch_stops() | {str(show_id): f"{datetime.now():%Y-%m-%d %H:%M:%S}"}
    replace_file(REWATCH_STOPS, json.dumps(stops, indent=1).encode())


def region_date(label: str) -> str:
    """
    A date label as Kodi prints it, in the region's short date (ListItem.LastPlayed),
    as an ISO date; "" for none, or one it can't read (a month in another language).

    :param label: The label, e.g. "3/12/2026".
    :return: E.g. "2026-12-03"; "" when not read.
    """
    # getRegion gives strftime's format with Kodi's D and M as %-d and %-m (%#d,
    # %#m on Windows); %d and %m read a day or month with or without its zero.
    fmt = re.sub(r"%[-#]", "%", getRegion("dateshort"))
    try:
        return time.strftime("%Y-%m-%d", time.strptime(label, fmt))
    except ValueError:
        return ""


class ShowItem(NamedTuple):
    """
    A library show or season on the bar: its own id, its show's (0 for a plugin's
    item), its season (None for a show or "* All seasons"), episode counts, last play.
    """

    dbtype: str
    dbid: int
    show_id: int
    season: int | None
    watched: int
    # Any episode watched or part-watched.
    started: bool
    left: int
    # A show's ListItem.LastPlayed; "" for a season, which has none.
    last_played: str

    @property
    def done(self) -> bool:
        """Whether every episode is watched, specials too."""
        return bool(self.watched) and not self.left

    @property
    def scope(self) -> dict[str, int]:
        """Its GetEpisodes params: GetEpisodes rejects season -1 (* All seasons)."""
        return {"tvshowid": self.show_id} | (
            {} if self.season is None else {"season": self.season}
        )


class Rewatch(NamedTuple):
    """A rewatch's pass: its share played, the episodes left in it, the next one."""

    percent: float
    left: int
    following: dict


def rewatch_pass(episodes: list[dict]) -> int:
    """
    How far a rewatch has got (15A): the episodes played since the first one last was,
    in any order, when they are a run from it, short of the last, that reaches the
    second (started is enough); a part-played last one isn't counted.

    :param episodes: A watched show's or season's regular episodes, in order.
    :return: The run's length, less a part-played last one; 0 when it is no rewatch.
    """
    first = episodes[0]["lastplayed"]
    run = next((i for i, ep in enumerate(episodes) if ep["lastplayed"] < first), 0)
    # The first episode alone is no pass: a start by mistake, or shown to a visitor.
    if run < 2 or any(ep["lastplayed"] >= first for ep in episodes[run:]):
        return 0
    return run - bool(episodes[run - 1]["resume"]["position"])


class ProgressBarManager:
    """
    Calculates playback or set progress for a focused item and
    positions the corresponding progress bar UI elements.
    """

    def __init__(
        self,
        target: str,
        base_id: int,
        window_id: int,
        album_days: int,
    ) -> None:
        """
        Initialize default control IDs and sizing.

        :param target: InfoLabel prefix (e.g. "ListItem" or "Container(50).ListItem").
        :param base_id: Group id around the bar and button; parts default to +1 to +4.
        :param window_id: Window that holds the controls.
        :param album_days: How far back a song's last play counts towards an album.
        """

        self.window = Window(window_id)
        self.target = target
        self.album_days = album_days
        self.base_id = base_id
        self.progress_id = base_id + 1
        self.btn_id = base_id + 2
        self.img_id = base_id + 3
        self.trailer_id = base_id + 4
        self.infolabels = get_infolabels(
            self.target,
            [
                "DBID",
                "DBType",
                "Overlay",
                "PercentPlayed",
                "PlayCount",
                "Property(WatchedEpisodePercent)",
                "Property(WatchedProgress)",
                "Property(UnwatchedEpisodes)",
            ],
        )

    def calculate(self, resolution_span: int) -> tuple[float, str]:
        """
        Compute percent and unwatched label for the item referenced by ``target``.

        :param resolution_span: A picture's long edge that fills the bar; 0 for none.
        :return: (percent [0-100], unwatched label as string)
        """

        # Kodi's label reads "1920 x 1520", or "" for a file it can't read.
        if resolution_span:
            edges = re.findall(r"\d+", self.picture["PictureResolution"])
            return min(max(map(int, edges), default=0) / resolution_span * 100, 100), ""

        if self.infolabels["DBType"] == "album":
            heard, total, *_ = self.album
            return (heard / total * 100 if heard else 0), ""

        unwatched = self.infolabels["Property(UnwatchedEpisodes)"]
        for p in [
            self.infolabels["PercentPlayed"],
            self.infolabels["Property(WatchedEpisodePercent)"],
            self.infolabels["Property(WatchedProgress)"],
        ]:
            if p.isdigit() and (resume := int(p)) > 0:
                return resume, unwatched

        if (
            self.infolabels["Overlay"] == "OverlayWatched.png"
            or to_int(self.infolabels["PlayCount"], 0) > 0
        ):
            return 100, ""

        if self.infolabels["DBType"] == "set":
            set_id = int(self.infolabels["DBID"] or 0)
            if not set_id:
                return 0, ""

            response = json_call(
                method="VideoLibrary.GetMovieSetDetails",
                params={
                    "setid": set_id,
                    "movies": {"properties": ["playcount"], "limits": {"start": 0}},
                },
                parent=self.__class__.__name__,
            )
            movies = response.get("result", {}).get("setdetails", {}).get("movies", [])

            total = len(movies)
            if not total:
                return 0, ""

            watched = sum(1 for m in movies if m.get("playcount"))
            return watched / total * 100, str(total - watched)

        return 0, unwatched

    def runtime(self, percent: float) -> int:
        """
        Runtime in seconds of a part-watched movie or episode, as Duration(secs), or
        a part-heard album's length.

        :param percent: Progress from calculate().
        :return: The runtime; 0 for other items, or when Kodi has none.
        """
        if not 0 < percent < 100:
            return 0
        if (dbtype := self.infolabels["DBType"]) == "album":
            return self.album.total
        if dbtype in ("movie", "episode"):
            return to_int(infolabel(f"{self.target}.Duration(secs)"))
        return 0

    @cached_property
    def album(self) -> AlbumProgress:
        """
        The focused album's progress (album_progress) over album_days.

        :return: The album's progress; heard 0 unless some but not all is recent.
        """
        if not (album_id := to_int(self.infolabels["DBID"])):
            return AlbumProgress(0, 0, "", {}, 0, [])
        return album_progress(album_id, self.album_days)

    @cached_property
    def picture(self) -> dict[str, str]:
        """
        The focused picture's FileNameAndPath (first: see picture_path), Path,
        PictureResolution, Size, FileName, PictureOrientation and Art(thumb), read once.

        :return: Kodi's labels, e.g. "1920 x 1520" and "1.4 MB"; empty when unread.
        """
        return get_infolabels(
            self.target,
            [
                "FileNameAndPath",
                "Path",
                "PictureResolution",
                "Size",
                "FileName",
                "PictureOrientation",
                "Art(thumb)",
            ],
        )

    def picture_path(self) -> str:
        """
        The picture's file, read before its labels and again now: empty when the two
        differ, as focus moved between them and the labels may be two pictures'.

        :return: Its FileNameAndPath, or empty.
        """
        path = self.picture["FileNameAndPath"]
        now = get_infolabels(self.target, ["FileNameAndPath"])["FileNameAndPath"]
        return path if now == path else ""

    def _control(self, control_id: int) -> Control | None:
        """
        The window's control by id; None, logged, when it has none.

        :param control_id: The control's id.
        :return: The control, or None.
        """
        try:
            return self.window.getControl(control_id)
        except RuntimeError:
            log.debug(f"{self.__class__.__name__} → control {control_id} not found.")
            return None

    def update(
        self,
        percent: float,
        *,
        opts: PlacementOpts,
        progress_id: int,
        btn_id: int,
        img_id: int,
        img_h: int | None,
        centre_id: int | None,
    ) -> None:
        """
        Resolve rect, move/size controls, and position the thumb.

        :param percent: Unified progress percentage (0-100).
        :param opts: Placement options (coords/anchor/inset/track_w/track_h).
        :param progress_id: The progress bar's id.
        :param btn_id: The thumb button's id, if the bar has one.
        :param img_id: The track image's id, if the bar has one.
        :param img_h: Track image height, centred on the bar; None for the bar height.
        :param centre_id: A control in the group centred on the bar across, y kept.
        """
        if (base := self._control(self.base_id)) is None or (
            progress := self._control(progress_id)
        ) is None:
            return

        rect = compute_rect(
            window=self.window,
            caller_name=self.__class__.__name__,
            opts=opts,
        )
        if rect is None:
            return
        posx, posy, width, height = rect

        if width <= 0 or height <= 0:
            log.debug(
                f"{self.__class__.__name__} → Zero-size rect → "
                f"({posx},{posy},{width},{height}); aborting."
            )
            return

        move(base, posx, posy)
        resize(progress, width, height)

        if (trailer := self._control(self.trailer_id)) is not None:
            resize(trailer, width, height)

        if (img := self._control(img_id)) is not None:
            img_h = to_int(img_h, height)
            resize(img, width, img_h)
            move(img, img.getX(), align_y(0, height, img_h, "center", 0))

        if centre_id is not None and (centre := self._control(centre_id)) is not None:
            move(centre, int((width - centre.getWidth()) / 2), centre.getY())

        resize(base, max(base.getWidth(), width), max(base.getHeight(), height))

        if (button := self._control(btn_id)) is not None:
            btn_w, btn_h = button.getWidth(), button.getHeight()
            if not (btn_w and btn_h):
                log.warning(
                    f"{self.__class__.__name__} → btn_id {btn_id} has no size; "
                    "set width/height in XML"
                )
                button = None

        placed = "skipped"
        if button is not None:
            fraction = clamp((percent or 0) / 100.0, 0.0, 1.0)
            unwatched_centre = width * (1 + fraction) / 2
            btn_posx = int(max(0, min(unwatched_centre - btn_w / 2, width - btn_w)))
            btn_posy = int((height - btn_h) / 2)
            move(button, btn_posx, btn_posy)
            placed = f"({btn_posx},{btn_posy}) {btn_w}x{btn_h}"
        log.debug(
            f"{self.__class__.__name__} → DONE → "
            f"rect=({posx},{posy},{width},{height}) "
            f"percent={percent} "
            f"btn={placed}"
        )
