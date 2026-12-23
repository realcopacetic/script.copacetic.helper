# author: realcopacetic

"""
Whether Kodi draws the GUI at exactly the screen's size, for service/monitor.py: no
skin zoom and no screen calibration, which Kodi gives skins and add-ons no way to ask.
"""

import os
import xml.etree.ElementTree as ET

import xbmcgui
import xbmcvfs

from resources.lib.shared.utilities import condition, infolabel, to_int

SETTINGS = "special://profile/guisettings.xml"
# These move the GUI clear of a notch, in no setting an add-on can read.
APPLE = "System.Platform.IOS | System.Platform.OSX"


def state() -> tuple[str, int, int]:
    """
    What the answer rests on. Kodi saves its settings on leaving a settings page or
    Screen calibration, but not as it changes the screen's mode.

    :return: The screen's mode, and the saved file's time and size, 0 before the first.
    """
    mode = infolabel("System.ScreenMode")
    try:
        stat = os.stat(xbmcvfs.translatePath(SETTINGS))
    except FileNotFoundError:
        return mode, 0, 0
    return mode, stat.st_mtime_ns, stat.st_size


def unscaled(screen_mode: str) -> bool:
    """
    Read Kodi's saved skin zoom and the mode's calibration. Raises ParseError while
    Kodi is writing the file.

    :param screen_mode: The mode's name, as saved with its calibration.
    :return: True if the GUI fills the screen exactly; False on Apple's Macs and phones.
    """
    if condition(APPLE):
        return False
    path = xbmcvfs.translatePath(SETTINGS)
    if not os.path.exists(path):
        return True
    root = ET.parse(path).getroot()
    if to_int(root.findtext("setting[@id='lookandfeel.skinzoom']")):
        return False
    for mode in root.iterfind("resolutions/resolution"):
        if mode.findtext("description", "").lower() != screen_mode.lower():
            continue
        # The GUI's size when calibrated, which Kodi 21 doesn't save.
        width = to_int(mode.findtext("guiwidth")) or xbmcgui.getScreenWidth()
        height = to_int(mode.findtext("guiheight")) or xbmcgui.getScreenHeight()
        edges = [
            to_int(mode.findtext(f"overscan/{side}"))
            for side in ("left", "top", "right", "bottom")
        ]
        return edges == [0, 0, width, height]
    return True
