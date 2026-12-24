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
PROPS = (
    "slideshow_fanart",
    "slideshow_blur",
    "slideshow_clearlogo",
    "slideshow_title",
    "slideshow_darken",
    "slideshow_slot",
    "slideshow_clearlogo_a",
    "slideshow_title_a",
    "slideshow_clearlogo_b",
    "slideshow_title_b",
    "slideshow_empty",
)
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
    # Rows wait for the service from here (plugin/ask.py).
    home.setProperty("helper_starting", "true")
    # A stopped service leaves its address behind, and maybe another profile's slide.
    home.clearProperty("helper_rows")
    for key in PROPS:
        home.clearProperty(key)
    try:
        with open(xbmcvfs.translatePath(KEPT), encoding="utf-8") as file:
            kept = json.load(file)
        slide = kept["slide"]
        # After an update a build may be due, and its dots go up before any slide.
        if kept["build"] != build_marks(kept["outputs"]) or not os.path.isfile(
            xbmcvfs.translatePath(slide["blur"])
        ):
            return None
        for key in ("fanart", "blur", "darken", "clearlogo", "title"):
            home.setProperty(f"slideshow_{key}", slide.get(key) or "")
        for key in ("clearlogo", "title"):
            home.setProperty(f"slideshow_{key}_a", slide.get(key) or "")
        home.setProperty("slideshow_slot", "a")
    except FileNotFoundError:
        return None
    except Exception:
        # A damaged file must not cost the session its service.
        import traceback

        xbmc.log(f"{__name__} → {traceback.format_exc()}", xbmc.LOGERROR)
        return None
    return kept
