# author: realcopacetic

"""
The dialogs a control's onclick opens (select, browse, input, colour picker and
so on), each returning the picked value or None. Called by controls.ButtonHandler.
"""

from pathlib import PurePosixPath
from urllib.parse import quote

import xbmc
import xbmcvfs
from xbmcgui import Dialog, ListItem

from resources.lib.shared import logger as log
from resources.lib.shared.utilities import ADDON, condition, infolabel, skin_string

# Kodi loads a name relative to this folder from the skin's Textures.xbt, else the file.
SKIN_MEDIA = "special://skin/media/"

BROWSE_TYPE_MAP = {
    "directories": 0,
    "files": 1,
    "images": 2,
    "writeable": 3,
}


def _browse_args(cfg: dict, default_type: str) -> tuple:
    """
    Positional args shared by Dialog.browse, browseSingle and browseMultiple.

    :param cfg: Onclick config.
    :param default_type: BROWSE_TYPE_MAP key used when browseType is absent or unknown.
    :return: (type, heading, shares, mask, useThumbs, treatAsFolder, default).
    """
    browse_type = cfg.get("browseType", default_type).lower()
    return (
        BROWSE_TYPE_MAP.get(browse_type, BROWSE_TYPE_MAP[default_type]),
        cfg["heading"],
        cfg.get("shares", "files"),
        cfg.get("mask", ""),
        cfg.get("useThumbs", False),
        cfg.get("treatAsFolder", False),
        cfg.get("default", ""),
    )


def browse(cfg: dict) -> str | list[str] | None:
    """
    Show a browse dialog and return the chosen path (a list with
    ``enableMultiple``), or None if cancelled.
    """
    args = _browse_args(cfg, "directories")
    # On cancel Kodi returns the default, or [] for several (Dialog.cpp browse).
    path = Dialog().browse(*args, cfg.get("enableMultiple", False))
    return None if path in (args[-1], []) else path


def browse_single(cfg: dict) -> str | None:
    """
    Show a single-select browse dialog and return the chosen path, or None if
    cancelled. ``clearable`` first offers None (returns ``""``) above Browse.
    """
    if cfg.get("clearable"):
        labels = [xbmc.getLocalizedString(231), ADDON.getLocalizedString(32805)]
        idx = Dialog().select(cfg["heading"], labels, preselect=1)
        if idx < 1:
            return "" if idx == 0 else None
    args = _browse_args(cfg, "files")
    # Kodi returns the default on cancel (Dialog.cpp browseSingle)
    path = Dialog().browseSingle(*args)
    return None if path == args[-1] else path


def browse_multiple(cfg: dict) -> list[str] | None:
    """
    Show a multi-select browse dialog and return the chosen paths, or None
    if cancelled (Kodi returns [] then; a confirm always has one path).
    """
    return Dialog().browseMultiple(*_browse_args(cfg, "files")) or None


def browse_content(cfg: dict) -> dict | str | None:
    """
    Widget mode returns ``{path, label, icon, target}``; menu mode
    also adds ``{type, window, action, update, visible}`` for menu-item construction.

    :param cfg: Onclick config; ``mode`` is "widget" or "menu".
    :return: Result dict, ``""`` for None (``clearable``), or None if cancelled.
    """
    from resources.lib.windows.browse import browse_content

    return browse_content(cfg)


def browse_folders(cfg: dict) -> str | None:
    """
    Offer None (returns ``""``), Browse, which adds a video folder to the value, and
    Edit, the keyboard. The value is what library.folder_rules reads: parts of folder
    paths, ``;``-separated. None if cancelled.
    """
    from resources.lib.windows.browse import browse_folder_parts

    current = cfg["current"] or ""
    labels = [
        xbmc.getLocalizedString(231),
        ADDON.getLocalizedString(32805),
        xbmc.getLocalizedString(21435),
    ]
    while (idx := Dialog().select(cfg["heading"], labels, preselect=1)) == 1:
        if parts := browse_folder_parts(cfg["heading"]):
            kept = [part.strip() for part in current.split(";") if part.strip()]
            return ";".join(dict.fromkeys(kept + parts))
    if idx == 2:
        return input({"heading": cfg["heading"], "default": current})
    return "" if idx == 0 else None


def browse_image(cfg: dict) -> str | None:
    """
    Show the pictures in the configured folders, under a first row that opens Kodi's
    image browser at the first; their own pictures are listed even when packed.

    :param cfg: Onclick config; ``folder`` is a folder or a list of them.
    :return: Selected path, relative for a skin media picture, or None if cancelled.
    """
    folder = cfg.get("folder", "")
    if not folder:
        log.warning("browse_image: 'folder' param missing; aborting")
        return None
    folders = [
        f.rstrip("/") + "/" for f in ([folder] if isinstance(folder, str) else folder)
    ]

    if not (paths := [path for f in folders for path in _pictures(f)]):
        return _browse_image_file(folders[0])
    items = [ListItem(ADDON.getLocalizedString(32805))]
    for path in paths:
        item = ListItem(PurePosixPath(path).stem)
        item.setArt({"icon": path})
        item.setProperty("arttype", "icon")
        items.append(item)
    idx = Dialog().select(cfg["heading"], items, useDetails=True)
    if idx < 0:
        return None
    return paths[idx - 1] if idx else _browse_image_file(folders[0])


def _pictures(folder: str) -> list[str]:
    """
    The folder's pictures by name, as paths Kodi loads. A skin media folder's come
    from the skin's Textures.xbt too, where TexturePacker lowercased their names.
    """
    files = xbmcvfs.listdir(folder)[1]
    relative = folder.removeprefix(SKIN_MEDIA)
    if relative != folder:
        pack = quote(xbmcvfs.translatePath(f"{SKIN_MEDIA}Textures.xbt"), safe="")
        packed = xbmcvfs.listdir(f"xbt://{pack}/{relative.lower()}")[1]
        # A picture in both is listed once, by its own file's name.
        files = {name.lower(): name for name in packed + files}.values()
    extensions = xbmc.getSupportedMedia("picture").lower().split("|")
    return [
        relative + name
        for name in sorted(files, key=str.lower)
        if PurePosixPath(name).suffix.lower() in extensions
    ]


def _browse_image_file(folder: str) -> str | None:
    """
    Open Kodi's image browser at a folder by seeding a transient skin string;
    cancel is detected when the string still equals the seed after close.
    """
    SCRATCHPAD = "_copacetic_image_picker"

    # One-arg Skin.SetImage opens the browser at the string's current value, so seed it.
    skin_string(SCRATCHPAD, folder)
    log.execute(f"Skin.SetImage({SCRATCHPAD})")

    monitor = xbmc.Monitor()

    waited = 0
    while not condition("Window.IsActive(FileBrowser)") and waited < 60:
        if monitor.waitForAbort(0.05):
            return None
        waited += 1
    if waited >= 60:
        log.warning("browse_image: file browser did not open within 3s")
        skin_string(SCRATCHPAD)
        return None

    while condition("Window.IsActive(FileBrowser)"):
        if monitor.waitForAbort(0.05):
            return None

    # Kodi writes the value just after the dialog closes, not with it: poll up to 1 s.
    result = ""
    waited = 0
    while waited < 20:
        result = infolabel(f"Skin.String({SCRATCHPAD})")
        if result and result != folder:
            break
        if monitor.waitForAbort(0.05):
            return None
        waited += 1

    skin_string(SCRATCHPAD)

    return None if (not result or result == folder) else result


def colorpicker(cfg: dict) -> str | None:
    """
    Show a colour picker dialog and return the selected hex colour string,
    or None if cancelled.
    """
    dlg = Dialog()
    result = dlg.colorpicker(
        cfg.get("heading", ""),
        cfg.get("default", ""),
    )
    return result if result else None


def custom(cfg: dict) -> None:
    """
    Execute a custom Kodi built-in command.
    """
    log.execute(cfg["action"])


def runtime_script(cfg: dict) -> None:
    """
    Run a registered helper action in-process, so session resync can
    follow synchronously. Lazy import avoids a module cycle.
    """
    from resources.lib.script.actions import REGISTRY

    fn = REGISTRY.get(cfg.get("action", ""))
    if fn:
        fn(**cfg.get("kwargs", {}))
    return None


def input(cfg: dict) -> str | None:
    """
    Show a keyboard input dialog and return the entered string, or None if cancelled.
    ``clearable`` first offers None (returns ``""``) above Edit, which fills it in.
    """
    dlg = Dialog()
    default = cfg.get("default", "")
    if cfg.get("clearable"):
        labels = [xbmc.getLocalizedString(231), xbmc.getLocalizedString(21435)]
        idx = dlg.select(cfg["heading"], labels, preselect=1)
        if idx < 1:
            return "" if idx == 0 else None
        default = cfg["current"] or default
    result = dlg.input(cfg.get("heading", ""), default, cfg.get("inputType", 0))
    return result if result != "" else None


def numeric(cfg: dict) -> str | None:
    """
    Show a numeric input dialog and return the entered value as a string,
    or None if cancelled.
    """
    dlg = Dialog()
    result = dlg.numeric(
        cfg.get("numericType", 0),
        cfg.get("heading", ""),
        cfg.get("default", ""),
    )
    return result if result != "" else None


def multiselect(cfg: dict) -> list[int] | None:
    """
    Show a multi-select dialog and return the chosen indexes, or None if cancelled.
    """
    return Dialog().multiselect(
        cfg["heading"],
        cfg["display_items"],
        cfg.get("autoclose", 0),
        cfg.get("preselect", []),
        cfg.get("useDetails", False),
    )


def select(cfg: dict) -> int:
    """
    Show a selection dialog and return the chosen index.
    """
    dlg = Dialog()
    return dlg.select(
        cfg["heading"],
        cfg["display_items"],
        cfg.get("autoclose", -1),
        cfg.get("preselect", 0),
        cfg.get("useDetails", False),
    )
