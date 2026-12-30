"""
Offline checks for Wikidata details (apis/wikidata.py's having, items and labels;
shared/wikidata_details.py; the metadata serve's wikidata=true and
compilation_artists=true; the soundtracks listing's second pass): items found by
TMDb, IMDb and MusicBrainz ids, never by a query; labels in English, else
multilingual, else any language; Based on from written works only, cut to its line
(based_on_*); the Plot tab's story band (story_*): places, period, subjects,
universe, collection, filming locations, awards by family and TMDb's original
language chosen, deduplicated and fitted, a season's and an episode's its show's;
an artist's Biography line and band (story_bio: members or memberships by type,
awards, influences); a band chip's library artist or set (story_info: an influence
by its MusicBrainz id, else any artist by its exact name; a film's own set); an
album's or song's About band (story_bio: library values, an album's awards); the
heading's lines (heading_*); a collection's short name (set_suffix); Music by; a
show's creators where TMDb names none, a season's by its show's ids; an artist's
labels (+N), place and instruments, its years active (years_present) and albums
(album_count); an album's producers and awards; details and items kept by an older
helper asked again; Refresh cached data on a film and an artist (their details and
answers stale, another item's kept); a compilation's track artists from the
library; a served item's details kept, missing ones asked aside; a call with none of
those params given nothing of them; the soundtrack id link both ways and the
composer tie-break, and the title matching alone with the setting off or Wikidata
down.

Wikidata answers from tests/fixtures/wikidata_details.json (items as wbgetentities
gives them; see its note), the statement search worked out from their statements;
the library is hand-written in Omega's JSON-RPC shape. Run from the helper root:
python tests/wikidata_details_offline.py
"""

import copy
import json
import sys
import tempfile
import time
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


sys.modules["xbmc"].Monitor = Monitor
sys.modules["xbmcvfs"].mkdirs = lambda path: Path(path).mkdir(exist_ok=True) or 1
sys.path.insert(0, str(HELPER))

from resources.lib.apis import cache, wikidata  # noqa: E402
from resources.lib.apis.http import HttpError  # noqa: E402
from resources.lib.library import music  # noqa: E402
from resources.lib.plugin import handlers  # noqa: E402

from areas import area_patches, label_reads, patch_areas  # noqa: E402
from resources.lib.script import library  # noqa: E402
from resources.lib.shared import metadata  # noqa: E402
from resources.lib.shared import story_links  # noqa: E402
from resources.lib.shared import wikidata_details as wd  # noqa: E402
from resources.lib.shared.sqlite import ApiCacheHandler  # noqa: E402

FIXTURE = json.loads(
    (HELPER / "tests/fixtures/wikidata_details.json").read_text("utf-8")
)
ALIVE = lambda: True  # a look-up's live test that never stops it
ZIMMER = "e6de1f3b-6484-491c-88dd-6d619f142abc"  # Hans Zimmer's MusicBrainz id
DAFT_PUNK = "056e4f3e-d505-4dad-8ec1-d04f521cbb56"
DAFT_PUNK_ITEM = "Q185828"
# The Biography tab's properties: its line's and its band's columns'
BIO_KEYS = (
    "wikidata_members",
    "wikidata_member_of",
    "wikidata_awards_",
    "wikidata_influences_",
)
DUNE = ("movie", "438631", "")  # Dune (2021) by its TMDb id
DUNE_ITEM = "Q60834962"
SLOW_HORSES = ("tvshow", "95480", "tt5875444")


def item(qid, label, **claims):
    """An item as wbgetentities gives it: an English label, statements by property."""
    statements = {
        prop: [
            {
                "mainsnak": {
                    "snaktype": "value",
                    "property": prop,
                    "datavalue": (
                        {"value": {"id": value}, "type": "wikibase-entityid"}
                        if value[:1] == "Q"
                        else {"value": value, "type": "string"}
                    ),
                },
                "rank": "normal",
            }
            for value in values
        ]
        for prop, values in claims.items()
    }
    labels = {"en": {"language": "en", "value": label}} if label else {}
    return {"type": "item", "id": qid, "labels": labels, "claims": statements}


# A show with creators (P170), set in London
CREATED = {
    "Q920": item("Q920", "Show", P4983=["920"], P170=["Q921", "Q922"], P840=["Q84"]),
    "Q921": item("Q921", "Jane Doe"),
    "Q922": item("Q922", "John Roe"),
}
# An album with three awards, BIO of them shown
AWARDED = {
    "Q940": item("Q940", "Album", P436=["rg-940"], P166=["Q941", "Q942", "Q943"]),
    "Q941": item("Q941", "Grammy Award"),
    "Q942": item("Q942", "Mercury Prize"),
    "Q943": item("Q943", "Polaris Prize"),
}
# Oppenheimer's story, as the 26 Nov coverage fetch found it (wdstory)
OPPENHEIMER = {
    "Q108839994": item(
        "Q108839994",
        "Oppenheimer",
        P4947=["872585"],
        P144=["Q4744748"],
        P840=["Q35794", "Q27832090", "Q61"],
        P2408=["Q6927", "Q362", "Q36561"],
        P921=["Q132537", "Q207066", "Q8016240", "Q650051", "Q127050", "Q7098557"],
    ),
    "Q4744748": item(
        "Q4744748",
        "American Prometheus",
        P31=["Q47461344"],  # written work
        P136=["Q36279"],  # biography
        P50=["Q6347357", "Q45811"],
    ),
    "Q6347357": item("Q6347357", "Kai Bird"),
    "Q45811": item("Q45811", "Martin J. Sherwin"),
    # the story's values: by label alone
    **{
        qid: item(qid, label)
        for qid, label in (
            ("Q35794", "University of Cambridge"),
            ("Q27832090", "Project Y"),
            ("Q61", "Washington, D.C."),
            ("Q6927", "20th century"),
            ("Q362", "World War II"),
            ("Q36561", "1940s"),
            ("Q132537", "J. Robert Oppenheimer"),
            ("Q207066", "McCarthyism"),
            ("Q8016240", "trial"),
            ("Q650051", "nuclear bomb"),
            ("Q127050", "Manhattan Project"),
            ("Q7098557", "Oppenheimer security hearing"),
        )
    },
}
# A Knight of the Seven Kingdoms: a universe (P1434) alone
KNIGHT = {
    "Q120277524": item(
        "Q120277524",
        "A Knight of the Seven Kingdoms",
        P4983=["224372"],
        P1434=["Q2461698"],
    ),
    "Q2461698": item("Q2461698", "World of Ice and Fire", P31=["Q559618"]),
}
# Despicable Me 4's universe (its item is the fixture's)
MINIONS = {"Q131324716": item("Q131324716", "Despicable Me universe")}
DESPICABLE_ME = "Q113373276"


class TenWide:
    """A font whose every character is 10 wide, measured as KodiMetric."""

    @staticmethod
    def getlength(text):
        return 10 * len(text)


class Capitals:
    """A font whose capitals are 20 wide, other characters 10."""

    @staticmethod
    def getlength(text):
        return sum(20 if ch.isupper() else 10 for ch in text)


class WikidataCase(unittest.TestCase):
    """Wikidata answers from the fixture; each request is in self.asked."""

    def setUp(self):
        self.asked, self.refuse, self.setting = [], None, True
        self.entities = copy.deepcopy(FIXTURE["entities"])
        ApiCacheHandler().clear("wikidata:%")
        for target, name, value in (
            (wikidata.http, "get_json", self.answer),
            (
                wd.ADDON,
                "getSettingBool",
                lambda key: key == "wikidata" and self.setting,
            ),
            (wikidata, "API_NEXT", ""),  # no queue: a test asks faster than 1 a second
        ):
            self.enterContext(mock.patch.object(target, name, value))

    def answer(self, url, params=None, headers=None, timeout=5, body=None):
        self.assertEqual(url, wikidata.API)  # by the wiki's API: never a query
        self.assertEqual(timeout, wikidata.API_TIMEOUT)
        if self.refuse:
            raise self.refuse
        if params["action"] == "query":
            statement = params["srsearch"].removeprefix("haswbstatement:")
            self.asked.append(f"having {statement}")
            prop, value = statement.split("=")
            found = [
                qid
                for qid, entity in self.entities.items()
                if value in map(self.value, entity["claims"].get(prop, []))
            ]
            hits = [{"ns": 0, "title": qid, "pageid": 1} for qid in found]
            return {"batchcomplete": "", "query": {"search": hits}}
        self.assertEqual(params["action"], "wbgetentities")
        self.asked.append(f"{params['props']} {params['ids']}")
        entities = {}
        for qid in params["ids"].split("|"):
            entity = self.entities.get(qid, {"id": qid, "missing": ""})
            if params["props"] == "labels":
                entity = {
                    key: value for key, value in entity.items() if key != "claims"
                }
            if "labels" in entity and "languages" in params:
                languages = params["languages"].split("|")
                names = entity["labels"].items()
                labels = {code: name for code, name in names if code in languages}
                entity = entity | {"labels": labels}
            entities[qid] = entity
        return {"entities": entities, "success": 1}

    @staticmethod
    def value(statement):
        """A statement's value as the search matches it: a Q-id or a string."""
        value = statement["mainsnak"]["datavalue"]["value"]
        return value["id"] if isinstance(value, dict) else value


class DetailsTest(WikidataCase):
    def test_a_show_by_tmdb_id(self):
        found = wd.details(SLOW_HORSES, ALIVE)
        self.assertEqual(
            found["source"],
            {"title": "Slow Horses", "type": "novel", "authors": ["Mick Herron"]},
        )
        self.assertEqual(
            wd.properties("tvshow", found),
            {"wikidata_based_on": "Slow Horses, novel by Mick Herron"},
        )
        self.assertEqual(found["places"], ["London"])
        # five requests, none a query; the place's classes with the source's
        self.assertEqual(
            self.asked,
            [
                "having P4983=95480",
                "labels|claims Q104880809",
                "having P9899=Q104880809",
                "labels|claims Q108063656",
                "labels Q24929761|Q84",
            ],
        )
        self.asked.clear()
        self.assertEqual(wd.details(SLOW_HORSES, ALIVE), found)  # kept
        self.assertEqual(self.asked, [])

    def test_a_shows_creators(self):
        self.entities |= CREATED
        found = wd.details(("tvshow", "920", ""), ALIVE)
        self.assertEqual(found["created_by"], ["Jane Doe", "John Roe"])
        self.assertEqual(self.asked[-1], "labels Q921|Q922|Q84")  # with the place's
        self.assertEqual(
            wd.properties("tvshow", found),
            {"wikidata_created_by": "Jane Doe / John Roe"},
        )
        self.assertNotIn("wikidata_created_by", wd.properties("movie", found))
        del found["created_by"]  # details kept before creators were looked up
        self.assertEqual(wd.properties("tvshow", found), {})

    def test_a_film(self):
        found = wd.details(DUNE, ALIVE)
        self.assertEqual(found["music_by"], ["Hans Zimmer"])
        self.assertEqual(found["composers"], [ZIMMER])
        self.assertEqual(found["places"], ["Arrakis"])  # P840
        self.assertEqual(found["soundtracks"], ["6790ad81-5b9c-4362-87c0-6c8e8d3d4100"])
        # the work alone, whatever the film's title
        self.assertEqual(
            wd.properties("movie", found),
            {
                "wikidata_music_by": "Hans Zimmer",
                "wikidata_based_on": "Dune, novel by Frank Herbert",
            },
        )
        # films only: the TV details grid has no Music by cell
        self.assertNotIn("wikidata_music_by", wd.properties("tvshow", found))

    def test_imdb_when_tmdb_finds_none(self):
        found = wd.details(("movie", "999999", "tt1160419"), ALIVE)
        self.assertEqual(found["music_by"], ["Hans Zimmer"])
        self.assertEqual(
            self.asked[:2], ["having P4947=999999", "having P345=tt1160419"]
        )

    def test_no_item(self):
        self.assertEqual(wd.details(("movie", "999999", ""), ALIVE), {})
        self.assertEqual(wd.kept(("movie", "999999", "")), ({}, True))  # kept empty
        self.assertEqual(wd.properties("movie", {}), {})

    def test_written_works_only(self):
        # Backrooms: a web series, then a short story (a literary work in form)
        found = wd.details(("movie", "1083381", ""), ALIVE)
        self.assertEqual(
            wd.properties("movie", found)["wikidata_based_on"],
            "The Backrooms, short story",  # no author
        )
        # a manga's authors by " and "
        found = wd.details(("movie", "670", ""), ALIVE)
        self.assertEqual(
            wd.properties("movie", found)["wikidata_based_on"],
            "Old Boy, manga by Garon Tsuchiya and Nobuaki Minegishi",
        )
        # a game, a character and a film are no source
        self.entities |= {
            "Q900": item("Q900", "Game Movie", P4947=["900"], P144=["Q901", "Q902"]),
            "Q901": item("Q901", "The Game", P31=["Q7889"]),  # video game
            "Q902": item("Q902", "The Hero", P31=["Q1114461"]),  # comics character
        }
        found = wd.details(("movie", "900", ""), ALIVE)
        self.assertIsNone(found["source"])
        self.assertEqual(wd.properties("movie", found), {})
        # a novel series is a written work
        self.entities |= {
            "Q904": item("Q904", "Series Movie", P4947=["904"], P144=["Q905"]),
            "Q905": item("Q905", "The Saga", P31=["Q1667921"]),
        }
        found = wd.details(("movie", "904", ""), ALIVE)
        self.assertEqual(
            wd.properties("movie", found)["wikidata_based_on"],
            "The Saga, novel series",
        )
        # a written work whose genre (P136) is biography
        self.entities |= OPPENHEIMER
        found = wd.details(("movie", "872585", ""), ALIVE)
        self.assertEqual(
            wd.properties("movie", found)["wikidata_based_on"],
            "American Prometheus, biography by Kai Bird and Martin J. Sherwin",
        )

    def test_the_type_word(self):
        self.assertEqual(
            wd._kind({"P31": ["Q7725634"], "P7937": ["Q149537"]}), "novella"
        )
        self.assertEqual(wd._kind({"P31": ["Q14406742"]}), "comic")
        self.assertEqual(wd._kind({"P31": ["Q1667921"]}), "novel series")
        self.assertEqual(wd._kind({"P31": ["Q277759"]}), "book series")
        self.assertEqual(wd._kind({"P31": ["Q7725634"], "P7937": ["Q1"]}), "book")
        # a form outranks a genre, a genre the type
        biography = {"P31": ["Q47461344"], "P136": ["Q36279"]}
        self.assertEqual(wd._kind(biography), "biography")
        self.assertEqual(wd._kind(biography | {"P7937": ["Q8261"]}), "novel")
        source = {"title": "Room", "type": "novel", "authors": []}
        self.assertEqual(wd.based_on(source), "Room, novel")

    def test_label_languages(self):
        # Despicable Me 4 and Pharrell Williams have no English label: multilingual
        found = wd.details(("movie", "519182", ""), ALIVE)
        self.assertEqual(found["music_by"], ["Heitor Pereira", "Pharrell Williams"])
        # Paris has only a French one here: any language
        found = wd.details(("artist", DAFT_PUNK), ALIVE)
        self.assertEqual(found["place"], "Paris")
        self.assertEqual(wikidata._shape({})["label"], "")

    def test_items_kept_one_by_one(self):
        wd.details(DUNE, ALIVE)
        self.asked.clear()
        # Inception's composer was kept with Dune: only its own items are asked
        found = wd.details(("movie", "999999", "tt1160419"), ALIVE)
        self.assertEqual(found["music_by"], ["Hans Zimmer"])
        zimmer = next(q for q, e in self.entities.items() if ZIMMER in str(e))
        self.assertFalse(any(zimmer in asked for asked in self.asked))
        # past BATCH, a request a batch; a missing item is an empty one
        qids = [f"Q{n}" for n in range(1, 2 * wikidata.BATCH + 2)]
        self.asked.clear()
        found = wikidata.items(qids)
        self.assertEqual(len(found), len(qids))
        self.assertEqual(found["Q1"], {"label": "", "claims": {}})
        self.assertEqual(len(self.asked), 3)
        self.asked.clear()
        self.assertEqual(wikidata.items(qids), found)  # kept
        self.assertEqual(self.asked, [])

    def test_an_album_linked_both_ways_once(self):
        found = wd.details(("movie", "519182", ""), ALIVE)
        self.assertEqual(found["soundtracks"], ["9128b04b-fd95-479c-963e-99dcdbf00849"])

    def test_artist_labels_and_place(self):
        found = wd.details(("artist", DAFT_PUNK), ALIVE)
        self.assertEqual(
            wd.properties("artist", found),
            {
                "wikidata_labels": "Soma Quality Recordings, Virgin Records +2",
                "wikidata_place": "Paris",  # formed (P740)
            },
        )
        self.assertEqual(self.asked[-1], "labels Q847971|Q203059|Q90")  # two named
        self.entities |= {
            "Q910": item("Q910", "Duo", P434=["m-910"], P740=["Q84"], P19=["Q90"]),
            "Q911": item(
                "Q911", "Singer", P434=["m-911"], P19=["Q90"], P264=["Q54860"]
            ),
        }
        duo = wd.details(("artist", "m-910"), ALIVE)
        self.assertEqual((duo["place"], duo["labels"], duo["more"]), ("London", [], 0))
        self.assertEqual(wd.properties("artist", duo), {"wikidata_place": "London"})
        singer = wd.details(("artist", "m-911"), ALIVE)  # born (P19)
        self.assertEqual(
            wd.properties("artist", singer),
            {"wikidata_labels": "Daft Life", "wikidata_place": "Paris"},
        )
        # an unlabelled one of the first two counts in +N
        self.entities |= {
            "Q912": item("Q912", "Trio", P434=["m-912"], P264=["Q913", "Q54860"]),
            "Q913": item("Q913", ""),
        }
        trio = wd.details(("artist", "m-912"), ALIVE)
        self.assertEqual(
            wd.properties("artist", trio), {"wikidata_labels": "Daft Life +1"}
        )
        # neither of the first two labelled: no bare "+N"
        self.entities |= {
            "Q914": item("Q914", "Quartet", P434=["m-914"], P264=["Q913", "Q915"]),
            "Q915": item("Q915", ""),
        }
        quartet = wd.details(("artist", "m-914"), ALIVE)
        self.assertEqual((quartet["labels"], quartet["more"]), ([], 2))
        self.assertEqual(wd.properties("artist", quartet), {})

    def test_the_story_look_up(self):
        # no request of its own: the first two places, the periods, six subjects and
        # the universe by their labels alone, in the authors' labels request
        self.entities |= OPPENHEIMER
        found = wd.details(("movie", "872585", ""), ALIVE)
        story = "Q35794|Q27832090|Q6927|Q362|Q36561"
        subjects = "Q132537|Q207066|Q8016240|Q650051|Q127050|Q7098557"
        self.assertEqual(self.asked[-2], "labels|claims Q4744748")  # the source alone
        self.assertEqual(self.asked[-1], f"labels Q6347357|Q45811|{story}|{subjects}")
        self.assertEqual(found["places"], ["University of Cambridge", "Project Y"])
        self.assertEqual(found["periods"], ["20th century", "World War II", "1940s"])
        self.assertEqual(len(found["about"]), 6)
        self.assertEqual(found["universe"], "")
        self.entities |= KNIGHT
        found = wd.details(("tvshow", "224372", ""), ALIVE)
        self.assertEqual(self.asked[-1], "labels Q2461698")
        self.assertEqual(found["universe"], "World of Ice and Fire")
        self.assertEqual((found["places"], found["periods"]), ([], []))
        # a franchise (P8345) only without a universe
        self.entities |= {
            "Q930": item("Q930", "Westworld", P4983=["930"], P8345=["Q931"]),
            "Q931": item("Q931", "Westworld"),
            "Q932": item("Q932", "Both", P4983=["932"], P1434=["Q2461698"]),
        }
        self.entities["Q932"]["claims"] |= item("Q", "", P8345=["Q931"])["claims"]
        self.assertEqual(
            wd.details(("tvshow", "930", ""), ALIVE)["universe"], "Westworld"
        )
        found = wd.details(("tvshow", "932", ""), ALIVE)
        self.assertEqual(found["universe"], "World of Ice and Fire")

    def test_filming_locations(self):
        # P915, PLACES of them, by label in the story's request (N260)
        self.entities |= {
            "Q933": item("Q933", "Filmed", P4947=["933"], P915=["Q84", "Q90", "Q64"]),
        }
        found = wd.details(("movie", "933", ""), ALIVE)
        self.assertEqual(found["filmed_in"], ["London", "Paris"])
        self.assertEqual(self.asked[-1], "labels Q84|Q90")

    def test_artist_instruments(self):
        # Wikidata's labels are lower case: capitalised; NAMES named, the rest counted
        self.entities |= {
            "Q916": item(
                "Q916", "Singer", P434=["m-916"], P1303=["Q6607", "Q17172850", "Q5994"]
            ),
            "Q6607": item("Q6607", "guitar"),
            "Q17172850": item("Q17172850", "voice"),
            "Q5994": item("Q5994", "piano"),
        }
        singer = wd.details(("artist", "m-916"), ALIVE)
        self.assertEqual(self.asked[-1], "labels Q6607|Q17172850")
        self.assertEqual(
            wd.properties("artist", singer),
            {"wikidata_instruments": "Guitar, Voice +1"},
        )
        self.assertEqual(  # no count asked
            wd.properties("artist", singer, counts=False),
            {"wikidata_instruments": "Guitar, Voice"},
        )
        del singer["instruments"]  # details kept before instruments were looked up
        self.assertEqual(wd.properties("artist", singer), {})

    def test_album_producer_and_films(self):
        found = wd.details(("album", "baf438d5-47ce-399c-9389-40a5d5f14632"), ALIVE)
        self.assertEqual(wd.properties("album", found), {"wikidata_producer": "Toto"})
        # Dune (1984)'s P406 names it: its TMDb and IMDb ids
        self.assertCountEqual(
            found["films"], [["movie", "tmdb", "841"], ["", "imdb", "tt0087182"]]
        )
        found = wd.details(("album", "80aa8257-7bc5-39c0-87e1-95941e4c746c"), ALIVE)
        self.assertIn(["movie", "tmdb", "1443"], found["films"])  # its own P9899
        self.assertEqual(found["awards"], [])  # none: no labels asked
        self.assertFalse(any(ask.startswith("labels ") for ask in self.asked))

    def test_album_awards(self):
        self.entities |= AWARDED
        found = wd.details(("album", "rg-940"), ALIVE)
        self.assertEqual(
            found["awards"], ["Grammy Award", "Mercury Prize", "Polaris Prize"]
        )
        self.assertEqual(self.asked[-1], "labels Q941|Q942|Q943")

    def test_kept_before_the_new_values(self):
        # details kept by an older helper (no P915, two awards) are read as stale,
        # fresh or not: shown and linked meanwhile, and asked again (N260 reviews)
        cache = ApiCacheHandler()
        cache.put("wikidata:details:movie:438631:", {"music_by": ["Old"]}, 3600)
        self.assertEqual(wd.kept(DUNE), ({"music_by": ["Old"]}, False))
        self.assertEqual(wd.linked(DUNE), {"music_by": ["Old"]})
        # its item, kept without P915, isn't read: asked again with the details
        stale = {"label": "Dune", "claims": {}}
        cache.put(f"wikidata:items:{DUNE_ITEM}", stale, 3600)
        self.assertEqual(wd.details(DUNE, ALIVE)["music_by"], ["Hans Zimmer"])
        self.assertIn(f"labels|claims {DUNE_ITEM}", self.asked)
        found, fresh = wd.kept(DUNE)  # the new ones win
        self.assertEqual((found["music_by"], fresh), (["Hans Zimmer"], True))
        # and the old row goes (M494): a new empty one, once pruned, never brings
        # back an item's old details
        self.assertIsNone(cache.get("wikidata:details:movie:438631:"))
        cache.put("wikidata:details:movie:999:", {"music_by": ["Old"]}, 3600)
        self.assertEqual(wd.details(("movie", "999", ""), ALIVE), {})
        cache.drop(f"wikidata:{wd.DETAILS}:movie:999:")  # as prune would
        self.assertEqual(wd.kept(("movie", "999", "")), (None, False))

    def test_film_awards(self):
        # a film's or show's (N260), in the story's labels request
        self.entities |= AWARDED | {
            "Q934": item("Q934", "Awarded", P4947=["934"], P166=["Q941", "Q942"]),
        }
        found = wd.details(("movie", "934", ""), ALIVE)
        self.assertEqual(found["awards"], ["Grammy Award", "Mercury Prize"])
        self.assertEqual(self.asked[-1], "labels Q941|Q942")

    def test_award_families(self):
        # a category's family, by its name before " for " (I574: names, no counts)
        self.assertEqual(
            wd.award_families(
                [
                    "Academy Award for Best Picture",
                    "Primetime Emmy Award for Outstanding Drama Series",
                    "academy award for Best Director",  # a family's case aside
                    "Pulitzer Prize for Fiction",
                    "Peabody Awards",  # a family itself
                    "Saturn Awards for Best Film",
                    "Medal for Merit",  # no award or prize before " for "
                    "Grammy Award for Best Album for Children",  # the first " for "
                ]
            ),
            [
                "Academy Award",
                "Primetime Emmy Award",
                "Pulitzer Prize",
                "Peabody Awards",
                "Saturn Awards",
                "Medal for Merit",
                "Grammy Award",
            ],
        )
        self.assertEqual(wd.award_families([]), [])
        # a plural family item and its categories are one family, the first name
        # kept (review)
        self.assertEqual(
            wd.award_families(
                ["Academy Awards", "Academy Award for Best Picture", "Golden Globes"]
            ),
            ["Academy Awards", "Golden Globes"],
        )

    def test_awards_past_one_familys_categories(self):
        # more labelled than shown, so a second family behind six of one is reached
        grammys = [f"Q95{n}" for n in range(7)]
        self.entities |= {
            "Q935": item("Q935", "Album", P436=["rg-935"], P166=[*grammys, "Q942"]),
            **{q: item(q, f"Grammy Award for Category {q}") for q in grammys},
            **AWARDED,
        }
        found = wd.details(("album", "rg-935"), ALIVE)
        self.assertEqual(
            wd.award_families(found["awards"]), ["Grammy Award", "Mercury Prize"]
        )

    def test_awards_fill_one_labels_request(self):
        # each award once, as many as the request has room for: never a second one
        won = [f"Q96{n:02}" for n in range(60)]
        self.entities |= {
            "Q937": item(
                "Q937", "Show", P4983=["937"], P840=["Q84"], P166=won[:1] * 30 + won
            ),
            "Q938": item("Q938", "Album", P436=["rg-938"], P166=won),
            "Q939": item("Q939", "Band", P434=["m-939"], P740=["Q84"], P166=won),
            **{q: item(q, f"Award {q}") for q in won},
            won[40]: item(won[40], "Golden Globe Award for Best Drama Series"),
        }
        for key, others in (
            (("tvshow", "937", ""), ["Q84"]),
            (("album", "rg-938"), []),
            (("artist", "m-939"), ["Q84"]),
        ):
            # forgotten, so each look-up asks for every label
            ApiCacheHandler().clear("wikidata:labels:%")
            self.asked.clear()
            found = wd.details(key, ALIVE)
            labels = [ask for ask in self.asked if ask.startswith("labels ")]
            room = won[: 50 - len(others)]
            self.assertEqual(labels, [f"labels {'|'.join(others + room)}"])
            self.assertEqual(len(found["awards"]), len(room))
        self.assertEqual(
            wd.leading_awards(found["awards"], wd.MAJOR)[0], "Golden Globe Award"
        )

    def test_unanswered_keeps_nothing(self):
        self.refuse = HttpError(503)
        self.assertIsNone(wd.details(DUNE, ALIVE))
        self.assertEqual(wd.kept(DUNE), (None, False))
        self.refuse = None
        stopped = iter([True, True, False])  # live for two requests, then not
        self.assertIsNone(wd.details(SLOW_HORSES, lambda: next(stopped)))
        self.assertEqual(len(self.asked), 2)
        self.assertEqual(wd.kept(SLOW_HORSES), (None, False))

    def test_a_failure_is_not_asked_again(self):
        # only a 429's hold earns a second try: a failed batch keeps a row for its
        # first id only, so another try would send the rest again
        calls = []

        def refuse(*args, **kwargs):
            calls.append(args)
            raise HttpError(None)

        with mock.patch.object(wikidata.http, "get_json", refuse):
            with self.assertRaises(wd.Unanswered):
                wd.answer(ALIVE, wikidata.items, ["Q1", "Q2", "Q3"])
        self.assertEqual(len(calls), 1)

    def test_a_look_ups_requests_follow_one_another(self):
        # the queue is free once one is answered, unless another call took its slot
        home, queue = cache.home(), "test.wikidata_next"
        self.addCleanup(home.clearProperty, queue)
        home.clearProperty(queue)
        with mock.patch.object(wikidata, "API_NEXT", queue):
            wikidata.having("P4947", "1")
            self.assertGreater(float(home.getProperty(queue)), time.time() + 0.5)
            home.clearProperty(queue)
            with cache.in_series():
                wikidata.having("P4947", "2")
                self.assertLessEqual(float(home.getProperty(queue)), time.time())
                send, taken = wikidata.http.get_json, f"{time.time() + 9}"

                def meanwhile(*args, **kwargs):
                    home.setProperty(queue, taken)
                    return send(*args, **kwargs)

                with mock.patch.object(wikidata.http, "get_json", meanwhile):
                    wikidata.having("P4947", "3")
            self.assertEqual(home.getProperty(queue), taken)

    def test_a_hold_during_the_wait_sends_nothing(self):
        # a call waiting its slot finds a 429 held the queue meanwhile: no request
        home, queue = cache.home(), "test.wikidata_next"
        home.setProperty(queue, f"{time.time() + 2}")
        self.addCleanup(home.setProperty, f"{queue}.held", "0")

        def hold(monitor, seconds=0):
            home.setProperty(f"{queue}.held", f"{time.time() + 30}")
            return False

        with (
            mock.patch.object(wikidata, "API_NEXT", queue),
            mock.patch.object(Monitor, "waitForAbort", hold),
        ):
            self.assertIsNone(wikidata.having("P4947", "438631"))
        self.assertEqual(self.asked, [])

    def test_exit_or_stop_during_a_slot_wait_ends_the_ask(self):
        # Kodi exits, or the look-up stops, while a call waits its slot: answer stops
        # at once (no second's wait, no request), as a fresh Monitor made after the
        # abort is never told (N288 review 2); a stale row stays stale
        home, queue = cache.home(), "test.wikidata_next"
        self.addCleanup(home.clearProperty, queue)
        ApiCacheHandler().put("wikidata:having:P4947=438631", [DUNE_ITEM], -10)
        for exiting in (True, False):
            # live for answer's first test; then, unless Kodi exits, stopped
            waits, live = [], iter([True])
            home.setProperty(queue, f"{time.time() + 2}")

            def wait(monitor, seconds=0):
                waits.append(seconds)
                return exiting

            def alive():
                return next(live, exiting)

            with (
                mock.patch.object(wikidata, "API_NEXT", queue),
                mock.patch.object(Monitor, "waitForAbort", wait),
                cache.while_live(alive),
                self.assertRaises(wd.Unanswered),
            ):
                wd.answer(alive, wikidata.having, "P4947", "438631")
            self.assertEqual(len(waits), 1)  # the slot's wait alone
            self.assertNotIn(1, waits)
        self.assertEqual(self.asked, [])
        self.assertFalse(ApiCacheHandler().get("wikidata:having:P4947=438631")[1])

    def test_a_batch_unasked_ends_the_items_ask(self):
        # past BATCH stale ids, two batches: the look-up stops while the first waits
        # its slot, so the second takes no slot and waits for none (N288 review 3)
        home, queue, waits = cache.home(), "test.wikidata_next", []
        self.addCleanup(home.clearProperty, queue)
        home.setProperty(queue, f"{time.time() + 2}")
        live = iter([True])  # answer's first test; stopped from the slot's wait on

        def alive():
            return next(live, False)

        with (
            mock.patch.object(wikidata, "API_NEXT", queue),
            mock.patch.object(Monitor, "waitForAbort", lambda m, s=0: waits.append(s)),
            cache.while_live(alive),
            self.assertRaises(wd.Unanswered),
        ):
            qids = [f"Q{n}" for n in range(1, wikidata.BATCH + 2)]
            wd.answer(alive, wikidata.items, qids)
        self.assertEqual((len(waits), self.asked), (1, []))

    def test_stopped_during_the_wait_sends_nothing(self):
        # the setting turns off while a look-up's call waits its slot: no request
        home, queue = cache.home(), "test.wikidata_next"
        home.setProperty(queue, f"{time.time() + 2}")

        def off(monitor, seconds=0):
            self.setting = False
            return False

        with (
            mock.patch.object(wikidata, "API_NEXT", queue),
            mock.patch.object(Monitor, "waitForAbort", off),
        ):
            self.assertIsNone(wd.details(DUNE, wd.wanted))
        self.assertEqual(self.asked, [])

    def test_stopped_during_the_last_wait_keeps_nothing(self):
        # the setting turns off while the last call waits its slot: that call is
        # dropped unnoted, not asked again however live turns, and no details kept
        wd.details(DUNE, ALIVE)
        rows = [*ApiCacheHandler().starting("wikidata:")]
        home, queue, waits = cache.home(), "test.wikidata_next", []

        def wait(monitor, seconds=0):
            waits.append(seconds)
            home.setProperty(queue, f"{time.time() + 0.5}")  # the next call waits too
            self.setting = len(waits) != last  # back on at the next wait
            return False

        def run():
            for key, payload in rows:
                ApiCacheHandler().put(key, payload, -10)  # all stale, the details too
            waits.clear()
            home.setProperty(queue, f"{time.time() + 0.5}")
            with (
                mock.patch.object(wikidata, "API_NEXT", queue),
                mock.patch.object(Monitor, "waitForAbort", wait),
            ):
                return wd.details(DUNE, wd.wanted)

        last = 0  # never stopped: asked again and kept
        self.assertTrue(run())
        self.assertTrue(wd.kept(DUNE)[1])
        last, self.asked = len(waits), []
        self.assertIsNone(run())
        self.assertEqual(len(self.asked), last - 1)  # each call but the last asked
        self.assertFalse(wd.kept(DUNE)[1])

    def test_a_busy_queue_is_waited_out(self):
        # cached skips a request over MAX_WAIT ahead: the look-up, aside, waits a
        # second at a time while it is live, and asks once the queue frees
        home, queue, waits = cache.home(), "test.wikidata_next", []
        home.setProperty(queue, f"{time.time() + 60}")

        def wait(monitor, seconds=0):
            waits.append(seconds)
            home.setProperty(queue, "0")
            return False

        with (
            mock.patch.object(wikidata, "API_NEXT", queue),
            mock.patch.object(Monitor, "waitForAbort", wait),
        ):
            found = wd.details(DUNE, ALIVE)
        self.assertEqual(found["music_by"], ["Hans Zimmer"])
        self.assertEqual(waits.count(1), 1)
        self.assertEqual(self.asked[0], "having P4947=438631")

    def test_a_busy_queue_renews_nothing_unasked(self):
        # stale rows on a busy queue: cached would hand them back unasked and the
        # details be kept 30 days more; the look-up waits its turn (a skip logged at a
        # request's first ask, not each second) and asks
        wd.details(DUNE, ALIVE)
        for key, payload in [*ApiCacheHandler().starting("wikidata:")]:
            ApiCacheHandler().put(key, payload, -10)
        home, queue, waits = cache.home(), "test.wikidata_next", []
        self.addCleanup(home.clearProperty, queue)
        home.setProperty(queue, f"{time.time() + 60}")

        def wait(monitor, seconds=0):
            waits.append(seconds)
            if len(waits) == 3:  # the hold passes
                home.setProperty(queue, "0")
            return False

        self.asked = []
        with (
            mock.patch.object(wikidata, "API_NEXT", queue),
            mock.patch.object(Monitor, "waitForAbort", wait),
            mock.patch.object(cache.log, "debug") as debug,
        ):
            self.assertEqual(wd.details(DUNE, ALIVE)["music_by"], ["Hans Zimmer"])
        self.assertEqual(waits[:3], [1, 1, 1])
        self.assertEqual(self.asked[0], "having P4947=438631")
        skips = [
            c.args[0].split()[-1] for c in debug.call_args_list if "busy" in c.args[0]
        ]
        self.assertEqual(len(skips), len({*skips}))  # each key's first ask only

    def test_fresh_rows_wait_no_busy_queue(self):
        # the details stale, the requests' rows fresh: each answers at once, the
        # queue busy or not, so the look-up neither waits nor asks (M513)
        wd.details(DUNE, ALIVE)
        ApiCacheHandler().put(wd._key(DUNE), wd.kept(DUNE)[0], -10)
        home, queue, waits = cache.home(), "test.wikidata_next", []
        self.addCleanup(home.clearProperty, queue)
        home.setProperty(queue, f"{time.time() + 60}")
        self.asked = []

        def wait(monitor, seconds=0):  # Kodi's exit: any wait ends the look-up
            waits.append(seconds)
            return True

        with (
            mock.patch.object(wikidata, "API_NEXT", queue),
            mock.patch.object(Monitor, "waitForAbort", wait),
        ):
            found = wd.details(DUNE, ALIVE)
        self.assertEqual((self.asked, waits), ([], []))
        self.assertEqual(found["music_by"], ["Hans Zimmer"])
        self.assertTrue(wd.kept(DUNE)[1])

    def test_a_skip_as_the_queue_frees_is_asked_again(self):
        # the first ask is skipped, then the queue drops below MAX_WAIT before answer
        # reads it: waited out and asked, not taken for a failure
        home, queue, waits = cache.home(), "test.wikidata_next", []
        self.addCleanup(home.clearProperty, queue)
        home.setProperty(queue, f"{time.time() + 60}")

        def having(*args):
            found = wikidata.having(*args)
            home.setProperty(queue, "0")  # the slot crosses the line just after
            return found

        with (
            mock.patch.object(wikidata, "API_NEXT", queue),
            mock.patch.object(wikidata, "NEXT_CALL", queue),  # the wrapper's queue
            mock.patch.object(Monitor, "waitForAbort", lambda m, s=0: waits.append(s)),
        ):
            self.assertTrue(wd.answer(ALIVE, having, "P4947", "438631"))
        self.assertEqual((waits, self.asked), ([1], ["having P4947=438631"]))

    def test_a_query_service_hold_leaves_the_wikis_api_free(self):
        # each host its own queue: a query service 429 doesn't stop the details
        home, waits = cache.home(), []
        self.addCleanup(home.clearProperty, wikidata.NEXT_CALL)
        self.addCleanup(home.clearProperty, f"{wikidata.NEXT_CALL}.held")
        home.setProperty(wikidata.NEXT_CALL, f"{time.time() + 1000}")
        home.setProperty(f"{wikidata.NEXT_CALL}.held", f"{time.time() + 1000}")
        with mock.patch.object(Monitor, "waitForAbort", lambda m, s=0: waits.append(s)):
            found = wd.details(DUNE, ALIVE)  # the wiki's API queue: none (setUp)
        self.assertEqual((found["music_by"], waits), (["Hans Zimmer"], []))
        self.assertEqual(
            [*map(wikidata.queue, (wikidata.items, wikidata.summary, wikidata.works))],
            [wikidata.API_NEXT, wikidata.WIKIPEDIA_NEXT, wikidata.NEXT_CALL],
        )

    def test_a_429_is_waited_out_then_asked_again(self):
        # no failure row outlives the queue's slot: once it frees the look-up asks
        # again, after a long wait a second at a time, a short one in cached's wait
        home, queue = cache.home(), "test.wikidata_next"

        def free(monitor, seconds=0):  # the wait's end: the slot and the hold pass
            home.setProperty(queue, "0")
            home.setProperty(f"{queue}.held", "0")
            return False

        for wait in (30, 2):
            ApiCacheHandler().clear("wikidata:%")
            home.setProperty(queue, "0")
            refused = iter([HttpError(429, wait)])

            def answer(*args, **kwargs):
                if failure := next(refused, None):
                    raise failure
                return self.answer(*args, **kwargs)

            with (
                mock.patch.object(wikidata, "API_NEXT", queue),
                mock.patch.object(Monitor, "waitForAbort", free),
                mock.patch.object(wikidata.http, "get_json", answer),
            ):
                found = wd.details(DUNE, ALIVE)
            self.assertEqual(found["music_by"], ["Hans Zimmer"])

    def test_a_429_on_a_stale_row_is_asked_again(self):
        # after a refresh: the 429 keeps no row and its stale answer isn't taken, so
        # the details aren't kept 30 days with that row still stale (N288 review)
        wd.details(DUNE, ALIVE)
        for key, payload in [*ApiCacheHandler().starting("wikidata:")]:
            ApiCacheHandler().put(key, payload, -10)
        home, queue = cache.home(), "test.wikidata_next"
        self.addCleanup(home.clearProperty, queue)
        self.addCleanup(home.clearProperty, f"{queue}.held")
        home.setProperty(queue, "0")
        refused = iter([HttpError(429, 30)])

        def answer(*args, **kwargs):
            if failure := next(refused, None):
                raise failure
            return self.answer(*args, **kwargs)

        def free(monitor, seconds=0):  # the wait's end: the slot and the hold pass
            home.setProperty(queue, "0")
            home.setProperty(f"{queue}.held", "0")
            return False

        self.asked = []
        with (
            mock.patch.object(wikidata, "API_NEXT", queue),
            mock.patch.object(Monitor, "waitForAbort", free),
            mock.patch.object(wikidata.http, "get_json", answer),
        ):
            self.assertEqual(wd.details(DUNE, ALIVE)["music_by"], ["Hans Zimmer"])
        self.assertEqual(self.asked[0], "having P4947=438631")  # asked after the 429
        rows = ApiCacheHandler().starting("wikidata:")
        self.assertTrue(all(ApiCacheHandler().get(key)[1] for key, _ in rows))

    def test_an_open_page_waits_out_each_hold(self):
        # while the page that asked is open (page_open), each 429's hold is waited out
        # and asked again, one request a hold; once it closes, or with no page (a
        # folder walk, a script), a second 429 ends the ask (N315)
        home, queue, calls, refused = cache.home(), "test.wikidata_next", [], [0]
        self.addCleanup(home.clearProperty, queue)
        self.addCleanup(home.clearProperty, f"{queue}.held")

        def answer(*args, **kwargs):
            calls.append(args)
            if refused[0]:
                refused[0] -= 1
                raise HttpError(429, 30)
            return self.answer(*args, **kwargs)

        def free(monitor, seconds=0):  # the wait's end: the slot and the hold pass
            home.setProperty(queue, "0")
            home.setProperty(f"{queue}.held", "0")
            return False

        def ask(page, refusals):
            ApiCacheHandler().clear("wikidata:%")
            calls.clear()
            refused[0] = refusals
            with (
                mock.patch.object(wikidata, "API_NEXT", queue),
                mock.patch.object(Monitor, "waitForAbort", free),
                mock.patch.object(wikidata.http, "get_json", answer),
                mock.patch.object(wd, "page_open", page),
            ):
                return wd.answer(ALIVE, wikidata.having, "P4947", "438631")

        self.assertTrue(ask(lambda: True, 3))  # three holds waited out while open
        self.assertEqual(len(calls), 4)
        opens = iter([True, True, False])  # closed during the second hold
        with self.assertRaises(wd.Unanswered):
            ask(lambda: next(opens), 10)
        self.assertEqual(len(calls), 3)
        with self.assertRaises(wd.Unanswered):
            ask(cache.page_open, 10)  # no Asides fetch: no page
        self.assertEqual(len(calls), 2)

    def test_a_served_look_up_waits_while_its_page_is_open(self):
        # ASIDES tests its askers' pages: open, a third 429 is waited out too and the
        # details kept and served again; closed in the first hold, nothing more is
        # asked, kept or served (N339)
        home, queue, started = cache.home(), "test.wikidata_next", []
        self.addCleanup(home.clearProperty, queue)
        self.addCleanup(home.clearProperty, f"{queue}.held")
        thread = lambda target, daemon: mock.Mock(start=lambda: started.append(target))

        def free(monitor, seconds=0):  # the wait's end: the slot and the hold pass
            home.setProperty(queue, "0")
            home.setProperty(f"{queue}.held", "0")
            opened[0] = page
            return False

        for page in (True, False):
            ApiCacheHandler().clear("wikidata:%")
            refused, opened = iter([HttpError(429, 30)] * 3), [True]
            home.setProperty(queue, "0")  # the open run's last request took the slot

            def answer(*args, **kwargs):
                if failure := next(refused, None):
                    raise failure
                return self.answer(*args, **kwargs)

            asker = mock.Mock(current=lambda: True, open=lambda: opened[0])
            with (
                mock.patch.object(wikidata, "API_NEXT", queue),
                mock.patch.object(Monitor, "waitForAbort", free),
                mock.patch.object(wikidata.http, "get_json", answer),
                mock.patch.object(cache, "Thread", thread),
            ):
                wd.ASIDES.ask(DUNE, asker)
                wd.ASIDES._drain()
            self.assertEqual((wd.kept(DUNE)[1], asker.called), (page, page))
            # open, all three refused and asked again; closed, only the first
            self.assertEqual(len([*refused]), 0 if page else 2)
        self.assertEqual(len(started), 2)

    def test_a_closed_page_asks_nothing_and_owes_who_moved_on(self):
        # N339: a closed dialog's arrival stays current, but nothing is asked for it
        # or served into it; an asker of the key that moved on is told, so it's owed
        calls = []
        gone = mock.Mock(current=lambda: False, open=lambda: False)
        closed = mock.Mock(current=lambda: True, open=lambda: False)
        with (
            mock.patch.object(
                wikidata.http, "get_json", lambda *a, **k: calls.append(a)
            ),
            mock.patch.object(cache, "Thread", lambda target, daemon: mock.Mock()),
        ):
            for asker in (gone, closed):
                wd.ASIDES.ask(DUNE, asker)
            wd.ASIDES._drain()
        self.assertEqual((calls, wd.kept(DUNE)), ([], (None, False)))
        self.assertEqual((gone.call_count, closed.call_count), (1, 0))
        self.assertEqual((wd.ASIDES.asked, wd.ASIDES.held), ({}, set()))

    def test_a_failure_while_the_queue_looks_busy_is_not_asked_again(self):
        # the queue reads busy before the first ask, then frees as cached reads it: a
        # real failure is not taken for a skip, so the batch isn't sent again (M618)
        calls, busy = [], iter([True])

        def refuse(*args, **kwargs):
            calls.append(args)
            raise HttpError(None)

        with (
            mock.patch.object(wikidata.http, "get_json", refuse),
            mock.patch.object(wd, "busy", lambda queue: next(busy, False)),
            mock.patch.object(Monitor, "waitForAbort", lambda m, s=0: False),
            self.assertRaises(wd.Unanswered),
        ):
            wd.answer(ALIVE, wikidata.items, ["Q1", "Q2", "Q3"])
        self.assertEqual(len(calls), 1)

    def test_the_setting(self):
        self.assertEqual(wd.linked(DUNE), {})  # kept only: never asked
        self.assertEqual(self.asked, [])
        wd.details(DUNE, ALIVE)  # as 9000's aside keeps them
        self.setting = False
        self.assertEqual(wd.linked(DUNE), {})
        self.setting = True
        self.asked.clear()
        self.assertEqual(wd.linked(DUNE)["composers"], [ZIMMER])
        self.assertEqual(self.asked, [])
        self.assertEqual(wd.linked(None), {})
        self.assertEqual(wd.video_key("movie", {"tvdb": "1"}), None)
        self.assertEqual(wd.video_key("movie", {"tmdb": "841"}), ("movie", "841", ""))


class ServeTest(WikidataCase):
    """The metadata serve's wikidata=true: kept details only, the rest asked aside."""

    def setUp(self):
        super().setUp()
        self.labels, self.started = {}, []
        self.artists, self.artist_calls = [], []
        thread = lambda target, daemon: mock.Mock(
            start=lambda: self.started.append(target)
        )
        for target, name, value in (
            (cache, "Thread", thread),
            *area_patches("infolabel", lambda label: self.labels.get(label, "")),
            (metadata, "infolabel", lambda label: self.labels.get(label, "")),
            (
                metadata,
                "get_infolabels",
                label_reads(lambda path: self.labels.get(path, "")),
            ),
            (sys.modules["xbmc"], "executeJSONRPC", self.rpc),
        ):
            self.enterContext(mock.patch.object(target, name, value, create=True))
        queue = wd.ASIDES
        self.addCleanup(queue.asked.clear)
        self.addCleanup(queue.queue.clear)
        self.addCleanup(setattr, queue, "running", 0)

    def rpc(self, request):
        request = json.loads(request)
        method = request["method"]
        if method == "AudioLibrary.GetArtists":  # by name, as Kodi's "is": any case
            self.artist_calls.append(request["params"])
            names = {name.casefold() for name in request["params"]["filter"]["value"]}
            rows = [row for row in self.artists if row["artist"].casefold() in names]
            return json.dumps({"result": {"artists": rows}})
        if method == "AudioLibrary.GetArtistDetails":
            details = {"artistid": 3, "artist": "Daft Punk", "label": "Daft Punk"}
            details["musicbrainzartistid"] = [DAFT_PUNK]
            return json.dumps({"result": {"artistdetails": details}})
        if method == "VideoLibrary.GetTVShowDetails":  # Show 920 is library show 7
            show = request["params"]["tvshowid"] == 7
            details = {"uniqueid": {"tmdb": "920"} if show else {}}
            details |= {"title": "Show", "year": 2016} if show else {}
            return json.dumps({"result": {"tvshowdetails": details}})
        group = "baf438d5-47ce-399c-9389-40a5d5f14632"
        details = {"albumid": 4, "label": "Dune", "musicbrainzreleasegroupid": group}
        return json.dumps({"result": {"albumdetails": details}})

    def served(self, dbtype, again, writers=(), title="Dune", **params):
        params |= {"info": "metadata", "target": "item", "type": dbtype, "id": "4"}
        plugin = handlers.PluginHandlers(params | {"wikidata": "true"}, again=again)
        counts = params.get("name_counts") != "false"  # as metadata reads it
        return plugin._wikidata(title, [*writers], counts)

    @staticmethod
    def again(settled=""):
        """A served list's re-serve (serve.py Again), its server a mock."""
        from resources.lib.service import serve

        server = mock.Mock(stopped=False, current=lambda *args: True)
        server._open = lambda window_id: True
        return serve.Again(server, 9000, "a1", 12003, settled), server

    def test_kept_only_then_aside(self):
        self.labels["ListItem.UniqueID(tmdb)"] = "438631"
        asker, server = self.again()
        self.assertEqual(self.served("movie", None), {})  # a plugin call: kept only
        self.assertEqual((self.asked, self.started), ([], []))
        # none yet: marked pending, for the skin to mask the re-serve
        self.assertEqual(self.served("movie", asker), {"wikidata_pending": "true"})
        self.assertEqual(self.asked, [])  # the serve itself sends nothing
        wd.ASIDES._drain()
        server.again.assert_called_once_with(9000, "a1", 12003)
        self.assertEqual(
            self.served("movie", asker),
            {
                "wikidata_music_by": "Hans Zimmer",
                "wikidata_based_on": "Dune, novel by Frank Herbert",
            },
        )
        self.assertEqual(len(self.started), 1)  # fresh: no second ask

    def test_no_news_settles_in_a_property_of_its_own(self):
        # M722: the masked wait ends with nothing bound, in a property apart from
        # TMDb's; with no settled property the list is served again
        from resources.lib.service import serve

        self.labels["ListItem.UniqueID(tmdb)"] = "438631"
        self.served("movie", self.again()[0])
        wd.ASIDES._drain()
        [(key, kept)] = ApiCacheHandler().starting("wikidata:details:")
        home = mock.Mock(getProperty=lambda name: "")
        patch = mock.patch.object(serve, "home", lambda: home)
        for settled, wanted in (("info_settled", "info_settled_wikidata"), ("", "")):
            ApiCacheHandler().put(key, kept, -10)  # stale: the same answer is no news
            asker, server = self.again(settled)
            with patch:
                served = self.served("movie", asker)
                self.assertEqual(served["wikidata_pending"], "true")
                wd.ASIDES._drain()
            if wanted:
                home.setProperty.assert_called_once_with(wanted, "a1")
                server.again.assert_not_called()
            else:
                server.again.assert_called_once_with(9000, "a1", 12003)
            home.reset_mock()

    def test_an_older_helpers_details_show_while_asked_again(self):
        # kept under the older kind: served as stale, asked aside (N260 review 2)
        old = {"music_by": ["Old"], "source": None}
        ApiCacheHandler().put("wikidata:details:movie:438631:", old, 3600)
        self.labels["ListItem.UniqueID(tmdb)"] = "438631"
        asker = mock.Mock(current=lambda: True)
        self.assertEqual(
            self.served("movie", asker),
            {"wikidata_music_by": "Old", "wikidata_pending": "true"},
        )
        self.assertEqual(list(wd.ASIDES.queue), [DUNE])

    def test_no_id_or_off_asks_nothing(self):
        asker = mock.Mock(current=lambda: True)
        self.assertEqual(self.served("movie", asker), {})  # no TMDb or IMDb id
        self.assertEqual(self.served("episode", asker), {})
        self.setting = False
        self.labels["ListItem.UniqueID(tmdb)"] = "438631"
        self.assertEqual(self.served("movie", asker), {})
        self.assertEqual((self.asked, self.started), ([], []))

    def test_music_by_musicbrainz_id(self):
        wd.details(("artist", DAFT_PUNK), ALIVE)
        wd.details(("album", "baf438d5-47ce-399c-9389-40a5d5f14632"), ALIVE)
        self.assertEqual(
            self.served("artist", None)["wikidata_labels"],
            "Soma Quality Recordings, Virgin Records +2",
        )
        self.assertEqual(self.served("album", None), {"wikidata_producer": "Toto"})
        # name_counts=false: the labels named, no count
        served = self.served("artist", None, name_counts="false")
        self.assertEqual(
            served["wikidata_labels"], "Soma Quality Recordings, Virgin Records"
        )

    def test_the_place_fits_beside_the_date(self):
        wd.details(("artist", DAFT_PUNK), ALIVE)
        place = lambda: self.served("artist", None, place_chips="22")["wikidata_place"]
        self.labels["ListItem.Property(artist_formed)"] = "1993"
        self.assertEqual(place(), "Paris")
        self.labels["ListItem.Property(artist_born)"] = "21 March 1974 in a town"
        self.assertEqual(place(), "Paris")  # a group's date is its formation's
        self.labels["ListItem.Property(artist_type)"] = "Person"  # a person's, birth
        self.assertEqual(place(), "")  # no room: no chip
        self.labels["ListItem.Property(artist_born)"] = "21st of March 1974"  # 18
        self.assertEqual(place(), "Par…")
        self.assertEqual(self.served("artist", None)["wikidata_place"], "Paris")

    def test_instruments_are_a_persons(self):
        self.entities |= {
            "Q916": item("Q916", "Singer", P434=["m-916"], P1303=["Q6607"]),
            "Q6607": item("Q6607", "guitar"),
        }
        wd.details(("artist", "m-916"), ALIVE)
        with patch_areas(artist_identity=lambda *a: ("", "m-916")):
            for kind, served in (
                ("Person", "Guitar"),
                ("character", "Guitar"),
                ("Group", None),
                ("", None),
            ):
                self.labels["ListItem.Property(artist_type)"] = kind
                found = self.served("artist", None).get("wikidata_instruments")
                self.assertEqual(found, served, kind)
            # Kodi's own instruments show: none to fade to
            self.labels["ListItem.Property(artist_type)"] = "Person"
            self.labels["ListItem.Property(artist_instrument)"] = "Guitar"
            self.assertNotIn("wikidata_instruments", self.served("artist", None))

    def test_created_by_stands_in_for_tmdbs(self):
        self.entities |= CREATED
        wd.details(("tvshow", "920", ""), ALIVE)
        self.labels["ListItem.UniqueID(tmdb)"] = "920"
        self.assertEqual(
            self.served("tvshow", None)["wikidata_created_by"], "Jane Doe / John Roe"
        )
        # TMDb names the creators: theirs alone
        served = self.served("tvshow", None, writers=["Will Smith"])
        self.assertNotIn("wikidata_created_by", served)

    def test_a_season_has_its_shows_creators(self):
        self.entities |= CREATED
        self.labels["ListItem.TvShowDBID"] = "7"  # Show 920's library id
        asker = mock.Mock(current=lambda: True)
        # the show's details not kept: asked aside by the show's key
        self.assertEqual(self.served("season", asker), {"wikidata_pending": "true"})
        self.assertEqual(list(wd.ASIDES.queue), [("tvshow", "920", "")])
        wd.ASIDES._drain()
        self.asked.clear()
        # kept (by the season's or the show's serve): read, nothing asked
        self.assertEqual(
            self.served("season", asker),
            {"wikidata_created_by": "Jane Doe / John Roe"},
        )
        self.assertEqual(self.asked, [])
        # TMDb names the show's creators: theirs alone, nothing read or asked
        ApiCacheHandler().clear("wikidata:%")
        details = mock.MagicMock()
        with patch_areas(library_details=details):
            self.assertEqual(self.served("season", asker, writers=["Will Smith"]), {})
        details.assert_not_called()
        self.assertEqual(list(wd.ASIDES.queue), [])
        wd.details(("tvshow", "920", ""), ALIVE)
        # a favourite's season (a helper item) has only Property(tvshowid)
        self.labels["ListItem.TvShowDBID"] = ""
        self.labels["ListItem.Property(tvshowid)"] = "7"
        self.assertIn("wikidata_created_by", self.served("season", asker))
        self.labels["ListItem.Property(tvshowid)"] = ""  # no show: none asked for
        details = mock.MagicMock()
        with patch_areas(library_details=details):
            self.assertEqual(self.served("season", asker), {})
        details.assert_not_called()
        self.labels["ListItem.TvShowDBID"] = "8"  # a show with no TMDb or IMDb id
        self.assertEqual(self.served("season", asker), {})
        # the creators alone: a season has no Based on of its own
        wd.details(SLOW_HORSES, ALIVE)
        self.assertEqual(wd.properties("season", wd.kept(SLOW_HORSES)[0]), {})

    def test_based_on_fits_its_line(self):
        wd.details(SLOW_HORSES, ALIVE)
        self.labels["ListItem.UniqueID(tmdb)"] = "95480"
        self.labels["ListItem.UniqueID(imdb)"] = "tt5875444"
        served = lambda width: self.served(
            "tvshow", None, based_on_font="description_l", based_on_width=width
        )["wikidata_based_on"]
        # "Slow Horses, novel by Mick Herron" is 330 in TenWide: cut at a word
        with patch_areas(skin_metric=lambda name: TenWide):
            self.assertEqual(served("330"), "Slow Horses, novel by Mick Herron")
            self.assertEqual(served("329"), "Slow Horses, novel by Mick...")
            self.assertEqual(served(""), "Slow Horses, novel by Mick Herron")
        with patch_areas(skin_metric=lambda name: None):
            self.assertEqual(served("100"), "Slow Horses, novel by Mick Herron")

    def test_the_story_band(self):
        self.entities |= OPPENHEIMER
        wd.details(("movie", "872585", ""), ALIVE)
        self.labels |= {"ListItem.UniqueID(tmdb)": "872585", "ListItem.Year": "2023"}
        band = {
            "story_chip_font": "meta",
            "story_chip_gap": "15",
            "story_chip_padding": "12",
            "story_gap": "60",
        }
        served = lambda width, **more: self.served(
            "movie", None, title="Oppenheimer", story_width=width, **band, **more
        )
        # in TenWide, a chip 10 a character and 24: Set in 542, About 382 (the
        # subjects holding "Oppenheimer" go: J. Robert Oppenheimer, the hearing)
        with patch_areas(skin_metric=lambda name: TenWide):
            self.assertEqual(
                {k: v for k, v in served("1480").items() if k[-1].isdigit()},
                {
                    "wikidata_set_in_1": "University of Cambridge",
                    "wikidata_set_in_2": "Project Y",
                    "wikidata_set_in_3": "World War II",
                    "wikidata_about_1": "McCarthyism",
                    "wikidata_about_2": "trial",
                    "wikidata_about_3": "nuclear bomb",
                },
            )
            self.assertNotIn("wikidata_about_3", served("983"))  # 984 to 825
            self.assertNotIn("wikidata_about_1", served("600"))
            # captions in story_caption_font: About's 800 outweighs its chips' 382,
            # so at 1400 (542 + 60 + 800 = 1402) the column goes; opt-in
            caption = {"story_caption_about": "x" * 80}
            self.assertIn("wikidata_about_1", served("1400", **caption))
            caption["story_caption_font"] = "description_s"
            self.assertNotIn("wikidata_about_1", served("1400", **caption))
            wide = served("1402", **caption)
            self.assertIn("wikidata_about_1", wide)
            self.assertEqual(wide["wikidata_about_caption_wide"], "true")
            self.assertNotIn("wikidata_set_in_caption_wide", wide)
            # a band of more than one chip: no collection
            self.labels["ListItem.Set"] = "Oppenheimer Collection"
            self.assertNotIn("wikidata_part_of_1", served("1480"))
        # no width, or no chip font: no band
        self.assertNotIn("wikidata_set_in_1", served(""))
        with patch_areas(skin_metric=lambda name: None):
            self.assertNotIn("wikidata_set_in_1", served("1480"))

    def test_part_of_on_a_sparse_band(self):
        # Despicable Me 4: its universe is named by its title, so the band holds its
        # collection alone
        self.entities |= MINIONS
        self.entities[DESPICABLE_ME]["claims"] |= item("Q", "", P1434=["Q131324716"])[
            "claims"
        ]
        found = wd.details(("movie", "519182", ""), ALIVE)
        self.assertEqual(found["universe"], "Despicable Me universe")
        self.labels |= {
            "ListItem.UniqueID(tmdb)": "519182",
            "ListItem.Set": "Despicable Me Collection",
        }
        band = {"story_chip_font": "meta", "story_width": "1480"}
        with patch_areas(skin_metric=lambda name: TenWide):
            served = self.served("movie", None, title="Despicable Me 4", **band)
            self.assertEqual(served["wikidata_part_of_1"], "Despicable Me Collection")
            self.assertNotIn("wikidata_universe_1", served)
            # another title: its universe, and the collection beside one chip
            served = self.served("movie", None, title="Minions", **band)
            self.assertNotIn("wikidata_universe_1", served)  # the collection names it
            self.labels["ListItem.Set"] = "Illumination"
            served = self.served("movie", None, title="Minions", **band)
            self.assertEqual(served["wikidata_universe_1"], "Despicable Me universe")
            self.assertEqual(served["wikidata_part_of_1"], "Illumination")
            # a show: no collection
            served = self.served("tvshow", None, title="Minions", **band)
            self.assertNotIn("wikidata_part_of_1", served)

    def test_another_skins_call(self):
        # wikidata=true alone: the details, none of the band's, heading's or
        # collection's properties, whatever the item has
        self.entities |= OPPENHEIMER
        wd.details(("movie", "872585", ""), ALIVE)
        self.labels |= {
            "ListItem.UniqueID(tmdb)": "872585",
            "ListItem.Set": "Oppenheimer Collection",
        }
        with patch_areas(skin_metric=lambda name: TenWide):
            served = self.served("movie", None, title="Oppenheimer")
        self.assertEqual(
            served,
            {
                "wikidata_based_on": (
                    "American Prometheus, biography by Kai Bird and Martin J. Sherwin"
                )
            },
        )

    def daft_punk_bio(self):
        """
        Daft Punk's members and awards (real Q-ids, 25 Nov fetch; labels by hand),
        and a Brit Award by hand (Q926).
        """
        self.entities[DAFT_PUNK_ITEM]["claims"] |= item(
            "Q",
            "",
            P527=["Q471656", "Q471650"],
            P166=["Q1027880", "Q1542147", "Q904528", "Q3334536", "Q926"],
        )["claims"]
        self.entities |= {
            "Q471656": item("Q471656", "Guy-Manuel de Homem-Christo"),
            "Q471650": item("Q471650", "Thomas Bangalter"),
            "Q1027880": item("Q1027880", "Grammy Award for Album of the Year"),
            "Q1542147": item("Q1542147", "Grammy Award for Record of the Year"),
            "Q904528": item("Q904528", "Grammy Award for Best Dance/Electronic Album"),
            "Q3334536": item("Q3334536", "Grammy Award for Best Pop Duo/Group"),
            "Q926": item("Q926", "Brit Award for International Group"),
        }

    def test_the_biography_look_up(self):
        # no request of its own: the members and the awards ride the labels request,
        # so the awards' families have room to merge
        self.daft_punk_bio()
        found = wd.details(("artist", DAFT_PUNK), ALIVE)
        awards = "Q1027880|Q1542147|Q904528|Q3334536|Q926"
        self.assertEqual(
            self.asked[-1], f"labels Q847971|Q203059|Q90|Q471656|Q471650|{awards}"
        )
        self.assertEqual(
            found["members"], ["Guy-Manuel de Homem-Christo", "Thomas Bangalter"]
        )
        self.assertEqual(
            found["awards"][:2],
            [
                "Grammy Award for Album of the Year",
                "Grammy Award for Record of the Year",
            ],
        )
        self.assertEqual(found["awards"][-1], "Brit Award for International Group")
        self.assertEqual((found["member_of"], found["influences"]), ([], []))
        self.assertEqual(
            wd.properties("artist", found).keys(), {"wikidata_labels", "wikidata_place"}
        )

    def bio(self, kind="", **params):
        """The artist's Biography properties, with story_bio and the band's params."""
        self.labels["ListItem.Property(artist_type)"] = kind
        params = {
            "story_bio": "true",
            "story_chip_font": "meta",
            "story_chip_gap": "15",
            "story_chip_padding": "12",
            "story_gap": "60",
        } | params
        served = self.served("artist", None, **params)
        return {k: v for k, v in served.items() if k.startswith(BIO_KEYS)}

    def test_the_biography_band(self):
        self.daft_punk_bio()
        wd.details(("artist", DAFT_PUNK), ALIVE)
        with patch_areas(skin_metric=lambda name: TenWide):
            # a group: its members on the line; its awards by family, the four
            # Grammys one (N260): 144 + 15 + 124 = 283
            self.assertEqual(
                self.bio(story_width="1480"),
                {
                    "wikidata_members": (
                        "Guy-Manuel de Homem-Christo and Thomas Bangalter"
                    ),
                    "wikidata_awards_1": "Grammy Award",
                    "wikidata_awards_2": "Brit Award",
                },
            )
            # trailing chips go: the awards to one; never the first
            self.assertIn("wikidata_awards_2", self.bio(story_width="283"))
            self.assertNotIn("wikidata_awards_2", self.bio(story_width="282"))
            self.assertIn("wikidata_awards_1", self.bio(story_width="10"))
            # the line cut to one line at a word, as Based on
            line = self.bio(based_on_font="description_l", based_on_width="300")
            self.assertEqual(line["wikidata_members"], "Guy-Manuel de Homem-Christo...")
            # no band width: the line alone
            self.assertEqual(self.bio().keys(), {"wikidata_members"})
        # a person or character: its memberships (none here), never members
        for kind in ("Person", "character"):
            self.assertNotIn("wikidata_members", self.bio(kind))
        # a group's memberships and a person's members aren't shown
        self.entities |= {
            "Q917": item(
                "Q917",
                "Singer",
                P434=["m-917"],
                P463=["Q918", "Q919", "Q924"],
                P527=["Q471656"],
                P737=["Q921", "Q922", "Q923"],
            ),
            "Q918": item("Q918", "N.E.R.D"),
            "Q919": item("Q919", "The Neptunes"),
            "Q924": item("Q924", "Club"),
            "Q921": item("Q921", "Stevie Wonder"),
            "Q922": item("Q922", ""),  # unlabelled: left out
            "Q923": item("Q923", "Prince"),
        }
        wd.details(("artist", "m-917"), ALIVE)
        self.assertEqual(self.asked[-1].split()[-1].count("Q923"), 0)  # BIO asked
        with patch_areas(artist_identity=lambda *a: ("", "m-917")):
            with patch_areas(skin_metric=lambda name: TenWide):
                self.assertEqual(
                    self.bio("Person", story_width="1480"),
                    {
                        "wikidata_member_of": "N.E.R.D, The Neptunes and Club",
                        "wikidata_influences_1": "Stevie Wonder",
                    },
                )
                self.assertEqual(self.bio("Group").keys(), {"wikidata_members"})
        # more than LISTED: the six labelled, by commas alone, so never read as whole
        clubs = [f"Q93{n}" for n in range(wd.LISTED + 1)]
        self.entities |= {
            "Q925": item("Q925", "Joiner", P434=["m-925"], P463=clubs),
            **{qid: item(qid, f"Club {qid[-1]}") for qid in clubs},
        }
        wd.details(("artist", "m-925"), ALIVE)
        with patch_areas(artist_identity=lambda *a: ("", "m-925")):
            self.assertEqual(
                self.bio("Person")["wikidata_member_of"],
                "Club 0, Club 1, Club 2, Club 3, Club 4, Club 5",
            )

    def band_info(self, dbtype, band):
        """story_info's destinations for a band's chips, as the metadata serve finds
        them."""
        params = {"info": "metadata", "target": "item", "type": dbtype, "id": "4"}
        plugin = handlers.PluginHandlers(params | {"wikidata": "true"}, again=None)
        return plugin._band_info(band)

    def test_story_info_artists(self):
        # an artist's influences: their MusicBrainz ids, kept with its details
        self.entities |= {
            "Q917": item("Q917", "Singer", P434=["m-917"], P737=["Q921", "Q923"]),
            "Q921": item("Q921", "Stevie Wonder", P434=["m-921"]),
            "Q923": item("Q923", "Prince"),
        }
        found = wd.details(("artist", "m-917"), ALIVE)
        self.assertEqual(self.asked[-1], "labels|claims Q921|Q923")
        self.assertEqual(found["influence_mbids"], {"Stevie Wonder": "m-921"})
        band = {
            "wikidata_influences_1": "Stevie Wonder",
            "wikidata_influences_2": "Prince",
            "wikidata_influences_caption_wide": "true",
            "wikidata_awards_1": "Grammy Award",  # not an artist's column: nothing
        }
        self.artists = [
            {
                "artistid": 21,
                "artist": "Stevie Wonder",
                "musicbrainzartistid": ["m-921"],
            },
            {"artistid": 22, "artist": "Stevie Wonder", "musicbrainzartistid": [""]},
            {"artistid": 30, "artist": "PRINCE", "musicbrainzartistid": [""]},
            {"artistid": 31, "artist": "Prince", "musicbrainzartistid": [""]},
        ]
        identity = patch_areas(artist_identity=lambda *a: ("", "m-917"))
        with identity:
            # its own id first, then the name exactly
            self.assertEqual(
                self.band_info("artist", band),
                {
                    "wikidata_influences_1_dbtype": "artist",
                    "wikidata_influences_1_dbid": "21",
                    "wikidata_influences_2_dbtype": "artist",
                    "wikidata_influences_2_dbid": "31",
                },
            )
            (call,) = self.artist_calls
            self.assertEqual(
                sorted(call["filter"]["value"]), ["Prince", "Stevie Wonder"]
            )
            # any role: a song's lyricist may have no songs of their own
            self.assertEqual(
                (call["allroles"], call["albumartistsonly"], call["properties"]),
                (True, False, ["musicbrainzartistid"]),
            )
            # an untagged one of the name stands in for its id; one tagged with
            # another's never does; two of the name are none
            self.artists[0]["musicbrainzartistid"] = ["m-999"]
            self.artists.append(
                {"artistid": 32, "artist": "Prince", "musicbrainzartistid": [""]}
            )
            self.assertEqual(
                self.band_info("artist", band),
                {
                    "wikidata_influences_1_dbtype": "artist",
                    "wikidata_influences_1_dbid": "22",
                },
            )
            del self.artists[1]
            self.assertEqual(self.band_info("artist", band), {})
        # a song's lyricists and producers: by name alone (no Wikidata look-up)
        self.artists = [
            {"artistid": 40, "artist": "Kevin Parker", "musicbrainzartistid": [""]}
        ]
        song = {"wikidata_lyricist_1": "Kevin Parker", "wikidata_producer_1": "Nobody"}
        self.assertEqual(
            self.band_info("song", song),
            {"wikidata_lyricist_1_dbtype": "artist", "wikidata_lyricist_1_dbid": "40"},
        )
        # no artist's chip: nothing asked
        self.artist_calls.clear()
        self.assertEqual(self.band_info("album", {"wikidata_mood_1": "Moody"}), {})
        self.assertEqual(self.artist_calls, [])

    def test_story_info_set(self):
        # a film's Part of: its own set, while it has one
        band = {"wikidata_part_of_1": "Dune Collection"}
        self.labels["ListItem.SetId"] = "12"
        self.assertEqual(
            self.band_info("movie", band),
            {"wikidata_part_of_1_dbtype": "set", "wikidata_part_of_1_dbid": "12"},
        )
        self.assertEqual(self.band_info("movie", {"wikidata_set_in_1": "Arrakis"}), {})
        self.labels["ListItem.SetId"] = ""
        self.assertEqual(self.band_info("movie", band), {})
        self.assertEqual(self.artist_calls, [])

    def test_the_biography_band_is_opt_in(self):
        # wikidata=true and the story band's params without story_bio: nothing new
        self.daft_punk_bio()
        wd.details(("artist", DAFT_PUNK), ALIVE)
        with patch_areas(skin_metric=lambda name: TenWide):
            self.assertEqual(self.bio(story_bio="", story_width="1480"), {})
            served = self.served("artist", None)
        self.assertEqual(served.keys(), {"wikidata_labels", "wikidata_place"})

    def about(self, dbtype, width="1480", **params):
        """An album's or song's About band, as its metadata serve fits it."""
        params = {
            "info": "metadata",
            "target": "item",
            "type": dbtype,
            "id": "4",
            "story_bio": "true",
            "story_chip_font": "meta",
            "story_chip_gap": "15",
            "story_chip_padding": "12",
            "story_gap": "60",
            "story_width": width,
            "wikidata": "true",
        } | params
        plugin = handlers.PluginHandlers(params, again=None)
        album = {"musicbrainzreleasegroupid": "rg-940"} | self.dates
        with (
            patch_areas(skin_metric=lambda name: TenWide),
            patch_areas(library_details=lambda *a: album),
        ):
            return plugin._bio(dbtype, plugin._about())

    def test_the_about_band(self):
        self.entities |= AWARDED
        wd.details(("album", "rg-940"), ALIVE)
        self.dates = {"originaldate": "1984-10-16", "releasedate": "2026-12-01"}
        self.labels |= {
            "ListItem.OriginalDate": "16/10/1984",
            "ListItem.Mood": "Late-night / Moody / Dark",
            "ListItem.Property(album_theme)": "Night driving",
        }
        # an album's: a chip a value, BIO a column; 124 + 213 + 154 + 313 and
        # three gaps of 60 is 984 (no Discs column since Ash, 1 Dec)
        album = {
            "wikidata_original_date_1": "16/10/1984",
            "wikidata_mood_1": "Late-night",
            "wikidata_mood_2": "Moody",
            "wikidata_theme_1": "Night driving",
            "wikidata_awards_1": "Grammy Award",
            "wikidata_awards_2": "Mercury Prize",
        }
        self.assertEqual(self.about("album", "984"), album)
        fitted = self.about("album", "983")  # the last column goes first
        self.assertEqual(
            fitted.keys(), album.keys() - {"wikidata_awards_1", "wikidata_awards_2"}
        )
        self.assertNotIn("wikidata_awards_1", self.about("album", wikidata=""))
        self.setting = False  # the helper's Wikidata setting off: no awards either
        self.assertNotIn("wikidata_awards_1", self.about("album"))
        self.setting = True
        self.assertEqual(self.about("album", story_bio=""), {})  # opt-in
        # story_scroll: nothing cut however narrow, and flagged
        scrolled = self.about("album", "100", story_scroll="true")
        self.assertEqual(scrolled, album | {"wikidata_band_overflow": "true"})

    def test_the_original_date(self):
        # shown where it isn't the release date, as precisely as both are stored
        self.labels["ListItem.OriginalDate"] = "1984"  # Kodi localises a full date
        for original, released, shown in (
            ("1984", "1984-10-16", False),  # a year: Picard's originalyear
            ("1984-10", "1984-10-16", False),
            ("1984-10-16", "1984", False),
            ("1984-10-16", "1984-10-16", False),
            ("1984", "2011-05-02", True),  # a reissue
            ("1984-10-16", "1984-10-17", True),
            ("1984", "", True),  # no release date: the original is the only date
            ("", "1984-10-16", False),
        ):
            self.dates = {"originaldate": original, "releasedate": released}
            about = self.about("album")
            self.assertIs("wikidata_original_date_1" in about, shown, original)
        self.assertEqual(about, {})  # none: no chip
        # a song's: its lyricists, producers and mood (no BPM or arranger since
        # Ash, 1 Dec); no Wikidata look-up, so no awards
        self.labels |= {
            "ListItem.Property(Role.Lyricist)": "Kevin Parker",
            "ListItem.Property(Role.Producer)": "Gaspard Augé / Xavier de Rosnay",
            "ListItem.BPM": "118",
            "ListItem.Mood": "Euphoric",
        }
        self.assertEqual(
            self.about("song"),
            {
                "wikidata_lyricist_1": "Kevin Parker",
                "wikidata_producer_1": "Gaspard Augé",
                "wikidata_producer_2": "Xavier de Rosnay",
                "wikidata_mood_1": "Euphoric",
            },
        )

    def test_the_chip_width(self):
        params = {"info": "metadata", "target": "item", "type": "movie", "id": "4"}
        params |= {"story_chip_font": "meta", "story_chip_padding": "12"}
        width = lambda **more: handlers.PluginHandlers(
            params | more, again=None
        )._chip_width("story_chip_")
        with patch_areas(skin_metric=lambda name: Capitals):
            self.assertEqual(width()("Paris"), 60 + 24)  # as written: upper off
            self.assertEqual(width(story_chip_upper="true")("Paris"), 100 + 24)
            self.assertEqual(
                width(story_chip_upper="true", story_chip_max="100")("Paris"), 100
            )
        with patch_areas(skin_metric=lambda name: None):
            self.assertIsNone(width())  # no such font

    def test_created_by_while_tmdb_is_asked(self):
        # a show's first serve, TMDb asked aside: Writer is empty, Wikidata's stand
        # in; TMDb's landing serves again with its creators (the skin's grid dips)
        self.entities |= CREATED
        wd.details(("tvshow", "920", ""), ALIVE)
        self.labels["ListItem.UniqueID(tmdb)"] = "920"
        for target, name, value in (
            (sys.modules["xbmc"], "executeJSONRPC", lambda request: "{}"),
            *area_patches("set_items", lambda items, **kwargs: items),
            (metadata, "infolabel", lambda path: ""),
        ):
            self.enterContext(mock.patch.object(target, name, value))
        handler = object.__new__(handlers.PluginHandlers)
        handler.params = {"enrich_with_tmdb": "true", "wikidata": "true"}
        handler.item, handler.dbid, handler.dialog = False, "7", False
        handler.dbtype, handler.target_item, handler.again = "tvshow", "ListItem", None
        handler._guard = lambda: mock.Mock(alive=lambda: True)
        handler._apply_truncated_label = lambda *args, **kwargs: None
        handler._get_tmdb_item = lambda **kwargs: ({}, True)
        (item,) = handler.metadata()
        self.assertEqual(item["properties"]["tmdb_pending"], "true")
        self.assertEqual(
            item["properties"]["wikidata_created_by"], "Jane Doe / John Roe"
        )
        landed = {"Writers": ["Will Smith"], "properties": {}}
        handler._get_tmdb_item = lambda **kwargs: (landed, False)
        (item,) = handler.metadata()
        self.assertEqual(item["Writers"], ["Will Smith"])
        self.assertNotIn("wikidata_created_by", item["properties"])

    def metadata(self, dbtype, tmdb, **params):
        """metadata()'s served item, TMDb's entry stubbed, the read's kwargs kept."""
        for target, name, value in (
            (sys.modules["xbmc"], "executeJSONRPC", self.rpc),
            *area_patches("set_items", lambda items, **kwargs: items),
            (metadata, "infolabel", lambda path: ""),
            *area_patches("skin_metric", lambda name: TenWide if name else None),
            *area_patches("convertLanguage", lambda code, form: {"ko": "Korean"}[code]),
        ):
            self.enterContext(mock.patch.object(target, name, value))
        handler = object.__new__(handlers.PluginHandlers)
        handler.params = {
            "wikidata": "true",
            "story_chip_font": "meta",
            "story_scroll": "true",
            "story_width": "1480",
        } | params
        handler.item, handler.dbid, handler.dialog = False, "4", False
        handler.dbtype, handler.target_item, handler.again = dbtype, "ListItem", None
        handler._guard = lambda: mock.Mock(alive=lambda: True)
        handler._apply_truncated_label = lambda *args, **kwargs: None
        self.tmdb_reads = []
        handler._get_tmdb_item = lambda **kwargs: self.tmdb_reads.append(kwargs) or tmdb
        (item,) = handler.metadata()
        return item["properties"]

    def test_the_original_language(self):
        # original_language=true (N260): TMDb's, by Kodi's English name, as the
        # story band's last column; a film's entry read aside, its landing masked
        self.entities |= OPPENHEIMER
        wd.details(("movie", "872585", ""), ALIVE)
        self.labels["ListItem.UniqueID(tmdb)"] = "872585"
        korean = {"properties": {"tmdb_original_language": "ko"}}
        served = self.metadata("movie", (korean, True), original_language="true")
        self.assertEqual(served["wikidata_original_language_1"], "Korean")
        self.assertEqual(served["tmdb_pending"], "true")
        read = {"append_artwork": False, "aside": None, "show": False, "masked": True}
        self.assertEqual(self.tmdb_reads, [read])
        served = self.metadata("movie", (korean, False), original_language="true")
        self.assertNotIn("tmdb_pending", served)
        # English, TMDb off, an entry kept before this: no chip
        for entry in ({"properties": {"tmdb_original_language": "en"}}, None, {}):
            served = self.metadata("movie", (entry, False), original_language="true")
            self.assertNotIn("wikidata_original_language_1", served)
        # TMDb's own cn, Cantonese, which Kodi can't name (review)
        cantonese = {"properties": {"tmdb_original_language": "cn"}}
        served = self.metadata("movie", (cantonese, False), original_language="true")
        self.assertEqual(served["wikidata_original_language_1"], "Cantonese")
        # TMDb's field, kept on a film's and a show's entry
        from resources.lib.apis.tmdb import fields, transform

        for kind in ("movie", "tvshow"):
            self.assertIn("original_language", fields.TMDB_PROPERTIES[kind]["fields"])
        entry = transform._build_tmdb_canonical_item({"original_language": "ko"}, "en")
        self.assertEqual(entry["properties"], {"tmdb_original_language": "ko"})
        # opt-in, and the band's: no read without it, or with Wikidata off
        served = self.metadata("movie", (korean, True))
        self.assertNotIn("wikidata_original_language_1", served)
        self.assertEqual(self.tmdb_reads, [])
        self.setting = False
        self.metadata("movie", (korean, True), original_language="true")
        self.assertEqual(self.tmdb_reads, [])
        self.setting = True
        # ... or with no band (review 2): nothing read, nothing pending
        served = self.metadata(
            "episode", (korean, True), original_language="true", story_width=""
        )
        self.assertEqual(self.tmdb_reads, [])
        self.assertNotIn("tmdb_pending", served)
        # ... or with no chip font, as the band needs (M494)
        served = self.metadata(
            "movie", (korean, True), original_language="true", story_chip_font=""
        )
        self.assertEqual(self.tmdb_reads, [])
        self.assertNotIn("tmdb_pending", served)
        # a show reads its entry once, for enrich_with_tmdb
        self.labels["ListItem.UniqueID(tmdb)"] = "95480"
        wd.details(SLOW_HORSES, ALIVE)
        served = self.metadata(
            "tvshow", (korean, True), enrich_with_tmdb="true", original_language="true"
        )
        self.assertEqual(served["wikidata_original_language_1"], "Korean")
        self.assertEqual(len(self.tmdb_reads), 1)
        self.assertIs(self.tmdb_reads[0]["masked"], True)  # told on any answer (M494)
        # a film's enrich_with_tmdb read with no band masks nothing: news alone tells
        self.labels["ListItem.UniqueID(tmdb)"] = "872585"
        served = self.metadata("movie", (korean, True), enrich_with_tmdb="true")
        self.assertNotIn("tmdb_pending", served)
        self.assertIs(self.tmdb_reads[0]["masked"], False)
        # after Filmed in, cut before it; a chip toward Part of's rule
        self.assertEqual(
            wd.COLUMNS[wd.COLUMNS.index("filmed_in") + 1], "original_language"
        )
        self.assertLess(
            wd.DROPS.index(("original_language", 0)), wd.DROPS.index(("filmed_in", 0))
        )
        columns = wd.story_chips({"places": ["Seoul"]}, "Film", 0, "Set", "Korean")
        self.assertEqual(columns["original_language"], ["Korean"])
        self.assertEqual(columns["part_of"], [])

    def test_a_seasons_and_episodes_band_is_its_shows(self):
        # N260: a season's or episode's Plot band is its show's, by the show's ids,
        # title and year; nothing else of the show's details
        self.entities |= CREATED
        wd.details(("tvshow", "920", ""), ALIVE)
        band = {"story_chip_font": "meta", "story_width": "1480"}
        with patch_areas(skin_metric=lambda name: TenWide):
            self.labels["ListItem.UniqueID(tmdb)"] = "920"
            show = self.served("tvshow", None, title="Show", **band)
            self.labels["ListItem.UniqueID(tmdb)"] = ""
            self.labels["ListItem.TvShowDBID"] = "7"  # Show 920's library id
            self.assertEqual(show["wikidata_set_in_1"], "London")
            # TMDb names the show's creators: the band still, read by its show's ids
            season = self.served("season", None, writers=["Will Smith"], **band)
            self.assertEqual(season, {"wikidata_set_in_1": "London"})
            episode = self.served("episode", None, title="Pilot", **band)
            self.assertEqual(episode, {"wikidata_set_in_1": "London"})
            # no band: nothing read or asked aside, nothing pending (review)
            ApiCacheHandler().clear("wikidata:%")
            asker = mock.Mock(current=lambda: True)
            details = mock.MagicMock()
            with patch_areas(library_details=details):
                self.assertEqual(self.served("episode", asker), {})
            details.assert_not_called()
            self.assertEqual(list(wd.ASIDES.queue), [])
            wd.details(("tvshow", "920", ""), ALIVE)
        # the show's title and year, not the season's or episode's
        plugin = handlers.PluginHandlers(
            {"info": "metadata", "target": "item", "type": "episode", "id": "4"},
            again=None,
        )
        self.assertEqual(plugin._show["title"], "Show")
        self.assertEqual(plugin._show["year"], 2016)
        # its original language is the show's entry's (show=True)
        self.labels["ListItem.TvShowDBID"] = "7"
        korean = {"properties": {"tmdb_original_language": "ko"}}
        served = self.metadata("episode", (korean, True), original_language="true")
        self.assertEqual(served["wikidata_original_language_1"], "Korean")
        self.assertEqual(served["tmdb_pending"], "true")
        read = {"append_artwork": False, "aside": None, "show": True, "masked": True}
        self.assertEqual(self.tmdb_reads, [read])
        served = self.metadata(
            "season", (korean, False), show_creators="true", original_language="true"
        )
        self.assertEqual(served["wikidata_original_language_1"], "Korean")
        self.assertEqual(len(self.tmdb_reads), 1)  # the show's, read once


class BandTest(unittest.TestCase):
    """The story band's choices (the coverage fetch's cases) and its fitting."""

    def test_times_by_label(self):
        for label, rank, years in (
            ("1940", 0, range(1940, 1941)),
            ("1940s", 1, range(1940, 1950)),
            ("20th century", 2, range(0)),
            ("1st century", 2, range(0)),
            ("20. century", 2, range(0)),
            ("XX Century", 2, range(0)),
            ("World War II", -1, range(0)),
            ("1940s Britain", -1, range(0)),  # a label holding a time is named
            ("194", -1, range(0)),
        ):
            self.assertEqual(wd._time(label), (rank, years), label)

    def chips(self, title="Film", year=0, collection="", **found):
        return wd.story_chips(found, title, year, collection)

    def test_period(self):
        # a named period first, then a year, a decade, a century; Wikidata's order
        for periods, shown in (
            (["20th century", "World War II", "1940s"], "World War II"),  # Oppenheimer
            (["20th century", "1940s"], "1940s"),
            (["1980s", "20th century"], "1980s"),  # The Thing
            (["1991", "1981"], "1991"),  # Harry Potter
            (["18th century"], "18th century"),  # a century alone
            (["interwar period", "1930s"], "interwar period"),
        ):
            self.assertEqual(self.chips(periods=periods)["period"], [shown], periods)
        self.assertEqual(self.chips()["period"], [])

    def test_the_period_near_its_release(self):
        # The Thing (1982) in the 1980s, Amélie (2001) in the 1990s: their own time
        for period, year, shown in (
            ("1980s", 1982, False),
            ("1990s", 2001, False),
            ("1990s", 2005, True),
            ("2005", 2005, False),  # It's Always Sunny
            ("2003", 2023, True),
            ("20th century", 1995, True),  # a century never hides
            ("World War II", 1945, True),  # nor a named period
            ("1980s", 0, True),  # no year
        ):
            columns = self.chips(year=year, periods=[period])
            self.assertEqual(columns["period"], [period] * shown, (period, year))
        # the near ones go before the choice: the finer 2023 yields to the 1940s
        columns = self.chips(year=2023, periods=["2023", "1940s"])
        self.assertEqual(columns["period"], ["1940s"])

    def test_about(self):
        # what the title names goes (Peaky Blinders' gang), word by word; three
        about = ["Peaky Blinders", "art", "crime", "family", "war"]
        columns = self.chips("Peaky Blinders", about=about)
        self.assertEqual(columns["about"], ["art", "crime", "family"])
        self.assertEqual(self.chips("Smart People", about=["art"])["about"], ["art"])
        # and a subject holding the title, case aside: Oppenheimer's own name and
        # hearing go, its trial stays
        about = [
            "J. Robert Oppenheimer",
            "McCarthyism",
            "trial",
            "Oppenheimer security hearing",
        ]
        columns = self.chips("OPPENHEIMER", about=about)
        self.assertEqual(columns["about"], ["McCarthyism", "trial"])
        # "Oppenheim" is no word of "Oppenheimer"
        self.assertEqual(self.chips("Oppenheim", about=about)["about"], about[:3])
        # a time goes (The Virgin Suicides' 1970s); a taxon stays (Brave's bear)
        about = ["suicide", "1970s", "20th century", "1975", "bear"]
        self.assertEqual(self.chips(about=about)["about"], ["suicide", "bear"])

    def test_universe(self):
        for title, collection, universe, shown in (
            ("A Knight of the Seven Kingdoms", "", "World of Ice and Fire", True),
            ("Despicable Me 4", "", "Despicable Me universe", False),  # held
            ("Minions", "Despicable Me Collection", "Despicable Me universe", False),
            ("Westworld", "", "Westworld", False),
            ("Dune", "", "The Dune Saga", False),  # holds the title
            ("Coco", "Pixar Collection", "Universe", True),  # nothing but generic
        ):
            columns = self.chips(title, 0, collection, universe=universe)
            self.assertEqual(columns["universe"], [universe] * shown, title)

    def test_part_of(self):
        # only on a band of one chip or none
        self.assertEqual(self.chips(collection="Set")["part_of"], ["Set"])
        self.assertEqual(
            self.chips(collection="Set", places=["London"])["part_of"], ["Set"]
        )
        both = self.chips(collection="Set", places=["London"], about=["spies"])
        self.assertEqual(both["part_of"], [])
        self.assertEqual(self.chips()["part_of"], [])
        # a filming location counts as a chip (N260)
        filmed = self.chips(collection="Set", places=["London"], filmed_in=["Leeds"])
        self.assertEqual(filmed["part_of"], [])
        # kept before the band: nothing of it
        self.assertEqual(self.chips(), dict.fromkeys(self.KEYS, []))

    def test_filmed_in(self):
        # where it was filmed (P915, N260), none a place it's set in
        filmed = ["London", "Bristol"]
        self.assertEqual(self.chips(filmed_in=filmed)["filmed_in"], filmed)
        columns = self.chips(places=["London"], filmed_in=filmed)
        self.assertEqual(columns["filmed_in"], ["Bristol"])
        # drawn after Part of, and cut before the older columns while it overflows
        self.assertEqual(wd.COLUMNS[wd.COLUMNS.index("part_of") + 1], "filmed_in")
        self.assertLess(
            wd.DROPS.index(("filmed_in", 0)), wd.DROPS.index(("universe", 0))
        )
        band = {"places": ["Rome"], "filmed_in": ["Bristol"]}
        self.assertEqual(
            self.fit(1480, **band),
            {"wikidata_set_in_1": "Rome", "wikidata_filmed_in_1": "Bristol"},
        )
        self.assertEqual(self.fit(100, **band), {"wikidata_set_in_1": "Rome"})

    def test_major_awards_first(self):
        # MAJOR's order, then Wikidata's
        for awards, shown in (
            (  # Dune (2021)
                [
                    "Washington D.C. Area Film Critics Association Award for Best Score",
                    "Hollywood Music in Media Award for Best Original Score",
                    "Academy Award for Best Original Score",
                    "BAFTA Award for Best Sound",
                    "Golden Globe Award for Best Original Score",
                ],
                ["Academy Award", "Golden Globe Award"],
            ),
            (  # Breaking Bad
                ["Satellite Award for Best Actor", "Primetime Emmy Award for Editing"],
                ["Primetime Emmy Award", "Satellite Award"],
            ),
            (["Saturn Award", "Hugo Award"], ["Saturn Award", "Hugo Award"]),
        ):
            self.assertEqual(self.chips(awards=awards)["awards"], shown)

    def test_music_awards_first(self):
        for awards, shown in (
            (
                [
                    "Q Award for Best Track",
                    "MTV Europe Music Award for Best Song",
                    "Mercury Prize",
                    "Brit Award for British Group",
                ],
                ["Brit Award", "Mercury Prize"],
            ),
            (  # an Oscar still shows ahead of a Brit
                ["Brit Awards", "Academy Award for Best Song", "Grammy Award"],
                ["Grammy Award", "Academy Award"],
            ),
        ):
            self.assertEqual(wd.leading_awards(awards, wd.MUSIC_MAJOR)[:2], shown)

    def test_awards(self):
        # a film's or show's awards by family, BIO of them, the band's last column
        # and first cut (N260); a chip toward Part of's rule
        awards = [
            "Academy Award for Best Picture",
            "Academy Award for Best Director",
            "BAFTA Award for Best Film",
        ]
        columns = self.chips(collection="Set", awards=awards)
        self.assertEqual(columns["awards"], ["Academy Award", "BAFTA Award"])
        self.assertEqual(columns["part_of"], [])
        self.assertEqual((wd.COLUMNS[-1], wd.DROPS[0]), ("awards", ("awards", 0)))
        band = {"places": ["Rome"], "awards": ["Academy Award"]}
        self.assertEqual(
            self.fit(1480, **band),
            {"wikidata_set_in_1": "Rome", "wikidata_awards_1": "Academy Award"},
        )
        self.assertEqual(self.fit(200, **band), {"wikidata_set_in_1": "Rome"})

    # story_chips' columns: Set in's places and period, then the band's own
    KEYS = ("places", "period", *wd.COLUMNS[1:])

    def fit(self, width, captions=None, **columns):
        chip = lambda name: 10 * len(name) + 24
        empty = dict.fromkeys(self.KEYS, [])
        return wd.fit_band(empty | columns, chip, width, (60, 15), captions or {})

    def test_a_caption_wider_than_its_chips(self):
        # Universe's caption at 200 outweighs its 104 chip: 173 + 60 + 200 = 433
        band = {"places": ["London"], "period": ["1940s"], "universe": ["Universe"]}
        caption = {"universe": 200}
        fitted = self.fit(433, caption, **band)
        self.assertEqual(len(fitted), 4)  # three chips, Universe's caption wide
        self.assertEqual(fitted["wikidata_universe_caption_wide"], "true")
        self.assertNotIn("wikidata_universe_1", self.fit(432, caption, **band))
        self.assertEqual(len(self.fit(432, **band)), 3)  # chips alone: 337
        # a caption no wider than its chips (Set in's 173) flags nothing
        self.assertEqual(len(self.fit(433, {"set_in": 173}, **band)), 3)
        # a dropped column's caption counts no more, nor flags
        self.assertEqual(len(self.fit(200, {"about": 900}, places=["London"])), 1)

    def test_the_drop_order(self):
        # chips 10 a character and 24, 15 apart; columns 60 apart. Set in: two
        # places and a period, 254 + 114 + 144 + 30; About 3 x 74 + 30; Universe 104
        band = {
            "places": ["University of Cambridge", "Project Y"],
            "period": ["World War II"],
            "about": ["trial", "crime", "drama"],
            "universe": ["Universe"],
        }
        full = 542 + 60 + 252 + 60 + 104
        self.assertEqual(len(self.fit(full, **band)), 7)
        for name, width, left in (
            ("wikidata_universe_1", full - 1, 6),  # 854 left
            ("wikidata_about_3", 853, 5),  # 765
            ("wikidata_about_2", 764, 4),  # 676
            ("wikidata_about_1", 675, 3),  # 542
            ("wikidata_set_in_3", 541, 2),  # the second place: 413
            ("wikidata_set_in_2", 412, 1),  # the period: 254
        ):
            fitted = self.fit(width, **band)
            self.assertNotIn(name, fitted, width)
            self.assertEqual(len(fitted), left, width)
        self.assertEqual(
            self.fit(412, **band), {"wikidata_set_in_1": "University of Cambridge"}
        )
        self.assertEqual(
            self.fit(542 - 1, **band),
            {
                "wikidata_set_in_1": "University of Cambridge",
                "wikidata_set_in_2": "World War II",
            },
        )
        # the first place stays, however narrow, flagged as still overflowing;
        # part_of is never dropped
        self.assertEqual(
            self.fit(10, **band),
            {
                "wikidata_band_overflow": "true",
                "wikidata_set_in_1": "University of Cambridge",
            },
        )
        self.assertEqual(self.fit(10, part_of=["Set"])["wikidata_part_of_1"], "Set")
        self.assertEqual(self.fit(1480), {})

    def test_the_biography_drop_order(self):
        # a painter's band, BIO chips a column, no count: Known for 2 x 74 + 15,
        # Genre 2 x 74 + 15, Worked in 74 + 15 + 104; columns 60 apart
        chip = lambda name: 10 * len(name) + 24
        found = {
            "known_for": ["works", "seven", "third"],
            "genre": ["genre", "style"],
            "worked_in": ["Paris", "Mainland"],
        }
        bio = lambda width, captions={}: wd.bio_band(
            "painter", found, chip, width, (60, 15), captions
        )
        full = 163 + 60 + 163 + 60 + 193
        self.assertEqual(len(bio(full)), 6)
        self.assertNotIn("wikidata_known_for_3", bio(full))
        for name, width, left in (
            ("wikidata_worked_in_1", full - 1, 4),  # the last column first: 386
            ("wikidata_genre_2", 385, 3),  # then trailing chips: 297
            ("wikidata_genre_1", 296, 2),  # 163
            ("wikidata_known_for_2", 162, 1),  # 74
        ):
            fitted = bio(width)
            self.assertNotIn(name, fitted, width)
            self.assertEqual(len(fitted), left, width)
        # never none, and flagged while it still overflows
        self.assertEqual(
            bio(10),
            {"wikidata_band_overflow": "true", "wikidata_known_for_1": "works"},
        )
        self.assertTrue(all("+" not in chip for chip in bio(full).values()))
        # a band that scrolls cuts nothing and says it overflows
        scrolled = wd.bio_band("painter", found, chip, 10, (60, 15), {}, scroll=True)
        self.assertEqual(len(scrolled), 7)  # six chips and the flag
        self.assertEqual(scrolled["wikidata_band_overflow"], "true")
        self.assertNotIn("wikidata_band_overflow", bio(full))
        # a caption wider than its column's chips counts: Genre's 300 drops Worked in
        captioned = bio(full, {"genre": 300})
        self.assertNotIn("wikidata_worked_in_1", captioned)
        # ... and is flagged for the skin to lay out at its caption's width (N227)
        self.assertEqual(captioned["wikidata_genre_caption_wide"], "true")
        self.assertNotIn("wikidata_known_for_caption_wide", captioned)
        # an artist's: Awards, then Influenced by, which goes first
        artist = {"awards": ["award", "prize", "medal"], "influences": ["Prince"]}
        fitted = wd.bio_band("artist", artist, chip, 300, (60, 15), {})
        self.assertEqual(
            fitted, {"wikidata_awards_1": "award", "wikidata_awards_2": "prize"}
        )
        self.assertEqual(wd.bio_band("artist", {}, chip, 1480, (60, 15), {}), {})

    def test_the_song_band_cuts_a_lyricist_last(self):
        # two long lyricists (2 x 524 + 15) beside a producer 124, columns 60
        # apart: 1247, past 1200 once every other cut is made. No arranger or BPM
        # column (Ash, 1 Dec)
        chip = lambda name: 10 * len(name) + 24
        found = {
            "lyricist": ["x" * 50, "y" * 50],
            "arranger": ["Quincy Jones"],
            "producer": ["Rick Rubin"],
            "bpm": ["118"],
        }
        fitted = wd.bio_band("song", found, chip, 1200, (60, 15), {})
        self.assertEqual(fitted.keys(), {"wikidata_lyricist_1", "wikidata_producer_1"})
        self.assertEqual(len(wd.bio_band("song", found, chip, 1247, (60, 15), {})), 3)

    def test_music_awards_major_first(self):
        # the Grammys, then a film's major ones, then Wikidata's order; details kept
        # by an older helper too, as the order is made on each serve
        chip = lambda name: 10 * len(name) + 24
        awards = [
            "Echo Music Prize",
            "Polar Music Prize",
            "Academy Award for Best Original Song",
            "Grammy Award for Album of the Year",
            "Grammy Award for Best New Artist",
        ]
        for awarded, shown in (
            (awards, ["Grammy Award", "Academy Award"]),
            (awards[:3], ["Academy Award", "Echo Music Prize"]),
            (awards[:2], ["Echo Music Prize", "Polar Music Prize"]),
        ):
            for kind in ("artist", "album"):
                found = {"awards": awarded}
                band = wd.bio_band(kind, found, chip, 1480, (60, 15), {})
                self.assertEqual([*band.values()], shown)

    def test_joined(self):
        self.assertEqual(wd.joined([]), "")
        self.assertEqual(wd.joined(["Royal Academy of Arts"]), "Royal Academy of Arts")
        self.assertEqual(wd.joined(["A", "B"]), "A and B")
        self.assertEqual(wd.joined(["A", "B", "C"]), "A, B and C")
        self.assertEqual(wd.joined(["A", "B", "C"], cut=True), "A, B, C")  # not whole


class HeadingTest(unittest.TestCase):
    """heading_lines, set_name, artist_years and story_info's gate on the metadata
    serve."""

    def setUp(self):
        self.labels = {}
        for target, name, value in (
            *area_patches("infolabel", lambda label: self.labels.get(label, "")),
            *area_patches("set_items", lambda items, **kwargs: items),
            (metadata, "infolabel", lambda label: self.labels.get(label, "")),
            (
                metadata,
                "get_infolabels",
                label_reads(lambda path: self.labels.get(path, "")),
            ),
            (sys.modules["xbmc"], "executeJSONRPC", lambda request: "{}"),
            *area_patches("skin_metric", lambda name: TenWide),
        ):
            self.enterContext(mock.patch.object(target, name, value, create=True))

    def served(self, dbtype, **params):
        handler = object.__new__(handlers.PluginHandlers)
        handler.params = params
        handler.item, handler.dbid, handler.dialog = False, "7", False
        handler.dbtype, handler.target_item, handler.again = dbtype, "ListItem", None
        handler._guard = lambda: mock.Mock(alive=lambda: True)
        handler._apply_truncated_label = lambda *args, **kwargs: None
        return handler.metadata()[0]["properties"]

    def test_story_info_is_opt_in(self):
        found = {"wikidata_part_of_1_dbid": "12"}
        with mock.patch.object(
            handlers.PluginHandlers, "_band_info", lambda self, properties: found
        ):
            self.assertIn(
                "wikidata_part_of_1_dbid", self.served("movie", story_info="true")
            )
            self.assertNotIn("wikidata_part_of_1_dbid", self.served("movie"))

    def test_heading_lines(self):
        # 10 a character: the tagline, else the title, in two lines at most
        heading = {"heading_font": "title_wide_xl", "heading_width": "100"}
        self.labels["ListItem.Title"] = "Slow Horses"
        self.assertEqual(self.served("tvshow", **heading)["heading_lines"], "2")
        self.labels["ListItem.Title"] = "Oppenheimer"  # 110: a word wider than a line
        self.assertEqual(self.served("movie", **heading)["heading_lines"], "2")
        self.labels["ListItem.Tagline"] = "The world forever changes."
        self.assertEqual(self.served("movie", **heading)["heading_lines"], "2")
        self.labels["ListItem.Tagline"] = "Short."
        self.assertEqual(self.served("movie", **heading)["heading_lines"], "1")
        self.labels |= {"ListItem.Tagline": "", "ListItem.Title": ""}
        self.assertNotIn("heading_lines", self.served("movie", **heading))  # no "0"
        self.assertNotIn("heading_lines", self.served("movie"))
        self.assertNotIn("heading_lines", self.served("movie", heading_font="x"))
        with patch_areas(skin_metric=lambda name: None):
            self.assertNotIn("heading_lines", self.served("movie", **heading))
        # an artist has no title (Kodi sets none on its tag): its label, its name
        self.labels["ListItem.Label"] = "Daft"
        self.assertEqual(self.served("artist", **heading)["heading_lines"], "1")
        self.labels["ListItem.Label"] = "Thirty Seconds to Mars"
        self.assertEqual(self.served("artist", **heading)["heading_lines"], "2")

    def test_set_name(self):
        self.labels["ListItem.Set"] = "Planet of the Apes (Reboot) Collection"
        served = lambda **params: self.served("movie", **params).get("set_name")
        self.assertEqual(served(set_suffix="Collection"), "Planet of the Apes (Reboot)")
        self.assertEqual(served(set_suffix="collection"), "Planet of the Apes (Reboot)")
        self.assertEqual(served(set_suffix="Filmreihe"), self.labels["ListItem.Set"])
        self.assertIsNone(served())  # no suffix asked: none
        self.labels["ListItem.Set"] = "Collection"  # the word alone stays
        self.assertEqual(served(set_suffix="Collection"), "Collection")
        self.labels["ListItem.Set"] = ""
        self.assertIsNone(served(set_suffix="Collection"))

    def test_artist_years(self):
        self.labels |= {
            "ListItem.Property(artist_type)": "Group",
            "ListItem.Property(artist_formed)": "2001-01-01",
            "ListItem.Property(artist_born)": "1997-03-04",
        }
        served = lambda: self.served("artist", years_present="present")["artist_years"]
        self.assertEqual(served(), "2001–present")
        self.labels["ListItem.Property(artist_yearsactive)"] = "1990s / 2000s"
        self.assertEqual(served(), "1990s / 2000s")  # Kodi's own first
        self.assertNotIn("artist_years", self.served("artist"))  # not asked
        self.assertNotIn("artist_years", self.served("movie", years_present="now"))

    def test_album_count(self):
        # 3 is another artist's album, which this one features on
        owners = {1: [7], 2: [7, 9], 3: [9]}
        rows = [{"albumid": n, "artistid": ids} for n, ids in owners.items()]
        served = lambda dbtype="artist": self.served(dbtype, album_count="true")
        library = lambda rows, features: mock.patch.multiple(
            music, library_rows=lambda *args: rows, condition=lambda test: features
        )
        with library(rows, False):
            self.assertEqual(served()["album_count"], "2")
            self.assertNotIn("album_count", self.served("artist"))  # not asked
            self.assertNotIn("album_count", served("album"))
        with library(rows, True):
            self.assertEqual(served()["album_count"], "3")
        with library([], True):
            self.assertNotIn("album_count", served())  # no "0"

    def test_another_skins_call(self):
        self.labels |= {
            "ListItem.Title": "Oppenheimer",
            "ListItem.Set": "Oppenheimer Collection",
            "ListItem.Property(artist_formed)": "2001",
        }
        for dbtype in ("movie", "artist"):
            served = self.served(dbtype)
            for name in ("heading_lines", "set_name", "artist_years"):
                self.assertNotIn(name, served)


class YearsTest(unittest.TestCase):
    """artist_years: Kodi's years active, else a group's dates; never a lifespan."""

    def years(self, kind="", present="present", **dates):
        fields = ("yearsactive", "born", "formed", "died", "disbanded")
        artist = dict.fromkeys(fields, "") | {"type": kind} | dates
        return music.artist_years(artist, present)

    def test_by_type(self):
        both = {"born": "1971-08-18", "formed": "1985", "died": "", "disbanded": ""}
        for kind in ("Group", "Orchestra", "Choir", "Other", ""):
            self.assertEqual(self.years(kind, **both), "1985–present", kind)
        # a person's or character's lifespan isn't its years active: none
        ended = {"formed": "1991", "disbanded": "2008-02-22", "died": "2010"}
        for kind in ("Person", "character"):
            self.assertEqual(self.years(kind, **both), "", kind)
            self.assertEqual(self.years(kind, **ended), "", kind)
        # a group's dates fall back to born and died
        self.assertEqual(self.years("Group", born="1997-03-04"), "1997–present")
        self.assertEqual(self.years("Group", **ended), "1991–2008")
        self.assertEqual(self.years("Group", formed="1991", died="2010"), "1991–2010")
        self.assertEqual(self.years("Group", "nu", formed="1991"), "1991–nu")

    def test_kodis_own_and_none(self):
        self.assertEqual(self.years(yearsactive="1990s", formed="1991"), "1990s")
        self.assertEqual(self.years("Person", yearsactive="1990s"), "1990s")
        self.assertEqual(self.years("Group", disbanded="2008"), "")  # no start
        self.assertEqual(self.years(formed="in the nineties"), "")


class CompilationTest(unittest.TestCase):
    """compilation_artists: a compilation's track artists from the library alone."""

    def setUp(self):
        self.album, self.songs = {}, []

        def rpc(request):
            method = json.loads(request)["method"]
            if method == "AudioLibrary.GetAlbumDetails":
                return json.dumps({"result": {"albumdetails": self.album}})
            return json.dumps({"result": {"songs": self.songs}})

        for target, name, value in (
            (sys.modules["xbmc"], "executeJSONRPC", rpc),
            (metadata, "get_infolabels", label_reads(lambda path: "")),
        ):
            self.enterContext(mock.patch.object(target, name, value, create=True))

    def fetch(self, **opts):
        handler = metadata.DataHandler("ListItem", "album", "7")
        return handler.fetch_data(**opts)["properties"].get("compilation_artists")

    def test_various_artists(self):
        self.album = {"compilation": False}
        self.album["musicbrainzalbumartistid"] = [metadata.VARIOUS_ARTISTS]
        self.songs = [
            {"artistid": [1], "artist": ["Travis Scott"]},
            {"artistid": [2, 1], "artist": ["Glorilla", "Travis Scott"]},
            {"artistid": [2], "artist": ["Glorilla"]},
            {"artistid": [2], "artist": ["Glorilla"]},
            *({"artistid": [n], "artist": [f"Artist {n}"]} for n in range(3, 21)),
        ]
        self.assertIsNone(self.fetch())  # opt-in
        self.assertEqual(
            self.fetch(compilation_artists=True), "Glorilla, Travis Scott +18"
        )
        # name_counts=false: the names alone
        self.assertEqual(
            self.fetch(compilation_artists=True, name_counts=False),
            "Glorilla, Travis Scott",
        )

    def test_kodis_flag_and_not_one(self):
        self.album = {"compilation": True, "musicbrainzalbumartistid": [""]}
        self.songs = [
            {"artistid": [1], "artist": ["A"]},
            {"artistid": [2], "artist": ["B"]},
        ]
        self.assertEqual(self.fetch(compilation_artists=True), "A, B")
        self.album = {"compilation": False, "musicbrainzalbumartistid": [DAFT_PUNK]}
        self.assertIsNone(self.fetch(compilation_artists=True))
        self.album, self.songs = {"compilation": True}, []
        self.assertIsNone(self.fetch(compilation_artists=True))  # no songs: none


# The library: Dune twice, a film whose album no tag calls a soundtrack, a show
MOVIES = [
    {"movieid": 1, "title": "Dune", "year": 1984, "tmdb": "841", "imdb": "tt0087182"},
    {"movieid": 2, "title": "Dune", "year": 2021, "tmdb": "438631"},
    {"movieid": 3, "title": "Despicable Me 4", "year": 2024, "tmdb": "519182"},
    {"movieid": 4, "title": "The Virgin Suicides", "year": 1999, "tmdb": "1443"},
]
SHOWS = [{"tvshowid": 1, "title": "Westworld", "year": 2016, "tmdb": "63247"}]
ALBUMS = [  # id, title, genre, album artist, release group
    (10, "Dune", ["Soundtrack"], ZIMMER, "rg-unlinked"),  # undated: no year to tell
    (
        11,
        "Despicable Me 4",
        ["Pop"],
        "m-pharrell",
        "9128b04b-fd95-479c-963e-99dcdbf00849",
    ),
    (12, "Dune", ["Rock"], "m-toto", "baf438d5-47ce-399c-9389-40a5d5f14632"),
    (13, "Westworld: Season 2", ["Score"], "m-djawadi", "rg-westworld-2"),
    (
        14,
        "The Virgin Suicides",
        ["Electronic"],
        "m-air",
        "80aa8257-7bc5-39c0-87e1-95941e4c746c",
    ),
    (15, "Discovery", ["Electronic"], DAFT_PUNK, "rg-discovery"),
]


def video_row(type, row):
    """A library film or show as JSON-RPC gives it, with its uniqueid."""
    ids = {name: row[name] for name in ("tmdb", "imdb") if name in row}
    return {
        f"{type}id": row[f"{type}id"],
        "label": row["title"],
        "title": row["title"],
        "originaltitle": "",
        "year": row["year"],
        "uniqueid": ids,
    }


def album_row(albumid, title, genre, artist, group):
    """A library album as JSON-RPC gives it."""
    return {
        "albumid": albumid,
        "label": title,
        "title": title,
        "type": "",
        "genre": genre,
        "style": [],
        "year": 0,
        "originaldate": "",
        "displayartist": "",
        "userrating": 0,
        "art": {},
        "artistid": [1],
        "musicbrainzalbumartistid": [artist],
        "musicbrainzreleasegroupid": group,
    }


def matches(rule, row):
    """Whether a library row passes a JSON-RPC filter rule tree (the rules used)."""
    if "and" in rule or "or" in rule:
        rules = rule.get("and") or rule["or"]
        test = all if "and" in rule else any
        return test(matches(r, row) for r in rules)
    field = {"album": "title", "styles": "style"}.get(rule["field"], rule["field"])
    value, text = rule["value"], row[field]
    texts = text if isinstance(text, list) else [text]
    if rule["operator"] == "is":
        return any(t in value for t in texts)
    if rule["operator"] == "startswith":
        return any(t.startswith(value) for t in texts)
    return any(value in t.casefold() for t in texts)  # contains


class SoundtracksTest(WikidataCase):
    """The soundtracks listing both ways, Kodi's library faked."""

    def setUp(self):
        super().setUp()
        self.entities |= {  # Westworld's show and its season 2 album
            "Q17572811": item("Q17572811", "Westworld", P4983=["63247"], P406=["Q920"]),
            "Q920": item("Q920", "Westworld: Season 2", P436=["rg-westworld-2"]),
        }
        self.library = {
            "movie": [video_row("movie", row) for row in MOVIES],
            "tvshow": [video_row("tvshow", row) for row in SHOWS],
            "album": [album_row(*row) for row in ALBUMS],
        }
        for target, name, value in (
            (sys.modules["xbmc"], "executeJSONRPC", self.rpc),
            *area_patches("details_item", lambda type, dbid, parent: dbid),
            *area_patches("set_plugincontent", lambda **kwargs: None),
            *area_patches(
                "build_items",
                lambda rows, type, applier: [
                    (f"{type} {rows[0][f'{type}id']}", mock.Mock(), False)
                ],
            ),
        ):
            self.enterContext(mock.patch.object(target, name, value, create=True))

    def rpc(self, request):
        request = json.loads(request)
        method, params = request["method"], request["params"]
        kind = next(
            k for k in ("movie", "tvshow", "album", "season") if k in method.lower()
        )
        if kind == "season":
            details = {"seasonid": params["seasonid"], "tvshowid": 1, "season": 1}
            if params["seasonid"] == 2:
                details["season"] = 2
            return json.dumps({"result": {"seasondetails": details}})
        rows = self.library[kind]
        if kind == "album":  # art costs Kodi a query per album: the matches' alone
            self.assertNotIn("art", params["properties"])
        if method.endswith("Details"):
            row = next(r for r in rows if r[f"{kind}id"] == params[f"{kind}id"])
            return json.dumps({"result": {f"{kind}details": row}})
        rule = params.get("filter")
        found = [row for row in rows if not rule or matches(rule, row)]
        return json.dumps({"result": {f"{kind}s": found}})

    def keep(self):
        """Every library item's details kept, as their info screens' 9000 keeps them."""
        for type in ("movie", "tvshow"):
            for row in self.library[type]:
                wd.details(wd.video_key(type, row["uniqueid"]), ALIVE)
        for row in self.library["album"]:
            wd.details(("album", row["musicbrainzreleasegroupid"]), ALIVE)
        self.asked.clear()

    def listing(self, type, dbid):
        params = {"info": "soundtracks", "type": type, "id": str(dbid)}
        found = handlers.PluginHandlers(params).soundtracks()
        self.assertEqual(self.asked, [])  # kept details only: never the network
        return found

    def test_off_title_alone(self):
        self.keep()
        self.setting = False
        self.assertEqual(self.listing("movie", 1), [10])  # undated: the first Dune
        self.assertIsNone(self.listing("movie", 2))
        self.assertIsNone(self.listing("movie", 3))  # no tag says soundtrack
        self.assertEqual(self.listing("album", 10)[0][0], "movie 1")
        self.assertIsNone(self.listing("album", 11))

    def test_none_kept_title_alone(self):
        self.assertEqual(self.listing("movie", 1), [10])
        self.assertIsNone(self.listing("movie", 3))
        self.assertEqual(self.listing("album", 10)[0][0], "movie 1")
        self.assertIsNone(self.listing("album", 11))  # no tag: no title search

    def test_composer_breaks_the_tie(self):
        self.keep()
        self.assertEqual(self.listing("movie", 2), [10])  # Zimmer scored 2021's
        self.assertEqual(self.listing("movie", 1), [12])  # 1984's by its link alone
        self.assertEqual(self.listing("album", 10)[0][0], "movie 2")

    def test_the_id_link_before_the_composer(self):
        # Zimmer's "Dune" album, which Wikidata links to the 1984 film: that one, both
        # ways (by the composer alone, 2021's would list it too)
        link = item("Q114819", "Dune", P406=["Q930"])["claims"]["P406"]
        self.entities["Q114819"]["claims"]["P406"] += link
        self.entities["Q930"] = item("Q930", "Dune", P436=["rg-dune-zimmer"])
        self.library["album"].append(
            album_row(16, "Dune", ["Soundtrack"], ZIMMER, "rg-dune-zimmer")
        )
        self.keep()
        self.assertCountEqual(self.listing("movie", 1), [12, 16])
        self.assertEqual(self.listing("movie", 2), [10])
        self.assertEqual(self.listing("album", 16)[0][0], "movie 1")

    def test_id_link_whatever_the_tags(self):
        self.keep()
        self.assertEqual(self.listing("movie", 3), [11])
        self.assertEqual(self.listing("album", 11)[0][0], "movie 3")
        # the album's own P9899 names the film
        self.assertEqual(self.listing("album", 14)[0][0], "movie 4")
        self.assertIsNone(self.listing("album", 15))  # no link, no tag

    def test_a_film_with_no_id(self):
        self.keep()
        del next(r for r in self.library["movie"] if r["movieid"] == 3)["uniqueid"]
        self.assertIsNone(self.listing("movie", 3))
        self.assertIsNone(self.listing("album", 11))
        self.assertEqual(self.listing("album", 14)[0][0], "movie 4")
        del next(r for r in self.library["movie"] if r["movieid"] == 1)["uniqueid"]
        self.assertEqual(self.listing("album", 10)[0][0], "movie 2")

    def test_a_composers_other_albums_follow(self):
        def albums(artistid, parent, properties):
            self.assertNotIn("art", properties)
            if artistid == 2:  # one album, older than any of Zimmer's
                return [
                    album_row(20, "Toto IV", [], "toto", "rg-toto") | {"year": 1982}
                ]
            return [
                row | {"year": year}
                for row, year in zip(self.library["album"], (2021, 2024, 1984, 2018))
            ]

        def listed(type, dbid, **extra):
            params = {"info": "soundtracks", "type": type, "id": str(dbid)} | extra
            found = handlers.PluginHandlers(params).soundtracks() or []
            self.assertEqual(self.asked, [])
            return [i[0] if isinstance(i, tuple) else i for i in found]

        composers = {"composers": "true"}
        with (
            patch_areas(
                artist_albums=albums,
                details_item=lambda type, dbid, parent: (dbid, mock.Mock(), 0),
            ),
            mock.patch.object(
                story_links,
                "artists",
                lambda mbids: {1: "Hans Zimmer"} if ZIMMER in mbids else {},
            ),
        ):
            self.assertEqual(listed("movie", 2, **composers), [])  # nothing kept
            self.keep()
            # its own first, then newest first, less any that bears its title
            self.assertEqual(listed("movie", 2, **composers), [10, 11, 13])
            self.assertEqual(listed("movie", 2, limit="1", **composers), [10, 11])
            self.assertEqual(listed("movie", 2), [10])
            self.assertEqual(listed("movie", 1, **composers), [12])  # not Zimmer's
            # only composers whose albums are left after the cut are named
            both = {1: "Hans Zimmer", 2: "Toto"}
            for limit, names in (("2", "Hans Zimmer"), ("3", "Hans Zimmer / Toto")):
                params = {"info": "soundtracks", "type": "movie", "id": "2"} | composers
                plugin = handlers.PluginHandlers(params | {"limit": limit})
                with mock.patch.object(story_links, "artists", lambda mbids: both):
                    (_, li, _), *rest = plugin.soundtracks()
                self.assertEqual(len(rest), int(limit))
                li.setProperties.assert_called_once_with(
                    {"soundtrack_own": "1", "soundtrack_composer": names}
                )
            # with none of its own, the composer's alone
            self.library["album"] = self.library["album"][1:2]
            params = {"info": "soundtracks", "type": "movie", "id": "2"} | composers
            ((dbid, li, _),) = handlers.PluginHandlers(params).soundtracks()
            self.assertEqual(dbid, 11)
            li.setProperties.assert_called_once_with(
                {"soundtrack_own": "", "soundtrack_composer": "Hans Zimmer"}
            )
            self.setting = False
            self.assertEqual(listed("movie", 2, **composers), [])

    def test_a_season_keeps_its_own(self):
        self.keep()
        self.assertEqual(self.listing("tvshow", 1), [13])
        self.assertEqual(self.listing("season", 2), [13])
        self.assertIsNone(self.listing("season", 1))  # it names season 2

    def test_wikidata_down_title_alone(self):
        self.refuse = HttpError(None)
        self.keep()  # nothing kept
        self.assertEqual(self.listing("movie", 1), [10])
        self.assertIsNone(self.listing("movie", 3))
        self.assertEqual(self.listing("album", 10)[0][0], "movie 1")


class RefreshTest(WikidataCase):
    """
    Refresh cached data (script/library.py refresh_cached) on a film and an artist:
    their details and every answer they were built from marked stale, not deleted.
    """

    def setUp(self):
        super().setUp()
        # A singer born in Paris, as Daft Punk formed there: a label both read
        self.entities |= {
            "Q911": item("Q911", "Singer", P434=["m-911"], P19=["Q90"], P264=["Q54860"])
        }
        self.library = {
            "movie": {"uniqueid": {"tmdb": DUNE[1]}},
            "artist": {"label": "Daft Punk", "musicbrainzartistid": [DAFT_PUNK]},
        }
        self.methods = []

        def json_call(method, properties=None, params=None, parent=None, **kwargs):
            self.methods.append(method)
            kind = next(iter(params)).removesuffix("id")
            return {"result": {f"{kind}details": self.library[kind] | {"art": {}}}}

        self.enterContext(mock.patch.object(library, "json_call", json_call))

    @staticmethod
    def rows():
        """Every kept Wikidata row's key, and whether it is fresh."""
        cache = ApiCacheHandler()
        return {key: cache.get(key)[1] for key, _ in cache.starting("wikidata:")}

    def test_a_film_and_an_artist(self):
        film = wd.details(DUNE, ALIVE)
        film_rows = set(self.rows())
        wd.details(("artist", DAFT_PUNK), ALIVE)
        artist_rows = set(self.rows()) - film_rows
        singer = wd.details(("artist", "m-911"), ALIVE)
        before = self.rows()
        self.assertTrue(all(before.values()))
        # the film's: its details, its searches, its item, its links' and labels
        self.assertEqual(set(library.api_rows("movie", 5)[1]), film_rows)
        self.assertIn(f"wikidata:having:P9899={DUNE_ITEM}", film_rows)
        self.assertEqual(library.refresh_cached("movie", 5), len(film_rows))
        self.assertEqual(
            self.rows(), {key: key not in film_rows for key in before}  # none deleted
        )
        self.assertEqual(wd.kept(DUNE), (film, False))  # shown until asked again
        library.refresh_cached("artist", 4)
        stale = {key for key, fresh in self.rows().items() if not fresh}
        self.assertEqual(stale, film_rows | artist_rows)
        # Paris, a label the singer read too, is asked again; the singer's own stay
        self.assertIn("wikidata:labels:Q90", artist_rows)
        self.assertEqual(wd.kept(("artist", "m-911")), (singer, True))
        self.assertTrue(self.rows()["wikidata:having:P434=m-911"])
        # nothing written to the library: details read alone
        self.assertEqual({m.partition(".")[2][:3] for m in self.methods}, {"Get"})
        # the next open asks Wikidata again; down, the old answer still shows
        self.refuse = HttpError(None)
        self.assertEqual(wd.details(DUNE, ALIVE), film)
        self.refuse = None
        library.refresh_cached("movie", 5)
        self.asked.clear()
        self.assertEqual(wd.details(DUNE, ALIVE), film)
        self.assertEqual(
            self.asked[:2], ["having P4947=438631", f"labels|claims {DUNE_ITEM}"]
        )
        self.assertEqual(wd.kept(DUNE), (film, True))

    def test_no_id_no_details(self):
        self.library["artist"]["musicbrainzartistid"] = [""]  # untagged
        self.assertEqual(library.api_rows("artist", 4), (["deezer:match:daftpunk"], []))
        del self.library["movie"]["uniqueid"]  # Kodi leaves an empty field out
        self.assertEqual(library.api_rows("movie", 5), ([], []))
        # an item not yet looked up: its details' key and the first search's
        self.library["album"] = {"musicbrainzreleasegroupid": "rg-940"}
        self.assertEqual(
            library.api_rows("album", 3),
            ([], ["wikidata:details:3:album:rg-940", "wikidata:having:P436=rg-940"]),
        )

    def test_exact_keys(self):
        # one IN on the keys: a key alike but for case stays fresh, which a LIKE
        # pattern (case-blind for ASCII) would mark too
        api = ApiCacheHandler()
        for key in ("wikidata:labels:Q90", "wikidata:labels:q90"):
            api.put(key, ["Paris"], cache.DAY)
        self.assertEqual(api.expire_keys(["wikidata:labels:Q90"]), 1)
        self.assertEqual(api.expire_keys([]), 0)
        self.assertEqual(
            self.rows(), {"wikidata:labels:Q90": False, "wikidata:labels:q90": True}
        )


if __name__ == "__main__":
    unittest.main()
