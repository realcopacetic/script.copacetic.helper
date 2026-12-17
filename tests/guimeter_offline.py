"""
shared/guimeter.py with Kodi stubbed: install swaps in metered getCondVisibility,
window ids and Window, a name imported after install binds the metered one, each
thread keeps its own counts, take() reports and resets, only a control's locking
setters count, and a call past SLOW_MS is named with its first argument. Run from the helper root: python tests/guimeter_offline.py
"""

import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import MagicMock

from build_offline import HELPER, install_stubs

STAGE = Path(tempfile.mkdtemp())
install_stubs(HELPER, STAGE, STAGE, verbose=False)
sys.path.insert(0, str(HELPER))

import xbmc
import xbmcgui

control = MagicMock()


def getCondVisibility(condition: str) -> bool:
    """Kodi's, named as the real one is."""
    return True


xbmc.getCondVisibility = getCondVisibility
xbmcgui.getCurrentWindowId = lambda: 10000
xbmcgui.getCurrentWindowDialogId = lambda: 9999
xbmcgui.Window = lambda *args: MagicMock(getControl=lambda i: control)

from resources.lib.shared import guimeter

unmetered = xbmcgui.Window
guimeter.debug_logging = lambda: False
guimeter.install()  # debug logging off: nothing swapped
assert xbmcgui.Window is unmetered
guimeter.debug_logging = lambda: True
guimeter.install()
guimeter.install()  # twice: still one layer


class GuiMeter(unittest.TestCase):
    def setUp(self) -> None:
        guimeter.take()

    def test_counts_and_resets(self) -> None:
        from xbmcgui import Window

        self.assertTrue(xbmc.getCondVisibility("Player.HasAudio"))
        window = Window(10000)
        window.setProperty("a", "1")
        window.getProperty("a")
        window.getControl(5).setHeight(10)
        window.getControl(5).setLabel("x")  # posts a message: not counted
        self.assertEqual(xbmcgui.getCurrentWindowId(), 10000)
        line = guimeter.take()
        self.assertTrue(line.startswith("GUI locks: 2 door ("), line)
        self.assertIn(", 5 gfx (", line)
        self.assertEqual(guimeter.take(), "0 GUI-locked calls")
        control.setLabel.assert_called_once_with("x")

    def test_threads_apart(self) -> None:
        seen = []
        thread = threading.Thread(
            target=lambda: (xbmc.getCondVisibility("x"), seen.append(guimeter.take()))
        )
        thread.start()
        thread.join()
        self.assertTrue(seen[0].startswith("GUI locks: 1 door"))
        self.assertEqual(guimeter.take(), "0 GUI-locked calls")

    def test_a_slow_call_is_named(self) -> None:
        guimeter.SLOW_MS = 0
        try:
            xbmc.getCondVisibility("Container.Scrolling")
        finally:
            guimeter.SLOW_MS = 20
        self.assertIn("[slow: getCondVisibility(Container.Scrolling) ", guimeter.take())


if __name__ == "__main__":
    unittest.main()
