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
    to_int,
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
    Select the playing song in an open window's list of the stretch, or of the whole
    queue, until Kodi has listed it or the user moves along it.

    :param id: The list's container id.
    :param window_id: Its window.
    """
    # Held, as Kodi crashes on a control whose Window has gone.
    window, monitor = Window(window_id), xbmc.Monitor()
    first = f"Container({id}).ListItemAbsolute(0).Property(playlistposition)"
    chosen = None
    for _ in range(LAND_SECS * 10):
        if not condition(f"Window.IsVisible({window_id})"):
            return
        playlist = xbmc.PlayList(xbmc.PLAYLIST_MUSIC)
        listed, size = to_int(infolabel(f"Container({id}).NumItems")), playlist.size()
        # Any other length is the last queue's list, still up until this one lands.
        start = "0" if listed == size else home().getProperty(START)
        if listed in (size, QUEUE_STRETCH) and infolabel(first) == start:
            # Read first: a list landing in between has moved the selection itself.
            at = to_int(infolabel(f"Container({id}).CurrentItem")) - 1
            updating = condition(f"Container({id}).IsUpdating")
            moved = updating and chosen not in (None, at)
            if moved and condition(f"Control.HasFocus({id})"):
                return
            chosen = max(playlist.getposition() - int(start), 0)
            # Kodi follows the old selection into a list that lands.
            if at != chosen or not updating:
                window.getControl(int(id)).selectItem(chosen)
            if not updating:
                return
        if monitor.waitForAbort(0.1):
            return
