"""
Offline checks for the web API layer: apis/http.py, the api_cache table,
apis/cache.py and apis/listenbrainz.py (TTLs, stale-on-failure, rate limit),
apis/deezer.py (artist match, TTLs, Deezer's error answers, its chart),
apis/theintrodb.py (the ids tried in turn, best segment, TTLs, clearing),
apis/lrclib.py (the search fallback's nearest hit, payload shapes, TTLs, clearing),
the blended ranking of top_songs and discography, music info's popularity words
(popularity_label), the TMDb client and cache (apis/tmdb), creator_credits and
similar_titles,
metadata's tagline_quotes (shared/text.py single_quotes) and a show's TMDb tagline
property (Omega's library keeps none), a season's plot by Kodi version (kodi_major),
its random_pick=genre with
every director kept and director_credits matching any of them, the plugin URL parser
(shared/parser.py) with a focus guard cut at a "|", and in_progress's merged=true order.

Network calls are replaced by recorded ListenBrainz answers
(tests/fixtures/listenbrainz_*.json, Gorillaz, fetched Oct 2026), recorded Deezer
answers (tests/fixtures/deezer_*.json, Queens of the Stone Age, fetched from a
browser on 10 Nov 2026 and trimmed to the fields the helper reads), Deezer's chart
shape (hand-written from its live answer, 14 Nov 2026), a TMDb /tv/{id} answer in TMDb's shape
(tests/fixtures/tmdb_tv_1399.json, hand-written: no token here), a TMDb
/person/{id}/tv_credits answer (tests/fixtures/tmdb_person_tv_credits_9813.json,
hand-written: jobs and departments as TMDb's person page groups them), Deezer's error
shape (hand-written), TheIntroDB's v4 /media shape (hand-written from its npm
client's docs), recorded LRCLIB answers (tests/fixtures/lrclib_*.json, Feel Good
Inc., fetched 16 Nov 2026, trimmed to the fields the helper reads and four lines
of lyrics, those replaced by invented ones) or the failure under test. Run from the
helper root: python tests/api_offline.py
"""

import io
import json
import re
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from functools import partial
from operator import itemgetter
from pathlib import Path
from unittest import mock
from http.client import IncompleteRead
from urllib.error import HTTPError, URLError
from urllib.parse import unquote

from build_offline import HELPER, install_stubs

STAGE = Path(tempfile.mkdtemp())
LOG = install_stubs(HELPER, STAGE, STAGE, verbose=False)
sys.modules["xbmcvfs"].mkdirs = lambda path: Path(path).mkdir(exist_ok=True) or 1
sys.path.insert(0, str(HELPER))

from resources.lib.apis import (
    cache,
    deezer,
    http,
    listenbrainz,
    lrclib,
    theintrodb,
)  # noqa: E402
from resources.lib.apis.tmdb import context, transform  # noqa: E402
from resources.lib.apis.tmdb.context import resolve_tmdb_context  # noqa: E402
from resources.lib.apis.tmdb.fields import filter_tmdb_images_by_size  # noqa: E402
from resources.lib.plugin import handlers  # noqa: E402

from areas import area_patches, label_reads, patch_areas  # noqa: E402
from resources.lib.library.json_map import JSON_PROPERTIES  # noqa: E402
from resources.lib.library.music import (  # noqa: E402
    ALBUM_RANK_PROPERTIES,
    PLACES,
    POPULAR,
    deezer_match,
    fused,
    library_item,
    play_place,
    rank_albums,
    rank_songs,
    song_place,
    song_play_place,
    title_key,
)
from resources.lib.library.setter import apply_musicinfotag  # noqa: E402
from resources.lib.library import library as video_library  # noqa: E402
from resources.lib.library import music as library_music  # noqa: E402
from resources.lib.shared import audience, metadata, progress, utilities  # noqa: E402
from resources.lib.script import actions, library  # noqa: E402
from resources.lib.shared.parser import parse_plugin_argv  # noqa: E402
from resources.lib.shared.sqlite import ApiCacheHandler  # noqa: E402
from resources.lib.shared.text import fit_lines, single_quotes  # noqa: E402

FIXTURES = HELPER / "tests" / "fixtures"
FIXTURE = (FIXTURES / "listenbrainz_top_recordings.json").read_bytes()
TMDB_TV = (FIXTURES / "tmdb_tv_1399.json").read_bytes()
TMDB_CREATOR = (FIXTURES / "tmdb_person_tv_credits_9813.json").read_bytes()
DEEZER_SEARCH = (FIXTURES / "deezer_search_qotsa.json").read_bytes()
DEEZER_TOP = (FIXTURES / "deezer_top_1177.json").read_bytes()
DEEZER_QUOTA = (
    b'{"error":{"type":"Exception","message":"Quota limit exceeded","code":4}}'
)
DEEZER_NO_DATA = b'{"error":{"type":"DataException","message":"no data","code":800}}'
GORILLAZ = "e21857d5-3256-4547-afb3-4b6ded592596"
QOTSA = "7dc8f5bd-9d0b-4087-9f73-dc164950bbd8"
DAY = 86400


def song(songid, title, year, playcount=0, mbid="", album="", albumid=0):
    """A library song row as AudioLibrary.GetSongs returns it (fields used here)."""
    return {
        "songid": songid,
        "title": title,
        "year": year,
        "playcount": playcount,
        "musicbrainztrackid": mbid,
        "album": album,
        "albumid": albumid,
    }


SONGS = [
    song(1, "Feel Good Inc. (Demo)", 2004),
    song(2, "Feel Good Inc.", 2005, 2, "5004ea88-6c7e-4096-a89f-b24e358408ee"),
    song(3, "Feel Good Inc", 2010, 9),  # greatest hits copy, most played
    song(4, "Clint Eastwood (Live)", 0, 1),  # undated: must not count as earliest
    song(5, "Clint Eastwood", 2001, 0, "another-recording-mbid"),
    song(6, "Clint Eastwood - Ed Case Refix", 2002),
    song(7, "Dare (feat. Shaun Ryder & Rosie Wilson)", 2005),
    song(8, "El Mañana", 2005),
    song(9, "Kids with Guns", 2005, 3),
    song(10, "Tomorrow Comes Today", 2001, 5),
    song(11, "Re-Hash", 2001),
]


class Net:
    """Stands in for urlopen: each call pops the next answer, recording requests."""

    def __init__(self):
        self.answers, self.requests, self.timeouts = [], [], []

    def __call__(self, request, timeout):
        self.requests.append(request)
        self.timeouts.append(timeout)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        response = io.BytesIO(answer)
        response.status, response.length = 200, None
        return response


def http_error(code, headers=None, body=b""):
    """An HTTPError as urllib raises it."""
    url = "https://api.listenbrainz.org/x"
    return HTTPError(url, code, "", headers or {}, io.BytesIO(body))


def patch(test, *patches):
    """Set each (target, name, value) until test ends, creating absent names."""
    for target, name, value in patches:
        test.enterContext(mock.patch.object(target, name, value, create=True))


def item_labels(label):
    """DataHandler's label reads, its own and get_infolabels', answered by label."""
    return mock.patch.multiple(
        metadata, infolabel=label, get_infolabels=label_reads(label)
    )


class Base(unittest.TestCase):
    def setUp(self):
        self.now = 1_800_000_000.0
        self.net = Net()
        self.settings = {"listenbrainz_token": " lb-token ", "deezer": False}
        patch(
            self,
            (time, "time", lambda: self.now),
            (urllib.request, "urlopen", self.net),  # get_json imports it per call
            (cache, "Monitor", lambda: self),  # waitForAbort: the clock moves on
            (listenbrainz.ADDON, "getSetting", lambda key: self.settings.get(key, "")),
            (listenbrainz.ADDON, "getSettingBool", lambda key: self.settings.get(key)),
        )
        self.cache = ApiCacheHandler()
        self.cache.clear_all()
        for queue in (listenbrainz.NEXT_CALL, f"{listenbrainz.NEXT_CALL}.held"):
            sys.modules["xbmcgui"].Window().clearProperty(queue)

    def row(self, mbid=GORILLAZ, key="listenbrainz:top-recordings:"):
        """The api_cache row for mbid: (payload, seconds left)."""
        row = self.cache._get_one("key = ?", (f"{key}{mbid}",))
        return (
            row["payload"] and json.loads(row["payload"]),
            row["expires_at"] - self.now,
        )

    def tick(self, seconds):
        self.now += seconds

    def waitForAbort(self, seconds):
        self.tick(seconds)
        return False


class HttpTest(Base):
    def test_user_agent_and_accept(self):
        self.net.answers = [b"[]"]
        http.get_json("https://example.org/x", {"a": "b c"})
        request = self.net.requests[0]
        self.assertEqual(request.full_url, "https://example.org/x?a=b+c")
        self.assertRegex(
            request.get_header("User-agent"),
            r"^script\.copacetic\.helper/\S* \( https://github\.com/\S+ \)$",
        )
        self.assertEqual(request.get_header("Accept"), "application/json")

    def test_post_body(self):
        self.net.answers = [b"[]"]
        http.get_json("https://example.org/x", body={"artist_mbids": [GORILLAZ]})
        request = self.net.requests[0]
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(json.loads(request.data), {"artist_mbids": [GORILLAZ]})
        self.assertEqual(request.get_header("Content-type"), "application/json")

    def test_errors(self):
        self.net.answers = [
            http_error(429, {"X-RateLimit-Reset-In": "7"}),
            URLError("offline"),
            TimeoutError(),
            b"<html>",
            IncompleteRead(b"{"),
        ]
        for status, wait in ((429, 7), (None, 0), (None, 0), (None, 0), (None, 0)):
            with self.assertRaises(http.HttpError) as caught:
                http.get_json("https://example.org/x")
            self.assertEqual(
                (caught.exception.status, caught.exception.retry_after), (status, wait)
            )


class ListenBrainzTest(Base):
    def test_hit_cached_two_weeks(self):
        self.net.answers = [FIXTURE]
        top = listenbrainz.top_recordings(GORILLAZ)
        self.assertEqual(
            top[:3],
            [
                ["5004ea88-6c7e-4096-a89f-b24e358408ee", "Feel Good Inc."],
                ["318a1c51-5910-4823-bda1-09ea6d84648a", "Clint Eastwood"],
                ["a06d7304-5980-408d-9227-70c2ded24293", "DARE"],
            ],
        )
        self.assertEqual(self.row(), (top, 14 * DAY))
        request = self.net.requests[0]
        self.assertTrue(request.full_url.endswith(GORILLAZ))
        self.assertEqual(request.get_header("Authorization"), "Token lb-token")
        self.tick(13 * DAY)
        self.assertEqual(listenbrainz.top_recordings(GORILLAZ), top)
        self.assertEqual(len(self.net.requests), 1)

    def test_expire_held_leaves_a_newer_answer_fresh(self):
        mine, newer = {"songs": [1], "name": "Forró"}, {"songs": [2]}
        self.cache.put("library:mix:v2:Rock_", mine, 60)
        self.cache.put("library:mix:v2:Rocks", mine, 60)  # a LIKE "_" would catch it
        self.assertTrue(self.cache.expire_held("library:mix:v2:Rock_", mine))
        self.assertEqual(self.cache.get("library:mix:v2:Rock_"), (mine, False))
        self.assertEqual(self.cache.get("library:mix:v2:Rocks"), (mine, True))
        self.cache.put("library:mix:v2:Rock_", newer, 60)  # a rail redrew meanwhile
        self.assertFalse(self.cache.expire_held("library:mix:v2:Rock_", mine))
        self.assertEqual(self.cache.get("library:mix:v2:Rock_"), (newer, True))

    def test_cache_only_serves_stale_and_fetches_nothing(self):
        self.net.answers = [FIXTURE]
        top = listenbrainz.top_recordings(GORILLAZ)
        self.tick(15 * DAY)  # stale
        with cache.cache_only():
            self.assertEqual(listenbrainz.top_recordings(GORILLAZ), top)
            self.assertEqual(listenbrainz.top_recordings(QOTSA), [])  # not fetched
        self.assertEqual(len(self.net.requests), 1)
        self.assertFalse(cache._offline.get())  # released

    def test_empty_cached_three_days(self):
        self.net.answers = [b"[]"]
        self.assertEqual(listenbrainz.top_recordings(GORILLAZ), [])
        self.assertEqual(self.row(), ([], 3 * DAY))

    def test_rejected_mbid_negative_week(self):
        for code in (400, 404):
            self.cache.clear_all()
            self.tick(2)
            self.net.answers = [http_error(code)]
            self.assertEqual(listenbrainz.top_recordings(GORILLAZ), [])
            self.assertEqual(self.row(), (None, 7 * DAY))
        self.tick(6 * DAY)
        listenbrainz.top_recordings(GORILLAZ)
        self.assertEqual(len(self.net.requests), 2)  # negative entry served

    def test_token_refused_retried_in_five_minutes(self):
        warnings = LOG["WARNING"]
        self.net.answers = [http_error(401), FIXTURE]
        self.assertEqual(listenbrainz.top_recordings(GORILLAZ), [])
        self.assertEqual(self.row(), (None, 300))
        self.assertEqual(LOG["WARNING"], warnings + 1)
        self.tick(301)
        self.assertTrue(listenbrainz.top_recordings(GORILLAZ))

    def test_tokenless_refusals_left_behind(self):
        self.cache.put(f"listenbrainz:top:{GORILLAZ}", None, 7 * DAY)  # pre-token key
        self.net.answers = [FIXTURE]
        self.assertTrue(listenbrainz.top_recordings(GORILLAZ))

    def test_offline_without_stale(self):
        self.net.answers = [URLError("offline")]
        self.assertEqual(listenbrainz.top_recordings(GORILLAZ), [])
        self.assertEqual(self.row(), (None, 300))

    def test_stale_served_when_refresh_fails(self):
        self.net.answers = [FIXTURE, http_error(503), FIXTURE]
        top = listenbrainz.top_recordings(GORILLAZ)
        self.tick(15 * DAY)
        self.assertEqual(listenbrainz.top_recordings(GORILLAZ), top)
        self.assertEqual(self.row(), (top, 300))  # kept, retried in 5 minutes
        self.tick(299)
        listenbrainz.top_recordings(GORILLAZ)
        self.assertEqual(len(self.net.requests), 2)
        self.tick(2)
        listenbrainz.top_recordings(GORILLAZ)
        self.assertEqual(len(self.net.requests), 3)

    def test_calls_inside_a_second_queue(self):
        self.net.answers = [FIXTURE, FIXTURE, FIXTURE]
        start = self.now
        listenbrainz.top_recordings(GORILLAZ)
        self.assertTrue(listenbrainz.top_recordings("third-artist"))
        self.assertTrue(listenbrainz.top_recordings("other-artist"))
        self.assertEqual(len(self.net.requests), 3)
        self.assertEqual(self.now - start, 2)

    def test_queued_call_takes_what_another_stored(self):
        window = sys.modules["xbmcgui"].Window()
        window.setProperty(listenbrainz.NEXT_CALL, f"{self.now + 1}")
        top = [["mbid", "Feel Good Inc."]]
        key = f"listenbrainz:top-recordings:{GORILLAZ}"
        patch(self, (self, "tick", lambda s: self.cache.put(key, top, 14 * DAY)))
        self.assertEqual(listenbrainz.top_recordings(GORILLAZ), top)
        self.assertEqual(self.net.requests, [])

    def test_queue_past_max_wait_skips(self):
        self.net.answers = [FIXTURE]
        window = sys.modules["xbmcgui"].Window()
        window.setProperty(listenbrainz.NEXT_CALL, f"{self.now + 3.5}")
        self.assertEqual(listenbrainz.top_recordings(GORILLAZ), [])
        self.assertEqual(self.net.requests, [])
        self.assertIsNone(self.cache.get(f"listenbrainz:top-recordings:{GORILLAZ}"))

    def test_busy_unanswered_skips_with_none(self):
        # a busy queue's skip hands back a stale answer, or None under busy_unanswered;
        # a fresh one answers either way
        queue, key = listenbrainz.NEXT_CALL, "listenbrainz:x:1"
        sys.modules["xbmcgui"].Window().setProperty(queue, f"{self.now + 3.5}")
        self.cache.put(key, ["stale"], -10)

        def ask():
            return cache.cached(key, lambda: ["fetched"], (DAY, DAY), queue)

        self.assertEqual(ask(), ["stale"])
        with cache.busy_unanswered() as unasked:
            self.assertIsNone(ask())
            self.assertEqual(unasked, [key])  # noted: the caller asks again
            self.cache.put(key, ["fresh"], DAY)
            self.assertEqual(ask(), ["fresh"])
            self.assertEqual(unasked, [key])
        self.assertIsNone(cache._unanswered.get())  # released
        self.assertEqual(self.net.requests, [])

    def test_busy_unanswered_drops_with_none(self):
        # another call's 429 holds the queue while this one waits its slot: dropped
        # with its stale answer, or with None under busy_unanswered
        window, queue = sys.modules["xbmcgui"].Window(), listenbrainz.NEXT_CALL
        key = "listenbrainz:x:1"
        self.addCleanup(window.clearProperty, f"{queue}.held")
        self.cache.put(key, ["stale"], -10)
        fetched = []

        def hold(seconds):  # the slot's wait: another call's 429 holds the queue
            window.setProperty(f"{queue}.held", f"{self.now + 30}")

        def ask():
            window.setProperty(queue, f"{self.now + 1}")
            return cache.cached(key, lambda: fetched.append(key), (DAY, DAY), queue)

        patch(self, (self, "tick", hold))
        self.assertEqual(ask(), ["stale"])
        with cache.busy_unanswered() as unasked:
            self.assertIsNone(ask())
        self.assertEqual((fetched, unasked), ([], [key]))

    def test_busy_unanswered_429_with_none(self):
        # this call's own 429 holds the queue and keeps no row: its stale answer, or
        # None under busy_unanswered (taken, it would rebuild what reads it from it);
        # a failure is asked, so it isn't noted and keeps its stale answer either way
        window, queue = sys.modules["xbmcgui"].Window(), listenbrainz.NEXT_CALL
        key = "listenbrainz:x:1"
        self.addCleanup(window.clearProperty, f"{queue}.held")

        def ask(failure):
            window.setProperty(queue, "0")
            self.cache.put(key, ["stale"], -10)

            def fetch():
                raise failure

            return cache.cached(key, fetch, (DAY, DAY), queue)

        self.assertEqual(ask(http.HttpError(429, 30)), ["stale"])
        with cache.busy_unanswered() as unasked:
            self.assertIsNone(ask(http.HttpError(429, 30)))
            self.assertEqual(unasked, [key])
            unasked.clear()
            self.assertEqual(ask(http.HttpError(503)), ["stale"])
            self.assertEqual(unasked, [])
        self.assertEqual(self.cache.get(key), (["stale"], True))  # 503: kept 5 min

    def test_429_waits_reset_in(self):
        self.net.answers = [http_error(429, {"X-RateLimit-Reset-In": "30"}), FIXTURE]
        self.assertEqual(listenbrainz.top_recordings(GORILLAZ), [])
        # the queue holds every key for the wait, this one too: no row of its own
        self.assertIsNone(self.cache.get(f"listenbrainz:top-recordings:{GORILLAZ}"))
        window = sys.modules["xbmcgui"].Window()
        self.assertEqual(
            float(window.getProperty(listenbrainz.NEXT_CALL)), self.now + 30
        )
        self.tick(26)
        self.assertEqual(listenbrainz.top_recordings("other-artist"), [])
        self.assertEqual(len(self.net.requests), 1)
        self.tick(4)
        self.assertTrue(listenbrainz.top_recordings(GORILLAZ))

    def test_429_never_moves_the_queue_back(self):
        window, queue = sys.modules["xbmcgui"].Window(), listenbrainz.NEXT_CALL

        def fetch():
            window.setProperty(queue, f"{self.now + 3}")  # two calls queued meanwhile
            raise http.HttpError(429, 1)

        self.assertIsNone(cache.cached("listenbrainz:x:1", fetch, (DAY, DAY), queue))
        self.assertEqual(float(window.getProperty(queue)), self.now + 3)
        self.assertEqual(float(cache.hold(queue)), self.now + 1)  # the 429's own hold

    def test_a_shorter_429_never_shortens_a_hold(self):
        queue, start = listenbrainz.NEXT_CALL, self.now

        def longer():
            raise http.HttpError(429, 30)

        def shorter():  # a second call queues, waits its slot and is held 30 s first
            cache.cached("listenbrainz:x:2", longer, (DAY, DAY), queue)
            raise http.HttpError(429, 1)

        self.assertIsNone(cache.cached("listenbrainz:x:1", shorter, (DAY, DAY), queue))
        self.assertEqual(float(cache.hold(queue)), start + 31)  # slot 1 s on, held 30

    def test_token_test_action(self):
        shown = []
        notify = {
            "notification": lambda _, heading, message, time: shown.append(message)
        }
        self.net.answers = [b'{"valid": true}', b'{"valid": false}', http_error(400)]
        with (
            mock.patch.object(actions.xbmcgui, "Dialog", type("Dialog", (), notify)),
            mock.patch.object(actions.ADDON, "getLocalizedString", str, create=True),
        ):
            for token in ("lb-token", "lb-token", "lb-token", ""):
                self.settings["listenbrainz_token"] = token
                actions.listenbrainz_test()
        self.assertEqual(shown, ["32213", "32214", "32214", "32212"])
        self.assertEqual(len(self.net.requests), 3)  # no token: nothing sent
        request = self.net.requests[0]
        self.assertTrue(request.full_url.endswith("/1/validate-token"))
        self.assertEqual(request.get_header("Authorization"), "Token lb-token")

    def test_prune_keeps_recently_expired(self):
        self.cache.put("a", [1], 0)
        self.cache.put("b", [2], 0)
        self.tick(31 * DAY)
        self.cache.put("b", [2], 0)
        self.cache.prune()
        self.assertIsNone(self.cache.get("a"))
        self.assertEqual(self.cache.get("b"), ([2], False))


class MatchTest(unittest.TestCase):
    recordings = [
        [row["recording_mbid"], row["recording_name"]] for row in json.loads(FIXTURE)
    ]

    def test_title_key(self):
        self.assertEqual(title_key("Dare (feat. Shaun Ryder)"), title_key("DARE"))
        self.assertEqual(title_key("El Mañana"), title_key("El mañana"))
        self.assertEqual(title_key("Clint Eastwood - 2005 Remaster"), "clinteastwood")
        self.assertEqual(title_key("(Intro)"), "intro")

    def test_rank(self):
        ranked = [row["songid"] for row in rank_songs([(1, self.recordings)], SONGS)]
        # MBID beats the earlier demo; earliest dated Clint Eastwood; one per title;
        # topped up with played songs (10), unplayed Re-Hash left out
        self.assertEqual(ranked, [2, 5, 7, 8, 9, 10])

    def test_no_match_no_list(self):
        self.assertEqual(rank_songs([(1, [["x", "Unknown"]])], SONGS), [])
        self.assertEqual(rank_songs([], SONGS), [])


class LibraryItemTest(unittest.TestCase):
    @mock.patch("resources.lib.library.music.apply_musicinfotag")
    @mock.patch("resources.lib.library.music.ListItem")
    def test_properties_as_kodi_sets_them(self, list_item, _):
        artist = {
            "artistid": 4,
            "art": {},
            "born": "",
            "description": "Virtual band.",
            "died": "",
            "disbanded": "",
            "formed": "1998",
            "genre": ["Alternative"],
            "label": "Gorillaz",
            "type": "Group",
            "yearsactive": ["1990s", "2000s"],
        }
        song = {"art": {}, "file": "f.mp3", "genre": [], "label": "Dare", "songid": 2}
        self.assertEqual(library_item(artist, "artist")[0], "musicdb://artists/4/")
        library_item(song, "song")
        self.assertEqual(
            [call.args for call in list_item.return_value.setProperties.call_args_list],
            [
                (
                    {
                        "artist_born": "",
                        "artist_description": "Virtual band.",
                        "artist_died": "",
                        "artist_disbanded": "",
                        "artist_formed": "1998",
                        "artist_type": "Group",
                        "artist_yearsactive": "1990s / 2000s",
                    },
                ),
                ({},),
            ],
        )

    def test_album_artist_as_kodi_shows_it(self):
        self.assertIn("displayartist", ALBUM_RANK_PROPERTIES)  # what album rows fetch
        li = mock.Mock()
        row = {"albumid": 3, "displayartist": "JAY-Z & Kanye West", "title": "WTT"}
        apply_musicinfotag(li, row, "album")
        tag = li.getMusicInfoTag.return_value
        tag.setArtist.assert_called_once_with("JAY-Z & Kanye West")


class TopSongsTest(Base):
    def setUp(self):
        super().setUp()
        self.calls = []

        def rpc(request):
            method = json.loads(request)["method"]
            self.calls.append(method)
            if method == "AudioLibrary.GetArtistDetails":
                return json.dumps(
                    {
                        "result": {
                            "artistdetails": {
                                "artist": "Gorillaz",
                                "label": "Gorillaz",
                                "musicbrainzartistid": self.artist_mbids,
                            }
                        }
                    }
                )
            return json.dumps({"result": {"songs": SONGS}})

        patch(
            self,
            (sys.modules["xbmc"], "executeJSONRPC", rpc),
            *area_patches("set_plugincontent", lambda **kwargs: None),
            *area_patches("library_item", lambda row, type: row["title"]),
        )
        self.handler = object.__new__(handlers.PluginHandlers)
        self.handler.params = {"info": "top_songs", "id": "4"}
        self.handler.dbid, self.handler.limit = "4", 3
        self.artist_mbids = [GORILLAZ]

    def test_off_sends_nothing(self):
        self.settings["listenbrainz_token"] = " "
        self.assertIsNone(self.handler.top_songs())
        self.assertEqual((self.calls, self.net.requests), ([], []))

    def test_on(self):
        self.net.answers = [FIXTURE]
        self.assertEqual(
            self.handler.top_songs(),
            [
                "Feel Good Inc.",
                "Clint Eastwood",
                "Dare (feat. Shaun Ryder & Rosie Wilson)",
            ],
        )

    def test_untagged_artist(self):
        self.artist_mbids = [""]
        self.assertIsNone(self.handler.top_songs())
        self.assertEqual(self.net.requests, [])

    def test_offline_hides(self):
        self.net.answers = [URLError("offline")]
        self.assertIsNone(self.handler.top_songs())
        self.assertEqual(self.calls, ["AudioLibrary.GetArtistDetails"])


def news(handler, show_id):
    """A fully watched show's TMDb properties on its bar (_show_context's reads)."""
    props = handler._show_tmdb(False)[0]
    return handler._next_air(props, None) | handler._show_news(props, show_id, [])


class TmdbTest(Base):
    def setUp(self):
        super().setUp()
        context._TMDB_IDS.clear()  # the process's found ids
        self.settings = {"tmdb_access_token": "v3key"}  # Base's getSetting reads it
        sys.modules["xbmcgui"].Window().clearProperty(transform.TOKEN_REFUSED)

    def tmdb_row(self, key="tmdb:tvshow:1399:en-US"):
        """The api_cache row for key: (payload, seconds left)."""
        row = self.cache._get_one("key = ?", (key,))
        return (
            row["payload"] and json.loads(row["payload"]),
            row["expires_at"] - self.now,
        )

    def test_hit_cached_a_week(self):
        self.net.answers = [TMDB_TV]
        item = transform.tmdb_to_canonical("tvshow", 1399)
        self.assertEqual(item["Title"], "Game of Thrones")
        self.assertEqual(item["Writers"], ["David Benioff", "D. B. Weiss"])
        self.assertEqual(item["properties"]["tmdb_creator_ids"], "9813,228068")
        self.assertNotIn("Year", item)  # nothing reads it: not mapped
        self.assertTrue(item["Trailer"].endswith("video_id=trailer-key"))
        self.assertEqual(self.tmdb_row(), (item, 7 * DAY))
        request = self.net.requests[0]
        self.assertTrue(
            request.full_url.startswith("https://api.themoviedb.org/3/tv/1399?")
        )
        self.assertIn("api_key=v3key", request.full_url)
        self.assertIn("language=en-US", request.full_url)
        self.assertIn("script.copacetic.helper/", request.get_header("User-agent"))
        self.tick(6 * DAY)
        self.assertEqual(transform.tmdb_to_canonical("tvshow", 1399), item)
        self.assertEqual(len(self.net.requests), 1)

    def test_small_and_odd_images_left_out(self):
        self.net.answers = [TMDB_TV]
        art = transform.tmdb_to_canonical("tvshow", 1399)["art"]
        self.assertTrue(art["landscape"].endswith("/b2.jpg"))
        self.assertTrue(art["keyart"].endswith("/p2.jpg"))
        # The main backdrop and poster are list images too small to keep (b3, p3), so
        # b1 and p1 lead; the 1280x720, 1920x1088 and 680x1000 uploads are out
        self.assertTrue(art["fanart"].endswith("/b1.jpg"))
        self.assertTrue(art["poster"].endswith("/p1.jpg"))
        self.assertNotIn("fanart1", art)
        self.assertNotIn("keyart1", art)  # 680x1000 dropped
        # A main poster outside the lists (a third language) stays first
        tv = json.loads(TMDB_TV)
        tv["id"], tv["poster_path"] = 1400, "/ko_poster.jpg"
        self.net.answers = [json.dumps(tv).encode()]
        art = transform.tmdb_to_canonical("tvshow", 1400)["art"]
        self.assertTrue(art["poster"].endswith("/ko_poster.jpg"))
        self.assertTrue(art["poster1"].endswith("/p1.jpg"))
        sizes = [(3840, 2160), (2560, 1440), (3200, 1800), (1920, 1088), (1280, 720)]
        images = [{"width": w, "height": h} for w, h in sizes] + [{"file_path": "/x"}]
        self.assertEqual(
            [
                (i["width"], i["height"])
                for i in filter_tmdb_images_by_size(images, (1920, 1080))
            ],
            sizes[:3],
        )

    def test_v4_token_in_header(self):
        self.settings["tmdb_access_token"] = "eyJ.token"
        self.net.answers = [TMDB_TV]
        transform.tmdb_to_canonical("tvshow", 1399)
        request = self.net.requests[0]
        self.assertEqual(request.get_header("Authorization"), "Bearer eyJ.token")
        self.assertNotIn("api_key", request.full_url)

    def test_404_negative_a_day(self):
        self.net.answers = [http_error(404)]
        self.assertEqual(transform.tmdb_to_canonical("tvshow", 1399), {})
        self.assertEqual(self.tmdb_row(), (None, DAY))
        self.tick(DAY - 1)
        self.assertEqual(transform.tmdb_to_canonical("tvshow", 1399), {})
        self.assertEqual(len(self.net.requests), 1)

    def test_offline_without_stale(self):
        warnings = LOG["WARNING"] + LOG["ERROR"]
        self.net.answers = [URLError("offline")]
        self.assertEqual(transform.tmdb_to_canonical("tvshow", 1399), {})
        self.assertEqual(self.tmdb_row(), (None, 300))
        self.assertEqual(LOG["WARNING"] + LOG["ERROR"], warnings)
        transform.tmdb_to_canonical("tvshow", 1399)
        self.assertEqual(len(self.net.requests), 1)  # no second wait for the timeout

    def test_stale_served_while_offline(self):
        self.net.answers = [TMDB_TV, TimeoutError(), TMDB_TV]
        item = transform.tmdb_to_canonical("tvshow", 1399)
        self.tick(8 * DAY)
        self.assertEqual(transform.tmdb_to_canonical("tvshow", 1399), item)
        self.assertEqual(self.tmdb_row(), (item, 300))
        self.assertEqual(
            transform.tmdb_to_canonical("tvshow", 1399, cache_only=True), item
        )
        self.tick(301)
        transform.tmdb_to_canonical("tvshow", 1399)
        self.assertEqual(self.tmdb_row(), (item, 7 * DAY))
        self.assertEqual(len(self.net.requests), 3)

    def test_a_shows_past_airing_is_stale(self):
        def cached(days):  # a week-fresh entry whose next airing is days from today
            day = str(date.today() + timedelta(days=days))
            item = {"properties": {"tmdb_next_air_date": day}}
            self.cache.put("tmdb:tvshow:1399:en-US", item, 7 * DAY)
            return item

        for days in (0, 3):  # today's, or to come: fresh
            item = cached(days)
            self.assertEqual(transform.tmdb_to_canonical("tvshow", 1399), item)
        for none in ({}, {"tmdb_next_air_date": ""}):  # ended, or between seasons
            self.cache.put("tmdb:tvshow:1399:en-US", {"properties": none}, 7 * DAY)
            transform.tmdb_to_canonical("tvshow", 1399)
        self.assertEqual(self.net.requests, [])
        yesterday = {"air_date": str(date.today() - timedelta(1))}
        lagging = json.loads(TMDB_TV) | {"next_episode_to_air": yesterday}
        self.net.answers = [json.dumps(lagging).encode(), TimeoutError()]
        cached(-1)  # yesterday's: asked again, though the week isn't out
        renewed = transform.tmdb_to_canonical("tvshow", 1399)
        self.assertEqual(renewed["Title"], "Game of Thrones")
        # TMDb still names it (a day late): asked once today, not on every read
        self.assertEqual(transform.tmdb_to_canonical("tvshow", 1399), renewed)
        self.assertEqual(len(self.net.requests), 1)
        self.cache.clear_all()
        stale = cached(-1)
        self.assertEqual(transform.tmdb_to_canonical("tvshow", 1399), stale)  # offline
        self.assertEqual(transform.tmdb_to_canonical("tvshow", 1399), stale)
        self.assertEqual(len(self.net.requests), 2)  # the failure's wait holds it
        self.cache.clear_all()
        self.aside_queue()
        stale, landed = cached(-1), self.asker()
        args = "tvshow", 1399, None, None, True, False
        self.assertEqual(transform.tmdb_lookup(*args, landed), (stale, True))  # served
        self.assertEqual(len(transform.ASIDES.queue), 1)
        self.cache.put("tmdb:tvshow:1399:en-US|noart", {"properties": {}}, 7 * DAY)
        no_art = transform.tmdb_to_canonical("tvshow", 1399, append_artwork=False)
        self.assertEqual(no_art, {"properties": {}})  # the art entry's airing is past

    def test_a_fetch_that_dies_is_not_todays_ask(self):
        day = str(date.today() - timedelta(1))
        item = {"properties": {"tmdb_next_air_date": day}}
        self.cache.put("tmdb:tvshow:1399:en-US", item, 7 * DAY)  # yesterday's airing
        self.net.answers = [RuntimeError("killed"), TMDB_TV]
        with self.assertRaises(RuntimeError):
            transform.tmdb_to_canonical("tvshow", 1399)
        self.assertIsNone(self.cache.get("tmdb:tvshow:1399:en-US|asked"))
        renewed = transform.tmdb_to_canonical("tvshow", 1399)  # asked again today
        self.assertEqual(renewed["Title"], "Game of Thrones")
        self.assertEqual(len(self.net.requests), 2)

    def aside_queue(self):
        """Workers not started, the queue drained by hand (cache.Asides)."""
        started = []
        thread = lambda target, daemon: mock.Mock(start=lambda: started.append(target))
        patch(self, (cache, "Thread", thread))
        asides = transform.ASIDES
        self.addCleanup(asides.asked.clear)
        self.addCleanup(asides.masked.clear)
        self.addCleanup(asides.held.clear)
        self.addCleanup(asides.queue.clear)
        self.addCleanup(setattr, asides, "running", 0)
        return started

    @staticmethod
    def asker(current=True, page=True):
        return mock.Mock(current=lambda: current, open=lambda: current and page)

    def test_aside_serves_the_cache_and_tells_every_asker(self):
        started = self.aside_queue()
        landed, later = self.asker(), self.asker()
        self.net.answers = [TMDB_TV]
        episode = transform.tmdb_to_canonical("episode", 1399, aside=landed)
        self.assertEqual(episode, {})  # 9100's episode, under its show's key
        self.assertEqual(self.net.requests, [])  # nothing on the asker's thread
        transform.tmdb_to_canonical("tvshow", 1399, aside=later)  # 9000's show
        transform.tmdb_to_canonical("tvshow", 1399, aside=later)  # a repeat serve
        self.assertEqual(len(started), 1)  # one fetch for the key, one worker
        transform.ASIDES._drain()
        landed.assert_called_once()
        later.assert_called_once()  # asked twice, told once
        self.assertEqual(self.tmdb_row()[0]["Title"], "Game of Thrones")
        self.assertEqual((transform.ASIDES.asked, transform.ASIDES.running), ({}, 0))
        transform.tmdb_to_canonical("tvshow", 1399, aside=landed)  # fresh: none
        self.assertEqual(len(started), 1)

    def test_a_follower_is_told_when_another_serves_fetch_ends(self):
        started = self.aside_queue()
        metadata, bar = self.asker(), self.asker()
        self.net.answers = [TMDB_TV, TMDB_TV]
        follow = "tvshow", 1399, None, None, False, True, None, bar  # the bar's read
        self.assertEqual(transform.tmdb_lookup(*follow), ({}, False))  # none asked
        self.assertEqual((started, transform.ASIDES.asked), ([], {}))
        transform.tmdb_to_canonical("tvshow", 1399, aside=metadata)  # tmdb_art's
        self.assertEqual(transform.tmdb_lookup(*follow), ({}, True))  # joins it
        transform.ASIDES._drain()
        metadata.assert_called_once()
        bar.assert_called_once()  # 9010 served again as 9000 is
        self.assertEqual(len(self.net.requests), 1)  # no fetch of its own
        self.tick(8 * DAY)  # stale: the same answer again is no news
        metadata.reset_mock(), bar.reset_mock()
        transform.tmdb_to_canonical(
            "tvshow", 1399, append_artwork=False, aside=metadata
        )
        self.assertTrue(transform.tmdb_lookup(*follow)[1])
        transform.ASIDES._drain()
        metadata.assert_not_called()
        bar.assert_called_once()  # told anyway: its masked wait is over
        self.assertEqual(transform.ASIDES.followers, {})
        # Its own read fresh (the art-less entry) while an art fetch runs: no follow
        self.cache.put("tmdb:tvshow:1399:en-US", {"properties": {}}, -1)
        transform.tmdb_to_canonical("tvshow", 1399, aside=metadata)
        self.assertEqual(transform.tmdb_lookup(*follow)[1], False)
        self.assertEqual(transform.ASIDES.followers, {})

    def test_aside_workers_are_capped(self):
        started = self.aside_queue()
        for tmdb_id in (1, 2, 3):
            transform.tmdb_to_canonical("tvshow", tmdb_id, aside=self.asker())
        self.assertEqual(len(started), transform.ASIDE_WORKERS)
        self.assertEqual(len(transform.ASIDES.queue), 3)

    def test_aside_skips_items_no_asker_still_wants(self):
        self.aside_queue()
        landed = self.asker(current=False)  # moved on before the fetch began
        transform.tmdb_to_canonical("tvshow", 1399, aside=landed)
        transform.ASIDES._drain()
        self.assertEqual(self.net.requests, [])
        landed.assert_called_once()  # its list is owed: its next ring asks again
        self.assertEqual(transform.ASIDES.asked, {})

    def test_aside_asks_nothing_once_its_page_closes(self):
        # N331: a dialog that closes rings nothing, so its arrival stays current; its
        # queued fetch asks TMDb nothing and tells no asker; its followers, as for any
        # end. It serves afresh when it opens again
        self.aside_queue()
        page = [True]
        closed = mock.Mock(current=lambda: True, open=lambda: page[0], settled="")
        args = "tvshow", 1399, None, None, True, False
        self.assertTrue(transform.tmdb_lookup(*args, closed, masked=True)[1])
        page[0] = False  # closed before the fetch began
        transform.ASIDES._drain()
        self.assertEqual(self.net.requests, [])
        closed.assert_not_called()
        closed.settle.assert_not_called()
        self.assertEqual((transform.ASIDES.asked, transform.ASIDES.masked), ({}, {}))
        self.net.answers = [TMDB_TV]  # another asker's page still open: one fetch
        shown = self.asker()
        transform.tmdb_to_canonical("tvshow", 1399, aside=closed)
        transform.tmdb_to_canonical("tvshow", 1399, aside=shown)
        transform.ASIDES._drain()
        self.assertEqual(len(self.net.requests), 1)
        shown.assert_called_once()

    def test_a_dropped_fetch_settles_and_owes_as_a_failure_and_a_skip_do(self):
        # N331 review: a fetch dropped for a closed page ends a masked wait that names
        # settled (a trailer's return rings the same arrival, which serves nothing),
        # and an asker that moved on is told, so its next ring owes its list
        self.aside_queue()
        closed = lambda settled: mock.Mock(
            current=lambda: True, open=lambda: False, settled=settled
        )
        quiet, plain, gone = closed("info_settled"), closed(""), self.asker(False)
        gone.settled = "info_settled"
        args = "tvshow", 1399, None, None, True, False
        for asker in (quiet, plain, gone):
            self.assertTrue(transform.tmdb_lookup(*args, asker, masked=True)[1])
        transform.ASIDES._drain()
        self.assertEqual(self.net.requests, [])
        quiet.settle.assert_called_once()  # binds nothing
        quiet.assert_not_called()
        plain.settle.assert_not_called()  # its settle would serve it again: none
        plain.assert_not_called()
        gone.assert_called_once()  # owed, as on a skip
        gone.settle.assert_not_called()
        self.assertEqual((transform.ASIDES.masked, transform.ASIDES.held), ({}, set()))

    def test_the_lookup_tells_whether_it_asked_aside(self):
        self.aside_queue()
        landed = self.asker()
        self.net.answers = [TMDB_TV]
        args = "tvshow", 1399, None, None, True, False
        self.assertEqual(transform.tmdb_lookup(*args, landed), ({}, True))  # missing
        transform.ASIDES._drain()  # the fetch ends: the serve still knows it asked
        item = transform.tmdb_to_canonical("tvshow", 1399)
        self.assertEqual(transform.tmdb_lookup(*args, landed), (item, False))  # fresh
        self.tick(8 * DAY)
        self.assertEqual(transform.tmdb_lookup(*args, landed), (item, True))  # stale
        plugin = transform.tmdb_lookup(*args[:5], True, None)  # cache only
        self.assertEqual(plugin, (item, False))
        episode = transform.tmdb_lookup("episode", *args[1:], landed)
        self.assertTrue(episode[1])  # under its show's key

    def test_a_fetch_stopped_for_want_of_an_asker_tells_them(self):
        self.aside_queue()
        current = [True]
        landed = mock.Mock(current=lambda: current[0])
        aside = cache.Asides(lambda key, live: current.__setitem__(0, False))
        aside.ask("item", landed)
        aside._drain()  # stopped part-way (None): no asker current, so it's owed
        landed.assert_called_once()
        failed = self.asker()
        aside = cache.Asides(lambda key, live: None)
        aside.ask("item", failed)
        aside._drain()  # a current asker's failure is no news: no loop of re-serves
        failed.assert_not_called()

    def test_a_masked_asker_is_told_on_any_answer(self):
        # M494: a serve that masked its wait (tmdb_pending) hears once TMDb answers,
        # news or not: no news settles it (N291); the entry is kept fresh, so a
        # re-serve asks nothing
        self.aside_queue()
        self.net.answers = [TMDB_TV]
        item = transform.tmdb_to_canonical("tvshow", 1399)
        args = "tvshow", 1399, None, None, True, False
        for answer in (TMDB_TV, TimeoutError()):  # the same answer; TMDb unreachable
            self.tick(8 * DAY)  # stale
            self.net.answers = [answer]
            masked, plain = self.asker(), self.asker()
            gone = self.asker(current=False)
            self.assertEqual(transform.tmdb_lookup(*args, masked, masked=True)[1], True)
            transform.tmdb_lookup(*args, plain)
            transform.tmdb_lookup(*args, gone, masked=True)
            transform.ASIDES._drain()
            masked.settle.assert_called_once()
            masked.assert_not_called()  # no news: settled, not served again
            masked.unsettle.assert_called_once()  # its wait began with the ask
            plain.unsettle.assert_not_called()
            plain.assert_not_called()  # no news, not masked: as before
            plain.settle.assert_not_called()
            gone.assert_not_called()  # its arrival moved on
            gone.settle.assert_not_called()
            self.assertEqual(transform.ASIDES.masked, {})
            # the re-serve reads it fresh: nothing asked, nothing masked
            self.assertEqual(
                transform.tmdb_lookup(*args, masked, masked=True), (item, False)
            )
        # news tells it once; a fetch that dies (None) tells none: no loop of asks
        aside = cache.Asides(lambda key, live: "news")
        told = self.asker()
        aside.ask("item", told, "old", masked=True)
        aside._drain()
        told.assert_called_once()
        told.settle.assert_not_called()
        aside = cache.Asides(lambda key, live: None)
        died = self.asker()
        aside.ask("item", died, masked=True)
        aside._drain()
        died.assert_not_called()
        died.settle.assert_not_called()

    def test_a_masked_wait_shows_only_once_a_request_goes_out(self):
        # M802: a re-ask that ends with no request (kept, or a busy queue) never
        # unsettles, so the wait doesn't dip; one that sends unsettles once a turn
        self.aside_queue()
        aside = cache.Asides(lambda key, live: "same")
        quiet = self.asker()
        aside.ask("item", quiet, "same", masked=True)
        aside._drain()
        quiet.unsettle.assert_not_called()
        quiet.settle.assert_called_once()
        joiners = []

        def fetch(key, live):
            cache.sending()
            late = self.asker()
            joiners.append(late)
            aside.ask(key, late, "same", masked=True)  # joins once a request went out
            cache.sending()
            return "same"

        aside = cache.Asides(fetch)
        sent = self.asker()
        aside.ask("item", sent, "same", masked=True)
        aside._drain()
        sent.unsettle.assert_called_once()
        joiners[0].unsettle.assert_called_once()
        self.assertEqual(aside.sent, set())
        busy = self.asker()
        window = sys.modules["xbmcgui"].Window()
        window.setProperty(listenbrainz.NEXT_CALL, f"{self.now + 3.5}")
        aside = cache.Asides(lambda key, live: listenbrainz.top_recordings(GORILLAZ))
        aside.ask("item", busy, None, masked=True)
        aside._drain()
        busy.unsettle.assert_not_called()
        self.assertEqual(self.net.requests, [])

    def test_a_failed_fetch_settles_only_where_a_settle_serves_nothing(self):
        # M634: a fetch that raises ends a masked wait with a settled property, which
        # binds nothing; one without isn't served again, as the re-serve would re-ask
        self.aside_queue()
        self.net.answers = [TMDB_TV]
        transform.tmdb_to_canonical("tvshow", 1399)
        self.tick(8 * DAY)  # stale
        self.net.answers = [RuntimeError("killed")]
        quiet, plain, gone = self.asker(), self.asker(), self.asker(current=False)
        quiet.settled, plain.settled, gone.settled = "info_settled", "", "info_settled"
        args = "tvshow", 1399, None, None, True, False
        for asker in (quiet, plain, gone):
            self.assertTrue(transform.tmdb_lookup(*args, asker, masked=True)[1])
        transform.ASIDES._drain()
        quiet.settle.assert_called_once()
        quiet.assert_not_called()
        for asker in (plain, gone):
            asker.settle.assert_not_called()
            asker.assert_not_called()
        self.assertEqual(transform.ASIDES.masked, {})

    def test_an_art_less_answer_is_news_only_outside_its_art(self):
        # N291: a stale art entry stands in for the art-less one metadata reads, which
        # merges no art, so TMDb's art-less answer of the same show is no news
        self.aside_queue()
        self.net.answers = [TMDB_TV]
        transform.tmdb_to_canonical("tvshow", 1399)  # the art entry (multiart's)
        bare = json.loads(TMDB_TV)
        del bare["images"]
        args = "tvshow", 1399, None, None, False, False
        for tagline, news in (("Winter is coming.", False), ("Winter is here.", True)):
            self.tick(8 * DAY)  # the art entry stale, and the art-less one
            bare["tagline"] = tagline
            self.net.answers = [json.dumps(bare).encode()]
            asker = self.asker()
            self.assertTrue(transform.tmdb_lookup(*args, asker, masked=True)[1])
            transform.ASIDES._drain()
            self.assertEqual((asker.called, asker.settle.called), (news, not news))

    def test_an_asker_masked_on_two_keys_hears_once_both_end(self):
        # N291: a season's own entry and its show's, both masked: neither a settle nor
        # a re-serve while the other is fetched, so the serve never binds one unmasked
        self.aside_queue()
        answers = {"season": "same", "show": "news"}
        aside = cache.Asides(lambda key, live: answers[key])
        for first, second in (("season", "show"), ("show", "season")):
            both = self.asker()
            aside.ask(first, both, "same", masked=True)
            aside.ask(second, both, "same", masked=True)
            aside._drain()
            both.assert_called_once()  # the news, once both answered
            both.settle.assert_not_called()
            self.assertEqual((aside.held, aside.masked), (set(), {}))
        answers["show"] = "same"
        both = self.asker()
        aside.ask("season", both, "same", masked=True)
        aside.ask("show", both, "same", masked=True)
        aside._drain()
        both.settle.assert_called_once()  # settled once, by the last
        both.assert_not_called()
        plain = self.asker()  # masked on the show alone: its season's news waits
        aside.ask("season", plain, "old")
        aside.ask("show", plain, "same", masked=True)
        answers["season"] = "new"
        aside._drain()
        plain.assert_called_once()  # served once the show answered, with no settle
        plain.settle.assert_not_called()

    def test_aside_decides_a_skip_and_drops_it_in_one_hold(self):
        started = self.aside_queue()
        held = []
        lock = transform.ASIDES.lock
        landed = mock.Mock(current=lambda: held.append(lock.locked()))
        transform.tmdb_to_canonical("tvshow", 1399, aside=landed)
        transform.ASIDES._drain()  # a joiner waits for the hold, then queues anew
        self.assertEqual((held, transform.ASIDES.asked), ([True], {}))
        transform.tmdb_to_canonical("tvshow", 1399, aside=self.asker())
        self.assertEqual(len(transform.ASIDES.queue), 1)  # its own fetch
        self.assertEqual(len(started), 2)

    def test_an_asker_that_joins_before_the_fetch_starts_is_fetched_for(self):
        self.aside_queue()
        gone, joined = self.asker(current=False), self.asker()
        self.net.answers = [TMDB_TV]
        transform.tmdb_to_canonical("tvshow", 1399, aside=gone)
        transform.tmdb_to_canonical("tvshow", 1399, aside=joined)
        transform.ASIDES._drain()
        joined.assert_called_once()

    def test_an_error_before_the_fetch_frees_the_item_and_the_worker(self):
        started = self.aside_queue()
        broken = mock.Mock(current=mock.Mock(side_effect=RuntimeError("gone")))
        transform.tmdb_to_canonical("tvshow", 1399, aside=broken)
        transform.ASIDES._drain()
        self.assertEqual((transform.ASIDES.asked, transform.ASIDES.running), ({}, 0))
        transform.tmdb_to_canonical("tvshow", 1399, aside=self.asker())
        self.assertEqual(len(started), 2)  # asked again: queued again

    def test_aside_with_no_news_tells_nobody(self):
        self.aside_queue()
        self.net.answers = [TMDB_TV, TimeoutError()]
        item = transform.tmdb_to_canonical("tvshow", 1399)
        self.tick(8 * DAY)
        landed = self.asker()
        stale = transform.tmdb_to_canonical("tvshow", 1399, aside=landed)
        self.assertEqual(stale, item)
        stale["properties"].pop("tmdb_trailers", None)  # as metadata does
        stale["Trailer"] = "picked"
        transform.ASIDES._drain()
        self.assertEqual(len(self.net.requests), 2)  # asked, offline
        landed.assert_not_called()

    def test_aside_workers_end_with_the_queue_and_hold_no_exit(self):
        landed = threading.Event()
        asker = mock.Mock(current=lambda: True, side_effect=landed.set)
        self.net.answers = [TMDB_TV]
        transform.tmdb_to_canonical("tvshow", 1399, aside=asker)
        self.assertTrue(landed.wait(5))
        for _ in range(500):  # the worker ends just after its callbacks
            if not transform.ASIDES.running:
                break
            time.sleep(0.01)
        self.assertEqual(transform.ASIDES.running, 0)
        waited = [t for t in threading.enumerate() if not t.daemon]
        self.assertEqual(waited, [threading.main_thread()])  # Kodi joins these

    def test_episode_takes_show_level_keys_only(self):
        self.net.answers = [TMDB_TV]
        episode = transform.tmdb_to_canonical("episode", 1399)
        self.assertEqual(set(episode), {"file", "art", "properties", "Trailer"})
        self.assertTrue(episode["Trailer"].endswith("video_id=trailer-key"))
        self.assertTrue(self.tmdb_row()[0]["Title"])  # one show entry serves both
        transform.tmdb_to_canonical("tvshow", 1399)
        self.assertEqual(len(self.net.requests), 1)

    def test_episode_context_looks_up_its_show(self):
        requests = []

        def rpc(request):
            requests.append(json.loads(request))
            show = {"uniqueid": {"tmdb": "1399"}}
            return json.dumps({"result": {"tvshowdetails": show}})

        patch(self, (sys.modules["xbmc"], "executeJSONRPC", rpc))
        params = {"type": "episode", "id": "5", "tvshowid": "7", "tmdb_id": "63056"}
        ctx = resolve_tmdb_context(params, "ListItem")
        self.assertEqual((ctx["kind"], ctx["tmdb_id"]), ("episode", "1399"))
        self.assertEqual(requests[0]["method"], "VideoLibrary.GetTVShowDetails")
        self.assertEqual(requests[0]["params"]["tvshowid"], 7)
        # Its season's bar, its metadata serve, a later focus: the show asked once
        season = {"type": "season", "id": "40", "tvshowid": "7", "season": "2"}
        for _ in range(3):
            self.assertEqual(
                resolve_tmdb_context(season, "ListItem")["tmdb_id"], "1399"
            )
        self.assertEqual(len(requests), 1)

    def test_no_token_sends_serves_and_logs_nothing(self):
        self.cache.put("tmdb:tvshow:1399:en-US", {"Title": "cached"}, DAY)
        logged = sum(LOG.values())
        for token in ("", " "):
            self.settings["tmdb_access_token"] = token
            self.assertEqual(transform.tmdb_to_canonical("tvshow", 1399), {})
        self.assertEqual((self.net.requests, sum(LOG.values())), ([], logged))

    def test_no_art_reads_the_art_entry(self):
        self.net.answers = [TMDB_TV, TMDB_TV]
        item = transform.tmdb_to_canonical("tvshow", 1399)
        self.assertIn("include_image_language=en%2Cnull", self.net.requests[0].full_url)
        self.assertEqual(
            transform.tmdb_to_canonical("tvshow", 1399, append_artwork=False), item
        )
        self.assertEqual(len(self.net.requests), 1)
        self.cache.clear_all()
        transform.tmdb_to_canonical("tvshow", 1399, append_artwork=False)
        url = self.net.requests[1].full_url
        self.assertIn("append_to_response=videos&", url)
        self.assertNotIn("include_image_language", url)
        self.assertTrue(self.tmdb_row("tmdb:tvshow:1399:en-US|noart")[0])

    def test_cache_only_prefers_a_stale_art_entry(self):
        self.cache.put("tmdb:tvshow:1399:en-US|noart", {"Title": "older"}, DAY)
        self.cache.put("tmdb:tvshow:1399:en-US", {"Title": "renewed"}, DAY)
        self.tick(2 * DAY)
        no_art = dict(append_artwork=False, cache_only=True)
        item = transform.tmdb_to_canonical("tvshow", 1399, **no_art)
        self.assertEqual(item, {"Title": "renewed"})

    def test_no_art_falls_back_to_a_stale_art_entry(self):
        self.net.answers = [TMDB_TV, TimeoutError()]
        item = transform.tmdb_to_canonical("tvshow", 1399)
        self.tick(8 * DAY)
        no_art = dict(append_artwork=False)
        self.assertEqual(
            transform.tmdb_to_canonical("tvshow", 1399, cache_only=True, **no_art), item
        )
        self.assertEqual(len(self.net.requests), 1)  # cache only: no request
        self.assertEqual(transform.tmdb_to_canonical("tvshow", 1399, **no_art), item)
        # The stale art entry is kept in its place for the wait
        self.assertEqual(self.tmdb_row("tmdb:tvshow:1399:en-US|noart"), (item, 300))
        self.assertEqual(transform.tmdb_to_canonical("tvshow", 1399, **no_art), item)
        self.assertEqual(len(self.net.requests), 2)  # no retry inside the 5 minutes

    def test_failed_fetch_prefers_a_stale_art_entry(self):
        renewed = {"Title": "renewed", "properties": {}}
        self.cache.put("tmdb:tvshow:1399:en-US|noart", {"Title": "older"}, DAY)
        self.cache.put("tmdb:tvshow:1399:en-US", renewed, DAY)
        self.tick(2 * DAY)
        self.net.answers = [TimeoutError()]
        for _ in range(2):  # the second read, inside the wait, serves the same
            item = transform.tmdb_to_canonical("tvshow", 1399, append_artwork=False)
            self.assertEqual(item, renewed)
        self.assertEqual(len(self.net.requests), 1)

    def test_next_air_reads_the_cache_only(self):
        day = date.today() + timedelta(days=30)
        next_ep = {"air_date": str(day), "episode_number": 1, "season_number": 3}
        last_ep = {"air_date": "2024-01-01", "episode_number": 8, "season_number": 2}
        tv = json.loads(TMDB_TV) | {
            "next_episode_to_air": next_ep,
            "last_episode_to_air": last_ep,
            "status": "Returning Series",
        }
        handler = object.__new__(handlers.PluginHandlers)
        handler.params, handler.dbtype, handler.again = {}, "", None
        handler.target_item = "Container(50).ListItem"
        labels = {"DBType": "tvshow", "DBID": "7", "UniqueID(tmdb)": "1399"}
        label = lambda path: labels.get(path.rpartition("ListItem.")[2], "")
        with (
            mock.patch("resources.lib.apis.tmdb.context.infolabel", label),
            patch_areas(getLocalizedString="#{}".format),
        ):
            empty = {"show_status": ""}  # what doesn't apply is left out
            self.assertEqual(news(handler, 7), empty)  # nothing cached: no request
            self.assertEqual(self.net.requests, [])
            self.net.answers = [json.dumps(tv).encode()]  # the metadata serve's fetch
            item = transform.tmdb_to_canonical("tvshow", 1399, append_artwork=False)
            last = {"tmdb_last_air_season": "2", "tmdb_last_air_episode": "8"}
            last["tmdb_last_air_date"] = "2024-01-01"
            self.assertLessEqual(last.items(), item["properties"].items())
            self.tick(8 * DAY)  # stale, still served
            when = f"{day.day} #{50 + day.month}"  # Kodi's short month: 51 is Jan
            shown = empty | {
                "next_air": when,
                "next_air_episode": "3x01",
                "next_air_today": "",
                "show_status": "returning",
            }
            # 0, a plugin's show: its episodes aren't looked up
            self.assertEqual(news(handler, 0), shown)
        self.assertEqual(len(self.net.requests), 1)

    def test_next_air_off_looks_nothing_up(self):
        self.settings = {}  # no TMDb token
        handler = object.__new__(handlers.PluginHandlers)
        handler.params, handler.target_item = {}, "Container(50).ListItem"
        handler.again = None
        labels = {"DBType": "tvshow", "DBID": "7"}  # no UniqueID(tmdb): a TVDB show
        label = lambda path: labels.get(path.rpartition("ListItem.")[2], "")
        rpc = mock.Mock(return_value="{}")
        empty = {"show_status": ""}
        with (
            mock.patch("resources.lib.apis.tmdb.context.infolabel", label),
            mock.patch.object(sys.modules["xbmc"], "executeJSONRPC", rpc, create=True),
        ):
            self.assertEqual(news(handler, 7), empty)
            rpc.assert_not_called()  # no uniqueid lookup
            self.settings = {"tmdb_access_token": "v3key"}  # on: looks the id up
            self.assertEqual(news(handler, 7), empty)  # no cache: still empty
        self.assertEqual(rpc.call_count, 1)

    def test_refused_token_warns_once(self):
        warnings = LOG["WARNING"]
        self.net.answers = [http_error(401), http_error(403)]
        self.assertEqual(transform.tmdb_to_canonical("tvshow", 1399), {})
        self.assertEqual(transform.tmdb_to_canonical("movie", 603), {})
        self.assertEqual(len(self.net.requests), 2)
        self.assertEqual(LOG["WARNING"], warnings + 1)

    def test_metadata_keeps_library_plot_and_tagline(self):
        library = {"Plot": "Library plot", "Writer": "Library writer"}
        self.net.answers = [TMDB_TV] * 2
        patch(  # an empty JSON-RPC answer: the album has no album artist
            self,
            (sys.modules["xbmc"], "executeJSONRPC", lambda request: "{}"),
            *area_patches("set_items", lambda items, **kwargs: items),
            *area_patches("kodi_major", lambda: 21),  # Omega
        )
        handler = object.__new__(handlers.PluginHandlers)
        handler.params = {"enrich_with_tmdb": "true"}
        handler.item, handler.dbtype, handler.dbid = False, "tvshow", "7"
        handler.dialog, handler.again = False, None
        handler.target_item = "Container(50).ListItem"
        handler._guard = lambda: mock.Mock(alive=lambda: True)
        handler._get_tmdb_item = lambda **kwargs: (
            transform.tmdb_to_canonical("tvshow", 1399),
            False,
        )
        probes = []
        handler._apply_truncated_label = lambda *a, **kw: probes.append(kw["probe"])
        label = lambda path: library.get(path.rpartition(".")[2], "")
        with item_labels(label):
            (item,) = handler.metadata()
            self.assertEqual(item["Plot"], "Library plot")
            self.assertEqual(item["TagLine"], "Winter is coming.")  # library has none
            # Omega keeps no show tagline: TMDb's as a property too
            self.assertEqual(item["properties"]["tagline"], "Winter is coming.")
            self.assertNotEqual(item["Writers"], ["Library writer"])  # TMDb still wins
            library["Tagline"] = "Library tagline"
            library["Plot"] = ""
            (item,) = handler.metadata()  # a plot only TMDb has: skips the probe
        self.assertEqual(item["TagLine"], "Library tagline")
        self.assertNotIn("tagline", item["properties"])  # Kodi's own (Kodi 22)
        self.assertTrue(item["Plot"].startswith("Seven noble families"))
        handler.dbtype, library["Plot"] = "season", "The library's plot"
        # Omega's season plot is its show's, so TMDb's replaces it; Kodi 22's is its own
        for major, plot in ((21, "Seven noble families"), (22, "The library's plot")):
            with item_labels(label), patch_areas(kodi_major=lambda: major):
                (item,) = handler.metadata()
            self.assertTrue(item["Plot"].startswith(plot))
        self.assertEqual(item["TagLine"], "Library tagline")
        handler.params["truncate_probe"] = "season"
        with item_labels(label):
            handler.metadata()
            handler.dbtype = "episode"  # an episode's plot is its own: keeps the probe
            handler.metadata()
            handler.params["truncate_probe"] = "false"  # a favourite: video skips
            handler.metadata()
            handler._get_tmdb_item, library["Plot"] = lambda **kwargs: ({}, False), ""
            handler.dbtype = "season"  # a favourite season, no plot: still skips
            handler.metadata()
            handler.params["truncate_probe"], handler.dbtype = "false", "album"
            handler.metadata()  # music keeps the probe (an album caption: description)
        expected = [True, False, True, True, False, True, False, False, True]
        self.assertEqual(probes, expected)

    def test_kodi_major_reads_the_build_version(self):
        self.addCleanup(utilities.kodi_major.cache_clear)
        for build, major in (
            ("21.3 (21.3.0) Git:20251004-1b9e48ec41", 21),
            ("22.0-RC2 (21.90.902) Git:20261109-d686683a", 22),  # Piers RC2
        ):
            utilities.kodi_major.cache_clear()
            with mock.patch.object(utilities, "infolabel", lambda label: build):
                self.assertEqual(utilities.kodi_major(), major)

    def test_a_shows_tmdb_ask_marks_the_serve(self):
        patch(
            self,
            (sys.modules["xbmc"], "executeJSONRPC", lambda request: "{}"),
            *area_patches("set_items", lambda items, **kwargs: items),
            (metadata, "infolabel", lambda path: ""),
        )
        handler = object.__new__(handlers.PluginHandlers)
        handler.params = {"enrich_with_tmdb": "true"}
        handler.item, handler.dbid, handler.dialog = False, "7", False
        handler.target_item, handler.again = "Container(50).ListItem", mock.Mock()
        handler._guard = lambda: mock.Mock(alive=lambda: True)
        handler._apply_truncated_label = lambda *args, **kwargs: None
        # asked aside (missing or stale), however soon the fetch ends; a show's alone
        for dbtype, asked in (("tvshow", True), ("tvshow", False), ("movie", True)):
            handler.dbtype = dbtype
            handler._get_tmdb_item = lambda **kwargs: ({}, asked)
            (item,) = handler.metadata()
            marked = item["properties"].get("tmdb_pending") == "true"
            self.assertEqual(marked, asked and dbtype == "tvshow")
        # A season's show entry marks it when asked for its creators, not its bar alone
        handler.dbtype = "season"
        for params, asked in (
            ({"show_creators": "true"}, True),
            ({"show_creators": "true"}, False),
            ({"enrich_with_tmdb": "true"}, True),
        ):
            handler.params = params
            handler._get_tmdb_item = lambda **kwargs: ({}, asked)
            (item,) = handler.metadata()
            marked = item["properties"].get("tmdb_pending") == "true"
            self.assertEqual(marked, asked and "show_creators" in params)

    def test_season_takes_its_shows_creators(self):
        library = {"Plot": "The show's plot", "Studio": "HBO", "Season": "5"}
        library["TvShowDBID"] = "7"  # Omega's season: m_iIdShow, no UniqueID
        rpcs = []

        def rpc(request):
            rpcs.append(json.loads(request)["method"])
            show = {"uniqueid": {"tmdb": "1399"}}
            return json.dumps({"result": {"tvshowdetails": show}})

        patch(
            self,
            (sys.modules["xbmc"], "executeJSONRPC", rpc),
            *area_patches("set_items", lambda items, **kwargs: items),
        )
        self.net.answers = [TMDB_TV]
        transform.tmdb_to_canonical("tvshow", 1399)  # the show's own serve
        handler = object.__new__(handlers.PluginHandlers)
        handler.params = {"type": "season", "id": "3", "show_creators": "true"}
        handler.item, handler.dbtype, handler.dbid = False, "season", "3"
        handler.dialog, handler.again = False, mock.Mock()  # served
        handler.target_item = "Container(50).ListItem"
        handler._guard = lambda: mock.Mock(alive=lambda: True)
        handler._apply_truncated_label = lambda *a, **kw: None
        label = lambda path: library.get(path.rpartition(".")[2], "")
        with item_labels(label), mock.patch.object(context, "infolabel", label):
            (item,) = handler.metadata()  # no request: net.answers is empty
            del handler.params["show_creators"]  # opt-in
            (plain,) = handler.metadata()
        self.assertEqual(item["Writers"], ["David Benioff", "D. B. Weiss"])
        self.assertEqual(item["Plot"], "The show's plot")  # nothing else of the show's
        self.assertEqual((item["Studios"], item["properties"]["dbid"]), ("HBO", "3"))
        self.assertEqual(item["Title"], "")
        self.assertFalse(plain["Writers"])
        self.assertEqual(rpcs, ["VideoLibrary.GetTVShowDetails"])
        handler.again.assert_not_called()
        # Browsing seasons (enrich_with_tmdb, no show_creators): the show's entry is
        # read too, asked aside, so its bar's airing renews (11A) and can follow (12A)
        asks = []
        handler._get_tmdb_item = lambda **kw: asks.append(kw) or (None, False)
        handler.params["enrich_with_tmdb"] = "true"
        with item_labels(label):
            (browsed,) = handler.metadata()
        self.assertEqual([ask.get("show", False) for ask in asks], [False, True])
        self.assertEqual(asks[1]["aside"], handler.again)
        self.assertFalse(browsed["Writers"])  # creators only with show_creators

    def test_metadata_tagline_quotes(self):
        handler = object.__new__(handlers.PluginHandlers)
        handler.params = {}
        handler.item, handler.dbtype, handler.dbid = False, "movie", "7"
        handler.dialog, handler.again = False, None
        handler.target_item = "Container(50).ListItem"
        handler._guard = lambda: mock.Mock(alive=lambda: True)
        fetched = mock.Mock()
        tagline = 'Putting the "criminal" in "criminal lawyer."'
        fetched.return_value.fetch_data = lambda **kwargs: {
            "label": "",
            "Plot": "",
            "TagLine": tagline,
            "Title": "",
            "properties": {},
        }
        with patch_areas(DataHandler=fetched), patch_areas(
            set_items=lambda items, **kwargs: items
        ):
            (item,) = handler.metadata()
            self.assertNotIn("clean_tagline", item["properties"])  # off by default
            handler.params["tagline_quotes"] = "single"
            (item,) = handler.metadata()
            tagline = ""  # no tagline: no property
            (empty,) = handler.metadata()
        clean = "Putting the ‘criminal’ in ‘criminal lawyer.’"
        self.assertEqual(item["properties"]["clean_tagline"], clean)
        self.assertNotIn("clean_tagline", empty["properties"])
        for text, expected in (
            ('"Winter is coming."', "Winter is coming."),  # a wrapping pair goes
            ("“Winter is coming.”", "Winter is coming."),
            ('"Yes" or "No"', "‘Yes’ or ‘No’"),  # two pairs: both stay, single
            ('The (“true”) story—"or not"', "The (‘true’) story—‘or not’"),
            ('It\'s a "trap"', "It's a ‘trap’"),
            ("No quotes.", "No quotes."),
        ):
            self.assertEqual(single_quotes(text), expected)

    def test_truncated_label_probe(self):
        handler = object.__new__(handlers.PluginHandlers)
        handler.params = {
            "truncate_font": "description_l",
            "truncate_label_id": "6009",
            "truncate_width": "520",
        }
        probe = lambda path: "Probe" if path == "Control.GetLabel(6009)" else ""
        clamp = lambda text, **kwargs: text
        with patch_areas(infolabel=probe), patch_areas(clamp_text=clamp):
            probed = handler._probe_text("truncate_label_id")
            for use_probe, expected in ((True, "Probe"), (False, "Merged")):
                data = {}
                handler._apply_truncated_label(
                    data,
                    target="ListItem",
                    default_text="Merged",
                    probe=use_probe,
                    probed=probed,
                )
                self.assertEqual(data["properties"]["truncated_label"], expected)

    def test_truncated_title(self):
        handler = object.__new__(handlers.PluginHandlers)
        handler.params = {
            "truncate_title_font": "title_identity",
            "truncate_title_id": "6036",
            "truncate_title_width": "20",
        }
        lines = {"Fits on one": ["Fits on one"], "Two. Long": ["Two.", "Long"]}
        clamp = lambda text, **kwargs: "[CR]".join(lines.get(text, ["Cut..."]))
        for title, expected in (
            ("Fits on one", None),
            ("Two. Long", None),
            ("Stop! A title far too long", "Cut..."),
        ):
            data = {}
            with patch_areas(clamp_text=clamp):
                handler._apply_truncated_title(data, title)
            self.assertEqual(
                data.get("properties", {}).get("truncated_title"), expected
            )
        data, handler.params = {}, {}  # a view with no title params: no read
        self.assertEqual(handler._probe_text("truncate_title_id"), "")
        handler._apply_truncated_title(data, "")
        self.assertEqual(data, {})
        for width in ("0", None):  # width 0 or absent turns it off, a title or not
            handler.params = {"truncate_title_width": width} if width else {}
            handler._apply_truncated_title(data, "Stop! A title far too long")
            self.assertEqual(data, {})
        handler.params = {"truncate_title_width": "20"}  # no font: skipped, warned
        logged = mock.Mock()
        with patch_areas(log=logged):
            handler._apply_truncated_title(data, "Stop! A title far too long")
        self.assertEqual(data, {})
        logged.warning.assert_called_once()

    def test_metadata_reads_probes_before_tmdb(self):
        handler = object.__new__(handlers.PluginHandlers)
        handler.params = {
            "enrich_with_tmdb": "true",
            "truncate_font": "description_l",
            "truncate_label_id": "6009",
            "truncate_title_font": "title_identity",
            "truncate_title_id": "6036",
            "truncate_title_width": "20",
            "truncate_width": "20",
        }
        handler.item, handler.dbtype, handler.dbid = False, "movie", "7"
        handler.dialog, handler.again = False, None
        handler.target_item = "Container(50).ListItem"
        handler._guard = lambda: mock.Mock(alive=lambda: True)
        shown = {"6009": "This plot", "6036": "This title"}
        asides = []

        def follow_rail(**kwargs):
            shown.update({"6009": "Rail plot", "6036": "Rail title"})
            asides.append(kwargs["aside"])
            return None, False

        handler._get_tmdb_item = follow_rail
        probe = lambda path: shown.get(path[17:21], "")
        clamp = lambda text, **kwargs: f"{text}..."
        fetched = mock.Mock()
        fetched.return_value.fetch_data.return_value = {
            "label": "",
            "Plot": "This plot",
            "TagLine": "",
            "Title": "",
            "properties": {},
        }
        with patch_areas(infolabel=probe), patch_areas(clamp_text=clamp), patch_areas(
            DataHandler=fetched
        ), patch_areas(set_items=lambda items, **kwargs: items):
            (item,) = handler.metadata()
            props = dict(item["properties"])
            handler.again = mock.Mock()  # served: TMDb is fetched aside
            handler.metadata()
        self.assertEqual(props["truncated_label"], "This plot...")
        self.assertEqual(props["truncated_title"], "This title...")
        self.assertEqual(asides, [None, handler.again])

    def test_fit_lines_sentences(self):
        font = mock.Mock(getlength=len)
        text = "Stop! Or my mother will shoot at the whole town"
        self.assertEqual(fit_lines(font, text, 10, 2), ["Stop!"])
        cut = fit_lines(font, text, 10, 2, sentences=False)
        self.assertEqual(cut, ["Stop! Or", "my..."])

    def test_fit_lines_spaceless_line(self):
        font = mock.Mock(getlength=len)
        text = "abcdefghijklmnopqrstuvwxyz"  # cut at a character: no space to back to
        self.assertEqual(fit_lines(font, text, 10, 2), ["abcdefghij", "klmnopq..."])
        self.assertEqual(
            fit_lines(font, "one two three four five six", 10, 2),
            ["one two", "three..."],
        )


def album(albumid, title, year, artistid=(4,)):
    """A library album row as AudioLibrary.GetAlbums returns it (fields used here)."""
    return {"albumid": albumid, "title": title, "year": year, "artistid": [*artistid]}


ALBUM_ROWS = [
    album(1, "Gorillaz", 2001),
    album(2, "Demon Days", 2005),
    album(3, "Demon Days (Deluxe Edition)", 2006),  # its songs are Demon Days' too
    album(4, "Plastic Beach", 2010),
    album(5, "Song Machine, Season One", 2020),  # no song in the fixture
    album(6, "Cracker Island", 2023),
]
# The fixture's 1st, 2nd, 3rd, 4th and 8th recordings, by title (untagged)
ALBUM_SONGS = [
    song(1, "Clint Eastwood", 2001, album="Gorillaz", albumid=1),
    song(2, "Feel Good Inc.", 2005, album="Demon Days", albumid=2),
    song(3, "DARE", 2005, album="Demon Days", albumid=2),
    song(4, "Feel Good Inc.", 2006, album="Demon Days (Deluxe Edition)", albumid=3),
    song(5, "On Melancholy Hill", 2010, album="Plastic Beach", albumid=4),
    song(6, "Rhinestone Eyes", 2010, album="Plastic Beach", albumid=4),
]


class CreatorCreditsTest(Base):
    """creator_credits: the library films and shows by a show's creators."""

    def setUp(self):
        super().setUp()
        self.settings = {"tmdb_access_token": "v3key"}
        self.calls = []
        shows = [  # title, original title, ids, year
            (
                2,
                "Le Problème à trois corps",
                "3 Body Problem",
                {"tmdb": "108545"},
                2024,
            ),
            (5, "3 Body Problem", "3 Body Problem", {"tmdb": "204541"}, 2023),
            (4, "Westworld", "Westworld", {"tvdb": "296762"}, 2016),
            (6, "Westworld", "Westworld", {"tmdb": "1"}, 1980),  # not theirs
            (3, "House of the Dragon", "House of the Dragon", {"tmdb": "94997"}, 2022),
            (1, "Game of Thrones", "Game of Thrones", {"tmdb": "1399"}, 2011),
        ]
        episodes = [  # show, title, writers
            (1, "Game of Thrones", ["David Benioff", "D. B. Weiss"]),
            (4, "Westworld", ["D. B. Weiss"]),
            (2, "Le Problème à trois corps", ["David Benioff"]),  # and created: once
            (3, "House of the Dragon", ["Ryan Condal"]),
        ]
        movies = [  # title, year, writers
            (12, "Gone", 2020, ["Someone Else"]),
            (11, "X-Men Origins: Wolverine", 2009, ["David Benioff", "Skip Woods"]),
            (10, "Troy", 2004, ["David Benioff"]),
        ]

        def rpc(request):
            request = json.loads(request)
            method, params = request["method"], request["params"]
            self.calls.append((method, params))
            rule = params["filter"]["and"][0]
            if method == "VideoLibrary.GetMovies":
                rows = [
                    {"movieid": dbid, "title": title, "year": year, "votes": "10000"}
                    for dbid, title, year, writers in movies
                    if set(writers) & set(rule["value"])
                ]
                end = params.get("limits", {}).get("end")
                return json.dumps({"result": {"movies": rows[:end]}})
            if method == "VideoLibrary.GetEpisodes":
                rows = [
                    {"tvshowid": dbid, "showtitle": title}
                    for dbid, title, writers in episodes
                    if set(writers) & set(rule["value"])
                ]
                return json.dumps({"result": {"episodes": rows}})
            by_title, by_original = rule["or"]
            rows = [
                {"tvshowid": dbid, "uniqueid": ids, "year": year, "votes": "900"}
                for dbid, title, original, ids, year in shows
                if title in by_title["value"] or original in by_original["value"]
            ]
            return json.dumps({"result": {"tvshows": rows}})

        patch(
            self,
            (sys.modules["xbmc"], "executeJSONRPC", rpc),
            *area_patches("set_plugincontent", lambda **kwargs: None),
            *area_patches(
                "build_items",
                lambda rows, kind, *a: [(kind, r[f"{kind}id"]) for r in rows],
            ),
        )
        self.handler = object.__new__(handlers.PluginHandlers)
        self.handler.params = {"type": "tvshow", "id": "1", "tmdb_id": "1399"}
        self.handler.target_item, self.handler.limit = "ListItem", None

    def answer(self):
        weiss = json.loads(TMDB_CREATOR) | {"id": 228068}
        self.net.answers = [TMDB_TV, TMDB_CREATOR, json.dumps(weiss).encode()]

    def test_the_creators_other_shows_and_films(self):
        self.answer()
        # 3 Body Problem by TMDb's Creator credit, found by its original title (not
        # the same-titled show, by its id); Westworld for an episode Weiss wrote (with
        # no TMDb id, not the same-titled show); Benioff's films; not the show itself,
        # a show they only produced, nor a film someone else wrote. Newest first
        self.assertEqual(
            self.handler.creator_credits(),
            [("tvshow", 2), ("tvshow", 4), ("movie", 11), ("movie", 10)],
        )
        methods = [method for method, params in self.calls]
        self.assertEqual(  # one query a type, the names batched
            methods,
            [
                "VideoLibrary.GetMovies",
                "VideoLibrary.GetEpisodes",
                "VideoLibrary.GetTVShows",
            ],
        )
        names = ["D. B. Weiss", "David Benioff"]
        writers = {"field": "writers", "operator": "is", "value": names}
        self.assertEqual(self.calls[0][1]["filter"], {"and": [writers]})
        self.assertEqual(self.calls[1][1]["filter"], {"and": [writers]})
        self.assertEqual(self.calls[1][1]["properties"], ["tvshowid", "showtitle"])
        self.assertIn("uniqueid", self.calls[2][1]["properties"])
        newest = {"method": "year", "order": "descending"}
        self.assertEqual(self.calls[0][1]["sort"], newest)
        self.assertEqual(self.calls[2][1]["sort"], newest)
        urls = [request.full_url for request in self.net.requests]
        self.assertTrue(
            urls[1].startswith("https://api.themoviedb.org/3/person/9813/tv_credits?")
        )
        self.assertTrue(
            urls[2].startswith("https://api.themoviedb.org/3/person/228068/tv_credits?")
        )
        shows = [
            {"id": 1399, "names": ["Game of Thrones"]},
            {"id": 108545, "names": ["3 Body Problem"]},
        ]
        self.assertEqual(self.row("9813", "tmdb:creator:"), (shows, 7 * DAY))
        self.tick(6 * DAY)  # cached: no request, the same list
        self.assertEqual(len(self.handler.creator_credits()), 4)
        self.assertEqual(len(self.net.requests), 3)

    def test_limit_and_sort_cut_the_merged_list(self):
        self.answer()
        self.handler.params["sort"] = "votes"  # strings: the films' "10000" leads "900"
        self.handler.limit = 3
        self.assertEqual(
            self.handler.creator_credits(),
            [("movie", 11), ("movie", 10), ("tvshow", 2)],
        )
        self.assertEqual(self.calls[0][1]["limits"], {"start": 0, "end": 3})

    def test_no_creators_asks_no_person(self):
        tv = json.loads(TMDB_TV) | {"created_by": []}
        self.net.answers = [json.dumps(tv).encode()]
        self.assertIsNone(self.handler.creator_credits())
        self.assertEqual((len(self.net.requests), self.calls), (1, []))

    def test_off_sends_nothing(self):
        self.settings = {}
        self.assertIsNone(self.handler.creator_credits())
        self.assertEqual((self.net.requests, self.calls), ([], []))


class SimilarTitlesTest(Base):
    """similar_titles: TMDb's recommendations owned, then the closest by genre."""

    FILMS = [  # id, title, original title, ids, year, genres, rating, age rating
        (1, "Abigail", "", "1111873", 2024, ["Horror", "Comedy"], 6.7, "18"),
        (2, "Shaun of the Dead", "", "747", 2004, ["Horror", "Comedy"], 7.5, "15"),
        (3, "Sing", "", "335797", 2016, ["Family", "Comedy"], 7.1, "U"),
        (4, "The Shining", "", "694", 1980, ["Horror"], 8.2, "18"),
        (5, "Halloween", "", "948", 1978, ["Horror"], 7.6, "18"),
        (6, "Airplane!", "", "813", 1980, ["Comedy"], 7.3, "PG"),
        (7, "Wedding Nightmare", "Ready or Not", "567609", 2019, ["Horror"], 6.9, ""),
        (8, "Moon", "", "17431", 2009, ["Sci-Fi", "Drama"], 7.6, "15"),
        (9, "Halloween", "", "", 2007, ["Horror"], 5.8, "18"),
        (10, "Casper", "", "8839", 1995, ["Family", "Comedy"], 6.2, "Rated PG"),
        (11, "Superbad", "", "8363", 2007, ["Comedy"], 7.2, "15"),
        (12, "Dune", "", "438631", 2021, ["Science Fiction"], 8.0, "12A"),
        (13, "Barry Lyndon", "", "3175", 1975, ["Drama"], 7.8, "PG"),
        (14, "Paddington", "", "116149", 2014, ["Family", "Comedy"], 7.0, "PG"),
    ]

    def setUp(self):
        super().setUp()
        self.settings = {"tmdb_access_token": "v3key"}
        self.calls = []

        def rpc(request):
            request = json.loads(request)
            method, params = request["method"], request["params"]
            self.calls.append((method, params))
            rows = [
                {
                    "movieid": dbid,
                    "tvshowid": dbid,
                    "label": title,
                    "title": title,
                    "originaltitle": original or title,
                    "genre": genres,
                    "rating": rating,
                    "mpaa": mpaa,
                    "year": year,
                    "uniqueid": {"tmdb": uid} if uid else {"imdb": f"tt{dbid}"},
                }
                for dbid, title, original, uid, year, genres, rating, mpaa in self.FILMS
            ]
            kind = "movie" if "Movie" in method else "tvshow"
            if method.endswith("Details"):
                row = next(r for r in rows if r["movieid"] == params[f"{kind}id"])
                row = {name: row[name] for name in params["properties"]}
                return json.dumps({"result": {f"{kind}details": row}})
            for rule in params.get("filter", {}).get("and", []):
                rules = rule.get("or", [rule])
                rows = [
                    row
                    for row in rows
                    if any(row[each["field"]] in each["value"] for each in rules)
                ]
            return json.dumps({"result": {f"{kind}s": rows}})

        patch(
            self,
            (sys.modules["xbmc"], "executeJSONRPC", rpc),
            *area_patches("set_plugincontent", lambda **kwargs: None),
            *area_patches(
                "build_items",
                lambda rows, kind, *a: [row[f"{kind}id"] for row in rows],
            ),
        )
        self.net.answers = [
            json.dumps(
                {
                    "results": [
                        {
                            "id": uid,
                            "title": title,
                            "original_title": title,
                            "release_date": date,
                        }
                        for uid, title, date in (
                            (567609, "Ready or Not", "2019-08-21"),
                            (99, "Not owned", None),
                            (335797, "Sing", "2016-11-23"),
                            (2082, "Halloween", "2007-08-31"),
                        )
                    ]
                }
            ).encode()
        ]

    def similar(self, **params):
        params = {
            "info": "similar_titles",
            "type": "movie",
            "id": "1",
            "family_apart": "true",
        } | params
        return handlers.PluginHandlers(params).similar_titles()

    def test_recommendations_owned_then_the_closest(self):
        # Ready or Not by its original title, the 2007 Halloween, with no TMDb id, by its
        # year; then the one with both genres, a genre each by rating; not itself, nor a
        # title sharing none, nor a children's one
        titles = self.similar()
        self.assertEqual(titles, [7, 9, 2, 4, 5, 6, 11])
        url = self.net.requests[0].full_url
        path = "https://api.themoviedb.org/3/movie/1111873/recommendations?"
        self.assertTrue(url.startswith(path))
        self.assertEqual(self.similar(limit="3"), titles[:3])
        self.assertEqual(len(self.net.requests), 1)  # cached
        self.assertEqual(len(self.calls), 8)

    def test_a_childrens_title_lists_what_suits_children(self):
        self.settings = {}
        # Airplane! is rated PG; Superbad, a comedy too, 15
        self.assertEqual(self.similar(id="3"), [14, 10, 6])
        self.assertIn(11, self.similar(id="3", family_apart="false"))
        self.assertIn(3, self.similar(family_apart="false"))

    def test_no_token_asks_nothing(self):
        self.settings = {}
        self.assertEqual(self.similar(), [2, 4, 5, 7, 9, 6, 11])
        self.assertEqual(self.net.requests, [])

    def test_a_failed_request_leaves_the_genre_match(self):
        self.net.answers = [URLError("down")]
        self.assertEqual(self.similar(), [2, 4, 5, 7, 9, 6, 11])

    def test_a_movie_is_asked_by_its_imdb_id(self):
        self.similar(id="9")
        self.assertIn("/movie/tt9/recommendations", self.net.requests[0].full_url)

    def test_two_names_of_one_genre(self):
        self.settings = {}
        self.assertEqual(self.similar(id="8"), [12, 13])

    def test_a_title_not_in_the_library(self):
        self.settings = {}
        titles = self.similar(id="", label="Horror / Comedy")
        self.assertEqual(titles, [2, 1, 4, 5, 7, 9, 6, 11])
        titles.remove(1)
        own = {"label": "Horror / Comedy", "exclude_value": "Abigail"}
        self.assertEqual(self.similar(id="", **own), titles)
        self.assertIsNone(self.similar(id="", label=""))

    def test_an_episode_by_its_show(self):
        self.settings = {}
        titles = self.similar(id="8", tvshowid="1", type="tvshow", limit="2")
        self.assertEqual(titles, [2, 4])
        self.assertIsNone(self.similar(type="musicvideo"))


class AudienceTest(unittest.TestCase):
    """shared/audience.py: age ratings read, and which titles go together."""

    def test_rated_age(self):
        for mpaa, age in {
            "U": 0,
            "UK:PG": 8,
            "12A": 12,
            "Rated PG-13": 13,
            "Rated15": 15,
            "Rated R": 17,
            "PT:M/6": 6,
            "U/A": None,
            "U/A 7+": 7,
            "IN:U/A 13+": 13,
            "U/A 16+": 16,
            "UK:12A / US:PG-13": 13,
            "US:R / UK:15": 17,
            "UK:15 / US:R": 17,
            "FSK-16": 16,
            "TV-Y7-FV": 7,
            "TV-MA": 17,
            "15 / Btl": 15,
            "Not Rated": None,
            "": None,
        }.items():
            self.assertEqual(audience.rated_age(mpaa), age, mpaa)

    def test_own_rating(self):
        for system, own in {
            "BBFC": "UK:15",
            "MPAA": "US:R",
            "FSK": "UK:15 / US:R",
            "": "UK:15 / US:R",
        }.items():
            self.assertEqual(audience.own_rating("UK:15 / US:R", system), own)
        for mpaa in ("Rated PG-13", "UK:Exempt / US:R"):
            self.assertEqual(audience.own_rating(mpaa, "BBFC"), mpaa)

    def test_same_audience(self):
        titles = {
            name: {"genre": genres, "mpaa": mpaa}
            for name, genres, mpaa in (
                ("cartoon", ["Animation", "Action"], "PG"),
                ("family", ["Family"], ""),
                ("older family", ["Family"], "12A"),
                ("family horror", ["Family", "Horror"], "PG"),
                ("adult cartoon", ["Animation", "Comedy"], "18"),
                ("classic", ["Drama"], "U"),
                ("unrated", ["Drama"], ""),
            )
        }
        kept = lambda name: [
            other
            for other, row in titles.items()
            if row in audience.same_audience(titles[name], [*titles.values()])
        ]
        childrens = ["cartoon", "family", "older family", "classic"]
        self.assertEqual(kept("cartoon"), childrens)
        # Unrated or U: none rated 12
        childrens.remove("older family")
        self.assertEqual(kept("family"), childrens)
        rest = [name for name in titles if name != "family"]
        for name in ("older family", "family horror", "adult cartoon", "classic"):
            self.assertEqual(kept(name), rest)


class DiscographyTest(Base):
    def setUp(self):
        super().setUp()
        self.calls = []

        def rpc(request):
            method = json.loads(request)["method"]
            self.calls.append(method)
            if method == "AudioLibrary.GetArtistDetails":
                return json.dumps(
                    {
                        "result": {
                            "artistdetails": {
                                "artist": "Gorillaz",
                                "label": "Gorillaz",
                                "musicbrainzartistid": [GORILLAZ],
                            }
                        }
                    }
                )
            if method == "AudioLibrary.GetAlbums":
                return json.dumps({"result": {"albums": ALBUM_ROWS}})
            return json.dumps({"result": {"songs": ALBUM_SONGS}})

        patch(
            self,
            (sys.modules["xbmc"], "executeJSONRPC", rpc),
            *area_patches("set_plugincontent", lambda **kwargs: None),
            *area_patches("library_item", lambda row, type: row["albumid"]),
        )
        self.handler = object.__new__(handlers.PluginHandlers)
        self.handler.params = {"info": "discography", "id": "4"}
        self.handler.dbid, self.handler.limit = "4", None

    def test_rank(self):
        # Demon Days sums Feel Good Inc. (1st) and DARE (3rd); the deluxe copy gets no
        # credit (one song per title, the earliest); then the unranked newest first
        rows = [
            [row["recording_mbid"], row["recording_name"]]
            for row in json.loads(FIXTURE)
        ]
        ranked = rank_albums([(1, rows)], ALBUM_SONGS, ALBUM_ROWS)
        self.assertEqual([row["albumid"] for row in ranked], [2, 4, 1, 6, 5, 3])

    def test_no_rankings_is_date_order(self):
        self.assertEqual(
            [row["albumid"] for row in rank_albums([], [], ALBUM_ROWS)],
            [6, 5, 4, 3, 2, 1],
        )

    def test_off_is_date_order_without_requests(self):
        self.settings["listenbrainz_token"] = " "
        self.assertEqual(self.handler.discography(), [6, 5, 4, 3, 2, 1])
        self.assertEqual(self.calls, ["AudioLibrary.GetAlbums"])
        self.assertEqual(self.net.requests, [])

    def test_on(self):
        self.net.answers = [FIXTURE]
        self.assertEqual(self.handler.discography(), [2, 4, 1, 6, 5, 3])
        self.assertTrue(
            self.net.requests[0].full_url.endswith(
                f"top-recordings-for-artist/{GORILLAZ}"
            )
        )
        self.assertIsNotNone(self.cache.get(f"listenbrainz:top-recordings:{GORILLAZ}"))

    def test_offline_is_date_order(self):
        self.net.answers = [URLError("offline")]
        self.assertEqual(self.handler.discography(), [6, 5, 4, 3, 2, 1])


def qotsa(songid, title, album, albumid, year, playcount=0):
    """A Queens of the Stone Age library song (untagged, as many libraries are)."""
    return song(songid, title, year, playcount, "", album, albumid)


QOTSA_SONGS = [
    qotsa(1, "No One Knows", "Songs for the Deaf", 2, 2002),
    qotsa(2, "Go With the Flow", "Songs for the Deaf", 2, 2002),
    qotsa(3, "First It Giveth", "Songs for the Deaf", 2, 2002),
    qotsa(4, "The Lost Art of Keeping a Secret", "Rated R", 1, 2000),
    qotsa(5, "Feel Good Hit of the Summer", "Rated R", 1, 2000, 4),
    qotsa(6, "Little Sister", "Lullabies to Paralyze", 3, 2005),
    qotsa(7, "In My Head", "Lullabies to Paralyze", 3, 2005),
    qotsa(8, "Make It Wit Chu", "Era Vulgaris", 4, 2007),
    qotsa(9, "I Sat by the Ocean", "...Like Clockwork", 5, 2013),
    qotsa(10, "If I Had a Tail", "...Like Clockwork", 5, 2013),
    qotsa(11, "Feet Don't Fail Me", "Villains", 6, 2017),
    qotsa(12, "The Way You Used to Do", "Villains", 6, 2017),
    qotsa(13, "Paper Machete", "In Times New Roman...", 7, 2023),
    qotsa(14, "Insignificant Other", "Perfecth", 8, 2026),
    qotsa(15, "Mono", "Perfecth", 8, 2026),
    qotsa(16, "Easy Street", "Perfecth", 8, 2026),
    qotsa(17, "It's Only Love", "Perfecth", 8, 2026, 2),  # not in Deezer's 100
]
QOTSA_ALBUMS = [
    album(1, "Rated R", 2000),
    album(2, "Songs for the Deaf", 2002),
    album(3, "Lullabies to Paralyze", 2005),
    album(4, "Era Vulgaris", 2007),
    album(5, "...Like Clockwork", 2013),
    album(6, "Villains", 2017),
    album(7, "In Times New Roman...", 2023),
    album(8, "Perfecth", 2026),
]
DEEZER_ROWS = [
    ["", row["title_short"], row["album"]["title"]]
    for row in json.loads(DEEZER_TOP)["data"]
]
# ListenBrainz's all-time order for the same songs, hand-made in its answer's shape
QOTSA_LISTENS = json.dumps(
    [
        {"recording_mbid": f"mbid-{n}", "recording_name": title}
        for n, title in enumerate(
            [
                "No One Knows",
                "Go With the Flow",
                "Little Sister",
                "First It Giveth",
                "Make It Wit Chu",
                "In My Head",
                "Feel Good Hit of the Summer",
                "The Lost Art of Keeping a Secret",
            ]
        )
    ]
).encode()


def deezer_top(*tracks):
    """A Deezer top-tracks answer with (title, album title) tracks."""
    data = [
        {"title_short": title, "album": {"title": album}} for title, album in tracks
    ]
    return json.dumps({"data": data}).encode()


def deezer_search(*artists):
    """A Deezer artist search answer with (id, name, fans) artists."""
    data = [{"id": id, "name": name, "nb_fan": fans} for id, name, fans in artists]
    return json.dumps({"data": data}).encode()


def deezer_releases(*releases):
    """A Deezer artist-albums answer with (title, record type) releases."""
    data = [{"title": title, "record_type": kind} for title, kind in releases]
    return json.dumps({"data": data}).encode()


# Jay-Z's library is Watch the Throne alone: none of it in Deezer's top tracks but
# one censored title, from a compilation (Ash's log, 17 Nov; N81)
THRONE = [
    song(n, title, 2011, album="Watch the Throne", albumid=1)
    for n, title in enumerate(
        ["No Church in the Wild", "Lift Off", "Niggas in Paris", "Otis", "New Day"], 1
    )
]
JAYZ_SEARCH = deezer_search((1309, "JAY Z", 3_584_796), (412481021, "JAŸ-Z", 2484))
JAYZ_TOP = deezer_top(
    ("Empire State of Mind", "The Blueprint 3"),
    ("Ni**as in Paris", "Once Upon a Time in 2011"),
    ("99 Problems", "The Black Album"),
)


class BlendTest(unittest.TestCase):
    def test_fused(self):
        scores = fused([(1, "ab"), (1, "cd")])
        self.assertEqual(sorted(scores, key=scores.get, reverse=True)[:2], ["a", "c"])
        both = fused([(1, "ab"), (1, "cb")])
        self.assertEqual(max(both, key=both.get), "b")  # in both beats first in one
        self.assertEqual(fused([(1, "aab")]), fused([(1, "ab")]))  # once, first place

    def test_deezer_order(self):
        ranked = [row["songid"] for row in rank_songs([(1, DEEZER_ROWS)], QOTSA_SONGS)]
        # Deezer's order: two classics, Perfecth, then the rest; It's Only Love isn't
        # in the 100 but is played, so it closes the list
        self.assertEqual(
            ranked, [1, 2, 14, 15, 16, 6, 9, 8, 12, 4, 3, 10, 11, 7, 13, 5, 17]
        )

    def test_blend(self):
        listens = [
            [row["recording_mbid"], row["recording_name"]]
            for row in json.loads(QOTSA_LISTENS)
        ]
        ranked = rank_songs([(1, listens), (1, DEEZER_ROWS)], QOTSA_SONGS)
        # Songs both rank lead; Perfecth follows those, ahead of the rest
        self.assertEqual(
            [row["songid"] for row in ranked],
            [1, 2, 6, 8, 3, 4, 7, 5, 14, 15, 16, 9, 12, 10, 11, 13, 17],
        )

    def test_versions_and_singles(self):
        titles = [title for _, title, _ in DEEZER_ROWS]
        self.assertIn("First It Giveth", titles)  # title_short: no "(Album Version)"
        self.assertEqual(titles.count("Make It Wit Chu"), 2)  # album track and single
        ranked = rank_songs([(1, DEEZER_ROWS)], QOTSA_SONGS)
        self.assertEqual(len(ranked), len({row["songid"] for row in ranked}))

    def test_one_per_title_earliest(self):
        songs = [song(1, "A", 2000), song(2, "A", 2001, 5), song(3, "B", 2000, 1)]
        ranked = rank_songs([(1, [["", "A"]])], songs)
        self.assertEqual([row["songid"] for row in ranked], [1, 3])  # earliest A

    def test_album_credit(self):
        # Songs for the Deaf leads (two classics), Perfecth next (three songs high)
        ranked = rank_albums([(1, DEEZER_ROWS)], QOTSA_SONGS, QOTSA_ALBUMS)
        self.assertEqual([row["albumid"] for row in ranked], [2, 8, 5, 3, 6, 1, 4, 7])
        # a song credits the album standing for its title, as on Top songs
        live = [qotsa(20, "Mono", "Alive", 9, 2027), *QOTSA_SONGS]
        albums = [*QOTSA_ALBUMS, album(9, "Alive", 2027)]
        ranked = rank_albums([(1, [["", "Mono", "Alive"]])], live, albums)
        self.assertEqual(ranked[0]["albumid"], 8)

    def test_same_year_single_yields_to_its_album(self):
        single = qotsa(30, "Mono", "Mono", 10, 2026)  # scanned before the album
        albums = [*QOTSA_ALBUMS, album(10, "Mono", 2026)]
        ranked = rank_albums([(1, [["", "Mono"]])], [single, *QOTSA_SONGS], albums)
        self.assertEqual(ranked[0]["albumid"], 8)
        self.assertEqual(
            rank_songs([(1, [["", "Mono"]])], [single, *QOTSA_SONGS])[0],
            QOTSA_SONGS[14],
        )

    def test_same_year_editions_keep_scan_order(self):
        titles = ["Insignificant Other", "Mono", "Easy Street", "It's Only Love", "X"]
        deluxe = [
            qotsa(40 + n, t, "Perfecth (Deluxe)", 11, 2026)
            for n, t in enumerate(titles)
        ]
        albums = [*QOTSA_ALBUMS, album(11, "Perfecth (Deluxe)", 2026)]
        for songs, first in ((deluxe + QOTSA_SONGS, 11), (QOTSA_SONGS + deluxe, 8)):
            ranked = rank_albums([(1, [["", "Mono"]])], songs, albums)
            self.assertEqual(ranked[0]["albumid"], first)

    def test_singles_count_songs_by_title(self):
        # a remix EP of one title is a single too: the earlier single, scanned first
        single = qotsa(30, "Mono", "Mono", 10, 2025)
        ep = [
            qotsa(50 + n, f"Mono (Remix {n})", "Mono (Remixes)", 12, 2025)
            for n in range(5)
        ]
        albums = [
            *QOTSA_ALBUMS,
            album(10, "Mono", 2025),
            album(12, "Mono (Remixes)", 2025),
        ]
        ranked = rank_albums([(1, [["", "Mono"]])], [single, *ep, *QOTSA_SONGS], albums)
        self.assertEqual(ranked[0]["albumid"], 10)
        # a 4-track maxi-single of three songs yields to its same-year album
        titles = ["Mono", "Mono (Radio Edit)", "Wicked Ways", "Sunday Morning"]
        maxi = [qotsa(60 + n, t, "Mono", 10, 2026) for n, t in enumerate(titles)]
        albums = [*QOTSA_ALBUMS, album(10, "Mono", 2026)]
        ranked = rank_albums([(1, [["", "Mono"]])], [*maxi, *QOTSA_SONGS], albums)
        self.assertEqual(ranked[0]["albumid"], 8)

    def test_hidden_album_leaves_credit_to_a_shown_one(self):
        # a compilation left out of the list doesn't take the title's credit
        guest = qotsa(30, "The Way You Used to Do", "Cracker Island", 9, 2001)
        rows = [["", "The Way You Used to Do"]]
        ranked = rank_albums([(1, rows)], [guest, *QOTSA_SONGS], QOTSA_ALBUMS)
        self.assertEqual(ranked[0]["albumid"], 6)

    def test_artist_match(self):
        def accept(rows, songs=QOTSA_SONGS):
            return deezer_match(songs, rows)

        self.assertTrue(accept(DEEZER_ROWS))
        three = ("Mono", "Sunday", "Easy Street", "No One Knows")
        self.assertTrue(accept([["", title, "x"] for title in three]))
        self.assertFalse(accept([["", "Mono", "x"], ["", "No One Knows", "x"]]))
        # an album in common lowers the bar to one song, never to none
        self.assertTrue(accept([["", "Mono", "Villains"]]))
        self.assertFalse(accept([["", "Other Song", "Villains"]]))
        self.assertTrue(accept([["", "Mono", "x"]], [song(1, "Mono", 2026)]))
        self.assertFalse(accept([["", "!!!", "x"]], [song(1, "!!!", 2026)]))
        # no match: None while the library has too few titles to tell, else False
        self.assertIsNone(accept([["", "Other", "x"]], QOTSA_SONGS[:2]))
        self.assertIs(accept([["", "Other", "x"]]), False)

    def test_censored_titles(self):
        # each * one letter; a censored title counts as a song in common
        rows = [["", "Ni**as in Paris (feat. X)", "Once Upon a Time in 2011"]]
        self.assertEqual(rank_songs([(1, rows)], THRONE)[0]["songid"], 3)
        self.assertIs(deezer_match(THRONE, rows), False)  # one song, no album
        releases = lambda: ["Watch The Throne (Deluxe)"]  # noqa: E731
        self.assertTrue(deezer_match(THRONE, rows, releases))
        # a release gives the album, never the song: not even read with none shared
        self.assertIs(deezer_match(THRONE, [], lambda: 1 / 0), False)
        # one letter per *, stars alone match nothing, two keys fitting match neither
        self.assertEqual(rank_songs([(1, [["", "Ni*as in Paris"]])], THRONE), [])
        self.assertEqual(rank_songs([(1, [["", "****"]])], THRONE[3:4]), [])
        both = [song(1, "Funk You", 2000), song(2, "Fuck You", 2000)]
        self.assertEqual(rank_songs([(1, [["", "F**k You"]])], both), [])
        self.assertEqual(rank_songs([(1, [["", "F**k You"]])], both[1:]), both[1:])

    def test_played_tail_earliest_release(self):
        songs = [
            song(1, "Hit", 2000),
            song(2, "Deep Cut", 2010, 3, "", "Best Of"),
            song(3, "Deep Cut", 0, 3),  # undated: never the earliest
            song(4, "Deep Cut", 2001, 3, "", "Album"),
        ]
        ranked = rank_songs([(1, [["", "Hit"]])], songs)
        self.assertEqual([row["songid"] for row in ranked], [1, 4])

    def test_generic_titles_match_by_mbid_only(self):
        songs = [
            song(1, "Intro", 2000),
            song(2, "Hit", 2000),
            song(3, "Outro", 2000, 0, "m3"),
        ]
        rows = [["", "Intro"], ["", "Hit"], ["m3", "Outro"]]
        ranked = rank_songs([(1, rows)], songs)
        self.assertEqual([row["songid"] for row in ranked], [2, 3])

    def test_tie_by_play_count(self):
        songs = [song(1, "A", 2000, 1), song(2, "B", 2000, 7)]
        both = [(1, [["", "A"], ["", "B"]]), (1, [["", "B"], ["", "A"]])]
        self.assertEqual([row["songid"] for row in rank_songs(both, songs)], [2, 1])


class DeezerTest(Base):
    def setUp(self):
        super().setUp()
        self.settings["deezer"] = True
        self.songs = QOTSA_SONGS

    def accept(self, *args):
        return deezer_match(self.songs, *args)

    def top(self, key=QOTSA):
        return deezer.top_tracks(key, "Queens of the Stone Age", self.accept)

    def deezer_row(self, key):
        return self.row(key, "deezer:")

    def test_first_open_then_cached(self):
        self.net.answers = [DEEZER_SEARCH, DEEZER_TOP]
        rows = self.top()
        self.assertEqual(rows, DEEZER_ROWS)
        self.assertEqual(
            [request.full_url for request in self.net.requests],
            [
                "https://api.deezer.com/search/artist?q=Queens+of+the+Stone+Age&limit=10",
                "https://api.deezer.com/artist/1177/top?limit=100",
            ],
        )  # the 0-fan duplicate is never fetched
        match = [1177, 1377516]  # id and fans
        self.assertEqual(self.deezer_row(f"match:{QOTSA}"), (match, 90 * DAY))
        self.assertEqual(self.deezer_row("top:1177"), (rows, 7 * DAY))
        self.assertIsNone(self.net.requests[0].get_header("Authorization"))
        self.tick(6 * DAY)
        self.assertEqual(self.top(), rows)
        self.assertEqual(len(self.net.requests), 2)

    def test_top_refetched_weekly_artist_kept(self):
        self.net.answers = [DEEZER_SEARCH, DEEZER_TOP, DEEZER_TOP]
        self.top()
        self.tick(8 * DAY)
        self.assertEqual(self.top(), DEEZER_ROWS)
        self.assertTrue(
            self.net.requests[2].full_url.endswith("artist/1177/top?limit=100")
        )

    def test_no_artist_of_that_name(self):
        self.net.answers = [deezer_search((5, "Queens of the Stone Age Tribute", 9))]
        self.assertEqual(self.top(), [])
        self.assertEqual(self.deezer_row(f"match:{QOTSA}"), (None, 7 * DAY))
        self.assertEqual(self.top(), [])
        self.assertEqual(len(self.net.requests), 1)

    def test_most_followed_rejected_next_taken(self):
        self.net.answers = [
            deezer_search(
                (9, "Queens of the Stone Age", 9_000_000),
                (1177, "Queens of the stone age", 10),
            ),
            deezer_top(("Other Song", "Other Album")),
            DEEZER_TOP,
        ]
        self.assertEqual(self.top(), DEEZER_ROWS)
        self.assertEqual(self.deezer_row(f"match:{QOTSA}")[0], [1177, 10])
        self.assertIsNone(self.cache._get_one("key = ?", ("deezer:top:9",)))
        self.assertEqual(len(self.net.requests), 3)  # the accepted list isn't refetched

    def test_candidate_without_data_skipped(self):
        self.net.answers = [
            deezer_search(
                (9, "Queens of the Stone Age", 9_000_000),
                (1177, "Queens of the Stone Age", 10),
            ),
            DEEZER_NO_DATA,
            DEEZER_TOP,
        ]
        self.assertEqual(self.top(), DEEZER_ROWS)

    def test_down_mid_search_asked_again_soon(self):
        self.net.answers = [DEEZER_SEARCH, URLError("offline")]
        self.assertEqual(self.top(), [])
        self.assertEqual(self.deezer_row(f"match:{QOTSA}"), (None, 300))

    def test_stale_served_while_down(self):
        self.net.answers = [DEEZER_SEARCH, DEEZER_TOP]
        self.top()
        self.tick(91 * DAY)
        self.net.answers = [URLError("offline"), URLError("offline")]
        self.assertEqual(self.top(), DEEZER_ROWS)
        self.assertEqual(self.deezer_row(f"match:{QOTSA}"), ([1177, 1377516], 300))
        self.assertEqual(self.deezer_row("top:1177"), (DEEZER_ROWS, 300))

    def test_failure_keeps_what_a_racing_call_stored(self):
        key, match = f"deezer:match:{QOTSA}", [1177, 1377516]

        def fetch():  # a sibling stores its match while this one waits on a 429
            self.cache.put(key, match, 90 * DAY)
            raise http.HttpError(429)

        self.assertEqual(cache.cached(key, fetch, (DAY, DAY)), match)
        self.assertEqual(self.deezer_row(f"match:{QOTSA}"), (match, 90 * DAY))

    def test_failure_stores_its_own_over_a_racing_failure(self):
        key = f"deezer:match:{QOTSA}"

        def fetch():  # a sibling failed first and stored the same empty read
            self.cache.put(key, None, 300)
            raise http.HttpError(429)

        self.assertIsNone(cache.cached(key, fetch, (DAY, DAY)))
        self.assertEqual(self.deezer_row(f"match:{QOTSA}"), (None, 60))  # 429's wait

    def test_quota_answer_is_an_error(self):
        self.net.answers = [DEEZER_QUOTA]
        self.assertEqual(self.top(), [])
        self.assertEqual(self.deezer_row(f"match:{QOTSA}"), (None, 60))

    def test_album_only_candidate_passed_over(self):
        self.net.answers = [
            deezer_search(
                (9, "Queens of the Stone Age", 9_000_000),
                (1177, "Queens of the Stone Age", 10),
            ),
            deezer_top(("Other Song", "Villains")),  # an album in common, no song
            DEEZER_TOP,
        ]
        self.assertEqual(self.top(), DEEZER_ROWS)

    def test_homonym_not_taken_over_many_songs(self):
        other = deezer_top(("Other Song", "Other Album"))
        self.net.answers = [
            deezer_search(
                (9, "Queens of the Stone Age", 9_000_000),
                (5, "Queens of the Stone Age", 10),
            ),
            other,
            other,
        ]
        self.assertEqual(self.top(), [])
        self.assertEqual(self.deezer_row(f"match:{QOTSA}"), (None, 7 * DAY))

    def test_releases_hold_the_library_album(self):
        self.songs = THRONE
        self.net.answers = [
            JAYZ_SEARCH,
            JAYZ_TOP,
            deezer_top(("Other Song", "Other Album")),
            deezer_releases(
                ("The Blueprint 3", "album"), ("Watch The Throne (Deluxe)", "album")
            ),
        ]
        rows = deezer.top_tracks("jayz", "Jay‐Z", self.accept)
        self.assertEqual(rows[1], ["", "Ni**as in Paris", "Once Upon a Time in 2011"])
        self.assertEqual(self.deezer_row("match:jayz"), ([1309, 3_584_796], 90 * DAY))
        self.assertTrue(  # the most followed's releases, once on a miss
            self.net.requests[3].full_url.endswith("artist/1309/albums?limit=100")
        )
        self.assertEqual(len(self.net.requests), 4)  # its top list isn't refetched
        self.assertEqual(self.deezer_row("top:1309"), (rows, 7 * DAY))

    def test_no_title_in_common_no_releases_read(self):
        self.songs = THRONE
        self.net.answers = [
            JAYZ_SEARCH,
            deezer_top(("Empire State of Mind", "The Blueprint 3")),
            deezer_top(("Other Song", "Other Album")),
        ]
        self.assertEqual(deezer.top_tracks("jayz", "Jay‐Z", self.accept), [])
        self.assertEqual(self.deezer_row("match:jayz"), (None, 7 * DAY))
        self.assertEqual(len(self.net.requests), 3)  # no albums request

    def test_namesake_releases_passed_over(self):
        # a small Genesis (debut "Genesis", a song "Home") against the famous one,
        # whose top shares "Home": its self-titled release, a single, a compilation
        # and a release named like a library song never count as an album in common
        songs = ["Home", "Small A", "Small B"]
        for album, release, kind in (
            ("Genesis", "Genesis (Remastered)", "album"),
            ("Genesis", "Genesis [Remastered]", "album"),
            ("Genesis", "Genesis - Live", "album"),
            ("Home", "Home", "album"),
            ("Small A", "Small A", "single"),
            ("Greatest Hits", "Greatest Hits", "compile"),
        ):
            self.cache.clear_all()
            self.songs = [song(n, t, 1990, album=album) for n, t in enumerate(songs)]
            self.net.answers = [
                deezer_search((9, "Genesis", 2_000_000)),
                deezer_top(("Home", "Some Album")),
                deezer_releases((release, kind), ("Invisible Touch", "album")),
            ]
            self.assertEqual(deezer.top_tracks("genesis", "Genesis", self.accept), [])
            self.assertEqual(len(self.net.requests), 3)  # the releases were read
            self.net.requests.clear()
        self.songs[0]["album"] = "Invisible Touch"  # an album of its own still counts
        self.cache.clear_all()
        self.net.answers = [
            deezer_search((9, "Genesis", 2_000_000)),
            deezer_top(("Home", "Some Album")),
            deezer_releases(("Invisible Touch", "album")),
        ]
        self.assertTrue(deezer.top_tracks("genesis", "Genesis", self.accept))

    def test_far_ahead_taken_with_few_songs(self):
        self.songs = QOTSA_SONGS[:2]
        other = deezer_top(("Other Song", "Other Album"))
        self.net.answers = [
            deezer_search(
                (9, "Queens of the Stone Age", 9_000_000),
                (5, "Queens of the Stone Age", 899_999),
            ),
            other,
            other,
        ]
        self.assertEqual(self.top(), [["", "Other Song", "Other Album"]])
        self.assertEqual(self.deezer_row(f"match:{QOTSA}")[0], [9, 9_000_000])
        self.assertEqual(len(self.net.requests), 3)  # its list isn't refetched

    def test_not_far_ahead_none(self):
        self.songs = QOTSA_SONGS[:2]
        other = deezer_top(("Other Song", "Other Album"))
        self.net.answers = [
            deezer_search(
                (9, "Queens of the Stone Age", 9_000_000),
                (5, "Queens of the Stone Age", 900_000),
            ),
            other,
            other,
        ]
        self.assertEqual(self.top(), [])
        self.assertEqual(self.deezer_row(f"match:{QOTSA}"), (None, 7 * DAY))

    def test_only_one_taken_over_token_fans(self):
        self.songs = QOTSA_SONGS[:2]
        for fans, artist in (
            (deezer.FANS + 1, [9, deezer.FANS + 1]),
            (deezer.FANS, None),
        ):
            self.cache.clear_all()
            self.net.answers = [
                deezer_search((9, "Queens of the Stone Age", fans)),
                deezer_top(("Other Song", "Other Album")),
            ]
            self.top()
            self.assertEqual(self.deezer_row(f"match:{QOTSA}")[0], artist)

    def test_far_ahead_without_data_none(self):
        self.songs = QOTSA_SONGS[:2]
        self.net.answers = [
            deezer_search((9, "Queens of the Stone Age", 9_000_000)),
            DEEZER_NO_DATA,
        ]
        self.assertEqual(self.top(), [])
        self.assertEqual(self.deezer_row(f"match:{QOTSA}"), (None, 7 * DAY))

    def test_symbol_only_name_sends_nothing(self):
        self.assertEqual(deezer.top_tracks("", "!!!", self.accept), [])
        self.assertEqual(self.net.requests, [])

    def test_unexpected_answers_retried_soon(self):
        for answer in (
            b'{"data": [{"id": 1177, "name": "Queens of the Stone Age"}]}',  # no fans
            b'{"nodata": []}',
            b"[]",
            b'{"error": "x"}',
        ):
            self.cache.clear_all()
            self.net.answers = [answer]
            self.assertEqual(self.top(), [])
            self.assertEqual(self.deezer_row(f"match:{QOTSA}"), (None, 300))

    def test_null_titles_never_kept(self):
        self.net.answers = [
            DEEZER_SEARCH,
            json.dumps(
                {
                    "data": [
                        {"title_short": None, "album": {"title": "Villains"}},
                        {"title_short": "Mono", "album": {"title": "Perfecth"}},
                        {"title_short": "x" * 50_000, "album": {"title": "Perfecth"}},
                    ]
                }
            ).encode(),
        ]
        self.assertEqual(
            self.top(), [["", "Mono", "Perfecth"], ["", "x" * 500, "Perfecth"]]
        )

    def test_busy_retried_soon(self):
        self.net.answers = [b'{"error":{"type":"Exception","code":700}}']
        self.assertEqual(self.top(), [])
        self.assertEqual(self.deezer_row(f"match:{QOTSA}"), (None, 300))

    def test_untagged_artist_keyed_by_name(self):
        self.assertEqual(
            deezer.artist_key("", "Queens of the Stone Age"), "queensofthestoneage"
        )
        self.assertEqual(deezer.artist_key(QOTSA, "x"), QOTSA)

    def test_patterns(self):
        self.assertEqual(deezer.patterns(QOTSA), [f"deezer:match:{QOTSA}"])
        self.net.answers = [DEEZER_SEARCH, DEEZER_TOP]
        self.top()
        self.assertEqual(
            deezer.patterns(QOTSA),
            [f"deezer:match:{QOTSA}", "deezer:top:1177", "deezer:related:1177"],
        )

    def test_refresh_and_clear(self):
        self.net.answers = [DEEZER_SEARCH, DEEZER_TOP]
        self.top()
        self.cache.put(f"listenbrainz:top-recordings:{QOTSA}", [], DAY)
        details = {"label": "Queens of the Stone Age", "musicbrainzartistid": [QOTSA]}
        patch(self, (library, "_details", lambda *args: details))
        patterns, keys = library.api_rows("artist", 4)
        self.assertEqual(
            patterns,
            [
                f"listenbrainz:%:{QOTSA}",
                f"deezer:match:{QOTSA}",
                "deezer:top:1177",
                "deezer:related:1177",
            ],
        )
        # none kept: its Wikidata details' key and the first search's
        self.assertEqual(
            keys,
            [f"wikidata:details:3:artist:{QOTSA}", f"wikidata:having:P434={QOTSA}"],
        )
        self.assertEqual(self.cache.expire(*patterns), 3)
        self.net.answers = [URLError("offline"), URLError("offline")]
        self.assertEqual(self.top(), DEEZER_ROWS)  # stale is still served offline
        dialog = mock.Mock(**{"return_value.yesno.return_value": True})
        patch(
            self,
            (actions.xbmcgui, "Dialog", dialog),
            (actions.ADDON, "getLocalizedString", lambda id: "%s"),
        )
        actions.clear_api_cache(source="deezer")
        self.assertIsNone(self.cache.get(f"deezer:match:{QOTSA}"))
        self.assertIsNotNone(self.cache.get(f"listenbrainz:top-recordings:{QOTSA}"))


class QotsaRailsTest(Base):
    def setUp(self):
        super().setUp()
        self.calls, self.mbids = [], [QOTSA]

        def rpc(request):
            request = json.loads(request)
            self.calls.append(request["method"])
            if request["method"] == "AudioLibrary.GetArtistDetails":
                details = {
                    "artist": "Queens of the Stone Age",
                    "label": "Queens of the Stone Age",
                    "musicbrainzartistid": self.mbids,
                }
                return json.dumps({"result": {"artistdetails": details}})
            if request["method"] == "AudioLibrary.GetAlbums":
                return json.dumps({"result": {"albums": QOTSA_ALBUMS}})
            return json.dumps({"result": {"songs": QOTSA_SONGS}})

        patch(
            self,
            (sys.modules["xbmc"], "executeJSONRPC", rpc),
            *area_patches("set_plugincontent", lambda **kwargs: None),
            *area_patches(
                "library_item", lambda row, type: row.get("songid") or row["albumid"]
            ),
        )
        self.handler = object.__new__(handlers.PluginHandlers)
        self.handler.params = {"id": "4"}
        self.handler.dbid, self.handler.limit = "4", 5

    def test_deezer_alone(self):
        self.settings.update(listenbrainz_token="", deezer=True)
        self.net.answers = [DEEZER_SEARCH, DEEZER_TOP]
        self.assertEqual(self.handler.top_songs(), [1, 2, 14, 15, 16])

    def test_untagged_with_deezer_skips_listenbrainz(self):
        self.settings["deezer"], self.mbids = True, [""]
        self.net.answers = [DEEZER_SEARCH, DEEZER_TOP]
        self.assertEqual(self.handler.top_songs(), [1, 2, 14, 15, 16])
        self.assertEqual(len(self.net.requests), 2)
        self.assertIsNotNone(self.cache.get("deezer:match:queensofthestoneage"))

    def test_blend(self):
        self.settings["deezer"] = True
        self.net.answers = [DEEZER_SEARCH, DEEZER_TOP, QOTSA_LISTENS]
        # Deezer x4: its #3, the new album's Insignificant Other, passes Make It Wit Chu
        self.assertEqual(self.handler.top_songs(), [1, 2, 6, 14, 8])
        self.assertIn("listenbrainz", self.net.requests[2].full_url)  # Deezer first

    def test_deezer_down_listenbrainz_alone(self):
        self.settings["deezer"] = True
        self.net.answers = [URLError("offline"), QOTSA_LISTENS]
        self.assertEqual(self.handler.top_songs(), [1, 2, 6, 3, 8])

    def test_both_down_hides(self):
        self.settings["deezer"] = True
        self.net.answers = [URLError("offline"), URLError("offline")]
        self.assertIsNone(self.handler.top_songs())

    def test_both_off_sends_nothing(self):
        self.settings["listenbrainz_token"] = ""
        self.assertIsNone(self.handler.top_songs())
        self.assertEqual((self.calls, self.net.requests), ([], []))

    def test_discography_deezer_alone(self):
        self.settings.update(listenbrainz_token="", deezer=True)
        self.handler.limit = None
        self.net.answers = [DEEZER_SEARCH, DEEZER_TOP]
        self.assertEqual(self.handler.discography(), [2, 8, 5, 3, 6, 1, 4, 7])

    def test_discography_both(self):
        self.settings["deezer"] = True
        self.handler.limit = None
        self.net.answers = [DEEZER_SEARCH, DEEZER_TOP, QOTSA_LISTENS]
        # Deezer's weight lifts Perfecth's three songs over Lullabies
        self.assertEqual(self.handler.discography(), [2, 8, 3, 1, 5, 6, 4, 7])
        self.assertEqual(self.calls.count("AudioLibrary.GetSongs"), 1)
        self.assertIn("top-recordings-for-artist", self.net.requests[2].full_url)

    def test_discography_shares_top_songs_lists(self):
        self.settings["deezer"] = True
        self.handler.limit = None
        self.net.answers = [DEEZER_SEARCH, DEEZER_TOP, QOTSA_LISTENS]
        self.handler.top_songs()
        self.assertEqual(self.handler.discography(), [2, 8, 3, 1, 5, 6, 4, 7])
        self.assertEqual(len(self.net.requests), 3)  # both lists cached: no request

    def test_discography_listenbrainz_without_answer_reads_no_songs(self):
        self.handler.limit = None
        self.mbids = [""]  # untagged: nothing to ask
        self.assertEqual(self.handler.discography(), [8, 7, 6, 5, 4, 3, 2, 1])
        self.mbids, self.net.answers = [QOTSA], [b"[]"]  # an empty answer
        self.assertEqual(self.handler.discography(), [8, 7, 6, 5, 4, 3, 2, 1])
        self.assertEqual(len(self.net.requests), 1)
        self.assertNotIn("AudioLibrary.GetSongs", self.calls)

    def test_no_songs_no_request(self):
        self.settings["deezer"] = True
        patch(self, (handlers.PluginHandlers, "_artist_songs", lambda *a: []))
        self.assertIsNone(self.handler.top_songs())
        self.assertEqual(self.net.requests, [])

    def test_untagged_refresh_patterns(self):
        details = {"label": "Queens of the Stone Age", "musicbrainzartistid": [""]}
        patch(self, (library, "_details", lambda *args: details))
        self.assertEqual(
            library.api_rows("artist", 4), (["deezer:match:queensofthestoneage"], [])
        )

    def test_discography_album_artists_only(self):
        self.settings["listenbrainz_token"] = ""
        self.handler.limit = None
        featured = album(9, "Cracker Island", 2023, artistid=(7,))  # a guest spot
        rows = [*QOTSA_ALBUMS, featured]
        patch(self, (library_music, "library_rows", lambda *a: rows))
        self.assertNotIn(9, self.handler.discography())  # setting off: hidden
        self.settings["deezer"] = True  # a hidden album's credit takes no place
        self.net.answers = [DEEZER_SEARCH, DEEZER_TOP]
        guest = qotsa(30, "The Way You Used to Do", "Cracker Island", 9, 2001)
        songs = [guest, *QOTSA_SONGS]
        patch(self, (handlers.PluginHandlers, "_artist_songs", lambda *a: songs))
        ranked = self.handler.discography()
        self.assertEqual(sorted(ranked), [1, 2, 3, 4, 5, 6, 7, 8])
        patch(self, (library_music, "condition", lambda condition: True))
        self.assertIn(9, self.handler.discography())

    def test_discography_off_is_date_order(self):
        self.settings["listenbrainz_token"] = ""
        self.handler.limit = None
        self.assertEqual(self.handler.discography(), [8, 7, 6, 5, 4, 3, 2, 1])
        self.assertEqual(self.calls, ["AudioLibrary.GetAlbums"])


def deezer_chart(*ids):
    """A Deezer artist chart answer with these artist ids, best first."""
    data = [{"id": id, "name": f"#{n}", "position": n} for n, id in enumerate(ids, 1)]
    return json.dumps({"data": data}).encode()


# popularity_label's strings, as en_gb words them
WORDS = {
    32993: "Your #%d song",
    32994: "Your #1 album",
    32995: "Charting",
    32996: "Popular",
    32997: "#%d song",
    32998: "#1 album",
    32999: "Your #%d artist",
}


class PopularityLabelTest(Base):
    """Music info's word in place of a count (N13: decisions 1 C with B, 2 C; N94 B)."""

    def setUp(self):
        super().setUp()
        self.settings.update(listenbrainz_token="", deezer=True)
        self.calls, self.song, self.compilation = [], QOTSA_SONGS[0], False
        self.stale = False  # the id no longer in the library
        self.songs = QOTSA_SONGS  # Feel Good Hit… (Rated R) on 4 plays, It's Only… on 2
        self.plays = [  # artist 7 leads on 60 plays, a duet counting for both
            {"albumid": 3, "artistid": [7], "playcount": 50},
            {"albumid": 2, "artistid": [4, 7], "playcount": 10},
            {"albumid": 2, "artistid": [4], "playcount": 5},
        ]

        def rpc(request):
            request = json.loads(request)
            method, params = request["method"], request["params"]
            self.calls.append(method)
            if self.stale and method.endswith("Details"):  # Kodi's InvalidParams
                error = {"code": -32602, "message": "Invalid params."}
                return json.dumps({"id": 1, "jsonrpc": "2.0", "error": error})
            if method == "AudioLibrary.GetArtistDetails":
                details = {"artist": "Queens of the Stone Age"}
                details["label"] = "Queens of the Stone Age"
                details["musicbrainzartistid"] = [QOTSA]
                return json.dumps({"result": {"artistdetails": details}})
            if method == "AudioLibrary.GetAlbumDetails":
                details = {"artistid": [4], "compilation": self.compilation}
                return json.dumps({"result": {"albumdetails": details}})
            if method == "AudioLibrary.GetSongDetails":
                details = {"artistid": [4], "title": self.song["title"]}
                return json.dumps({"result": {"songdetails": details}})
            if method == "AudioLibrary.GetAlbums":
                return json.dumps({"result": {"albums": QOTSA_ALBUMS}})
            if params.get("filter", {}).get("field") == "playcount":
                return json.dumps({"result": {"songs": self.plays}})
            return json.dumps({"result": {"songs": self.songs}})

        patch(
            self,
            (sys.modules["xbmc"], "executeJSONRPC", rpc),
            *area_patches("set_items", lambda items: items),
            (utilities.ADDON, "getLocalizedString", WORDS.get),
        )
        self.handler = object.__new__(handlers.PluginHandlers)

    def label(self, type, dbid):
        """The label popularity_label gives library type dbid; None for no item."""
        self.handler.params = {"info": "popularity_label", "id": f"{dbid}"}
        self.handler.again = None  # a plugin call: the network asked inline
        self.handler.dbtype, self.handler.dbid = type, f"{dbid}"
        items = self.handler.popularity_label()
        if items:  # it says whose word it is, for the skin to match
            whose = {"dbid": f"{dbid}", "dbtype": type}
            self.assertEqual(items[0]["properties"], whose)
        return items[0]["label"] if items else None

    def urls(self):
        return [
            request.full_url.removeprefix(deezer.API) for request in self.net.requests
        ]

    def test_served_answers_from_the_cache_and_asks_aside(self):
        # A served call reads the cache only; its aside fetches, and a new word serves
        # the list again, which then reads it from the cache
        self.net.answers = [DEEZER_SEARCH, DEEZER_TOP, deezer_chart(27, 1177)]
        asker = mock.Mock(**{"current.return_value": True})
        inline = lambda target, args, daemon: mock.Mock(start=lambda: target(*args))
        with patch_areas(Thread=inline):
            self.handler.again = asker
            self.handler.params = {"info": "popularity_label", "id": "4"}
            self.handler.dbtype, self.handler.dbid = "artist", "4"
            self.assertEqual(self.handler.popularity_label(), [])
            asker.assert_called_once_with()
            self.assertEqual(self.handler.popularity_label()[0]["label"], "Charting")
        asker.assert_called_once_with()  # the same word: no second ask
        self.assertEqual(len(self.net.requests), 3)

    def test_artist_charting_first(self):
        self.net.answers = [DEEZER_SEARCH, DEEZER_TOP, deezer_chart(27, 1177)]
        self.assertEqual(self.label("artist", 4), "Charting")
        self.assertEqual(self.urls()[-1], "chart/0/artists?limit=100")
        self.assertEqual(self.row("artists", "deezer:chart:"), ([27, 1177], DAY))

    def test_artist_popular_off_the_chart(self):
        # 1,377,516 fans in the search answer: over a million
        self.net.answers = [DEEZER_SEARCH, DEEZER_TOP, deezer_chart(27)]
        self.assertEqual(self.label("artist", 4), "Popular")

    def test_artist_below_a_million_says_nothing(self):
        fans = POPULAR - 1
        self.net.answers = [
            deezer_search((1177, "Queens of the Stone Age", fans)),
            DEEZER_TOP,
            deezer_chart(27),
        ]
        self.assertIsNone(self.label("artist", 4))
        self.assertEqual(self.row(QOTSA, "deezer:match:")[0], [1177, fans])

    def test_artist_unmatched_asks_no_chart(self):
        self.net.answers = [deezer_search((5, "Queens of the Stone Age Tribute", 9))]
        self.assertIsNone(self.label("artist", 4))
        self.assertEqual(
            self.urls(), ["search/artist?q=Queens+of+the+Stone+Age&limit=10"]
        )

    def test_chart_asked_once_a_day(self):
        self.net.answers = [DEEZER_SEARCH, DEEZER_TOP, deezer_chart(1177)]
        self.label("artist", 4)
        self.tick(DAY - 1)
        self.assertEqual(self.label("artist", 4), "Charting")
        self.assertEqual(len(self.net.requests), 3)  # all cached
        self.tick(2)
        self.net.answers = [deezer_chart(27)]  # off the chart today: still popular
        self.assertEqual(self.label("artist", 4), "Popular")
        self.assertEqual(self.urls()[3:], ["chart/0/artists?limit=100"])

    def test_song_place_in_top_songs(self):
        # Deezer alone, Top songs reads 1, 2, 14, 15, 16 (QotsaRailsTest)
        self.net.answers = [DEEZER_SEARCH, DEEZER_TOP]
        self.assertEqual(self.label("song", 1), "#1 song")
        self.song = QOTSA_SONGS[13]  # Insignificant Other
        self.assertEqual(self.label("song", 14), "#3 song")
        self.song = QOTSA_SONGS[16]  # It's Only Love: played, not in Deezer's 100
        self.assertIsNone(self.label("song", 17))
        self.assertEqual(len(self.net.requests), 2)  # Top songs' own, then cached

    def test_song_place_within_ten(self):
        rankings = [(1, [["", song["title"]] for song in QOTSA_SONGS])]
        for song in QOTSA_SONGS[:12]:
            place = song_place(rankings, QOTSA_SONGS, song["title"])
            self.assertEqual(place, song["songid"] if song["songid"] <= PLACES else 0)
        self.assertEqual(song_place([], QOTSA_SONGS, "No One Knows"), 0)
        played = [(1, [["", "No One Knows"]])]  # Feel Good Hit…: 4 plays, no score
        self.assertEqual(song_place(played, QOTSA_SONGS, "No One Knows"), 1)
        title = "Feel Good Hit of the Summer"
        self.assertEqual(song_place(played, QOTSA_SONGS, title), 0)

    def test_album_most_popular(self):
        # Deezer alone, Discography reads 2, 8, 5… (QotsaRailsTest)
        self.net.answers = [DEEZER_SEARCH, DEEZER_TOP]
        self.assertEqual(self.label("album", 2), "#1 album")
        self.assertIsNone(self.label("album", 8))
        self.compilation = True  # its first artist is Various Artists
        calls = len(self.calls)
        self.assertIsNone(self.label("album", 2))
        self.assertEqual(self.calls[calls:], ["AudioLibrary.GetAlbumDetails"])

    def test_album_leads_alone_over_another(self):
        self.net.answers = [DEEZER_SEARCH, DEEZER_TOP]
        for credit, shown in (
            ({2: 0.5, 8: 0.2}, "#1 album"),
            ({2: 0.5, 8: 0.5}, None),  # a tie: Discography's newer first isn't a lead
            ({2: 0.5}, "#1 album"),  # every top song on it: the rest score 0
            ({}, None),  # nothing credited
        ):
            patch(self, *area_patches("album_credit", lambda *a, c=credit: Counter(c)))
            self.assertEqual(self.label("album", 2), shown)
        one = [album(2, "Songs for the Deaf", 2002)]  # an artist's only album
        patch(
            self,
            *area_patches("album_credit", lambda *a: Counter({2: 0.5})),
            *area_patches("artist_albums", lambda *a: one),
        )
        self.assertIsNone(self.label("album", 2))

    def test_album_unranked_says_nothing(self):
        self.net.answers = [URLError("offline")]
        self.assertIsNone(self.label("album", 8))  # newest first, but no credit

    def test_deezer_off_your_artist_place(self):
        self.settings["deezer"] = False
        self.assertEqual(self.label("artist", 4), "Your #2 artist")
        self.assertEqual(self.label("artist", 7), "Your #1 artist")
        self.assertIsNone(self.label("artist", 9))  # never played
        self.assertEqual(self.calls, ["AudioLibrary.GetSongs"])  # kept for the day
        self.assertEqual(self.row("artist-places", "library:"), ([7, 4], DAY))
        self.assertEqual(self.net.requests, [])
        self.cache.clear_all()
        self.plays = []  # nothing played
        self.assertIsNone(self.label("artist", 7))

    def test_deezer_off_your_most_played_album(self):
        self.settings["deezer"] = False
        self.assertEqual(self.label("album", 1), "Your #1 album")  # Rated R
        self.assertIsNone(self.label("album", 8))  # second
        self.assertIsNone(self.label("album", 2))  # unplayed
        self.assertEqual(self.net.requests, [])
        self.songs = [  # Rated R and Songs for the Deaf on 3 plays each: a tie
            qotsa(1, "No One Knows", "Songs for the Deaf", 2, 2002, 3),
            qotsa(5, "Feel Good Hit of the Summer", "Rated R", 1, 2000, 3),
        ]
        self.assertIsNone(self.label("album", 1))
        self.compilation = True  # its first artist is Various Artists
        calls = len(self.calls)
        self.assertIsNone(self.label("album", 1))
        self.assertEqual(self.calls[calls:], ["AudioLibrary.GetAlbumDetails"])

    def test_deezer_off_your_song_place(self):
        self.settings["deezer"] = False
        self.song = QOTSA_SONGS[4]  # Feel Good Hit of the Summer
        self.assertEqual(self.label("song", 5), "Your #1 song")
        self.song = QOTSA_SONGS[16]  # It's Only Love
        self.assertEqual(self.label("song", 17), "Your #2 song")
        self.song = QOTSA_SONGS[0]  # No One Knows
        self.assertIsNone(self.label("song", 1))  # unplayed
        self.assertEqual(self.net.requests, [])
        live = qotsa(18, "It's Only Love (Live)", "Live", 9, 2027, 3)
        self.songs = [*QOTSA_SONGS, live]  # its versions: 5 plays, one song
        self.song = live
        self.assertEqual(self.label("song", 18), "Your #1 song")
        self.song = QOTSA_SONGS[4]
        self.assertEqual(self.label("song", 5), "Your #2 song")

    def test_play_place(self):
        plays = Counter({n: 100 - n for n in range(1, 13)})  # 1 leads
        places = [play_place(plays, n) for n in (1, PLACES, PLACES + 1)]
        self.assertEqual(places, [1, PLACES, 0])
        self.assertEqual(play_place(Counter({1: 5}), 1), 0)  # one alone has no place
        tie = Counter({1: 5, 2: 5, 3: 1})
        self.assertEqual([play_place(tie, n) for n in (1, 2, 3)], [0, 0, 3])
        self.assertEqual(play_place(Counter({1: 5, 2: 0}), 2), 0)  # unplayed
        symbols = [song(1, "?!", 2000, 9), song(2, "Mono", 2000, 1)]
        self.assertEqual(song_play_place(symbols, "?!"), 0)  # no title to place

    def test_deezer_off_only_the_first_ten(self):
        self.settings["deezer"] = False
        self.plays = [
            {"albumid": n, "artistid": [n], "playcount": 100 - n} for n in range(20)
        ]
        self.assertEqual(self.label("artist", PLACES - 1), f"Your #{PLACES} artist")
        self.assertIsNone(self.label("artist", PLACES))

    def test_item_gone_says_nothing(self):
        self.stale = True
        for deezer_on in (True, False):
            self.settings["deezer"] = deezer_on
            for type in ("album", "artist", "song"):
                with self.subTest(deezer=deezer_on, type=type):
                    self.assertIsNone(self.label(type, 99))
        self.assertEqual(self.net.requests, [])

    def test_text_id_sends_nothing(self):
        for type in ("album", "artist", "song"):
            with self.subTest(type=type):
                self.assertIsNone(self.label(type, "abc"))
        self.assertEqual((self.calls, self.net.requests), ([], []))

    def test_other_type_sends_nothing(self):
        self.assertIsNone(self.label("musicvideo", 4))
        self.assertEqual((self.calls, self.net.requests), ([], []))


class StaleIdTest(unittest.TestCase):
    """A library id Kodi no longer has: every *Details call answers InvalidParams."""

    def setUp(self):
        self.calls = []

        def rpc(request):
            self.calls.append(json.loads(request)["method"])
            error = {"code": -32602, "message": "Invalid params."}
            return json.dumps({"id": 1, "jsonrpc": "2.0", "error": error})

        patch(self, (sys.modules["xbmc"], "executeJSONRPC", rpc))

    def handler(self, **params):
        return handlers.PluginHandlers({"id": "99"} | params)

    def test_similar_music_seed_gone_is_genres_only(self):
        for seed in ("album", "song"):
            with self.subTest(seed=seed):
                handler = self.handler(info="similar_music", type="album", seed=seed)
                genres = mock.Mock(return_value="genres")
                with mock.patch.object(handler, "genre_music", genres):
                    self.assertEqual(handler.similar_music(), "genres")
                self.assertEqual(handler.dbid, "")  # not the gone id as an artist's

    def test_soundtracks_of_a_gone_item_is_none(self):
        for type in ("album", "movie", "season", "episode"):
            with self.subTest(type=type):
                self.calls.clear()
                handler = self.handler(info="soundtracks", type=type)
                self.assertIsNone(handler.soundtracks())
                self.assertEqual(len(self.calls), 1)  # its details only


class DirectorPickTest(unittest.TestCase):
    """metadata's random_pick=genre keeps every director; director_credits any."""

    DIRECTORS = "Chris Renaud / Patrick Delage"

    def fetch(self, **kwargs):
        data = object.__new__(metadata.DataHandler)
        data.target, data.dbtype, data.dbid = "item", "movie", "7"
        data.infolabels = dict.fromkeys(("Plot", "PlotOutline", "Tagline"), "") | {
            "Label": "Migration",
            "Title": "Migration",
            "Director": self.DIRECTORS,
            "Genre": "Animation / Comedy / Family / Adventure",
            "Writer": "",
            "Studio": "Illumination",
            "Trailer": "",
            "TVShowTitle": "",
        }
        with mock.patch.object(metadata, "session_salt", lambda: "salt"):
            return data.fetch_data(**kwargs)

    def test_genre_alone_keeps_every_director(self):
        full = self.fetch(random_pick=("director", "genre"))
        genre = self.fetch(random_pick=["genre"])
        self.assertEqual(genre["Directors"], self.DIRECTORS.split(" / "))
        self.assertEqual(len(full["Directors"]), 1)
        # the genre is drawn first: the same pick, with or without the director
        self.assertEqual(genre["Genres"], full["Genres"])
        self.assertEqual(
            genre["properties"]["genre_query"], full["properties"]["genre_query"]
        )
        none = self.fetch(random_pick=["false"])  # random_pick=false, as parsed
        self.assertEqual(len(none["Genres"]), 4)
        self.assertNotIn("genre_query", none["properties"])

    def test_the_handler_reads_true_and_a_field_list(self):
        picks = []
        handler = object.__new__(handlers.PluginHandlers)
        handler.item, handler.dbtype, handler.dbid = False, "movie", "7"
        handler.dialog, handler.again = False, None
        handler.target_item = "item"
        fetched = mock.Mock()
        fetched.return_value.fetch_data = lambda **kwargs: picks.append(
            {*kwargs["random_pick"]} & {"director", "genre"}
        )
        with patch_areas(DataHandler=fetched):
            for value in ("true", "genre", "director,genre", "false", None):
                handler.params = {"random_pick": value} if value else {}
                # alive to fetch, then gone: metadata stops once fetched
                guard = mock.Mock(alive=mock.Mock(side_effect=[True, False]))
                handler._guard = lambda: guard
                self.assertIsNone(handler.metadata())
        both = {"director", "genre"}
        self.assertEqual(picks, [both, {"genre"}, both, set(), set()])

    def test_director_credits_match_any_joined_name(self):
        from resources.lib.library import library as plugin_library

        calls = []

        def fetch(method, media_type, filters, *args, **kwargs):
            calls.append(filters)
            return [{"movieid": 2, "title": "Despicable Me"}]

        with mock.patch.object(plugin_library, "fetch_raw", fetch), mock.patch.object(
            plugin_library, "build_items", lambda rows, *args: rows
        ):
            rows = plugin_library.role_credits(
                field="director",
                label=self.DIRECTORS,
                filter_exclude={"field": "title", "operator": "isnot", "value": "x"},
                sources=[("VideoLibrary.GetMovies", "movie")],
                sort={"method": "votes", "order": "descending"},
                parent="director_credits",
                tag_applier=None,
            )
        self.assertEqual(rows, [{"movieid": 2, "title": "Despicable Me"}])
        ((names, exclude),) = calls  # a list value: Kodi ORs its names
        self.assertEqual(names["value"], ["Chris Renaud", "Patrick Delage"])
        self.assertEqual(exclude["operator"], "isnot")  # the film itself stays out


class ParserTest(unittest.TestCase):
    def parse(self, query):
        return parse_plugin_argv(["plugin://script.copacetic.helper/", "1", query])

    def test_raw_keys_stay_encoded(self):  # clean_name's path: Kodi passes it raw
        query = "?info=clean_name&path=https://h/Who%20Am%20I%3F.mkv&label=a%20b"
        params = parse_plugin_argv(["plugin://x/", "1", query], raw={"path"})
        self.assertEqual(params["path"], "https://h/Who%20Am%20I%3F.mkv")
        self.assertEqual(params["label"], "a b")

    def test_empty_var_separators(self):
        # An empty $VAR leaves a trailing '&' or '&&': neither joins the value
        for query in (
            "?info=metadata&random_pick=true&",
            "?info=metadata&random_pick=true&&",
            "?info=metadata&random_pick=true&&season_probe=false",
            "?&info=metadata&&random_pick=true",
        ):
            params = self.parse(query)
            self.assertEqual(params["info"], "metadata")
            self.assertEqual(params["random_pick"], "true")
        self.assertEqual(
            self.parse("?focus_ids=3200,4200,215&&target_id=4010&img_h=2"),
            {"focus_ids": "3200,4200,215", "target_id": "4010", "img_h": "2"},
        )
        self.assertEqual(self.parse("?label=&id=3&"), {"label": "", "id": "3"})

    def test_raw_and_encoded_ampersands(self):
        # A raw '&' not followed by key= stays in the value; '%26' always does
        self.assertEqual(
            self.parse("?label=Tom & Jerry&amp;id=3&tag=R&&B"),
            {"label": "Tom & Jerry", "id": "3", "tag": "R&&B"},
        )
        self.assertEqual(
            self.parse("?label=Tom %26 Jerry&tag=true%26&"),
            {"label": "Tom & Jerry", "tag": "true&"},
        )


class PipeGuardTest(unittest.TestCase):
    """The Plot tab's guard ends in the label, which a "|" cuts (CURL::Parse)."""

    def alive(self, label: str, live: str, plot: str = "A plot.") -> tuple[str, bool]:
        """
        Parse the plot render's URL options as Kodi passes them, then run its guard
        from the item at serve start (label) once the dialog's item is live.

        :param label: The label the URL was built with, and the item's at serve start.
        :param live: The label the dialog's item has when the guard is checked.
        :param plot: The text param as the URL carries it.
        :return: The text param, and whether the guard holds.
        """
        query = (
            "?info=text&target=item"
            "&identity_labels=ListItem.DBType,ListItem.DBID,ListItem.Label"
            f"&text={plot}&focus_guard=movie,,{label}"
        ).partition("|")[0]
        handler = handlers.PluginHandlers(parse_plugin_argv(["p://", "1", query]))
        handler.__dict__["window_id"] = 12003
        labels = {"ListItem.DBType": "movie", "ListItem.Label": label}
        with patch_areas(
            infolabel=lambda label: labels.get(label, ""),
            topmost_window_id=lambda: 12003,
            getCurrentWindowDialogId=lambda: 12003,
            getCurrentWindowId=lambda: 10025,
            focused_control_id=lambda window_id: 4300,
        ):
            guard = handler._guard()
            labels["ListItem.Label"] = live
            return handler.params["text"], guard.alive()

    def test_label_with_a_pipe_keeps_text_and_guard(self):
        self.assertEqual(self.alive(*["Show | S01E02"] * 2), ("A plot.", True))

    def test_another_label_with_a_pipe_aborts(self):
        self.assertFalse(self.alive("Show | S01E02", "Other | S01E02")[1])

    def test_label_without_a_pipe(self):
        self.assertTrue(self.alive("Show", "Show")[1])
        self.assertFalse(self.alive("Show", "Other")[1])

    def test_plot_with_a_pipe_guards_the_item_at_serve_start(self):
        # The guard is cut off the URL: the item the serve started on stands in
        self.assertEqual(self.alive("A", "A", "Act I | Act II"), ("Act I ", True))
        self.assertFalse(self.alive("A", "B", "Act I | Act II")[1])

    def on_top(self, plot: str, cover: int, trailer: bool = False) -> bool:
        """
        Run _info_on_top while one other window (cover) is topmost for a moment.

        :param plot: The text param as the URL carries it.
        :param cover: The window over the info dialog: 10138 busy, else a menu.
        :param trailer: Whether a trailer is resolving (trailer_state pending).
        :return: What it returned.
        """
        query = (
            "?info=text&target=item&identity_labels=ListItem.Label"
            f"&text={plot}&focus_guard=A"
        ).partition("|")[0]
        handler = handlers.PluginHandlers(parse_plugin_argv(["p://", "1", query]))
        handler.__dict__["_info_window"] = 12003
        tops = iter((cover, cover, 12003))
        with patch_areas(
            topmost_window_id=lambda: next(tops),
            condition=lambda expression: trailer or "trailer_state" not in expression,
            Monitor=lambda: mock.Mock(waitForAbort=lambda timeout: False),
        ):
            return handler._info_on_top()

    def test_busy_wait_stops_a_run_whose_guard_was_cut_off(self):
        # Kodi's Information swaps the item behind the busy dialog
        self.assertFalse(self.on_top("Act I | Act II", 10138))
        self.assertTrue(self.on_top("Act I | Act II", 10106))
        self.assertTrue(self.on_top("A plot.", 10138))

    def test_busy_wait_for_a_trailer_swaps_nothing(self):
        # A trailer's resolve shows the busy dialog over the info screen
        self.assertTrue(self.on_top("Act I | Act II", 10138, trailer=True))


class NextUpTest(unittest.TestCase):
    shows = [
        {"tvshowid": 1, "title": "Specials Left"},
        {"tvshowid": 2, "title": "Bluey"},
        {"tvshowid": 3, "title": "Taskmaster"},
    ]
    episodes = [
        {"episodeid": show, "tvshowid": show, "season": 1, "episode": 1, "title": title}
        for show, title in ((3, "TM 1x01"), (2, "B 1x01"))
    ]

    def setUp(self):
        self.calls = []

        def rpc(request):
            request = json.loads(request)
            self.calls.append(request["method"])
            if request["method"] == "VideoLibrary.GetEpisodes":
                return json.dumps({"result": {"episodes": self.episodes}})
            # as SortUtils::Sort: a start at or past the end trims nothing
            limits = request["params"].get("limits", {})
            start = limits.get("start", 0)
            rows = self.shows[start if start < len(self.shows) else 0 :]
            rows = rows[: limits["end"] - start] if "end" in limits else rows
            return json.dumps({"result": {"tvshows": rows}})

        patch(
            self,
            (sys.modules["xbmc"], "executeJSONRPC", rpc),
            *area_patches("set_plugincontent", lambda **kwargs: None),
            *area_patches(
                "build_items", lambda rows, *a, **k: [r["title"] for r in rows]
            ),
            (utilities.ADDON, "getLocalizedString", str),
        )
        self.handler = object.__new__(handlers.PluginHandlers)
        self.handler.sort_lastplayed = None
        self.handler.filter_inprogress = self.handler.filter_unwatched = {}
        self.handler.filter_no_specials = {}
        self.handler.params = {}

    def test_full_page_is_one_round(self):
        self.handler.limit = 1
        self.shows = self.shows[1:]
        self.assertEqual(self.handler.next_up(), ["B 1x01"])
        self.assertEqual(len(self.calls), 3)

    def test_specials_only_show_pages_on(self):
        # the most recent show has only specials left; limit 2 still gives two
        self.handler.limit = 2
        self.assertEqual(self.handler.next_up(), ["B 1x01", "TM 1x01"])
        self.assertEqual(self.calls.count("VideoLibrary.GetTVShows"), 2)

    def test_rest_comes_in_one_round(self):
        # limit 1: the first page is specials-only, the other two come together
        self.handler.limit = 1
        self.assertEqual(self.handler.next_up(), ["B 1x01"])
        self.assertEqual(self.calls.count("VideoLibrary.GetTVShows"), 2)

    def test_start_at_the_end_does_not_repeat(self):
        # exactly `limit` shows, one specials-only: round 2 gets them all again
        self.handler.limit = 3
        self.assertEqual(self.handler.next_up(), ["B 1x01", "TM 1x01"])
        self.assertEqual(self.calls.count("VideoLibrary.GetTVShows"), 2)

    def test_no_limit_is_one_round(self):
        self.handler.limit = None
        self.assertEqual(self.handler.next_up(), ["B 1x01", "TM 1x01"])
        self.assertEqual(len(self.calls), 3)


class NextUpPicks(unittest.TestCase):
    """next_up over a small library whose rows and rules answer as Kodi's do."""

    @staticmethod
    def episode(id: int, show: tuple, season: int, number: int, plays: int = 0) -> dict:
        row = dict.fromkeys(JSON_PROPERTIES["episode"], f"value of {id}")
        return row | {
            "episodeid": id,
            "label": f"{season}x{number:02}. Episode {id}",
            "tvshowid": show[0],
            "showtitle": show[1],
            "season": season,
            "episode": number,
            "playcount": plays,
        }

    def test_the_picks_carry_every_field_and_few_rows_are_read_whole(self):
        office, remake = (1, "The Office"), (2, "The Office")
        bluey, done = (3, "Bluey"), (4, "Specials Left")
        library = [
            self.episode(10, office, 2, 2),
            self.episode(11, office, 2, 1),  # lowest by season, then number
            self.episode(12, office, 1, 9, plays=1),
            self.episode(13, office, 0, 1),
            self.episode(20, remake, 2, 1),  # same title and number as office's
            self.episode(30, bluey, 1, 2),  # two files of one episode: the first
            self.episode(31, bluey, 1, 2),
            self.episode(40, done, 0, 5),
            self.episode(50, (5, "Not In Progress"), 1, 1),
            *(self.episode(100 + n, bluey, 3, n) for n in range(1, 50)),
        ]
        shows = [
            {"tvshowid": id, "title": title, "studio": [f"S{id}"], "mpaa": f"M{id}"}
            | {"art": {"poster": f"p{id}"}}
            for id, title in (bluey, done, remake, office)
        ]
        reads, built = [], []

        def holds(rule: dict, row: dict) -> bool:
            for key, test in (("and", all), ("or", any)):
                if key in rule:
                    return test(holds(inner, row) for inner in rule[key])
            value = row[{"tvshow": "showtitle"}.get(rule["field"], rule["field"])]
            wanted = rule["value"]
            if rule["operator"] == "is":
                wanted = wanted if isinstance(wanted, list) else [wanted]
                return str(value) in wanted
            less = rule["operator"] == "lessthan"
            return value < int(wanted) if less else value > int(wanted)

        def rpc(request: str) -> str:
            request = json.loads(request)
            params = request["params"]
            if request["method"] == "VideoLibrary.GetTVShows":
                return json.dumps({"result": {"tvshows": shows}})
            rows = [row for row in library if holds(params["filter"], row)]
            if params.get("sort"):
                rows.sort(key=lambda row: (row["season"], row["episode"]))
            reads.append((len(rows), len(params["properties"])))
            keys = ("episodeid", "label", *params["properties"])
            rows = [{key: row[key] for key in keys} for row in rows]
            return json.dumps({"result": {"episodes": rows}})

        patch(
            self,
            (sys.modules["xbmc"], "executeJSONRPC", rpc),
            *area_patches("set_plugincontent", lambda **kwargs: None),
            *area_patches("build_items", lambda rows, *a, **k: built.extend(rows)),
            (utilities.ADDON, "getLocalizedString", str),
        )
        handlers.PluginHandlers({"info": "next_up"}).next_up()

        by_id = {row["episodeid"]: row for row in library}
        left_out = {"streamdetails", "director", "writer", "art"}
        expected = [
            {k: v for k, v in by_id[id].items() if k not in left_out}
            | {"studio": [f"S{show}"], "mpaa": f"M{show}"}
            | {"art": {"tvshow.poster": f"p{show}"}}
            for id, show in ((30, 3), (20, 2), (11, 1))
        ]
        self.assertEqual(built, expected)
        self.assertEqual(reads[0][1], 3)  # every unwatched one, three fields
        self.assertEqual(reads[1:], [(4, 22)])  # the picks, and 30's second file


SHOW_ALL = "System.GetBool(videolibrary.showallitems)"


class SeasonsTest(unittest.TestCase):
    rows = [
        {"season": 0, "label": "Specials"},
        {"season": 2, "label": "Season 2"},
        {"season": 1, "label": "Season 1"},
    ]

    def seasons(self, path, show_all=False, rows=None):
        rpc = lambda request: json.dumps(
            {"result": {"seasons": self.rows if rows is None else rows}}
        )
        patch(
            self,
            (sys.modules["xbmc"], "executeJSONRPC", rpc),
            *area_patches("condition", lambda expr: show_all and expr == SHOW_ALL),
            *area_patches("getLocalizedString", lambda id: f"* #{id}"),
            *area_patches("set_items", list),
        )
        return handlers.PluginHandlers({"info": "seasons", "path": path}).seasons()

    def test_specials_last_no_all_seasons_and_the_listed_one_current(self):
        items = self.seasons("videodb://tvshows/titles/7/2/?tvshowid=7")
        self.assertEqual(
            [i["label"] for i in items], ["Season 1", "Season 2", "Specials"]
        )
        self.assertEqual(items[0]["file"], "videodb://tvshows/titles/7/1/?tvshowid=7")
        self.assertEqual([i["properties"]["current"] for i in items], ["", "true", ""])

    def test_all_first_where_kodi_shows_it_or_it_is_listed(self):
        items = self.seasons("videodb://tvshows/titles/7/1/?tvshowid=7", show_all=True)
        self.assertEqual(items[0]["label"], "#20366")
        self.assertEqual(items[0]["file"], "videodb://tvshows/titles/7/-1/?tvshowid=7")
        self.assertEqual([i["properties"]["current"] for i in items][:2], ["", "true"])
        items = self.seasons("videodb://tvshows/titles/7/-1/")
        self.assertEqual(items[0]["properties"]["current"], "true")
        self.assertEqual(len(items), 4)
        self.assertEqual(self.seasons("videodb://tvshows/titles/7/1/", rows=[]), [])

    def test_no_all_for_one_season(self):
        one = [{"season": 1, "label": "Season 1"}]
        items = self.seasons("videodb://tvshows/titles/7/1/", show_all=True, rows=one)
        self.assertEqual([i["label"] for i in items], ["Season 1"])

    def test_flattened_or_other_paths(self):
        # -2 is Kodi's flattened listing: a show with no season folders gets no tabs
        self.assertIsNone(self.seasons("videodb://tvshows/titles/7/-2/"))
        self.assertIsNone(self.seasons("videodb://recentlyaddedepisodes/"))
        self.assertIsNone(self.seasons(""))


class ShuffledTest(unittest.TestCase):
    path = "videodb://movies/genres/?xsp=%7B%22a%22%3A%22b%26c%22%7D&filter=%7B%7D"

    def shuffled(self, seed, count=9):
        self.asked = []

        def rpc(request):
            self.asked.append(json.loads(request)["params"]["directory"])
            files = [{"file": f"g/{n}/", "label": str(n)} for n in range(count)]
            return json.dumps({"result": {"files": files}})

        patch(
            self,
            (sys.modules["xbmc"], "executeJSONRPC", rpc),
            *area_patches("ListItem", lambda label, offscreen: label),
        )
        query = f"?info=shuffled&randomise={seed}&scanned=2&path={self.path}"
        params = parse_plugin_argv(["", "", query])
        items = handlers.PluginHandlers(params, query=query).shuffled()
        self.assertTrue(all(folder for *_, folder in items))
        return [file for file, *_ in items]

    def test_one_order_a_seed_whole_path_asked_and_a_new_item_moves_none(self):
        order = self.shuffled("23")
        self.assertEqual(self.asked, [self.path])
        self.assertEqual(order, self.shuffled("23"))
        self.assertNotEqual(order, self.shuffled("24"))
        self.assertEqual(order, [f for f in self.shuffled("23", 10) if f != "g/9/"])

    def test_a_show_opens_in_the_library(self):
        show = {"file": "smb://nas/A/", "label": "A", "type": "tvshow", "id": 7}
        answer = {"result": {"files": [show | {"genre": ["Drama"]}]}}
        patch(
            self,
            (sys.modules["xbmc"], "executeJSONRPC", lambda _: json.dumps(answer)),
            *area_patches("ListItem", mock.MagicMock()),
        )
        query = f"info=shuffled&randomise=1&path={self.path}"
        ((url, item, _),) = handlers.PluginHandlers(
            {"randomise": "1"}, query=query
        ).shuffled()
        self.assertEqual(url, "videodb://tvshows/titles/7/")
        item.getVideoInfoTag().setGenres.assert_called_with(["Drama"])

    def test_a_music_list_has_thumbs(self):
        answer = {"result": {"files": [{"file": "musicdb://genres/1/", "label": "A"}]}}
        patch(
            self,
            (sys.modules["xbmc"], "executeJSONRPC", lambda _: json.dumps(answer)),
            *area_patches("ListItem", mock.MagicMock()),
        )
        query = "info=shuffled&randomise=1&path=musicdb://genres/"
        ((_, item, _),) = handlers.PluginHandlers(
            {"randomise": "1"}, query=query
        ).shuffled()
        item.setArt.assert_called_with({"thumb": "DefaultFolder.png"})

    def test_no_path(self):
        self.assertIsNone(handlers.PluginHandlers({"info": "shuffled"}).shuffled())


class FileLabelTest(unittest.TestCase):
    def test_name_as_caption(self):
        label = utilities.file_label
        path = "special://home/addons/skin.copacetic2/resources/Grid_with_flags.jpg"
        self.assertEqual(label(path), "Grid with flags")
        self.assertEqual(label(r"C:\Kodi\addons\x\Copacetic_2.png"), "Copacetic 2")
        self.assertEqual(label("Synced_lyrics"), "Synced lyrics")
        self.assertEqual(label("http://repo/x/shot_1.png?v=1.2"), "shot 1")
        self.assertEqual(label("_preview_.png"), "preview")
        self.assertEqual(label(""), "")


def days_ago(days):
    """A JSON-RPC dateadded string, days before now."""
    return f"{datetime.now() - timedelta(days=days):%Y-%m-%d %H:%M:%S}"


def kodi_strptime(label, fmt, parse=time.strptime):
    """time.strptime as Kodi's Python (3.10, 3.11) has it: %-d and %#d rejected."""
    if "%-" in fmt or "%#" in fmt:  # Python 3.13's accepts them
        raise ValueError(f"bad directive in {fmt!r}")
    return parse(label, fmt)


def aired(days):
    """A JSON-RPC firstaired string (a date), days before now; negative: to come."""
    return str(date.today() - timedelta(days=days))


class ProgressbarTest(unittest.TestCase):
    """info=progressbar's context properties, read off the item it returns."""

    episodes = [  # added long ago: no new show
        {"season": 0, "episode": 1, "firstaired": aired(3), "runtime": 600},
        {"season": 2, "episode": 11, "firstaired": aired(400), "runtime": 2700},
        {"season": 3, "episode": 1, "firstaired": aired(10), "runtime": 3720},
        {"season": 2, "episode": 10, "firstaired": aired(400), "runtime": 2581},
    ]
    for ep in episodes:
        ep["dateadded"] = days_ago(400)
    episodes_regular = episodes[1:]
    film_added = days_ago(5)
    episode_aired = aired(2)

    def setUp(self):
        self.labels, self.calls, self.shows, self.films = {}, [], [], []
        self.episode_ids, self.fields = [], []
        self.watched = False

        def rpc(request):
            request = json.loads(request)
            if request["method"] == "VideoLibrary.GetMovieDetails":
                self.films.append(request["params"]["movieid"])
                self.fields.append(request["params"]["properties"])
                if self.film_added is None:  # an error answer
                    return json.dumps({"error": {"code": -32100}})
                details = {"dateadded": self.film_added}
                return json.dumps({"result": {"moviedetails": details}})
            if request["method"] == "VideoLibrary.GetEpisodeDetails":
                self.episode_ids.append(request["params"]["episodeid"])
                self.fields.append(request["params"]["properties"])
                if self.episode_aired is None:  # an error answer
                    return json.dumps({"error": {"code": -32100}})
                details = {"firstaired": self.episode_aired}
                return json.dumps({"result": {"episodedetails": details}})
            if request["method"] == "VideoLibrary.GetTVShowDetails":
                self.shows.append(request["params"]["tvshowid"])  # none expected
                return json.dumps({"result": {"tvshowdetails": {}}})
            params = request["params"]
            self.calls.append(params)
            season = params.get("season")  # none: the whole show
            # The unwatched episodes; or a watched show's, specials filtered out
            unwatched = params["filter"]["and"] == [self.handler.filter_unwatched]
            rows = self.episodes if unwatched else self.played
            rows = [ep for ep in rows if season in (None, ep["season"])]
            if "sort" in params:  # _newest: rewatches off
                key = itemgetter("season", "episode")
                rows = sorted(rows, key=key, reverse=True)[: params["limits"]["end"]]
            return json.dumps({"result": {"episodes": rows}})

        patch(
            self,
            (sys.modules["xbmc"], "executeJSONRPC", rpc),
            (progress, "get_infolabels", label_reads(self.label)),
            (progress, "infolabel", self.label),
            *area_patches("get_infolabels", label_reads(self.label)),
            *area_patches("infolabel", self.label),
            (progress.time, "strptime", kodi_strptime),
            (progress.ProgressBarManager, "update", lambda self, percent, **kw: None),
            *area_patches("set_items", lambda items, **kwargs: items),
            *area_patches("getCurrentWindowId", lambda: 10025),
            *area_patches("getLocalizedString", "#{}".format),
        )
        self.handler = object.__new__(handlers.PluginHandlers)
        self.handler.params = {"target_id": "4010"}
        self.handler.target_item = "Container(50).ListItem"
        self.handler.dialog = False
        self.alive = lambda: True
        self.handler._guard = lambda: mock.Mock(alive=lambda: self.alive())
        self.handler._get_tmdb_item = lambda **kwargs: (None, False)
        self.handler.filter_unwatched = {"field": "playcount"}
        self.handler.filter_no_specials = {"field": "season"}
        self.played = [  # a fully watched show's, watched in order
            {"season": s, "episode": e, "runtime": 2700, "resume": {"position": 0}}
            | {"lastplayed": days_ago(200 - i)}
            for i, (s, e) in enumerate(((1, 1), (1, 2), (2, 1), (3, 1)))
        ]
        self.handler.again = None  # a plugin call's; served, its list's re-serve

    def label(self, path):
        field = path.removeprefix("Container(50).ListItem.")
        if field == "Overlay" and self.watched:
            return "OverlayWatched.png"
        return self.labels.get(field, "")

    def prop_all(self, **labels):
        self.labels = labels
        (item,) = self.handler.progressbar()
        return defaultdict(str, item["properties"])  # one left out reads empty

    def prop(self, name, **labels):
        return self.prop_all(**labels)[name]

    def test_time_left(self):
        movie = {"DBType": "movie", "Duration(secs)": "7200"}
        self.assertEqual(self.prop("time_left", **movie, PercentPlayed="30"), "1h 24m")
        self.assertEqual(self.prop("time_left", **movie, PercentPlayed="99"), "2m")
        self.assertEqual(self.prop("time_left", **movie, PercentPlayed="50"), "1h")
        episode = {"DBType": "episode", "Duration(secs)": "2700"}
        self.assertEqual(self.prop("time_left", **episode, PercentPlayed="1"), "45m")
        self.assertEqual(self.prop("time_left", **movie), "")  # not started
        self.assertEqual(self.prop("time_left", DBType="movie", PercentPlayed="5"), "")
        season = {"DBType": "season", "Duration(secs)": "2700"}
        season["Property(WatchedEpisodePercent)"] = "50"
        self.assertEqual(self.prop("time_left", **season), "")
        self.assertEqual(self.calls, [])

    def test_resume_seconds(self):
        def served(**labels):
            self.labels = labels
            (item,) = self.handler.progressbar()
            return item["Duration"], item["resume"]

        # Part-watched with a runtime: seconds, for EndTimeResume (now + 5040 s)
        movie = {"DBType": "movie", "Duration(secs)": "7200", "PercentPlayed": "30"}
        self.assertEqual(served(**movie), (7200, {"position": 2160, "total": 7200}))
        episode = movie | {"DBType": "episode", "Duration(secs)": "2700"}
        self.assertEqual(served(**episode), (2700, {"position": 810, "total": 2700}))
        # A fractional position: 180.67 s of 2581, still 7 %, 2400.33 s (41m) left
        odd = episode | {"Duration(secs)": "2581", "PercentPlayed": "7"}
        _, resume = served(**odd)
        self.assertAlmostEqual(resume["position"], 180.67)
        self.assertEqual(round(resume["position"] / resume["total"] * 100), 7)
        self.assertEqual(self.prop("time_left", **odd), "41m")
        # Percent of 100 otherwise: no runtime, a season, unstarted, watched
        percent = {"position": 30, "total": 100}
        self.assertEqual(served(**movie | {"Duration(secs)": ""}), (0, percent))
        season = {"DBType": "season", "Duration(secs)": "2700"}
        season["Property(WatchedEpisodePercent)"] = "30"
        self.assertEqual(served(**season), (0, percent))
        unstarted = movie | {"PercentPlayed": "0"}
        self.assertEqual(served(**unstarted), (0, {"position": 0, "total": 100}))
        self.watched = True
        self.assertEqual(served(**unstarted), (0, {"position": 100, "total": 100}))
        self.watched = False
        self.alive = iter([True, False]).__next__  # superseded: the bare item too
        self.assertEqual(served(**movie)[1], {"position": 2160, "total": 7200})

    def test_next_episode(self):
        show = {"DBType": "tvshow", "DBID": "7", "Season": "4"}  # a show's Season: 4
        show["Property(UnwatchedEpisodes)"] = "4"
        show["Property(WatchedEpisodes)"] = "9"
        self.assertEqual(self.prop("next_episode", **show), "2x10")
        self.assertNotIn("season", self.calls.pop())
        show["Property(WatchedEpisodes)"] = "0"  # unwatched: its first episode too
        self.assertEqual(self.prop("next_episode", **show), "2x10")
        self.assertNotIn("season", self.calls.pop())
        unwatched_season = show | {"DBType": "season", "TvShowDBID": "7", "Season": "3"}
        properties = self.prop_all(**unwatched_season)  # not started: its next too
        self.assertEqual(
            (properties["next_episode"], properties["new_kind"]), ("3x01", "episode")
        )
        self.assertEqual(self.calls.pop()["season"], 3)
        favourite = unwatched_season | {"DBID": "40", "TvShowDBID": ""}
        favourite["Property(tvshowid)"] = "7"
        self.assertEqual(self.prop("next_episode", **favourite), "3x01")
        self.assertEqual(self.calls.pop()["tvshowid"], 7)  # a helper season's show id
        for empty in (
            {"Property(UnwatchedEpisodes)": "0"},
            {"Property(tvshowid)": ""},
            {"DBID": ""},  # another add-on's season: its tvshowid may be a TMDb id
        ):
            self.assertEqual(self.prop("next_episode", **favourite | empty), "")
        self.assertEqual(self.calls, [])  # none left or no show id: no query
        show["Property(InProgressEpisodes)"] = "1"  # its first episode, part-watched
        self.assertEqual(self.prop("next_episode", **show), "2x10")
        self.calls.clear()
        self.assertEqual(self.prop("next_episode", **show, TvShowDBID=""), "2x10")
        self.assertEqual(self.calls.pop()["tvshowid"], 7)
        for empty in ({"Property(UnwatchedEpisodes)": "0"}, {"DBID": ""}):
            self.assertEqual(self.prop("next_episode", **show | empty), "")
        self.assertEqual(self.calls, [])  # watched, or a plugin's show: no query

        season = show | {"DBType": "season", "DBID": "40", "TvShowDBID": "7"}
        self.assertEqual(self.prop("next_episode", **season | {"Season": "2"}), "2x10")
        call = self.calls.pop()
        self.assertEqual((call["tvshowid"], call["season"]), (7, 2))
        self.prop("next_episode", **season | {"Season": ""})  # * All seasons
        self.assertNotIn("season", self.calls.pop())  # -1 fails GetEpisodes' minimum
        self.episodes = self.episodes[:1]  # only a special left
        self.assertEqual(self.prop("next_episode", **season | {"Season": ""}), "")
        self.assertEqual(self.shows, [])  # no lastplayed, started or not

    def test_next_runtime(self):
        show = {"DBType": "tvshow", "DBID": "7", "Property(UnwatchedEpisodes)": "4"}
        show["Property(WatchedEpisodes)"] = "9"
        self.assertEqual(self.prop("next_runtime", **show), "43m")  # 2x10, 43:01
        self.assertIn("runtime", self.calls.pop()["properties"])
        season = show | {"DBType": "season", "TvShowDBID": "7", "Season": "3"}
        self.assertEqual(self.prop("next_runtime", **season), "1h 2m")  # 3x01
        episodes = self.episodes
        for runtime, shown in ((2610, "44m"), (3590, "1h")):  # half up; a round hour
            self.episodes = [ep | {"runtime": runtime} for ep in episodes]
            self.assertEqual(self.prop("next_runtime", **show), shown)
        self.episodes = [ep | {"runtime": 0} for ep in episodes]  # none known
        self.assertEqual(self.prop("next_runtime", **show), "")
        self.episodes = episodes[:1]  # only a special left: its runtime (8A)
        self.assertEqual(self.prop("next_runtime", **show), "10m")
        self.assertEqual(self.prop("next_runtime", **season | {"Season": "0"}), "10m")
        self.assertEqual(len(self.calls), 6)  # one GetEpisodes per serve

    def test_new(self):
        show = {"DBType": "tvshow", "DBID": "7", "Property(UnwatchedEpisodes)": "4"}
        show["Property(WatchedEpisodes)"] = "9"
        self.assertEqual(self.prop("new", **show), "true")  # 3x01, aired 10 days ago
        self.assertIn("firstaired", self.calls.pop()["properties"])
        self.handler.params["new_days"] = "10"  # on the cutoff date: still new
        self.assertEqual(self.prop("new", **show), "true")
        self.handler.params["new_days"] = "9"  # the special aired 3 days ago counts
        self.assertEqual(self.prop("new", **show), "true")
        self.handler.params["new_days"] = "2"  # before both
        self.assertEqual(self.prop("new", **show), "")
        del self.handler.params["new_days"]
        # Started or not, Kodi's item or the add-on's: no lastplayed rule
        for started in (
            {"Property(WatchedEpisodes)": "0"},
            {"Property(WatchedEpisodes)": "0", "Property(InProgressEpisodes)": "1"},
            {"Property(WatchedEpisodes)": "0", "LastPlayed": "27/10/2026"},
        ):
            self.assertEqual(self.prop("new", **show | started), "true")
        season = show | {"DBType": "season", "TvShowDBID": "7", "Season": "3"}
        self.assertEqual(self.prop("new", **season), "true")  # its own 3x01 (13A)
        self.episodes = []  # the library lost them since the item was listed
        self.assertEqual(self.prop("new", **show), "")
        self.assertEqual((len(self.calls), self.shows), (8, []))

    def test_new_kind(self):
        def kind(rows, **labels):
            self.episodes = [
                {"runtime": 0, "dateadded": days_ago(400)} | row for row in rows
            ]
            properties = self.prop_all(**show | labels)
            self.assertEqual(
                properties["new"], "true" if properties["new_kind"] else ""
            )
            return properties["new_kind"]

        show = {"DBType": "tvshow", "DBID": "7", "Property(UnwatchedEpisodes)": "3"}
        show["Property(WatchedEpisodes)"] = "0"
        premiere = {"season": 3, "episode": 1, "firstaired": aired(10)}
        older = {"season": 2, "episode": 9, "firstaired": aired(400)}
        special = {"season": 0, "episode": 4, "firstaired": aired(3)}
        added = {"dateadded": days_ago(5)}
        # A show added lately and not started: New, over its new season
        self.assertEqual(kind([premiere | added, older | added]), "show")
        # Its date added is its earliest episode's: long ago, so its new season
        self.assertEqual(kind([older | added, premiere]), "season")
        for started in (
            {"Property(WatchedEpisodes)": "9"},
            {"Property(InProgressEpisodes)": "1"},  # one part-watched
        ):
            self.assertEqual(kind([premiere | added], **started), "season")
        self.handler.params["new_days"] = "4"  # bounds the date added too
        self.assertEqual(kind([older | added]), "")
        del self.handler.params["new_days"]
        # Unwatched episodes aired within new_days, specials too
        self.assertEqual(kind([older, special]), "episode")
        recent = {"season": 2, "episode": 10, "firstaired": aired(2)}
        self.assertEqual(kind([older, special, recent]), "episodes")
        self.assertEqual(kind([older, recent, premiere]), "season")
        # A new season is a 2nd season's first or later: not a show's premiere, nor a
        # Specials season's first
        first = {"season": 1, "episode": 1, "firstaired": aired(2)}
        self.assertEqual(kind([first], **{"Property(WatchedEpisodes)": "1"}), "episode")
        self.assertEqual(kind([special | {"episode": 1}]), "episode")
        self.assertEqual(kind([older]), "")
        # A season: its own episodes, never New nor New season (13A)
        season = {"DBType": "season", "TvShowDBID": "7", "Season": "3"}
        self.assertEqual(kind([premiere | added], **season), "episode")
        self.assertEqual(
            kind([premiere, premiere | {"episode": 2}], **season), "episodes"
        )
        self.assertEqual(self.calls[-1]["season"], 3)
        self.assertIn("dateadded", self.calls[-1]["properties"])
        self.assertEqual(len(self.calls), 13)  # one GetEpisodes each

    def test_specials_next(self):
        show = {"DBType": "tvshow", "DBID": "7", "Property(UnwatchedEpisodes)": "2"}
        show["Property(WatchedEpisodes)"] = "20"
        specials = [
            {"season": 0, "episode": 3, "firstaired": aired(900), "runtime": 1200},
            {"season": 0, "episode": 2, "firstaired": aired(950), "runtime": 3000},
        ]
        self.episodes = [ep | {"dateadded": days_ago(400)} for ep in specials]
        properties = self.prop_all(**show)  # specials alone left: SPECIAL NEXT (8A)
        self.assertEqual(
            (
                properties["next_episode"],
                properties["next_special"],
                properties["next_runtime"],
            ),
            ("", "true", "50m"),  # the first of them, 0x02
        )
        season = show | {"DBType": "season", "DBID": "40", "TvShowDBID": "7"}
        properties = self.prop_all(**season | {"Season": "0"})  # the Specials season
        self.assertEqual(
            (properties["next_special"], properties["next_runtime"]), ("true", "50m")
        )
        self.assertEqual(self.calls[-1]["season"], 0)
        self.episodes += self.episodes_regular
        properties = self.prop_all(**show)  # regular episodes always first
        self.assertEqual(
            (properties["next_episode"], properties["next_special"]), ("2x10", "")
        )

    def test_new_by_air_date(self):
        show = {"DBType": "tvshow", "DBID": "7", "Property(UnwatchedEpisodes)": "4"}
        show["Property(WatchedEpisodes)"] = "9"
        episodes = self.episodes
        # Long aired, added (and half watched) this week: never new
        self.episodes = [ep | {"firstaired": aired(4000)} for ep in episodes]
        self.assertEqual(self.prop("new", **show), "")
        self.episodes = [ep | {"firstaired": aired(31)} for ep in episodes]
        self.assertEqual(self.prop("new", **show), "")
        self.episodes = [ep | {"firstaired": ""} for ep in episodes]  # none known
        self.assertEqual(self.prop("new", **show), "")
        self.episodes[2] = episodes[2] | {"firstaired": aired(-7)}  # a pre-release
        self.assertEqual(self.prop("new", **show), "true")
        # Only a special aired lately: new, and its next is still 2x10
        self.episodes = [ep | {"firstaired": aired(400)} for ep in episodes]
        self.episodes[0] = episodes[0]
        properties = self.prop_all(**show)
        self.assertEqual(
            (properties["next_episode"], properties["new"]), ("2x10", "true")
        )
        self.assertEqual((len(self.calls), self.shows), (5, []))

    def test_new_abbott(self):
        # 6x01 part-watched (no play count: still in the unwatched call), 6x02 not
        # started, both aired lately; Kodi's show lastplayed is 6x01's part-play
        self.episodes = [
            {"season": 6, "episode": 1, "firstaired": aired(17), "runtime": 1320},
            {"season": 6, "episode": 2, "firstaired": aired(10), "runtime": 1320},
        ]
        for ep in self.episodes:
            ep["dateadded"] = days_ago(17)
        show = {"DBType": "tvshow", "DBID": "7", "Property(UnwatchedEpisodes)": "2"}
        show |= {"Property(WatchedEpisodes)": "95", "Property(InProgressEpisodes)": "1"}
        properties = self.prop_all(**show)
        self.assertEqual(
            (properties["next_episode"], properties["new"]), ("6x01", "true")
        )
        started = {"DBType": "episode", "DBID": "601", "PercentPlayed": "40"}
        self.assertNotIn("new", self.prop_all(**started | {"Duration(secs)": "1320"}))
        self.episode_aired = aired(10)
        self.assertEqual(self.prop("new", DBType="episode", DBID="602"), "true")
        self.assertEqual((self.episode_ids, self.shows), ([602], []))

    def test_new_film(self):
        film = {"DBType": "movie", "DBID": "12"}
        self.assertEqual(self.prop("new", **film), "true")  # added 5 days ago
        self.handler.params["new_days"] = "4"
        self.assertEqual(self.prop("new", **film), "")
        del self.handler.params["new_days"]
        self.film_added = None
        self.assertEqual(self.prop("new", **film), "")
        self.film_added = ""  # no dateadded
        self.assertEqual(self.prop("new", **film), "")
        self.assertEqual(self.films, [12] * 4)
        self.assertEqual(self.fields, [["dateadded"]] * 4)  # a film: still added
        for labels in (
            film | {"PercentPlayed": "30"},  # started
            film | {"DBID": ""},  # a plugin's film
            film | {"DBType": "musicvideo"},
        ):
            self.assertNotIn("new", self.prop_all(**labels))
        self.watched = True
        self.assertNotIn("new", self.prop_all(**film))
        self.watched = False
        self.alive = iter([True, True, False]).__next__  # focus left after the move
        self.assertNotIn("new", self.prop_all(**film))
        self.assertEqual((self.films, self.calls, self.shows), ([12] * 4, [], []))
        self.assertEqual(self.episode_ids, [])

    def test_new_episode(self):
        episode = {"DBType": "episode", "DBID": "301"}
        self.assertEqual(self.prop("new", **episode), "true")  # aired 2 days ago
        self.handler.params["new_days"] = "1"
        self.assertEqual(self.prop("new", **episode), "")
        del self.handler.params["new_days"]
        for days, new in ((30, "true"), (31, ""), (-3, "true"), (4000, "")):
            self.episode_aired = aired(days)  # -3: a pre-release file; 4000: GoT
            self.assertEqual(self.prop("new", **episode), new)
        self.episode_aired = None
        self.assertEqual(self.prop("new", **episode), "")
        self.episode_aired = ""  # not aired yet, or the scraper had no date
        self.assertEqual(self.prop("new", **episode), "")
        self.assertEqual(self.episode_ids, [301] * 8)
        self.assertEqual(self.fields, [["firstaired"]] * 8)
        for labels in (
            episode | {"PercentPlayed": "30", "Duration(secs)": "2700"},  # started
            episode | {"DBID": ""},  # a plugin's episode
        ):
            self.assertNotIn("new", self.prop_all(**labels))
        self.watched = True
        self.assertNotIn("new", self.prop_all(**episode))
        self.watched = False
        self.alive = iter([True, True, False]).__next__  # focus left after the move
        self.assertNotIn("new", self.prop_all(**episode))
        self.alive = iter([True, True, True]).__next__  # one check before the call
        self.episode_aired = aired(2)
        self.assertEqual(self.prop("new", **episode), "true")
        self.assertEqual(self.episode_ids, [301] * 9)
        self.assertEqual((self.films, self.calls, self.shows), ([], [], []))

    def test_focus_lost(self):
        show = {"DBType": "tvshow", "DBID": "7", "Property(UnwatchedEpisodes)": "4"}
        show["Property(WatchedEpisodes)"] = "9"
        moved = mock.Mock()
        for checks in (
            [True, False],  # before the move
            [True, True, False],  # after it
        ):
            self.alive = iter(checks).__next__
            with mock.patch.object(progress.ProgressBarManager, "update", moved):
                properties = self.prop_all(**show)
            shown = {key: value for key, value in properties.items() if value}
            self.assertEqual(shown, {"unwatchedepisodes": "4"})  # a show: time_left ""
            self.assertEqual(self.calls, [])
        self.alive = iter([True, True, True]).__next__  # no check after the move's
        self.assertEqual(self.prop("new", **show), "true")
        self.assertEqual((len(self.calls), self.shows, moved.call_count), (1, [], 1))

    def test_next_air(self):
        cached, asks = {}, []

        def tmdb(**kwargs):
            asks.append(kwargs)
            return cached.get("item"), False

        self.handler._get_tmdb_item = tmdb
        show = {"DBType": "tvshow", "DBID": "7", "Property(WatchedEpisodes)": "9"}
        show["Property(UnwatchedEpisodes)"] = "0"  # fully watched: no episode query
        self.assertEqual(self.prop("next_air", **show), "")  # not cached
        cached["item"] = {"properties": {}}  # ended, or between seasons
        self.assertEqual(self.prop("next_air", **show), "")
        for days, shown, today in ((23, True, ""), (0, True, "true"), (-1, False, "")):
            day = date.today() + timedelta(days=days)
            cached["item"]["properties"]["tmdb_next_air_date"] = day.isoformat()
            expected = f"{day.day} #{50 + day.month}" if shown else ""  # %-d, Kodi's %b
            properties = self.prop_all(**show)
            self.assertEqual(properties["next_air"], expected)
            self.assertEqual(properties["next_air_today"], today)  # 5A: AIRS TODAY
        self.handler.params["date_format"] = "%A %d %B, %b"
        self.assertEqual(self.prop("next_air", **show), "")  # still yesterday
        day = date.today() + timedelta(days=2)
        cached["item"]["properties"]["tmdb_next_air_date"] = day.isoformat()
        when = f"{day:%A %d %B}, #{50 + day.month}"  # only %b is Kodi's
        self.assertEqual(self.prop("next_air", **show), when)
        follow = {"append_artwork": False, "cache_only": True, "follow": None}
        self.assertEqual(asks[0], follow | {"show": False})
        # Cached before the numbers were kept: the date alone
        self.assertEqual(self.prop("next_air_episode", **show), "")
        numbers = {"tmdb_next_air_episode": "1", "tmdb_next_air_season": "3"}
        cached["item"]["properties"] |= numbers
        self.assertEqual(self.prop("next_air_episode", **show), "3x01")
        cached["item"]["properties"]["tmdb_next_air_date"] = "2000-01-01"
        self.assertEqual(self.prop_all(**show)["next_air_episode"], "")  # past
        for dbtype in ("episode", "movie"):
            self.assertNotIn("next_air", self.prop_all(**show | {"DBType": dbtype}))
        self.assertEqual((len(self.calls), len(asks)), (0, 10))  # no library call
        # 6B: with episodes left too, unstarted (an ended show never begun) or started,
        # from the same cache read and no library call of its own
        day = date.today() + timedelta(days=8)
        cached["item"]["properties"]["tmdb_next_air_date"] = day.isoformat()
        for watched, left in (("0", "10"), ("9", "1")):
            counts = {"Property(WatchedEpisodes)": watched}
            counts["Property(UnwatchedEpisodes)"] = left
            properties = self.prop_all(**show | counts)
            self.assertEqual(properties["next_air_episode"], "3x01")
            self.assertEqual(properties["next_episode"], "2x10")
        self.assertEqual((len(self.calls), len(asks)), (2, 12))  # its GetEpisodes
        # 13A: a season, left or fully watched, when the airing is in it, by its show
        season = show | {"DBType": "season", "DBID": "40", "TvShowDBID": "7"}
        for number, shown in (("3", "3x01"), ("2", ""), ("0", "")):
            for left in ("0", "2"):
                labels = season | {"Season": number}
                labels["Property(UnwatchedEpisodes)"] = left
                self.assertEqual(self.prop("next_air_episode", **labels), shown)
        self.assertEqual(asks[-1], follow | {"show": True})  # its show's entry
        del cached["item"]["properties"]["tmdb_next_air_season"]  # the date alone
        self.assertEqual(self.prop("next_air", **season | {"Season": "3"}), "")
        self.assertNotEqual(self.prop("next_air", **show), "")

    def test_air_dates_short_months(self):
        props = {}
        self.handler._get_tmdb_item = lambda **kwargs: ({"properties": props}, False)
        show = {"DBType": "tvshow", "DBID": "7", "Property(WatchedEpisodes)": "9"}
        show["Property(UnwatchedEpisodes)"] = "0"
        po = HELPER / "resources/language/resource.language.fr_fr/strings.po"
        (french,) = re.findall(
            r'"#32618"\nmsgid ".*"\nmsgstr "(.*)"', po.read_text("utf-8")
        )
        # French with short_months=3: three letters, not Kodi's janv., juill. or déc.
        self.handler.params["short_months"] = "3"
        with mock.patch.object(
            utilities.ADDON, "getLocalizedString", {32618: french}.get
        ):
            for month, short in ((1, "jan"), (7, "jul"), (8, "aoû"), (12, "déc")):
                day = date(date.today().year + 1, month, 8)
                props["tmdb_next_air_date"] = day.isoformat()
                self.assertEqual(self.prop("next_air", **show), f"8 {short}")
            del self.handler.params["short_months"]  # opt-in: without it, Kodi's own
            self.assertEqual(self.prop("next_air", **show), "8 #62")
        self.handler.params["short_months"] = "3"  # en_gb's "-": Kodi's own (51-62)
        self.assertEqual(self.prop("next_air", **show), "8 #62")

    def test_air_day_writes_its_own_unpadded_day(self):
        class Day(date):  # Windows' strftime: no %-d
            def strftime(self, fmt):
                assert "%-d" not in fmt, fmt
                return super().strftime(fmt)

        self.handler.params["date_format"] = "%-d %b %Y, %d"
        self.assertEqual(self.handler._air_day(Day(2027, 3, 4)), "4 #53 2027, 04")

    def test_air_day_puts_the_month_first_where_the_language_does(self):
        area = sys.modules[type(self.handler)._air_day.__module__]
        for month, text in (
            ("11月", "11月28日"),
            ("11월", "11월28일"),
            ("Nov", "28 Nov"),
        ):
            with mock.patch.object(area, "getLocalizedString", {61: month}.get):
                self.assertEqual(self.handler._air_day(date(2027, 11, 28)), text)

    def test_follow_tmdb_is_opt_in_and_masked(self):
        asks, followed = [], [False]

        def tmdb(**kwargs):
            asks.append(kwargs["follow"])
            return None, followed[0]

        self.handler._get_tmdb_item = tmdb
        self.handler.again = served = mock.Mock()
        show = {"DBType": "tvshow", "DBID": "7", "Property(WatchedEpisodes)": "9"}
        show["Property(UnwatchedEpisodes)"] = "0"
        self.assertEqual(self.prop("tmdb_pending", **show), "")
        self.assertEqual(asks, [None])  # without follow_tmdb: no re-serve to mask
        self.handler.params["follow_tmdb"] = "true"
        followed[0] = True  # the metadata serve's fetch runs: the bar follows it
        self.assertEqual(self.prop("tmdb_pending", **show), "true")
        self.assertEqual(asks[-1], served)
        followed[0] = False  # ended: its re-serve comes without the flag
        self.assertEqual(self.prop("tmdb_pending", **show), "")

    def test_tmdb_answer_turns_no_row_flip(self):
        # M656: a show's first focus; its next row shows through the wait, no dip
        followed, tmdb = [True], {}
        airs = (date.today() + timedelta(days=9)).isoformat()
        self.handler._get_tmdb_item = lambda **kwargs: (
            {"properties": tmdb},
            followed[0],
        )
        self.handler.params["follow_tmdb"] = "true"
        self.handler.again = mock.Mock()
        show = {"DBType": "tvshow", "DBID": "7", "Property(UnwatchedEpisodes)": "4"}
        waiting = self.prop_all(**show)
        self.assertEqual(waiting["tmdb_pending"], "true")
        followed[0] = False  # the fetch ended: TMDb's answer, served again
        tmdb |= {"tmdb_next_air_date": airs, "tmdb_next_air_season": "3"}
        answer = self.prop_all(**show)
        self.assertEqual(answer["tmdb_pending"], "")
        self.assertNotEqual(answer["next_air"], "")  # TMDb's own: still no turn
        self.assertEqual(answer["next_episode"], waiting["next_episode"])
        self.assertEqual(answer["row_flip"], waiting["row_flip"])
        self.episodes = self.episodes[:3]  # 2x10 watched since: a change in place
        self.assertNotEqual(self.prop("row_flip", **show), answer["row_flip"])
        followed[0] = True  # asked again: a change during the wait still turns it
        waiting = self.prop_all(**show)
        self.episodes = self.episodes[:2]
        self.assertNotEqual(self.prop("row_flip", **show), waiting["row_flip"])
        waiting = self.prop_all(**show)
        followed[0] = False  # the answer's serve carries a library change: it turns
        self.episodes = self.episodes[:1]
        answer = self.prop_all(**show)
        self.assertNotEqual(answer["next_special"], waiting["next_special"])
        self.assertNotEqual(answer["row_flip"], waiting["row_flip"])

    def test_rewatch(self):
        def bar(days, resumed=(), **labels):
            """The played episodes' lastplayed, days ago each; resumed: part-played."""
            self.played = [
                {"season": 1 + i // 4, "episode": 1 + i % 4, "runtime": 2700}
                | {"lastplayed": days_ago(ago), "resume": {"position": i in resumed}}
                for i, ago in enumerate(days)
            ]
            self.labels = show | labels
            (item,) = self.handler.progressbar()
            return item["resume"]["position"], defaultdict(str, item["properties"])

        show = {"DBType": "tvshow", "DBID": "7", "Property(WatchedEpisodes)": "8"}
        show["Property(UnwatchedEpisodes)"] = "0"  # fully watched
        self.watched = True  # Kodi's watched overlay: a full bar
        first = [400 - i for i in range(8)]  # the first viewing, in order, long ago
        parse = mock.MagicMock()
        with patch_areas(region_date=parse):
            props = bar([5, 4, 3] + first[3:], LastPlayed="1/1/2020")[1]
        self.assertEqual(props["rewatch"], "")  # opt-in
        self.assertEqual(self.calls, [])  # off: nothing read ahead
        parse.assert_not_called()  # nor its last played parsed
        self.handler.params["rewatch_days"] = "90"
        # A pass through 1x01-2x01 these days, the rest last year: 5 of 8 (15A)
        position, props = bar([9, 8, 7, 6, 5] + first[5:])
        self.assertEqual((position, props["rewatch"]), (62.5, "true"))
        shown = props["unwatchedepisodes"], props["next_episode"], props["next_runtime"]
        self.assertEqual(shown, ("3", "2x02", "45m"))  # 2X02 NEXT → 45M
        # Its next part-played (its lastplayed moved): still 5, next 2x02
        self.assertEqual(bar([9, 8, 7, 6, 5, 0] + first[6:], resumed={5})[0], 62.5)
        # Started again after an abandoned pass: 1x01 and part of 1x02 today, 1x03-2x01
        # months ago: a pass needs 1x02 started, and counts it once watched
        position, props = bar([0, 0, 89, 88, 87] + first[5:], resumed={1})
        self.assertEqual((position, props["next_episode"]), (12.5, "1x02"))
        for none in (
            [0, 90, 89, 88, 87] + first[5:],  # 1x01 alone today: 1x02 not started
            [5] + first[1:],  # 1x01 alone played again (a start by mistake, a visitor)
            first,  # watched once, in order: no rewatch
            [10] * 8,  # Mark as watched: one time for all
            first[:4] + [3] + first[5:],  # a favourite (2x01) played again
            first[:6] + [3] + first[7:],  # one near the end played again
            [399] + first[1:],  # the pilot played twice in the first viewing
            [5, 4, first[2], 3] + first[4:],  # 1x03 skipped: no run since 1x01
        ):
            self.assertEqual(bar(none)[1]["rewatch"], "", none)
        # 1x03 before 1x02: the pass is what has played since 1x01, in any order
        self.assertEqual(bar([5, 3, 4] + first[3:])[0], 37.5)
        # The finale part-played again after watching in order: no rewatch (re-review)
        self.assertEqual(bar(first[:7] + [0], resumed={7})[1]["rewatch"], "")
        # 17B: ended once its latest play is older than rewatch_days
        self.assertEqual(bar([95, 94, 93] + first[3:])[1]["rewatch"], "")
        self.handler.params["rewatch_days"] = "120"
        self.assertEqual(bar([95, 94, 93] + first[3:])[1]["rewatch"], "true")
        self.handler.params["rewatch_days"] = "90"

        # A show's last play (ListItem.LastPlayed, a date in the region's short date)
        # before rewatch_days: no pass can count, so no episode read
        def played_on(days):  # as Kodi prints it with getRegion's "%-d/%-m/%Y"
            day = date.today() - timedelta(days=days)
            return {"LastPlayed": f"{day.day}/{day.month}/{day.year}"}

        calls = len(self.calls)
        props = bar([95, 94, 93] + first[3:], **played_on(93))[1]
        self.assertEqual((props["rewatch"], len(self.calls)), ("", calls))
        bar([92, 91, 90] + first[3:], **played_on(90))  # rewatch_days' first day
        self.assertEqual(len(self.calls), calls + 1)
        self.handler.params["rewatch_days"] = "120"
        props = bar([95, 94, 93] + first[3:], **played_on(93))[1]
        self.assertEqual((props["rewatch"], len(self.calls)), ("true", calls + 2))
        self.handler.params["rewatch_days"] = "90"
        # A date its format can't read (a month's name): read as today
        props = bar([9, 8, 7, 6, 5] + first[5:], LastPlayed="3 déc. 2026")[1]
        self.assertEqual(props["rewatch"], "true")
        self.assertEqual(progress.region_date("03/12/2026"), "2026-12-03")
        windows = {"dateshort": "%#d/%#m/%Y"}  # getRegion's %- on Windows
        with mock.patch.object(progress, "getRegion", windows.get):
            self.assertEqual(progress.region_date("3/12/2026"), "2026-12-03")
        # 16A: news rows stay served; the skin lets a browsing bar's rewatch win
        self.handler._get_tmdb_item = lambda **kwargs: (
            {"properties": {"tmdb_next_air_date": str(date.today())}},
            False,
        )
        props = bar([5, 4] + first[2:])[1]
        self.assertEqual((props["rewatch"], props["next_air_today"]), ("true", "true"))
        # A season's own episodes (13A, 15A)
        season = {"DBType": "season", "DBID": "40", "TvShowDBID": "7", "Season": "1"}
        position, props = bar([5, 4] + first[2:], **season)  # 1x01-1x02 of its four
        self.assertEqual((position, props["next_episode"]), (50, "1x03"))
        self.assertEqual(self.calls[-1]["season"], 1)
        calls = len(self.calls)
        bar([5] + first[1:], **season | {"Season": "0"})  # Specials: never a rewatch
        self.assertEqual(len(self.calls), calls)
        # Specials alone left: still a rewatch, over SPECIAL NEXT (review 3)
        self.episodes = [ep for ep in self.episodes if not ep["season"]]
        props = bar([5, 4] + first[2:], **{"Property(UnwatchedEpisodes)": "1"})[1]
        self.assertEqual((props["rewatch"], props["next_special"]), ("true", ""))
        self.assertEqual(
            self.calls[-2]["filter"]["and"], [self.handler.filter_unwatched]
        )
        # Regular episodes left: no rewatch, and no second read
        self.episodes = self.episodes_regular
        props = bar([5] + first[1:], **{"Property(UnwatchedEpisodes)": "3"})[1]
        self.assertEqual((props["rewatch"], props["next_episode"]), ("", "2x10"))
        self.assertEqual(
            self.calls[-1]["filter"]["and"], [self.handler.filter_unwatched]
        )

    def test_stop_rewatch(self):
        home = sys.modules["xbmcgui"].Window(10000)
        stops = Path(tempfile.mkdtemp(), "rewatch_stopped.json")
        notify = mock.Mock()
        patch(self, (progress, "REWATCH_STOPS", stops), (actions, "json_call", notify))
        show = {"DBType": "tvshow", "DBID": "7", "Property(WatchedEpisodes)": "4"}
        show["Property(UnwatchedEpisodes)"] = "0"
        self.watched = True
        self.played.insert(2, self.played[1] | {"episode": 3})  # Season 1 of three

        def bar(last=5, **labels):  # 1x01 and 1x02 played again, last days ago
            for ep in self.played[:2]:
                ep["lastplayed"] = days_ago(last)
            return self.prop("rewatch", **show | labels)

        self.handler.params["rewatch_days"] = "90"

        self.assertEqual(bar(), "true")
        shown = home.getProperty("rewatch"), home.getProperty("rewatch_show")
        self.assertEqual(shown, ("7", "7"))  # the menu's Stop rewatch shows
        actions.stop_rewatch(id="40", type="season")  # a season's id: not the serve's
        self.assertFalse(stops.exists())
        actions.stop_rewatch(id="7", type="tvshow")
        self.assertEqual(list(json.loads(stops.read_text())), ["7"])  # this device's
        self.assertEqual(home.getProperty("rewatch"), "")  # hidden at once
        notify.assert_called_once()  # the service serves the bar again
        self.assertEqual(notify.call_args.args[0], "JSONRPC.NotifyAll")
        self.assertEqual(bar(), "")  # its latest play is before the mark
        self.assertEqual(home.getProperty("rewatch"), "")
        season = {"DBType": "season", "DBID": "40", "TvShowDBID": "7", "Season": "1"}
        self.assertEqual(bar(**season), "")  # the mark is its show's
        self.assertEqual(bar(last=-1), "true")  # a play after it: shown again
        self.assertEqual(bar(last=-1, **season), "true")
        shown = home.getProperty("rewatch"), home.getProperty("rewatch_show")
        self.assertEqual(shown, ("40", "7"))
        bar(**{"Property(UnwatchedEpisodes)": "2"})  # another show or season serves
        self.assertEqual(home.getProperty("rewatch"), "")
        bar(last=-1)
        self.prop_all(DBType="movie", DBID="7")  # any bar serve clears them
        self.assertEqual(
            (home.getProperty("rewatch"), home.getProperty("rewatch_show")), ("", "")
        )
        self.assertNotIn("SetEpisodeDetails", str(self.calls))  # nothing written

    def test_show_news(self):
        props = {}
        self.handler._get_tmdb_item = lambda **kwargs: ({"properties": props}, False)
        show = {"DBType": "tvshow", "DBID": "7", "Property(WatchedEpisodes)": "9"}
        show["Property(UnwatchedEpisodes)"] = "0"  # fully watched
        for status, shown in (
            ("Ended", "ended"),
            ("Canceled", "ended"),
            ("Returning Series", "returning"),
            ("In Production", ""),
        ):
            props["tmdb_status"] = status
            self.assertEqual(self.prop("show_status", **show), shown)
        self.assertEqual(self.calls, [])  # no last aired episode: no lookup
        # The library's newest outside the specials is 3x01: one GetEpisodes for it
        # alone, or, with rewatches on, the read ahead's (_played)
        last = {"tmdb_last_air_season": "3", "tmdb_last_air_episode": "1"}
        props |= last | {"tmdb_last_air_date": date.today().isoformat()}
        self.assertEqual(self.prop("new_episode", **show), "")
        asked = self.calls[-1]
        self.assertEqual(
            (asked["limits"], asked["filter"]["and"]),
            ({"start": 0, "end": 1}, [{"field": "season"}]),
        )
        self.assertEqual(asked["sort"], {"method": "episode", "order": "descending"})
        self.handler.params["rewatch_days"] = "90"
        self.played.reverse()  # newest by its season and number, not Kodi's order
        self.assertEqual(self.prop("new_episode", **show), "")
        self.assertNotIn("limits", self.calls[-1])  # the read ahead's, all of them
        del self.handler.params["rewatch_days"]
        props["tmdb_last_air_episode"] = "2"
        properties = self.prop_all(**show)
        day = date.today()
        self.assertEqual(properties["new_episode"], "3x02")
        self.assertEqual(
            properties["new_episode_aired"], f"{day.day} #{50 + day.month}"
        )
        self.assertEqual(properties["new_episode_today"], "true")  # 5A: AIRED TODAY
        day -= timedelta(days=5)
        props["tmdb_last_air_date"] = day.isoformat()  # 2A: AIRED 21 Nov → 3x02
        properties = self.prop_all(**show)
        self.assertEqual(
            properties["new_episode_aired"], f"{day.day} #{50 + day.month}"
        )
        self.assertEqual(properties["new_episode_today"], "")
        props["tmdb_last_air_date"] = date.today().isoformat()
        props |= {"tmdb_last_air_season": "2", "tmdb_last_air_episode": "12"}
        self.assertEqual(self.prop("new_episode", **show), "")  # missing, but older
        props["tmdb_last_air_season"] = "4"  # a season the library lacks
        self.assertEqual(self.prop("new_episode", **show), "4x12")
        calls = len(self.calls)
        old = date.today() - timedelta(days=31)  # aired before new_days: an ended show
        props["tmdb_last_air_date"] = old.isoformat()
        self.assertEqual(self.prop("new_episode", **show), "")
        del props["tmdb_last_air_date"]  # cached before the date was kept
        self.assertEqual(self.prop("new_episode", **show), "")
        props["tmdb_last_air_season"] = "0"  # a special, as next_episode leaves out
        self.assertEqual(self.prop("new_episode", **show), "")
        self.assertEqual(self.prop("new_episode", **show | {"DBID": ""}), "")
        self.assertEqual(len(self.calls), calls)  # none needed one


TIDB = {
    "tvdb_id": 81189,
    "type": "tv",
    "season": 1,
    "episode": 1,
    "group_duration_ms": 3480000,
    "intro": [
        {"start_ms": 61000, "end_ms": 91000, "confidence": 0.6, "submission_count": 2},
        {"start_ms": 60500, "end_ms": 90500, "confidence": 0.9, "submission_count": 7},
        {"start_ms": 95000, "end_ms": 94000, "confidence": 1.0},  # ends before start
    ],
    "recap": [{"start_ms": None, "end_ms": 30000, "confidence": 0.8}],
    "credits": [{"start_ms": 3400000, "end_ms": None, "confidence": 0.7}],
}
FILM = {
    "tvdb_id": 169,
    "type": "movie",
    "credits": [  # a mid-credits scene between two: both kept, by start
        {"start_ms": 6408000, "end_ms": None, "confidence": 0.8},
        {"start_ms": 5801777, "end_ms": 6371111, "confidence": 0.9},
        {"start_ms": 5800000, "end_ms": 6300000, "confidence": 0.4},  # a rival take
    ],
}
SHOW = {"tmdb": "1396", "tvdb": "81189", "imdb": "tt0903747"}


class TheIntroDbTest(Base):
    def setUp(self):
        super().setUp()
        for queue in (theintrodb.NEXT_CALL, f"{theintrodb.NEXT_CALL}.held"):
            sys.modules["xbmcgui"].Window().clearProperty(queue)

    def lookup(self, ids=SHOW):
        return theintrodb.segments(ids, 3_481_234, 1, 1)

    def key(self, kind="tmdb", value="1396"):
        return f"theintrodb:episode:{kind}:{value}:1x1:3481"

    def test_best_segments_cached_half_a_year(self):
        self.net.answers = [json.dumps(TIDB).encode()]
        found = self.lookup()
        self.assertEqual(
            found,
            {
                "recap": [[0, 30000]],
                "intro": [[60500, 90500]],
                "credits": [[3400000, None]],
                "duration": 3480000,
            },
        )
        self.assertEqual(self.row(self.key(), ""), (found, 180 * DAY))
        self.assertEqual(
            self.net.requests[0].full_url,
            "https://api.theintrodb.org/v4/media?tmdb_id=1396&season=1&episode=1"
            "&details=true&duration_ms=3481234",
        )
        self.assertIsNone(self.net.requests[0].get_header("Authorization"))
        self.tick(179 * DAY)
        self.assertEqual(self.lookup(), found)
        self.assertEqual(len(self.net.requests), 1)

    def test_unknown_id_tries_the_next(self):
        # TheIntroDB's 404 bodies, as api.theintrodb.org answered on 13 Nov 2026
        unknown = http_error(404, body=b'{"code":"episode_not_found"}')
        self.net.answers = [unknown, json.dumps(TIDB).encode()]
        self.assertEqual(self.lookup()["intro"], [[60500, 90500]])
        self.assertEqual(self.row(self.key(), ""), ([], 3 * DAY - 1))  # queued 1 s
        self.assertIn("tvdb_id=81189", self.net.requests[1].full_url)
        self.assertEqual(self.lookup()["intro"], [[60500, 90500]])  # both cached
        self.assertEqual(len(self.net.requests), 2)

    def test_no_submissions_ends_the_lookup(self):
        none = b'{"error":"no submissions for this media","code":"no_submissions"}'
        self.net.answers = [http_error(404, body=none)]
        self.assertEqual(self.lookup(), {})
        self.assertEqual(self.row(self.key(), ""), ({}, 3 * DAY))
        self.assertEqual(len(self.net.requests), 1)
        self.net.answers = [http_error(404, body=b"<html>")]  # a proxy's page: no code
        with self.assertRaises(http.HttpError) as caught:
            http.get_json(theintrodb.API)
        self.assertEqual(caught.exception.code, "")

    def test_one_episode_cap_holds_only_that_episode(self):
        capped = b'{"code":"specific_media_usage_limit_exceeded"}'
        self.net.answers = [
            http_error(429, {"Retry-After": "3600"}, capped),
            json.dumps(TIDB).encode(),
        ]
        self.assertEqual(self.lookup(), {})
        self.assertEqual(self.row(self.key(), ""), (None, 3600))
        found = theintrodb.segments(SHOW, 3_481_234, 1, 2)  # the next episode: no wait
        self.assertEqual(found["intro"], [[60500, 90500]])
        self.assertEqual(len(self.net.requests), 2)
        self.cache.clear_all()
        self.net.answers = [http_error(429, {"Retry-After": "3600"})]
        self.lookup()  # the shared limit holds every lookup
        self.assertEqual(theintrodb.segments(SHOW, 3_481_234, 1, 2), {})
        self.assertEqual(len(self.net.requests), 3)

    def test_a_film_by_its_own_ids(self):
        self.net.answers = [json.dumps(FILM).encode()]
        found = theintrodb.segments({"tmdb": "299534"}, 10_860_000)
        self.assertEqual(found, {"credits": [[5801777, 6371111], [6408000, None]]})
        self.assertEqual(
            self.net.requests[0].full_url,
            "https://api.theintrodb.org/v4/media?tmdb_id=299534&details=true"
            "&duration_ms=10860000",
        )
        self.assertEqual(
            self.row("theintrodb:movie:tmdb:299534:10860", ""), (found, 180 * DAY)
        )

    def test_empty_answer_three_days_and_no_other_id(self):
        self.net.answers = [b'{"tvdb_id": 81189, "type": "tv"}']
        self.assertEqual(self.lookup(), {})
        self.assertEqual(self.row(self.key(), ""), ({}, 3 * DAY))
        self.assertEqual(len(self.net.requests), 1)

    def test_odd_types_are_no_answer(self):
        odd = dict(TIDB, intro=[{"start_ms": "61000", "end_ms": {"x": 1}}])
        self.net.answers = [json.dumps(odd).encode()]
        self.assertEqual(self.lookup(), {})
        self.assertEqual(self.row(self.key(), ""), (None, 300))

    def test_no_ids_or_offline(self):
        self.assertEqual(self.lookup({}), {})
        for failure in (URLError("offline"), http_error(429, {"Retry-After": "60"})):
            self.cache.clear_all()
            self.tick(2)
            self.net.answers = [failure]
            self.assertEqual(self.lookup(), {})  # the other ids would fail alike
            self.assertEqual(len(self.net.answers), 0)
        self.assertIsNone(self.cache.get(self.key()))  # the queue holds it, no row
        window = sys.modules["xbmcgui"].Window()
        self.assertEqual(float(window.getProperty(theintrodb.NEXT_CALL)), self.now + 60)

    def test_patterns_refresh_and_clear(self):
        self.net.answers = [json.dumps(TIDB).encode()]
        self.lookup()
        details = {"tvshowid": 3, "uniqueid": SHOW}
        patch(self, (library, "_details", lambda *args: details))
        patterns, keys = library.api_rows("episode", 9)
        self.assertEqual(
            patterns,
            [
                "tmdb:tvshow:1396:%",
                "tmdb:season_%:1396:%",
                "theintrodb:episode:tmdb:1396:%",
                "theintrodb:episode:tvdb:81189:%",
                "theintrodb:episode:imdb:tt0903747:%",
            ],
        )
        # the show's Wikidata details, none kept: their key, the first search's
        self.assertEqual(
            keys,
            ["wikidata:details:3:tvshow:1396:tt0903747", "wikidata:having:P4983=1396"],
        )
        self.assertEqual(self.cache.expire(*patterns), 1)
        details["uniqueid"] = {"tmdb": "299534", "imdb": "tt4154796"}
        self.assertEqual(
            library.api_rows("movie", 5),
            (
                [
                    "tmdb:movie:299534:%",
                    "theintrodb:movie:tmdb:299534:%",
                    "theintrodb:movie:imdb:tt4154796:%",
                ],
                [
                    "wikidata:details:3:movie:299534:tt4154796",
                    "wikidata:having:P4947=299534",
                ],
            ),
        )
        dialog = mock.Mock(**{"return_value.yesno.return_value": True})
        patch(
            self,
            (actions.xbmcgui, "Dialog", dialog),
            (actions.ADDON, "getLocalizedString", lambda id: "%s"),
        )
        actions.clear_api_cache(source="theintrodb")
        self.assertIsNone(self.cache.get(self.key()))


LRCLIB_GET = json.loads((FIXTURES / "lrclib_get_feel_good_inc.json").read_bytes())
LRCLIB_SEARCH = json.loads((FIXTURES / "lrclib_search_feel_good_inc.json").read_bytes())
# LRCLIB's 404 body, as lrclib.net answered on 16 Nov 2026
LRCLIB_404 = (
    b'{"message":"Failed to find specified track","name":"TrackNotFound",'
    b'"statusCode":404}'
)
SONG = ("Gorillaz", "Feel Good Inc.", "Demon Days", 223)


class LrclibTest(Base):
    def setUp(self):
        super().setUp()
        self.settings["lrclib"] = True
        self.exiting = False

    def aborted(self):
        """The service thread's Monitor.abortRequested."""
        return self.exiting

    def test_no_search_and_nothing_cached_once_kodi_exits(self):
        self.exiting = True
        # A Monitor made now, in the request's thread, would never hear the abort
        later = type("Monitor", (), {"abortRequested": lambda monitor: False})
        patch(self, (sys.modules["xbmc"], "Monitor", later))
        for ask in (lrclib.lyrics, lrclib.prefetch):
            self.net.answers = [http_error(404), json.dumps(LRCLIB_SEARCH).encode()]
            with self.assertRaises(lrclib.Aborted):
                ask(*SONG[:3], 218, self.aborted)
            self.assertIsNone(self.cache.get(self.key(218)))  # the restart asks
        self.assertEqual(len(self.net.requests), 2)  # each /get, no /search
        self.assertEqual(self.net.timeouts, [lrclib.TIMEOUT] * 2)

    def lookup(self, seconds=223):
        return lrclib.lyrics(*SONG[:3], seconds, self.aborted)

    def key(self, seconds=223):
        return f"lrclib:lyrics:Gorillaz|Feel Good Inc.|Demon Days|{seconds}"

    def test_synced_hit_cached_half_a_year(self):
        self.assertTrue(lrclib.enabled())
        self.net.answers = [json.dumps(LRCLIB_GET).encode()]
        found = self.lookup()
        self.assertEqual(
            found,
            {
                "synced": [
                    [1470, "Rain on tin"],
                    [7050, "La, la-di-da, la-di-da-di, rain on tin"],
                    [10060, "La, la-di-da, la-di-da-di, rain on tin"],
                    [13160, "La, la-di-da, la-di-da-di, rain on tin"],
                ],
                "plain": None,  # synced lines carry it
                "instrumental": False,
            },
        )
        self.assertEqual(self.row(self.key(), ""), (found, 180 * DAY))
        self.assertEqual(
            self.net.requests[0].full_url,
            "https://lrclib.net/api/get?track_name=Feel+Good+Inc.&artist_name=Gorillaz"
            "&album_name=Demon+Days&duration=223",
        )
        self.assertIsNone(self.net.requests[0].get_header("Authorization"))
        self.tick(179 * DAY)
        self.assertEqual(self.lookup(), found)
        self.assertEqual(len(self.net.requests), 1)

    def test_plain_instrumental_and_empty(self):
        plain = dict(LRCLIB_GET, syncedLyrics=None)
        instrumental = dict(plain, plainLyrics=None, instrumental=True)
        empty = dict(instrumental, instrumental=False)
        self.net.answers = [
            json.dumps(r).encode() for r in (plain, instrumental, empty)
        ]
        found = self.lookup(1)
        self.assertEqual(found["plain"], LRCLIB_GET["plainLyrics"])
        self.assertEqual((found["synced"], found["instrumental"]), (None, False))
        self.assertEqual(
            self.lookup(2), {"synced": None, "plain": None, "instrumental": True}
        )
        self.assertEqual(self.row(self.key(2), ""), (self.lookup(2), 180 * DAY))
        self.assertEqual(self.lookup(3), {})
        self.assertEqual(self.row(self.key(3), ""), ({}, 30 * DAY))

    def test_404_takes_the_nearest_search_hit(self):
        self.net.answers = [
            http_error(404, body=LRCLIB_404),
            json.dumps(LRCLIB_SEARCH).encode(),
        ]
        found = self.lookup(218)  # Demon Days (219) and iTunes Session (217) tie
        self.assertEqual(found["synced"][0], [2680, "Rain on tin"])  # the first of them
        self.assertEqual(
            self.net.requests[1].full_url,
            "https://lrclib.net/api/search?track_name=Feel+Good+Inc."
            "&artist_name=Gorillaz",
        )
        self.assertEqual(self.row(self.key(218), ""), (found, 180 * DAY))

    def test_synced_first_among_equally_near(self):
        hits = [dict(h) for h in LRCLIB_SEARCH]
        hits[2]["syncedLyrics"] = None  # Demon Days, 219: plain only
        self.net.answers = [http_error(404), json.dumps(hits).encode()]
        self.assertEqual(self.lookup(218)["synced"][0], [6130, "Rain on tin"])

    def test_no_near_hit_is_the_404(self):
        self.net.answers = [http_error(404), json.dumps(LRCLIB_SEARCH).encode()]
        self.assertIsNone(self.lookup(230))  # the nearest, 219, is 11 s off
        self.assertEqual(self.row(self.key(230), ""), (None, 7 * DAY))
        self.net.answers = [http_error(404), b"[]"]
        self.assertIsNone(self.lookup(100))
        self.assertEqual(len(self.net.requests), 4)

    def test_offline_and_odd_answers(self):
        self.net.answers = [URLError("offline"), http_error(404), b'{"x": 1}']
        self.assertIsNone(self.lookup())
        self.assertEqual(self.row(self.key(), ""), (None, 300))
        self.assertIsNone(self.lookup(1))  # a search answer of another shape
        self.assertEqual(self.row(self.key(1), ""), (None, 300))

    def test_prefetch_keeps_answers_only(self):
        self.assertIsNone(lrclib.saved(*SONG))
        self.net.answers = [URLError("offline"), http_error(404), b"[]"]
        self.assertIsNone(lrclib.prefetch(*SONG, self.aborted))
        self.assertIsNone(lrclib.prefetch(*SONG, self.aborted))  # nothing near: the 404
        self.assertIsNone(self.cache.get(self.key()))  # the start asks itself
        self.net.answers = [json.dumps(LRCLIB_GET).encode()]
        found = lrclib.prefetch(*SONG, self.aborted)
        self.assertEqual(found["synced"][0], [1470, "Rain on tin"])
        self.assertEqual(self.row(self.key(), ""), (found, 180 * DAY))
        self.assertEqual(lrclib.saved(*SONG), (found, True))
        self.assertEqual(self.lookup(), found)  # the start: no request
        self.assertEqual(len(self.net.requests), 4)
        empty = dict(LRCLIB_GET, syncedLyrics=None, plainLyrics=None)
        self.net.answers = [json.dumps(empty).encode()]
        self.assertEqual(lrclib.prefetch(*SONG[:3], 1, self.aborted), {})
        self.assertEqual(self.row(self.key(1), ""), ({}, 30 * DAY))

    def test_a_failed_prefetch_hides_nothing(self):
        self.net.answers = [URLError("offline"), json.dumps(LRCLIB_GET).encode()]
        lrclib.prefetch(*SONG, self.aborted)
        self.assertEqual(self.lookup()["synced"][0], [1470, "Rain on tin"])

    def test_refresh_cached_expires_the_song(self):
        self.net.answers = [json.dumps(LRCLIB_GET).encode()]
        found = self.lookup()
        details = dict(zip(("displayartist", "title", "album", "duration"), SONG))
        patch(self, (library, "_details", lambda *args: details))
        patterns, keys = library.api_rows("song", 7)
        self.assertEqual((patterns, keys), ([self.key()], []))  # no Wikidata details
        self.assertEqual(self.cache.expire(*patterns), 1)
        self.assertEqual(lrclib.saved(*SONG), (found, False))

    def test_clear(self):
        self.net.answers = [json.dumps(LRCLIB_GET).encode()]
        self.lookup()
        dialog = mock.Mock(**{"return_value.yesno.return_value": True})
        patch(
            self,
            (actions.xbmcgui, "Dialog", dialog),
            (actions.ADDON, "getLocalizedString", lambda id: "%s"),
        )
        actions.clear_api_cache(source="lrclib")
        self.assertIsNone(self.cache.get(self.key()))


class RandomRows(unittest.TestCase):
    """random_rows' second fetch keeps the pool's rules, so few titles come back."""

    def test_the_details_fetch_keeps_the_pools_rules(self):
        asked = []

        def fetch(filters, properties):
            asked.append(filters)
            return [{"songid": 7, "label": "Intro"}]

        rule = {"field": "playcount", "operator": "greaterthan", "value": "4"}
        rows = video_library.random_rows(fetch, [rule], ("songid", "title"), "s", 5)
        self.assertEqual([row["songid"] for row in rows], [7])
        self.assertEqual(asked, [[rule], [rule, video_library.title_filter(["Intro"])]])


class RandomGenreArtists(unittest.TestCase):
    """random_genre on artists: a song with no genre comes back as id 0 (M474)."""

    def test_genre_id_0_is_skipped(self):
        rows = [
            {"artistid": 1, "songgenres": [{"genreid": 3, "title": "Rock"}]},
            {"artistid": 2, "songgenres": [{"genreid": 0, "title": ""}]},
        ]
        genres = {"result": {"genres": [{"genreid": 3, "label": "Rock"}]}}
        picked, read = [], mock.Mock(return_value=rows)
        patch(
            self,
            *area_patches("library_rows", read),
            *area_patches("json_call", lambda *a, **k: genres),
            (handlers.PluginHandlers, "_random_music", lambda s, *a: picked.append(a)),
        )
        ApiCacheHandler().clear("library:genres:%")
        params = {"info": "random_genre", "type": "artist", "min_items": "1"}
        for _ in range(2):  # the second rail counts nothing again
            handlers.PluginHandlers(params).random_genre()
        self.assertEqual([pick[2] for pick in picked], ["Rock", "Rock"])
        read.assert_called_once()
        ApiCacheHandler().clear("library:genres:%")  # a scan's end (monitor.py)
        handlers.PluginHandlers(params).random_genre()
        self.assertEqual(read.call_count, 2)


class SearchSongs(unittest.TestCase):
    """search_songs: the search text as typed, or the songs added last with none."""

    def test_query_and_limit(self):
        read = mock.Mock(return_value=[])
        patch(
            self,
            *area_patches("library_rows", read),
            *area_patches("set_plugincontent", lambda **kwargs: None),
        )
        for params in ({"query": "Rh\\u00f4ne", "limit": "5"}, {"query": ""}):
            params = {"info": "search_songs"} | params
            self.assertIsNone(handlers.PluginHandlers(params).search_songs())
        typed, opened = [call.args for call in read.call_args_list]
        self.assertEqual({rule["value"] for rule in typed[1]["or"]}, {"Rhône"})
        self.assertEqual((typed[3], opened[1], opened[3]), (5, None, 30))


class FolderFilter(unittest.TestCase):
    """folders= keeps a profile's helper rows to some folders, or leaves them out."""

    def test_rule_reads_fragments_and_mode(self):
        self.assertEqual(video_library.folder_rules(" ; ", ""), [])
        self.assertEqual(
            video_library.folder_rules("/kids/; /kids movies/;", ""),
            [
                {
                    "field": "path",
                    "operator": "contains",
                    "value": ["/kids/", "/kids movies/"],
                }
            ],
        )
        self.assertEqual(
            video_library.folder_rules("/kids/", "hide")[0]["operator"],
            "doesnotcontain",
        )

    def test_rows_add_the_rule_to_their_queries(self):
        sent = []

        def rpc(request):
            request = json.loads(request)
            method = request["method"]
            sent.append((method, request["params"].get("filter")))
            kind = method.removeprefix("VideoLibrary.Get").lower()
            row = {f"{kind[:-1]}id": 1, "label": "A", "title": "A", "genre": ["Kids"]}
            row |= {"tvshowid": 1, "showtitle": "A", "season": 1, "episode": 1}
            return json.dumps({"result": {kind: [row]}})

        patch(
            self,
            (sys.modules["xbmc"], "executeJSONRPC", rpc),
            *area_patches("set_plugincontent", lambda **kwargs: None),
            (utilities.ADDON, "getLocalizedString", str),
        )
        rule = video_library.folder_rules("/kids/", "")[0]
        patch(
            self,
            *area_patches("build_items", lambda *a, **k: []),
            (video_library, "set_items", lambda *a, **k: []),
        )
        infos = ("in_progress", "next_up", "random_movies", "random_tvshows")
        for info in (*infos, "random_genre"):
            sent.clear()
            params = {"info": info, "folders": "/kids/", "randomise": "1"}
            params |= {"type": "movie", "min_items": "1"}
            getattr(handlers.PluginHandlers(params), info)()
            # A details fetch by title (a random row's, next_up's episodes) is the
            # pool's or shows' own slice, so it carries no rule of its own.
            titled = [
                query
                for _, query in sent
                if query
                and any(
                    "or" in r or r["field"] in ("title", "tvshow") for r in query["and"]
                )
            ]
            if info != "in_progress":
                self.assertTrue(titled, info)
            for method, query in sent:
                self.assertIsNotNone(query, f"{info} {method}")
                if query not in titled:
                    self.assertIn(rule, query["and"], f"{info} {method}")
        sent.clear()
        handlers.PluginHandlers({"info": "in_progress"}).in_progress()
        self.assertFalse(any(rule in query["and"] for _, query in sent))


class InProgressMerged(unittest.TestCase):
    """in_progress: movies then episodes; merged=true one list by last played (M840)."""

    def setUp(self):
        rows = {
            "movie": [
                {"label": "M1", "lastplayed": "2026-12-10 20:00:00"},
                {"label": "M2", "lastplayed": "2026-12-01 20:00:00"},
            ],
            "episode": [
                {"label": "E1", "lastplayed": "2026-12-12 20:00:00"},
                {"label": "E2", "lastplayed": "2026-12-05 20:00:00"},
            ],
        }
        patch(
            self,
            (video_library, "fetch_raw", lambda method, kind, *a, **k: rows[kind]),
            (
                video_library,
                "build_items",
                lambda raw, *a, **k: [(row["label"], None, False) for row in raw],
            ),
            *area_patches("enrich_with_tvshow", lambda *a, **k: None),
            *area_patches("set_plugincontent", lambda **kwargs: None),
            (utilities.ADDON, "getLocalizedString", str),
        )

    def labels(self, **params):
        """The labels in_progress lists for params."""
        items = handlers.PluginHandlers({"info": "in_progress", **params}).in_progress()
        return [path for path, _, _ in items]

    def test_default_lists_movies_then_episodes(self):
        self.assertEqual(self.labels(limit="3"), ["M1", "M2", "E1", "E2"])

    def test_merged_orders_by_last_played_and_cuts_to_limit(self):
        self.assertEqual(self.labels(merged="true", limit="3"), ["E1", "M1", "E2"])
        self.assertEqual(self.labels(merged="true"), ["E1", "M1", "E2", "M2"])
        self.assertEqual(self.labels(merged="true", type="movie"), ["M1", "M2"])


class RollSeedGenres(unittest.TestCase):
    """roll_seed genres=: the seed first, then each slot's name and options (N302)."""

    def setUp(self):
        from resources.lib.library import library as video_library

        rows = [{"genre": ["Drama", "Action & Adventure"]}] * 10 + [{"genre": ["War"]}]
        self.written = {}
        patch(
            self,
            (video_library, "fetch_raw", lambda *a, **k: rows),
            (actions.random, "randrange", lambda n: 42),
            (
                actions,
                "window_property",
                lambda name, value, window_id: self.written.update({name: value}),
            ),
        )

    @staticmethod
    def options(value):
        """The xsp and seed of an _options property, decoded as Kodi's CUrlOptions."""
        pairs = dict(option.split("=", 1) for option in value.split("&"))
        return json.loads(unquote(pairs["xsp"])), pairs["seed"]

    def test_slots_wrap_and_each_slot_writes_name_then_options(self):
        actions.roll_seed(prop="random_seed", genres="movie:3|tvshow:")
        written = self.written
        self.assertEqual(
            [*written][:3],
            ["random_seed", "random_genre_movie_0", "random_genre_movie_0_options"],
        )
        self.assertEqual(
            {written["random_genre_movie_0"], written["random_genre_movie_1"]},
            {"Drama", "Action & Adventure"},
        )
        self.assertEqual(
            written["random_genre_movie_2"], written["random_genre_movie_0"]
        )
        xsp, seed = self.options(written["random_genre_movie_1_options"])
        self.assertEqual(seed, "42")
        self.assertEqual(xsp["type"], "movies")
        self.assertEqual(
            xsp["rules"]["and"][0],
            {
                "field": "genre",
                "operator": "is",
                "value": [written["random_genre_movie_1"]],
            },
        )
        self.assertFalse(any("tvshow" in name for name in written))

    def test_folders_go_into_each_options_xsp(self):
        actions.roll_seed(
            prop="random_seed", genres="movie:1", folders="/kids/", folders_mode="hide"
        )
        xsp, _ = self.options(self.written["random_genre_movie_0_options"])
        self.assertEqual(
            xsp["rules"]["and"][1],
            {"field": "path", "operator": "doesnotcontain", "value": ["/kids/"]},
        )

    def test_folders_rule_is_kept_in_its_skin_string(self):
        strings = {"rule": ""}
        writes = []

        def write(key, value):
            writes.append(value)
            strings[key] = value

        patch(
            self,
            (actions, "skin_string", write),
            (actions, "infolabel", lambda label: strings[label[12:-1]]),
        )
        roll = partial(actions.roll_seed, prop="random_seed", folders_rule="rule")
        roll()
        self.assertEqual(writes, [])
        for _ in range(2):
            roll(folders="/kids & co/;/Séries, 4K/", folders_mode="hide")
        self.assertEqual(len(writes), 1)
        self.assertRegex(writes[0], r"^[\w%.~-]+$")
        self.assertEqual(
            json.loads(unquote(writes[0])),
            {
                "field": "path",
                "operator": "doesnotcontain",
                "value": ["/kids & co/", "/Séries, 4K/"],
            },
        )
        roll()
        self.assertEqual(writes[1:], [""])

    def test_bad_pair_is_skipped_after_the_seed(self):
        actions.roll_seed(prop="random_seed", genres="album:2|movie|tvshow:1|")
        self.assertEqual(self.written["random_seed"], "42")
        self.assertIn("random_genre_tvshow_0", self.written)
        self.assertFalse(any("album" in name for name in self.written))

    def test_no_genre_quotes_an_empty_name(self):
        actions.roll_seed(prop="random_seed", genres="movie:1", min_items="99")
        self.assertEqual(self.written["random_genre_movie_0"], "")
        xsp, _ = self.options(self.written["random_genre_movie_0_options"])
        self.assertEqual(xsp["rules"]["and"][0]["value"], [""])

    def test_plugin_picks_the_same_genre(self):
        actions.roll_seed(prop="random_seed", genres="movie:2")
        picked = []
        patch(
            self,
            (handlers.PluginHandlers, "_random_video", lambda s, **k: picked.append(k)),
        )
        for slot in "01":
            params = {"info": "random_genre", "type": "movie", "slot": slot}
            handlers.PluginHandlers(params | {"randomise": "42"}).random_genre()
        self.assertEqual(
            [k["category"] for k in picked],
            [
                self.written["random_genre_movie_0"],
                self.written["random_genre_movie_1"],
            ],
        )


if __name__ == "__main__":
    unittest.main()
