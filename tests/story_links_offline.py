"""
Offline checks for the story band's links (shared/story_links.py; the metadata serve's
story_paths=true; info=story_titles): the library's titles asked about in one query a
batch, by TMDb id, then IMDb; a place found by any place that holds it; an award by its
family; a chip with a path only when another title shares it, a second copy of the same
film not counted; subjects that lead somewhere first; new titles alone asked after a
change, one gone dropped, an unanswered batch asked again; a library out of reach
keeping what there is, as does a look that asks for more until it is answered; the
listing's titles matched by library id, and its content;
artists' awards by MusicBrainz id, shared among artists alone; the films and shows an
artist scored, is the subject of or acts in, by that id, after its music videos.

Wikidata's answers are hand-written in the query service's JSON shape, as its real
answer for Dune came on 27 Dec 2026. Run from the helper root:
python tests/story_links_offline.py
"""

import re
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from build_offline import HELPER, install_stubs

STAGE = Path(tempfile.mkdtemp())
install_stubs(HELPER, STAGE, STAGE, verbose=False)
Monitor = type("Monitor", (), {"waitForAbort": lambda self, seconds=0: False})
sys.modules["xbmc"].Monitor = Monitor
vars(sys.modules["xbmcplugin"]).update(
    SORT_METHOD_LABEL_IGNORE_THE=2,
    SORT_METHOD_LASTPLAYED=0,
    SORT_METHOD_TITLE_IGNORE_THE=10,
    SORT_METHOD_VIDEO_YEAR=18,
    SORT_METHOD_VIDEO_RATING=20,
    SORT_METHOD_DATEADDED=21,
)
sys.modules["xbmcvfs"].mkdirs = lambda path: Path(path).mkdir(exist_ok=True) or 1
sys.path.insert(0, str(HELPER))

from resources.lib.apis import cache, wikidata  # noqa: E402
from resources.lib.apis.http import HttpError  # noqa: E402
from resources.lib.plugin import handlers  # noqa: E402

from areas import patch_areas  # noqa: E402
from resources.lib.script import actions  # noqa: E402
from resources.lib.shared import story_links as links  # noqa: E402
from resources.lib.shared import wikidata_details  # noqa: E402
from resources.lib.shared.parser import parse_plugin_argv  # noqa: E402
from resources.lib.shared.sqlite import (  # noqa: E402
    ApiCacheHandler,
    StoryLinksHandler,
)

ALIVE = lambda: True  # a look's live test that never stops it
ARRAKIS, HUNGARY, BUDAPEST, UK = "Q1062530", "Q28", "Q1781", "Q145"
OSCAR = "Academy Award for Best Sound"
# Wikidata's story values by property and id
STORY = {
    ("P4947", "438631"): [
        ("set", ARRAKIS),
        ("filmed", BUDAPEST),
        ("filmed", HUNGARY),
        ("award", OSCAR),
        ("artist", "zimmer"),
    ],
    ("P4947", "841"): [("set", ARRAKIS), ("artist", "toto")],
    ("P4947", "1"): [("filmed", HUNGARY), ("award", "Academy Awards")],
    ("P4947", "2"): [("filmed", UK)],
    ("P4983", "10"): [("set", ARRAKIS), ("artist", "zimmer")],
    ("P345", "tt5"): [("filmed", UK)],
    ("P434", "beck"): [("award", "Grammy Award for Album of the Year")],
    ("P434", "adele"): [("award", "Grammy Awards")],
}
DUNE = ("movie", "438631", "tt1160419")
AWARD = ("award", "academy award")  # as the links keep it
FOUND = {  # Dune's kept details
    "places": ["Arrakis"],
    "about": ["prophecy", "family", "war", "exile"],
    "filmed_in": ["Budapest", "Jordan"],
    "awards": [OSCAR, "Hugo Award"],
    "links": {
        "set": {"Arrakis": ARRAKIS},
        "about": {"prophecy": "Q9", "family": "Q8", "war": "Q7", "exile": "Q6"},
        "filmed": {"Budapest": BUDAPEST, "Jordan": "Q810"},
        "universe": {},
    },
}


BECK = ("artist", "beck")
WON = {"awards": ["Grammy Award for Best Rock Album", "Brit Awards", OSCAR]}


def artist(dbid, name, mbid=""):
    return {"artistid": dbid, "artist": name, "musicbrainzartistid": [mbid]}


def film(dbid, title, tmdb="", imdb=""):
    ids = {name: v for name, v in (("tmdb", tmdb), ("imdb", imdb)) if v}
    return {"movieid": dbid, "title": title, "uniqueid": ids}


class LinksCase(unittest.TestCase):
    def setUp(self):
        self.asked, self.refuse = [], None
        self.library = {
            "movie": [
                film(1, "Dune", "438631", "tt1160419"),
                film(2, "Dune", "841"),
                film(3, "Evita", "1"),
                film(4, "Withnail & I", "2"),
                film(5, "The Third Man", "", "tt5"),
                film(6, "Home video"),
            ],
            "tvshow": [{"tvshowid": 1, "title": "Dune", "uniqueid": {"tmdb": "10"}}],
            "artist": [],
        }
        ApiCacheHandler().clear("wikidata:%")
        StoryLinksHandler().clear_all()
        for target, name, value in (
            (wikidata, "sparql", self.sparql),
            (wikidata, "NEXT_CALL", ""),
            (links, "fetch_raw", self.fetch),
        ):
            self.enterContext(mock.patch.object(target, name, value))

    def fetch(self, method, media, *args, **kwargs):
        self.assertEqual(method, links.METHODS[media])
        return self.library[media]

    def sparql(self, query):
        if self.refuse:
            raise self.refuse
        prop = re.search(r"\?item wdt:(P\d+) \?id", query)[1]
        ids = re.findall(r'"([^"]+)"', query.split("}")[0])
        self.asked.append((prop, ids))
        return [
            {
                "id": {"value": i},
                "kind": {"value": kind},
                "value": {
                    "value": (
                        value
                        if kind in ("award", "artist")
                        else wikidata.ENTITY + value
                    )
                },
            }
            for i in ids
            for kind, value in STORY.get((prop, i), [])
        ]

    def sync(self, live=ALIVE):
        """A look over the library; the changes it told of are counted in landed."""
        self.landed = mock.Mock()
        links.sync(live, self.landed)

    def shared(self, key=DUNE, found=FOUND):
        """Each kind's labels with a listing."""
        return {kind: [*named] for kind, named in links.paths(key, found).items()}


class SyncTest(LinksCase):
    def test_the_first_look(self):
        self.assertFalse(links.checked())
        self.sync()
        self.assertTrue(links.checked())
        self.assertEqual(
            self.asked,
            [
                ("P4947", ["438631", "841", "1", "2"]),
                ("P4983", ["10"]),
                ("P345", ["tt5"]),  # with no TMDb id
            ],
        )
        # the answers live in the links alone
        self.assertEqual(ApiCacheHandler().starting("wikidata:story:"), [])
        self.assertEqual(
            links.titles("set", ARRAKIS),
            {"movie": {1: "Dune", 2: "Dune"}, "tvshow": {1: "Dune"}},
        )
        # by the place that holds Budapest; by family, plural aside
        self.assertEqual(
            links.titles("filmed", HUNGARY)["movie"], {1: "Dune", 3: "Evita"}
        )
        self.assertEqual(
            links.titles("award", "academy award")["movie"], {1: "Dune", 3: "Evita"}
        )
        self.assertEqual(
            links.titles("filmed", UK)["movie"], {4: "Withnail & I", 5: "The Third Man"}
        )

    def test_a_change_asks_only_whats_new(self):
        self.sync()
        self.asked.clear()
        self.sync()
        self.landed.assert_not_called()
        self.library["movie"][2:4] = [film(7, "Arrival", "3")]  # two gone, one new
        ApiCacheHandler().drop(links.CHECKED)  # the service, on the library's change
        self.assertFalse(links.checked())
        self.sync()
        self.assertEqual(self.asked, [("P4947", ["3"])])
        self.assertEqual(links.titles("award", "academy award"), {"movie": {1: "Dune"}})
        # a month on, all are asked again
        self.asked.clear()
        with mock.patch.object(wikidata, "TTL_HIT", -1):
            self.sync()
        self.assertEqual(self.asked[0], ("P4947", ["438631", "841", "3"]))

    def test_unanswered_goes_on_next_time(self):
        with mock.patch.object(wikidata, "STORY_IDS", 2):
            self.sync(lambda: False)  # the setting is off
            self.refuse = HttpError(None)
            self.sync()
            self.assertTrue(links.checked())  # no new look for 5 minutes
            self.assertEqual(self.asked, [])
            self.refuse = None
            ApiCacheHandler().clear("wikidata:story:%")  # past the failure's 5 minutes
            alive = iter((True, False))
            self.sync(lambda: next(alive))  # one batch in
            self.assertEqual(self.asked, [("P4947", ["438631", "841"])])
            self.sync()
            self.assertTrue(links.checked())
            self.assertEqual(self.asked[1], ("P4947", ["1", "2"]))

    def test_a_failed_imdb_look_holds_up_no_others(self):
        def slow(query):
            if "P345" in query:
                raise HttpError(None)
            return self.sparql(query)

        with mock.patch.object(wikidata, "sparql", slow):
            self.sync()
        self.assertEqual(self.landed.call_count, 2)
        self.assertEqual(
            links.titles("set", ARRAKIS),
            {"movie": {1: "Dune", 2: "Dune"}, "tvshow": {1: "Dune"}},
        )
        # past the failure's 5 minutes, only what it held is asked again
        ApiCacheHandler().clear("wikidata:story:%")
        self.asked.clear()
        self.sync()
        self.assertEqual(self.asked, [("P345", ["tt5"])])

    def test_one_gone_while_refused_is_news_once(self):
        self.sync()
        self.library["movie"][2:4] = [film(7, "Arrival", "3")]
        ApiCacheHandler().drop(links.CHECKED)
        self.refuse = HttpError(None)
        self.sync()
        self.assertTrue(links.checked())
        self.landed.assert_called_once()
        self.sync()
        self.landed.assert_not_called()

    def test_cleared_meanwhile_starts_again(self):
        def clearing(query):
            if len(self.asked) == 1:
                ApiCacheHandler().clear_all()
                StoryLinksHandler().clear_all()
            return self.sparql(query)

        with (
            mock.patch.object(wikidata, "STORY_IDS", 2),
            mock.patch.object(wikidata, "sparql", clearing),
        ):
            self.sync()
            self.assertFalse(links.checked())
        self.sync()
        self.assertEqual(links.titles("set", ARRAKIS)["movie"], {1: "Dune", 2: "Dune"})

    def test_cleared_during_the_library_read_starts_again(self):
        self.sync()

        def clearing(method, media, *args, **kwargs):
            if media == "tvshow":
                ApiCacheHandler().clear_all()
                StoryLinksHandler().clear_all()
            return self.library[media]

        with mock.patch.object(links, "fetch_raw", clearing):
            self.sync()
        self.sync()
        self.assertEqual(links.titles("set", ARRAKIS)["movie"], {1: "Dune", 2: "Dune"})

    def test_a_change_meanwhile_stays_unchecked(self):
        def changing(query):
            ApiCacheHandler().drop(links.CHECKED)
            return self.sparql(query)

        with mock.patch.object(wikidata, "sparql", changing):
            self.sync()
        self.assertFalse(links.checked())

    def test_a_library_out_of_reach_keeps_the_links(self):
        self.sync()
        self.library = {"movie": [], "tvshow": [], "artist": []}
        self.sync()
        hold = ApiCacheHandler()._get_one("key = ?", (links.CHECKED,))["expires_at"]
        self.assertLess(hold, time.time() + 301)  # not a day
        self.assertEqual(
            self.shared(), {"set": ["Arrakis"], "award": ["Academy Award"]}
        )

    def test_a_look_that_asks_more_keeps_the_links_until_answered(self):
        self.library["artist"] = [
            artist(1, "Beck", "beck"),
            artist(2, "Adele", "adele"),
        ]
        self.sync()
        chips, won = self.shared(), self.shared(BECK, WON)
        self.assertTrue(chips and won)
        # as the release before asked them: no artists
        cache, table = ApiCacheHandler(), StoryLinksHandler()
        cache.drop(links.CHECKED)
        for media, uids in (
            ("movie", ("841", "1", "2", "tt5")),
            ("tvshow", ("10",)),
            ("artist", ("beck", "adele")),
        ):
            marks = ", ".join("?" * len(uids))
            kept = {uid: [] for uid in uids}
            for row in table._get_many(f"uid IN ({marks})", uids):
                kept[row["uid"]].append((row["kind"], row["value"]))
            table.put(media, kept, links.ASKED - 1)
        dune = STORY[("P4947", "438631")][:2] + [AWARD]
        table.put("movie", {"438631": dune}, links.ASKED - 1)
        self.library["movie"].pop(2)  # Evita went with the update
        self.refuse = HttpError(None)
        self.asked.clear()
        self.sync()
        self.assertEqual(self.shared(), {"set": chips["set"]})  # Evita's award went
        self.assertEqual(self.shared(BECK, WON), won)
        self.assertEqual(table.titles("filmed", HUNGARY), [])
        self.assertEqual(links.artists(["beck"]), {1: "Beck"})
        self.assertNotIn("movie", links.titles(links.ARTIST, "zimmer"))
        self.sync()
        self.landed.assert_not_called()  # gone is news once
        # answered: every title is asked again, once
        self.refuse = None
        cache.clear("wikidata:story:%")
        self.sync()
        self.assertEqual(self.asked[0], ("P4947", ["438631", "841", "2"]))
        self.assertEqual(links.titles(links.ARTIST, "zimmer")["movie"], {1: "Dune"})
        self.asked.clear()
        self.sync()
        self.assertEqual(self.asked, [])

    def test_cleared_answers_start_again(self):
        self.sync()
        dialog = mock.Mock(**{"return_value.yesno.return_value": True})
        with (
            mock.patch.object(actions.xbmcgui, "Dialog", dialog),
            mock.patch.object(actions.ADDON, "getLocalizedString", lambda id: "%s"),
        ):
            actions.clear_api_cache(source="wikidata")
        self.assertFalse(links.checked())
        self.assertEqual(links.titles("award", "academy award"), {})
        self.library["movie"].pop(2)
        self.asked.clear()
        self.sync()
        self.assertEqual(self.asked[0], ("P4947", ["438631", "841", "2"]))
        self.assertEqual(links.titles("award", "academy award")["movie"], {1: "Dune"})

    def test_links_from_before_the_titles_table_are_kept(self):
        self.sync()
        chips = self.shared()
        with StoryLinksHandler()._conn as conn:
            conn.execute(f"DELETE FROM {StoryLinksHandler.TITLES}")
        ApiCacheHandler().drop(links.CHECKED)
        self.refuse = HttpError(None)
        self.sync()
        self.assertEqual(self.shared(), chips)
        self.assertEqual(
            links.titles("set", ARRAKIS),
            {"movie": {1: "Dune", 2: "Dune"}, "tvshow": {1: "Dune"}},
        )
        # every title is asked again once Wikidata answers
        self.refuse = None
        ApiCacheHandler().clear("wikidata:story:%")
        self.asked.clear()
        self.sync()
        self.assertEqual(self.asked[0], ("P4947", ["438631", "841", "1", "2"]))

    def test_a_title_that_isnt_utf8_holds_up_no_others(self):
        self.library["movie"][0]["title"] = "D\udcfcne"  # as Omega sends it
        self.sync()
        self.assertTrue(links.checked())
        self.assertEqual(links.titles("set", ARRAKIS)["movie"], {1: "D?ne", 2: "Dune"})

    def test_a_title_added_to_the_library_again_isnt_asked_again(self):
        self.sync()
        self.asked.clear()
        self.library["movie"][0]["movieid"] = 20  # Refresh gives a new library id
        self.sync()
        self.assertEqual(self.asked, [])
        self.assertEqual(links.titles("set", ARRAKIS)["movie"], {20: "Dune", 2: "Dune"})


class PathsTest(LinksCase):
    def test_a_chip_leads_somewhere_else(self):
        self.assertEqual(self.shared(), {})  # no look yet
        self.sync()
        # Budapest is Dune's alone: Evita, in Hungary, isn't in Budapest
        self.assertEqual(
            self.shared(), {"set": ["Arrakis"], "award": ["Academy Award"]}
        )
        self.assertEqual(self.shared(("tvshow", "10", ""))["set"], ["Arrakis"])
        # details kept before the links, or none
        self.assertEqual(self.shared(found={}), {})

    def test_a_second_copy_isnt_another_title(self):
        self.library = {
            "movie": [film(1, "Dune", "438631"), film(9, "Dune 4K", "438631")],
            "tvshow": [],
            "artist": [],
        }
        self.sync()
        self.assertEqual(self.shared(), {})
        self.assertEqual(
            links.titles("set", ARRAKIS)["movie"], {1: "Dune", 9: "Dune 4K"}
        )

    def test_a_path_reads_back(self):
        self.sync()
        found = {"awards": ["R&B Award"], "links": {"set": {"Tom & Co, (a)": ARRAKIS}}}
        path = links.paths(DUNE, found)["set"]["Tom & Co, (a)"]
        self.assertNotRegex(path, r"[,() ]")  # safe in a skin's builtin
        base, query = path.split("?")
        self.assertEqual(base, f"plugin://{links.ADDON_ID}/")
        self.assertEqual(
            parse_plugin_argv(["", "", query]),
            {
                "info": "story_titles",
                "kind": "set",
                "value": ARRAKIS,
                "label": "Tom & Co, (a)",
            },
        )


class ArtistsTest(LinksCase):
    """Artists' awards, asked by MusicBrainz id."""

    def setUp(self):
        super().setUp()
        self.library["artist"] = [
            artist(1, "Beck", "beck"),
            artist(2, "Adele", "adele"),
            artist(3, "Untagged"),
            artist(4, "Nobody", "nobody"),
        ]

    def test_an_award_opens_other_artists_alone(self):
        with mock.patch.object(wikidata, "ARTIST_IDS", 2):
            self.sync()
        # in lots of their own, before IMDb's slow answers
        self.assertEqual(
            self.asked[-3:],
            [("P434", ["beck", "adele"]), ("P434", ["nobody"]), ("P345", ["tt5"])],
        )
        # an Oscar only films won leads nowhere
        self.assertEqual(self.shared(BECK, WON), {links.ARTIST_AWARD: ["Grammy Award"]})
        self.assertEqual(
            links.titles(links.ARTIST_AWARD, "grammy award")["artist"],
            {1: "Beck", 2: "Adele"},
        )

    def test_the_biography_band(self):
        self.sync()
        params = {"info": "metadata", "type": "artist", "id": "1", "story_bio": "true"}
        params |= {"story_width": "1000", "story_paths": "true"}

        def band(**changed):
            plugin = handlers.PluginHandlers(params | changed)
            with (
                patch_areas(infolabel=lambda path: ""),
                mock.patch.object(handlers.PluginHandlers, "_wikidata_key", BECK),
                mock.patch.object(
                    handlers.PluginHandlers, "_chip_width", lambda self, prefix: len
                ),
            ):
                return plugin._bio("artist", WON)

        found = band()
        self.assertEqual(found["wikidata_awards_1"], "Grammy Award")
        self.assertIn("kind=artist_award", found["wikidata_awards_1_path"])
        self.assertNotIn("wikidata_awards_2_path", found)
        self.assertEqual(found["wikidata_band_links"], "true")
        plain = band(story_paths="false")
        self.assertFalse([k for k in plain if "path" in k or "links" in k])

    def test_films_out_of_reach_alone_are_tried_again_soon(self):
        self.sync()
        self.library["movie"] = self.library["tvshow"] = []
        self.sync()
        hold = ApiCacheHandler()._get_one("key = ?", (links.CHECKED,))["expires_at"]
        self.assertLess(hold, time.time() + 301)

    def test_the_listing(self):
        self.sync()
        content = mock.Mock()
        params = {"info": "story_titles", "kind": links.ARTIST_AWARD}
        params |= {"value": "grammy award", "label": "Grammy Award"}
        # another artist of the same name isn't in it
        rows = [*self.library["artist"], artist(9, "Beck", "other")]
        with (
            patch_areas(set_plugincontent=content),
            mock.patch("resources.lib.library.music.library_rows") as asked,
            mock.patch(
                "resources.lib.library.music.library_item",
                lambda row, media: (media, row["artistid"]),
            ),
        ):
            asked.return_value = rows
            found = handlers.PluginHandlers(params).story_titles()
        self.assertEqual(found, [("artist", 1), ("artist", 2)])
        self.assertEqual(asked.call_args.args[1]["value"], ["Adele", "Beck"])
        self.assertEqual(
            content.call_args_list[0].kwargs,
            {"content": "artists", "category": "Grammy Award"},
        )


class ScreenTest(LinksCase):
    """An artist's films and shows (info=artist_credits with screen=true)."""

    def setUp(self):
        super().setUp()
        self.library["artist"] = [
            artist(1, "Hans Zimmer", "zimmer"),
            artist(2, "Toto", "toto"),
            artist(3, "Dune"),
        ]
        self.videos = []

    def credits(self, dbid, wanted=True, **params):
        """The listing's (type, id) rows, and the credits_kind they carry."""

        def fetch(method, media, filters, sort, parent):
            self.assertEqual(sort, {"method": "year", "order": "descending"})
            return self.library[media]

        def build(raw, media, tag):
            return [((media, row[f"{media}id"]), mock.Mock(), False) for row in raw]

        params = {"info": "artist_credits", "id": str(dbid), "screen": "true"} | params
        mbid = {1: "zimmer", 2: "toto", 3: ""}[dbid]
        with (
            patch_areas(fetch_raw=fetch, build_items=build),
            mock.patch.object(
                handlers.PluginHandlers,
                "_music_videos",
                lambda plugin: [(row, mock.Mock(), False) for row in self.videos],
            ),
            mock.patch(
                "resources.lib.library.music.artist_identity",
                lambda *args: ("Name", mbid),
            ),
            mock.patch.object(wikidata_details, "wanted", lambda: wanted),
        ):
            found = handlers.PluginHandlers(params).artist_credits() or []
        kinds = {
            call.args[1] for _, li, _ in found for call in li.setProperty.mock_calls
        }
        return [item for item, *_ in found], kinds

    def test_by_id_alone(self):
        self.assertEqual(self.credits(1), ([], set()))  # no look yet
        self.sync()
        self.assertEqual(self.credits(1), ([("movie", 1), ("tvshow", 1)], {"screen"}))
        # the other Dune, of the same title, is Toto's
        self.assertEqual(self.credits(2)[0], [("movie", 2)])
        # an untagged artist, though a film shares its name
        self.assertEqual(self.credits(3)[0], [])

    def test_each_kind_is_cut(self):
        self.enterContext(
            mock.patch.dict(STORY, {("P4947", "91"): [("artist", "zimmer")]})
        )
        self.library["movie"].append(film(9, "Older", "91"))
        self.sync()
        self.assertEqual(self.credits(1, limit="1")[0], [("movie", 1), ("tvshow", 1)])

    def test_music_videos_keep_their_places(self):
        self.sync()
        self.videos = [("musicvideo", 7)]
        found = [("musicvideo", 7), ("movie", 1), ("tvshow", 1)]
        self.assertEqual(self.credits(1), (found, {"mixed"}))
        self.assertEqual(self.credits(3), (found[:1], {"musicvideo"}))
        self.assertEqual(self.credits(1, wanted=False), (found[:1], {"musicvideo"}))
        self.assertEqual(self.credits(1, screen=""), (found[:1], set()))

    def test_library_artists_by_id(self):
        self.assertEqual(links.artists(["zimmer"]), {})
        self.sync()
        self.assertEqual(
            links.artists(["toto", "nobody", "zimmer"]), {2: "Toto", 1: "Hans Zimmer"}
        )


class StoryTest(LinksCase):
    """The metadata serve's band with story_paths."""

    def band(self, again=None, **params):
        params = {"info": "metadata", "type": "movie", "id": "1"} | params
        plugin = handlers.PluginHandlers(params, again=again)
        plugin.__dict__["_wikidata_key"] = DUNE
        labels = {"ListItem.Year": "2021", "ListItem.Set": ""}
        with (
            patch_areas(infolabel=lambda path: labels.get(path, "")),
            mock.patch.object(
                handlers.PluginHandlers, "_wikidata_key", DUNE, create=True
            ),
        ):
            return plugin._story(FOUND, "Dune", len, 1000, "")

    def test_paths_beside_their_chips(self):
        STORY[("P4947", "2")].append(("about", "Q6"))  # exile, shared
        self.addCleanup(STORY[("P4947", "2")].pop)
        STORY[("P4947", "438631")].append(("about", "Q6"))
        self.addCleanup(STORY[("P4947", "438631")].pop)
        self.sync()
        plain = self.band()
        self.assertFalse([key for key in plain if "path" in key or "links" in key])
        self.assertEqual(plain["wikidata_about_1"], "prophecy")
        band = self.band(story_paths="true")
        self.assertEqual(
            [key for key in band if key.endswith("_path")],
            [
                "wikidata_set_in_1_path",
                "wikidata_about_1_path",
                "wikidata_awards_1_path",
            ],
        )
        self.assertEqual(band["wikidata_band_links"], "true")
        # the one that leads somewhere first, the rest in Wikidata's order
        self.assertEqual(
            [band[f"wikidata_about_{n}"] for n in (1, 2, 3)],
            ["exile", "prophecy", "family"],
        )

    def test_a_place_that_is_a_subject_too_opens_the_place(self):
        self.sync()
        table, both = StoryLinksHandler(), [("set", ARRAKIS), ("about", "Q5")]
        subject = {"1": [("about", "Q5")]}
        table.put("movie", {"841": both} | subject, links.ASKED)
        found = FOUND | {
            "links": {"set": {"Arrakis": ARRAKIS}, "about": {"Arrakis": "Q5"}}
        }
        with mock.patch.dict(FOUND, found):
            band = self.band(story_paths="true")
        self.assertIn("kind=set", band["wikidata_set_in_1_path"])
        # shared as a subject alone, the place leads nowhere
        table.clear_all()
        table.match("movie", [("1", 3, "Evita")])
        table.put("movie", subject, links.ASKED)
        with mock.patch.dict(FOUND, found):
            self.assertNotIn("wikidata_set_in_1_path", self.band(story_paths="true"))
        # but a period there is a subject
        with mock.patch.dict(FOUND, found | {"places": [], "periods": ["Arrakis"]}):
            band = self.band(story_paths="true")
        self.assertIn("kind=about", band["wikidata_set_in_1_path"])

    def test_a_first_link_out_of_view_isnt_the_way_in(self):
        band = {"wikidata_set_in_1": "aaaa", "wikidata_set_in_2": "bbbb"}
        band |= {"wikidata_awards_1": "cccc", "wikidata_band_overflow": "true"}
        sizes = (5, 1), {"set_in": 12, "awards": 1}
        for key, width, seen in (
            ("wikidata_set_in_1", 4, True),
            ("wikidata_set_in_2", 8, False),  # 5 to 9
            ("wikidata_set_in_2", 9, True),
            ("wikidata_awards_1", 20, False),  # 17 to 21, past the caption
            ("wikidata_awards_1", 21, True),
        ):
            found = wikidata_details.first_in_view(band, {key}, len, width, *sizes)
            self.assertEqual(found, seen, (key, width))
        self.assertFalse(wikidata_details.first_in_view(band, set(), len, 99, *sizes))

    def test_a_page_is_served_as_its_links_land(self):
        served = []

        def again():
            band = self.band(asker, story_paths="true")
            served.append((len(self.asked), [k for k in band if k.endswith("_path")]))

        asker = mock.Mock(side_effect=again)
        with (
            mock.patch.object(wikidata, "STORY_IDS", 1),
            mock.patch.object(cache, "Thread"),  # the test runs the queue
        ):
            self.band(asker, story_paths="true")
            links.ASIDES._drain()
        place, award = "wikidata_set_in_1_path", "wikidata_awards_1_path"
        # The second Dune gives the place, Evita the award; the rest change nothing.
        self.assertEqual(served, [(2, [place]), (3, [place, award])])
        self.assertTrue(links.checked())

    def test_the_last_batch_serves_a_page_once(self):
        asker = mock.Mock()  # a serve queued, not run at once
        with mock.patch.object(cache, "Thread"):
            self.band(asker, story_paths="true")
            links.ASIDES._drain()
        asker.assert_called_once_with()

    def test_ahead_looks_only_when_due(self):
        with (
            mock.patch.object(cache, "Thread"),
            mock.patch.object(links, "wanted", return_value=False) as wanted,
        ):
            self.assertFalse(links.look_ahead())
            wanted.return_value = True
            self.assertTrue(links.look_ahead())
            links.ASIDES._drain()
            self.assertTrue(links.checked())
            self.assertFalse(links.look_ahead())

    def test_the_library_is_looked_at_aside(self):
        with mock.patch.object(links.ASIDES, "ask") as ask:
            self.band(story_paths="true")  # a plugin call
            ask.assert_not_called()
            self.band("again", story_paths="true")
            ask.assert_called_once_with("library", "again")
            self.sync()
            self.band("again", story_paths="true")
            self.assertEqual(ask.call_count, 1)  # up to date


class TitlesTest(LinksCase):
    """info=story_titles."""

    def listed(self, kind, value):
        """The listing's (type, id) rows, its content and its first sort method."""
        rows, asked = [], []

        def fetch(method, media, filters, sort, parent):
            asked.append(filters[0]["value"])
            names = {name.casefold() for name in filters[0]["value"]}
            return [r for r in self.library[media] if r["title"].casefold() in names]

        def build(raw, media, tag):
            rows.extend((media, row[f"{media}id"]) for row in raw)
            return raw

        content = mock.Mock()
        params = {"info": "story_titles", "kind": kind, "value": value, "label": "X"}
        with patch_areas(fetch_raw=fetch, build_items=build, set_plugincontent=content):
            found = handlers.PluginHandlers(params).story_titles()
        self.assertEqual(found is None, not rows)
        first, second, *_ = content.call_args_list
        self.assertEqual(second.kwargs, {"sort_method": 10})
        self.asked_titles = asked
        return rows, first.kwargs

    def test_listings(self):
        self.sync()
        films = {"content": "movies", "category": "X"}
        # a mix by what most of it is
        self.assertEqual(
            self.listed("set", ARRAKIS),
            ([("movie", 1), ("movie", 2), ("tvshow", 1)], films),
        )
        self.library["movie"].pop(0), self.library["movie"].pop(0)
        self.assertEqual(self.listed("set", ARRAKIS)[1]["content"], "tvshows")
        self.library["movie"][:0] = [film(1, "Dune", "438631"), film(2, "Dune", "841")]
        # another film of the same title isn't in it
        self.library["movie"].append(film(8, "Evita", "99"))
        self.assertEqual(
            self.listed("filmed", HUNGARY), ([("movie", 1), ("movie", 3)], films)
        )
        from resources.lib.plugin.areas import credits

        with mock.patch.object(credits, "TITLES_ASKED", 1):
            self.assertEqual(len(self.listed("filmed", HUNGARY)[0]), 2)
        self.assertEqual(self.asked_titles, [["Dune"], ["Evita"]])
        self.assertEqual(self.listed("set", "Q0")[0], [])


if __name__ == "__main__":
    unittest.main()
