"""
Offline checks for the stretch of a long music queue (shared/music_queue.py, info=queue,
playlist_goto, queue_select): where it starts at the queue's ends, as playback moves on
or jumps, and after songs go; that the playing song is selected once the
list lands, in a Window held while its control is used; that only the stretch's own items
are read, each with its place, a song queued twice too; and that a refill longer than the
stretch has its list fetched again. Run from the helper root:
python tests/music_queue_offline.py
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

from resources.lib.plugin.areas import music  # noqa: E402
from resources.lib.plugin.handlers import PluginHandlers  # noqa: E402
from resources.lib.script import actions  # noqa: E402
from resources.lib.shared import music_queue, utilities  # noqa: E402
from resources.lib.shared.music_queue import EDGE, stretch_start  # noqa: E402
from resources.lib.shared.utilities import QUEUE_STRETCH  # noqa: E402

FIRST = "Container(7).ListItemAbsolute(0).Property(playlistposition)"
LISTED = "Container(7).NumItems"
CURRENT = "Container(7).CurrentItem"


class Queue:
    """Kodi's music queue: songs by path, each item read kept in self.read."""

    def __init__(self, songs, position):
        self.songs, self.position, self.read = songs, position, []

    def size(self):
        return len(self.songs)

    def getposition(self):
        return self.position

    def __getitem__(self, place):
        self.read.append(place)
        item = mock.Mock(path=self.songs[place])
        item.getPath.return_value = self.songs[place]
        return item


class Start(unittest.TestCase):
    """stretch_start: from 0, a queue of 2,000 unless told."""

    def test_the_playing_song_sits_in_the_middle(self):
        self.assertEqual(stretch_start(1000, 2000), 1000 - QUEUE_STRETCH // 2)

    def test_it_stops_at_the_queues_ends(self):
        last = 2000 - QUEUE_STRETCH
        for position, start in ((-1, 0), (0, 0), (3, 0), (1990, last), (1999, last)):
            self.assertEqual(stretch_start(position, 2000), start, position)
        self.assertEqual(stretch_start(5, 20), 0)
        self.assertEqual(stretch_start(-1, 0), 0)

    def test_it_stays_until_the_playing_song_nears_an_edge(self):
        last = 500 + QUEUE_STRETCH - 1
        for position in (500 + EDGE, last - EDGE):
            self.assertEqual(stretch_start(position, 2000, 500), 500, position)
        for position in (500 + EDGE - 1, last - EDGE + 1, 1700):
            moved = stretch_start(position, 2000, 500)
            self.assertEqual(moved, position - QUEUE_STRETCH // 2, position)

    def test_it_stays_at_an_end_however_near_the_playing_song(self):
        last = 2000 - QUEUE_STRETCH
        self.assertEqual(stretch_start(0, 2000, 0), 0)
        self.assertEqual(stretch_start(1999, 2000, last), last)

    def test_a_queue_cut_short_takes_it_back_inside(self):
        self.assertEqual(stretch_start(290, 300, 1500), 300 - QUEUE_STRETCH)


class Follow(unittest.TestCase):
    """follow and select_playing, with Home, and the list (7) faked."""

    def setUp(self):
        self.home, self.labels, self.true = {}, {}, set()
        self.queue = Queue(["song"] * 2000, 1000)
        self.window = mock.Mock()
        fake = {
            "home": lambda: mock.Mock(getProperty=lambda key: self.home.get(key, "")),
            "infolabel": lambda label: self.labels.get(label, ""),
            "condition": lambda text: any(part in text for part in self.true),
            "window_property": lambda key, value: self.home.update({key: value}),
            "Window": lambda window_id: self.window,
        }
        self.waits = mock.Mock(return_value=False)
        for name, value in fake.items():
            self._patch(music_queue, name, value)
        self._patch(music_queue.xbmc, "PlayList", lambda kind: self.queue)
        self._patch(
            music_queue.xbmc, "Monitor", lambda: mock.Mock(waitForAbort=self.waits)
        )

    def _patch(self, *args):
        patch = mock.patch.object(*args, create=True)
        patch.start()
        self.addCleanup(patch.stop)

    def selected(self):
        return [
            call.args[0]
            for call in self.window.getControl.return_value.selectItem.call_args_list
        ]

    def test_it_moves_only_when_it_must(self):
        music_queue.follow()
        self.assertEqual(self.home["queue_start"], str(1000 - QUEUE_STRETCH // 2))
        self.queue.position += 1
        music_queue.follow()
        self.assertEqual(self.home["queue_start"], str(1000 - QUEUE_STRETCH // 2))
        self.queue.position = 20
        music_queue.follow()
        self.assertEqual(self.home["queue_start"], "0")

    def test_the_playing_song_is_selected_once_the_list_lands(self):
        self.home["queue_start"] = "950"
        self.true.add("Window.IsVisible(10120)")
        self.labels |= {FIRST: "300", LISTED: str(QUEUE_STRETCH)}
        self.waits.side_effect = lambda secs: self.labels.update({FIRST: "950"})
        music_queue.select_playing("7", 10120)
        self.assertEqual((self.selected(), self.waits.call_count), ([50], 1))

    def test_a_short_queue_waits_for_its_own_list(self):
        self.queue = Queue(["song"] * 150, 120)
        self.home["queue_start"] = "50"
        self.true.add("Window.IsVisible(10120)")
        self.labels |= {FIRST: "0", LISTED: "12"}
        self.waits.side_effect = lambda secs: self.labels.update({LISTED: "150"})
        music_queue.select_playing("7", 10120)
        self.assertEqual((self.selected(), self.waits.call_count), ([120], 1))

    def test_a_list_read_again_is_selected_at_once_and_again_as_it_lands(self):
        self.queue = Queue(["song"] * 12, 5)
        self.true |= {"Window.IsVisible(10120)", "Container(7).IsUpdating"}
        self.labels |= {FIRST: "0", LISTED: "12", CURRENT: "1"}

        def land(secs):
            self.true.discard("Container(7).IsUpdating")
            self.labels[CURRENT] = "9"

        self.waits.side_effect = land
        # The cursor in the list or not: Kodi moved it, not the user.
        for focus in (set(), {"Control.HasFocus(7)"}):
            self.true |= {"Container(7).IsUpdating"} | focus
            self.labels[CURRENT] = "1"
            self.window.reset_mock()
            music_queue.select_playing("7", 10120)
            self.assertEqual(self.selected(), [5, 5])

    def test_a_list_landing_between_two_reads_is_still_put_right(self):
        self.queue = Queue(["song"] * 12, 5)
        self.true |= {"Window.IsVisible(10120)", "Control.HasFocus(7)"}
        self.labels |= {FIRST: "0", LISTED: "12", CURRENT: "6"}
        music_queue.select_playing("7", 10120)
        self.assertEqual(self.selected(), [5])

    def test_a_user_moving_along_the_list_ends_it(self):
        self.queue = Queue(["song"] * 12, 5)
        self.true |= {"Window.IsVisible(10120)", "Container(7).IsUpdating"}
        self.labels |= {FIRST: "0", LISTED: "12", CURRENT: "6"}

        def move(secs):
            self.true.add("Control.HasFocus(7)")
            self.labels[CURRENT] = "8"

        self.waits.side_effect = move
        music_queue.select_playing("7", 10120)
        self.assertEqual((self.selected(), self.waits.call_count), ([], 1))

    def test_no_selection_in_another_stretch_or_a_window_that_closed(self):
        self.home["queue_start"] = "950"
        self.labels |= {FIRST: "300", LISTED: str(QUEUE_STRETCH)}
        music_queue.select_playing("7", 10120)
        self.true |= {"Window.IsVisible(10120)", "Container(7).IsUpdating"}
        music_queue.select_playing("7", 10120)
        self.assertEqual(self.selected(), [])


class Listing(unittest.TestCase):
    """info=queue: the queue's own items, those of the stretch alone."""

    def build(self, queue, **params):
        with (
            mock.patch.object(music.xbmc, "PlayList", lambda kind: queue, create=True),
            mock.patch.object(music, "set_plugincontent"),
        ):
            return PluginHandlers({"info": "queue"} | params).queue()

    def test_it_reads_the_stretch_alone_and_places_each_item(self):
        songs = [f"/music/{n}.mp3" for n in range(2000)]
        # One song queued twice.
        songs[1010] = songs[1000]
        queue = Queue(songs, 0)
        items = self.build(queue, start="950")
        self.assertEqual(queue.read, [*range(950, 950 + QUEUE_STRETCH)])
        self.assertEqual(items[50][0], items[60][0])
        for row, place in ((0, 950), (50, 1000), (60, 1010)):
            items[row][1].setProperties.assert_called_once_with(
                {
                    "playlistposition": str(place),
                    "playlisttype": str(music.xbmc.PLAYLIST_MUSIC),
                    "queue_position": str(place + 1),
                }
            )

    def test_no_start_is_around_the_playing_song(self):
        queue = Queue(["song"] * 2000, 1000)
        self.build(queue)
        self.assertEqual(queue.read[0], 1000 - QUEUE_STRETCH // 2)

    def test_a_start_past_a_shorter_queue_still_fills_the_stretch(self):
        queue = Queue(["song"] * 300, 0)
        self.assertEqual(len(self.build(queue, start="1500")), QUEUE_STRETCH)
        self.assertEqual(len(self.build(Queue(["song"] * 20, 0), start="1500")), 20)


class Actions(unittest.TestCase):
    def test_playlist_goto_counts_from_one_or_with_index_from_nought(self):
        with mock.patch.object(actions, "json_call") as call:
            actions.playlist_goto(position="5")
            actions.playlist_goto(index="0")
            actions.playlist_goto(index="1000")
        places = [c.kwargs["params"]["to"] for c in call.call_args_list]
        self.assertEqual(places, [4, 0, 1000])

    def test_only_a_refill_longer_than_the_stretch_asks_for_the_list_again(self):
        for songs, asks in ((QUEUE_STRETCH, 0), (QUEUE_STRETCH + 1, 1)):
            with (
                mock.patch.object(utilities, "xbmc"),
                mock.patch.object(utilities, "condition", return_value=False),
                mock.patch.object(utilities, "add_songs"),
                mock.patch.object(utilities, "window_property") as put,
            ):
                utilities.play_files([{"file": "a"}] * songs)
            keys = [c.args[0] for c in put.call_args_list]
            self.assertEqual(keys.count("playlist_revision"), asks, songs)


if __name__ == "__main__":
    unittest.main()
