# author: realcopacetic

"""
The stretch of the music queue a list shows (info=queue), so Kodi loads the artwork of
its songs and not of a whole long queue. Home's queue_start holds where it starts.
"""

from contextlib import suppress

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
MUSIC_OSD = 10120
# Names the music OSD's list of the stretch, set by the skin while the OSD is open.
LIST = "Window(musicosd).Property(queue_list)"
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


def follow() -> bool:
    """
    Move the stretch with the playing song, unless its list is focused on a song the
    move would take away.

    :return: Whether it moved.
    """
    playlist = xbmc.PlayList(xbmc.PLAYLIST_MUSIC)
    held = home().getProperty(START)
    start = stretch_start(
        playlist.getposition(), playlist.size(), int(held) if held else None
    )
    if str(start) == held:
        return False
    if held and (rail := infolabel(LIST)) and _focused(Window(MUSIC_OSD), rail):
        at = _place(rail)
        if not at or not start <= int(at) < start + QUEUE_STRETCH:
            return False
    window_property(START, value=str(start))
    return True


def _place(rail: str) -> str:
    """
    The place in the queue of the song a list is on: Kodi's busy dialog hides it for a
    moment as a song starts, so for up to a second.

    :param rail: The list's container id.
    :return: Its playlistposition, or empty while another dialog is over the list.
    """
    monitor = xbmc.Monitor()
    for _ in range(10):
        if place := infolabel(f"Container({rail}).ListItem.Property(playlistposition)"):
            return place
        if monitor.waitForAbort(0.1):
            break
    return ""


def _focused(window: Window, rail: str) -> bool:
    """
    Whether a list has its window's focus. Control.HasFocus reads the topmost dialog,
    which is Kodi's busy one for a moment as a song starts.

    :param window: The window.
    :param rail: The list's container id.
    """
    # Raised when nothing in the window has focus.
    with suppress(RuntimeError):
        return window.getFocusId() == int(rail)
    return False


def follow_shown(shuffled: bool = False) -> None:
    """
    On a thread, once a song starts or the queue is shuffled: follow, and where that
    changed the music OSD's list, unless the user is in it, select its playing song.

    :param shuffled: The queue's order changed, so its songs did wherever it starts.
    """
    if not (follow() or shuffled) or not (rail := infolabel(LIST)):
        return
    # Kodi asks for the new list on its next frame.
    if not xbmc.Monitor().waitForAbort(0.1):
        select_playing(rail, MUSIC_OSD, spare_focus=True)


def select_playing(id: str, window_id: int, spare_focus: bool = False) -> None:
    """
    Select the playing song in an open window's list of the stretch, once Kodi lists it.

    :param id: The list's container id.
    :param window_id: Its window.
    :param spare_focus: Leave a list the user is in where it is.
    """
    # Held, as Kodi crashes on a control whose Window has gone.
    window, monitor = Window(window_id), xbmc.Monitor()
    first = f"Container({id}).ListItemAbsolute(0).Property(playlistposition)"
    for _ in range(LAND_SECS * 10):
        if not condition(f"Window.IsVisible({window_id})"):
            return
        start = home().getProperty(START)
        if not condition(f"Container({id}).IsUpdating") and infolabel(first) == start:
            if not (spare_focus and _focused(window, id)):
                position = xbmc.PlayList(xbmc.PLAYLIST_MUSIC).getposition()
                item = max(position - int(start), 0)
                window.getControl(int(id)).selectItem(item)
            return
        if monitor.waitForAbort(0.1):
            return
