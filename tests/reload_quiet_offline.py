"""
Offline checks for the quiet round a skin reload (shared/utilities.py reload_skin):
reload_skin returns once Kodi has run the builtin queued behind the reload (so long at
most), and a label or condition read waits for its first frames after that; at once
with none set or a moved clock's.
Run from the helper root: python tests/reload_quiet_offline.py
"""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from build_offline import HELPER, install_stubs

STAGE = Path(tempfile.mkdtemp())
install_stubs(HELPER, STAGE, STAGE, verbose=False)
sys.path.insert(0, str(HELPER))

from resources.lib.shared import utilities  # noqa: E402


class QuietTest(unittest.TestCase):
    def setUp(self) -> None:
        self.props, self.now, self.slept, self.loads_at = {}, 1000.0, [], None
        home = mock.Mock(
            getProperty=lambda key: self.props.get(key, ""),
            setProperty=self.props.__setitem__,
            clearProperty=lambda key: self.props.pop(key, None),
        )

        def sleep(seconds: float) -> None:
            self.slept.append(seconds)
            self.now += seconds
            if self.loads_at is not None and self.now >= self.loads_at:
                self.props[utilities.RELOAD_LOADED] = "true"  # Kodi's queued builtin
                self.loads_at = None

        for target, name, value in (
            (utilities, "home", lambda: home),
            (utilities.time, "time", lambda: self.now),
            (utilities.time, "monotonic", lambda: self.now),
            (utilities.time, "sleep", sleep),
            (utilities.xbmc, "getInfoLabel", lambda label: "read"),
            (utilities.xbmc, "getCondVisibility", lambda condition: True),
            (utilities, "_quiet_checked", 0.0),
        ):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def reload(self, loads_after: float | None) -> list:
        """reload_skin with a load that ends after so long (None: never); its builtins."""
        did = []
        self.loads_at = None if loads_after is None else self.now + loads_after
        monitor = mock.Mock(abortRequested=lambda: False)
        with (
            mock.patch.object(utilities.xbmc, "executebuiltin", did.append),
            mock.patch.object(utilities.xbmc, "Monitor", lambda: monitor, create=True),
        ):
            utilities.reload_skin()
        return did

    def test_reads_wait_until_the_skin_has_loaded_and_settled(self) -> None:
        started = self.now
        loaded = f"SetProperty({utilities.RELOAD_LOADED},true,home)"
        self.assertEqual(self.reload(2), ["ReloadSkin()", loaded])  # behind the load
        self.assertAlmostEqual(self.now, started + 2, delta=0.1)
        self.assertEqual(utilities.infolabel("System.Time"), "read")
        self.assertTrue(utilities.condition("true"))
        settled = started + 2 + utilities.RELOAD_SETTLE_SECS
        self.assertAlmostEqual(self.now, settled, delta=0.1)

    def test_a_switch_holds_reads_until_its_question_is_answered(self) -> None:
        answered = self.now + 6  # the load takes 1 s; Yes comes 5 s after it
        self.loads_at = self.now + 1

        def dialog() -> int:
            if self.now < answered:
                return utilities.YESNO_DIALOG
            self.loads_at = answered + 1  # Yes loads Home again
            return utilities.NO_DIALOG

        monitor = mock.Mock(abortRequested=lambda: False)
        with (
            mock.patch.object(utilities.xbmc, "executebuiltin"),
            mock.patch.object(utilities.xbmc, "Monitor", lambda: monitor, create=True),
            mock.patch.object(utilities, "getCurrentWindowDialogId", dialog),
        ):
            utilities.settle_switch()
        self.assertAlmostEqual(self.now, answered + 1, delta=0.3)
        self.assertEqual(utilities.infolabel("System.Time"), "read")
        settled = answered + 1 + utilities.RELOAD_SETTLE_SECS
        self.assertAlmostEqual(self.now, settled, delta=0.3)

    def test_a_load_that_never_ends_is_waited_for_so_long(self) -> None:
        started = self.now
        self.reload(None)
        self.assertAlmostEqual(
            self.now, started + utilities.RELOAD_QUIET_SECS, delta=0.1
        )

    def test_no_reload_no_wait(self) -> None:
        utilities.infolabel("System.Time")
        self.props[utilities.RELOAD_QUIET] = str(self.now + 3600)  # a moved clock
        self.now += 1
        utilities.infolabel("System.Time")
        self.assertEqual(self.slept, [])


if __name__ == "__main__":
    unittest.main()
