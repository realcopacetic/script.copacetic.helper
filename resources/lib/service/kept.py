# author: realcopacetic

"""
The slide kept from the last session, shown before the service's own imports so Home
has its backdrop at once. Imports next to nothing: every start pays for it.
"""

import json
import os

import xbmc
import xbmcvfs
from xbmcgui import Window

KEPT = "special://profile/addon_data/script.copacetic.helper/slide.json"
# Kodi writes both anew with every install.
INSTALLS = (
    "special://skin/addon.xml",
    "special://home/addons/script.copacetic.helper/addon.xml",
)


def build_marks(outputs: list[str]) -> list:
    """
    What a build depends on, cheaply: the skin, both installs and the built files. Not
    the versions, which a test zip leaves as they were.

    :param outputs: The built files' paths.
    :return: A list JSON gives back unchanged.
    """
    marks = [xbmc.getSkinDir()]
    for path in (*INSTALLS, *outputs):
        stat = os.stat(xbmcvfs.translatePath(path))
        marks.append([stat.st_size, stat.st_mtime_ns])
    return marks


def show_kept() -> dict | None:
    """
    Publish the kept slide's props, if its files are still there.

    :return: The kept record, None when nothing was shown.
    """
    home = Window(10000)
    # A stopped service leaves its address behind.
    home.clearProperty("helper_rows")
    # Rows wait for the service from here (plugin/ask.py).
    home.setProperty("helper_starting", "true")
    try:
        with open(xbmcvfs.translatePath(KEPT), encoding="utf-8") as file:
            kept = json.load(file)
        slide = kept["slide"]
        # After an update a build may be due, and its dots go up before any slide.
        if kept["build"] != build_marks(kept["outputs"]) or not os.path.isfile(
            xbmcvfs.translatePath(slide["blur"])
        ):
            return None
    except (OSError, ValueError, KeyError, TypeError, RuntimeError):
        return None
    for key in ("fanart", "blur", "darken", "clearlogo", "title"):
        home.setProperty(f"slideshow_{key}", slide.get(key) or "")
    for key in ("clearlogo", "title"):
        home.clearProperty(f"slideshow_{key}_b")
        home.setProperty(f"slideshow_{key}_a", slide.get(key) or "")
    home.clearProperty("slideshow_empty")
    home.setProperty("slideshow_slot", "a")
    return kept
