"""
Offline checks for an album's resume point on info=progressbar (shared/progress.py
album_resume, ProgressBarManager.album), part-heard albums only: the track after the
one heard last from the album (never a mix's song), in disc and track order; after
the last track, the first not heard; disc 0 no disc of its own, a track 0 no point.
What counts as from the album (service/player.py _from_album). And play_album_resume
(script/actions.py): Kodi's resume menu past the first track, else the start unasked.
Song rows are hand-written in AudioLibrary.GetSongs's shape (Omega). Run from the
helper root:
python tests/album_resume_offline.py
"""

import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

from build_offline import HELPER, install_stubs

STAGE = Path(tempfile.mkdtemp())
install_stubs(HELPER, STAGE, STAGE, verbose=False)
sys.path.insert(0, str(HELPER))

from resources.lib.plugin import handlers  # noqa: E402

from areas import area_patches, label_reads  # noqa: E402
from resources.lib.script import actions  # noqa: E402
from resources.lib.service import player  # noqa: E402
from resources.lib.shared import progress  # noqa: E402


def ago(days):
    """A JSON-RPC lastplayed string, days before now."""
    return f"{datetime.now() - timedelta(days=days):%Y-%m-%d %H:%M:%S}"


def song(track, disc=0, days=None, playcount=None, mix=False):
    """
    A GetSongs row; days: last played that long ago (played once unless given), from
    the album unless mix (LibraryTest.note).
    """
    return {
        "songid": disc * 100 + track,
        "title": f"Song {disc}.{track}",
        "track": track,
        "disc": disc,
        "duration": 200,
        "playcount": (days is not None) if playcount is None else playcount,
        "lastplayed": "" if days is None else ago(days),
        "mix": mix,
    }


class LibraryTest(unittest.TestCase):
    """GetSongs answers self.songs; each request is kept in self.calls."""

    def setUp(self):
        self.songs, self.calls, self.props = [], [], {}  # props: the bar's window's
        window = mock.Mock(
            getProperty=lambda key: self.props.get(key, ""),
            setProperty=self.props.__setitem__,
        )

        self.starts = Path(tempfile.mkdtemp()) / "album_starts.json"

        def rpc(request):
            request = json.loads(request)
            self.calls.append(request)
            self.note()
            return json.dumps({"result": {"songs": self.songs}})

        for target, name, value in (
            (sys.modules["xbmc"], "executeJSONRPC", rpc),
            (progress, "Window", mock.Mock(return_value=window)),
            (progress, "ALBUM_STARTS", self.starts),
            (
                progress,
                "get_infolabels",
                label_reads(lambda path: "7" if path.endswith(".DBID") else ""),
            ),
        ):
            self.enterContext(mock.patch.object(target, name, value, create=True))

    def note(self):
        """The service's notes for self.songs: those played, but not in a mix."""
        starts = {
            s["songid"]: s["lastplayed"]
            for s in self.songs
            if s["lastplayed"] and not s["mix"]
        }
        self.starts.write_text(json.dumps(starts))


class AlbumResumeTest(LibraryTest):
    """The resume point ProgressBarManager.album gives, from one GetSongs call."""

    def album(self, *songs):
        self.songs = list(songs)
        return progress.ProgressBarManager("ListItem", 4010, 10025, 14).album

    def test_after_the_song_heard_last(self):
        # GetSongs's order isn't album order; 3 was heard after 5
        album = self.album(song(5, days=4), song(1, days=6), song(3, days=2), song(4))
        self.assertEqual(
            album.resume, {"album_next_track": "4", "album_next_title": "Song 0.4"}
        )
        (call,) = self.calls  # the one call, with the fields the point reads
        fields = call["params"]["properties"]
        self.assertTrue(
            {"disc", "lastplayed", "playcount", "title", "track"} <= {*fields}
        )

    def test_a_mix_moves_no_bar(self):
        # an endless mix's song alone: no bar, no point
        album = self.album(*(song(n) for n in range(1, 5)), song(5, days=1, mix=True))
        self.assertEqual((album.heard, album.resume, album.state), (0, {}, ""))
        # nor does one move the bar of an album being played
        album = self.album(song(1, days=2), song(2), song(3, days=1, mix=True), song(4))
        self.assertEqual((album.heard, album.resume["album_next_track"]), (200, "2"))

    def test_started_but_not_heard(self):
        self.songs = [song(1, days=2), song(2, days=5), song(3)]
        self.enterContext(mock.patch.object(self, "note"))
        # 1 heard; 2 last heard before this start, 3 never: both skipped
        starts = {"1": ago(2.1), "2": ago(1), "3": ago(1)}
        self.starts.write_text(json.dumps(starts))
        album = progress.ProgressBarManager("ListItem", 4010, 10025, 14).album
        self.assertEqual((album.heard, album.resume["album_next_track"]), (200, "2"))

    def test_skipped_then_heard_in_a_mix(self):
        for playcount, lastplayed, kept in (
            (0, "", False),
            (3, ago(5), False),
            (1, ago(1), True),  # heard on the album
        ):
            self.starts.write_text(json.dumps({"1": ago(2)}))
            details = {"playcount": playcount, "lastplayed": lastplayed}
            with mock.patch.object(progress, "library_details", lambda *a: details):
                progress.album_song_elsewhere(1)
            self.assertEqual("1" in json.loads(self.starts.read_text()), kept)

    def test_notes_kept_90_days(self):
        self.starts.write_text(json.dumps({"1": ago(91), "2": ago(89)}))
        progress.album_song_started(3)
        self.assertEqual([*json.loads(self.starts.read_text())], ["2", "3"])

    def test_the_next_track_even_if_heard(self):
        album = self.album(song(1, days=5), song(2, days=1), song(3, days=3), song(4))
        self.assertEqual(album.resume["album_next_track"], "3")

    def test_after_the_last_track_the_first_not_heard(self):
        album = self.album(song(1, days=5), song(2), song(3, days=3), song(4, days=1))
        self.assertEqual(album.resume["album_next_track"], "2")
        # heard before the window: not heard, so the point
        album = self.album(song(1, days=5), song(2, days=30), song(3, days=1))
        self.assertEqual(album.resume["album_next_track"], "2")

    def test_multi_disc_order_and_disc(self):
        album = self.album(
            song(1, disc=2), song(9, disc=1, days=1), song(2, disc=2), song(1, disc=1)
        )
        self.assertEqual(
            album.resume,
            {
                "album_next_track": "1",
                "album_next_title": "Song 2.1",
                "album_next_disc": "2",
            },
        )
        # the last track of the last disc: the first not heard, on disc 1
        album = self.album(
            song(1, disc=1, days=2), song(2, disc=1), song(1, disc=2, days=1)
        )
        self.assertEqual(album.resume["album_next_disc"], "1")
        self.assertEqual(album.resume["album_next_track"], "2")
        # one disc tagged 1 is no multi-disc album
        album = self.album(song(1, disc=1, days=1), song(2, disc=1))
        self.assertNotIn("album_next_disc", album.resume)

    def test_nothing_recent_no_point(self):
        self.assertEqual(self.album(song(1), song(2)).resume, {})  # never played
        self.assertEqual(self.album(song(1, days=20), song(2)).resume, {})
        # unplayed again: Kodi keeps the last played, the play count says not heard
        self.assertEqual(self.album(song(1, days=1, playcount=0), song(2)).resume, {})

    def test_heard_through_no_point(self):
        # part-heard only: in order, out of order, or marked played
        self.assertEqual(self.album(song(1, days=3), song(2, days=1)).resume, {})
        self.assertEqual(self.album(song(1, days=1), song(2, days=3)).resume, {})
        marked = [song(1, days=1), song(2), song(3)]
        for row in marked:
            row["playcount"], row["lastplayed"] = 1, marked[0]["lastplayed"]
        self.assertEqual(self.album(*marked).resume, {})
        # part-heard, then marked played
        for row in marked[1:]:
            row["mix"] = True
        self.assertEqual(self.album(*marked).resume, {})

    def test_disc_0_is_no_disc_of_its_own(self):
        album = self.album(song(1, disc=0, days=1), song(1, disc=1), song(2, disc=1))
        self.assertEqual(album.resume["album_next_track"], "1")
        self.assertNotIn("album_next_disc", album.resume)

    def test_track_0_no_point(self):
        # untagged: no number to show, so no title alone either
        self.assertEqual(self.album(song(0, days=1), song(0)).resume, {})
        self.assertEqual(self.album(song(1, days=1), song(0, disc=1)).resume, {})

    def test_point_at_the_first_track_no_position(self):
        # the last track heard: the first not heard is track 1, the start
        album = self.album(song(1), song(2), song(3, days=1))
        self.assertEqual((album.resume["album_next_track"], album.position), ("1", 0))
        album = self.album(song(1, days=2), song(2), song(3))
        self.assertEqual(album.position, 1)

    def serve(self, dbid="7"):
        """The progress item's properties for album dbid, served in window 10025."""
        labels = {"DBType": "album", "DBID": dbid}
        label = lambda path: labels.get(path.rpartition(".")[2], "")
        published = {}
        for target, name, value in (
            (progress, "get_infolabels", label_reads(label)),
            (progress.ProgressBarManager, "update", lambda self, percent, **kw: None),
            *area_patches("set_items", lambda items, **kwargs: items),
            *area_patches(
                "window_property", lambda name, value: published.update({name: value})
            ),
        ):
            self.enterContext(mock.patch.object(target, name, value))
        handler = object.__new__(handlers.PluginHandlers)
        handler.params = {"target_id": "4010"}
        handler.target_item = "Container(50).ListItem"
        handler.dialog, handler.window_id = False, 10025
        handler._guard = lambda: mock.Mock(alive=lambda: True)
        (item,) = handler.progressbar()
        return item["properties"], published

    def test_on_the_progress_item(self):
        self.songs = [song(1, days=2), song(2), song(3)]
        props, published = self.serve()
        self.assertEqual((props["album_next_track"], props["album"]), ("2", "true"))
        self.assertEqual(props["time_left"], "7m")  # still served: the skin picks
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(published["album_resume"], "7")  # the context menu's Resume

    def test_row_flip_turns_on_an_in_place_change(self):
        self.songs = [song(1, days=2), song(2), song(3)]
        flip = self.serve()[0]["row_flip"]
        self.assertEqual(self.serve()[0]["row_flip"], flip)  # the same row: kept
        self.songs[1] = song(2, days=1)  # a song heard: the re-serve's new row
        turned = self.serve()[0]["row_flip"]
        self.assertNotEqual(turned, flip)
        self.serve("8")  # another album: a move, no flip
        self.assertEqual(self.serve()[0]["row_flip"], turned)


class PlayAlbumResumeTest(LibraryTest):
    """play_album_resume: the menu's choice, the queue and where it starts."""

    def setUp(self):
        super().setUp()
        self.menus, self.choice, self.played, self.closed = [], 0, [], []
        strings = {
            32845: "Resume from track %s",
            32846: "Resume from disc %s, track %s",
        }

        def contextmenu(labels):
            self.menus.append(labels)
            return self.choice

        for target, name, value in (
            (actions, "ADDON", mock.Mock(getLocalizedString=strings.get)),
            (actions.xbmc, "getLocalizedString", lambda id: f"#{id}"),
            (actions.xbmcgui, "Dialog", lambda: mock.Mock(contextmenu=contextmenu)),
            (
                actions,
                "play_files",
                lambda songs, position: self.played.append(
                    ([s["songid"] for s in songs], position)
                ),
            ),
            (actions, "mark_source", mock.Mock()),
            (actions.log, "execute", self.closed.append),
        ):
            self.enterContext(mock.patch.object(target, name, value, create=True))

    def play(self, *songs, **params):
        self.songs = list(songs)
        actions.play_album_resume(id="7", **params)

    def test_resume_or_from_the_start(self):
        rows = song(3), song(1, days=2), song(2)
        self.play(*rows)
        self.assertEqual(self.menus, [["Resume from track 2", "#12021"]])
        self.assertEqual(self.played, [([1, 2, 3], 1)])  # disc and track order
        self.assertIn("file", self.calls[0]["params"]["properties"])
        self.choice = 1  # Play from beginning
        self.play(*rows)
        self.assertEqual(self.played[-1], ([1, 2, 3], 0))

    def test_cancel_plays_nothing(self):
        self.choice = -1
        self.play(song(1, days=2), song(2), close="musicinformation")
        self.assertEqual((self.played, self.closed), ([], []))

    def test_close_once_chosen(self):
        self.play(song(1, days=2), song(2), close="musicinformation")
        self.assertEqual(self.closed, ["Dialog.Close(musicinformation)"])

    def test_resume_unasked(self):
        self.play(song(1, days=2), song(2), resume="true")
        self.assertEqual((self.menus, self.played), ([], [([1, 2], 1)]))

    def test_disc_in_the_label(self):
        self.play(song(1, disc=1, days=1), song(1, disc=2))
        self.assertEqual(self.menus[0][0], "Resume from disc 2, track 1")
        self.assertEqual(self.played, [([101, 201], 1)])

    def test_not_part_heard_from_the_start_unasked(self):
        for rows in (
            [song(1), song(2)],  # never played
            [song(1, days=2), song(2, days=1)],  # heard through
            [song(1, days=30), song(2)],  # heard before album_days
            [song(1), song(2, days=1)],  # its point the first track
        ):
            self.play(*rows)
        self.assertEqual(self.menus, [])
        self.assertEqual(self.played, [([1, 2], 0)] * 4)
        self.play(song(1, days=20), song(2), album_days="30")  # a longer window
        self.assertEqual(self.played[-1], ([1, 2], 1))

    def test_no_songs_nothing(self):
        self.play()
        self.assertEqual((self.menus, self.played), ([], []))


class FromAlbumTest(unittest.TestCase):
    """PlayerMonitor._from_album over a queue: album 7 is songs 1 to 4."""

    def setUp(self):
        self.queue, self.position = [], 0
        self.labels, self.music = {}, False
        self.monitor = object.__new__(player.PlayerMonitor)
        self.monitor._queue_songs = self.monitor._album_queue = (None, set())
        self.monitor._album_started = None

        def rpc(method, **kwargs):
            if method == "Playlist.GetItems":
                return {"result": {"items": [{"id": id} for id in self.queue]}}
            album = {7: [1, 2, 3, 4]}.get(kwargs["query_filter"]["albumid"], [50, 51])
            return {"result": {"songs": [{"songid": id} for id in album]}}

        playlist = mock.MagicMock()
        playlist.size.side_effect = lambda: len(self.queue)
        playlist.getposition.side_effect = lambda: self.position
        playlist.__getitem__.side_effect = lambda i: mock.Mock(
            getPath=lambda: f"/{self.queue[i]}.flac"
        )
        for name, value in (
            ("PlayList", lambda kind: playlist),
            ("json_call", rpc),
            ("condition", lambda test: self.music),
            ("infolabel", lambda label: self.labels.get(label, "")),
        ):
            self.enterContext(mock.patch.object(player, name, value))

    def plays(self, queue, position, albumid=7, added=""):
        self.queue, self.position = queue, position
        self.labels["MusicPlayer.Property(added_from)"] = added
        return self.monitor._from_album(albumid)

    def test_the_album_from_any_song(self):
        self.assertTrue(self.plays([1, 2, 3, 4], 0))
        self.assertTrue(self.plays([1, 2, 3, 4], 2))
        self.assertTrue(self.plays([3, 4], 0))  # one disc, or from here

    def test_a_queue_that_grew(self):
        self.plays([1, 2, 3, 4], 2)
        grown = [1, 2, 3, 4, 50, 51]
        self.assertTrue(self.plays(grown, 3))
        self.assertFalse(self.plays(grown, 4, albumid=8, added="Kyuss"))
        # back to the first song, and on
        self.assertTrue(self.plays(grown, 0))
        self.assertTrue(self.plays(grown, 1))
        # three of its songs, then the queue's own fourth
        self.plays([1, 3, 4], 0)
        self.assertFalse(self.plays([1, 3, 4, 50, 2], 4, added="Kyuss"))

    def test_a_mix(self):
        mix = [1, 50, 3, 51]  # as an album's own mix is: it opens with its song
        self.assertFalse(self.plays(mix, 0))
        self.assertFalse(self.plays(mix, 2))
        self.plays([1, 2, 3, 4], 3)  # the album, then the mix
        self.assertFalse(self.plays(mix, 0))
        self.assertFalse(self.plays(mix, 2))

    def test_a_song_alone(self):
        for path, inside in (
            ("musicdb://albums/7/", True),
            ("musicdb://albums/7/2/", True),
            ("musicdb://artists/3/7/?artistid=3", True),
            ("musicdb://songs/?albumid=7", True),
            ("musicdb://songs/?albumid=77", False),
            ("musicdb://artists/7/-1/", False),
            ("musicdb://songs/", False),
        ):
            self.labels["Container.FolderPath"] = path
            for queue, position in (([1], 0), ([50, 51], -1)):
                self.music = True
                self.assertEqual(self.plays(queue, position), inside, path)
                self.music = False  # another window
                self.assertFalse(self.plays(queue, position))

    def test_outside_the_library(self):
        self.assertFalse(self.plays([None, None], 0, albumid=-1))


if __name__ == "__main__":
    unittest.main()
