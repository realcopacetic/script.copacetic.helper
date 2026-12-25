"""
Offline checks for a trailer's landing (service/player.py PlayerMonitor._land) with
Home's properties faked: a landing nobody waits for is parked on Home and stopped
elsewhere, a stale one parked, a parked one stopped once REAP_AFTER seconds hidden and
REAP_IDLE seconds idle,
one with a newer request behind it paused while that starts; each landing nobody
waited for lengthens the next requests' hold, and a wanted one ends it; only a true
trailer_fullscreen goes full screen, any other value plays in its viewport, zoomed
before it shows; a sleep cancels a pending request, and a wake stops the trailer it
replays. A start clears what a service stopped on Kodi's abort left: the published
player keys it recorded, the trailer session (its trailer rewound and stopped) and
the rest.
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

from resources.lib.service import player, trailer  # noqa: E402

PROPERTY = "Window(home).Property("


class LandTest(unittest.TestCase):
    """Home's properties in self.props; what the landing did in self.did."""

    def land(self, path="heat.mp4", stale=False, **props):
        """Land path with these trailer_* properties; the steps taken, in order."""
        self.props = {"trailer_flight": path, "trailer_request": path} | props
        did = []
        monitor = object.__new__(player.PlayerMonitor)
        monitor._resume_waiting = True
        # The state the zoom saw, so a test can check it came before playing.
        monitor.zoom = mock.Mock(
            apply_zoom_if_needed=lambda: did.append("zoom")
            or setattr(self, "zoomed_in", self.props["trailer_state"])
        )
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
            (player, "note_landing", lambda wanted: setattr(self, "wanted", wanted)),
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
            for window, did, after in (
                (player.HOME_WINDOW, ["pause"], "interrupted"),
                (player.HOME_WINDOW + 25, ["PlayerControl(Stop)"], state),
            ):
                with self.subTest(state=state, window=window):
                    with mock.patch.object(player, "topmost_window_id", lambda: window):
                        self.assertEqual(self.land(trailer_state=state), did)
                    self.assertEqual(self.props["trailer_state"], after)
                    self.assertFalse(self.wanted)

    def test_stale_is_parked(self):
        self.assertEqual(self.land(stale=True, trailer_state="pending"), ["pause"])
        self.assertEqual(self.props["trailer_state"], "orphaned")
        self.assertFalse(self.wanted)

    def test_a_newer_request_starts(self):
        did = self.land(trailer_state="pending", trailer_request="ronin.mp4")
        self.assertEqual(did, ["pause", "start ronin.mp4"])
        self.assertEqual(self.props["trailer_state"], "pending")
        self.assertFalse(self.wanted)

    def test_fullscreen_only_when_true(self):
        for value in ("true", "1", "yes"):
            with self.subTest(value=value):
                did = self.land(trailer_state="pending", trailer_fullscreen=value)
                self.assertEqual(did, ["fullscreen"])
                self.assertEqual(self.props["trailer_state"], "pending")
                self.assertTrue(self.wanted)
        for value in ("", "x", "false"):
            with self.subTest(value=value):
                did = self.land(trailer_state="pending", trailer_fullscreen=value)
                self.assertEqual(did, ["zoom"])
                self.assertEqual(self.zoomed_in, "pending")
                self.assertEqual(self.props["trailer_state"], "playing")
                self.assertTrue(self.wanted)


class HoldTest(unittest.TestCase):
    """Landings nobody waited for lengthen a request's hold, two at most, for a while."""

    def test_misses_count_until_one_is_wanted_or_they_age(self):
        props, clock = {}, [1000.0]
        with (
            mock.patch.object(
                trailer, "infolabel", lambda label: props.get("trailer_missed", "")
            ),
            mock.patch.object(
                trailer, "window_property", lambda k, value="": props.update({k: value})
            ),
            mock.patch.object(trailer.time, "time", lambda: clock[0]),
        ):
            self.assertEqual(trailer.held_for("2"), 0.0)
            for held in (2.0, 4.0, 4.0):
                trailer.note_landing(wanted=False)
                self.assertEqual(trailer.held_for("2"), held)
            self.assertEqual(trailer.held_for(""), 0.0)  # a request that names no hold
            clock[0] += trailer.MISS_LASTS
            self.assertEqual(trailer.held_for("2"), 0.0)
            trailer.note_landing(wanted=False)  # an aged count starts over
            self.assertEqual(trailer.held_for("2"), 2.0)
            trailer.note_landing(wanted=True)
            self.assertEqual(trailer.held_for("2"), 0.0)


class FlightTest(unittest.TestCase):
    """A parked trailer is stopped before the next is asked for, so it isn't heard."""

    def test_only_a_parked_trailer_is_stopped(self):
        for parked in (True, False):
            did = []
            with (
                mock.patch.object(
                    trailer,
                    "condition",
                    lambda c: parked and c == trailer.TRAILER_PARKED,
                ),
                mock.patch.object(trailer, "infolabel", lambda label: ""),
                mock.patch.object(trailer, "window_property"),
                mock.patch.object(trailer.log, "execute", did.append),
            ):
                trailer.start_flight("heat.mp4")
            self.assertEqual(did[:-1], ["PlayerControl(Stop)"] * parked)
            self.assertIn("PlayMedia", did[-1])


class GoneFlightTest(unittest.TestCase):
    def test_a_flight_that_never_played_marks_the_next_video(self):
        monitor = object.__new__(player.PlayerMonitor)
        monitor._dropped_flight, monitor._landed = False, "heat.mp4"
        with (
            mock.patch.object(
                player,
                "infolabel",
                lambda label: "heat.mp4" if label.startswith("Player") else "",
            ),
            mock.patch.object(player, "window_property"),
            mock.patch.object(monitor, "_land") as land,
        ):
            monitor._next_request("plugin://trailer")
            self.assertTrue(monitor._dropped_flight)
            monitor.onAVStarted()  # the next trailer's own start spends it
        land.assert_called_once()
        self.assertFalse(monitor._dropped_flight)


class ReapTest(unittest.TestCase):
    """A parked, rewound trailer is unloaded once idle, trailer_reaped set around it."""

    def test_a_pause_starts_the_wait(self):
        monitor = object.__new__(player.PlayerMonitor)
        with (
            mock.patch.object(player, "json_call"),
            mock.patch.object(player.time, "monotonic", lambda: 100.0),
            mock.patch.object(monitor, "_is_trailer_playback", lambda: True),
        ):
            monitor._pause_session()
        self.assertEqual(monitor._parked_at, 100.0)

    def test_a_film_opened_over_the_trailer_is_not_paused(self):
        monitor = object.__new__(player.PlayerMonitor)
        monitor._parked_at = 0.0
        with (
            mock.patch.object(player, "json_call") as call,
            mock.patch.object(monitor, "_is_trailer_playback", lambda: False),
        ):
            monitor._orphan_trailer()  # focus left the row: the film is the player
        call.assert_not_called()
        self.assertEqual(monitor._parked_at, 0.0)

    def test_a_cancel_that_crossed_the_landing_is_parked(self):
        props, paused = {"trailer_state": "cancelled"}, []
        monitor = object.__new__(player.PlayerMonitor)
        monitor._reaped_at, monitor._landed, monitor._resume_waiting = 0.0, True, False
        with (
            mock.patch.object(
                player,
                "infolabel",
                lambda label: props.get(label[22:-1], ""),
            ),
            mock.patch.object(
                player,
                "window_property",
                lambda key, value="": props.__setitem__(key, value),
            ),
            mock.patch.object(monitor, "_is_trailer_playback", lambda: True),
            mock.patch.object(monitor, "_pause_session", lambda: paused.append(1)),
        ):
            props["trailer_flight"] = "plugin://trailer"  # still on its way: left
            monitor.watch_trailer_session()
            self.assertEqual((props["trailer_state"], paused), ("cancelled", []))
            props["trailer_flight"] = ""  # landed as playing, then cancelled
            monitor.watch_trailer_session()
        self.assertEqual((props["trailer_state"], paused), ("interrupted", [1]))

    def test_reap(self):
        props, did = {"trailer_state": "orphaned"}, []
        idle, clock = False, 100.0
        monitor = object.__new__(player.PlayerMonitor)
        monitor._reaped_at, monitor._parked_at = 0.0, clock
        with (
            mock.patch.object(
                player,
                "infolabel",
                lambda label: (
                    "Heat"
                    if label == "ListItem.Label"
                    else props.get(label[len(PROPERTY) : -1])
                ),
            ),
            mock.patch.object(
                player,
                "window_property",
                lambda key, value="": props.update({key: value}),
            ),
            mock.patch.object(
                player,
                "condition",
                lambda c: idle and f"System.IdleTime({player.REAP_IDLE})" in c,
            ),
            mock.patch.object(player.log, "execute", did.append),
            mock.patch.object(player.time, "monotonic", lambda: clock),
            mock.patch.object(monitor, "_watch_flight", lambda state: None),
            mock.patch.object(monitor, "_is_trailer_playback", lambda: not did),
            mock.patch.object(monitor, "getTime", lambda: 0.0, create=True),
        ):
            monitor.watch_trailer_session()
            self.assertEqual((did, props.get("trailer_reaped")), ([], None))
            # Already at rest as it lands: no stop straight after a start.
            idle = True
            monitor.watch_trailer_session()
            self.assertEqual((did, props.get("trailer_reaped")), ([], None))
            clock += player.REAP_AFTER
            monitor.watch_trailer_session()
            self.assertEqual(did, ["PlayerControl(Stop)"])
            self.assertEqual(props["trailer_reaped"], "Heat")
            props["trailer_state"] = "pending"  # a new request doesn't strand it
            clock += player.REAP_HOLD
            monitor.watch_trailer_session()
            self.assertEqual(props["trailer_reaped"], "Heat")
            clock += 1
            monitor.watch_trailer_session()
            self.assertEqual(props["trailer_reaped"], "")


class TakenTest(unittest.TestCase):
    """player_taken: another video plays, or opens with no flight of ours in the air."""

    def taken(self, playing="", dialog=trailer.NO_DIALOG, **props):
        labels = {"Player.Filenameandpath": playing} | {
            f"{PROPERTY}trailer_{key})": value for key, value in props.items()
        }
        with (
            mock.patch.object(trailer, "condition", lambda c: bool(playing)),
            mock.patch.object(trailer, "getCurrentWindowDialogId", lambda: dialog),
            mock.patch.object(trailer, "infolabel", lambda name: labels.get(name, "")),
        ):
            return trailer.player_taken()

    def test_player_taken(self):
        self.assertFalse(self.taken())
        self.assertTrue(self.taken("film.mkv", file="heat.mp4"))
        self.assertFalse(self.taken("heat.mp4", file="heat.mp4"))
        self.assertFalse(self.taken("heat.mp4", request="heat.mp4"))
        self.assertTrue(self.taken(dialog=trailer.BUSY_DIALOG))
        self.assertFalse(self.taken(dialog=trailer.BUSY_DIALOG, flight="heat.mp4"))


class StaleTest(unittest.TestCase):
    """is_stale: focus off the ids, a modal over a request with none, another item."""

    def stale(self, *args, focused=True, dialog=trailer.NO_DIALOG, label="Heat"):
        with (
            mock.patch.object(trailer, "condition", lambda c: focused),
            mock.patch.object(trailer, "getCurrentWindowDialogId", lambda: dialog),
            mock.patch.object(
                trailer,
                "infolabel",
                lambda name: name == "Container(3202).ListItem.Label" and label or "",
            ),
        ):
            return trailer.is_stale(*args)

    def test_is_stale(self):
        request = ("Heat", "3202", "3202,32020")
        self.assertFalse(self.stale(*request))
        self.assertTrue(self.stale(*request, label="Ronin"))
        self.assertFalse(self.stale(*request, label=""))
        self.assertTrue(self.stale(*request, focused=False))
        self.assertFalse(self.stale(*request, label="Ronin", dialog=12003))
        self.assertTrue(self.stale("Heat", "3202", "", dialog=12003))
        self.assertFalse(self.stale("Heat", "", ""))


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


class LeftoversTest(unittest.TestCase):
    """A service stopped on Kodi's abort leaves Home's properties to the next start."""

    def setUp(self):
        self.props, self.did, self.labels = {}, [], {}

        def label(text):
            if text.startswith(PROPERTY):
                return self.props.get(text[len(PROPERTY) : -1], "")
            return self.labels.get(text, "")

        def prop(key, value=""):
            if value:
                self.props[key] = f"{value}"
            else:
                self.props.pop(key, None)

        seeks = mock.Mock(seekTime=lambda t: self.did.append(f"seek {t}"))
        for target, name, value in (
            (player, "infolabel", label),
            (player, "window_property", prop),
            (player.log, "execute", self.did.append),
            (player, "Player", lambda: seeks),
            (player.segments, "window_property", prop),
            (player.lyrics, "window_property", prop),
            (player, "clear_properties", lambda: self.did.append("speed dial")),
        ):
            patcher = mock.patch.object(target, name, value, create=True)
            patcher.start()
            self.addCleanup(patcher.stop)

    def publish(self, props):
        """A monitor's _publish of props over what it last published."""
        monitor = object.__new__(player.PlayerMonitor)
        monitor._published = set(
            self.props.get(player.PUBLISHED_PROPERTY, "").split(",")
        )
        monitor._published.discard("")
        monitor._publish(props)

    def test_the_published_keys_are_recorded_and_cleared(self):
        self.publish({"player_title_name": "Heat", "player_artist_1": "Moby"})
        self.publish({"player_title_name": "Ronin", "player_set": "Frankenheimer"})
        self.assertEqual(
            self.props[player.PUBLISHED_PROPERTY], "player_title_name,player_set"
        )
        self.props["trailer_state"] = "playing"
        player.clear_leftovers()
        self.assertEqual(self.props, {})
        self.assertEqual(self.did, ["speed dial"])

    def test_a_publish_of_nothing_clears_the_record(self):
        self.publish({"player_title_name": "Heat"})
        self.publish({})
        self.assertEqual(self.props, {})

    def test_the_trailer_left_playing_is_rewound_and_stopped(self):
        self.props["trailer_file"] = self.labels["Player.Filenameandpath"] = "heat.mp4"
        player.clear_leftovers()
        self.assertEqual(self.did, ["seek 0", "PlayerControl(Stop)", "speed dial"])

    def test_a_flight_still_opening_is_stopped(self):
        self.props["trailer_flight"] = self.labels["Player.Filenameandpath"] = "h.mp4"
        player.clear_leftovers()
        self.assertEqual(self.did, ["PlayerControl(Stop)", "speed dial"])
        self.assertEqual(self.props, {})

    def test_a_flight_still_resolving_is_kept_to_be_stopped_when_it_lands(self):
        self.props["trailer_flight"] = "h.mp4"
        player.clear_leftovers()
        self.assertEqual(self.props, {"trailer_flight": "h.mp4"})
        self.assertEqual(self.did, ["speed dial"])

    def test_someones_film_plays_on(self):
        self.labels["Player.Filenameandpath"] = "heat.mkv"
        self.props["trailer_file"] = "heat.mp4"
        player.clear_leftovers()
        self.assertEqual(self.did, ["speed dial"])
        player.clear_leftovers()  # nothing stamped: "" never matches
        self.labels["Player.Filenameandpath"] = ""
        player.clear_leftovers()
        self.assertEqual(self.did, ["speed dial"] * 3)


if __name__ == "__main__":
    unittest.main()
