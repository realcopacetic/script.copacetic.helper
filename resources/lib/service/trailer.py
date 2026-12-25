# author: realcopacetic

"""
Trailer playback for service/player.py and script/actions.py: starts a trailer
flight, goes full screen, and zooms the frame to fit the content's aspect ratio.
"""

import time

from xbmcgui import getCurrentWindowDialogId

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
# Our own trailer, paused and hidden in the player.
TRAILER_PARKED = (
    "Player.Paused + String.IsEqual("
    "Player.Filenameandpath,Window(home).Property(trailer_file))"
)
# A request on its way: from play_trailer until its trailer plays, fails or is reaped.
TRAILER_PENDING = "String.IsEqual(Window(home).Property(trailer_state),pending)"
# A landing nobody waited for counts towards the next requests' hold for this long (s).
MISS_LASTS = 30
# The most landings a hold counts.
MISS_STEPS = 2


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


def start_flight(trailer: str) -> None:
    """
    Hand a trailer to Kodi unless one is still resolving: Kodi resolves a plugin
    path inside a main-thread wait, and a second PlayMedia would run inside it.

    :param trailer: Player path or plugin URL to play.
    """
    if flight := infolabel("Window(home).Property(trailer_flight)"):
        if flight == trailer:
            window_property("trailer_pending_since", value=str(time.time()))
        # The service starts the waiting request when that one lands.
        return
    window_property("trailer_flight", value=trailer)
    window_property("trailer_pending_since", value=str(time.time()))
    # Kodi < 22: YouTube sets this before a resolve, and a cancelled one strands it.
    window_property("plugin.video.youtube-busy")
    # Kodi unpauses the old video just before it opens the next, so it would be heard.
    if condition(TRAILER_PARKED):
        log.execute("PlayerControl(Stop)")
    log.execute(f"PlayMedia({paramify(trailer)},1,noresume)")


def note_landing(wanted: bool) -> None:
    """
    Count a landing nobody waited for in trailer_missed ("count|time"), or forget
    the count once one is wanted; held_for reads it.

    :param wanted: The trailer landed for the item that still has focus.
    """
    if wanted:
        window_property("trailer_missed")
        return
    count, _, at = infolabel("Window(home).Property(trailer_missed)").partition("|")
    fresh = time.time() - to_float(at) < MISS_LASTS
    window_property(
        "trailer_missed", value=f"{to_int(count) * fresh + 1}|{time.time()}"
    )


def held_for(hold: str) -> float:
    """
    Seconds a request waits beyond its rest: ``hold`` for each recent landing
    nobody waited for, MISS_STEPS at most.

    :param hold: The request's hold param, seconds a landing; "" for none.
    :return: Seconds to wait before asking Kodi, 0.0 for none.
    """
    count, _, at = infolabel("Window(home).Property(trailer_missed)").partition("|")
    if time.time() - to_float(at) >= MISS_LASTS:
        return 0.0
    return to_float(hold) * min(to_int(count), MISS_STEPS)


def player_taken() -> bool:
    """
    True when something other than our trailer plays, or opens behind a busy dialog
    with no flight of ours on its way: a held request must not replace it.
    """
    if condition("Player.HasMedia"):
        return infolabel("Player.Filenameandpath") not in (
            infolabel("Window(home).Property(trailer_file)"),
            infolabel("Window(home).Property(trailer_request)"),
        )
    busy = getCurrentWindowDialogId() in (BUSY_DIALOG, BUSY_NOCANCEL_DIALOG)
    return busy and not infolabel("Window(home).Property(trailer_flight)")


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
