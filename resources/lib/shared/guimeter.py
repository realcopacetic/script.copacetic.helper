# author: realcopacetic

"""
Counts calls that take Kodi's GUI locks, per thread, for the timing lines (N924).
"door" calls take GuiLock, so Kodi's main loop sleeps 2-80 ms that frame; "gfx" calls
take the graphics lock and wait out a frame. Each entry installs it before importing.
"""

import threading
import time
from typing import Any, Callable

import xbmc
import xbmcgui

_local = threading.local()

# GuiLock in Control.cpp; setLabel and the rest post a message instead.
DOOR_METHODS = frozenset(
    {"setPosition", "setWidth", "setHeight", "setVisible", "setImage", "setEnabled"}
)
WINDOW_METHODS = frozenset(
    {"getProperty", "setProperty", "clearProperty", "getControl", "getFocusId"}
)


def _add(kind: str, start: float) -> None:
    """Add one call of kind ("door" or "gfx") begun at start to this thread."""
    meter = _local.__dict__.setdefault("meter", {"door": [0, 0.0], "gfx": [0, 0.0]})
    meter[kind][0] += 1
    meter[kind][1] += time.perf_counter() - start


def _timed(fn: Callable, kind: str) -> Callable:
    """fn, adding each call's count and time to this thread's meter."""

    def call(*args, **kwargs):
        start = time.perf_counter()
        try:
            return fn(*args, **kwargs)
        finally:
            _add(kind, start)

    return call


class _Control:
    """A control whose locking setters are metered; everything else passes through."""

    def __init__(self, control: Any) -> None:
        self._control = control

    def __getattr__(self, name: str) -> Any:
        attr = getattr(self._control, name)
        return _timed(attr, "door") if name in DOOR_METHODS else attr


class _Window:
    """xbmcgui.Window with its graphics-locked methods metered."""

    def __init__(self, *args, **kwargs) -> None:
        self._window = _real_window(*args, **kwargs)

    def __getattr__(self, name: str) -> Any:
        attr = getattr(self._window, name)
        if name == "getControl":
            return lambda *a: _Control(_timed(attr, "gfx")(*a))
        return _timed(attr, "gfx") if name in WINDOW_METHODS else attr


_real_window = xbmcgui.Window


def install() -> None:
    """Swap the metered calls into xbmc and xbmcgui (once per interpreter)."""
    if xbmcgui.Window is _Window:
        return
    xbmc.getCondVisibility = _timed(xbmc.getCondVisibility, "door")
    xbmcgui.getCurrentWindowId = _timed(xbmcgui.getCurrentWindowId, "gfx")
    xbmcgui.getCurrentWindowDialogId = _timed(xbmcgui.getCurrentWindowDialogId, "gfx")
    xbmcgui.Window = _Window


def take() -> str:
    """This thread's counts since the last take, as a log fragment; then reset."""
    meter = _local.__dict__.pop("meter", None)
    if not meter:
        return "0 GUI-locked calls"
    (doors, door_s), (gfx, gfx_s) = meter["door"], meter["gfx"]
    return (
        f"GUI locks: {doors} door ({door_s * 1000:.0f}ms), "
        f"{gfx} gfx ({gfx_s * 1000:.0f}ms)"
    )
