# author: realcopacetic

"""
A skin's wizard: a run of Kodi's yes/no and select dialogs read from a JSON file in
the skin, each answer running onclick entries. Called by script/actions.py (wizard).
"""

import copy

import xbmc
import xbmcgui

from resources.lib.builders.runtime import RuntimeStateManager
from resources.lib.shared import logger as log
from resources.lib.shared.json import read_json
from resources.lib.shared.settle import WIZARD
from resources.lib.shared.utilities import (
    condition,
    expand_localize,
    home,
    infolabel,
    window_property,
)
from resources.lib.windows import onclick_actions

# yesnocustom's results: Back is -1; a close with no button (an exit) is 0.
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
# An editor rebuilds on close, ours included, only if it changed something.
EDITORS = {"dynamic_settings_window"}
# A plugin's dialogs: up to 10 s to open, done once none has been up for 2 s.
APPEAR_POLLS, QUIET_POLLS = 50, 10
# Kodi's yes/no, OK and select dialogs, the wizard's own.
OURS = frozenset({10100, 12000, 12002})
RELOADING = "Window(home).Property(helper_reloading)"
# The step's place for the skin's dialog: its text ("Step 2 of 7") and both numbers.
PROGRESS, STEP, STEPS = (
    "helper_wizard_progress",
    "helper_wizard_step",
    "helper_wizard_steps",
)


def run(path: str, when: str = "", tag: str = "") -> bool:
    """
    Ask each step whose condition holds, in order, once no reload is under way, and run
    its answer's entries; a dialog closed by Kodi exiting or the helper's reload ends it.

    :param path: The wizard's JSON file.
    :param when: A condition read just before the first dialog; false asks nothing.
    :param tag: Asks only the steps with this tag, after the file's intro for it.
    :return: True when the runtime state changed since the last editor rebuilt it.
    """
    manager, monitor = RuntimeStateManager.from_templates(), xbmc.Monitor()
    built = copy.deepcopy(manager.runtime_state)
    wizard = read_json(path, {})
    # Loading takes a moment, so e.g. Home may no longer be on top.
    if when and not condition(when):
        log.debug(f"wizard → not run: {when} is false")
        return False
    home().setProperty(WIZARD, "asking")
    steps, counted = wizard.get("steps", []), []
    if tag:
        steps = [step for step in steps if step.get("tag") == tag]
        steps = wizard.get("intros", {}).get(tag, []) + steps
    for index, step in enumerate(steps):
        # Wait out an entry's reload, or a No asked meanwhile reads as the reload
        # closing the dialog; capped at the skin's reload splash (60 s).
        for _ in range(600):
            if not infolabel(RELOADING):
                break
            if monitor.waitForAbort(0.1):
                return False
        else:
            log.warning("wizard → helper_reloading still set after 60 s, going on")
        if step.get("condition") and not condition(step["condition"]):
            continue
        _progress(wizard.get("progress", ""), steps, index, counted)
        answer, value = _select(step) if "options" in step else (_ask(step), "")
        # Once it has closed, so other dialogs its entries open don't show the step.
        _below()
        for name in (PROGRESS, STEP, STEPS):
            window_property(name)
        # Such a close answers yes/no's no (only Back sets its cancel), a select's back.
        if answer in ("no", "back") and (
            monitor.abortRequested() or infolabel(RELOADING)
        ):
            log.debug("wizard → ended by an exit or a reload")
            break
        log.debug(f"wizard → {step.get('heading', '')}: {answer}")
        for entry in _fill(step.get(f"on_{answer}", []), value):
            if entry.get("condition") and not condition(entry["condition"]):
                continue
            if entry.get("action") not in EDITORS:
                _run(entry)
                continue
            manager.reload_state()
            before = copy.deepcopy(manager.runtime_state)
            _run(entry)
            manager.reload_state()
            if manager.runtime_state != before:
                built = copy.deepcopy(manager.runtime_state)
        if answer in step.get("end", []):
            break
    manager.reload_state()
    return not monitor.abortRequested() and manager.runtime_state != built


def _progress(label: str, steps: list, index: int, counted: list) -> None:
    """
    Publish the step's place, text and numbers, with no dialog of ours up: a group
    counts once, the total is those asked plus those whose condition holds now.

    :param label: The skin's text with {step} and {steps}; empty publishes nothing.
    :param steps: The wizard's steps.
    :param index: The step about to be asked.
    :param counted: The groups asked so far, in order; this step's is added.
    """
    step = steps[index]
    if not label or not step.get("counted", True):
        for name in (PROGRESS, STEP, STEPS):
            window_property(name)
        return
    if (group := step.get("group", index)) not in counted:
        counted.append(group)
    later = {
        s.get("group", i): None
        for i, s in enumerate(steps[index + 1 :], index + 1)
        if s.get("counted", True)
        and (not s.get("condition") or condition(s["condition"]))
        and s.get("group", i) not in counted
    }
    number, total = counted.index(group) + 1, len(counted) + len(later)
    window_property(STEP, value=str(number))
    window_property(STEPS, value=str(total))
    # Not format(): a translation that changes a brace mustn't stop the wizard.
    text = expand_localize(label).replace("{steps}", str(total))
    window_property(PROGRESS, value=text.replace("{step}", str(number)))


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


def _select(step: dict) -> tuple[str, str]:
    """
    One step's select dialog, its options' labels in order, on the current value.

    :param step: The step: heading, options (value: label), current (an infolabel).
    :return: (select, the picked value), or (back, "") for Back.
    """
    values = list(step["options"])
    current = infolabel(step.get("current", ""))
    index = xbmcgui.Dialog().select(
        expand_localize(step.get("heading", "")),
        [expand_localize(label) for label in step["options"].values()],
        preselect=values.index(current) if current in values else 0,
    )
    return ("back", "") if index < 0 else ("select", values[index])


def _fill(entries: object, value: str) -> object:
    """
    The entries with each {value} replaced by a select's pick; others pass as they are.

    :param entries: An answer's entries, or one of their keys' values.
    :param value: The picked value; empty leaves the entries untouched.
    """
    if not value:
        return entries
    if isinstance(entries, str):
        return entries.replace("{value}", value)
    if isinstance(entries, list):
        return [_fill(item, value) for item in entries]
    if isinstance(entries, dict):
        return {key: _fill(item, value) for key, item in entries.items()}
    return entries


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
    The top dialog once our yes/no or OK has closed: none on Home, a settings
    window when run from one. Its close fade lasts up to a second after the answer.
    """
    monitor = xbmc.Monitor()
    for _ in range(50):
        if (top := xbmcgui.getCurrentWindowDialogId()) not in OURS:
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
