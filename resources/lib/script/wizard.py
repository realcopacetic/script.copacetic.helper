# author: realcopacetic

"""
A skin's wizard: a run of Kodi's yes/no dialogs read from a JSON file in the skin,
each answer running onclick entries. Called by script/actions.py (wizard).
"""

import copy

import xbmc
import xbmcgui

from resources.lib.builders.runtime import RuntimeStateManager
from resources.lib.shared import logger as log
from resources.lib.shared.json import read_json
from resources.lib.shared.utilities import condition, expand_localize
from resources.lib.windows import onclick_actions

# yesnocustom's results; Back, or a close with no button, is -1.
ANSWERS = {-1: "back", 0: "no", 1: "yes", 2: "custom"}
FOCUS = {
    "no": xbmcgui.DLG_YESNO_NO_BTN,
    "yes": xbmcgui.DLG_YESNO_YES_BTN,
    "custom": xbmcgui.DLG_YESNO_CUSTOM_BTN,
}
ENTRIES = {
    "custom": onclick_actions.custom,
    "runtime_script": onclick_actions.runtime_script,
}
# An editor rebuilds on close what changed while it was open, ours included.
EDITORS = {"dynamic_settings_window"}
# A plugin's dialogs: up to 10 s to open, done once none has been up for 2 s.
APPEAR_POLLS, QUIET_POLLS = 50, 10
YESNO_DIALOG = 10100


def run(path: str) -> bool:
    """
    Ask each step whose condition holds, in order, and run its answer's entries.

    :param path: The wizard's JSON file.
    :return: True when the runtime state changed since the last editor rebuilt it.
    """
    manager = RuntimeStateManager.from_templates()
    built = copy.deepcopy(manager.runtime_state)
    for step in read_json(path, {}).get("steps", []):
        if step.get("condition") and not condition(step["condition"]):
            continue
        answer = _ask(step)
        log.debug(f"wizard → {step.get('heading', '')}: {answer}")
        entries = step.get(f"on_{answer}", [])
        for entry in entries:
            if not entry.get("condition") or condition(entry["condition"]):
                _run(entry)
        if any(entry.get("action") in EDITORS for entry in entries):
            manager.reload_state()
            built = copy.deepcopy(manager.runtime_state)
        if answer in step.get("end", []):
            break
    manager.reload_state()
    return manager.runtime_state != built


def _ask(step: dict) -> str:
    """
    One step's dialog: ok when it names no buttons, else yesnocustom.

    :param step: The step: heading, message, labels no, yes and custom, focus.
    :return: no, yes or custom, or back for Back; yes for an ok dialog.
    """
    heading = expand_localize(step.get("heading", ""))
    message = expand_localize(step.get("message", ""))
    if not any(key in step for key in ("no", "yes", "custom")):
        xbmcgui.Dialog().ok(heading, message)
        return "yes"
    result = xbmcgui.Dialog().yesnocustom(
        heading,
        message,
        expand_localize(step.get("custom", "")),
        expand_localize(step.get("no", "")),
        expand_localize(step.get("yes", "")),
        defaultbutton=FOCUS[step.get("focus", "no")],
    )
    return ANSWERS[result]


def _run(entry: dict) -> None:
    """
    Run one onclick entry; a custom one with wait true returns once the dialogs it
    opens have closed, e.g. a plugin's sign-in.

    :param entry: type custom or runtime_script, with action and kwargs.
    """
    below = _below() if entry.get("wait") else None
    ENTRIES[entry.get("type", "custom")](entry)
    if below is not None:
        _await_dialogs(below)


def _below() -> int:
    """
    The top dialog once our yes/no has closed: none on Home, a settings window when
    run from one. Its close fade lasts up to a second after the answer returns.
    """
    monitor = xbmc.Monitor()
    for _ in range(50):
        if (top := xbmcgui.getCurrentWindowDialogId()) != YESNO_DIALOG:
            return top
        if monitor.waitForAbort(0.02):
            break
    return xbmcgui.getCurrentWindowDialogId()


def _await_dialogs(below: int) -> None:
    """
    Wait for a dialog to open over ``below``, then until none has been for 2 s.

    :param below: The top dialog before the entry ran.
    """
    monitor, polls, seen = xbmc.Monitor(), 0, False
    while polls < (QUIET_POLLS if seen else APPEAR_POLLS):
        if monitor.waitForAbort(0.2):
            return
        if xbmcgui.getCurrentWindowDialogId() != below:
            polls, seen = 0, True
        else:
            polls += 1
