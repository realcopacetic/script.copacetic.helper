"""
Offline checks for the GUI's scale (service/gui_scale.py): skin zoom, calibration of
the screen's own mode and not of others, a limited GUI size, Apple, no file yet and
one half written.
Run from the helper root: python tests/gui_scale_offline.py
"""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from xml.etree.ElementTree import ParseError

from build_offline import HELPER, install_stubs

STAGE = Path(tempfile.mkdtemp())
install_stubs(HELPER, STAGE, STAGE, verbose=False)
FILE = STAGE / "guisettings.xml"
sys.modules["xbmcvfs"].translatePath = lambda path: str(FILE)
vars(sys.modules["xbmcgui"]).update(
    getScreenWidth=lambda: 1920, getScreenHeight=lambda: 1080
)
sys.path.insert(0, str(HELPER))

from resources.lib.service import gui_scale  # noqa: E402


def mode(name: str, *sides: int) -> str:
    """One saved mode: its name, then left, top, right and bottom."""
    names = ("left", "top", "right", "bottom")
    edges = "".join(f"<{n}>{side}</{n}>" for n, side in zip(names, sides))
    return (
        f"<resolution><description>{name}</description>"
        f"<overscan>{edges}</overscan></resolution>"
    )


class GuiScale(unittest.TestCase):
    """unscaled() on settings as Kodi saves them."""

    HD, UHD = "HDMI-1: 1920x1080 @ 60.00Hz", "3840x2160 @ 60.00 - Full Screen"

    def read(self, *modes: str, zoom: int = 0, now: str = HD, apple: bool = False):
        """Save the settings, then ask with the screen in mode ``now``."""
        FILE.write_text(
            f'<settings><setting id="lookandfeel.skinzoom">{zoom}</setting>'
            f"<resolutions>{''.join(modes)}</resolutions></settings>"
        )
        with patch.object(gui_scale, "condition", lambda text: apple):
            return gui_scale.unscaled(now)

    def test_plain(self):
        self.assertTrue(self.read())
        self.assertTrue(self.read(mode(self.HD, 0, 0, 1920, 1080)))

    def test_zoom(self):
        self.assertFalse(self.read(zoom=-4))
        self.assertFalse(self.read(zoom=2))

    def test_calibrated(self):
        for sides in ((20, 0, 1920, 1080), (0, 9, 1920, 1080), (0, 0, 1900, 1070)):
            self.assertFalse(self.read(mode(self.HD, *sides)))
            self.assertFalse(self.read(mode(self.HD.upper(), *sides)))

    def test_other_mode(self):
        saved = mode(self.HD, 20, 10, 1900, 1070)
        self.assertTrue(self.read(saved, now=self.UHD))
        self.assertTrue(self.read(saved, now=self.HD.replace("60", "50")))

    def test_limited_gui(self):
        self.assertTrue(self.read(mode(self.UHD, 0, 0, 1920, 1080), now=self.UHD))
        self.assertFalse(self.read(mode(self.UHD, 0, 0, 3840, 2160), now=self.UHD))

    def test_size_it_was_calibrated_at(self):
        saved = mode(self.HD, 0, 0, 1280, 720)
        self.assertFalse(self.read(saved))
        size = "<guiwidth>1280</guiwidth><guiheight>720</guiheight><overscan>"
        self.assertTrue(self.read(saved.replace("<overscan>", size)))

    def test_apple(self):
        self.assertFalse(self.read(apple=True))

    def test_file(self):
        FILE.unlink(missing_ok=True)
        with (
            patch.object(gui_scale, "condition", lambda text: False),
            patch.object(gui_scale, "infolabel", lambda label: label),
        ):
            self.assertEqual(gui_scale.state(), ("System.ScreenMode", 0, 0))
            self.assertTrue(gui_scale.unscaled(self.HD))
            FILE.write_text("<settings><resolu")
            self.assertEqual(gui_scale.state()[2], 17)
            self.assertRaises(ParseError, gui_scale.unscaled, self.HD)


if __name__ == "__main__":
    unittest.main()
