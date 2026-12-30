# author: realcopacetic

"""
The stretch of the music queue a list shows (info=queue), so Kodi loads the artwork of
its songs and not of a whole long queue. Home's queue_start holds where it starts.
"""

import xbmc
from xbmcgui import Window

from resources.lib.shared.utilities import (
    QUEUE_STRETCH,
    condition,
    home,
    infolabel,
    window_property,
)

# The stretch moves once fewer songs than this are left on a side of the playing one.
EDGE = 10
START = "queue_start"
# Seconds a list may take to show a stretch that has moved.
LAND_SECS = 10


def stretch_start(position: int, size: int, start: int | None = None) -> int:
    """
    Where the stretch starts for a playing song: where it does already while that keeps
    EDGE songs or the queue's end on each side, else with the song in its middle.

    :param position: The playing song's place in the queue, from 0; -1 for none.
    :param size: Songs in the queue.
    :param start: Where the stretch starts now, if anywhere.
    :return: The place of its first song, from 0.
    """
    last = max(size - QUEUE_STRETCH, 0)
    if (
        start is not None
        and start <= last
        and (start == 0 or position >= start + EDGE)
        and (start == last or position < start + QUEUE_STRETCH - EDGE)
    ):
        return start
    return min(max(position - QUEUE_STRETCH // 2, 0), last)


def follow() -> None:
    """Move the stretch with the playing song."""
    playlist = xbmc.PlayList(xbmc.PLAYLIST_MUSIC)
    held = home().getProperty(START)
    start = stretch_start(
        playlist.getposition(), playlist.size(), int(held) if held else None
    )
    window_property(START, value=str(start))


def select_playing(id: str, window_id: int) -> None:
    """
    Select the playing song in an open window's list of the stretch, once Kodi lists it.

    :param id: The list's container id.
    :param window_id: Its window.
    """
    # Held, as Kodi crashes on a control whose Window has gone.
    window, monitor = Window(window_id), xbmc.Monitor()
    first = f"Container({id}).ListItemAbsolute(0).Property(playlistposition)"
    for _ in range(LAND_SECS * 10):
        if not condition(f"Window.IsVisible({window_id})"):
            return
        start = home().getProperty(START)
        if not condition(f"Container({id}).IsUpdating") and infolabel(first) == start:
            position = xbmc.PlayList(xbmc.PLAYLIST_MUSIC).getposition()
            item = max(position - int(start), 0)
            window.getControl(int(id)).selectItem(item)
            return
        if monitor.waitForAbort(0.1):
            return
