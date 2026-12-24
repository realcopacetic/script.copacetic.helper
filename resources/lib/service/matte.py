# author: realcopacetic

"""
A YouTube trailer's painted-in bars, measured from YouTube's three still frames and
kept per video, so the trailer zoom fills the space the skin gives it. Called by
script/actions.py (play_trailer); service/trailer.py reads the trailer_matte_ar it sets.
"""

import io
import re
from concurrent.futures import ThreadPoolExecutor
from typing import NamedTuple
from urllib.parse import parse_qs, urlsplit

from resources.lib.shared import logger as log
from resources.lib.shared.sqlite import ApiCacheHandler
from resources.lib.shared.utilities import infolabel, window_property

# Frames from the video itself at about 25, 50 and 75 %, 320x180, bars and all.
STILL = "https://i.ytimg.com/vi/{}/mq{}.jpg"
# Kept in _lookup.db's api_cache as "youtube:matte2:<id>"; a painted matte never
# changes, and an inconclusive one is tried again after a month.
KEPT, RETRY = 365 * 86400, 30 * 86400
# A row or column whose brightest pixel is below this is bar (JPEG keeps black low).
BLACK = 24
# Two edges agree when their bars differ by this many pixels at most.
AGREE = 2
# A shape outside these is a dark shot or a title on black, not a matte.
NARROWEST, WIDEST = 1.2, 2.8
TIMEOUT = 3
_VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")


class Still(NamedTuple):
    """
    A still's size and its bars in pixels: black rows at the top and bottom,
    black columns at the left and right.
    """

    width: int
    height: int
    top: int
    bottom: int
    left: int
    right: int


def video_id(trailer: str) -> str:
    """
    A YouTube add-on trailer's video id, from either of its play URLs
    (play/?video_id= or ?action=play_video&videoid=); "" for any other trailer.

    :param trailer: The trailer's path or plugin URL.
    :return: The 11-character id, or "".
    """
    url = urlsplit(trailer)
    if url.scheme != "plugin" or url.netloc != "plugin.video.youtube":
        return ""
    query = parse_qs(url.query)
    found = (query.get("video_id") or query.get("videoid") or [""])[0]
    return found if _VIDEO_ID.fullmatch(found) else ""


def still_bars(body: bytes) -> Still | None:
    """
    Find a still's bars: the black rows and columns at its edges.

    :param body: The still's JPEG bytes.
    :return: Its size and bars; None for an all-black frame.
    """
    from PIL import Image

    with Image.open(io.BytesIO(body)) as image:
        lit = image.convert("L").point(lambda v: 255 if v >= BLACK else 0)
    if not (box := lit.getbbox()):
        return None
    left, top, right, bottom = box
    return Still(
        lit.width, lit.height, top, lit.height - bottom, left, lit.width - right
    )


def _common_bar(edges: list[int], needed: int) -> int | None:
    """
    The thinnest bar of the largest group of edges within AGREE pixels of each
    other, the thinner group on a tie; None when no group has needed edges.

    :param edges: Bars in pixels, one per still edge.
    :param needed: Edges a group must hold to count.
    :return: The bar in pixels, or None.
    """
    groups = [[e for e in edges if 0 <= e - low <= AGREE] for low in sorted(edges)]
    best = max(groups, key=len, default=[])
    return min(best) if len(best) >= needed else None


def matte_shape(stills: list[Still | None]) -> float:
    """
    The shape most still edges agree on, so a title in one bar, a dark shot or a
    shot that changes shape is outvoted and the trailer fills for its usual matte.

    :param stills: The measured stills; None for an all-black one.
    :return: The aspect ratio inside the bars, or 0.0 when the edges don't agree.
    """
    lit = [s for s in stills if s]
    rows = _common_bar([e for s in lit for e in (s.top, s.bottom)], len(lit))
    cols = _common_bar([e for s in lit for e in (s.left, s.right)], len(lit))
    if len(lit) < 2 or rows is None or cols is None:
        return 0.0
    shape = (lit[0].width - 2 * cols) / (lit[0].height - 2 * rows)
    return round(shape, 3) if NARROWEST <= shape <= WIDEST else 0.0


def _fetch(still: str) -> bytes | None:
    """
    A still's bytes from YouTube's picture server.

    :param still: Its URL.
    :return: The JPEG bytes, or None when it didn't arrive.
    """
    from resources.lib.apis import http

    try:
        return http.get_bytes(still, TIMEOUT)
    except http.HttpError:
        return None


def measure(trailer: str) -> None:
    """
    Publish a YouTube trailer's matte as trailer_matte_ar ("shape|request"): kept,
    else measured from its stills and kept when all three arrived.

    :param trailer: The requested trailer; one not on YouTube does nothing.
    """
    if not (vid := video_id(trailer)):
        return
    cache, key = ApiCacheHandler(), f"youtube:matte2:{vid}"
    if (kept := cache.get(key)) and kept[1]:
        shape = kept[0]
        log.debug(f"play_trailer → matte → {vid} kept → {shape=}")
    else:
        stills = [STILL.format(vid, n) for n in (1, 2, 3)]
        with ThreadPoolExecutor(max_workers=len(stills)) as pool:
            bodies = list(pool.map(_fetch, stills))
        measured = []
        for body in filter(None, bodies):
            try:
                measured.append(still_bars(body))
            except OSError:
                # Not a picture (a truncated body, a captive portal): not arrived.
                log.debug(f"play_trailer → matte → {vid} unreadable still")
        shape = matte_shape(measured)
        # Top, bottom, left and right bars per still; None for an all-black one.
        bars = [still and still[2:] for still in measured]
        log.debug(f"play_trailer → matte → {vid} measured → {bars=}, {shape=}")
        if len(measured) == len(stills):
            cache.put(key, shape, KEPT if shape else RETRY)
    if shape and infolabel("Window(home).Property(trailer_request)") == trailer:
        window_property("trailer_matte_ar", value=f"{shape}|{trailer}")
