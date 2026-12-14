# author: realcopacetic

"""
Add-ons that clash with a helper feature: once Home settles, the service asks
once per add-on whether to switch it off, and applies the answers.
Called by service/monitor.py and script/actions.py.
"""

from functools import partial
from pathlib import Path
from uuid import uuid4

import xbmc
import xbmcgui

from resources.lib.service import lyrics, playnext, segments
from resources.lib.shared import logger as log
from resources.lib.shared.json import read_json, write_json
from resources.lib.shared.settle import SETTLED, WIZARD, holds, settled
from resources.lib.shared.utilities import (
    ADDON,
    ADDONDATA,
    condition,
    home,
    infolabel,
    json_call,
)

CLASHES = {
    "script.cu.lrclyrics": (lyrics.ENABLED, 32236),
    "service.upnext": (playnext.ENABLED, 32237),
    "plugin.video.tidb": (f"{segments.ENABLED} | {playnext.ENABLED}", 32238),
}
# Asked with a third answer in place of Keep both: the feature's skin bool to turn off
# instead, and the button's label.
INSTEAD = {"service.upnext": (playnext.SETTING, 32252)}
STATE = Path(ADDONDATA) / "clashes.json"
ACTIVE = "!String.IsEmpty(Window(home).Property(helper_active))"
ASKING = "helper_clashes_asking"
# A script hands its writes to the service (JSONRPC.NotifyAll), so writes never overlap.
ANSWERS, RESET = "clashes_answers", "clashes_reset"


def features() -> tuple[tuple[bool, str], ...]:
    """
    Each feature in CLASHES on or not, and its add-on's version ("" while off): for
    the service to see a feature turned on or off, or an add-on switched or updated.
    """
    return tuple(
        (condition(feature), _version(addon_id))
        for addon_id, (feature, _) in CLASHES.items()
    )


def _load() -> dict:
    """
    clashes.json: the answers (id: True to switch it off) and those off for them, with
    the version each had then (None from a list, written before versions were kept).
    """
    data = read_json(STATE, {})
    off = data.get("off", {})
    return {
        "answers": data.get("answers", {}),
        "off": dict.fromkeys(off) if isinstance(off, list) else off,
    }


def _save(state: dict) -> None:
    """Write clashes.json when the state differs from what it holds."""
    if state != _load():
        write_json(STATE, state)


def _enable(addon_id: str, enabled: bool) -> bool:
    """
    Switch an add-on on or off; Kodi starts or stops its service with it.

    :param addon_id: Add-on id.
    :param enabled: True to switch it on.
    :return: False when Kodi refuses (an add-on uninstalled, or one it can't switch).
    """
    switch = "on" if enabled else "off"
    if done := "result" in json_call(
        "Addons.SetAddonEnabled",
        params={"addonid": addon_id, "enabled": enabled},
        parent="clashes",
    ):
        log.info(f"clashes → {addon_id} switched {switch}")
    else:
        log.warning(f"clashes → {addon_id} not switched {switch}: Kodi refused")
    return done


def _version(addon_id: str) -> str:
    """
    An add-on's version, read fresh (a condition holds its value for the frame).

    :param addon_id: Add-on id.
    :return: "" while it is off or not installed.
    """
    return infolabel(f"System.AddonVersion({addon_id})")


def _unasked(answers: dict) -> list[str]:
    """
    The add-ons to ask about.

    :param answers: The answers given: id: True to switch it off.
    :return: Add-ons on, overlapping a feature on, not asked about yet.
    """
    return [
        addon_id
        for addon_id, (feature, _) in CLASHES.items()
        if addon_id not in answers and condition(feature) and _version(addon_id)
    ]


def apply(answers: dict | None = None) -> list[str]:
    """
    The service's write, so two never overlap: merge new answers, switch off each
    add-on chosen while a feature it overlaps is on, back on one no longer wanted off.
    One found on at the version it went off at, or unknown, was switched on: kept.

    :param answers: Answers just clicked: id: True to switch it off.
    :return: Add-ons on, overlapping a feature on, not asked about yet.
    """
    state = _load()
    state["answers"] |= answers or {}
    answers, off = state["answers"], state["off"]
    for addon_id, (feature, _) in CLASHES.items():
        wanted = condition(feature) and answers.get(addon_id)
        version = _version(addon_id)
        if addon_id in off and not condition(f"System.HasAddon({addon_id})"):
            del off[addon_id]
        elif (
            wanted and version and addon_id in off and off[addon_id] in (None, version)
        ):
            answers[addon_id] = False
            del off[addon_id]
            log.info(f"clashes → {addon_id} switched back on elsewhere, kept")
        elif wanted and version:
            # Not off yet, or an install or update switched it back on (LoadAddon).
            if _enable(addon_id, False):
                off[addon_id] = version
        elif not wanted and addon_id in off:
            if _enable(addon_id, True):
                del off[addon_id]
    _save(state)
    return _unasked(answers)


def notify(message: str, data: dict | None = None) -> None:
    """
    Hand the service a write: its Monitor runs onNotification on its own thread.

    :param message: ANSWERS or RESET.
    :param data: For ANSWERS, the answers clicked.
    """
    json_call(
        "JSONRPC.NotifyAll",
        params={"sender": log.ADDON_ID, "message": message, "data": data},
        parent="clashes",
    )


def _current(token: str, skin: str) -> bool:
    """
    Whether this check is still the one to run; a switch from outside (JSON-RPC)
    loads another skin before the service clears helper_active.

    :param token: The guard's value this check set.
    :param skin: The skin's folder when this check began.
    :return: False once the skin is left or the guard changes hands.
    """
    return holds(ASKING, token, skin) and condition(ACTIVE)


def _settled(token: str, skin: str) -> bool:
    """
    Wait until Home has been on top for 2 s with nothing over it, no wizard or reload.

    :param token: The guard's value this check set.
    :param skin: The skin's folder when this check began.
    :return: False when Kodi exits, the skin is left or the guard changes hands first.
    """
    return settled(
        partial(_current, token, skin),
        lambda: condition(SETTLED)
        and not home().getProperty(WIZARD)
        and not home().getProperty("helper_reloading"),
    )


def _ask(unasked: list[str], token: str, skin: str) -> None:
    """
    Ask about each add-on in turn till the skin is left or the guard changes hands,
    handing the service each Switch off or Keep both as it's clicked; Use instead
    (INSTEAD) turns the feature off. Anything else asks again next time.

    :param unasked: Add-on ids to ask about.
    :param token: The guard's value this check set.
    :param skin: The skin's folder when this check began.
    """
    title = infolabel(f"System.AddonTitle({skin})")
    for addon_id in unasked:
        if not _current(token, skin):
            break
        names = {"addon": infolabel(f"System.AddonTitle({addon_id})"), "skin": title}
        setting, custom = INSTEAD.get(addon_id, (None, 32235))
        answer = xbmcgui.Dialog().yesnocustom(
            names["addon"],
            ADDON.getLocalizedString(CLASHES[addon_id][1]) % names,
            # Custom button: returns 2.
            ADDON.getLocalizedString(custom) % names,
            # No button: returns 0.
            ADDON.getLocalizedString(32239),
            # Yes button: returns 1.
            ADDON.getLocalizedString(32234),
        )
        # Closing with no button (quit, skin reload, Dialog.Close) counts as no, so
        # only Custom may turn a feature off.
        if answer == 2 and setting:
            _use_instead(setting)
        elif answer > 0:
            notify(ANSWERS, {addon_id: answer == 1})


def _use_instead(setting: str) -> None:
    """
    Turn a feature off, through the skin's runtime state when that mirrors its skin
    bool, as the next start writes the mirror again.

    :param setting: The feature's skin bool, e.g. playnext_enabled.
    """
    from resources.lib.builders.runtime import RuntimeStateManager

    manager = RuntimeStateManager.from_templates()
    if owner := manager.mirror_owner(setting):
        manager.set_field(*owner, "false")
    else:
        log.execute(f"Skin.Reset({setting})")
    log.info(f"clashes → {setting} turned off, the add-on used instead")


def check() -> None:
    """
    In a skin using the helper, once Home settles, ask about each add-on not asked
    about yet; the service applies the answers. One check runs at a time.
    """
    window = home()
    if not condition(ACTIVE) or window.getProperty(ASKING):
        return
    # A token, so a check outlived by a helper restart stops and leaves the new guard.
    token, skin = uuid4().hex, xbmc.getSkinDir()
    window.setProperty(ASKING, token)
    try:
        if not _unasked(_load()["answers"]) or not _settled(token, skin):
            return
        # Read again after the wait, as a reset may land meanwhile.
        _ask(_unasked(_load()["answers"]), token, skin)
    finally:
        if window.getProperty(ASKING) == token:
            window.clearProperty(ASKING)


def restore(forget: bool = False) -> None:
    """
    Switch back on every add-on switched off for the skin: in a skin that doesn't use
    the helper, or to ask again. One Kodi refuses stays listed; one uninstalled goes.

    :param forget: Forget the answers too, so each is asked again.
    """
    state = _load()
    off = {
        addon_id: version
        for addon_id, version in state["off"].items()
        if condition(f"System.HasAddon({addon_id})") and not _enable(addon_id, True)
    }
    _save({"answers": {} if forget else state["answers"], "off": off})
