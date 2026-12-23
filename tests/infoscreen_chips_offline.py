"""
Offline checks for the info screen's chips on info=metadata (shared/metadata.py
DataHandler): genre_chips=N gives two genre chips while both names and the second's
" +N" fit N characters, else one; genre_row=N names the first N (genre_1 …) and
chip_shifts gives each chip's start as bits, fit_chips the chips a row holds (one too
wide left out whole), genre_paths each one's listing in the
item's library (ids kept an hour or to a scan's end, matched in any case); mood_chips=N
an artist's moods as the genre chips are; an episode takes its show's genres;
album_format gives an album's most common format, lossless by sample rate, lossy by
bitrate, an .m4a by its bitrate; most_played an album's or artist's most played song,
two plays or more and no tie, a compilation's with its artist; one_track_album a
song that is its album's only one. JSON-RPC rows are hand-written in Omega's shape.
Run from the helper root:
python tests/infoscreen_chips_offline.py
"""

import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import quote

from build_offline import HELPER, install_stubs

STAGE = Path(tempfile.mkdtemp())
install_stubs(HELPER, STAGE, STAGE, verbose=False)
vars(sys.modules["xbmc"]).update(  # imported names; a test that calls one patches it
    Monitor=None,
    getCacheThumbName=None,
    getLocalizedString=None,
    AudioStreamDetail=None,
    SubtitleStreamDetail=None,
    VideoStreamDetail=None,
)
sys.modules["xbmcplugin"].SORT_METHOD_LASTPLAYED = 0
sys.modules["xbmcvfs"].mkdirs = lambda path: Path(path).mkdir(exist_ok=True) or 1
sys.path.insert(0, str(HELPER))

from resources.lib.plugin import handlers  # noqa: E402,F401

from areas import area_patches, label_reads  # noqa: E402
from resources.lib.shared import chips, metadata  # noqa: E402
from resources.lib.shared.sqlite import ApiCacheHandler  # noqa: E402


class GenreChipsTest(unittest.TestCase):
    """chip_names: the chips' names and the count of the rest."""

    def chips(self, *genres):
        return chips.chip_names(list(genres), 22, "genre")

    def test_none_or_one(self):
        self.assertEqual(self.chips(), {})
        self.assertEqual(
            self.chips("Drama"), {"genre_first": "Drama", "genre_more": ""}
        )

    def test_two_that_fit(self):
        self.assertEqual(
            self.chips("Sci-Fi & Fantasy", "Drama"),  # 21 characters
            {
                "genre_first": "Sci-Fi & Fantasy",
                "genre_second": "Drama",
                "genre_more": "",
            },
        )
        # the second chip's +N counts towards the fit
        self.assertEqual(
            self.chips("Animation", "Comedy", "Family", "Kids", "Adventure"),
            {"genre_first": "Animation", "genre_second": "Comedy", "genre_more": "3"},
        )

    def test_fold_to_one(self):
        self.assertEqual(
            self.chips("Action & Adventure", "Animation"),  # 27 characters
            {"genre_first": "Action & Adventure", "genre_more": "1"},
        )
        # 20 names fit, the +3 doesn't: one chip for all
        self.assertEqual(
            self.chips("Science Fiction", "Drama", "War", "History", "Crime"),
            {"genre_first": "Science Fiction", "genre_more": "4"},
        )


class ChipShiftsTest(unittest.TestCase):
    """chip_shifts: each chip's start from the first's, as its set bits."""

    def test_starts_as_bits(self):
        chip = lambda label: 13.2 * len(label) + 24  # meta's advance, 12 each side
        shifts = chips.chip_shifts("genre", ["POP", "HIP HOP", "INDIE"], chip, 12)
        # starts 0, 63.6 + 12 = 76 (64 + 8 + 4), then 76 + 116.4 + 12 = 204
        # (128 + 64 + 8 + 4): rounded from the unrounded sum
        self.assertEqual(
            shifts,
            {
                "genre_2_shift_b2": "1",
                "genre_2_shift_b3": "1",
                "genre_2_shift_b6": "1",
                "genre_3_shift_b2": "1",
                "genre_3_shift_b3": "1",
                "genre_3_shift_b6": "1",
                "genre_3_shift_b7": "1",
            },
        )
        self.assertEqual(chips.chip_shifts("genre", [], chip, 12), {})


class FitChipsTest(unittest.TestCase):
    """fit_chips: the chips a row holds, one too wide left out whole."""

    def test_chips_fit_the_row(self):
        widths = {"a": 100, "b": 200, "c": 50}
        fit = lambda row: chips.fit_chips(["a", "b", "c"], widths.get, row, 12)
        self.assertEqual(fit(374), ["a", "b", "c"])
        self.assertEqual(fit(373), ["a", "b"])  # c fits after a, but not after b
        self.assertEqual(fit(200), ["a", "c"])  # b left out, c after a
        self.assertEqual(fit(99), ["c"])
        self.assertEqual(fit(49), [])


class GenrePathsTest(unittest.TestCase):
    """genre_paths: each genre's listing in the item's library, by its genre id."""

    GENRES = {
        "VideoLibrary.GetGenres": [
            {"genreid": 3, "label": "Science Fiction"},
            {"genreid": 5, "label": "Drama"},
        ],
        "AudioLibrary.GetGenres": [
            {"genreid": 9, "label": "Hip Hop"},
            {"genreid": 11, "label": "Électronique"},
        ],
    }

    def setUp(self):
        self.calls, self.failing = [], False
        ApiCacheHandler().clear("library:genres:%")

        def rpc(request):
            request = json.loads(request)
            self.calls.append(request)
            if self.failing:
                return json.dumps({"error": {"code": -32602}})
            genres = self.GENRES.get(request["method"])
            return json.dumps({"result": {"genres": genres} if genres else {}})

        patcher = mock.patch.object(sys.modules["xbmc"], "executeJSONRPC", rpc)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_by_library(self):
        names = ["Science Fiction", "drama", "Western"]  # "is" ignores case: so do ids
        self.assertEqual(
            chips.genre_paths("movie", names),
            {
                "genre_1_path": "videodb://movies/genres/3/",
                "genre_2_path": "videodb://movies/genres/5/",
            },
        )
        (call,) = self.calls
        self.assertEqual(call["params"], {"type": "movie"})
        # a show's, season's or episode's: TV shows'; a set's: movies'
        for dbtype, root in (
            ("episode", "tvshows"),
            ("season", "tvshows"),
            ("set", "movies"),
            ("musicvideo", "musicvideos"),
        ):
            paths = chips.genre_paths(dbtype, ["Drama"])
            self.assertEqual(paths, {"genre_1_path": f"videodb://{root}/genres/5/"})
        self.assertEqual(self.calls[-1]["params"], {"type": "musicvideo"})
        # music's, any of its types
        for dbtype in ("album", "artist", "song"):
            paths = chips.genre_paths(dbtype, ["Pop", "Hip Hop"])
            self.assertEqual(paths, {"genre_2_path": "musicdb://genres/9/"})
        self.assertEqual(
            (self.calls[-1]["method"], self.calls[-1]["params"]),
            ("AudioLibrary.GetGenres", {}),
        )

    def test_held_by_library_genres(self):
        # an artist's own genre no song carries: the artists with a genre holding it
        paths = chips.genre_paths("artist", ["Hip", "Jazz"])
        rule = {"field": "genre", "operator": "contains", "value": ["Hip"]}
        query = {"type": "artists", "rules": {"and": [rule]}}
        self.assertEqual(
            paths,
            {
                "genre_1_path": "musicdb://artists/?xsp="
                + quote(json.dumps(query), safe="")
            },
        )
        # an album's lists albums; a non-ASCII part (SQLite folds ASCII only) none
        paths = chips.genre_paths("album", ["hop", "Électro"])
        self.assertTrue(paths["genre_1_path"].startswith("musicdb://albums/?xsp="))
        self.assertIn("%22albums%22", paths["genre_1_path"])
        self.assertNotIn("genre_2_path", paths)
        # a movie's: its library's titles; a whole genre still opens its node
        paths = chips.genre_paths("movie", ["fiction", "Drama"])
        self.assertTrue(
            paths["genre_1_path"].startswith("videodb://movies/titles/?xsp=")
        )
        self.assertIn("%22movies%22", paths["genre_1_path"])
        self.assertEqual(paths["genre_2_path"], "videodb://movies/genres/5/")

    def test_cached_and_none(self):
        chips.genre_paths("movie", ["Drama"])
        chips.genre_paths("movie", ["Science Fiction"])
        self.assertEqual(len(self.calls), 1)  # an hour's ids: one read
        self.assertEqual(chips.genre_paths("channel", ["News"]), {})  # no library
        self.assertEqual(len(self.calls), 1)
        ApiCacheHandler().clear(f"{chips.GENRE_IDS}:%")  # a scan's end (monitor.py)
        chips.genre_paths("movie", ["Drama"])
        self.assertEqual(len(self.calls), 2)  # read afresh
        later = time.time() + chips.GENRE_IDS_TTL + 1  # another device's scan
        with mock.patch("time.time", return_value=later):
            chips.genre_paths("movie", ["Drama"])
        self.assertEqual(len(self.calls), 3)  # an hour on: read afresh
        self.failing = True  # a first read that failed: no paths, asked again later
        self.assertEqual(chips.genre_paths("tvshow", ["Drama"]), {})

    def test_served_with_genre_row(self):
        labels = {"ListItem.Genre": "Drama / Science Fiction"}
        label = lambda path: labels.get(path, "")
        for target, name, value in (
            *area_patches("infolabel", label),
            *area_patches("set_items", lambda items, **kwargs: items),
            *area_patches("skin_metric", lambda name: None),  # no chip_font: no shifts
            (metadata, "infolabel", label),
            (metadata, "get_infolabels", label_reads(label)),
        ):
            patcher = mock.patch.object(target, name, value, create=True)
            patcher.start()
            self.addCleanup(patcher.stop)
        handler = object.__new__(handlers.PluginHandlers)
        handler.item, handler.dbid, handler.dialog = False, "7", False
        handler.dbtype, handler.target_item, handler.again = "movie", "ListItem", None
        handler._guard = lambda: mock.Mock(alive=lambda: True)
        handler._apply_truncated_label = lambda *args, **kwargs: None

        def served(**params):
            handler.params = params
            properties = handler.metadata()[0]["properties"]
            return {k: v for k, v in properties.items() if k.endswith("_path")}

        self.assertEqual(
            served(genre_row="1", genre_paths="true"),
            {"genre_1_path": "videodb://movies/genres/5/"},  # the row's genres alone
        )
        self.assertEqual(served(genre_row="2"), {})  # opt-in
        self.assertEqual(served(genre_paths="true"), {})  # a row's


class AudioFormatTest(unittest.TestCase):
    """audio_format: the codec, then the sample rate or the bitrate."""

    def test_lossless_by_sample_rate(self):
        self.assertEqual(
            metadata.audio_format("/music/a/01.FLAC", 44100, 900),
            (("format_codec", "flac"), ("format_samplerate", "44.1")),
        )
        self.assertEqual(
            metadata.audio_format("/music/a/01.wav", 96000, 4608)[1],
            ("format_samplerate", "96"),  # as ListItem.SampleRate, {:.5}
        )

    def test_lossy_by_bitrate(self):
        self.assertEqual(
            metadata.audio_format("smb://nas/a/01.mp3", 44100, 320),
            (("format_codec", "mp3"), ("format_bitrate", "320")),
        )

    def test_m4a_by_bitrate(self):
        self.assertEqual(
            metadata.audio_format("/a/01.m4a", 44100, 256)[1], ("format_bitrate", "256")
        )
        self.assertEqual(
            metadata.audio_format("/a/01.m4a", 44100, 870)[1],
            ("format_samplerate", "44.1"),
        )

    def test_nothing_to_name(self):
        self.assertIsNone(metadata.audio_format("/a/01", 44100, 320))
        self.assertIsNone(metadata.audio_format("/a/01.flac", 0, 900))
        self.assertIsNone(metadata.audio_format("/a/01.mp3", 44100, 0))


class DataHandlerChipsTest(unittest.TestCase):
    """fetch_data with genre_chips and album_format, Kodi's reads stubbed."""

    def setUp(self):
        self.calls, self.answers, self.labels = [], {}, {}

        def rpc(request):
            request = json.loads(request)
            self.calls.append(request)
            return json.dumps({"result": self.answers.get(request["method"], {})})

        label = lambda path: self.labels.get(path, "")
        for target, name, value in (
            (sys.modules["xbmc"], "executeJSONRPC", rpc),
            (metadata, "get_infolabels", label_reads(label)),
            (metadata, "infolabel", label),
        ):
            patcher = mock.patch.object(target, name, value, create=True)
            patcher.start()
            self.addCleanup(patcher.stop)

    def songs_calls(self):
        return [c for c in self.calls if c["method"] == "AudioLibrary.GetSongs"]

    def fetch(self, dbtype, genre="", **opts):
        handler = metadata.DataHandler("ListItem", dbtype, "7")
        handler.infolabels["Genre"] = genre
        return handler.fetch_data(**opts)["properties"]

    def test_opt_in(self):
        properties = self.fetch("movie", "Animation / Comedy")
        self.assertNotIn("genre_first", properties)
        properties = self.fetch("movie", "Animation / Comedy", genre_chips=22)
        self.assertEqual(properties["genre_second"], "Comedy")
        self.assertEqual(self.calls, [])  # a movie's genres are its own label

    def test_genre_row(self):
        genres = "Pop / Hip Hop / Alternative / Electronic"
        properties = self.fetch("album", genres, genre_row=3)
        names = {k: v for k, v in properties.items() if k.startswith("genre_")}
        self.assertEqual(
            names, {"genre_1": "Pop", "genre_2": "Hip Hop", "genre_3": "Alternative"}
        )
        both = self.fetch("album", genres, genre_chips=22, genre_row=10)
        self.assertEqual((both["genre_first"], both["genre_4"]), ("Pop", "Electronic"))

    def test_set_span(self):
        # count, first year, last year; the count needs no years
        for years, span in {
            (1993, 2020): ("2", "1993", "2020"),
            (1993, 1993): ("2", "1993", ""),
            (0,): ("1", None, None),
            (): (None, None, None),
        }.items():
            movies = [{"year": year, "studio": []} for year in years]
            with mock.patch.object(metadata.DataHandler, "_set_movies", movies):
                found = self.fetch("set")
            keys = ("set_count", "set_first_year", "set_last_year")
            self.assertEqual(tuple(found.get(key) for key in keys), span)
        self.assertNotIn("set_count", self.fetch("movie"))

    def test_mood_chips(self):
        # an artist's moods as its genres' chips, +N on the last (N260)
        self.labels["ListItem.Property(artist_mood)"] = "Energetic / Gritty / Urgent"
        properties = self.fetch("artist", mood_chips=22)
        self.assertEqual(
            {k: v for k, v in properties.items() if k.startswith("mood_")},
            {"mood_first": "Energetic", "mood_second": "Gritty", "mood_more": "1"},
        )
        self.labels["ListItem.Property(artist_mood)"] = "Rebellious"
        properties = self.fetch("artist", mood_chips=22)
        self.assertEqual(
            (properties["mood_first"], properties["mood_more"]), ("Rebellious", "")
        )
        # opt-in, an artist's alone, none without moods
        self.assertNotIn("mood_first", self.fetch("artist"))
        self.assertNotIn("mood_first", self.fetch("album", mood_chips=22))
        self.labels["ListItem.Property(artist_mood)"] = ""
        self.assertNotIn("mood_first", self.fetch("artist", mood_chips=22))

    def test_episode_takes_its_shows(self):
        self.labels["ListItem.TVShowDBID"] = "12"
        self.answers["VideoLibrary.GetTVShowDetails"] = {
            "tvshowdetails": {"genre": ["Drama", "Fantasy", "Action"]}
        }
        properties = self.fetch("episode", genre_chips=22)
        self.assertEqual(
            {k: v for k, v in properties.items() if k.startswith("genre_")},
            {"genre_first": "Drama", "genre_second": "Fantasy", "genre_more": "1"},
        )
        (call,) = self.calls
        self.assertEqual(call["params"]["tvshowid"], 12)

    def test_album_format_most_common(self):
        self.answers["AudioLibrary.GetSongs"] = {
            "songs": [
                {"file": "/a/01.flac", "samplerate": 44100, "bitrate": 900},
                {"file": "/a/02.flac", "samplerate": 96000, "bitrate": 2800},
                {"file": "/a/03.flac", "samplerate": 44100, "bitrate": 1010},
                {"file": "/a/04.mp3", "samplerate": 44100, "bitrate": 320},
            ]
        }
        properties = self.fetch("album", album_format=True)
        self.assertEqual(properties["format_codec"], "flac")
        self.assertEqual(properties["format_samplerate"], "44.1")
        self.assertNotIn("format_bitrate", properties)
        (call,) = self.songs_calls()
        self.assertEqual(call["params"]["filter"], {"albumid": 7})
        # opt-in, and albums only
        self.calls.clear()
        self.assertNotIn("format_codec", self.fetch("album"))
        self.assertNotIn("format_codec", self.fetch("song", album_format=True))
        self.assertEqual(self.songs_calls(), [])

    def test_album_format_none(self):
        self.answers["AudioLibrary.GetSongs"] = {"songs": []}
        self.assertNotIn("format_codec", self.fetch("album", album_format=True))

    def songs(self, *rows):
        """GetSongs rows, most played first as Kodi sorts them: title, plays, artist
        ids, album artist ids."""
        keys = ("title", "playcount", "artistid", "albumartistid")
        self.answers["AudioLibrary.GetSongs"] = {
            "songs": [
                dict(zip(keys, row), displayartist=f"Artist {row[2][0]}")
                for row in rows
            ]
        }

    def test_most_played(self):
        self.songs(("Single", 12, [1, 2], [1]), ("Hit", 9, [1], [1]))
        self.assertEqual(
            self.fetch("artist", most_played=True),
            {"dbid": "7", "most_played": "Single"},
        )
        (call,) = self.songs_calls()
        self.assertEqual(call["params"]["filter"], {"artistid": 7})
        # the database sorts and cuts: the top two, however many songs
        self.assertEqual(
            call["params"]["sort"], {"method": "playcount", "order": "descending"}
        )
        self.assertEqual(call["params"]["limits"], {"start": 0, "end": 2})
        # an album's own artist among the song's: no artist named
        self.assertNotIn("most_played_artist", self.fetch("album", most_played=True))
        self.assertEqual(self.songs_calls()[-1]["params"]["filter"], {"albumid": 7})
        self.songs(("Only", 2, [1], [1]))  # a lone song needs no runner-up
        self.assertEqual(self.fetch("album", most_played=True)["most_played"], "Only")

    def test_most_played_compilation(self):
        self.songs(("Track", 3, [4], [9]), ("Other", 2, [5], [9]))
        properties = self.fetch("album", most_played=True)
        self.assertEqual(properties["most_played"], "Track")
        self.assertEqual(properties["most_played_artist"], "Artist 4")
        # an artist's song on a compilation names no artist: it is theirs
        self.assertNotIn("most_played_artist", self.fetch("artist", most_played=True))

    def test_most_played_none(self):
        self.songs(("Once", 1, [1], [1]))
        self.assertNotIn("most_played", self.fetch("album", most_played=True))
        self.songs(("Opener", 3, [1], [1]), ("Closer", 3, [1], [1]))  # played through
        self.assertNotIn("most_played", self.fetch("album", most_played=True))
        self.songs()
        self.assertNotIn("most_played", self.fetch("artist", most_played=True))
        # opt-in, and albums and artists only
        self.calls.clear()
        self.assertNotIn("most_played", self.fetch("album"))
        self.assertNotIn("most_played", self.fetch("song", most_played=True))
        self.assertEqual(self.songs_calls(), [])

    def test_one_track_album(self):
        self.answers["AudioLibrary.GetSongDetails"] = {"songdetails": {"albumid": 3}}
        self.answers["AudioLibrary.GetSongs"] = {"songs": [{"songid": 7}]}
        properties = self.fetch("song", one_track_album=True)
        self.assertEqual(properties["one_track_album"], "true")
        # the song's album comes with its album artists, in one call
        (details,) = [c for c in self.calls if c["method"].endswith("SongDetails")]
        self.assertIn("albumid", details["params"]["properties"])
        (call,) = self.songs_calls()
        self.assertEqual(call["params"]["filter"], {"albumid": 3})
        self.assertEqual(call["params"]["limits"], {"start": 0, "end": 2})
        # a single with a B-side keeps its track numbers
        self.answers["AudioLibrary.GetSongs"]["songs"].append({"songid": 8})
        self.assertNotIn("one_track_album", self.fetch("song", one_track_album=True))
        # opt-in, and songs only
        self.calls.clear()
        self.assertNotIn("one_track_album", self.fetch("song"))
        self.assertNotIn("one_track_album", self.fetch("album", one_track_album=True))
        self.assertEqual(self.songs_calls(), [])

    def links(self, dbtype, limit=7):
        """artist_links' properties as name: (label, dbtype, dbid)."""
        found = self.fetch(dbtype, artist_links=limit)
        return {
            key: (found[key], found[f"{key}_dbtype"], found[f"{key}_dbid"])
            for key in found
            if key.rpartition("_")[2].isdigit()
        }

    def test_artist_links_album(self):
        details = {"artistid": [4, 9], "artist": ["Bowie", "Queen"]}
        self.answers["AudioLibrary.GetAlbumDetails"] = {"albumdetails": details}
        self.assertEqual(
            self.links("album"),
            {
                "artist_1": ("Bowie", "artist", "4"),
                "artist_2": ("Queen", "artist", "9"),
            },
        )
        self.assertEqual([*self.links("album", 1)], ["artist_1"])
        self.assertEqual(self.songs_calls(), [])
        self.assertNotIn("artist_1", self.fetch("album"))  # opt-in

    def test_artist_links_compilation(self):
        details = {"artistid": [2], "artist": ["Various Artists"]}
        self.answers["AudioLibrary.GetAlbumDetails"] = {"albumdetails": details}
        self.answers["AudioLibrary.GetSongs"] = {
            "songs": [
                {"artistid": [1], "artist": [""]},
                {"artistid": [5], "artist": ["One"]},
                {"artistid": [6, 5], "artist": ["Two", "One"]},
            ]
        }
        self.assertEqual(
            self.links("album"),
            {"artist_1": ("One", "artist", "5"), "artist_2": ("Two", "artist", "6")},
        )

    def test_artist_links_song(self):
        details = {
            "artistid": [4, 9],
            "artist": ["Bowie", "Queen"],
            "albumartistid": [9, 2],
            "albumartist": ["Queen", "Various Artists"],
            "albumid": 3,
            "album": "Hot Space",
        }
        self.answers["AudioLibrary.GetSongDetails"] = {"songdetails": details}
        self.assertEqual(
            self.links("song"),
            {
                "album_1": ("Hot Space", "album", "3"),
                "artist_1": ("Bowie", "artist", "4"),
                "artist_2": ("Queen", "artist", "9"),
            },
        )
        # not in the library, and untagged
        self.answers["AudioLibrary.GetSongDetails"] = {"songdetails": {}}
        self.assertEqual(self.links("song"), {})
        details |= {"artistid": [1], "artist": [""], "album": "", "albumartist": [""]}
        self.answers["AudioLibrary.GetSongDetails"] = {"songdetails": details}
        self.assertEqual(self.links("song"), {})


if __name__ == "__main__":
    unittest.main()
