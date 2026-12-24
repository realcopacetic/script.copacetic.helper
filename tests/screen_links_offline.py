"""
Offline checks for the links between films, music and art (apis/wikidata.py's screen,
shared/wikidata_details.py's screen look-up, library/library.py's screen_rows): the
films and shows an artist or painter scored, is the subject of or appears in, asked
in one query and kept; an artist found by its MusicBrainz id first; library films and
shows matched by their TMDb and IMDb ids alone, never a title, each once under its
first role, music then about then cast, a role's newest first.

Wikidata's answers are hand-written in the query service's shape. Run from the helper
root: python tests/screen_links_offline.py
"""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from build_offline import HELPER, install_stubs

STAGE = Path(tempfile.mkdtemp())
install_stubs(HELPER, STAGE, STAGE, verbose=False)


class Monitor:
    """Kodi's Monitor: never exiting, and a wait returns at once."""

    def abortRequested(self):
        return False

    def waitForAbort(self, seconds=0):
        return False


vars(sys.modules["xbmc"]).update(Monitor=Monitor)
sys.modules["xbmcvfs"].mkdirs = lambda path: Path(path).mkdir(exist_ok=True) or 1
sys.path.insert(0, str(HELPER))

from resources.lib.apis import wikidata  # noqa: E402
from resources.lib.library import library  # noqa: E402
from resources.lib.shared import wikidata_details as wd  # noqa: E402
from resources.lib.shared.sqlite import ApiCacheHandler  # noqa: E402

ZIMMER, ZIMMER_ITEM = "e6de1f3b-6484-491c-88dd-6d619f142abc", "Q76364"
ENTITY = "http://www.wikidata.org/entity/"
ALIVE = lambda: True  # noqa: E731


def row(item, role, **ids):
    """A screen work as the query service gives it."""
    values = {"item": f"{ENTITY}{item}", "role": role} | ids
    return {name: {"value": value} for name, value in values.items()}


ROWS = [
    row("Q1", "music", movie="157336", imdb="tt0816692"),
    # The same film twice: scored and appeared in.
    row("Q1", "cast", movie="157336", imdb="tt0816692"),
    row("Q2", "about", imdb="tt7777777"),
    row("Q3", "music", tvshow="79788"),
]


class ScreenCase(unittest.TestCase):
    """The query service and the wiki's API answered by hand; requests in self.asked."""

    def setUp(self):
        self.asked, self.rows = [], ROWS
        ApiCacheHandler().clear("wikidata:%")
        for target, name, value in (
            (wikidata.http, "get_json", self.answer),
            (wd.ADDON, "getSettingBool", lambda key: key == "wikidata"),
            (wikidata, "API_NEXT", ""),
            (wikidata, "NEXT_CALL", ""),
        ):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def answer(self, url, params=None, headers=None, timeout=5, body=None):
        if url == wikidata.SPARQL:
            self.asked.append(params["query"])
            return {"results": {"bindings": self.rows}}
        self.assertEqual(url, wikidata.API)
        if params["action"] == "query":
            self.asked.append(params["srsearch"])
            hit = params["srsearch"].endswith(f"P434={ZIMMER}")
            return {"query": {"search": [{"title": ZIMMER_ITEM}] if hit else []}}
        self.asked.append(params["ids"])
        return {"entities": {ZIMMER_ITEM: {"id": ZIMMER_ITEM, "labels": {}}}}


class ScreenTest(ScreenCase):
    def test_one_query_names_the_item_and_its_three_roles(self):
        found = wikidata.screen(ZIMMER_ITEM)
        self.assertEqual(
            found,
            [
                ["about", "", "imdb", "tt7777777"],
                ["cast", "", "imdb", "tt0816692"],
                ["cast", "movie", "tmdb", "157336"],
                ["music", "", "imdb", "tt0816692"],
                ["music", "movie", "tmdb", "157336"],
                ["music", "tvshow", "tmdb", "79788"],
            ],
        )
        (query,) = self.asked
        self.assertIn(f"wd:{ZIMMER_ITEM}", query)
        for claim in ("P86", "P921", "P161"):
            self.assertIn(f"wdt:{claim}", query)
        self.assertEqual(wikidata.screen(ZIMMER_ITEM), found)  # kept
        self.assertEqual(len(self.asked), 1)

    def test_an_artist_by_its_musicbrainz_id(self):
        found = wd.details(("screen", ZIMMER), ALIVE)
        self.assertEqual(len(found["works"]), 6)
        self.assertEqual(self.asked[0], f"haswbstatement:P434={ZIMMER}")
        self.assertEqual(wd.linked(("screen", ZIMMER)), found)

    def test_an_artist_wikidata_lacks_or_with_no_work(self):
        self.assertEqual(wd.details(("screen", "no-such-mbid"), ALIVE), {})
        self.assertEqual(len(self.asked), 1)  # no query for an unknown artist
        self.rows = []
        self.assertEqual(wd.details(("screen", ZIMMER), ALIVE), {})


class RowsTest(unittest.TestCase):
    MOVIES = [
        {
            "movieid": 1,
            "year": 2014,
            "uniqueid": {"tmdb": "157336", "imdb": "tt0816692"},
        },
        {"movieid": 2, "year": 2021, "uniqueid": {"tmdb": "438631"}},
        # Same title as a linked film elsewhere means nothing: its ids differ.
        {"movieid": 3, "year": 1984, "uniqueid": {"tmdb": "841"}},
        {"movieid": 4, "year": 2018, "uniqueid": {"imdb": "tt7777777"}},
        # A film's TMDb id is not a show's.
        {"movieid": 5, "year": 2000, "uniqueid": {"tmdb": "79788"}},
    ]
    SHOWS = [{"tvshowid": 9, "year": 2019, "uniqueid": {"tmdb": "79788"}}]

    def rows(self, works):
        def fetch(method, type, *args, **kwargs):
            return self.MOVIES if type == "movie" else self.SHOWS

        with mock.patch.object(library, "fetch_raw", fetch):
            return library.screen_rows(works, "test")

    def test_by_ids_alone_each_once_under_its_first_role(self):
        works = [
            ["cast", "movie", "tmdb", "157336"],
            ["music", "", "imdb", "tt0816692"],
            ["music", "movie", "tmdb", "438631"],
            ["about", "", "imdb", "tt7777777"],
            ["music", "tvshow", "tmdb", "79788"],
        ]
        self.assertEqual(
            self.rows(works),
            [
                ("music", "movie", 2, 2021),
                ("music", "tvshow", 9, 2019),
                ("music", "movie", 1, 2014),
                ("about", "movie", 4, 2018),
            ],
        )

    def test_no_work_reads_no_library(self):
        with mock.patch.object(library, "fetch_raw", side_effect=AssertionError):
            self.assertEqual(library.screen_rows([], "test"), [])


if __name__ == "__main__":
    unittest.main()
