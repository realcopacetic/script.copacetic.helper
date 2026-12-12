"""
Offline checks for when_settled (script/actions.py, shared/settle.py), with Kodi
stubbed: the builtins run in order once every condition has held for four polls (2 s),
and not before; a build (helper_building, the service's) or reload, a clash check, the
helper not yet active, a dialog over Home or the skin's own quiet condition restarts
the count; when, read once settled, runs nothing if false; a later call takes over and
the earlier one stops without running; leaving the skin or Kodi exiting runs nothing;
the guard is cleared when the call ends, unless another call holds it.
Run from the helper root: python tests/settle_offline.py
"""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from build_offline import HELPER, install_stubs

STAGE = Path(tempfile.mkdtemp())
install_stubs(HELPER, STAGE, STAGE, verbose=False)
xbmc = sys.modules["xbmc"]
sys.path.insert(0, str(HELPER))

from resources.lib.script import actions  # noqa: E402
from resources.lib.service import clashes  # noqa: E402
from resources.lib.shared import settle  # noqa: E402

THEN = "SetProperty(x,1,home)|ActivateWindow(skinsettings)"
SPLASH = "String.IsEmpty(Window(home).Property(splash))"
DUE = "!String.IsEmpty(Window(home).Property(setup_due))"
QUIET = [
    "Window.IsActive(home)",
    "!System.HasActiveModalDialog",
    "!System.ScreenSaverActive",
    clashes.ACTIVE,
    "String.IsEmpty(Window(home).Property(helper_reloading))",
    "String.IsEmpty(Window(home).Property(helper_building))",
    f"String.IsEmpty(Window(home).Property({clashes.ASKING}))",
]


class WhenSettled(unittest.TestCase):
    def setUp(self):
        self.true = set(QUIET)
        self.skin = "skin.test"
        self.ran = []
        self.polls = 0
        self.on_poll = {}  # poll number: a change made as that poll's wait ends
        self.abort_at = None
        xbmc.getSkinDir = lambda: self.skin
        xbmc.Monitor = type(
            "Monitor", (), {"waitForAbort": lambda monitor, secs: self.wait(secs)}
        )
        for target, name, value in (
            (actions, "condition", self.condition),
            (actions.log, "execute", self.ran.append),
        ):
            patcher = patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.home = actions.home()
        self.home.clearProperty(actions.WHEN_SETTLED)

    def wait(self, secs: float) -> bool:
        """One poll's wait: runs any change due, True once Kodi exits."""
        self.assertEqual(secs, 0.5)
        self.polls += 1
        self.on_poll.pop(self.polls, lambda: None)()
        return self.polls == self.abort_at

    def condition(self, text: str) -> bool:
        """Each part of a + condition true when listed."""
        return all(part in self.true for part in text.split(" + "))

    def test_runs_in_order_after_four_quiet_polls(self):
        actions.when_settled(then=THEN)
        self.assertEqual(self.ran, THEN.split("|"))
        self.assertEqual(self.polls, 4)
        self.assertEqual(self.home.getProperty(actions.WHEN_SETTLED), "")

    def test_anything_under_way_restarts_the_count(self):
        for part in QUIET:
            with self.subTest(part):
                self.ran.clear()
                self.polls = 0
                self.on_poll = {
                    2: lambda part=part: self.true.discard(part),
                    3: lambda part=part: self.true.add(part),
                }
                actions.when_settled(then=THEN)
                # Poll 2 isn't quiet: polls 3 to 6 are.
                self.assertEqual((self.polls, len(self.ran)), (6, 2))

    def test_the_skins_quiet_condition_restarts_the_count_too(self):
        self.true |= {f"[{SPLASH}]", DUE}
        self.on_poll = {
            2: lambda: self.true.discard(f"[{SPLASH}]"),
            3: lambda: self.true.add(f"[{SPLASH}]"),
        }
        actions.when_settled(then=THEN, when=DUE, quiet=SPLASH)
        self.assertEqual((self.polls, self.ran), (6, THEN.split("|")))

    def test_when_false_once_settled_runs_nothing(self):
        actions.when_settled(then=THEN, when=DUE)
        self.assertEqual((self.polls, self.ran), (4, []))
        self.assertEqual(self.home.getProperty(actions.WHEN_SETTLED), "")

    def test_a_later_call_takes_over_and_the_earlier_runs_nothing(self):
        self.on_poll = {2: lambda: self.home.setProperty(actions.WHEN_SETTLED, "new")}
        actions.when_settled(then=THEN)
        self.assertEqual(self.ran, [])
        self.assertEqual(self.home.getProperty(actions.WHEN_SETTLED), "new")

    def test_leaving_the_skin_runs_nothing(self):
        self.on_poll = {2: lambda: setattr(self, "skin", "skin.other")}
        actions.when_settled(then=THEN)
        self.assertEqual(self.ran, [])
        self.assertEqual(self.home.getProperty(actions.WHEN_SETTLED), "")

    def test_kodi_exiting_runs_nothing(self):
        self.abort_at = 3
        actions.when_settled(then=THEN)
        self.assertEqual((self.ran, self.polls), ([], 3))

    def test_the_clash_check_shares_the_wait(self):
        self.assertIs(clashes.SETTLED, settle.SETTLED)
        self.assertTrue(settle.settled(lambda: True, lambda: True) and self.polls == 4)


if __name__ == "__main__":
    unittest.main()
