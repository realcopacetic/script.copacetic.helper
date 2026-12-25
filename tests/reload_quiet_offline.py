"""
Offline checks for the quiet round a skin reload (shared/utilities.py quiet_reload):
a label or condition read waits until the time quiet_reload wrote on Home has passed,
reads at once with none set, and ignores a time further off than the quiet lasts.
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

    def test_reads_wait_out_a_reload(self) -> None:
        utilities.quiet_reload()
        self.assertEqual(utilities.infolabel("System.Time"), "read")
        self.assertAlmostEqual(sum(self.slept), utilities.RELOAD_QUIET_SECS)
        self.slept.clear()
        utilities.quiet_reload()
        self.now += 1  # past the 50 ms between looks
        self.assertTrue(utilities.condition("true"))
        self.assertAlmostEqual(sum(self.slept), utilities.RELOAD_QUIET_SECS - 1)

    def test_no_reload_no_wait(self) -> None:
        utilities.infolabel("System.Time")
        self.props[utilities.RELOAD_QUIET] = str(self.now + 3600)  # a moved clock
        self.now += 1
        utilities.infolabel("System.Time")
        self.assertEqual(self.slept, [])


if __name__ == "__main__":
    unittest.main()
