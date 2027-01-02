# author: realcopacetic

"""
Trailer playback for service/player.py and script/actions.py: starts a trailer
flight, goes full screen, and zooms the frame to fit the content's aspect ratio.
"""

import json
import time
from pathlib import Path
from threading import Thread
from urllib.parse import quote

from xbmc import Player
from xbmcaddon import Addon
from xbmcgui import ListItem, getCurrentWindowDialogId
from xbmcvfs import translatePath

from resources.lib.shared import logger as log
from resources.lib.shared.utilities import (
    BUSY_DIALOG,
    BUSY_NOCANCEL_DIALOG,
    NO_DIALOG,
    condition,
    infolabel,
    json_call,
    library_details,
    paramify,
    to_float,
    to_int,
    window_property,
)

# A trailer resolve shows a busy dialog.
_NO_MODAL_OR_BUSY = frozenset({NO_DIALOG, BUSY_DIALOG, BUSY_NOCANCEL_DIALOG})
# zoom=ladder: Android's Surface renderer ignores Kodi's zoom for an inset video, so the
# skin stacks zoom animations instead (percent), coarse x fine: 1% steps to x1.47.
LADDER_COARSE = (100, 109, 118, 127, 136)
LADDER_FINE = tuple(range(100, 109))
TRAILER_PARKED = (
    "Player.Paused + String.IsEqual("
    "Player.Filenameandpath,Window(home).Property(trailer_file))"
)
# A request on its way: from play_trailer until its trailer plays, fails or is reaped.
TRAILER_PENDING = "String.IsEqual(Window(home).Property(trailer_state),pending)"
YOUTUBE = "plugin.video.youtube"
# Seconds a YouTube manifest plays again with no new lookup: its addresses last hours.
MANIFEST_AGE = 3600
MAX_LOOKUPS = 2
ISA = "inputstream.adaptive"
# The add-on's max_quality setting, as it hands it to ISA.
ISA_HEIGHTS = {480: "480p", 720: "720p", 1080: "1080p", 1440: "1440p", 2160: "4K"}
# Trailers with no manifest, or one that failed, are Kodi's to resolve; all are, after
# this many with no lookup finding one in between.
MAX_MISSES = 3
_lookups, _misses = set(), set()


def enter_fullscreen() -> None:
    """
    Take the playing trailer to full screen without restarting it. The info
    dialog it closes reopens in trailer_return, as a hop (info_hop fullscreen).
    """
    key = infolabel("Window(home).Property(info_current)")
    window_property("trailer_state", value="fullscreen")
    window_property("trailer_fullscreen")
    window_property("trailer_return", value=key)
    # trailer_return can't reopen a season, so closing one ends the visit.
    if key and not key.startswith("season:"):
        window_property("info_hop", value="fullscreen")
    TrailerZoomController().apply_zoom_if_needed(fullscreen=True)
    log.execute("Action(FullScreen)")


def stamp_request(trailer: str) -> None:
    """
    Restart the clock the service retires a request by, unless another trailer flies:
    that one's resolve is timed by it.

    :param trailer: The request's trailer.
    """
    if infolabel("Window(home).Property(trailer_flight)") in ("", trailer):
        window_property("trailer_pending_since", value=str(time.time()))


def start_flight(trailer: str) -> None:
    """
    Play a trailer once it's looked up, in the background where that works. Else Kodi
    resolves it in a main-thread wait, where a second PlayMedia would run: one flies
    at a time, and the service starts the request that waited when it lands.

    :param trailer: Player path or plugin URL to play.
    """
    stamp_request(trailer)
    item = manifest_item(trailer)
    if not item and can_look_up(trailer):
        if trailer not in _lookups and len(_lookups) < MAX_LOOKUPS:
            _lookups.add(trailer)
            Thread(target=look_up, args=(trailer,)).start()
        return
    if infolabel("Window(home).Property(trailer_flight)"):
        return
    window_property("trailer_flight", value=trailer)
    # Kodi < 22: YouTube sets this before a resolve, and a cancelled one strands it.
    window_property("plugin.video.youtube-busy")
    # Kodi unpauses the old video just before it opens the next, so it would be heard.
    if condition(TRAILER_PARKED):
        log.execute("PlayerControl(Stop)")
    if item:
        Player().play(item.getPath(), item, True)
    else:
        log.execute(f"PlayMedia({paramify(trailer)},1,noresume)")


def can_look_up(trailer: str) -> bool:
    """
    True for a YouTube trailer while the add-on (8 on) serves its manifests, unless
    this one, or several, came to nothing.

    :param trailer: Player path or plugin URL.
    :return: Whether look_up can fetch it.
    """
    from resources.lib.service.matte import video_id

    return (
        bool(video_id(trailer))
        and condition("!String.IsEmpty(Window(home).Property(youtube.port))")
        and trailer not in _misses
        and len(_misses) < MAX_MISSES
    )


def miss(trailer: str) -> None:
    """
    Leave a YouTube trailer to Kodi's own resolve until a lookup finds a manifest.

    :param trailer: The trailer's path or plugin URL.
    """
    from resources.lib.service.matte import video_id

    if video_id(trailer):
        _misses.add(trailer)


def look_up(trailer: str) -> None:
    """
    Run the YouTube add-on for a trailer off Kodi's main thread, for the manifest it
    leaves, then start the live request if it is still wanted.

    :param trailer: The trailer's plugin URL.
    """
    idle = condition(f"!Player.HasMedia | [{TRAILER_PARKED}]")
    reply = json_call(
        "Files.GetDirectory", params={"directory": trailer}, parent="trailer_look_up"
    )
    _lookups.discard(trailer)
    found = manifest_item(trailer)
    if found:
        _misses.clear()
    elif "error" not in reply:
        miss(trailer)
    if not condition(TRAILER_PENDING):
        return
    request = infolabel("Window(home).Property(trailer_request)")
    # The service's next poll retires it; a failed lookup isn't tried again.
    failed = request == trailer and not found and "error" in reply
    if failed or request_is_stale():
        # A newer item may have asked while this read the old one's focus.
        if infolabel("Window(home).Property(trailer_request)") == request:
            window_property("trailer_state", value="cancelled")
        return
    # A film may be opening, whose start is yet to drop the request.
    if idle and condition(f"Player.HasMedia + ![{TRAILER_PARKED}]"):
        return
    start_flight(request)


def manifest_item(trailer: str) -> ListItem | None:
    """
    The item the YouTube add-on would resolve a trailer to, from a manifest it wrote
    in the last hour. It keeps the trailer's own path as Player.Filenameandpath.

    :param trailer: Player path or plugin URL.
    :return: The item to play, or None with no manifest to play from.
    """
    from resources.lib.service.matte import video_id

    port = infolabel("Window(home).Property(youtube.port)")
    if not (port and (video := video_id(trailer))) or trailer in _lookups | _misses:
        return None
    folder = Path(translatePath(f"special://temp/{YOUTUBE}"))
    try:
        if time.time() - (folder / f"{video}.mpd").stat().st_mtime > MANIFEST_AGE:
            return None
        agent = json.loads((folder / f"{video}.subs.json").read_text("utf-8"))["ua"]
        height = Addon(YOUTUBE).getSettings().getInt("max_quality")
    except (OSError, ValueError, KeyError, TypeError, RuntimeError):
        # No manifest yet, or an update to the add-on changed what this reads.
        return None
    item = ListItem(path=f"http://127.0.0.1:{port}/mpd/{video}.mpd", offscreen=True)
    item.setMimeType("application/dash+xml")
    item.setContentLookup(False)
    tag = item.getVideoInfoTag()
    tag.setMediaType("video")
    tag.setTitle(infolabel("Window(home).Property(trailer_item)"))
    tag.setFilenameAndPath(trailer)
    headers = f"User-Agent={quote(agent)}"
    properties = {
        # Kodi saves its watched state under this, but any changed video settings
        # under the address.
        "original_listitem_url": trailer,
        "inputstream": ISA,
        f"{ISA}.manifest_headers": headers,
        f"{ISA}.stream_headers": headers,
    }
    if height in ISA_HEIGHTS:
        properties[f"{ISA}.chooser_resolution_max"] = ISA_HEIGHTS[height]
    item.setProperties(properties)
    return item


def request_is_stale() -> bool:
    """True when focus or a modal has left the live request behind (is_stale)."""
    return is_stale(
        *(
            infolabel(f"Window(home).Property(trailer_{key})")
            for key in ("item", "source", "focus_ids")
        )
    )


def ladder_steps(zoom: float) -> tuple[int, int]:
    """
    The coarse and fine percents of the skin's zoom ladder whose product is the
    smallest at or above zoom, else the largest; (100, 100) for 1.0 or less.

    :param zoom: Zoom factor wanted.
    :return: Coarse and fine percents, 100 meaning that step is off.
    """
    wanted = round(zoom * 10000)
    pairs = sorted((c * f, c, f) for c in LADDER_COARSE for f in LADDER_FINE)
    _, coarse, fine = next((p for p in pairs if p[0] >= wanted), pairs[-1])
    return coarse, fine


def trailer_source(source: str) -> str:
    """
    Infolabel prefix of the item a trailer was requested for, or "".

    :param source: The request's source_prefix: a container id or a prefix.
    :return: e.g. "Container(3200).ListItem" for a container id, else as passed.
    """
    return f"Container({source}).ListItem" if source.isdigit() else source


def is_stale(item: str, source: str, focus_ids: str) -> bool:
    """
    True when focus has left the controls or the item a trailer is requested for, or
    a modal other than the busy dialog covers it (focus is read in the topmost modal,
    so a dialog holding the focus ids keeps it).

    :param item: The label of the item it is for.
    :param source: The request's source_prefix.
    :param focus_ids: Comma-separated control ids that must keep focus, or "".
    :return: Whether nobody waits for the trailer any more.
    """
    if focus_ids and not condition(
        " | ".join(f"Control.HasFocus({i})" for i in focus_ids.split(","))
    ):
        return True
    dialog = getCurrentWindowDialogId()
    if dialog not in _NO_MODAL_OR_BUSY and not focus_ids:
        return True
    if not (source and item) or dialog != NO_DIALOG:
        return False
    current = infolabel(f"{trailer_source(source)}.Label")
    return bool(current) and current != item


class TrailerZoomController:
    """
    Handle trailer zoom based on viewport and content aspect ratio.
    """

    SCREEN_AR = 16 / 9
    # Absorbs matte differences between trailer encodes and the library's aspect ratio.
    OVERSCAN = 1.04

    def apply_zoom_if_needed(self, fullscreen: bool = False) -> None:
        """
        Zoom a trailer past burned-in bars when an inset viewport is active, by
        Kodi's view mode or, for trailer_zoom ladder, the skin's ladder, which full
        screen leaves set for the return.

        :param fullscreen: The trailer has left its viewport for full screen.
        """
        zoom = 1.0
        ladder = infolabel("Window(home).Property(trailer_zoom)") == "ladder"
        ar_window = self._get_viewport_ar()
        if fullscreen and ar_window > 0.0:
            # A bare ListItem source reads another item once its dialog closes.
            self._get_source_ar()
        elif ar_window > 0.0:
            content_ar = self._get_content_ar()
            zoom = self._compute_zoom(content_ar=content_ar, window_ar=ar_window)
            log.debug(
                f"PlayerMonitor → Trailer zoom → {content_ar=}, {ar_window=}, {zoom=}"
            )
        if ladder and not fullscreen:
            self._set_ladder(zoom)
        self._set_zoom(1.0 if ladder else zoom)

    def _get_viewport_ar(self) -> float:
        """
        Parse trailer viewport WxH from window property and return AR.

        :return: Viewport aspect ratio or 0.0 if missing.
        """
        vp = infolabel("Window(home).Property(trailer_viewport)")
        if not vp:
            return 0.0
        w, h = map(float, vp.split("x"))
        return w / h

    def _set_zoom(self, zoom: float) -> None:
        """
        Zoom by a factor above 1.0, else select the normal view mode, which
        overrides any zoom Kodi stored for the file.

        :param zoom: Zoom factor; 1.0 or less means none.
        """
        json_call(
            method="Player.SetViewMode",
            params={"viewmode": {"zoom": zoom} if zoom > 1.0 else "normal"},
            parent="TrailerZoom",
        )

    def _set_ladder(self, zoom: float) -> None:
        """
        Publish the ladder's steps for the skin's videowindow zoom animations,
        clearing a step that is off, so 1.0 or less publishes none.

        :param zoom: Zoom factor; rounded up to the next step.
        """
        coarse, fine = ladder_steps(zoom)
        log.debug(f"PlayerMonitor → Trailer zoom ladder → {zoom=}, {coarse=}, {fine=}")
        for name, step in (("coarse", coarse), ("fine", fine)):
            window_property(
                f"trailer_zoom_{name}", value=str(step) if step > 100 else ""
            )

    def _get_trailer_dar(self) -> float:
        """
        Get VideoDAR as reported by the player.

        :return: DAR value or 0.0.
        """
        return to_float(infolabel("Player.Process(VideoDAR)"))

    def _get_library_ar(self, dbtype: str, dbid: int) -> float:
        """
        Return a library item's display aspect ratio from its stream details:
        a movie's or episode's own, a TV show's first episode's.

        :param dbtype: Kodi DBType, ``movie``, ``tvshow`` or ``episode``.
        :param dbid: Kodi database id.
        :return: Aspect ratio value or 0.0.
        """
        if dbtype == "tvshow":
            result = json_call(
                "VideoLibrary.GetEpisodes",
                properties=["streamdetails"],
                limit=1,
                params={"tvshowid": dbid},
                parent="TrailerZoom_library_ar",
            )
            episodes = result.get("result", {}).get("episodes", [])
            details = episodes[0] if episodes else None
        else:
            details = library_details(
                dbtype, dbid, ["streamdetails"], parent="TrailerZoom_library_ar"
            )
        streams = details["streamdetails"]["video"] if details else []
        return streams[0]["aspect"] if streams else 0.0

    def _get_content_ar(self) -> float:
        """
        Select the most reliable content aspect ratio: the trailer's own unless it
        reports 16:9, else its measured matte, else the source item's. Chosen once
        per trailer and kept in trailer_content_ar, so a late measure never rezooms.

        :return: Aspect ratio value or 0.0.
        """
        request = infolabel("Window(home).Property(trailer_request)")
        stored, _, kept_for = infolabel(
            "Window(home).Property(trailer_content_ar)"
        ).partition("|")
        if kept_for and kept_for == request:
            return to_float(stored)
        trailer_ar = self._get_trailer_dar()
        matte_ar = self._get_matte_ar()
        if trailer_ar and abs(trailer_ar - 1.78) > 0.05:
            content_ar = trailer_ar
        elif matte_ar:
            content_ar = matte_ar
        else:
            content_ar = self._get_source_ar()
        window_property("trailer_content_ar", value=f"{content_ar}|{request}")
        log.debug(
            f"PlayerMonitor → AR select → {trailer_ar=}, {matte_ar=}, {content_ar=}"
        )
        return content_ar

    def _get_matte_ar(self) -> float:
        """
        The trailer's matte as service/matte.py measured it, when it is this request's.

        :return: Aspect ratio value or 0.0.
        """
        matte = infolabel("Window(home).Property(trailer_matte_ar)")
        shape, _, request = matte.partition("|")
        if request and request == infolabel("Window(home).Property(trailer_request)"):
            return to_float(shape)
        return 0.0

    def _get_source_ar(self) -> float:
        """
        The source item's aspect ratio, else its library stream details', read
        once per trailer and kept in trailer_source_ar.

        :return: Aspect ratio value or 0.0.
        """
        if stored := infolabel("Window(home).Property(trailer_source_ar)"):
            return to_float(stored)
        source = trailer_source(infolabel("Window(home).Property(trailer_source)"))
        source_ar = to_float(infolabel(f"{source}.VideoAspect")) if source else 0.0
        if not source_ar:
            # Plugin rails leave out stream details, so VideoAspect is empty there.
            dbid = to_int(infolabel(f"{source}.DBID")) if source else 0
            dbtype = infolabel(f"{source}.DBType").lower() if source else ""
            if dbid > 0 and dbtype in ("movie", "tvshow", "episode"):
                source_ar = self._get_library_ar(dbtype, dbid)
        window_property("trailer_source_ar", value=str(source_ar))
        log.debug(f"PlayerMonitor → source AR → {source=}, {source_ar=}")
        return source_ar

    def _compute_zoom(self, content_ar: float, window_ar: float) -> float:
        """
        Compute zoom to fill the viewport in both axes — fill-height kills
        letterbox bars, fill-width kills pillarbox bars — with slight overshoot.

        :param content_ar: Content aspect ratio.
        :param window_ar: Viewport aspect ratio.
        :return: Zoom factor, 1.0 means no zoom.
        """
        if content_ar <= 0.0:
            return 1.0

        fill_height = content_ar / window_ar
        fill_width = self.SCREEN_AR / content_ar
        return round(max(fill_height, fill_width) * self.OVERSCAN, 3)
