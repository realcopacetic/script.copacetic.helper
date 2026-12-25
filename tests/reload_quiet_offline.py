"""
Offline checks for the quiet round a skin reload (shared/utilities.py reload_skin):
a label or condition read waits until Kodi has run the clear queued behind the reload,
then for its first frames; so long at most; at once with none set or a moved clock's.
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
        self.props, self.now, self.slept = {}, 1000.0, []
        home = mock.Mock(
            getProperty=lambda key: self.props.get(key, ""),
            setProperty=self.props.__setitem__,
        )

        def sleep(seconds: float) -> None:
            self.slept.append(seconds)
            self.now += seconds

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

    def test_reads_wait_until_the_skin_has_loaded_and_settled(self) -> None:
        did = []
        with mock.patch.object(utilities.xbmc, "executebuiltin", did.append):
            utilities.reload_skin()
        cleared = f"ClearProperty({utilities.RELOAD_QUIET},home)"
        self.assertEqual(did, ["ReloadSkin()", cleared])  # cleared behind the load
        loaded = self.now + 2

        def sleep(seconds: float) -> None:
            self.now += seconds
            if self.now >= loaded:
                self.props.pop(utilities.RELOAD_QUIET, None)  # Kodi runs the clear

        with mock.patch.object(utilities.time, "sleep", sleep):
            self.assertEqual(utilities.infolabel("System.Time"), "read")
        self.assertAlmostEqual(self.now, loaded + utilities.RELOAD_SETTLE_SECS, 1)

    def test_a_load_that_never_ends_is_waited_for_so_long(self) -> None:
        with mock.patch.object(utilities.xbmc, "executebuiltin"):
            utilities.reload_skin()
        self.assertTrue(utilities.condition("true"))
        waited = utilities.RELOAD_QUIET_SECS + utilities.RELOAD_SETTLE_SECS
        self.assertAlmostEqual(sum(self.slept), waited, delta=0.1)

    def test_no_reload_no_wait(self) -> None:
        utilities.infolabel("System.Time")
        self.props[utilities.RELOAD_QUIET] = str(self.now + 3600)  # a moved clock
        self.now += 1
        utilities.infolabel("System.Time")
        self.assertEqual(self.slept, [])


if __name__ == "__main__":
    unittest.main()
