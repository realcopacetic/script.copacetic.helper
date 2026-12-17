# author: realcopacetic

"""
Typewriter text: a label typed into a text control a character at a time, the box
growing a line at a time, and the Home property lease that lets one run at a time
type in a control. Called by plugin/areas/labels.py and service/serve.py.
"""

from __future__ import annotations

import math
import re
import time
from threading import Lock
from typing import Callable

from xbmc import Monitor
from xbmcgui import Window

from resources.lib.shared.geometry import PlacementOpts, align_x, align_y, compute_rect
from resources.lib.shared import logger as log
from resources.lib.shared.text import fit_lines, plain_text, skin_metric
from resources.lib.shared.utilities import home, infolabel, to_int, topmost_window_id

# Seconds a character waits; a box's line height when opts has no track_h (px), which
# must match the font's pitch or text clips; the lines a box grows to by default.
_TYPE_STEP = 0.025
_TYPE_LINE_H = 30
_TYPE_MAX_LINES = 3
# Steps a run waits for its clear to land before it shows the box anyway, as an older
# run's late text can refill it.
_REVEAL_STEPS = 8
# Kodi wraps only at a plain space, so a no-break space (the skin's " • ") is in a word.
_WORD_REST = re.compile(r"[^ \n]+")
# Control id to the token this process's last run took for it.
LEASES = {}
# A claim and a stopped run's hand-back take it one at a time.
LEASE_LOCK = Lock()


def _lease_key(control_id: int | str) -> str:
    """The Home property that names the run allowed to type in a control."""
    return f"typewriter_current_{control_id}"


def _shown_key(control_id: int | str) -> str:
    """
    The Home property a run sets to its token once its box shows: equal to the lease
    while that box is up, so a skin can fade the box in on the match.
    """
    return f"typewriter_shown_{control_id}"


def reset_line(target_id: int) -> None:
    """
    Supersede any in-flight run and hide the control.
    Stale text is safe: only type_line reveals the control, and it clears first.

    :param target_id: Text control id to hide.
    """
    home().setProperty(_lease_key(target_id), "scroll")
    log.execute(f"Control.SetHidden({target_id})")


def line_retired(target_id: int | str) -> bool:
    """
    Whether the line this process last typed in the control is gone: its lease is
    no longer its run's (the skin's scroll, a reset, another run, or its own stop).

    :param target_id: Text control id.
    :return: True once retired.
    """
    return home().getProperty(_lease_key(target_id)) != LEASES.get(int(target_id))


def claim_line(control_id: int) -> str:
    """
    Take the control's lease for a run: an older run, or the skin's scroll, then
    stops it.

    :param control_id: Text control id.
    :return: The run's token.
    """
    token = str(time.time_ns())
    with LEASE_LOCK:
        home().setProperty(_lease_key(control_id), token)
        LEASES[control_id] = token
    return token


def _typed(label: str, i: int) -> str:
    """
    label's first i characters, with the rest of the word they end in sent clear, so
    Kodi wraps a word that won't fit before it is typed, not part-way through.

    :param label: Full text of the run.
    :param i: Characters typed so far.
    :return: The text to send to the control.
    """
    rest = _WORD_REST.match(label, i)
    # The clear colour's tags would pair with a label's own and show or hide its text.
    if rest and "[" not in label[: rest.end()]:
        return f"{label[:i]}[COLOR 00ffffff]{rest.group()}[/COLOR]"
    return label[:i]


def _fit(label: str, font: str, width: int, max_lines: int) -> tuple[str, int]:
    """
    label clamped to max_lines at width with an ellipsis, and its widest line's width,
    so halign places the text itself. A label with Kodi tags (bold draws wider) or no
    words is left whole in the whole box.

    :param label: Full text of the run.
    :param font: Font.xml font the control draws in.
    :param width: The box's width.
    :param max_lines: Lines the box holds at most.
    :return: The label to show and the box's width.
    """
    if plain_text(label) != label or (metric := skin_metric(font)) is None:
        return label, width
    if not (lines := fit_lines(metric, label, width, max_lines, sentences=False)):
        return label, width
    return " ".join(lines), min(width, math.ceil(max(map(metric.getlength, lines))))


def type_line(
    window_id: int,
    control_id: int,
    label: str,
    opts: PlacementOpts,
    *,
    max_lines: int | None,
    start_delay: float,
    alive: Callable[[], bool],
    token: str = "",
    whole: bool = False,
    fit_font: str | None = None,
) -> None:
    """
    Type label into a text control a character at a time, placed by compute_rect;
    the box grows a line at a time up to max_lines; opts.track_h sets the line
    height and aligns the box by that one line rather than by max_lines.

    :param window_id: Window that holds the control.
    :param control_id: Text control id to animate.
    :param label: Text to animate.
    :param opts: Placement options; ``track_h`` is line height + growth.
    :param max_lines: Cap on the lines the box grows to; None for three.
    :param start_delay: Seconds before typing begins; abort checks apply after it.
    :param alive: The guard: False aborts the run.
    :param token: The lease claim_line already took; empty claims it here.
    :param whole: Show the label at once, laid out first, instead of typing it.
    :param fit_font: Font.xml font the label is drawn in: see _fit.
    """
    monitor = Monitor()
    window = Window(window_id)
    log.debug(f"typewriter → START → '{label}'")
    # Separate runs share this Home property as the control's lease.
    owner_key = _lease_key(control_id)
    my_token = token or claim_line(control_id)

    def _alive() -> bool:
        return not monitor.abortRequested() and alive()

    def _superseded() -> bool:
        return home().getProperty(owner_key) != my_token

    def _stopped() -> str:
        """Why the run stops: lost focus, superseded, or empty to go on."""
        if not _alive():
            return "lost focus"
        return "superseded" if _superseded() else ""

    def _retire() -> None:
        """A run that stops with the lease still its own hands it back: no line."""
        # Held so a claim can't land between the check and the hand-back.
        with LEASE_LOCK:
            if not _superseded():
                home().setProperty(owner_key, "scroll")

    if start_delay > 0:
        if monitor.waitForAbort(start_delay):
            return
        if _stopped():
            _retire()
            log.debug(f"typewriter → ABORTED → '{label}' during start_delay")
            return

    try:
        control = window.getControl(control_id)
        control.setText("")
    except Exception:
        _retire()
        log.exception(f"typewriter → Control {control_id} not found", log.DEBUG)
        return

    def _abort(reason: str) -> None:
        """
        Log the stop; clear the control unless a run or reset took it over while
        this window is in front (one in another window can't reach this control).
        """
        if not _superseded() or topmost_window_id() != window_id:
            control.setText("")
        _retire()
        log.debug(f"typewriter → ABORTED → '{label}' {reason}")

    if not _alive():
        return _abort("lost focus")

    line_h = max(1, int(opts.track_h or _TYPE_LINE_H))
    max_height = line_h * (max_lines or _TYPE_MAX_LINES)

    rect = compute_rect(
        window=window,
        caller_name="typewriter",
        opts=opts,
        content_h=(max_height if not opts.track_h else None),
    )
    if rect is None:
        return _abort("no rect")
    posx, posy, width, height = rect
    posy = align_y(posy, height, line_h, align=opts.valign, pad=0)
    if fit_font:
        label, fit_w = _fit(label, fit_font, width, max_lines or _TYPE_MAX_LINES)
        posx = align_x(posx, width, fit_w, align=opts.halign)
        width = fit_w

    if _superseded():
        return _abort("superseded")

    control.setWidth(width)
    control.setHeight(line_h)
    control.setPosition(posx, posy)

    current_height = line_h
    current_posy = posy
    valign = (opts.valign or "center").lower()
    grows = 0

    def _pages(text: str) -> int | None:
        """NumPages for text; None while the box still holds an older layout.
        Kodi sets the text just before re-wrapping it, so a read can still race.
        """
        if infolabel(f"Control.GetLabel({control_id})") != text:
            return None
        return to_int(infolabel(f"Container({control_id}).NumPages"))

    def _grow(text: str, pages: int) -> None:
        """Grow to the fewest lines that hold pages, keep the anchor, resend text."""
        nonlocal current_height, current_posy, grows
        next_h = min((pages - 1) * current_height + line_h, max_height)
        if next_h <= current_height:
            return
        dy = next_h - current_height
        current_height = next_h
        grows += 1
        if valign == "bottom":
            current_posy -= dy
        elif valign == "center":
            current_posy -= dy // 2
        control.setHeight(current_height)
        control.setPosition(posx, current_posy)
        # Resend: LABEL_SET resets the layout, so it re-wraps at the new height.
        control.setText(text)

    def _show_whole() -> None:
        """
        Lay the whole label out in the hidden box, grow it to its lines, then show it
        once at its final size; Kodi wraps a hidden control's text all the same.
        """
        control.setText(label)
        grown = False
        for _ in range(_REVEAL_STEPS):
            if monitor.waitForAbort(_TYPE_STEP):
                return
            if reason := _stopped():
                return _abort(reason)
            # A step after a grow lets the resent text re-wrap at the new height.
            if grown:
                break
            if pages := _pages(label):
                if pages == 1:
                    break
                _grow(label, pages)
                grown = True
        control.setVisible(True)
        if _superseded():
            return _abort("superseded")
        home().setProperty(_shown_key(control_id), my_token)
        log.debug(f"typewriter → DONE → '{label}' whole (h={current_height})")

    if whole:
        return _show_whole()

    # setText is a thread message, setVisible is immediate: show the box once it reads
    # empty, as one main-loop pass can outlast any fixed wait.
    control.setText("")
    for _ in range(_REVEAL_STEPS):
        if monitor.waitForAbort(_TYPE_STEP):
            return
        if reason := _stopped():
            return _abort(reason)
        if not infolabel(f"Control.GetLabel({control_id})"):
            break
    control.setVisible(True)
    # setVisible waits for a frame: a reset that landed in that wait hid the box
    # first, and it shows again now, so nothing more may go into it.
    if _superseded():
        return _abort("superseded")
    home().setProperty(_shown_key(control_id), my_token)

    for i in range(1, len(label) + 1):
        sub = _typed(label, i)
        control.setText(sub)

        # The lockless reads below can land before Kodi lays out sub, so _pages
        # skips the check until the box holds it.
        if monitor.waitForAbort(_TYPE_STEP):
            return

        # After the wait, so a run that lost focus or was taken over never grows.
        if reason := _stopped():
            return _abort(reason)

        if pages := _pages(sub):
            _grow(sub, pages)

    # The last character's check was skipped: allow its layout four steps, slower
    # under a dialog, which answers the reads and makes each guard wait a frame.
    steps = 4
    while pages is None and steps:
        covered = topmost_window_id() != window_id
        if monitor.waitForAbort(0.25 if covered else _TYPE_STEP):
            return
        if _stopped():
            log.debug(f"typewriter → ABORTED → '{label}' settling, kept")
            return
        if not covered:
            steps -= 1
            if pages := _pages(label):
                _grow(label, pages)

    log.debug(
        f"typewriter → DONE → '{label}' "
        f"(len={len(label)} grows={grows} h={current_height}/{max_height} "
        f"line_h={line_h})"
    )
