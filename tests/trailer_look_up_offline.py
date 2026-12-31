"""
Offline checks for a YouTube trailer's background lookup (service/trailer.py) with Home's
properties and the add-on's files faked: a lookup starts off the main thread, two at
most and once each; its manifest plays under the trailer's own path, an hour long; a
trailer with none, or whose manifest failed, goes to PlayMedia, as all do after three;
a failed lookup isn't retried, and leaves another flight's clock alone;
nothing starts for an item left behind, nor over a film that opened meanwhile, whose
start drops the request (service/player.py onPlayBackStarted). The poll retires a request
with no flight when it is cancelled or 10 s old.
Run from the helper root: python tests/trailer_look_up_offline.py
"""

import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from build_offline import HELPER, install_stubs

STAGE = Path(tempfile.mkdtemp())
install_stubs(HELPER, STAGE, STAGE, verbose=False)
sys.path.insert(0, str(HELPER))

from resources.lib.service import player, trailer  # noqa: E402

PROPERTY = "Window(home).Property("
HEAT, RONIN, SPY, UP = (
    f"plugin://plugin.video.youtube/play/?video_id={name:_<11}"
    for name in ("heat", "ronin", "spy", "up")
)


class LookUpTest(unittest.TestCase):
    """Home's properties in self.props; true conditions in self.true."""

    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.props, self.true = {"youtube.port": "50152", "trailer_item": "Heat"}, set()
        self.stale, self.reply, self.writes = False, {}, True
        self.did, self.threads, self.items = [], [], []
        settings = mock.Mock(getInt={"max_quality": 2160}.get)
        for name, value in (
            ("infolabel", lambda label: self.props.get(label[len(PROPERTY) : -1], "")),
            ("window_property", lambda k, value="": self.props.update({k: value})),
            ("condition", self.condition),
            ("request_is_stale", lambda: self.stale),
            ("json_call", self.json_call),
            ("translatePath", lambda path: str(self.folder)),
            ("Addon", lambda addon: mock.Mock(getSettings=lambda: settings)),
            ("ListItem", self.list_item),
            ("Player", lambda: mock.Mock(play=self.play)),
            (
                "Thread",
                lambda target, args: mock.Mock(
                    start=lambda: self.threads.append((target, args))
                ),
            ),
        ):
            self.enterContext(mock.patch.object(trailer, name, value))
        self.enterContext(mock.patch.object(trailer.log, "execute", self.did.append))
        trailer._lookups.clear()
        trailer._misses.clear()

    def condition(self, text):
        if text == trailer.TRAILER_PENDING:
            return self.props.get("trailer_state") == "pending"
        if "youtube.port" in text:
            return bool(self.props["youtube.port"])
        if text.startswith("!Player.HasMedia"):
            return "film" not in self.true
        return text.startswith("Player.HasMedia") and "film" in self.true

    def list_item(self, path, offscreen):
        item = mock.Mock(getPath=lambda: path)
        self.items.append(item)
        return item

    def play(self, path, item, windowed):
        self.did.append(path)
        self.assertTrue(windowed)

    def json_call(self, method, params, parent):
        self.during()
        if self.writes:
            self.write(params["directory"][-11:])
        return self.reply

    def during(self):
        """What the user does while the lookup runs."""

    def write(self, video, age=0):
        (self.folder / f"{video}.subs.json").write_text(json.dumps({"ua": "A b"}))
        (self.folder / f"{video}.mpd").touch()
        when = time.time() - age
        os.utime(self.folder / f"{video}.mpd", (when, when))

    def ask(self, path):
        self.props |= {"trailer_state": "pending", "trailer_request": path}
        trailer.start_flight(path)

    def finish(self):
        """Run the oldest lookup to its end."""
        target, args = self.threads.pop(0)
        target(*args)

    def test_a_lookup_then_the_manifest(self):
        self.ask(HEAT)
        self.assertEqual((self.did, len(self.threads)), ([], 1))
        self.assertNotIn("trailer_flight", self.props)
        self.finish()
        self.assertEqual(self.did, ["http://127.0.0.1:50152/mpd/heat_______.mpd"])
        self.assertEqual(self.props["trailer_flight"], HEAT)
        item = self.items[-1]
        item.getVideoInfoTag().setFilenameAndPath.assert_called_with(HEAT)
        properties = item.setProperties.call_args.args[0]
        self.assertEqual(properties["original_listitem_url"], HEAT)
        self.assertEqual(
            properties["inputstream.adaptive.stream_headers"], "User-Agent=A%20b"
        )
        self.assertEqual(
            properties["inputstream.adaptive.chooser_resolution_max"], "4K"
        )

    def test_a_manifest_plays_again_for_an_hour(self):
        self.write("heat_______", age=3000)
        self.ask(HEAT)
        self.assertEqual((len(self.did), self.threads), (1, []))
        self.props["trailer_flight"] = ""
        self.write("heat_______", age=4000)
        self.ask(HEAT)
        self.assertEqual((len(self.did), len(self.threads)), (1, 1))

    def test_two_lookups_at_most_and_the_live_request_plays(self):
        for path in (HEAT, HEAT, RONIN, SPY):
            self.ask(path)
        self.assertEqual([args for _, args in self.threads], [(HEAT,), (RONIN,)])
        self.finish()
        self.assertEqual(self.did, [])
        self.assertEqual([args for _, args in self.threads], [(RONIN,), (SPY,)])
        self.finish()
        self.assertEqual(self.did, [])
        self.finish()
        self.assertEqual(self.did, ["http://127.0.0.1:50152/mpd/spy________.mpd"])

    def test_no_manifest_goes_back_to_kodi(self):
        self.writes = False
        self.ask(HEAT)
        self.finish()
        self.assertEqual(self.did, [f'PlayMedia("{HEAT}",1,noresume)'])
        for path, lookups in ((HEAT, 0), (RONIN, 1), (SPY, 1), (UP, 0)):
            self.props["trailer_flight"] = ""
            self.ask(path)
            self.assertEqual(len(self.threads), lookups, path)
            if lookups:
                self.finish()
        self.assertEqual(len(self.did), 5)

    def test_a_manifest_that_failed_to_play_is_left(self):
        self.write("heat_______")
        trailer.miss(HEAT)
        trailer.miss("heat.mp4")  # not YouTube's: no reason to end lookups
        self.ask(HEAT)
        self.assertEqual(self.did, [f'PlayMedia("{HEAT}",1,noresume)'])
        self.assertEqual(trailer._misses, {HEAT})

    def test_only_misses_in_a_row_end_lookups(self):
        trailer._misses.update((HEAT, RONIN))
        self.ask(SPY)
        self.finish()
        self.assertFalse(trailer._misses)

    def test_a_newer_request_is_not_cancelled(self):
        def newer():
            self.props["trailer_request"] = RONIN
            return True

        self.ask(HEAT)
        with mock.patch.object(trailer, "request_is_stale", newer):
            self.finish()
        self.assertEqual(self.props["trailer_state"], "pending")

    def test_a_hung_flight_keeps_its_clock(self):
        self.props |= {"trailer_flight": "hung.mp4", "trailer_pending_since": "5"}
        self.ask(HEAT)
        self.assertEqual(self.props["trailer_pending_since"], "5")
        self.finish()
        self.assertEqual((self.did, self.props["trailer_flight"]), ([], "hung.mp4"))

    def test_a_failed_lookup_is_not_tried_again(self):
        self.writes, self.reply = False, {"error": {"code": -32602}}
        self.ask(HEAT)
        self.finish()
        self.assertEqual((self.did, self.threads), ([], []))
        self.assertEqual(self.props["trailer_state"], "cancelled")
        self.assertFalse(trailer._misses)

    def test_nothing_starts_unwanted(self):
        def film():
            self.true.add("film")

        def left():
            self.stale = True

        def cancelled():
            self.props["trailer_state"] = "cancelled"

        for during in (film, left, cancelled):
            with self.subTest(during.__name__):
                for file in self.folder.iterdir():
                    file.unlink()
                self.stale, self.during = False, during
                self.true.clear()
                self.ask(HEAT)
                self.finish()
                self.assertEqual(self.did, [])

    def test_others_go_to_kodi(self):
        self.ask("heat.mp4")
        self.props |= {"youtube.port": "", "trailer_flight": ""}  # before 8, or off
        self.ask(HEAT)
        self.assertEqual((len(self.did), self.threads), (2, []))
        self.assertTrue(all(did.startswith("PlayMedia") for did in self.did))


class NoFlightTest(unittest.TestCase):
    """The service, while a request is looked up."""

    def setUp(self):
        self.monitor = object.__new__(player.PlayerMonitor)
        self.monitor._resume_waiting, self.monitor._landed = False, None

    def test_the_poll_retires_it(self):
        for state, age, retired in (
            ("pending", 9, 0),
            ("pending", 11, 1),
            ("cancelled", 1, 1),
            ("playing", 60, 0),
        ):
            with (
                self.subTest(state=state, age=age),
                mock.patch.object(
                    player,
                    "infolabel",
                    lambda label: str(time.time() - age) if "since" in label else "",
                ),
                mock.patch.object(self.monitor, "_retire") as retire,
            ):
                self.monitor._watch_flight(state)
                self.assertEqual(retire.call_count, retired)

    def test_a_film_drops_it(self):
        for pending in (True, False):
            with (
                self.subTest(pending=pending),
                mock.patch.multiple(
                    player,
                    infolabel=lambda label: "",
                    condition=lambda c: pending and c == player.TRAILER_PENDING,
                    take_source=lambda: False,
                    _publish_seek=mock.Mock(),
                    segments=mock.Mock(),
                ),
                mock.patch.multiple(
                    self.monitor,
                    create=True,
                    _replay=None,
                    _close_song=mock.Mock(),
                    _end_listen=mock.Mock(),
                    _clear_trailer_props=mock.DEFAULT,
                ) as mocks,
            ):
                self.monitor.onPlayBackStarted()
                self.assertEqual(mocks["_clear_trailer_props"].call_count, pending)


if __name__ == "__main__":
    unittest.main()
