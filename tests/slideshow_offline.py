"""
Offline checks for the background slideshow's rests (resources/lib/art/slideshow.py),
Kodi's conditions read from the active windows: a due slide waits under each of Kodi's
full-screen windows (video, game, visualisation, picture slideshow) and the skin's
hold; new darken params redarken the shown slide under a visualisation, whose blur
shows, but wait under the other full-screen windows, which show no slide.
Run from the helper root: python tests/slideshow_offline.py
"""

import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from build_offline import HELPER, install_stubs

STAGE = Path(tempfile.mkdtemp())
install_stubs(HELPER, STAGE, STAGE, verbose=False)
sys.path.insert(0, str(HELPER))

from resources.lib.art import slideshow  # noqa: E402

WINDOWS = ("fullscreenvideo", "fullscreengame", "visualisation", "slideshow")
PARAMS = "Window(home).Property(slideshow_artwork_params)"


def evaluate(text: str, active: set, hold: bool) -> bool:
    """Read a condition of window tests, a hold test, !, +, | and [ ] as Kodi does."""
    text = re.sub(
        r"Window\.IsActive\((\w+)\)", lambda m: str(m[1] in active), text
    ).replace("!String.IsEmpty(Window(home).Property(slideshow_hold))", str(hold))
    text = text.replace("!", " not ").replace("+", " and ").replace("|", " or ")
    return eval(text.replace("[", "(").replace("]", ")"))


class Rests(unittest.TestCase):
    def setUp(self):
        self.active, self.hold = set(), False
        self.labels = {PARAMS: "darken=1"}
        with patch.object(slideshow, "ImageEditor"):
            self.show = slideshow.Slideshow()
        self.show._config, self.show.profile = Mock(return_value="global"), "global"
        self.show._advance, self.show._redarken = Mock(), Mock()
        for name, value in (
            ("condition", lambda text: evaluate(text, self.active, self.hold)),
            ("infolabel", lambda label: self.labels.get(label, "")),
        ):
            patcher = patch.object(slideshow, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_a_due_slide_shows_on_the_skin(self):
        self.show.tick()
        self.show._advance.assert_called_once_with("darken=1")

    def test_a_due_slide_waits_under_each_full_screen_window_and_a_hold(self):
        for window in WINDOWS:
            with self.subTest(window):
                self.active = {window}
                self.show.tick()
        self.active, self.hold = set(), True
        self.show.tick()
        self.show._advance.assert_not_called()

    def test_new_params_redarken_only_under_the_visualisation(self):
        self.show.next_slide_at = float("inf")  # not due
        self.show.shown, self.show.query = "fanart.jpg", "darken=0"
        for window in WINDOWS:
            with self.subTest(window):
                self.active = {window}
                self.show._redarken.reset_mock()
                self.show.tick()
                if window == "visualisation":
                    self.show._redarken.assert_called_once_with("darken=1")
                else:
                    self.show._redarken.assert_not_called()


if __name__ == "__main__":
    unittest.main()
