"""
Offline checks for the end of an info hop (script/actions.py _show_info) with Home's
properties faked: a hop Kodi declines clears info_hop, a reopen of the same item
(trailer_return, info_swap's fallback) too, by the info_stamp the dialog's onload
flips; an open that a newer hop closed leaves that hop's info_hop; a skin with no
stamp is judged by info_current as before. Run from the helper root:
python tests/info_hop_offline.py
"""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from build_offline import HELPER, install_stubs

STAGE = Path(tempfile.mkdtemp())
install_stubs(HELPER, STAGE, STAGE, verbose=False)
vars(sys.modules["xbmc"]).update(  # imported names; a test that calls one patches it
    Monitor=None,
    getCacheThumbName=None,
    getLocalizedString=None,
    AudioStreamDetail=None,
    SubtitleStreamDetail=None,
    VideoStreamDetail=None,
)
sys.modules["xbmcplugin"].SORT_METHOD_LASTPLAYED = 0
sys.path.insert(0, str(HELPER))

from resources.lib.script import actions  # noqa: E402

PROPERTY = "Window(home).Property("
MOVIE = "movie:7"


class InfoHopTest(unittest.TestCase):
    """Home's properties in self.props; Dialog().info() runs self.kodi(key)."""

    def hop(self, action, opens, newer_hop=False, stamp=True, **props):
        """
        Run action with Kodi opening the item or not; newer_hop has another hop
        close the opened dialog. Returns info_hop once the action is done.
        """
        self.props = {"info_current": MOVIE} | props
        if stamp:
            self.props.setdefault("info_stamp", "1")

        def info(item):
            if not opens:
                return
            # The onload's rows, as the skin's atr_infoscreen_loads.
            self.props["info_current"] = item
            if stamp:
                flip = "2" if self.props.get("info_stamp") == "1" else "1"
                self.props["info_stamp"] = flip
            self.props["info_hop"] = ""
            if newer_hop:
                self.props["info_hop"] = "forward"

        for target, name, value in (
            (
                actions,
                "infolabel",
                lambda label: self.props.get(label[len(PROPERTY) : -1], ""),
            ),
            (
                actions,
                "window_property",
                lambda key, value="": self.props.update({key: value or ""}),
            ),
            (actions, "condition", lambda expression: False),
            (actions, "_info_item", lambda key: key if "movie" in key else None),
            (actions.xbmcgui, "Dialog", lambda: mock.Mock(info=info)),
        ):
            patcher = mock.patch.object(target, name, value, create=True)
            patcher.start()
            self.addCleanup(patcher.stop)
        action()
        return self.props.get("info_hop", "")

    def trailer_return(self, **kwargs):
        """trailer_return reopening the dialog's own item after full screen."""
        return self.hop(
            actions.trailer_return,
            trailer_return=MOVIE,
            info_hop="fullscreen",
            **kwargs,
        )

    def test_declined_reopen_after_full_screen_ends_the_hop(self):
        self.assertEqual(self.trailer_return(opens=False), "")

    def test_reopen_after_full_screen_closed_by_a_newer_hop_keeps_it(self):
        self.assertEqual(self.trailer_return(opens=True, newer_hop=True), "forward")

    def test_declined_swap_fallback_ends_the_hop(self):
        # A season swapped in can't be opened: the dialog's own item reopens.
        swap = lambda: actions.info_swap("season:3")
        self.assertEqual(self.hop(swap, opens=False, info_hop="forward"), "")

    def test_swap_fallback_closed_by_a_newer_hop_keeps_it(self):
        swap = lambda: actions.info_swap("season:3")
        got = self.hop(swap, opens=True, newer_hop=True, info_hop="forward")
        self.assertEqual(got, "forward")

    def test_declined_forward_hop_ends_the_hop(self):
        info = lambda: actions.info("movie", "8")
        self.assertEqual(self.hop(info, opens=False, info_hop="forward"), "")

    def test_forward_hop_closed_by_a_newer_hop_keeps_it(self):
        info = lambda: actions.info("movie", "8")
        got = self.hop(info, opens=True, newer_hop=True, info_hop="forward")
        self.assertEqual(got, "forward")

    def test_no_stamp_declined_forward_hop_ends_the_hop(self):
        info = lambda: actions.info("movie", "8")
        got = self.hop(info, opens=False, stamp=False, info_hop="forward")
        self.assertEqual(got, "")

    def test_no_stamp_reopen_closed_by_a_newer_hop_keeps_it(self):
        got = self.trailer_return(opens=True, newer_hop=True, stamp=False)
        self.assertEqual(got, "forward")


if __name__ == "__main__":
    unittest.main()
