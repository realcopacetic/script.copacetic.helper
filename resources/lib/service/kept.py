# author: realcopacetic

"""
The slide kept from the last session, shown before the service's own imports so Home
has its backdrop at once. Imports next to nothing: every start pays for it.
"""

import json
import os

import xbmcvfs
from xbmcgui import Window

KEPT = "special://profile/addon_data/script.copacetic.helper/slide.json"


def show_kept() -> dict | None:
    """
    Publish the kept slide's props, if its files are still there.

    :return: The kept record, None when nothing was shown.
    """
    home = Window(10000)
    try:
        with open(xbmcvfs.translatePath(KEPT), encoding="utf-8") as file:
            kept = json.load(file)
        slide = kept["slide"]
        if not os.path.isfile(xbmcvfs.translatePath(slide["blur"])):
            return None
    except (OSError, ValueError, KeyError):
        return None
    for key in ("fanart", "blur", "darken", "clearlogo", "title"):
        value = slide[key]
        home.setProperty(f"slideshow_{key}", value) if value else home.clearProperty(
            f"slideshow_{key}"
        )
    for key in ("clearlogo", "title"):
        home.clearProperty(f"slideshow_{key}_b")
        home.setProperty(f"slideshow_{key}_a", slide[key] or "")
    home.clearProperty("slideshow_empty")
    home.setProperty("slideshow_slot", "a")
    return kept
