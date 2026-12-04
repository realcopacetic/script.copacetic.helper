# author: realcopacetic

"""
Game playback for service/player.py: an emulator's display name and system
from the skin's mapping, and a blurred picture of the latest autosave for the OSD.
"""

import os
import re
from pathlib import Path

import xbmcvfs

from resources.lib.art.editor import ImageEditor
from resources.lib.plugin.opts import ArtOpts
from resources.lib.shared.json import JSONHandler
from resources.lib.shared.utilities import (
    BLURS,
    TEMPLATES,
    create_dir,
    infolabel,
    skin_path,
)

EMULATORS = f"{TEMPLATES}/mappings/mappings_emulators.json"
# Kodi keeps saves in a folder per game file, each save with a picture beside it.
SAVES = "special://home/saves/"
# Start of the blur's file name in BLURS; the picture's time follows.
BLUR = "game_"
BLUR_OPTS = ArtOpts.from_params({"background_blur": "true"}, "background")


def emulator_name(addon_name: str) -> str:
    """
    The emulator in a game add-on's name, "Platforms (Emulator)", read as Kodi's
    ParseLibretroName does: first bracket to first; else the whole name.

    :param addon_name: The add-on's name.
    :return: The emulator's name.
    """
    start, end = addon_name.find("("), addon_name.find(")")
    return addon_name[start + 1 : end] if -1 < start < end else addon_name


def identity(client: str, path: str) -> dict[str, str]:
    """
    The game pill's lines: the emulator, and the system the skin's emulators mapping
    gives it, by the file's extension where the emulator plays several.

    :param client: The playing game's add-on id.
    :param path: The playing file.
    :return: player_emulator and player_system; the system empty when unmapped.
    """
    # Empty in a skin without the mapping.
    mapping = JSONHandler(skin_path(EMULATORS)).data
    cores = next(iter(mapping.values()))["emulators"]["metadata"] if mapping else {}
    core = cores.get(client, {})
    extension = os.path.splitext(path)[1][1:].lower()
    return {
        "player_emulator": emulator_name(infolabel(f"System.AddonTitle({client})")),
        "player_system": core.get("extensions", {}).get(extension)
        or core.get("system", ""),
    }


def autosave_blur(editor: ImageEditor, path: str) -> str:
    """
    Blur a game's newest save picture (Kodi autosaves every 10 s of play) into a
    file named by the picture's time: Kodi won't reread a rewritten path.

    :param editor: The artwork editor, for its processor.
    :param path: The playing game's file.
    :return: The blur's path; empty with no picture, or one that can't be read.
    """
    folder = Path(xbmcvfs.translatePath(SAVES), re.split(r"[/\\]", path)[-1])
    try:
        newest = max(folder.glob("*.jpg"), key=os.path.getmtime, default=None)
        if not newest:
            return ""
        stamp = newest.stat().st_mtime_ns
    except OSError:
        # A save deleted between the listing and the read.
        return ""
    blur = Path(BLURS, f"{BLUR}{stamp}.jpg")
    # Already made: the OSD opened again before the next autosave.
    if blur.exists():
        return str(blur)
    # Imported only when a new picture needs blurring.
    from PIL import Image

    from resources.lib.art.io import write_image
    from resources.lib.script.library import remove_textures

    try:
        with Image.open(newest) as image:
            blurred = editor.processor.blur(image, opts=BLUR_OPTS)
    except OSError:
        # Kodi is still writing the picture.
        return ""
    # The decode failed, usually because Kodi is still writing the picture.
    if not blurred:
        return ""
    stale = [str(old) for old in Path(BLURS).glob(f"{BLUR}*.jpg")]
    for old in stale:
        os.remove(old)
    remove_textures(stale)
    create_dir(BLURS)
    write_image(str(blur), blurred["image"], "JPEG", editor.cfg)
    return str(blur)
