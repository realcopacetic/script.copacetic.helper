"""
Offline checks for a trailer's landing (service/player.py PlayerMonitor._land) with
Home's properties faked: a landing nobody waits for is stopped, a stale one parked,
one with a newer request behind it paused while that starts; only a true
trailer_fullscreen goes full screen, any other value plays in its viewport, zoomed;
a sleep cancels a pending request, and a wake stops the trailer it replays.
Run from the helper root: python tests/trailer_land_offline.py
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
    Player=object,
    InfoTagVideo=None,
    Monitor=None,
    getLocalizedString=None,
    VideoStreamDetail=None,
    AudioStreamDetail=None,
    SubtitleStreamDetail=None,
    getCacheThumbName=None,
)
sys.modules["xbmcplugin"].SORT_METHOD_LASTPLAYED = 0
sys.path.insert(0, str(HELPER))

from resources.lib.service import player  # noqa: E402

PROPERTY = "Window(home).Property("


class LandTest(unittest.TestCase):
    """Home's properties in self.props; what the landing did in self.did."""

    def land(self, path="heat.mp4", stale=False, **props):
        """Land path with these trailer_* properties; the steps taken, in order."""
        self.props = {"trailer_flight": path, "trailer_request": path} | props
        did = []
        monitor = object.__new__(player.PlayerMonitor)
        monitor._resume_waiting = True
        monitor.zoom = mock.Mock(apply_zoom_if_needed=lambda: did.append("zoom"))
        for target, name, value in (
            (
                player,
                "infolabel",
                lambda label: self.props.get(label[len(PROPERTY) : -1], ""),
            ),
            (
                player,
                "window_property",
                lambda key, value="": self.props.update({key: value}),
            ),
            (player.log, "execute", did.append),
            (player, "start_flight", lambda waiting: did.append(f"start {waiting}")),
            (player, "enter_fullscreen", lambda: did.append("fullscreen")),
            (monitor, "_trailer_is_stale", lambda: stale),
            (monitor, "_pause_session", lambda: did.append("pause")),
        ):
            patcher = mock.patch.object(target, name, value, create=True)
            patcher.start()
            self.addCleanup(patcher.stop)
        monitor._land(path)
        self.assertEqual(self.props["trailer_flight"], "")  # the flight is over
        self.assertFalse(monitor._resume_waiting)
        return did

    def test_nobody_waits(self):
        for state in ("", "cancelled", "playing"):
            with self.subTest(state=state):
                self.assertEqual(
                    self.land(trailer_state=state), ["PlayerControl(Stop)"]
                )

    def test_stale_is_parked(self):
        self.assertEqual(self.land(stale=True, trailer_state="pending"), ["pause"])
        self.assertEqual(self.props["trailer_state"], "orphaned")

    def test_a_newer_request_starts(self):
        did = self.land(trailer_state="pending", trailer_request="ronin.mp4")
        self.assertEqual(did, ["pause", "start ronin.mp4"])
        self.assertEqual(self.props["trailer_state"], "pending")

    def test_fullscreen_only_when_true(self):
        for value in ("true", "1", "yes"):
            with self.subTest(value=value):
                did = self.land(trailer_state="pending", trailer_fullscreen=value)
                self.assertEqual(did, ["fullscreen"])
                self.assertEqual(self.props["trailer_state"], "pending")
        for value in ("", "x", "false"):
            with self.subTest(value=value):
                did = self.land(trailer_state="pending", trailer_fullscreen=value)
                self.assertEqual(did, ["zoom"])
                self.assertEqual(self.props["trailer_state"], "playing")


class SleepWakeTest(unittest.TestCase):
    """Kodi's sleep stops the player and its wake replays what played then."""

    def setUp(self):
        self.labels, self.did = {}, []
        self.monitor = object.__new__(player.PlayerMonitor)
        self.monitor._ended_trailer = self.monitor._replay = ""
        self.playing = True  # Kodi's replay is under way
        for target, name, value in (
            (self.monitor, "isPlaying", lambda: self.playing),
            (player, "infolabel", lambda label: self.labels.get(label, "")),
            (
                player,
                "window_property",
                lambda key, value="": self.labels.update({f"{PROPERTY}{key})": value}),
            ),
            (player.log, "execute", self.did.append),
        ):
            patcher = mock.patch.object(target, name, value, create=True)
            patcher.start()
            self.addCleanup(patcher.stop)

    def stop(self, trailer="", state="orphaned"):
        """The sleep's stop, with this trailer stamped as the session's file."""
        self.labels[f"{PROPERTY}trailer_file)"] = trailer
        self.labels[f"{PROPERTY}trailer_state)"] = state
        self.monitor._cleanup()

    def test_sleep_cancels_a_pending_request(self):
        for state, after in (("pending", "cancelled"), ("orphaned", "orphaned")):
            with self.subTest(state=state):
                self.labels[f"{PROPERTY}trailer_state)"] = state
                self.monitor.sleep()
                self.assertEqual(self.labels[f"{PROPERTY}trailer_state)"], after)

    def test_wake_stops_only_the_trailer_it_replays(self):
        self.stop("heat.mp4")
        self.labels["Player.Filenameandpath"] = "heat.mp4"
        self.monitor.wake()
        self.assertEqual(self.did, ["PlayerControl(Stop)"])
        for ended, playing in (("heat.mp4", "ronin.mp4"), ("", ""), ("", "heat.mp4")):
            with self.subTest(ended=ended, playing=playing):
                self.did.clear()
                self.stop(ended)
                self.labels["Player.Filenameandpath"] = playing
                self.monitor.wake()
                self.assertEqual(self.did, [])

    def test_a_replay_named_after_the_wake_is_stopped_at_its_start(self):
        """The arm onPlayBackStarted checks first, through its _stop_replay call."""
        self.stop("heat.mp4")
        self.monitor.wake()  # Kodi hasn't handled the replay's start message yet
        self.assertEqual(self.did, [])
        self.labels["Player.Filenameandpath"] = "heat.mp4"
        self.monitor._stop_replay(self.labels["Player.Filenameandpath"])
        self.assertEqual(self.did, ["PlayerControl(Stop)"])
        self.monitor._stop_replay("heat.mp4")  # only the first start after the wake
        self.assertEqual(len(self.did), 1)

    def test_a_full_screen_trailer_resumes(self):
        self.stop("heat.mp4", state="fullscreen")
        self.labels["Player.Filenameandpath"] = "heat.mp4"
        self.monitor.wake()
        self.assertEqual(self.did, [])

    def test_a_wake_replaying_nothing_arms_nothing(self):
        self.stop("heat.mp4")  # a trailer ended before an idle sleep
        self.playing = False
        self.monitor.wake()
        self.monitor._stop_replay("heat.mp4")  # its item asks for it again
        self.assertEqual(self.did, [])


if __name__ == "__main__":
    unittest.main()
