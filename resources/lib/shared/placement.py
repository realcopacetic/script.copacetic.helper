# author: realcopacetic

"""
Controls set in place from Python: a control's geometry on a window, and the player
windows' identity logo fitted to the playing item's. Called by plugin/areas
(artwork, labels), service/player.py and the size_identity action.
"""

from __future__ import annotations

from xbmcgui import Control, Window

from resources.lib.shared import logger as log
from resources.lib.shared.utilities import (
    condition,
    infolabel,
    to_int,
    topmost_window_id,
    window_property,
)

# Windows that mount it: id, and the logo side sized (player_clearlogo_<side>).
IDENTITY_WINDOWS = {
    "seekbar": (10115, "width"),
    "videoosd": (12901, "width"),
    "fullscreeninfo": (10142, "height"),
}
# The window and control ids reposition_control has found; a layout can drop one.
_FOUND = set()


# A setter waits for the GUI lock, which Kodi opens once a frame; a getter reads the
# copy getControl took, so it costs nothing and is current for this serve's Window.
def move(control: Control, x: int, y: int) -> None:
    """
    Set a control's position unless it is already there.

    :param control: The control.
    :param x: Its left in px.
    :param y: Its top in px.
    """
    if (control.getX(), control.getY()) != (x, y):
        control.setPosition(x, y)


def resize(control: Control, width: int, height: int) -> None:
    """
    Set a control's width and height, each unless it already has it.

    :param control: The control.
    :param width: Its width in px.
    :param height: Its height in px.
    """
    if control.getWidth() != width:
        control.setWidth(width)
    if control.getHeight() != height:
        control.setHeight(height)


def reposition_control(
    control_id: int,
    *,
    x: int | None = None,
    y: int | None = None,
    w: int | None = None,
    h: int | None = None,
    window_id: int | None = None,
) -> bool:
    """
    Set any provided geometry the control hasn't already; unset axes are left
    untouched. Position needs both x and y; a lone axis is ignored.

    :param control_id: Target control id on the current window.
    :param x: New left in px, or None to leave unchanged.
    :param y: New top in px, or None to leave unchanged.
    :param w: New width in px, or None to leave unchanged.
    :param h: New height in px, or None to leave unchanged.
    :param window_id: A window other than the topmost, holding the control.
    :return: True when the control was found and set.
    """
    if window_id is None:
        window_id = topmost_window_id()
        # Probe first: a getControl miss logs an engine error even when caught, and
        # Control.IsEnabled is false for a missing control. Once found it isn't asked
        # again, as a condition waits for Kodi's next frame.
        if (window_id, control_id) not in _FOUND and not condition(
            f"Control.IsEnabled({control_id})"
        ):
            log.debug(
                f"reposition_control: control {control_id} not found "
                f"in window {window_id}"
            )
            return False
    # Kept bound: the window holds the control's only native reference.
    window = Window(window_id)
    try:
        ctrl = window.getControl(control_id)
    except RuntimeError:
        _FOUND.discard((window_id, control_id))
        log.debug(f"reposition_control: no control {control_id} in {window_id}")
        return False
    _FOUND.add((window_id, control_id))

    log.debug(
        f"reposition_control: window={window_id} control={control_id} "
        f"type={type(ctrl).__name__} → x={x} y={y} w={w} h={h}"
    )

    if w is not None:
        ctrl.setWidth(w)
    if h is not None and ctrl.getHeight() != h:
        ctrl.setHeight(h)
    if x is not None and y is not None:
        move(ctrl, x, y)
    return True


def size_identity(window: str, control_id: str = "", fit: str = "") -> None:
    """
    Fit a window's identity logo control to the playing item's logo in its box, so the
    label beside it or the lines under it follow, then stamp the window sized for it.

    :param window: seekbar, videoosd or fullscreeninfo, as in player_identity_<window>.
    :param control_id: The skin's logo id; the service passes none and uses the last.
    :param fit: The logo's box, "W,H", passed with control_id.
    """
    id_key = f"player_identity_id_{window}"
    fit_key = f"player_identity_fit_{window}"
    # Kept before the logo is read, so a video start's service call after it finds it.
    if control_id:
        window_property(fit_key, value=fit)
        window_property(id_key, value=control_id)
    else:
        control_id = infolabel(f"Window(home).Property({id_key})")
        fit = infolabel(f"Window(home).Property({fit_key})")
    # An id kept by an older helper has no box.
    if not (control_id and fit):
        return
    window_id, side = IDENTITY_WINDOWS[window]
    logo = infolabel("Window(home).Property(player_clearlogo)")
    fit_w, fit_h = (to_int(v) for v in fit.split(","))
    w, h = (
        to_int(infolabel(f"Window(home).Property(player_clearlogo_{k})"))
        for k in ("width", "height")
    )
    if not logo:
        size = 0
    elif side == "width":
        size = min(fit_w, round(fit_h * w / h)) if h else fit_w
    else:
        size = min(fit_h, round(fit_w * h / w)) if w else fit_h
    if size and not reposition_control(
        int(control_id), window_id=window_id, **{side[0]: size}
    ):
        # Unsized, the label stays hidden rather than sit beside the wrong width.
        return
    window_property(f"player_identity_{window}", value=logo)


def fit_height(fit: str, src_w: int, src_h: int) -> int | None:
    """
    Height of a src_w x src_h image kept to its aspect in a "W,H" box: the width
    fills first, and the height never passes H.

    :param fit: The box, "W,H".
    :param src_w: Image width in px.
    :param src_h: Image height in px.
    :return: The fitted height, or None without a box width or an image size.
    """
    fit_w, fit_h = (to_int(v, 0) for v in fit.split(","))
    if not (fit_w and src_w and src_h):
        return None
    return min(fit_h, round(fit_w * src_h / src_w))
