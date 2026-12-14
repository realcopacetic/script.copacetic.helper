"""
Offline checks for speed dial's one-track singles (shared/speed_dial.py): an album of
one song is kept as its song wherever an entry is made (pin, played, move, unpin),
one library call each (two songs at most); an album of two songs stays an album; a
file without the format is merged and saved on read, an album of one song becoming
its song and a repeat keeping its first place; an album pinned before it dropped to
one song is still unpinned, moved and played as itself, and one left in the recent
list gives way to its song when played; with the music database down nothing raises
and nothing, not even a change, marks the file merged; publish
lists a pinned lone song's album beside it, so the album reads as pinned. Kodi's
library is faked in Omega's JSON-RPC shape. Run from the helper root:
python tests/speed_dial_offline.py
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from build_offline import HELPER, install_stubs

STAGE = Path(tempfile.mkdtemp())
install_stubs(HELPER, STAGE, STAGE, verbose=False)
sys.path.insert(0, str(HELPER))

from resources.lib.shared import speed_dial  # noqa: E402

# Album 10: a one-track single; 20: a single with a B-side; 30: an LP.
ALBUMS = {10: [100], 20: [200, 201], 30: list(range(300, 310))}
SONG_ALBUMS = {song: album for album, songs in ALBUMS.items() for song in songs}


def album(id: int) -> dict:
    return {"type": "album", "ref": str(id)}


def song(id: int) -> dict:
    return {"type": "song", "ref": str(id)}


class SpeedDialSinglesTest(unittest.TestCase):
    """SpeedDial with a temporary speed_dial.json and the library faked."""

    def setUp(self):
        self.calls, self.down = [], False
        folder = Path(tempfile.mkdtemp())
        self.file = folder / "speed_dial.json"
        self.window = sys.modules["xbmcgui"].Window()

        def rpc(request):
            request = json.loads(request)
            self.calls.append(request)
            if self.down:  # Omega's answer with the music database unreachable
                return json.dumps({"error": {"code": -32603, "message": "Internal"}})
            params = request["params"]
            if request["method"] == "AudioLibrary.GetSongDetails":
                found = SONG_ALBUMS.get(params["songid"])
                details = {"songdetails": {"albumid": found}} if found else {}
                return json.dumps({"result": details})
            songs = ALBUMS.get(params["filter"]["albumid"], [])
            end = params["limits"]["end"]
            rows = [{"songid": s, "label": f"Song {s}"} for s in songs[:end]]
            return json.dumps({"result": {"songs": rows} if rows else {}})

        for target, name, value in (
            (sys.modules["xbmc"], "executeJSONRPC", rpc),
            (speed_dial, "ADDONDATA", str(folder)),
        ):
            patcher = mock.patch.object(target, name, value, create=True)
            patcher.start()
            self.addCleanup(patcher.stop)

    def stored(self) -> dict:
        return json.loads(self.file.read_text())

    def pinned_key(self, key: str) -> str:
        return self.window.getProperty(f"speed_dial_{key}")

    def test_an_upper_case_playlist_open_is_the_source(self):
        path = "special://profile/playlists/music/Kids.XSP"
        labels = {"Container.FolderPath": path}
        with (
            mock.patch.object(speed_dial, "condition", lambda name: True),
            mock.patch.object(
                speed_dial, "infolabel", lambda name: labels.get(name, "")
            ),
        ):
            self.assertEqual(
                speed_dial.queue_source(100), speed_dial.entry("playlist", path=path)
            )
        self.assertEqual(self.calls, [])

    def test_lone_song_lookup(self):
        self.assertEqual(speed_dial.kept(album(10)), song(100))
        (call,) = self.calls
        self.assertEqual(call["method"], "AudioLibrary.GetSongs")
        self.assertEqual(call["params"]["filter"], {"albumid": 10})
        self.assertEqual(call["params"]["limits"], {"start": 0, "end": 2})
        # two songs, many or none: the album stays; anything else asks nothing
        for kept in (20, 30, 99):
            self.assertEqual(speed_dial.kept(album(kept)), album(kept))
        self.calls.clear()
        for other in (song(100), {"type": "artist", "ref": "5"}):
            self.assertEqual(speed_dial.kept(other), other)
        self.assertEqual(self.calls, [])

    def test_pin_a_single_as_its_song(self):
        dial = speed_dial.SpeedDial()
        dial.pin(album(10))
        self.assertEqual(dial.pinned, [song(100)])
        # its song pinned again moves it, not a second entry
        dial.pin(album(30))
        dial.pin(song(100))
        self.assertEqual(dial.pinned, [song(100), album(30)])
        self.assertEqual(self.stored()["pinned"], [song(100), album(30)])
        # the album's Pin/Unpin row reads it as pinned
        self.assertEqual(self.pinned_key("song3"), "100")
        self.assertEqual(self.pinned_key("album2"), "10|30")

    def test_unpin_from_the_album(self):
        dial = speed_dial.SpeedDial()
        dial.pin(song(100))
        self.assertEqual(self.pinned_key("album2"), "10")
        dial.unpin(album(10))
        self.assertEqual(dial.pinned, [])
        self.assertEqual(self.pinned_key("song3") + self.pinned_key("album2"), "")

    def test_a_b_side_single_stays_an_album(self):
        dial = speed_dial.SpeedDial()
        dial.pin(album(20))
        dial.pin(song(200))
        self.assertEqual(dial.pinned, [song(200), album(20)])
        # a song with others on its album doesn't pin the album
        self.assertEqual(self.pinned_key("album2"), "20")
        dial.unpin(album(20))
        self.assertEqual(self.pinned_key("album2"), "")

    def test_played_as_its_song(self):
        dial = speed_dial.SpeedDial()
        dial.played(song(100))
        dial.played(album(30))
        dial.played(album(10))
        self.assertEqual(dial.recent, [song(100), album(30)])
        self.assertEqual([e for e, _ in dial.items()], [song(100), album(30)])

    def test_move_by_the_album(self):
        dial = speed_dial.SpeedDial()
        dial.pin(song(100))
        dial.pin(album(30))
        dial.move(album(10), -1)
        self.assertEqual(dial.pinned, [song(100), album(30)])

    OLD = {
        "pinned": [album(10), song(200), song(100)],
        "recent": [song(100), album(20), album(10), album(30)],
    }

    def test_merged_and_saved_on_read(self):
        self.file.write_text(json.dumps(self.OLD))
        dial = speed_dial.SpeedDial()
        self.assertEqual(dial.pinned, [song(100), song(200)])
        self.assertEqual(dial.recent, [song(100), album(20), album(30)])
        self.assertEqual(
            self.stored(),
            {"format": 2, "pinned": dial.pinned, "recent": dial.recent},
        )
        # the merged file is read as it is
        self.calls.clear()
        again = speed_dial.SpeedDial()
        self.assertEqual((again.pinned, again.recent), (dial.pinned, dial.recent))
        self.assertEqual(self.calls, [])

    def test_album_stored_before_it_dropped_to_one_song(self):
        # album 10 pinned while it had a B-side; now its only song is 100
        stored = {"format": 2, "pinned": [album(10), album(30)], "recent": []}
        self.file.write_text(json.dumps(stored))
        dial = speed_dial.SpeedDial()
        self.assertEqual(dial.pinned, [album(10), album(30)])
        dial.move(album(10), 1)
        self.assertEqual(dial.pinned, [album(30), album(10)])
        dial.played(album(10))
        self.assertEqual(dial.recent, [album(10)])
        self.assertEqual([e for e, _ in dial.items()], [album(30), album(10)])
        dial.pin(album(10))
        self.assertEqual(dial.pinned, [album(10), album(30)])
        # the album tile's Unpin passes the album: it goes, as does its song
        dial.pin(song(100))
        dial.unpin(album(10))
        self.assertEqual(dial.pinned, [album(30)])

    def test_stale_album_in_recent_played(self):
        stored = {"format": 2, "pinned": [], "recent": [album(10), album(30)]}
        self.file.write_text(json.dumps(stored))
        dial = speed_dial.SpeedDial()
        dial.played(album(10))
        self.assertEqual(dial.recent, [song(100), album(30)])

    def test_database_down(self):
        self.file.write_text(json.dumps(self.OLD))
        self.down = True
        dial = speed_dial.SpeedDial()  # the service builds one at activation
        self.assertEqual(dial.pinned, [album(10), song(200), song(100)])
        dial.publish()
        self.assertEqual(self.pinned_key("album2"), "10")
        self.assertEqual(self.stored(), self.OLD)
        # a change while down keeps the old format: nothing is marked merged
        dial.played({"type": "artist", "ref": "5"})
        self.assertEqual(self.stored()["format"], 1)
        self.down = False
        again = speed_dial.SpeedDial()
        self.assertEqual(again.pinned, [song(100), song(200)])
        self.assertEqual(again.recent[:2], [{"type": "artist", "ref": "5"}, song(100)])
        self.assertEqual(self.stored()["format"], 2)

    def test_no_file_writes_nothing(self):
        dial = speed_dial.SpeedDial()
        self.assertEqual((dial.pinned, dial.recent), ([], []))
        self.assertFalse(self.file.exists())
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
