"""
Offline checks for rows filled by the service (service/rows.py) and the plugin call's
ask (plugin/ask.py), over a real local socket: the row gets its own handle; an info
outside ROWS, a wrong key, a failing handler, no service or a stopped or silent one
leave the call to its own handler; a stuck row holds up no other, nor a call Kodi ends.
Run from the helper root:
python tests/rows_offline.py
"""

import socket
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from build_offline import HELPER, install_stubs

STAGE = Path(tempfile.mkdtemp())
install_stubs(HELPER, STAGE, STAGE, verbose=False)
vars(sys.modules["xbmc"]).update(
    Monitor=None,
    getCacheThumbName=None,
    getLocalizedString=None,
    AudioStreamDetail=None,
    SubtitleStreamDetail=None,
    VideoStreamDetail=None,
)
sys.modules["xbmcplugin"].SORT_METHOD_LASTPLAYED = 0
sys.path.insert(0, str(HELPER))

from resources.lib.plugin import ask  # noqa: E402
from resources.lib.service import rows  # noqa: E402
from resources.lib.shared.utilities import plugin_handle  # noqa: E402

URL = "plugin://script.copacetic.helper/"


class RowsTest(unittest.TestCase):
    """self.filled: (handle, items) given to Kodi; self.handlers: info to handler."""

    def setUp(self):
        self.home, self.filled, self.handlers = {}, [], {}
        self.ending = False
        window = mock.Mock(getProperty=lambda key: self.home.get(key, ""))
        monitor = mock.Mock(
            abortRequested=lambda: self.ending, waitForAbort=lambda secs: self.ending
        )
        for target, name, value in (
            (ask, "Window", lambda window_id: window),
            (ask, "Monitor", lambda: monitor),
            (
                rows,
                "window_property",
                lambda key, value="": self.home.update({key: value}),
            ),
            (rows, "hand_back", lambda *row: self.filled.append(row)),
            (rows, "info_handler", lambda p, query: self.handlers[p["info"]]),
        ):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.server = rows.RowServer()
        self.addCleanup(lambda: self.server.stop())

    def call(self, handle, query):
        """One plugin call's filled()."""
        with mock.patch.object(sys, "argv", [URL, str(handle), query]):
            return ask.filled()

    def test_filled_with_its_own_handle(self):
        self.handlers["next_up"] = lambda: [plugin_handle()]
        self.assertTrue(self.call(7, "?info=next_up&limit=5"))
        self.assertTrue(self.call(8, "?info=next_up"))
        self.assertEqual(self.filled, [(7, [7]), (8, [8])])

    def test_empty_row(self):
        self.handlers["cast"] = lambda: None
        self.assertTrue(self.call(1, "?info=cast"))
        self.assertEqual(self.filled, [(1, [])])

    def test_left_to_the_call(self):
        self.handlers["cast"] = mock.Mock(side_effect=ValueError)
        self.assertFalse(self.call(1, "?info=cast"))
        self.assertFalse(self.call(2, "?info=artwork"))
        self.assertFalse(self.call(3, ""))
        self.home[ask.ROWS_PROPERTY] = f"{self.server.port}:wrong"
        self.assertFalse(self.call(4, "?info=cast"))
        self.assertEqual(self.filled, [])

    def test_a_call_during_a_start_waits_for_the_service(self):
        self.handlers["next_up"] = lambda: []
        address = self.home.pop(ask.ROWS_PROPERTY)
        self.home[ask.STARTING_PROPERTY] = "true"
        turns = []

        def wait(secs):
            turns.append(secs)
            if len(turns) == 3:
                self.home[ask.ROWS_PROPERTY] = address
            return self.ending

        with mock.patch.object(ask, "Monitor") as kodi:
            kodi().waitForAbort = wait
            kodi().abortRequested = lambda: False
            self.assertTrue(self.call(7, "?info=next_up"))
        self.assertEqual((len(turns), len(self.filled)), (3, 1))

    def test_kodi_stopping_during_a_start_runs_nothing(self):
        self.home.pop(ask.ROWS_PROPERTY)
        self.home[ask.STARTING_PROPERTY] = "true"
        self.ending = True
        self.assertTrue(self.call(7, "?info=next_up"))
        self.assertEqual(self.filled, [])

    def test_no_service(self):
        self.server.stop()
        time.sleep(0.1)
        self.assertFalse(self.call(1, "?info=cast"))
        self.home.clear()
        self.assertFalse(self.call(1, "?info=cast"))

    def test_silent_service(self):
        with socket.create_server(("127.0.0.1", 0)) as door:
            self.home[ask.ROWS_PROPERTY] = f"{door.getsockname()[1]}:x"
            with mock.patch.object(ask, "READY_SECS", 0.1):
                self.assertFalse(self.call(1, "?info=cast"))

    def test_service_gone_midway(self):
        def die(*args):
            raise SystemExit  # Kodi's kill, which no except Exception takes

        self.handlers["cast"] = die
        self.assertFalse(self.call(1, "?info=cast"))
        self.handlers["cast"] = lambda: setattr(self, "ending", True) or die()
        self.assertTrue(self.call(2, "?info=cast"))

    def test_stuck_row(self):
        gate = threading.Event()
        self.addCleanup(gate.set)
        self.handlers |= {"cast": lambda: gate.wait(20), "next_up": lambda: []}
        with mock.patch.object(sys, "argv", [URL, "1", "?info=cast"]):
            stuck = threading.Thread(target=ask.filled, daemon=True)
            stuck.start()
            time.sleep(0.1)
        self.assertTrue(self.call(2, "?info=next_up"))
        self.assertEqual(self.filled, [(2, [])])
        self.ending = True
        stuck.join(1)
        self.assertFalse(stuck.is_alive())


if __name__ == "__main__":
    unittest.main()
