"""
Offline checks for art details (shared/art_details.py, apis/wikidata.py, the
art_details handler and the art_details_folder / _refresh actions): the file name's
parse; the title words; each of the 25 Nov filename test's 16 files matched or
left empty (title similarity, a label's words all in the title, the year, ties to
the most sitelinks, the threshold); a match's fields; the per-file verdict (kept by
path and mtime, a miss kept too, none kept when Wikidata isn't asked or refuses, a
429 holding the queue); the marked folders, and a marked folder's walk by the
service (its subfolders too, one picture and one walk at a time, waiting out busy
queues, stopping once unmarked, resumed at start when cut short, real folders only);
the serve's properties and Home
properties; chips fitted to a row; the About tab's band (story_bio). The artist page
(art_artist, art_rail and the art_artist action): its fields, kept answers served
and stale ones asked aside, the setting tested before each request, its Biography
line and band (story_bio, a stale page marked pending), the rails, and the Back
history, each press's step taken by the service in turn, so quick presses all land.
The search (art_search): kept verdicts in marked folders, ranked, with no request.

Network calls are replaced by answers in the query service's and Wikipedia's shapes,
built from tests/fixtures/wikidata_works.json and wikidata_artist.json (hand-written:
see their notes). Run from the helper root:
python tests/art_details_offline.py
"""

import io
import json
import os
import re
import shutil
import sys
from collections import deque
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from urllib.parse import unquote

from build_offline import HELPER, install_stubs

STAGE = Path(tempfile.mkdtemp())
install_stubs(HELPER, STAGE, STAGE, verbose=False)
MTIMES = {}  # a file's path → its mtime, for xbmcvfs.Stat


class Monitor:
    """Kodi's Monitor: never exiting, and a wait returns at once."""

    def abortRequested(self):
        return False

    def waitForAbort(self, seconds=0):
        return False


vars(sys.modules["xbmc"]).update(
    Monitor=Monitor,
    getSupportedMedia=lambda media: ".png|.jpg|.jpeg|.gif|.tif|.cbz|.zip|.rss|.webp",
)
sys.modules["xbmcvfs"].mkdirs = lambda path: Path(path).mkdir(exist_ok=True) or 1


def listdir(path):
    """xbmcvfs.listdir on the local disk; ([], []) for a folder that isn't there."""
    found = [*Path(path).iterdir()] if Path(path).is_dir() else []
    return [f.name for f in found if f.is_dir()], [f.name for f in found if f.is_file()]


sys.modules["xbmcvfs"].listdir = listdir
sys.modules["xbmcvfs"].Stat = lambda path: SimpleNamespace(
    st_mtime=lambda: MTIMES.get(path, 0)
)
EXISTS = sys.modules["xbmcvfs"].exists  # the stub's, for paths not a test's pictures
sys.path.insert(0, str(HELPER))

from resources.lib.apis import cache, commons, wikidata  # noqa: E402
from resources.lib.apis.http import HttpError  # noqa: E402
from resources.lib.plugin import handlers  # noqa: E402

from areas import area_patches, patch_areas  # noqa: E402
from resources.lib.script import actions  # noqa: E402
from resources.lib.service import monitor  # noqa: E402
from resources.lib.shared import art_details as art  # noqa: E402
from resources.lib.shared import paths, utilities  # noqa: E402
from resources.lib.plugin.areas.base import SEARCH_LIMIT  # noqa: E402
from resources.lib.shared.parser import parse_plugin_argv  # noqa: E402
from resources.lib.shared.sqlite import ApiCacheHandler  # noqa: E402

FIXTURE = json.loads((HELPER / "tests/fixtures/wikidata_works.json").read_text("utf-8"))
ARTIST = json.loads((HELPER / "tests/fixtures/wikidata_artist.json").read_text("utf-8"))
TURNER = "Q159758"
MONTHS = dict(
    enumerate(
        "January February March April May June July August "
        "September October November December".split(),
        21,
    )
)  # Kodi's strings 21-32
HOME = sys.modules["xbmcgui"].Window(10000)
FOLDER = "/pictures/Art/"
ALIVE = lambda: True  # a look-up's live test that never stops it
NAMES = {  # the filename test's 16 files: the work each matches, or None
    "Edvard Munch - 'Madonna' (1894-1895).jpg": "Q1989780",
    "Edvard Munch - The 'Scream' (1893).jpg": "Q471379",
    "Franz Marc - 'Blue Horse' (1911).jpg": "Q900010",  # I or II: version unsure
    "Franz Marc - 'Foxes' (1913).jpg": "Q28839414",
    "Franz Marc - 'Horse in a Landscape' (1910).jpg": "Q52086838",
    "Franz Marc - 'In the Rain' (1912).jpg": "Q46159302",
    "Franz Marc - 'Tiger' (1912).jpg": "Q2358487",
    "Katsushika Hokusai - 'Behind the Great Wave at Kanagawa' from Cycle '36 Views "
    "of Mt Fuji' (1823-1829).jpg": "Q252485",
    "Natalia Goncharova - 'Yellow and Green Forest' (1912).jpg": None,
    "Natalia Goncharova - Los Gatos (1913).jpg": None,
    "Vincent Van Gogh - 'Starry Night over The Rhone' (1888).jpg": "Q1464531",
    "Vincent Van Gogh - 'Starry Night' (1890).jpg": "Q45585",
    "Vincent Van Gogh - 'The Olive Trees' (1889).jpg": "Q900040",
    "Wassily Kandinksy - 'Composition Seven' (1913).jpg": "Q2990634",
    "Wassily Kandinksy - 'Moscow' (1916).jpg": "Q3865997",
    "Wassily Kandinsky - 'On White II' (1923).jpg": "Q18705520",
}


def jpeg_of(url, size=(4, 4)):
    """A small JPEG naming its URL in a comment, so each picture's bytes differ."""
    from PIL import Image

    out = io.BytesIO()
    Image.new("RGB", size).save(out, "JPEG", comment=url.encode())
    return out.getvalue()


def literal(value, lang=None):
    """A query service binding: an entity or an unknown value's node is a uri."""
    kind = "uri" if value.startswith("http://") else "literal"
    return {"type": kind, "value": value} | ({"xml:lang": lang} if lang else {})


PAINTERS = {  # a painter's Q-id → its fixture entry
    artist["qid"]: artist
    for artist in FIXTURE["artists"].values()
    if isinstance(artist, dict)
}


def search_rows(search):
    """The search query's row: the painter a search finds, if any."""
    artist = FIXTURE["artists"].get(search, {})
    if isinstance(artist, str):  # the right spelling finds what the fuzzy one does
        artist = FIXTURE["artists"][artist]
    if not artist:
        return []
    return [
        {
            "artist": literal(wikidata.ENTITY + artist["qid"]),
            "artistLabel": literal(artist["label"], "en"),
        }
    ]


def works_rows(qid):
    """The works query's rows for a painter, as the query service answers them."""
    rows = []
    for work, links, years, labels in PAINTERS[qid]["works"]:
        row = {
            "work": literal(wikidata.ENTITY + work),
            "links": literal(str(links)),
            "labels": literal(wikidata.SEPARATOR.join(labels)),
        }
        if years:  # a work with no inception has no years binding
            row["years"] = literal(" ".join(map(str, years)))
        rows.append(row)
    return rows


def painting_rows(qid):
    """The painting query's rows: kind, value, the value's label, a material's part."""
    names = "kind", "value", "valueLabel", "part"
    return [
        {name: literal(text) for name, text in zip(names, row)}
        for row in FIXTURE["paintings"].get(qid, [])
    ]


def rows(names, fixture):
    """Fixture rows as bindings, an empty field unbound (an OPTIONAL with no match)."""
    return [
        {name: literal(text) for name, text in zip(names, row) if text}
        for row in fixture
    ]


# wbgetentities' items, by Q-id: (label, its creators' Q-ids), the label English
# unless given by language. Q9005xx are placeholders: a namesake's work, a
# sculptor's, a work of two hands, an anonymous one, a woodcut whose artist has a
# Japanese label only, and an item that is no work
ENTITIES = {
    "Q2358487": ("Tiger", ("Q44054",)),
    "Q44054": ("Franz Marc", ()),
    "Q45585": ("The Starry Night", ("Q5582",)),
    "Q5582": ("Vincent van Gogh", ()),
    "Q900500": ("The Kiss by the Window", ("Q900501",)),
    "Q900501": ("Edvard Munch", ()),  # a namesake: the search finds Q41406
    "Q900502": ("The Thinker", ("Q900503",)),
    "Q900503": ("Auguste Rodin", ()),  # a sculptor: no painter search finds him
    "Q900504": ("Feast of the Gods", ("Q900505", "Q900506")),
    "Q900505": ("Giovanni Bellini", ()),
    "Q900506": ("Titian", ()),
    "Q900507": ("Portrait of a Lady", ("Q4233718",)),
    "Q4233718": ("anonymous", ()),
    "Q900508": ("Sudden Shower", ("Q900509",)),
    "Q900509": ({"ja": "歌川広重"}, ()),
    "Q5": ("human", ()),
}
REDIRECTS = {"Q900599": "Q900500"}  # a merged item's old id → the one it went into


def entity(qid):
    """An item as wbgetentities gives it: labels, creators (P170), a redirect's info."""
    target = REDIRECTS.get(qid, qid)
    label, creators = ENTITIES[target]
    labels = {lang: {"value": text} for lang, text in dict(en=label).items()}
    if isinstance(label, dict):
        labels = {lang: {"value": text} for lang, text in label.items()}
    snaks = [{"datavalue": {"value": {"id": creator}}} for creator in creators]
    claims = [{"rank": "normal", "mainsnak": snak} for snak in snaks]
    # Keyed by the id asked, with redirects (Wikibase ResultBuilder.addEntityRevision)
    redirect = {"redirects": {"from": qid, "to": target}} if target != qid else {}
    return (
        {"id": target, "labels": labels}
        | redirect
        | {"claims": {"P170": claims} if claims else {}}
    )


# A rail's query, by what only it asks
RAIL_QUERIES = {"?notable": "gallery", "wdt:P135 ?movement": "similar"}


class ArtDetailsTest(unittest.TestCase):
    """Wikidata and Wikipedia answer from the fixture; each request is in self.asked."""

    def setUp(self):
        self.asked, self.refuse, self.gone = [], None, set()
        self.fetched, self.refuse_picture = [], {}
        ApiCacheHandler().clear("wikidata:%", "commons:%")
        art.FOLDERS.unlink(missing_ok=True)
        shutil.rmtree(commons.FOLDER, ignore_errors=True)
        for queue in (wikidata.NEXT_CALL, commons.NEXT_CALL):
            HOME.clearProperty(queue)
            HOME.clearProperty(f"{queue}.held")
        MTIMES.clear()
        for target, name, value in (
            (wikidata.http, "get_json", self.answer),
            (commons.http, "get_bytes", self.picture),
            (commons, "NEXT_CALL", ""),
            *area_patches("set_items", lambda items, **kwargs: items),
            (utilities.ADDON, "getSettingBool", lambda key: key == "wikidata"),
            # no queues: a test asks faster than 1 a second
            (wikidata, "NEXT_CALL", ""),
            (wikidata, "API_NEXT", ""),
            (wikidata, "WIKIPEDIA_NEXT", ""),
            (art.xbmcvfs, "exists", self.exists),
        ):
            self.enterContext(mock.patch.object(target, name, value))

    def picture(self, url, timeout=30):
        """http.get_bytes for Commons: a JPEG's bytes, or the failure the test set."""
        self.fetched.append(url)
        if url in self.refuse_picture:
            raise self.refuse_picture[url]
        return jpeg_of(url)

    def exists(self, path):
        """xbmcvfs.exists: the test's pictures are on disk, but those gone."""
        return path not in self.gone if path.startswith(FOLDER) else EXISTS(path)

    def answer(self, url, params=None, headers=None, timeout=5, body=None):
        if self.refuse:
            raise self.refuse
        if url == wikidata.API:
            self.asked.append(f"entities {params['ids']}")
            ids = [
                qid
                for qid in params["ids"].split("|")
                if REDIRECTS.get(qid, qid) in ENTITIES
            ]
            return {"entities": {qid: entity(qid) for qid in ids}}
        if url == wikidata.SPARQL:
            query = params["query"]
            if qid := re.search(r"VALUES \?work \{ wd:(Q\d+) \}", query):
                self.asked.append(f"painting {qid[1]}")
                return {"results": {"bindings": painting_rows(qid[1])}}
            qid = re.search(r"VALUES \?artist \{ wd:(Q\d+) \}", query)
            if '"born" AS ?kind' in query:
                self.asked.append(f"artist {qid[1]}")
                names = "kind", "value", "valueLabel", "precision", "calendar"
                names += "country", "since", "links"
                bindings = rows(names, ARTIST["pages"].get(qid[1], []))
                return {"results": {"bindings": bindings}}
            if "wikibase:sitelinks ?links" in query and "?labels" not in query:
                kind = next(
                    (k for text, k in RAIL_QUERIES.items() if text in query),
                    "influenced",
                )
                self.asked.append(f"{kind} {qid[1]}")
                names = "item", "label", "image", "year"
                bindings = rows(names, ARTIST["rails"].get(f"{kind}:{qid[1]}", []))
                return {"results": {"bindings": bindings}}
            if qid:
                self.asked.append(f"works {qid[1]}")
                return {"results": {"bindings": works_rows(qid[1])}}
            search = re.search(r'srsearch "(.+?) haswbstatement', query)[1]
            self.asked.append(f"search {search}")
            return {"results": {"bindings": search_rows(search)}}
        title = unquote(url.removeprefix(wikidata.SUMMARY)).replace("_", " ")
        self.asked.append(f"summary {title}")
        summaries = FIXTURE["summaries"] | ARTIST["summaries"]
        if title not in summaries:
            raise HttpError(404)
        return {"extract": summaries[title]}

    def test_parse(self):
        name = art.parse(f"{FOLDER}{next(iter(NAMES))}")
        self.assertEqual(name, ("Edvard Munch", "Madonna", (1894, 1895), ""))
        given = art.parse("Edvard Munch - 'Madonna' (1894) [Q18890420].jpg")
        self.assertEqual(given, ("Edvard Munch", "Madonna", (1894, 1894), "Q18890420"))
        self.assertEqual(art.parse("Munch - Madonna [Q7] .jpg").qid, "Q7")
        for name in ("Munch - Madonna [Q7] (1894).jpg", "Munch - Madonna [Q07].jpg"):
            self.assertEqual(art.parse(name).qid, "")  # not at the end; a leading 0
        hokusai = art.parse([n for n in NAMES if "Hokusai" in n][0])
        self.assertEqual(hokusai.title, "Behind the Great Wave at Kanagawa")
        self.assertEqual(
            art.parse("Munch - The Scream (1893-95).png").years, (1893, 1895)
        )
        self.assertEqual(
            art.parse("Munch - Van Gogh's Chair.jpg").title, "Van Gogh's Chair"
        )
        self.assertEqual(art.parse("smb://nas/Art/Munch - Scream").title, "Scream")
        self.assertIsNone(art.parse("IMG_2041.jpg"))

    def test_words(self):
        self.assertEqual(
            art.words("Starry Night over the Rhône"), ["starry", "night", "rhone"]
        )
        self.assertEqual(art.words("Composition Seven"), art.words("Composition VII"))
        self.assertEqual(art.words("Composition 7"), ["composition", "vii"])

    def test_the_sixteen_files(self):
        for name, qid in NAMES.items():
            with self.subTest(name=name):
                artist = wikidata.works(art.parse(name).artist, ALIVE)
                found = art.match(art.parse(name), artist["works"])
                self.assertEqual(found and found[0], qid)

    def test_fuzzy_artist(self):
        artist = wikidata.works("Wassily Kandinksy", ALIVE)
        self.assertEqual(artist["label"], "Wassily Kandinsky")
        self.assertEqual(
            self.asked,
            ["search Wassily Kandinksy", "search Wassily~ Kandinksy~", "works Q61064"],
        )
        # each search is a request of its own, kept under its own key; the works too
        cache_row = ApiCacheHandler().get
        self.assertEqual(cache_row("wikidata:artist:wassilykandinksy")[0], {})
        self.assertTrue(cache_row("wikidata:fuzzy:wassilykandinksy")[0])
        self.asked = []
        wikidata.works("Wassily Kandinsky", ALIVE)  # the right spelling: the same works
        self.assertEqual(self.asked, ["search Wassily Kandinsky"])

    def test_label_words_in_the_title(self):
        hokusai = art.parse([n for n in NAMES if "Hokusai" in n][0])
        labels = ["The Great Wave off Kanagawa"]
        title = art.words(hokusai.title)
        self.assertGreaterEqual(art.title_score(title, labels), art.CONTAIN)
        self.assertLess(art.title_score(title, ["Great Wave"]), art.CONTAIN)  # two

    def test_a_short_label_in_a_long_title_is_no_match(self):
        for name in (  # the 25 Nov review's cases
            "Vincent Van Gogh - 'Self-Portrait with Bandaged Ear and Pipe' (1889).jpg",
            "Natalia Goncharova - 'Yellow and Green Forest' (1912).jpg",
            "Franz Marc - 'Blue Horse with Rainbow' (1913).jpg",
            "Edvard Munch - 'Girls on the Bridge in Moonlight'.jpg",
        ):
            with self.subTest(name=name):
                parsed = art.parse(name)
                works = wikidata.works(parsed.artist, ALIVE)["works"]
                self.assertIsNone(art.match(parsed, works))
        # the re-review's probe: a Green Forest of the file's own year, 1912
        yellow = art.parse("Natalia Goncharova - 'Yellow and Green Forest' (1912).jpg")
        forest = [["Q900031", 2, [1912], ["Green Forest"]]]
        title = art.words(yellow.title)
        self.assertEqual(art.title_score(title, ["Green Forest"]), art.SHARE_MAX)
        self.assertIsNone(art.match(yellow, forest))  # 0.6 + 0.15 = 0.75

    def test_ties_go_to_sitelinks(self):
        name = art.Name("Vincent Van Gogh", "The Starry Night", (1889, 1889))
        works = [
            ["Q2", 3, [1889], ["The Starry Night"]],
            ["Q1", 120, [1889], ["The Starry Night"]],
        ]
        self.assertEqual(art.match(name, works), ("Q1", 1.15))
        self.assertEqual(art.match(name, works[::-1]), ("Q1", 1.15))

    def test_threshold(self):
        name = art.Name("Natalia Goncharova", "Yellow and Green Forest", (1912, 1912))
        works = [["Q1", 3, [1911], ["Rayonism Blue-Green Forest"]]]
        self.assertIsNone(art.match(name, works))
        self.assertEqual(art.year_score((1912, 1912), [1915]), art.YEAR_FAR)
        self.assertEqual(art.year_score((1823, 1829), [1830]), art.YEAR_NEAR)
        self.assertEqual(art.year_score(None, [1830]), 0)

    def test_untitled_alone_matches_no_work(self):
        # a saved Untitled renamed without its [Q-id], or any file titled so: none
        works = [
            ["Q1", 9, [1950], ["Untitled"]],
            ["Q2", 3, [1949], ["Untitled (Black on Grey)"]],
        ]
        for title in ("Untitled", "'Untitled'", "UNTITLED."):
            with self.subTest(title=title):
                name = art.Name("Mark Rothko", title, (1950, 1950))
                self.assertIsNone(art.match(name, works))
        # more words than Untitled are a title as any other
        name = art.Name("Mark Rothko", "Untitled (Black on Grey)", (1949, 1949))
        self.assertEqual(art.match(name, works), ("Q2", 1.15))  # its year too
        # by look-up: the painter found, his Untitled not taken; by its id, it is
        art.mark(FOLDER, True)  # the name's search: a marked folder's
        rothko = {"qid": "Q900520", "label": "Mark Rothko", "works": works}
        with (
            mock.patch.dict(FIXTURE["artists"], {"Mark Rothko": rothko}),
            mock.patch.dict(PAINTERS, {"Q900520": rothko}),
            mock.patch.dict(ENTITIES, {"Q1": ("Untitled", ("Q900520",))}),
        ):
            self.assertEqual(
                art.look_up(f"{FOLDER}Mark Rothko - Untitled (1950).jpg", ALIVE), {}
            )
            self.assertIn("works Q900520", self.asked)
            path = f"{FOLDER}Mark Rothko - 'Untitled' (1950) [Q1].jpg"
            self.assertEqual(art.look_up(path, ALIVE)["qid"], "Q1")

    def test_fields(self):
        path = f"{FOLDER}Vincent Van Gogh - 'Starry Night' (1890).jpg"
        found = art.look_up(path, ALIVE)
        self.assertEqual(
            {k: found[k] for k in ("title", "artist", "year", "medium", "genre")},
            {
                "title": "The Starry Night",
                "artist": "Vincent van Gogh",
                "year": "1889",
                "medium": "Oil on canvas",
                "genre": "landscape art",
            },
        )
        self.assertEqual(found["collection"], "Museum of Modern Art")
        self.assertEqual(found["dimensions"], "73.7 × 92.1 cm")
        self.assertEqual(found["depicts"], ["star", "Moon", "cypress"])
        self.assertTrue(found["summary"].startswith("The Starry Night is"))
        self.assertEqual((found["qid"], found["artist_qid"]), ("Q45585", "Q5582"))
        # its type (P31) kept as a Q-id, from the kept answer, and named its kind
        self.assertEqual(wikidata.painting("Q45585")["type"], [wikidata.PAINTING])
        self.assertEqual(found["kind"], "painting")

    def test_private_collection_and_no_article(self):
        path = f"{FOLDER}Vincent Van Gogh - The Bedroom (1888).jpg"
        found = art.look_up(path, ALIVE)
        self.assertIsNone(found["collection"])  # Wikidata's unknown value
        self.assertEqual((found["summary"], found["genre"]), ("", ""))
        self.assertEqual(found["dimensions"], "72 × 90 cm")
        self.assertEqual(found["year"], "1888")  # an unknown inception: the file's
        self.assertEqual(found["medium"], "Oil on canvas")  # canvas, no qualifier
        self.assertEqual(art.verdict(path), found)  # kept, not asked for ever
        self.assertNotIn("type", wikidata.painting("Q900041"))  # none of TYPES
        props = handlers.PluginHandlers({})._art_properties(art.overlay(found, {}))
        self.assertEqual(props["art_collection"], "Private collection")
        # no type names its kind, so the match is served as a painting
        self.assertEqual((found["kind"], props["art_kind"]), ("", "painting"))

    def test_an_unlabelled_collection_is_not_private(self):
        # The Starry Night's first collection has no English label: left out
        found = art.look_up(
            f"{FOLDER}Vincent Van Gogh - 'Starry Night' (1890).jpg", ALIVE
        )
        self.assertEqual(found["collection"], "Museum of Modern Art")
        name = art.Name("Vincent Van Gogh", "The Bedroom", (1888, 1888))
        artist = {"qid": "Q5582", "label": "Vincent van Gogh"}

        def collection(work):
            return art.fields(name, artist, "Q1", work, "")["collection"]

        self.assertEqual(
            collection({"collection": [None, "Musée d'Orsay"]}), "Musée d'Orsay"
        )
        self.assertIsNone(collection({"collection": [None, None]}))  # every one unknown
        self.assertEqual(collection({}), "")  # none at all

    def test_a_work_of_several_types_takes_the_first_in_types(self):
        name, artist = art.Name("Hokusai", "Wave", None), {"qid": "", "label": ""}
        for types, kind in (
            (["Q93184", "Q11060274"], "print"),  # Wikidata's row order aside
            (["Q125191", wikidata.PAINTING], "painting"),
            (["Q93184"], "drawing"),
            ([], ""),
        ):
            with self.subTest(types=types):
                work = {"type": types}
                self.assertEqual(art.fields(name, artist, "Q1", work, "")["kind"], kind)

    def test_verdict_kept_by_path_and_mtime(self):
        path = f"{FOLDER}Franz Marc - 'Tiger' (1912).jpg"
        MTIMES[path] = 100
        self.assertIsNone(art.verdict(path))
        self.assertEqual(art.look_up(path, ALIVE)["qid"], "Q2358487")
        asked = len(self.asked)
        self.assertEqual(art.verdict(path)["qid"], "Q2358487")
        self.assertEqual(len(self.asked), asked)  # from the cache
        MTIMES[path] = 200  # the file changed
        self.assertIsNone(art.verdict(path))

    def test_a_given_qid_is_the_match(self):
        path = f"{FOLDER}Franz Marc - 'Not a Title of His' [q2358487].jpg"
        found = art.look_up(path, ALIVE)
        self.assertEqual(found["qid"], "Q2358487")
        self.assertIn("painting Q2358487", self.asked)  # the given work was asked

    def test_a_given_qid_of_another_artist_is_ignored(self):
        # a typo'd id naming another painter's work: the name's search and title
        art.mark(FOLDER, True)  # the name's search: a marked folder's
        for given in ("Q45585", "Q999999999"):  # Van Gogh's Starry Night; no item
            with self.subTest(given=given):
                path = f"{FOLDER}Franz Marc - 'Tiger' (1912) [{given}].jpg"
                found = art.look_up(path, ALIVE)
                self.assertEqual(
                    (found["qid"], found["artist"]), ("Q2358487", "Franz Marc")
                )

    def test_a_given_qid_with_two_creators(self):
        # the file's artist among the work's creators is the one shown
        path = f"{FOLDER}Titian - 'Feast of the Gods' (1514) [Q900504].jpg"
        found = art.look_up(path, ALIVE)
        self.assertEqual((found["qid"], found["artist_qid"]), ("Q900504", "Q900506"))
        self.assertEqual(found["artist"], "Titian")

    def test_an_anonymous_creator_wins_only_by_name(self):
        art.mark(FOLDER, True)  # the name's search: a marked folder's
        named = f"{FOLDER}Edvard Munch - 'Portrait of a Lady' [Q900507].jpg"
        self.assertIsNone(art.look_up(named, ALIVE).get("artist_qid"))  # searched
        self.assertIn("search Edvard Munch", self.asked)
        unnamed = f"{FOLDER}Anonymous - 'Portrait of a Lady' [Q900507].jpg"
        found = art.look_up(unnamed, ALIVE)
        # credited as Wikidata labels it, with no artist to open
        self.assertEqual(
            (found["qid"], found["artist"], found["artist_qid"]),
            ("Q900507", "anonymous", ""),
        )
        # a verdict kept with the placeholder's id serves none, with nothing asked
        art.mark(FOLDER, True)
        kept = ApiCacheHandler().get(f"wikidata:file:{unnamed}")[0]
        kept["fields"]["artist_qid"] = "Q4233718"
        ApiCacheHandler().put(f"wikidata:file:{unnamed}", kept, 600)
        self.asked = []
        self.assertEqual(art.verdict(unnamed)["artist_qid"], "")
        self.assertEqual(self.serve(unnamed)["art_artist_qid"], "")
        self.assertEqual(dict(art.search("portrait", 30))[unnamed]["artist_qid"], "")
        self.assertEqual(self.asked, [])

    def test_a_creator_labelled_in_another_language(self):
        # a Japanese label never stands for a file's Latin name: the search, a miss
        art.mark(FOLDER, True)  # the name's search: a marked folder's
        path = f"{FOLDER}Utagawa Hiroshige - 'Sudden Shower' [Q900508].jpg"
        self.assertEqual(art.look_up(path, ALIVE), {})
        self.assertIn("search Utagawa Hiroshige", self.asked)
        # the label itself, as a file may name it: the match, the label shown
        path = f"{FOLDER}歌川広重 - 'Sudden Shower' [Q900508].jpg"
        self.assertEqual(art.look_up(path, ALIVE)["artist"], "歌川広重")

    def test_a_merged_id_resolves(self):
        # Wikidata keys a redirect's entity by the id asked: an old id still matches,
        # its fields asked under the id it went into (the query service has no other)
        path = f"{FOLDER}Edvard Munch - 'The Kiss by the Window' [Q900599].jpg"
        found = art.look_up(path, ALIVE)
        self.assertEqual((found["qid"], found["artist_qid"]), ("Q900500", "Q900501"))
        self.assertIn("painting Q900500", self.asked)

    def test_a_cut_artist_matches_by_id(self):
        # a creator's label over ARTIST_BYTES, cut in the saved name: still the match
        # by its id, the label shown whole, no search
        label = "Master of the Legend of Saint Ursula and Workshop " * 4
        self.assertGreater(len(label.encode()), art.ARTIST_BYTES)
        work, creator = "Q900530", "Q900531"
        with mock.patch.dict(
            ENTITIES, {work: ("Untitled", (creator,)), creator: (label.strip(), ())}
        ):
            name = art.tagged(art.save_name(label, "Untitled", "1490", work), work)
            found = art.look_up(f"{FOLDER}{name}.jpg", ALIVE)
            self.assertEqual((found["qid"], found["artist"]), (work, label.strip()))
            self.assertFalse([a for a in self.asked if a.startswith("search")])
            # another artist's name, cut or not, is no match by id
            other = art.save_name("Master of the Legend " * 10, "Untitled", "", work)
            other = art.tagged(other, work)
            self.assertEqual(art.look_up(f"{FOLDER}{other}.jpg", ALIVE), {})

    def test_no_title_is_untitled(self):
        # a work with no English title: the file's, Untitled as Save to Pictures
        # names it; one titled by its own id (saved before Untitled), or none, too
        art.mark(FOLDER, True)
        sketch = "Q900510"
        with mock.patch.dict(ENTITIES, {sketch: ("", ("Q44054",))}):
            for name, title in (
                (f"Franz Marc - 'Untitled' (1912) [{sketch}].jpg", "Untitled"),
                (f"Franz Marc - '{sketch}' [{sketch}].jpg", "Untitled"),
                (f"Franz Marc - (1912) [{sketch}].jpg", "Untitled"),
                (f"Franz Marc - 'Q1' [{sketch}].jpg", "Q1"),  # another id: a title
            ):
                with self.subTest(name=name):
                    found = art.look_up(f"{FOLDER}{name}", ALIVE)
                    self.assertEqual((found["qid"], found["title"]), (sketch, title))
        # a verdict kept titled by its id, before Untitled: read, served and searched
        # as Untitled, with nothing asked
        path = f"{FOLDER}Franz Marc - '{sketch}' [{sketch}].jpg"
        kept = ApiCacheHandler().get(f"wikidata:file:{path}")[0]
        kept["fields"]["title"] = sketch
        ApiCacheHandler().put(f"wikidata:file:{path}", kept, 600)
        self.asked = []
        self.assertEqual(art.verdict(path)["title"], "Untitled")
        self.assertEqual(self.serve(path)["art_title"], "Untitled")
        self.assertEqual(dict(art.search(sketch, 30))[path]["title"], "Untitled")
        plugin = handlers.PluginHandlers({"info": "art_search", "query": sketch})
        self.assertEqual([item["label"] for item in plugin.art_search()], ["Untitled"])
        self.assertEqual(self.asked, [])
        # one whose id merged since: kept under the id it went into, titled by its own
        merged = f"{FOLDER}Edvard Munch - 'Q900599' [Q900599].jpg"
        art.look_up(merged, ALIVE)
        kept = ApiCacheHandler().get(f"wikidata:file:{merged}")[0]
        kept["fields"]["title"] = "Q900599"
        ApiCacheHandler().put(f"wikidata:file:{merged}", kept, 600)
        found = art.verdict(merged)
        self.assertEqual((found["qid"], found["title"]), ("Q900500", "Untitled"))
        self.assertEqual(dict(art.search("q900599", 30))[merged]["title"], "Untitled")

    def test_accents_case_and_punctuation_aside(self):
        path = f"{FOLDER}EDVARD MUNCH - 'The Kiss by the Window' [Q900500].jpg"
        found = art.look_up(path, ALIVE)
        self.assertEqual(
            (found["artist_qid"], found["artist"]), ("Q900501", "Edvard Munch")
        )

    def test_a_miss_is_kept(self):
        path = f"{FOLDER}Natalia Goncharova - Los Gatos (1913).jpg"
        self.assertEqual(art.look_up(path, ALIVE), {})
        self.assertEqual(art.verdict(path), {})
        self.assertEqual(
            art.look_up("/pictures/IMG_2041.jpg", ALIVE), {}
        )  # no artist: no ask
        self.assertEqual(self.asked, ["search Natalia Goncharova", "works Q232391"])
        # an artist of quote marks or punctuation alone: none, so nothing searched,
        # even with an id
        for name in (
            "'' - 'Madonna' (1894).jpg",
            "“” - 'Madonna' [Q18890420].jpg",
            "„“ - 'Madonna'.jpg",
            "«» - 'Madonna'.jpg",
            "... - 'Madonna'.jpg",
            "_ - 'Madonna'.jpg",
            "() - 'Madonna'.jpg",
        ):
            with self.subTest(name=name):
                self.assertEqual(art.fold(art.parse(name).artist), "")
                self.assertEqual(art.look_up(f"{FOLDER}{name}", ALIVE), {})
        self.assertEqual(len(self.asked), 2)
        self.assertEqual(art.look_up(f"{FOLDER}Nobody Known - Untitled.jpg", ALIVE), {})

    def test_no_answer_keeps_no_verdict(self):
        path = f"{FOLDER}Franz Marc - 'Foxes' (1913).jpg"
        self.refuse = HttpError(None)  # unreachable
        self.assertIsNone(art.look_up(path, ALIVE))
        self.assertIsNone(art.verdict(path))
        self.refuse, self.asked = None, []
        self.assertIsNone(
            art.look_up(path, ALIVE)
        )  # within the failure's wait: not asked
        self.assertEqual(self.asked, [])
        ApiCacheHandler().expire("wikidata:%")  # the wait is over
        self.assertEqual(art.look_up(path, ALIVE)["qid"], "Q28839414")

    def test_429_holds_the_queue_and_the_look_up_waits_it_out(self):
        # a busy queue, as a 429 holds it: the look-up, aside, waits a second at a
        # time while it is live (wikidata_details.answer), then asks once it frees
        path, queue, waits = f"{FOLDER}Franz Marc - 'Foxes' (1913).jpg", "q.next", []
        self.addCleanup(HOME.clearProperty, queue)
        self.addCleanup(HOME.clearProperty, f"{queue}.held")

        def wait(monitor, seconds=0):
            if seconds == 1:  # the look-up's, not a queued request's
                self.assertEqual(self.asked, [])  # nothing sent while the hold stands
                self.refuse = None
                HOME.setProperty(queue, "0")  # the hold passes
                HOME.setProperty(f"{queue}.held", "0")
            waits.append(seconds)
            return False

        self.refuse = HttpError(429, retry_after=60)
        with (
            mock.patch.object(wikidata, "NEXT_CALL", queue),
            mock.patch.object(Monitor, "waitForAbort", wait),
        ):
            self.assertEqual(art.look_up(path, ALIVE)["qid"], "Q28839414")
        self.assertEqual(waits.count(1), 1)
        self.assertEqual(self.asked[0], "search Franz Marc")  # asked again, once

    def test_stopped_during_the_queue_wait_asks_nothing(self):
        on = [True]
        self.enterContext(
            mock.patch.object(wikidata, "NEXT_CALL", "copacetic.wikidata_next")
        )
        HOME.setProperty(wikidata.NEXT_CALL, f"{time.time() + 1}")  # a slot ahead

        def off(monitor, seconds):
            on[0] = False  # the setting turned off while the call waits its slot
            return False

        with mock.patch.object(Monitor, "waitForAbort", off):
            path = f"{FOLDER}Franz Marc - 'Foxes' (1913).jpg"
            self.assertIsNone(art.look_up(path, lambda: on[0]))
        self.assertEqual(self.asked, [])

    def test_stopped_during_the_last_wait_keeps_no_verdict(self):
        # the last call's stale row (no works listed) comes back: no miss is kept
        on, cache_ = [True], ApiCacheHandler()
        self.enterContext(
            mock.patch.object(wikidata, "NEXT_CALL", "copacetic.wikidata_next")
        )
        painter = {"qid": "Q44054", "label": ""}  # found, fresh
        cache_.put("wikidata:artist:franzmarc", painter, cache.DAY)
        cache_.put("wikidata:works:Q44054", [], -10)
        HOME.setProperty(wikidata.NEXT_CALL, f"{time.time() + 1}")  # a slot ahead

        def off(monitor, seconds):
            on[0] = False
            return False

        path = f"{FOLDER}Franz Marc - 'Foxes' (1913).jpg"
        with mock.patch.object(Monitor, "waitForAbort", off):
            self.assertIsNone(art.look_up(path, lambda: on[0]))
        self.assertEqual((self.asked, art.verdict(path)), ([], None))

    def test_refresh(self):
        path = f"{FOLDER}Franz Marc - 'Tiger' (1912).jpg"
        art.look_up(path, ALIVE)
        self.asked = []
        actions.art_details_refresh(path)  # the folder isn't marked: nothing sent
        self.assertEqual(self.asked, [])
        art.mark(FOLDER, True)
        with mock.patch.object(utilities.ADDON, "getSettingBool", lambda key: False):
            actions.art_details_refresh(path)  # the setting off: nothing sent
        self.assertEqual(self.asked, [])
        HOME.setProperty("art_details_refresh", path)  # read as written, no decode
        actions.art_details_refresh(prop="art_details_refresh")
        self.assertEqual(
            self.asked, ["search Franz Marc", "works Q44054", "painting Q2358487"]
        )
        self.assertEqual(art.verdict(path)["qid"], "Q2358487")

    def test_refresh_does_nothing_on_a_busy_queue(self):
        # each press is a script of its own, which would only give up: the verdict
        # stays, so its serve doesn't drop the details for one serve and rebuild them
        # any host's queue: the look-up would wait on Wikipedia's or the wiki API's too
        path, queue, ring = f"{FOLDER}Franz Marc - 'Tiger' (1912).jpg", "q.next", []
        art.mark(FOLDER, True)
        art.look_up(path, ALIVE)
        self.asked = []
        HOME.setProperty(queue, f"{time.time() + 60}")
        self.addCleanup(HOME.clearProperty, queue)
        for name in ("NEXT_CALL", "API_NEXT", "WIKIPEDIA_NEXT"):
            with (
                mock.patch.object(wikidata, name, queue),
                mock.patch("resources.lib.service.serve.ring", ring.append),
            ):
                actions.art_details_refresh(path, ring="serve?lists=9000")
            self.assertEqual((self.asked, ring), ([], []))
            self.assertEqual(art.verdict(path)["qid"], "Q2358487")  # kept, not stale
            self.assertTrue(wikidata.kept("painting", "Q2358487")[1])

    def test_forget_drops_its_own_file_only(self):
        mine, other = f"{FOLDER}Tiger_%.jpg", f"{FOLDER}TigerX12.jpg"  # LIKE would
        for path in (mine, other):
            art.look_up(path, ALIVE)  # no " - ": a miss, kept
        art.forget(mine)
        self.assertIsNone(art.verdict(mine))
        self.assertEqual(art.verdict(other), {})

    def test_folders(self):
        self.assertEqual(art.mark("/pictures/Art", True), ["/pictures/Art/"])
        folders = art.mark("smb://nas/Art/", True)
        self.assertTrue(art.covers(folders, "/pictures/Art/Munch/Scream.jpg"))
        self.assertFalse(art.covers(folders, "/pictures/Artists/Scream.jpg"))
        self.assertEqual(art.mark("/pictures/Art/", False), ["smb://nas/Art/"])
        self.assertEqual(paths.without_user("smb://ash:pw@nas/Art/"), "smb://nas/Art/")
        self.assertEqual(paths.folder("C:\\Art"), "C:\\Art\\")

    def test_folder_action_publishes(self):
        with (
            mock.patch.object(actions, "infolabel", lambda label: "smb://nas/"),
            mock.patch.object(actions, "json_call"),
        ):
            actions.art_details_folder("smb://ash:pw@nas/Art/", mark="true")
            self.assertEqual(HOME.getProperty("art_details_marked"), "smb://nas/Art/")
            self.assertEqual(HOME.getProperty("art_details_unmarked"), "")
            actions.art_details_folder("smb://nas/Art/")
            # inside an archive the inner URL keeps its password: refused
            actions.art_details_folder("zip://smb%3a%2f%2fash%3apw%40nas/", mark="true")
        self.assertEqual(HOME.getProperty("art_details_unmarked"), "smb://nas/Art/")
        self.assertEqual(art.marked(), [])

    def library(self):
        """A folder of three paintings, one in each of two subfolders, beside a file
        Kodi doesn't show as a picture and an archive it lists as a folder."""
        root = Path(tempfile.mkdtemp()) / "Art"
        files = (
            "Edvard Munch - The 'Scream' (1893).jpg",
            "notes.txt",
            "Franz Marc - Prints.cbz",
            "Marc/Franz Marc - 'Tiger' (1912).jpg",
            "Hokusai/Katsushika Hokusai - 'Behind the Great Wave at Kanagawa' (1823).jpg",
        )
        for name in files:
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_bytes(b"")
        return f"{root}/"

    def kept(self, root):
        """The pictures under root with a verdict kept, by artist."""
        return sorted(
            Path(p).name.split(" - ")[0] for p in art.pictures(root) if art.verdict(p)
        )

    def walking(self):
        """The service's walker thread run inline, as the walk starts it."""
        thread = lambda target, daemon: SimpleNamespace(start=target)  # noqa: E731
        self.enterContext(mock.patch.object(art, "Thread", thread))
        art.WALKS.unlink(missing_ok=True)
        art._tried.clear()

    def start(self):
        """The service's next start: a new process, its walks resumed."""
        art._tried.clear()
        art.walk()

    def test_folder_look_up_walks_its_subfolders(self):
        # the action marks the folder and hands it to the service, which walks it
        self.walking()
        root, heard = self.library(), []

        def notify(method, params, parent):
            heard.append((params["sender"], f"Other.{params['message']}"))
            heard[-1] += (json.dumps(params["data"]),)

        with mock.patch.object(actions, "json_call", notify):
            actions.art_details_folder(root, mark="true")
            actions.art_details_folder(root)  # unmarking hands nothing over
        self.assertEqual(len(heard), 1)
        art.mark(root, True)
        service = object.__new__(monitor.Monitor)
        service.player_monitor = None  # any skin: the action is public
        service.onNotification(*heard[0])
        self.assertEqual(len([*art.pictures(root)]), 3)  # the .txt and .cbz aren't
        found = {
            Path(p).name.split(" - ")[0]: art.verdict(p) for p in art.pictures(root)
        }
        self.assertEqual(
            {name: fields["qid"] for name, fields in found.items()},
            {
                "Edvard Munch": "Q471379",
                "Franz Marc": "Q2358487",  # in Marc/
                "Katsushika Hokusai": "Q252485",  # in Hokusai/
            },
        )
        self.assertEqual(art.walks(), [])  # walked whole: off the queue
        asked = len(self.asked)
        art.walk(root)  # each kept: none asked again
        self.assertEqual((len(self.asked), art.walks()), (asked, []))

    def test_a_walk_cut_short_resumes_at_start(self):
        # Wikidata down: nothing kept, the folder stays queued; the service's next
        # start walks it again, kept verdicts skipped
        self.walking()
        root = self.library()
        art.mark(root, True)
        self.refuse = HttpError(503)
        art.walk(root)
        self.assertEqual((self.kept(root), art.walks()), ([], [root]))
        self.refuse = None
        ApiCacheHandler().clear("wikidata:%")  # past TTL_DOWN
        self.start()  # the service's start
        self.assertEqual(len(self.kept(root)), 3)
        self.assertEqual(art.walks(), [])
        # the setting off at start: a queued walk waits, nothing listed or asked
        art.mark(root, False)
        art.mark(root, True)
        art._queue(root, 0)
        with mock.patch.object(utilities.ADDON, "getSettingBool", lambda key: False):
            self.start()
        self.assertEqual(art.walks(), [root])

    def test_a_share_offline_stays_queued(self):
        # Kodi lists a share it can't reach as empty: the walk isn't done, and the
        # next start walks it once the share is back; an empty folder that is there is
        self.walking()
        root = self.library()
        art.mark(root, True)
        offline = mock.patch.object(art.xbmcvfs, "listdir", lambda path: ([], []))
        with offline, mock.patch.object(art.xbmcvfs, "exists", lambda path: False):
            art.walk(root)
        self.assertEqual((self.asked, art.walks()), ([], [root]))
        self.start()  # the next start, the share back
        self.assertEqual((len(self.kept(root)), art.walks()), (3, []))
        empty = Path(tempfile.mkdtemp())
        art.mark(f"{empty}/", True)
        art.walk(f"{empty}/")
        self.assertEqual(art.walks(), [])

    def test_a_picture_never_answered_leaves_in_time(self):
        # Wikidata refuses every time: the folder stays WALK_RUNS walks, then leaves
        self.walking()
        root = self.library()
        art.mark(root, True)
        self.refuse = HttpError(400)
        art.walk(root)
        for start in range(1, art.WALK_RUNS):
            self.assertEqual(art.walks(), [root], start)
            self.start()  # the next start
        self.assertEqual((self.kept(root), art.walks()), ([], []))

    def test_marked_again_while_walking_another(self):
        # a folder stopped earlier in a walk, marked again while the walker is on
        # another folder: walked in the same session, not at the next start
        self.walking()
        first, second = self.library(), self.library()
        art.mark(second, True)
        for root in (first, second):
            art._queue(root, 0)  # first unmarked: its walk stops at its first picture
        look_up = art.look_up

        def mark_first_again(path, live):
            if path.startswith(second) and first not in art.marked():
                art.mark(first, True)
                art.walk(first)  # its walker finds the lock held
            return look_up(path, live)

        with mock.patch.object(art, "look_up", mark_first_again):
            art.walk()
        self.assertEqual((len(self.kept(first)), len(self.kept(second))), (3, 3))
        self.assertEqual(art.walks(), [])

    def test_one_walk_at_a_time(self):
        # a mark while a walk runs queues; the running walker takes it on after
        self.walking()
        first, second = self.library(), self.library()
        for root in (first, second):
            art.mark(root, True)
        art._walker.acquire()  # a walk is running
        art.walk(first)
        self.assertEqual((art.walks(), self.asked), ([first], []))
        art._walker.release()
        art.walk(second)  # the walker walks both, oldest first
        self.assertEqual(art.walks(), [])
        self.assertEqual((len(self.kept(first)), len(self.kept(second))), (3, 3))

    def test_only_real_folders_walk(self):
        # a multi-folder source, a UPnP server or an archive: never listed or queued
        self.walking()
        listed = []
        with mock.patch.object(art.xbmcvfs, "listdir", lambda p: listed.append(p)):
            for path in (
                "multipath://%2fa%2f/%2fb%2f/",
                "upnp://uuid/1$2/",
                "zip://x.zip/",
                "plugin://plugin.image.x/",
            ):
                art.walk(path)
        self.assertEqual((listed, art.walks()), ([], []))
        for path in ("/pictures/Art/", "C:\\Art\\", "smb://nas/Art/", "nfs://nas/a/"):
            self.assertTrue(paths.walkable(path), path)

    def test_folder_look_up_stops(self):
        # unmarked after its first picture: the walk stops, and leaves the queue
        self.walking()
        root = self.library()
        art.mark(root, True)
        looked = []

        def unmark(path, live):
            looked.append(path)
            art.mark(root, False)  # Stop looking up, after the first picture

        with mock.patch.object(art, "look_up", unmark):
            art.walk(root)
        self.assertEqual((len(looked), art.walks()), (1, []))

    def test_folder_look_up_waits_for_the_queues(self):
        # a queue booked past MAX_WAIT (a picture rested on): the walk waits a second
        # at a time, and Kodi's exit during the wait ends it, still queued
        self.walking()
        root = self.library()
        art.mark(root, True)
        busy = iter([True, True, False] + [False] * 9)
        waits = []
        with (
            mock.patch.object(art, "busy", lambda queue: next(busy)),
            mock.patch.object(
                Monitor, "waitForAbort", lambda self, seconds=0: waits.append(seconds)
            ),
        ):
            self.assertEqual(art.look_up_folder(root), 0)  # none unanswered
        self.assertEqual(waits, [1, 1])
        self.assertEqual(len(self.kept(root)), 3)
        ApiCacheHandler().clear("wikidata:%")
        with (
            mock.patch.object(art, "busy", lambda queue: True),
            mock.patch.object(Monitor, "waitForAbort", lambda self, seconds=0: True),
        ):
            art.walk(root)
        self.assertEqual((self.kept(root), art.walks()), ([], [root]))

    def serve(self, path, params="", again=None):
        query = f"info=art_details{params}&folder={FOLDER}&path={path}"
        plugin = handlers.PluginHandlers(
            dict(p.split("=", 1) for p in query.split("&")), again=again, query=query
        )
        return plugin.art_details()[0]["properties"]

    def test_serve(self):
        path = f"{FOLDER}Vincent Van Gogh - 'Starry Night' (1890).jpg"
        self.assertEqual(self.serve(path), {})  # an unmarked folder: nothing sent
        self.assertEqual(self.asked, [])
        art.mark(FOLDER, True)
        self.assertEqual(self.serve(path), {})  # a plugin call: kept verdicts only
        self.assertEqual(self.asked, [])
        art.look_up(path, ALIVE)
        props = self.serve(path)
        self.assertEqual(HOME.getProperty("art_details_folder"), FOLDER)
        self.assertEqual(HOME.getProperty("art_details_checked"), FOLDER)
        self.assertEqual(
            [props[f"art_chip{n}"] for n in range(1, 5)],
            [
                "Oil on canvas",
                "landscape art",
                "Museum of Modern Art",
                "73.7 × 92.1 cm",
            ],
        )
        self.assertEqual(props["art_depicts"], "star, Moon, cypress")
        with mock.patch.object(utilities.ADDON, "getSettingBool", lambda key: False):
            self.assertEqual(self.serve(path), {})  # off: nothing
        # no folder (picture info over the slideshow): the listing's state stays
        query = f"info=art_details&path={path}"
        plugin = handlers.PluginHandlers({"info": "art_details"}, query=query)
        HOME.setProperty("art_details_checked", "/listing/")
        self.assertEqual(
            plugin.art_details()[0]["properties"]["art_title"], "The Starry Night"
        )
        self.assertEqual(HOME.getProperty("art_details_checked"), "/listing/")

    def asides(self):
        """The aside workers not started; the test drains them by hand."""
        started = []
        thread = lambda target, daemon: mock.Mock(start=lambda: started.append(target))
        self.enterContext(mock.patch.object(cache, "Thread", thread))
        for queue in (art.ASIDES, art.PAGES, art.TILES):
            self.addCleanup(queue.asked.clear)
            self.addCleanup(queue.queue.clear)
            self.addCleanup(setattr, queue, "running", 0)
        return started

    def test_served_looks_up_aside(self):
        started = self.asides()
        art.mark(FOLDER, True)
        path = f"{FOLDER}Franz Marc - 'Tiger' (1912).jpg"
        asker = mock.Mock(current=lambda: True)
        self.assertEqual(self.serve(path, again=asker), {})  # none yet: blank
        self.assertEqual(self.asked, [])  # the serve itself sends nothing
        self.assertEqual(len(started), 1)
        art.ASIDES._drain()  # the worker, here
        asker.assert_called_once()
        self.assertEqual(self.serve(path, again=asker)["art_title"], "Tiger")

    def test_aside_skips_what_no_one_wants(self):
        self.asides()
        art.mark(FOLDER, True)
        path = f"{FOLDER}Franz Marc - 'Tiger' (1912).jpg"
        gone = mock.Mock(current=lambda: False)
        art.ASIDES.ask(path, gone)
        art.ASIDES._drain()
        self.assertEqual((self.asked, gone.call_count), ([], 1))  # owed, not fetched
        art.mark(FOLDER, False)  # unmarked while it waited: still nothing sent
        waiting = mock.Mock(current=lambda: True)
        art.ASIDES.ask(path, waiting)
        art.ASIDES._drain()
        self.assertEqual((self.asked, waiting.call_count), ([], 0))

    def test_an_asker_that_raises_spoils_no_other_ask(self):
        self.asides()
        queue = cache.Asides(lambda key, live: key.upper())
        later = mock.Mock(current=lambda: True)

        def boom():
            queue.ask("a", later)  # a newer arrival asks while this one is told
            raise RuntimeError("an asker")

        first = mock.Mock(current=lambda: True, side_effect=boom)
        other = mock.Mock(current=lambda: True)
        queue.ask("a", first)
        queue.ask("a", other)
        with mock.patch.object(cache.log, "exception") as logged:
            queue._drain()
        logged.assert_called_once()  # the error, with its traceback
        other.assert_called_once()  # told, whatever the first did
        later.assert_called_once()  # its own fetch, in turn: not dropped
        self.assertEqual((queue.asked, queue.running), ({}, 0))

    def test_a_look_up_stops_when_the_setting_turns_off(self):
        self.asides()
        art.mark(FOLDER, True)
        on, answer = [True], self.answer

        def then_off(*args, **kwargs):
            found = answer(*args, **kwargs)
            on[0] = False  # turned off once the search has answered
            return found

        path = f"{FOLDER}Franz Marc - 'Tiger' (1912).jpg"
        asker = mock.Mock(current=lambda: True)
        with (
            mock.patch.object(wikidata.http, "get_json", then_off),
            mock.patch.object(utilities.ADDON, "getSettingBool", lambda key: on[0]),
        ):
            art.ASIDES.ask(path, asker)
            art.ASIDES._drain()
        self.assertEqual(
            self.asked, ["search Franz Marc"]
        )  # no works, painting, summary
        self.assertIsNone(art.verdict(path))  # no verdict: the next visit asks again
        asker.assert_not_called()

    def test_only_pictures_are_looked_up(self):
        self.asides()
        art.mark(FOLDER, True)
        asker = mock.Mock(current=lambda: True)
        for name in ("Franz Marc - Tiger (1912).mkv", "Franz Marc - Tiger (1912).cbz"):
            self.assertEqual(self.serve(f"{FOLDER}{name}", again=asker), {})
        self.assertEqual(art.ASIDES.queue, deque())

    def test_folder_state(self):
        art.mark(f"{FOLDER}Munch/", True)
        self.serve(f"{FOLDER}Munch/")
        self.assertEqual(HOME.getProperty("art_details_marked"), f"{FOLDER}Munch/")
        self.serve(f"{FOLDER}Munch/Prints/")  # under a marked folder: neither item
        self.assertEqual(HOME.getProperty("art_details_marked"), "")
        self.assertEqual(HOME.getProperty("art_details_unmarked"), "")
        self.serve(f"{FOLDER}Marc/")
        self.assertEqual(HOME.getProperty("art_details_unmarked"), f"{FOLDER}Marc/")
        self.assertEqual(HOME.getProperty("art_details_folder"), "")

    def test_served_chips_and_summary_fitted(self):
        art.mark(FOLDER, True)
        metric = SimpleNamespace(getlength=lambda text: 10.0 * len(text))
        params = (
            "&chip_font=meta&chip_row=500&chip_gap=12&chip_padding=12&chip_max=360"
            "&chip_upper=true&summary_font=description_s&summary_width=700"
            "&summary_lines=2"
        )
        path = f"{FOLDER}Vincent Van Gogh - 'Starry Night' (1890).jpg"
        art.look_up(path, ALIVE)
        with patch_areas(skin_metric=lambda name: metric):
            props = self.serve(path, params)
        # 130 + 24 twice and a gap: 320; the collection's 224 would end at 556, so
        # it's left out and the dimensions' 164 end at 496
        self.assertEqual(
            (props["art_chip1"], props["art_chip2"], props["art_chip3"]),
            ("Oil on canvas", "landscape art", "73.7 × 92.1 cm"),
        )
        self.assertNotIn("art_chip4", props)
        # two lines of 70 characters: the first sentence, not a cut second
        first = FIXTURE["summaries"]["The Starry Night"].partition(". ")[0]
        self.assertEqual(props["art_summary"], f"{first}.")

    def test_served_summary_cut_to_one_line(self):
        # Exhibition's line: the first sentence where it fits, else words and "..."
        art.mark(FOLDER, True)
        metric = SimpleNamespace(getlength=lambda text: 10.0 * len(text))
        params = "&summary_font=description_l&summary_width={}&summary_lines=1"
        path = f"{FOLDER}Vincent Van Gogh - 'Starry Night' (1890).jpg"
        art.look_up(path, ALIVE)
        with patch_areas(skin_metric=lambda name: metric):
            line = lambda width: self.serve(path, params.format(width))["art_summary"]
            first = FIXTURE["summaries"]["The Starry Night"].partition(". ")[0]
            self.assertEqual(line(1050), f"{first}.")  # 103 of 105 characters
            cut = "The Starry Night is an oil-on-canvas painting by the..."  # 55 of 60
            self.assertEqual(line(600), cut)

    def test_the_about_band(self):
        # story_bio: two chips of Depicts, then the collection (a private one's
        # words), fitted as a Biography band; none of it without story_bio
        art.mark(FOLDER, True)
        starry = f"{FOLDER}Vincent Van Gogh - 'Starry Night' (1890).jpg"
        bedroom = f"{FOLDER}Vincent Van Gogh - The Bedroom (1888).jpg"
        for path in (starry, bedroom):
            art.look_up(path, ALIVE)
        band = (
            "&story_chip_font=meta&story_chip_gap=15&story_chip_padding=12"
            "&story_gap=60&story_width={}"
        )
        bio = "&story_bio=true" + band
        served = lambda path, params: {
            k: v
            for k, v in self.serve(path, params).items()
            if k.startswith("wikidata_")
        }
        ten_wide = SimpleNamespace(getlength=lambda text: 10.0 * len(text))
        with patch_areas(skin_metric=lambda name: ten_wide):
            self.assertEqual(served(starry, band.format(1480)), {})  # not asked
            depicts = {"wikidata_depicts_1": "star", "wikidata_depicts_2": "Moon"}
            self.assertEqual(
                served(starry, bio.format(1480)),
                depicts | {"wikidata_collection_1": "Museum of Modern Art"},
            )
            # 10 a character and 24: 64 + 15 + 64 + 60 + 224 = 427; Collection goes
            # first, then Depicts' second chip
            self.assertIn("wikidata_collection_1", served(starry, bio.format(427)))
            self.assertEqual(served(starry, bio.format(426)), depicts)
            self.assertEqual(
                served(starry, bio.format(142)), {"wikidata_depicts_1": "star"}
            )
            private = served(bedroom, bio.format(1480))
        self.assertEqual(private["wikidata_collection_1"], "Private collection")

    # Artist page

    def artist(self, params="", again=None):
        """The art_artist serve's item for Turner."""
        query = f"info=art_artist&qid={TURNER}{params}"
        plugin = handlers.PluginHandlers(
            dict(p.split("=", 1) for p in query.split("&")), again=again, query=query
        )
        return plugin.art_artist()[0]

    def rail(self, kind, again=None):
        """The art_rail serve's items for one of Turner's rails."""
        params = {"info": "art_rail", "kind": kind, "qid": TURNER}
        return list(handlers.PluginHandlers(params, again=again).art_rail())

    def test_artist_page(self):
        with mock.patch.object(art, "getLocalizedString", MONTHS.get):
            art._ask(("painter", TURNER), ALIVE)
            item = self.artist()
        self.assertEqual(self.asked, [f"artist {TURNER}", "summary J. M. W. Turner"])
        self.assertEqual(item["label"], "J. M. W. Turner")
        # the portrait fetched by the helper with the page, its local file the thumb
        portrait = (
            "https://commons.wikimedia.org/wiki/Special:FilePath/"
            "Turner%20selfportrait.jpg?width=960"
        )
        self.assertEqual(self.fetched, [portrait])
        thumb = Path(item["art"]["thumb"])
        self.assertEqual(thumb.parent, commons.FOLDER)
        self.assertEqual(thumb.read_bytes(), jpeg_of(portrait))  # kept as it came
        props = item["properties"]
        self.assertEqual(
            {
                k.removeprefix("art_"): v
                for k, v in props.items()
                if k != "art_biography"
            },
            {
                "name": "J. M. W. Turner",
                "occupation": "Painter",  # painter first, whatever Wikidata's order
                "life": "1775–1851",
                "born": "23 April 1775, Maiden Lane, London",  # the unknown place out
                "died": "1851, Cheyne Walk, London",  # year-precise: the year alone
                "teacher": "Joshua Reynolds, Thomas Malton",  # the unlabelled one out
                "teacher_more": "1",
                "movement": "Romanticism",
                "movement_more": "1",
                "nationality": "British",
                "paintings": "575",
                "influence": "Claude Lorrain, Thomas Girtin",
                "influence_more": "",
            },
        )
        self.assertTrue(props["art_biography"].startswith("Joseph Mallord William"))

    def test_the_biography_band(self):
        # story_bio: Member of on the line, two chips a column of Known for, Genre and
        # Worked in, fitted as the story band; none of it without story_bio
        band = (
            "&story_chip_font=meta&story_chip_gap=15&story_chip_padding=12"
            "&story_gap=60&story_width={}"
        )
        with mock.patch.object(art, "getLocalizedString", MONTHS.get):
            art._ask(("painter", TURNER), ALIVE)
            served = lambda params: {
                k: v
                for k, v in self.artist(params)["properties"].items()
                if k.startswith("wikidata_")
            }
            ten_wide = SimpleNamespace(getlength=lambda text: 10.0 * len(text))
            with patch_areas(skin_metric=lambda name: ten_wide):
                self.assertEqual(served(band.format(1480)), {})  # not asked
                bio = "&story_bio=true" + band
                self.assertEqual(
                    served(bio.format(1480)),
                    {
                        "wikidata_member_of": "Royal Academy of Arts",
                        # by sitelinks, not as Wikidata lists them
                        "wikidata_known_for_1": "Rain, Steam and Speed",
                        "wikidata_known_for_2": "The Fighting Temeraire",
                        "wikidata_genre_1": "landscape art",
                        "wikidata_genre_2": "marine art",
                        "wikidata_worked_in_1": "London",  # once
                        "wikidata_worked_in_2": "Venice",
                    },
                )
                # 10 a character and 24: 493 + 60 + 293 + 60 + 183 = 1089; Worked
                # in goes first (846 left), then Genre's trailing chip (707)
                self.assertIn("wikidata_worked_in_2", served(bio.format(1089)))
                fitted = served(bio.format(1088))
                self.assertNotIn("wikidata_worked_in_1", fitted)
                self.assertIn("wikidata_genre_2", fitted)
                self.assertNotIn("wikidata_genre_2", served(bio.format(845)))
                # the heading's lines, as the metadata serve's
                heading = "&heading_font=title_wide_xl&heading_width=100"
                props = self.artist(heading)["properties"]
                self.assertEqual(props["heading_lines"], "2")  # 150 in two lines
                # the line alone with no band width; cut as Based on
                line = "&story_bio=true&based_on_font=description_l&based_on_width=160"
                self.assertEqual(
                    served(line), {"wikidata_member_of": "Royal Academy..."}
                )
        # kept before the band was looked up: none of it
        found = art.page("painter", TURNER)[0]
        for kind in art.BIO_KINDS:
            found.pop(kind, None)
        self.assertEqual(
            art.artist_bio(found),
            {"member_of": [], "known_for": [], "genre": [], "worked_in": []},
        )

    def test_known_for_ranks_notable_and_famous_works_together(self):
        # Munch's shape: P800 names a minor Scream (2), the famous one comes from his
        # most-sitelinked works, and Vampire is in both, listed once
        work = "http://www.wikidata.org/entity/Q9{}"
        page = [
            ["known_for", work.format(1), "The Scream (version)", *[""] * 4, "2"],
            ["known_for", work.format(2), "Vampire", *[""] * 4, "18"],
            ["known_for", work.format(3), "The Scream", *[""] * 4, "80"],
            ["known_for", work.format(4), "Madonna", *[""] * 4, "34"],
            ["known_for", work.format(2), "Vampire", *[""] * 4, "18"],
        ]
        with mock.patch.dict(ARTIST["pages"], {"Q90": page}):
            known = art.artist_bio(wikidata.artist("Q90"))["known_for"]
        self.assertEqual(
            known, ["The Scream", "Madonna", "Vampire", "The Scream (version)"]
        )

    def test_known_for_notables_are_works_the_artist_made(self):
        # The query service filters, so this pins the query: Turner's P800 names the
        # Battle of Trafalgar (an event, 78 sitelinks); Michelangelo's St Peter's is
        # his as architect (P84), Blake's books as illustrator (P110)
        notable = re.search(
            r"\?artist wdt:P800 \?value[^}]*\}[^}]*\}", wikidata._ARTIST
        )
        self.assertIn(
            "FILTER EXISTS { ?value wdt:P170|wdt:P84|wdt:P110 ?artist }", notable[0]
        )

    def test_the_biography_band_masks_its_landing(self):
        # a stale page is marked pending, band or not: the skin dips the page when
        # the fresh one lands; a fresh page and a plugin call aren't
        started, asker = self.asides(), mock.Mock(current=lambda: True)
        with mock.patch.object(art, "getLocalizedString", MONTHS.get):
            art._ask(("painter", TURNER), ALIVE)
            self.assertNotIn("wikidata_pending", self.artist(again=asker)["properties"])
            ApiCacheHandler().expire(f"wikidata:{wikidata.PAGE}:{TURNER}")
            for params in ("&story_bio=true", ""):
                props = self.artist(params, again=asker)["properties"]
                self.assertEqual(props["wikidata_pending"], "true")
            self.assertNotIn("wikidata_pending", self.artist()["properties"])
        self.assertTrue(started)

    def test_first_country_and_a_death_alone(self):
        found = {
            "name": ["Wassily Kandinsky"],
            "died": [["1944-12-13T00:00:00Z", 11]],
            "nationality": [  # as the query answers: no set order
                ["Q183", 1928, "German"],
                ["Q34266", 0, "Russian"],
                ["Q142", 1939, "French"],
            ],
            "biography": "",
        }
        with mock.patch.object(art, "getLocalizedString", MONTHS.get):
            fields = art.artist_fields(found)
        self.assertEqual(fields["nationality"], "Russian")  # no start: the first
        self.assertEqual(fields["life"], "–1944")  # the death year alone
        self.assertEqual((fields["born"], fields["died"]), ("", "13 December 1944"))

    def test_a_given_id_is_the_match(self):
        # the work's creator by id: no painter search, whoever the name finds first
        namesake = f"{FOLDER}Edvard Munch - 'The Kiss by the Window' [Q900500].jpg"
        found = art.look_up(namesake, ALIVE)
        self.assertEqual((found["qid"], found["artist_qid"]), ("Q900500", "Q900501"))
        self.assertEqual(found["artist"], "Edvard Munch")
        self.assertEqual(
            self.asked,
            ["entities Q900500", "entities Q900501", "painting Q900500"],
        )
        # a creator Wikidata doesn't list as a painter: found by id all the same
        sculptor = f"{FOLDER}Auguste Rodin - 'The Thinker' (1904) [Q900502].jpg"
        found = art.look_up(sculptor, ALIVE)
        self.assertEqual((found["qid"], found["artist"]), ("Q900502", "Auguste Rodin"))
        self.assertNotIn("search Auguste Rodin", self.asked)
        # the namesake's ordinary file: the name's search, as before, nothing kept
        ordinary = f"{FOLDER}Edvard Munch - 'Madonna' (1894-1895).jpg"
        found = art.look_up(ordinary, ALIVE)
        self.assertEqual((found["qid"], found["artist_qid"]), ("Q1989780", "Q41406"))
        self.assertIn("search Edvard Munch", self.asked)

    def test_an_id_naming_no_work_is_ignored(self):
        art.mark(FOLDER, True)  # the name's search: a marked folder's
        for given in ("Q5", "Q4"):  # an item with no creator; no item at all
            with self.subTest(given=given):
                path = f"{FOLDER}Edvard Munch - 'Madonna' (1894-1895) [{given}].jpg"
                self.assertEqual(art.look_up(path, ALIVE)["qid"], "Q1989780")

    def test_refresh_keeps_a_given_id_the_match(self):
        art.mark(FOLDER, True)
        path = f"{FOLDER}Edvard Munch - 'The Kiss by the Window' [Q900500].jpg"
        art.look_up(path, ALIVE)
        self.asked = []
        actions.art_details_refresh(path)  # Look up again: asked afresh, by id
        self.assertEqual(
            self.asked,
            ["entities Q900500", "entities Q900501", "painting Q900500"],
        )
        self.assertEqual(art.verdict(path)["qid"], "Q900500")

    def test_refresh_of_a_merged_id_asks_its_old_item_again(self):
        art.mark(FOLDER, True)
        path = f"{FOLDER}Edvard Munch - 'The Kiss by the Window' [Q900599].jpg"
        art.look_up(path, ALIVE)
        self.asked = []
        actions.art_details_refresh(path)  # the old id's item, not only the new one's
        self.assertIn("entities Q900599", self.asked)
        self.assertEqual(art.verdict(path)["qid"], "Q900500")

    def test_refresh_marks_the_artist_page_stale(self):
        art.mark(FOLDER, True)
        path = f"{FOLDER}Franz Marc - 'Tiger' (1912).jpg"
        art.look_up(path, ALIVE)
        painter = art.verdict(path)["artist_qid"]
        cache_put = ApiCacheHandler().put
        cache_put(
            f"wikidata:{wikidata.PAGE}:{painter}", {"enwiki": ["Franz Marc"]}, 600
        )
        cache_put("wikidata:summary:franzmarc", "Franz Marc was a painter.", 600)
        for kind in wikidata.RAIL_KINDS.values():
            cache_put(f"wikidata:{kind}:{painter}", [], 600)
        page = [
            ("painter", painter),
            ("summary", "Franz Marc"),
            *((kind, painter) for kind in wikidata.RAILS),
        ]
        self.assertTrue(all(wikidata.kept(*key)[1] for key in page))  # fresh
        actions.art_details_refresh(path)
        for key in page:
            with self.subTest(key=key):
                self.assertFalse(wikidata.kept(*key)[1])  # stale: asked again

    def test_served_artist_asks_aside_once(self):
        started = self.asides()
        asker = mock.Mock(current=lambda: True)
        self.assertEqual(self.artist()["properties"], {})  # a plugin call: kept only
        self.assertEqual((self.asked, started), ([], []))
        self.assertEqual(self.artist(again=asker)["properties"], {})  # none yet
        self.assertEqual(self.asked, [])  # the serve itself sends nothing
        art.PAGES._drain()
        asker.assert_called_once()
        with mock.patch.object(art, "getLocalizedString", MONTHS.get):
            props = self.artist(again=asker)["properties"]
        self.assertEqual(props["art_name"], "J. M. W. Turner")
        self.assertEqual(len(started), 1)  # fresh: no second ask
        ApiCacheHandler().expire(f"wikidata:{wikidata.PAGE}:{TURNER}")
        with mock.patch.object(art, "getLocalizedString", MONTHS.get):
            self.artist(again=asker)  # stale: served, and asked again
        art.PAGES._drain()
        asker.assert_called_once()  # the same answer: no news

    def test_a_page_kept_by_an_older_query_is_asked_again(self):
        # under the unversioned key, as kept before Known for's filter
        ApiCacheHandler().put(f"wikidata:painter:{TURNER}", {"name": ["Old"]}, 600)
        self.assertEqual(wikidata.kept("painter", TURNER), (None, False))
        found = wikidata.artist(TURNER)
        self.assertEqual(self.asked, [f"artist {TURNER}"])
        self.assertEqual(wikidata.kept("painter", TURNER), (found, True))
        self.assertNotEqual(found["name"], ["Old"])

    def test_a_rail_kept_by_an_older_query_is_asked_again(self):
        # under the unversioned key, as kept before Known for's famous works
        ApiCacheHandler().put(f"wikidata:gallery:{TURNER}", [["Q1", "Old"]], 600)
        self.assertEqual(wikidata.kept("gallery", TURNER), (None, False))
        found = wikidata.rail("gallery", TURNER)
        self.assertEqual(self.asked, [f"gallery {TURNER}"])
        self.assertEqual(wikidata.kept("gallery", TURNER), (found, True))
        self.assertNotIn(["Q1", "Old"], found)

    def test_a_painting_kept_by_an_older_query_is_asked_again(self):
        # under the unversioned key, as kept before the query asked the work's type
        ApiCacheHandler().put("wikidata:painting:Q45585", {"title": ["Old"]}, 600)
        self.assertEqual(wikidata.kept("painting", "Q45585"), (None, False))
        found = wikidata.painting("Q45585")
        self.assertEqual(self.asked, ["painting Q45585"])
        self.assertEqual(wikidata.kept("painting", "Q45585"), (found, True))
        self.assertEqual(found["type"], [wikidata.PAINTING])

    def test_artist_page_stops_when_the_setting_turns_off(self):
        on, answer = [True], self.answer

        def then_off(*args, **kwargs):
            found = answer(*args, **kwargs)
            on[0] = False  # turned off once the artist has answered
            return found

        with (
            mock.patch.object(wikidata.http, "get_json", then_off),
            mock.patch.object(utilities.ADDON, "getSettingBool", lambda key: on[0]),
        ):
            art._ask(("painter", TURNER), ALIVE)
            self.assertIsNone(art._ask(("gallery", TURNER), ALIVE))
        self.assertEqual(self.asked, [f"artist {TURNER}"])  # no summary, no rail

    # Search

    def found(self, query):
        """The search's hits, by file name."""
        return [Path(path).name for path, _ in art.search(query, SEARCH_LIMIT)]

    def test_search_reads_kept_verdicts_only(self):
        art.mark(FOLDER, True)
        starry, tiger, gatos = (
            "Vincent Van Gogh - 'Starry Night' (1890).jpg",
            "Franz Marc - 'Tiger' (1912).jpg",
            "Natalia Goncharova - Los Gatos (1913).jpg",  # a miss
        )
        for name in (starry, tiger, gatos):
            art.look_up(f"{FOLDER}{name}", ALIVE)
        page = {"movement": [["Q1", "Der Blaue Reiter"]]}
        ApiCacheHandler().put(f"wikidata:{wikidata.PAGE}:Q44054", page, 600)
        self.asked = []
        self.assertEqual(self.found("starry"), [starry])  # the title
        self.assertEqual(self.found("van gogh"), [starry])  # the artist, word by word
        self.assertEqual(self.found("moon"), [starry])  # what it depicts
        self.assertEqual(self.found("modern art"), [starry])  # its collection
        self.assertEqual(self.found("blaue"), [tiger])  # its artist's kept movement
        self.assertEqual(self.found("gatos"), [gatos])  # a miss, by its file name
        # title, then artist, then the details, then the name; matches first
        self.assertEqual(self.found("a"), [starry, tiger, gatos])
        self.assertEqual(
            self.found(""), [tiger, starry]
        )  # no words: matches, by artist
        self.assertEqual(self.found("🌻 ⭐"), [])  # emoji alone: no word, no match
        self.assertEqual(self.found("cypress tiger"), [])  # every word, in one tier
        self.assertEqual(self.asked, [])  # nothing asked
        kept = ApiCacheHandler().get(f"wikidata:file:{FOLDER}{tiger}")[0]
        ApiCacheHandler().put(f"wikidata:file:{FOLDER}Tiger.mp4", kept, 600)
        self.assertEqual(self.found("tiger"), [tiger])  # a kept video never shows
        art.mark(FOLDER, False)
        self.assertEqual(self.found("starry"), [])  # marked folders only

    def test_search_serve(self):
        art.mark(FOLDER, True)
        path = f"{FOLDER}Vincent Van Gogh - 'Starry Night' (1890).jpg"
        art.look_up(path, ALIVE)
        plugin = handlers.PluginHandlers({"info": "art_search", "query": "starry"})
        (item,) = plugin.art_search()
        self.assertEqual(item["file"], path)  # Kodi's select shows the picture
        self.assertEqual(
            (item["label"], item["label2"]), ("The Starry Night", "Vincent van Gogh")
        )
        self.assertEqual(item["properties"]["art_year"], "1889")
        self.assertNotIn("art_summary", item["properties"])  # a rail shows none
        with mock.patch.object(utilities.ADDON, "getSettingBool", lambda key: False):
            self.assertEqual(list(plugin.art_search()), [])

    def test_search_query_and_limit(self):
        art.mark(FOLDER, True)
        rhone = f"{FOLDER}Vincent Van Gogh - 'Starry Night over The Rhone' (1888).jpg"
        starry = f"{FOLDER}Vincent Van Gogh - 'Starry Night' (1890).jpg"
        for path in (rhone, starry):
            art.look_up(path, ALIVE)

        def files(**params):
            plugin = handlers.PluginHandlers({"info": "art_search"} | params)
            return [item["file"] for item in plugin.art_search()]

        # set_search_query's JSON escapes, once Kodi's percent-encoding is decoded
        self.assertEqual(files(query="Rh\\u00f4ne"), [rhone])
        self.assertEqual(len(files(query="starry")), 2)
        self.assertEqual(files(query="starry", limit="1"), [rhone])  # the rail's limit
        self.gone.add(rhone)  # moved or deleted: dropped, the page not refilled
        self.assertEqual(files(query="starry", limit="1"), [])
        self.assertEqual(files(query="starry"), [starry])
        # Past U+FFFF: a surrogate pair of escapes, as _encode_query writes it
        rare = f"{FOLDER}Rare.jpg"
        kept = ApiCacheHandler().get(f"wikidata:file:{starry}")[0]
        kept["fields"] |= {"title": "Night \U00020000"}
        ApiCacheHandler().put(f"wikidata:file:{rare}", kept, 600)
        query = actions._encode_query("\U00020000 night", 1)
        self.assertEqual(files(query=unquote(query)), [rare])
        # A | and an &key= reach the handler percent-encoded, as _encode_query writes
        query = actions._encode_query("Starry | &Night=", 1)
        url = "?info=art_search&limit=30&query=" + query
        params = parse_plugin_argv(["", "", url])
        self.assertEqual(params["query"], "Starry | &Night=")  # no param of its own
        self.assertEqual(files(**params), [starry])

    def test_refresh_pictures_only(self):
        art.mark(FOLDER, True)
        actions.art_details_refresh(f"{FOLDER}Franz Marc - 'Tiger' (1912).mp4")
        self.assertEqual(self.asked, [])  # a video is never looked up

    def test_prefix_rows_exactly(self):
        cache = ApiCacheHandler()
        for key in ("x:a_b", "x:a%b", "x:aXb", "x:b"):
            cache.put(key, 1, 600)
        self.assertEqual([k for k, _ in cache.starting("x:a_")], ["x:a_b"])
        self.assertEqual([k for k, _ in cache.starting("x:a%")], ["x:a%b"])
        cache.clear("x:%")

    def test_rails(self):
        self.asides()
        asker = mock.Mock(current=lambda: True)
        self.assertEqual(self.rail("gallery", again=asker), [])
        art.PAGES._drain()
        dido, untitled = self.rail("gallery", again=asker)
        self.assertEqual(
            (dido["label"], dido["label2"]), ("Dido Building Carthage", "1815")
        )
        # the artist's own path: a list never follows it into another artist's rail
        self.assertTrue(dido["file"].endswith(f"/art_rail/{TURNER}/Q910201"))
        self.assertEqual(
            dido["properties"],
            {
                "qid": "Q910201",
                "full": "https://commons.wikimedia.org/wiki/Special:FilePath/"
                "Dido%20building%20Carthage.jpg?width=1920",
                "hide_add_remove_favourite": "true",  # a helper path: no favourite
                # a plugin call's params: no ask or focused, whose flip would re-list
                "rail": f"info=art_rail&kind=gallery&qid={TURNER}",
                "tiles": "0",  # no picture fetched yet
                "creator": TURNER,  # a work: the context menu's save items show
            },
        )
        # an icon for now: with no thumb Kodi gives a path of its own, that never loads
        self.assertEqual(dido["art"]["thumb"], "DefaultPicture.png")
        # no English label: Untitled, as it saves; its save items still show
        self.assertEqual((untitled["label"], untitled["label2"]), ("Untitled", ""))
        self.assertEqual(untitled["properties"]["creator"], TURNER)
        art.TILES._drain()  # the pictures, fetched aside, and the rail served again
        self.assertEqual(asker.call_count, 2)
        dido, untitled = self.rail("gallery")  # a plugin call reads the files
        self.assertEqual(Path(dido["art"]["thumb"]).parent, commons.FOLDER)
        self.assertEqual(dido["properties"]["tiles"], "2")
        art._ask(("similar", TURNER), ALIVE)
        art._ask(("influenced", TURNER), ALIVE)
        self.assertEqual([i["label"] for i in self.rail("similar")], ["John Constable"])
        self.assertNotIn("creator", self.rail("similar")[0]["properties"])  # an artist
        self.assertEqual(self.rail("influenced"), [])  # none: an empty rail
        self.assertEqual(self.rail("works"), [])  # not a rail: nothing asked
        self.assertEqual(
            self.asked,
            [f"gallery {TURNER}", f"similar {TURNER}", f"influenced {TURNER}"],
        )

    def test_a_rail_out_of_view_asks_nothing(self):
        # ask=false: kept answers listed, nothing asked of Wikidata or Commons; the
        # skin flips it once the rail can come into view, which serves it again
        self.asides()
        asker = mock.Mock(current=lambda: True)
        params = {"info": "art_rail", "kind": "similar", "qid": TURNER, "ask": "false"}
        rail = lambda: list(handlers.PluginHandlers(params, again=asker).art_rail())
        self.assertEqual(rail(), [])
        self.assertFalse(art.PAGES.queue)
        art._ask(("similar", TURNER), ALIVE)  # kept by another serve
        (constable,) = rail()
        self.assertEqual(constable["art"]["thumb"], "DefaultActor.png")
        self.assertFalse(art.TILES.queue)  # nor its pictures
        params["ask"] = "true"
        rail()
        self.assertEqual(len(art.TILES.queue), 1)

    def wait_out(self, queue, refused):
        """
        A Monitor wait that ends a 429's hold on its first one-second wait (a look-up
        waiting out a busy queue), after checking nothing was asked meanwhile.
        """
        waits = []

        def wait(monitor, seconds=0):
            if seconds == 1 and not waits.count(1):
                self.assertEqual(self.asked, refused)  # nothing sent while held
                self.refuse = None
                HOME.setProperty(queue, "0")  # the hold passes
                HOME.setProperty(f"{queue}.held", "0")
            waits.append(seconds)
            return False

        return wait, waits

    def test_an_open_page_fills_in_after_a_hold(self):
        # the query service holds its queue (a 429): a served rail's ask, aside,
        # waits it out while the page is open, then asks, and the rail is served again
        self.asides()
        queue, asker = "q.next", mock.Mock(current=lambda: True)
        self.addCleanup(HOME.clearProperty, queue)
        self.addCleanup(HOME.clearProperty, f"{queue}.held")
        self.refuse = HttpError(429, retry_after=60)
        wait, waits = self.wait_out(queue, [])
        with (
            mock.patch.object(wikidata, "NEXT_CALL", queue),
            mock.patch.object(Monitor, "waitForAbort", wait),
        ):
            self.assertEqual(self.rail("gallery", again=asker), [])
            art.PAGES._drain()
        self.assertEqual(waits.count(1), 1)
        self.assertEqual(self.asked, [f"gallery {TURNER}"])  # asked once, after it
        asker.assert_called()  # served again
        self.assertEqual(len(self.rail("gallery")), 2)

    def test_an_open_picture_fills_in_after_a_hold(self):
        # picture info's look-up, aside, waits out a held queue and is served again
        self.asides()
        art.mark(FOLDER, True)
        queue, asker = "q.next", mock.Mock(current=lambda: True)
        self.addCleanup(HOME.clearProperty, queue)
        self.addCleanup(HOME.clearProperty, f"{queue}.held")
        HOME.setProperty(queue, f"{time.time() + 100}")  # held for 100 s
        HOME.setProperty(f"{queue}.held", f"{time.time() + 100}")
        path = f"{FOLDER}Franz Marc - 'Tiger' (1912).jpg"
        wait, waits = self.wait_out(queue, [])
        with (
            mock.patch.object(wikidata, "NEXT_CALL", queue),
            mock.patch.object(Monitor, "waitForAbort", wait),
        ):
            self.assertEqual(self.serve(path, again=asker), {})
            art.ASIDES._drain()
        self.assertEqual(waits.count(1), 1)
        asker.assert_called_once()
        self.assertEqual(self.serve(path)["art_title"], "Tiger")

    def test_an_open_page_waits_out_each_hold(self):
        # a rail's ask refused by 429 after 429: while the page is open it waits out
        # each hold, one request a hold, and lands (N315); closed in the first hold,
        # it asks nothing more and serves nothing (N339)
        self.asides()
        queue, answer, calls = "q.next", self.answer, []
        self.addCleanup(HOME.clearProperty, queue)
        self.addCleanup(HOME.clearProperty, f"{queue}.held")

        def refusing(*args, **kwargs):
            calls.append(args)
            if len(calls) <= 3:
                raise HttpError(429, retry_after=60)
            return answer(*args, **kwargs)

        def free(monitor, seconds=0):  # the wait's end: the slot and the hold pass
            HOME.setProperty(queue, "0")
            HOME.setProperty(f"{queue}.held", "0")
            opened[0] = page
            return False

        for page in (False, True):
            calls[:], opened = [], [True]
            asker = mock.Mock(current=lambda: True, open=lambda: opened[0])
            with (
                mock.patch.object(wikidata, "NEXT_CALL", queue),
                mock.patch.object(wikidata.http, "get_json", refusing),
                mock.patch.object(Monitor, "waitForAbort", free),
            ):
                self.assertEqual(self.rail("gallery", again=asker), [])
                art.PAGES._drain()
            self.assertEqual((len(calls), asker.called), (4 if page else 1, page))
        self.assertEqual(self.asked, [f"gallery {TURNER}"])
        self.assertEqual(len(self.rail("gallery")), 2)

    def test_queries_paced_by_their_time(self):
        # the query service allows 60 s of query time a minute: the next query waits
        # as long as the last took, failed or not; the wiki's API isn't held by it
        queue = "q.next"
        self.addCleanup(HOME.clearProperty, queue)
        ticks = iter([100.0, 104.0, 200.0, 207.0])
        with (
            mock.patch.object(wikidata, "NEXT_CALL", queue),
            mock.patch.object(wikidata.time, "monotonic", lambda: next(ticks)),
            mock.patch.object(cache.time, "time", lambda: 1000.0),
        ):
            wikidata.sparql(wikidata._SEARCH % ("Turner", wikidata.PAINTER))
            self.assertEqual(float(HOME.getProperty(queue)), 1004.0)
            self.refuse = HttpError(None)  # a timed-out query took its time too
            with self.assertRaises(HttpError):
                wikidata.sparql(wikidata._SEARCH % ("Turner", wikidata.PAINTER))
            self.assertEqual(float(HOME.getProperty(queue)), 1007.0)
            HOME.setProperty(queue, "2000")  # a later slot, or a hold, stays
            cache.pace(queue, 1)
            self.assertEqual(HOME.getProperty(queue), "2000")

    # Commons pictures

    IMAGES = [
        f"http://commons.wikimedia.org/wiki/Special:FilePath/Work{n}.jpg"
        for n in range(art.SCREEN + 2)
    ]

    def scaled(self, images):
        """The URLs the helper asks Commons for, TILE wide."""
        return [commons.url(image, art.TILE) for image in images]

    def test_tiles_a_screen_at_a_time(self):
        # a served rail's missing pictures, fetched aside in screen order, a
        # screenful a turn, the rail served again after each; a plugin call asks none
        self.asides()
        asker = mock.Mock(current=lambda: True)
        self.assertEqual(art.tiles(self.IMAGES, None), [""] * len(self.IMAGES))
        self.assertFalse(art.TILES.queue)  # a plugin call asks nothing
        self.assertEqual(art.tiles(self.IMAGES, asker), [""] * len(self.IMAGES))
        art.TILES._drain()
        self.assertEqual(self.fetched, self.scaled(self.IMAGES[: art.SCREEN]))
        asker.assert_called_once()  # news: served again
        files = art.tiles(self.IMAGES, asker)  # that serve asks the rest
        self.assertEqual(sum(map(bool, files)), art.SCREEN)
        art.TILES._drain()
        self.assertEqual(self.fetched, self.scaled(self.IMAGES))
        self.assertEqual(asker.call_count, 2)
        self.assertTrue(all(art.tiles(self.IMAGES, asker)))
        self.assertFalse(art.TILES.queue)  # all in: nothing asked

    def test_a_refused_picture_waits_and_the_next_go_on(self):
        # a 404 keeps the slot empty for a week, not asked again; the turn goes on
        # past it until a screenful has landed
        broken, *rest = self.IMAGES[: art.SCREEN + 2]
        self.refuse_picture[commons.url(broken, art.TILE)] = HttpError(404)
        self.assertEqual(art._fetch_tiles(art.Row((broken, *rest)), ALIVE), art.SCREEN)
        self.assertEqual(self.fetched, self.scaled([broken, *rest[: art.SCREEN]]))
        self.fetched = []
        self.assertTrue(commons.refused(broken, art.TILE))
        self.assertEqual(
            art._fetch_tiles(art.Row((broken, *rest)), ALIVE), art.SCREEN + 1
        )
        self.assertEqual(self.fetched, self.scaled(rest[-1:]))  # not the broken one
        self.assertEqual(
            art._fetch_tiles(art.Row((broken, *rest)), ALIVE), art.SCREEN + 1
        )
        self.assertEqual(len(self.fetched), 1)  # nothing due: nothing asked

    def test_a_turn_where_nothing_lands_goes_on(self):
        # a whole screenful failing (5xx, timeouts) doesn't end the rail: the turn
        # asks on until a screenful lands, so the rest is fetched while it is open
        failing = self.IMAGES[: art.SCREEN]
        self.refuse_picture |= {url: HttpError(503) for url in self.scaled(failing)}
        self.assertEqual(art._fetch_tiles(art.Row(tuple(self.IMAGES)), ALIVE), 2)
        self.assertEqual(self.fetched, self.scaled(self.IMAGES))

    def test_later_turns_take_two_screens(self):
        # the first turn a screenful (on screen first), then two a turn: fewer
        # re-serves (rebinds) of the rail
        images = [f"{self.IMAGES[0]}?{n}" for n in range(5 * art.SCREEN)]
        self.assertEqual(art._fetch_tiles(art.Row(tuple(images)), ALIVE), art.SCREEN)
        self.assertEqual(
            art._fetch_tiles(art.Row(tuple(images)), ALIVE), 3 * art.SCREEN
        )
        self.assertEqual(
            art._fetch_tiles(art.Row(tuple(images)), ALIVE), 5 * art.SCREEN
        )

    def cursor(self, at, has_focus=lambda list_id: True):
        """Row's reads of Kodi: a list's focus, and its cursor from 1."""
        for name, value in (
            ("condition", lambda test: has_focus(test[len("Control.HasFocus(") : -1])),
            ("infolabel", lambda label: str(at)),
        ):
            self.enterContext(mock.patch.object(art, name, value))

    def test_a_focused_rail_fetches_about_its_cursor(self):
        # the cursor's picture alone ends the first turn, its neighbours the next, so
        # a fast scroll's stop fills at once, not after the pictures passed
        self.cursor(13)
        images = [f"{self.IMAGES[0]}?{n}" for n in range(1, 31)]
        row = art.Row(tuple(images), "50")
        self.assertEqual(art._fetch_tiles(row, ALIVE), 1)
        self.assertEqual(self.fetched, self.scaled([images[12]]))
        self.assertEqual(art._fetch_tiles(row, ALIVE), 3)
        self.assertEqual(self.fetched[1:], self.scaled([images[13], images[11]]))
        for _ in range(9):
            landed = art._fetch_tiles(row, ALIVE)
        self.assertEqual(landed, len(images))  # and in the end all of them
        self.assertEqual(len(self.fetched), len(images))  # each once

    def test_a_cursor_moved_to_a_fetched_picture_ends_the_turn(self):
        # moved on to one this turn fetched, not shown yet: served as the next lands,
        # not once the turn's two screens are in
        images = [f"{self.IMAGES[0]}?{n}" for n in range(1, 31)]
        for image in images[: art.SCREEN]:
            commons.fetch(image, art.TILE)
        self.fetched = []
        self.cursor(1)

        def moved(label):
            return str(8 if len(self.fetched) > 3 else 1)

        with mock.patch.object(art, "infolabel", moved):
            landed = art._fetch_tiles(art.Row(tuple(images), "50"), ALIVE)
        self.assertEqual(landed, art.SCREEN + 4)
        self.assertEqual(self.fetched, self.scaled(images[6:10]))

    def test_a_focused_rail_goes_before_the_rest(self):
        # a row that landed something gives way to one whose list has focus; with
        # none focused, the one asked longest ago goes first
        self.asides()
        focused = {"51"}
        self.cursor(1, lambda list_id: list_id in focused)
        other = [f"{self.IMAGES[0]}?{n}" for n in range(3 * art.SCREEN)]
        first, second = art.Row(tuple(other), "50"), art.Row(tuple(self.IMAGES), "51")
        for row in (first, second):
            art.TILES.ask(row, mock.Mock(current=lambda: True), 0)
        self.assertEqual((first.outranked(), second.outranked()), (True, False))
        portrait = art.Row((self.IMAGES[0],))  # no list: before both
        art.TILES.ask(portrait, mock.Mock(current=lambda: True), 0)
        self.assertEqual((second.outranked(), portrait.outranked()), (True, False))
        art.TILES.asked.pop(portrait)
        focused.clear()
        self.assertEqual((first.outranked(), second.outranked()), (False, True))
        focused.add("51")

        def leave(seconds):
            # it waits its turn, fetching nothing; the focused one ends meanwhile
            self.assertEqual(self.fetched, [])
            art.TILES.asked.pop(second, None)
            return False

        with mock.patch.object(art, "Monitor") as monitor:
            monitor.return_value.waitForAbort.side_effect = leave
            self.assertEqual(art._fetch_tiles(first, ALIVE), art.SCREEN)
            self.assertEqual(monitor.return_value.waitForAbort.call_count, 2)
        self.assertEqual(self.fetched, self.scaled(other[: art.SCREEN]))

    def test_a_rail_not_yet_focused_fetches_two_screens(self):
        # focused=false: the turns stop at two screens and ask nothing more; the
        # rest once the rail is served focused
        self.asides()
        asker, two = mock.Mock(current=lambda: True), 2 * art.SCREEN
        images = [f"{self.IMAGES[0]}?{n}" for n in range(3 * art.SCREEN)]
        for _ in range(3):
            art.tiles(images, asker, first=two)
            art.TILES._drain()
        self.assertEqual(self.fetched, self.scaled(images[:two]))
        self.assertFalse(art.TILES.queue)
        art.tiles(images, asker)
        art.TILES._drain()
        self.assertEqual(self.fetched, self.scaled(images))
        params = {"info": "art_rail", "kind": "gallery", "qid": TURNER}
        for focused, first in (("false", two), ("true", None), (None, None)):
            with mock.patch.object(art, "tiles", return_value=[]) as tiles:
                given = params | ({"focused": focused} if focused else {})
                list(handlers.PluginHandlers(given, again=asker).art_rail())
            self.assertEqual(tiles.call_args.kwargs["first"], first)
        with mock.patch.object(art, "tiles", return_value=[]) as tiles:
            list(handlers.PluginHandlers(params | {"list": "50"}).art_rail())
        self.assertEqual(tiles.call_args.kwargs["list_id"], "50")

    def test_the_first_screen_comes_first_whatever_else_is_in(self):
        # later pictures in (the prune took the oldest, the first screen's) don't
        # make the first turn two screens: the first screen lands after six
        images = [f"{self.IMAGES[0]}?{n}" for n in range(4 * art.SCREEN)]
        for image in images[art.SCREEN : 2 * art.SCREEN]:
            commons.fetch(image, art.TILE)
        self.fetched = []
        self.assertEqual(
            art._fetch_tiles(art.Row(tuple(images)), ALIVE), 2 * art.SCREEN
        )
        self.assertEqual(self.fetched, self.scaled(images[: art.SCREEN]))

    def test_a_429_holds_commons_and_the_fetch_waits_it_out(self):
        # a 429 holds the host for its Retry-After: nothing is sent while it stands,
        # Wikidata's queue stays free, and the refused picture (here the turn's only
        # one, as a portrait is) is asked again once the hold is waited out
        queue, first, waits = "copacetic.commons_next", self.IMAGES[0], []
        self.enterContext(mock.patch.object(commons, "NEXT_CALL", queue))
        self.refuse_picture[commons.url(first, art.TILE)] = HttpError(429, 60)

        def wait(monitor, seconds=0):
            if seconds == 1:  # the fetch's wait for the hold, not a slot's
                self.assertEqual(len(self.fetched), 1)  # nothing sent meanwhile
                self.refuse_picture.clear()
                HOME.setProperty(queue, "0")  # the hold passes
                HOME.setProperty(f"{queue}.held", "0")
            waits.append(seconds)
            return False

        held = []

        def fetch(image, width):
            fetch_once(image, width)
            held.append((cache.held(queue), cache.held(wikidata.NEXT_CALL)))

        fetch_once = commons.fetch
        with (
            mock.patch.object(Monitor, "waitForAbort", wait),
            mock.patch.object(commons, "fetch", fetch),
        ):
            self.assertEqual(art._fetch_tiles(art.Row((first,)), ALIVE), 1)
        self.assertEqual(held[0], (True, False))  # Commons held, Wikidata free
        self.assertEqual(waits.count(1), 1)
        self.assertEqual(self.fetched, self.scaled([first, first]))  # once more

    def test_a_second_429_refuses_the_picture_for_the_hold(self):
        # asked again once after its hold, not in a loop: a second 429 refuses that
        # picture for the rest of the new hold, and the turn goes on to the others
        queue, asked = "copacetic.commons_next", []
        self.addCleanup(HOME.clearProperty, f"{queue}.held")
        first, other = self.IMAGES[:2]

        def fetch(image, width):
            asked.append(image)
            if image == first:  # a new hold each time it is asked
                HOME.setProperty(f"{queue}.held", f"{time.time() + 60 + len(asked)}")
            else:  # asked once the hold is waited out
                HOME.clearProperty(f"{queue}.held")
                commons_fetch(image, width)

        commons_fetch = commons.fetch
        with (
            mock.patch.object(commons, "NEXT_CALL", queue),
            mock.patch.object(commons, "fetch", fetch),
            mock.patch.object(art, "busy", lambda queue: False),
        ):
            self.assertEqual(art._fetch_tiles(art.Row((first, other)), ALIVE), 1)
            self.assertTrue(commons.refused(first, art.TILE))  # for the hold
        self.assertEqual(asked, [first, first, other])

    def test_the_portrait_page_is_served_again_whatever_comes(self):
        # a portrait that doesn't land (a 503, a 404, a second 429) still serves the
        # page again, without art_portrait_pending, so a skin holding it shows it
        self.asides()
        portrait = "http://commons.wikimedia.org/wiki/Special:FilePath/"
        portrait += "Turner%20selfportrait.jpg"
        self.refuse_picture[commons.url(portrait, art.TILE)] = HttpError(503)
        with mock.patch.object(art, "getLocalizedString", MONTHS.get):
            art._ask(("painter", TURNER), ALIVE)  # the page's own fetch: refused
            ApiCacheHandler().clear("commons:%")  # its refusal over
            asker = mock.Mock(current=lambda: True)
            props = self.artist(again=asker)["properties"]
            self.assertEqual(props["art_portrait_pending"], "true")
            art.TILES._drain()
            # its turn ended: settled, which serves the page again (no settled named)
            asker.settle.assert_called_once()
            props = self.artist(again=asker)["properties"]
        self.assertNotIn("art_portrait_pending", props)  # refused: nothing to hold

    def test_tiles_stop_when_the_page_is_left(self):
        current = [True]

        def fetched(url, timeout=30):
            current[0] = False  # the page left once the first picture is in
            return self.picture(url)

        with mock.patch.object(commons.http, "get_bytes", fetched):
            self.assertEqual(
                art._fetch_tiles(art.Row(tuple(self.IMAGES)), lambda: current[0]), 1
            )
        self.assertEqual(len(self.fetched), 1)

    def test_tiles_stop_when_the_page_closes(self):
        # N331: a dialog that closes rings nothing, so its arrival stays current; a
        # turn's wait for a busy Commons queue ends once the page closes, asking
        # nothing, and goes on to fetch while it stays open
        self.asides()
        queue, waits = "copacetic.commons_next", []
        self.addCleanup(HOME.clearProperty, queue)

        def wait(monitor, seconds=0):
            waits.append(seconds)
            if len(waits) == 3:  # the third second of the wait
                page[0] = stays
                HOME.setProperty(queue, "0")  # the queue frees
            return False

        for stays, fetched in ((False, []), (True, self.IMAGES[: art.SCREEN])):
            page, waits[:] = [True], []
            HOME.setProperty(queue, f"{time.time() + 60}")  # busy for a minute
            asker = mock.Mock(current=lambda: True, open=lambda: page[0])
            with (
                mock.patch.object(commons, "NEXT_CALL", queue),
                mock.patch.object(Monitor, "waitForAbort", wait),
            ):
                art.tiles(self.IMAGES, asker)
                art.TILES._drain()
            self.assertEqual(waits[:3], [1, 1, 1])
            self.assertEqual(self.fetched, self.scaled(fetched))
            self.assertEqual(asker.called, bool(fetched))

    def test_look_ups_ask_nothing_once_their_page_closes(self):
        # N339: a closed dialog's arrival stays current, but picture info's look-up
        # and the artist page's ask nothing for it, and its next open asks again
        self.asides()
        art.mark(FOLDER, True)
        HOME.setProperty(art.details.VISIT, "v1")
        self.addCleanup(HOME.clearProperty, art.details.VISIT)
        self.addCleanup(art._unanswered.clear)
        path = f"{FOLDER}Franz Marc - 'Tiger' (1912).jpg"
        closed = mock.Mock(current=lambda: True, open=lambda: False)
        self.assertEqual(self.serve(path, again=closed), {})
        self.assertEqual(self.artist(again=closed)["properties"], {})
        art.ASIDES._drain()
        art.PAGES._drain()
        self.assertEqual((self.asked, self.fetched, closed.called), ([], [], False))
        self.assertIsNone(art.verdict(path))
        self.assertFalse(art.unanswered(path))  # not noted: asked on the next open
        opened = mock.Mock(current=lambda: True, open=lambda: True)
        self.assertEqual(self.serve(path, again=opened), {})
        art.ASIDES._drain()
        self.assertEqual(self.serve(path)["art_title"], "Tiger")

    def test_an_artist_page_closed_mid_look_up_asks_no_more(self):
        # N339: closed once the artist answers, no portrait or summary is asked; with
        # a stale page kept, a drop tells the asker that moved on, so it is owed
        self.asides()
        opened, answer = [True], self.answer

        def closing(*args, **kwargs):
            found = answer(*args, **kwargs)
            opened[0] = False  # the dialog closes as the artist's answer comes
            return found

        asker = mock.Mock(current=lambda: True, open=lambda: opened[0])
        with mock.patch.object(wikidata.http, "get_json", closing):
            self.assertEqual(self.artist(again=asker)["properties"], {})
            art.PAGES._drain()
        self.assertEqual((self.asked, self.fetched), ([f"artist {TURNER}"], []))
        asker.assert_not_called()
        art._ask(("painter", TURNER), ALIVE)
        ApiCacheHandler().expire(f"wikidata:{wikidata.PAGE}:{TURNER}")
        self.asked[:], self.fetched[:] = [], []
        gone = mock.Mock(current=lambda: False, open=lambda: False)
        closed = mock.Mock(current=lambda: True, open=lambda: False)
        found = art.page("painter", TURNER)[0]
        for again in (gone, closed):
            art.PAGES.ask(("painter", TURNER), again, found)
        art.PAGES._drain()
        self.assertEqual((self.asked, self.fetched), ([], []))
        self.assertEqual((gone.call_count, closed.call_count), (1, 0))

    def test_pictures_kept_as_jpeg_and_pruned(self):
        from PIL import Image

        png = io.BytesIO()
        Image.new("RGBA", (4, 4)).save(png, "PNG")
        body = lambda url, timeout: png.getvalue()
        with mock.patch.object(commons.http, "get_bytes", body):
            commons.fetch(self.IMAGES[0], art.TILE)
        kept = Path(commons.kept(self.IMAGES[0], art.TILE))
        self.assertTrue(kept.read_bytes().startswith(b"\xff\xd8\xff"))  # converted
        commons.fetch(self.IMAGES[1], art.TILE)
        old = time.time() - commons.KEEP - 1
        os.utime(kept, (old, old))
        commons.prune()
        self.assertEqual(commons.kept(self.IMAGES[0], art.TILE), "")  # fetched again
        self.assertTrue(commons.kept(self.IMAGES[1], art.TILE))

    def test_pictures_kept_no_larger_than_kodis_copy(self):
        from PIL import Image

        # a portrait past 720 high shrinks into Kodi's 1280x720 box; a 16:9 picture
        # fits its 1920x1080 box and is kept as it came
        sizes = dict(zip(self.IMAGES, ((960, 1280), (1920, 1080))))
        bodies = {commons.url(i, art.TILE): jpeg_of(i, s) for i, s in sizes.items()}
        with mock.patch.object(commons.http, "get_bytes", lambda u, t: bodies[u]):
            for image in sizes:
                commons.fetch(image, art.TILE)
        tall, wide = (Path(commons.kept(image, art.TILE)) for image in sizes)
        with Image.open(tall) as picture:
            self.assertEqual(picture.size, (540, 720))
        self.assertEqual(
            wide.read_bytes(), bodies[commons.url(self.IMAGES[1], art.TILE)]
        )

    def test_prune_keeps_the_newest_pictures_under_the_cap(self):
        # each fetched file is 3 bytes plus its URL; the cap holds the two newest
        for age, image in enumerate(reversed(self.IMAGES[:4])):
            commons.fetch(image, art.TILE)
            fetched = time.time() - age * 60
            os.utime(commons.kept(image, art.TILE), (fetched, fetched))
        files = [Path(commons.kept(image, art.TILE)) for image in self.IMAGES[:4]]
        with mock.patch.object(
            commons, "CAP", sum(f.stat().st_size for f in files[2:])
        ):
            commons.prune()
        kept = [bool(commons.kept(image, art.TILE)) for image in self.IMAGES[:4]]
        self.assertEqual(kept, [False, False, True, True])

    def test_a_held_portrait_is_marked_pending(self):
        # during a Commons hold the page's ask sends nothing for the portrait; the
        # page is served with art_portrait_pending, so the skin holds its backdrop,
        # and is served again once the portrait, fetched aside, is in
        self.asides()
        queue, asker = "copacetic.commons_next", mock.Mock(current=lambda: True)
        self.addCleanup(HOME.clearProperty, queue)
        self.addCleanup(HOME.clearProperty, f"{queue}.held")
        for prop in (queue, f"{queue}.held"):
            HOME.setProperty(prop, f"{time.time() + 60}")
        wait, waits = self.wait_out(
            queue, [f"artist {TURNER}", "summary J. M. W. Turner"]
        )
        with (
            mock.patch.object(commons, "NEXT_CALL", queue),
            mock.patch.object(art, "getLocalizedString", MONTHS.get),
            mock.patch.object(Monitor, "waitForAbort", wait),
        ):
            art._ask(("painter", TURNER), ALIVE)
            self.assertEqual(self.fetched, [])  # nothing sent into the hold
            item = self.artist(again=asker)
            self.assertEqual(item["art"]["thumb"], "")
            self.assertEqual(item["properties"]["art_portrait_pending"], "true")
            self.assertNotIn("art_portrait_pending", self.artist()["properties"])
            art.TILES._drain()
            asker.assert_called_once()
            item = self.artist(again=asker)
        self.assertTrue(item["art"]["thumb"])
        self.assertNotIn("art_portrait_pending", item["properties"])

    def test_no_request_once_fetched_or_held_meanwhile(self):
        # under the one-at-a-time lock: a picture another thread fetched while this
        # one waited isn't asked again, and none is asked once a hold began
        image, name = self.IMAGES[0], commons._file(self.IMAGES[0], art.TILE)

        def meanwhile(write):
            def cached(key, fetch, ttl, queue):
                write()
                return fetch()

            return mock.patch.object(commons, "cached", cached)

        written = lambda: (name.parent.mkdir(exist_ok=True), name.write_bytes(b"x"))
        with meanwhile(written):
            commons.fetch(image, art.TILE)
        self.assertEqual(self.fetched, [])  # the other thread's file stands
        name.unlink()
        queue = "copacetic.commons_next"
        self.addCleanup(HOME.clearProperty, f"{queue}.held")
        held = lambda: HOME.setProperty(f"{queue}.held", f"{time.time() + 60}")
        with mock.patch.object(commons, "NEXT_CALL", queue), meanwhile(held):
            commons.fetch(image, art.TILE)
        self.assertEqual((self.fetched, commons.kept(image, art.TILE)), ([], ""))

    def test_an_empty_file_is_not_in(self):
        # a power cut after the rename can leave an empty file: fetched again
        name = commons._file(self.IMAGES[0], art.TILE)
        name.parent.mkdir(exist_ok=True)
        name.write_bytes(b"")
        self.assertEqual(commons.kept(self.IMAGES[0], art.TILE), "")
        commons.fetch(self.IMAGES[0], art.TILE)
        self.assertEqual(self.fetched, self.scaled(self.IMAGES[:1]))
        self.assertTrue(commons.kept(self.IMAGES[0], art.TILE))

    def test_prune_errors_are_logged_not_raised(self):
        # the service's loop runs the prune: an OSError must not end it, and a file
        # it can't delete is passed over, the others pruned
        old = time.time() - commons.KEEP - 1
        for image in self.IMAGES[:3]:
            commons.fetch(image, art.TILE)
            os.utime(commons.kept(image, art.TILE), (old, old))
        # the first the prune reaches, so the others come after it
        unlink, stuck_file = Path.unlink, next(commons.FOLDER.iterdir())

        def refused(path, missing_ok=False):
            if path == stuck_file:
                raise PermissionError(13)
            unlink(path, missing_ok)

        with (
            mock.patch.object(Path, "unlink", refused),
            mock.patch.object(commons.log, "exception") as logged,
        ):
            commons.prune()
        logged.assert_called_once()
        self.assertEqual([*commons.FOLDER.iterdir()], [stuck_file])
        shutil.rmtree(commons.FOLDER)
        commons.prune()  # no folder yet: nothing to do

    def test_a_picture_not_read_is_refused(self):
        # a body PIL can't read (a PDF original) or a full disk: refused for 5
        # minutes as a failed request is, the turn going on to the next picture,
        # and the page's own ask on to its summary
        bad = commons.url(self.IMAGES[0], art.TILE)
        body = lambda url, timeout: b"%PDF" if url == bad else self.picture(url)
        with mock.patch.object(commons.http, "get_bytes", body):
            self.assertEqual(
                art._fetch_tiles(art.Row(tuple(self.IMAGES[:3])), ALIVE), 2
            )
        self.assertTrue(commons.refused(self.IMAGES[0], art.TILE))
        self.assertEqual(self.fetched, self.scaled(self.IMAGES[1:3]))
        portrait = "http://commons.wikimedia.org/wiki/Special:FilePath/"
        portrait += "Turner%20selfportrait.jpg"
        full = mock.patch.object(commons, "replace_file", side_effect=OSError(28))
        with full:
            art._ask(("painter", TURNER), ALIVE)
        self.assertEqual(self.asked, [f"artist {TURNER}", "summary J. M. W. Turner"])
        self.assertTrue(commons.refused(portrait, art.TILE))

    def test_similar_painters_only(self):
        query = wikidata.RAILS["similar"]
        self.assertIn("wdt:P106 wd:%(painter)s", query)  # the occupation, and
        self.assertIn("?work wdt:P170 ?item; wdt:P31 wd:%(painting)s", query)  # works,
        self.assertIn("HAVING(COUNT(DISTINCT ?work) >= %(paintings)s)", query)  # five
        self.assertIn("<= %(years)s", query)
        for kind in ("similar", "influenced"):  # an artist always has a name to open
            label = 'rdfs:label ?name FILTER(LANG(?name) = "en")'
            self.assertIn(label, wikidata.RAILS[kind])
            self.assertNotIn("OPTIONAL { ?item rdfs:label", wikidata.RAILS[kind])

    def test_date_precision(self):
        time = "1650-01-01T00:00:00Z"
        self.assertEqual(art._date(time, 7), "17th century")
        self.assertEqual(art._date("1700-01-01T00:00:00Z", 7), "17th century")
        self.assertEqual(art._date("1901-01-01T00:00:00Z", 7), "20th century")
        self.assertEqual(art._date("1101-01-01T00:00:00Z", 7), "12th century")
        self.assertEqual(art._date("1001-01-01T00:00:00Z", 7), "11th century")
        self.assertEqual(art._date(time, 8), "1650s")
        self.assertEqual(art._date("1655-01-01T00:00:00Z", 8), "1650s")
        self.assertEqual(art._date(time, 9), "1650")
        found = {"born": [[time, 8]], "died": [["1688-05-02T00:00:00Z", 11]]}
        with mock.patch.object(art, "getLocalizedString", MONTHS.get):
            fields = art.artist_fields(found | {"biography": ""})
        self.assertEqual(fields["life"], "1650s–1688")  # each to its precision

    def test_dates_bc(self):
        # A century or decade keeps Wikidata's own numbering (-500 is 500 BC)
        for year, century, decade in (
            ("-0500", "5th century BC", "500s BC"),
            ("-0501", "6th century BC", "500s BC"),
            ("-0005", "1st century BC", "0s BC"),
        ):
            time = f"{year}-01-01T00:00:00Z"
            with self.subTest(year=year):
                self.assertEqual(art._date(time, 7), century)
                self.assertEqual(art._date(time, 8), decade)
        # A year or finer is astronomical in the query service's answer: 0 is 1 BC
        for year, text in (("0000", "1 BC"), ("-0043", "44 BC"), ("-0500", "501 BC")):
            with self.subTest(year=year):
                self.assertEqual(art._date(f"{year}-01-01T00:00:00Z", 9), text)

    def test_julian_dates(self):
        julian = wikidata.JULIAN
        with mock.patch.object(art, "getLocalizedString", MONTHS.get):
            # Caesar's death as the query service gives it: Julian 15 March 44 BC
            caesar = "-0043-03-13T00:00:00Z"
            self.assertEqual(art._date(caesar, 11, julian), "15 March 44 BC")
            self.assertEqual(art._date(caesar, 11, julian, limit=9), "44 BC")
            year = "-0043-01-01T00:00:00Z"  # a year is never converted
            self.assertEqual(art._date(year, 9, julian), "44 BC")
            # Michelangelo's birth, Julian 6 March 1475: Gregorian 15 March
            michelangelo = "1475-03-15T00:00:00Z"
            self.assertEqual(art._date(michelangelo, 11, julian), "6 March 1475")
            # A Gregorian date, and one kept before calendars, as given
            turner = "1775-04-23T00:00:00Z"
            self.assertEqual(art._date(turner, 11, "Q1985727"), "23 April 1775")
            self.assertEqual(art._date(turner, 11), "23 April 1775")
            # Near the new year: Julian 25 December 1599 is Gregorian 4 January 1600
            christmas = "1600-01-04T00:00:00Z"
            self.assertEqual(art._date(christmas, 11, julian), "25 December 1599")
            self.assertEqual(art._date(christmas, 11, julian, limit=9), "1599")

    def test_artist_history(self):
        sent, step = [], art.step_artist
        HOME.setProperty("page_artist", TURNER)
        HOME.clearProperty("page_artist_back")
        with mock.patch("resources.lib.service.serve.ring", sent.append):
            step(prop="page_artist", qid="Q159606", ring="serve?x")
            step(prop="page_artist", qid="Q159606")  # shown: nothing
            step(prop="page_artist", qid="Q5582")
        self.assertEqual(HOME.getProperty("page_artist"), "Q5582")
        self.assertEqual(HOME.getProperty("page_artist_back"), f"{TURNER} Q159606")
        self.assertEqual(sent, ["serve?x"])
        step(prop="page_artist")  # Back
        step(prop="page_artist")
        self.assertEqual(HOME.getProperty("page_artist"), TURNER)
        self.assertEqual(HOME.getProperty("page_artist_back"), "")
        step(prop="page_artist")  # none left: the skin closes the page
        self.assertEqual(HOME.getProperty("page_artist"), TURNER)
        for n in range(art.ARTIST_HISTORY + 2):
            step(prop="page_artist", qid=f"Q{n}")
        self.assertEqual(
            len(HOME.getProperty("page_artist_back").split()), art.ARTIST_HISTORY
        )

    def test_quick_presses_each_take_their_step(self):
        """Each press's script hands its step over before the service hears any."""
        heard, sent = deque(), []  # Kodi's announcement queue, heard in order

        def notify(method, params, parent):
            data = json.dumps(params["data"])
            heard.append((params["sender"], f"Other.{params['message']}", data))
            return {"result": "OK"}

        service = object.__new__(monitor.Monitor)
        service.player_monitor = None  # any skin: the action is public
        HOME.setProperty("page_artist", "Q5582")
        HOME.setProperty("page_artist_back", f"{TURNER} Q159606")
        with mock.patch.object(actions, "json_call", notify):
            actions.art_artist(prop="page_artist", ring="serve?x")  # a double Back
            actions.art_artist(prop="page_artist", ring="serve?x")
            actions.art_artist(prop="page_artist", qid="Q5582")  # a hop, then Back
            actions.art_artist(prop="page_artist")
        self.assertEqual(HOME.getProperty("page_artist"), "Q5582")  # none taken yet
        with mock.patch("resources.lib.service.serve.ring", sent.append):
            while heard:
                service.onNotification(*heard.popleft())
        self.assertEqual(HOME.getProperty("page_artist"), TURNER)
        self.assertEqual(HOME.getProperty("page_artist_back"), "")
        self.assertEqual(sent, ["serve?x"] * 2)


class CameraTest(unittest.TestCase):
    def test_kodis_labels_tidied(self):
        keys = ("camera_make", "camera_model", "exposure_time", "focal_length")
        tidied = ("camera", "exposure_time", "focal_length")
        phone = "6.86mm  (35mm Equivalent = 26mm)"
        for given, want in {
            ("FUJIFILM", "X-T5", "0.0040s (1/250)", "23.00mm"): (
                "FUJIFILM X-T5",
                "1/250 s",
                "23 mm",
            ),
            ("Canon", "Canon EOS R6", "0.333s (1/3)", "10.50mm"): (
                "Canon EOS R6",
                "0.3 s",
                "10.5 mm",
            ),
            ("NIKON CORPORATION", "NIKON Z 6", "30.000s", phone): (
                "NIKON Z 6",
                "30 s",
                "6.9 mm",
            ),
            ("Apple", "", "0.250s (1/4)", ""): ("Apple", "1/4 s", ""),
            ("", "", "", ""): ("", "", ""),
        }.items():
            labels = "&".join(f"{k}={v}" for k, v in zip(keys, given))
            query = f"info=art_details&{labels}&path=/p/one.jpg"
            params = parse_plugin_argv(["", "", query])
            plugin = handlers.PluginHandlers(params, query=query)
            item = plugin._camera()
            self.assertEqual(tuple(item.get(key, "") for key in tidied), want)


class FolderItemsTest(unittest.TestCase):
    def test_no_mark_where_a_walk_never_goes(self):
        # M639: no picture path starts with multipath://, so a mark there matches
        # nothing; a mark made before can still be taken off
        addon = (HELPER / "addon.xml").read_text("utf-8")
        visible = dict(
            re.findall(
                r'args="action=art_details_folder(,mark=true)?">.*?'
                r"<visible>(.*?)</visible>",
                addon,
                re.S,
            )
        )
        self.assertEqual(len(visible), 2)
        for scheme in ("multipath", "zip", "rar", "archive"):
            refused = f"!String.StartsWith(ListItem.FolderPath,{scheme}://)"
            self.assertIn(refused, visible[",mark=true"])
            self.assertEqual(refused in visible[""], scheme != "multipath")


if __name__ == "__main__":
    unittest.main(verbosity=1)
