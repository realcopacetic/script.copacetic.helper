"""
Offline checks for the local details file (shared/details.py, its use in
shared/art_details.py and the art_details serve): details.json parsed (version,
folder, defaults, files; notes, unknown keys and newer versions ignored; null or ""
hiding a field; a list field's single text; extra's chips), a file's entry (the
defaults under it, its name matched with case and Unicode form aside), a file that
doesn't parse read as none until it changes; the folder's file read once a visit and
again only when its time changes, "no file" kept too; precedence (the entry over
Wikidata, Wikidata over the tags), a photograph's fields, the kind (the entry's; a
photograph's field, a file's own over a defaults kind; the match's type; a painting
for a match, or an id (the entry's qid, the name's [Q…]) with none; else none); the
serve with the setting off (the file is local), a folder's own entry, the listing's
hold; the Q-id rules (the entry's over the name's, looked up in any folder while the
setting is on, the mark kept for the name's search, qid null asking nothing, an id
the file states with no "Artist - Title" name), the verdict asked again when its
given id changes; only Q and digits an id, none in defaults; a wrong value dropping
only its field; a missing file never stat'ed; Refresh reading an unchanged time; an
entry served pending while its look-up runs, its end always served, an unanswered one
not asked again; the artwork serve's art_details, the same properties for its
background picture. Make details file (art_details_file): a starter listing the
folder's own pictures with empty entries (hidden and non-UTF-8 names left out), the
kept matches' artist in defaults when they name one and no unmatched picture's name
gives another (a miss misattributed, a given id's creator check failed; a name with
an id must give the artist whole), else in each match's entry, nothing asked; never
written over a file
there or one that appears meanwhile; a folder with no pictures, one that can't be
listed or written, each toasted; the path without user details, a folder no walk can
list refused; the serve's art_details_no_file and the context item that tests it
with the wikidata setting.

Wikidata answers come from art_details_offline's fixtures and stubs. Run from the
helper root:
python tests/details_offline.py
"""

import json
import os
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import art_details_offline as base  # its Kodi stubs and Wikidata answers

from resources.lib.shared import art_details as art  # noqa: E402
from resources.lib.shared import details  # noqa: E402

TIGER = "Q2358487"
TIGER_NAME = "Franz Marc - 'Tiger' (1912).jpg"


class File:
    """xbmcvfs.File on the local disk, each read counted in READS."""

    def __init__(self, path, mode="r"):
        if "w" not in mode:
            READS.append(path)
        self.file = open(path, "wb" if "w" in mode else "rb")

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.file.close()

    def readBytes(self):
        return self.file.read()

    def write(self, data):
        self.file.write(data)
        return True


READS, STATS = [], []


def stat(path):
    """
    xbmcvfs.Stat: a file on disk's mtime, else the test's MTIMES; each counted. A
    details.json that isn't there reads a leftover time, as Kodi's unfilled buffer.
    """
    STATS.append(path)
    on_disk, leftover = os.path.exists(path), (
        777 if path.endswith("details.json") else 0
    )
    return SimpleNamespace(
        st_mtime=lambda: (
            os.stat(path).st_mtime if on_disk else base.MTIMES.get(path, leftover)
        )
    )


class DetailsTest(unittest.TestCase):
    """A real folder for the details file; Wikidata answers as art_details_offline's."""

    answer, exists = base.ArtDetailsTest.answer, base.ArtDetailsTest.exists
    picture = base.ArtDetailsTest.picture
    asides = base.ArtDetailsTest.asides

    def setUp(self):
        base.ArtDetailsTest.setUp(self)
        self.folder = f"{tempfile.mkdtemp()}/"
        READS.clear()
        STATS.clear()
        details._kept.clear()
        base.HOME.clearProperty(details.VISIT)
        base.HOME.clearProperty("art_details_checked")
        for target, name, value in (
            (details.xbmcvfs, "File", File),
            (details.xbmcvfs, "Stat", stat),
            (details.xbmcvfs, "rename", lambda old, new: os.rename(old, new) or True),
        ):
            patcher = mock.patch.object(target, name, value, create=True)
            patcher.start()
            self.addCleanup(patcher.stop)

    def write(self, content, folder=None, mtime=1000):
        """Write the folder's details.json, its time set."""
        path = Path(folder or self.folder, details.NAME)
        text = content if isinstance(content, str) else json.dumps(content)
        path.write_text(text, "utf-8")
        os.utime(path, (mtime, mtime))
        return path

    def serve(self, path, folder=None, again=None, params=""):
        """The art_details serve's properties, the listing the test's folder."""
        listing = self.folder if folder is None else folder
        query = f"info=art_details{params}&folder={listing}&path={path}"
        plugin = base.handlers.PluginHandlers(
            dict(p.split("=", 1) for p in query.split("&")), again=again, query=query
        )
        return plugin.art_details()[0]["properties"]

    def test_parse(self):
        self.write(
            {
                "version": 1,
                "_note": "Ash's",
                "folder": {"artist_qid": "Q44054", "rating": 5},
                "defaults": {"artist": "Franz Marc", "kind": "painting"},
                "files": {
                    "a.jpg": {
                        "year": 1912,
                        "depicts": "tiger",
                        "collection": None,
                        "genre": "",
                        "_why": "a note",
                        "colour": "yellow",
                        "extra": [
                            {"label": "Seen", "value": "Lenbachhaus, 2019"},
                            {"label": "Empty"},
                            *({"value": str(n)} for n in range(5)),
                        ],
                    }
                },
            }
        )
        with mock.patch.object(details.log, "debug") as debug:
            found = details.read(self.folder)
        self.assertEqual(found["folder"], {"artist_qid": "Q44054"})
        self.assertEqual(
            found["files"]["a.jpg"],
            {
                "year": "1912",  # text as it reads
                "depicts": ["tiger"],  # a list of one
                "collection": None,  # hidden
                "genre": None,
                "extra": [
                    {"label": "Seen", "value": "Lenbachhaus, 2019"},
                    *({"label": "", "value": str(n)} for n in range(3)),
                ],  # no value, no chip; four at most
            },
        )
        # unknown keys logged at debug, notes not at all
        logged = " ".join(call.args[0] for call in debug.call_args_list)
        self.assertIn("rating ignored", logged)
        self.assertIn("colour ignored", logged)
        self.assertNotIn("_why", logged)

    def test_a_newer_version_still_reads(self):
        self.write({"version": 3, "files": {"a.jpg": {"title": "A", "mood": "x"}}})
        self.assertEqual(details.entry(f"{self.folder}a.jpg"), {"title": "A"})

    def test_a_byte_order_mark_is_fine(self):
        path = Path(self.folder, details.NAME)
        path.write_bytes(
            b"\xef\xbb\xbf" + json.dumps({"files": {"a.jpg": {}}}).encode()
        )
        self.assertEqual(details.read(self.folder)["files"], {"a.jpg": {}})

    def test_entry(self):
        self.write(
            {
                "defaults": {"artist": "Franz Marc", "kind": "painting"},
                "files": {
                    "Tigre Café.JPG": {"title": "Tiger", "artist": None},
                },
            }
        )
        # macOS's decomposed name, in another case: the same file
        decomposed = "tigre café.jpg"
        self.assertEqual(
            details.entry(f"{self.folder}{decomposed}"),
            {"artist": None, "kind": "painting", "title": "Tiger"},
        )
        # a file with no entry of its own: the defaults
        self.assertEqual(
            details.entry(f"{self.folder}other.jpg"),
            {"artist": "Franz Marc", "kind": "painting"},
        )
        # the folder entry isn't the files' and the defaults aren't the folder's
        self.assertEqual(details.folder_entry(self.folder), {})

    def test_a_file_that_doesnt_parse(self):
        self.write('{"files": {"a.jpg": {"title": "A",}}}')  # a trailing comma
        with mock.patch.object(details.log, "exception") as logged:
            self.assertEqual(details.entry(f"{self.folder}a.jpg"), {})
            details.visit()
            details.entry(f"{self.folder}a.jpg")
        logged.assert_called_once()  # read once: kept as none until it changes
        self.assertEqual(len(READS), 1)
        self.write({"files": {"a.jpg": {"title": "A"}}}, mtime=2000)
        details.visit()
        self.assertEqual(details.entry(f"{self.folder}a.jpg"), {"title": "A"})

    def test_read_once_a_visit(self):
        self.write({"files": {"a.jpg": {"title": "A"}}})
        details.visit()
        for name in ("a.jpg", "b.jpg", "a.jpg"):
            details.entry(f"{self.folder}{name}")
        self.assertEqual((len(STATS), len(READS)), (1, 1))  # one stat, one read
        details.visit()  # the next visit: the time checked, the file unchanged
        details.entry(f"{self.folder}a.jpg")
        self.assertEqual((len(STATS), len(READS)), (2, 1))
        self.write({"files": {"a.jpg": {"title": "B"}}}, mtime=2000)
        self.assertEqual(details.entry(f"{self.folder}a.jpg"), {"title": "A"})
        details.visit()  # changed: read again
        self.assertEqual(details.entry(f"{self.folder}a.jpg"), {"title": "B"})
        self.assertEqual((len(STATS), len(READS)), (3, 2))

    def test_no_file_is_kept_too(self):
        # no Stat of a file that isn't there: Kodi leaves its buffer unfilled (the
        # stub's leftover time), and NFS logs each failed stat
        empty = f"{tempfile.mkdtemp()}/"
        details.visit()
        exists = mock.Mock(side_effect=os.path.exists)
        with mock.patch.object(details.xbmcvfs, "exists", exists):
            for _ in range(3):
                self.assertEqual(details.entry(f"{empty}a.jpg"), {})
        self.assertEqual((STATS, READS, exists.call_count), ([], [], 1))

    def test_a_listing_starts_a_visit(self):
        self.write({"files": {"a.jpg": {"title": "A"}}})
        path = f"{self.folder}a.jpg"
        for _ in range(3):  # scrolling the listing: one stat
            self.serve(path)
        self.assertEqual(STATS.count(f"{self.folder}{details.NAME}"), 1)
        self.serve(path, folder="/elsewhere/")  # another listing, then back
        self.write({"files": {"a.jpg": {"title": "B"}}}, mtime=2000)
        self.assertEqual(self.serve(path)["art_title"], "B")

    def test_refresh_reads_a_changed_file(self):
        self.write({"files": {"a.jpg": {"title": "A"}}})
        path = f"{self.folder}a.jpg"
        self.serve(path)
        self.write({"files": {"a.jpg": {"title": "B"}}}, mtime=2000)
        self.assertEqual(self.serve(path)["art_title"], "A")  # the same visit
        base.actions.art_details_refresh(path=path)
        self.assertEqual(self.serve(path)["art_title"], "B")
        # an edit in the same second (SMB's whole seconds): Refresh reads it all the same
        self.write({"files": {"a.jpg": {"title": "C"}}}, mtime=2000)
        self.assertEqual(self.serve(path)["art_title"], "B")
        base.actions.art_details_refresh(path=path)
        self.assertEqual(self.serve(path)["art_title"], "C")

    def test_only_a_q_id_is_an_id(self):
        # anything else in qid is ignored, never sent to Wikidata; case set
        self.write(
            {
                "files": {
                    "a.jpg": {"qid": "my private note about grandma"},
                    "b.jpg": {"qid": "q2358487", "artist_qid": "Franz Marc"},
                    "c.jpg": {"qid": 2358487, "kind": "Photograph"},
                }
            }
        )
        self.assertEqual(details.entry(f"{self.folder}a.jpg"), {})
        self.assertEqual(details.entry(f"{self.folder}b.jpg"), {"qid": TIGER})
        self.assertEqual(details.entry(f"{self.folder}c.jpg"), {"kind": "photograph"})
        self.assertFalse(art.wanted(f"{self.folder}a.jpg"))  # unmarked, no id
        self.assertEqual(art.look_up(f"{self.folder}b.jpg", base.ALIVE)["qid"], TIGER)
        self.assertFalse([a for a in self.asked if "grandma" in a])

    def test_a_wrong_value_drops_only_its_field(self):
        self.write(
            {
                "defaults": {"depicts": {"a": 5}, "artist": "Franz Marc"},
                "files": {
                    "a.jpg": {
                        "extra": "Seen: MoMA",  # text, not a list of chips
                        "medium": ["Oil", "canvas"],
                        "title": True,
                        "depicts": ["tiger", None, {"x": 1}, 7],
                        "year": 1912,
                    },
                    "b.jpg": "not an entry",
                    "c.jpg": {"title": "C"},
                },
            }
        )
        with mock.patch.object(details.log, "debug") as debug:
            found = details.entry(f"{self.folder}a.jpg")
        self.assertEqual(
            found,
            {
                "depicts": ["tiger", "7"],
                "artist": "Franz Marc",
                "year": "1912",
            },
        )
        logged = " ".join(call.args[0] for call in debug.call_args_list)
        for key in ("extra", "medium", "title", "b.jpg"):
            self.assertIn(key, logged)
        # the rest of the file reads: a sibling's entry and the defaults
        self.assertEqual(details.entry(f"{self.folder}c.jpg")["title"], "C")
        # a defaults depicts of the wrong kind dropped, so every serve still works
        props = self.serve(f"{self.folder}c.jpg")
        self.assertEqual((props["art_title"], props["art_depicts"]), ("C", ""))

    def test_a_defaults_qid_is_ignored(self):
        # a Q-id names one work: the folder's pictures aren't all given it
        self.write({"defaults": {"qid": TIGER, "artist": "Franz Marc"}})
        self.assertEqual(details.entry(f"{self.folder}x.jpg"), {"artist": "Franz Marc"})
        self.assertEqual(art.given(f"{self.folder}x.jpg"), "")
        # but null stays: a subfolder of a marked folder opts out of look-ups
        art.mark(self.folder, True)
        self.write({"defaults": {"qid": None}}, mtime=2000)
        details.visit()
        self.assertIsNone(art.given(f"{self.folder}{TIGER_NAME}"))
        self.assertFalse(art.wanted(f"{self.folder}{TIGER_NAME}"))

    def test_no_unanswered_mark_without_a_visit(self):
        # picture info over a slideshow before any listing: no token, so nothing
        # would end the mark; it isn't set, and the next serve asks again
        base.HOME.clearProperty(details.VISIT)
        self.write({"files": {TIGER_NAME: {"qid": TIGER}}})
        path = f"{self.folder}{TIGER_NAME}"
        self.refuse = base.HttpError(None)
        self.assertIsNone(art._aside(path, lambda: True))
        self.assertFalse(art.unanswered(path))
        details.visit()
        self.assertIsNone(art._aside(path, lambda: True))
        self.assertTrue(art.unanswered(path))

    def test_a_name_as_written_first(self):
        # a case-sensitive share's Tiger.jpg and tiger.jpg keep their own entries
        self.write(
            {"files": {"Tiger.jpg": {"title": "Big"}, "tiger.jpg": {"title": "Small"}}}
        )
        self.assertEqual(details.entry(f"{self.folder}Tiger.jpg"), {"title": "Big"})
        self.assertEqual(details.entry(f"{self.folder}tiger.jpg"), {"title": "Small"})
        self.assertIn(
            details.entry(f"{self.folder}TIGER.jpg")["title"], ("Big", "Small")
        )

    def test_an_entry_waits_on_its_look_up_marked_pending(self):
        # the file's text is served meanwhile, marked pending, so the skin holds it
        # and dips when the answer lands; the look-up's end is served, news or not
        started = self.asides()
        asker = mock.Mock(current=lambda: True)
        self.write({"files": {TIGER_NAME: {"qid": TIGER, "year": "c. 1912"}}})
        path = f"{self.folder}{TIGER_NAME}"
        props = self.serve(path, again=asker)
        self.assertEqual((props["art_pending"], props["art_year"]), ("true", "c. 1912"))
        self.assertEqual(len(started), 1)
        self.assertIn(asker, art.ASIDES.followers[path])
        art.ASIDES._drain()
        asker.assert_called_once()
        props = self.serve(path, again=asker)
        self.assertEqual((props["art_pending"], props["art_title"]), ("", "Tiger"))
        # a picture with no entry: no text to wait on, so not pending (as before)
        art.mark(self.folder, True)
        bare = f"{self.folder}Franz Marc - 'Foxes' (1913).jpg"
        self.assertEqual(self.serve(bare, again=asker), {})

    def test_an_unanswered_entry_shows_and_isnt_asked_again(self):
        # Wikidata down: the end is served, the entry shown without pending, and not
        # asked again this visit, so no late answer changes it in view
        self.asides()
        asker = mock.Mock(current=lambda: True)
        self.write({"files": {TIGER_NAME: {"qid": TIGER, "year": "c. 1912"}}})
        path = f"{self.folder}{TIGER_NAME}"
        self.serve(path, again=asker)
        self.refuse = base.HttpError(None)
        art.ASIDES._drain()
        asker.assert_called_once()
        self.assertTrue(art.unanswered(path))
        props = self.serve(path, again=asker)
        self.assertEqual((props["art_pending"], props["art_year"]), ("", "c. 1912"))
        self.assertNotIn(path, art.ASIDES.asked)
        details.visit()  # the next visit asks again
        self.assertEqual(self.serve(path, again=asker)["art_pending"], "true")

    def test_overlay(self):
        found = {**art.BLANK, "title": "Tiger", "collection": None, "genre": "animal"}
        found |= {"medium": "Oil on canvas", "depicts": ["tiger"]}
        # nothing from the file: the match as it is, a painting
        self.assertEqual(
            art.overlay(found, {}), found | {"hidden": [], "kind": "painting"}
        )
        # the file wins field by field; its null hides, the match's None is private
        entry = {"title": "The Tiger", "genre": None, "depicts": None}
        shown = art.overlay(found, entry)
        self.assertEqual(
            (shown["title"], shown["genre"], shown["depicts"], shown["collection"]),
            ("The Tiger", "", [], None),
        )
        # hidden listed, so a skin's fallback to the tags leaves them out too
        self.assertEqual(shown["hidden"], ["genre", "depicts"])
        self.assertEqual(art.overlay(found, {"collection": None})["collection"], "")
        self.assertEqual(art.overlay({}, {}), {})

    def test_the_kind(self):
        painting = {**art.BLANK, "title": "Tiger", "kind": "painting"}
        photograph = painting | {"kind": "photograph"}
        untyped = painting | {"kind": ""}
        kept_before = {k: v for k, v in painting.items() if k != "kind"}
        published = {"published_in": "Life"}
        for found, entry, kind in (
            (photograph, {}, "photograph"),  # the match's type
            (photograph, {"kind": "print"}, "print"),  # the entry's kind over it
            (painting, published, "photograph"),  # a photograph's field over it
            (painting, published | {"kind": "painting"}, "painting"),
            (untyped, {}, "painting"),  # a match Wikidata types as none of TYPES
            (kept_before, {}, "painting"),  # a verdict kept before types were asked
            ({}, {"title": "Mum"}, ""),  # neither says: left to the skin's tags
            ({}, published | {"print_type": None}, "photograph"),
            ({}, {"print_type": None}, ""),  # a hidden field says nothing
            (photograph, published | {"kind": None}, ""),  # a hidden kind is unsaid
        ):
            with self.subTest(found=found.get("kind"), entry=entry):
                self.assertEqual(art.overlay(found, entry)["kind"], kind)
        # unsaid, the entry's photograph fields are kept
        unsaid = art.overlay({}, published | {"kind": None})
        self.assertEqual(unsaid["published_in"], "Life")
        # a typed match, end to end: the painting query's P31
        path = f"{self.folder}{TIGER_NAME}"
        self.write({"files": {TIGER_NAME: {"qid": TIGER}}})
        typed = [["type", f"{base.wikidata.ENTITY}Q125191", "photograph"]]
        with mock.patch.dict(base.FIXTURE["paintings"], {TIGER: typed}):
            art.look_up(path, base.ALIVE)
        self.assertEqual(self.serve(path)["art_kind"], "photograph")

    def test_a_given_id_counts_as_a_match(self):
        # an id and no match (not answered, not found, the setting off): a painting
        self.assertEqual(art.overlay({}, {"title": "Tiger"}, TIGER)["kind"], "painting")
        named = f"Franz Marc - 'Tiger' (1912) [{TIGER}].jpg"
        self.write(
            {
                "defaults": {"year": "1912"},
                "files": {"hidden.jpg": {"qid": None}, "own.jpg": {"qid": TIGER}},
            }
        )
        off = mock.patch.object(
            base.utilities.ADDON, "getSettingBool", lambda key: False
        )
        with off:
            for name, kind in (
                (named, "painting"),  # the file name's [Q…]
                ("own.jpg", "painting"),  # the entry's qid
                ("hidden.jpg", ""),  # qid null: no id, so unsaid
                ("plain.jpg", ""),  # no id at all
            ):
                with self.subTest(name=name):
                    props = self.serve(f"{self.folder}{name}")
                    self.assertEqual(props["art_kind"], kind)

    def test_a_files_photograph_field_beats_the_defaults_kind(self):
        self.write(
            {
                "defaults": {"artist": "Margaret Bourke-White", "kind": "painting"},
                "files": {
                    "dam.jpg": {"published_in": "Life"},
                    "own.jpg": {"published_in": "Life", "kind": "painting"},
                    "other.jpg": {"title": "Not a photograph"},
                },
            }
        )
        entry = details.entry(f"{self.folder}dam.jpg")
        self.assertEqual(
            entry, {"artist": "Margaret Bourke-White", "published_in": "Life"}
        )
        props = self.serve(f"{self.folder}dam.jpg")
        self.assertEqual(
            (props["art_kind"], props["art_chip1"]), ("photograph", "Life")
        )
        # the file's own kind still wins; the defaults' stands for the others
        for name in ("own.jpg", "other.jpg"):
            self.assertEqual(self.serve(f"{self.folder}{name}")["art_kind"], "painting")

    def test_photograph(self):
        entry = {
            "kind": "photograph",
            "title": "Fort Peck Dam",
            "published_in": "Life",
            "issue": "Vol. 1, No. 1",
            "print_type": "Gelatin silver print",
        }
        shown = art.overlay({}, entry)
        self.assertEqual(shown["medium"], "Gelatin silver print")  # the medium's place
        self.assertEqual(shown["published_in"], "Life")
        # a painting has no photograph's fields
        painting = art.overlay({}, entry | {"kind": "painting"})
        self.assertNotIn("published_in", painting)
        self.assertEqual(painting["medium"], "")
        # with no kind, its own fields make it a photograph and are kept
        unsaid = art.overlay({}, {k: v for k, v in entry.items() if k != "kind"})
        self.assertEqual(shown, unsaid)
        self.write({"files": {"dam.jpg": entry | {"extra": [{"value": "Montana"}]}}})
        props = self.serve(f"{self.folder}dam.jpg")
        self.assertEqual(props["art_kind"], "photograph")
        self.assertEqual(
            [props.get(f"art_chip{n}") for n in range(1, 5)],
            ["Gelatin silver print", "Life • Vol. 1, No. 1", "Montana", None],
        )
        self.assertEqual(
            (props["art_extra_1_label"], props["art_extra_1"]), ("", "Montana")
        )

    def test_a_magazine_too_wide_with_its_issue_shows_alone(self):
        entry = {"published_in": "Life", "issue": "Vol. 1, No. 1 (23 November 1936)"}
        self.write({"files": {"dam.jpg": entry | {"commissioned_by": "FSA"}}})
        metric = SimpleNamespace(getlength=lambda text: 10.0 * len(text))
        params = "&chip_font=meta&chip_row=200&chip_gap=10&chip_padding=10"
        with base.patch_areas(skin_metric=lambda name: metric):
            props = self.serve(f"{self.folder}dam.jpg", params=params)
        # "Life • Vol. …" is 410 wide; "Life" is 60, and "FSA" (50) still fits after
        self.assertEqual(
            [props.get(f"art_chip{n}") for n in range(1, 4)], ["Life", "FSA", None]
        )
        self.assertEqual(props["art_issue"], entry["issue"])
        # an earlier chip with the joined text is kept; the magazine's own is swapped
        joined = {"print_type": "Life • V1", "published_in": "Life", "issue": "V1"}
        self.write({"files": {"dam.jpg": joined}}, mtime=2000)
        details._kept.clear()
        with base.patch_areas(skin_metric=lambda name: metric):
            props = self.serve(f"{self.folder}dam.jpg", params=params)
        self.assertEqual(
            [props.get(f"art_chip{n}") for n in (1, 2)], ["Life • V1", "Life"]
        )

    def test_served_with_the_setting_off(self):
        self.write(
            {
                "defaults": {"artist": "Franz Marc"},
                "files": {
                    TIGER_NAME: {
                        "qid": TIGER,
                        "extra": [{"label": "Seen", "value": "Lenbachhaus"}],
                    }
                },
            }
        )
        off = mock.patch.object(
            base.utilities.ADDON, "getSettingBool", lambda key: False
        )
        with off:
            props = self.serve(f"{self.folder}{TIGER_NAME}")
            # a picture with no entry of its own: the defaults still
            other = self.serve(f"{self.folder}other.jpg")
        self.assertEqual(self.asked, [])  # local: nothing asked
        self.assertEqual(
            {k: v for k, v in props.items() if v},
            {
                "art_found": "true",
                "art_kind": "painting",  # an id and no match (the setting off)
                "art_artist": "Franz Marc",
                "art_qid": TIGER,
                "art_chip1": "Seen: Lenbachhaus",
                "art_extra_1_label": "Seen",
                "art_extra_1": "Lenbachhaus",
                "art_path": f"{self.folder}{TIGER_NAME}",  # whose answer it is
            },
        )
        self.assertEqual(other["art_artist"], "Franz Marc")
        self.assertEqual(other["art_kind"], "")  # no kind, no id, no match: unsaid
        # an answer may come: the listing holds its text
        self.assertEqual(base.HOME.getProperty("art_details_folder"), self.folder)
        empty = f"{tempfile.mkdtemp()}/"
        self.assertEqual(self.serve(f"{empty}a.jpg", folder=empty), {})
        self.assertEqual(base.HOME.getProperty("art_details_folder"), "")

    def test_the_folder_entry(self):
        painter = f"{self.folder}Franz Marc/"
        os.mkdir(painter)
        self.write(
            {
                "folder": {"artist": "Franz Marc", "artist_qid": "Q44054"},
                "defaults": {"title": "Not the folder's"},
            },
            folder=painter,
        )
        props = self.serve(painter)  # the folder's tile in its parent's listing
        self.assertEqual(
            (props["art_found"], props["art_artist_qid"], props["art_title"]),
            ("true", "Q44054", ""),
        )
        self.assertEqual(self.serve(f"{self.folder}Other/"), {})

    def test_the_entry_over_the_match(self):
        path = f"{self.folder}{TIGER_NAME}"
        self.write({"files": {TIGER_NAME: {"qid": TIGER, "collection": None}}})
        art.look_up(path, base.ALIVE)
        props = self.serve(path)
        self.assertEqual(props["art_title"], "Tiger")  # Wikidata's, the file has none
        self.assertEqual(props["art_collection"], "")  # the file hides it
        self.assertEqual(props["art_collection_hidden"], "true")
        self.assertNotIn("Städel", [props.get(f"art_chip{n}") for n in range(1, 5)])

    def test_an_id_is_looked_up_in_any_folder(self):
        started = self.asides()
        asker = mock.Mock(current=lambda: True)
        self.write({"files": {"tiger.jpg": {"qid": TIGER}}})
        path = f"{self.folder}tiger.jpg"  # no "Artist - Title" name: the file states it
        self.serve(path, again=asker)
        self.assertEqual(len(started), 1)  # unmarked, but given an id: asked aside
        art.ASIDES._drain()
        props = self.serve(path, again=asker)
        self.assertEqual((props["art_qid"], props["art_artist"]), (TIGER, "Franz Marc"))
        self.assertEqual(props["art_artist_qid"], "Q44054")
        # a name's [Q-id] in an unmarked folder too
        named = f"{self.folder}Franz Marc - 'Tiger' (1912) [{TIGER}].jpg"
        self.assertTrue(art.wanted(named))
        # no id: the name's search is for marked folders only
        bare = f"{self.folder}{TIGER_NAME}"
        self.assertFalse(art.wanted(bare))
        art.mark(self.folder, True)
        self.assertTrue(art.wanted(bare))
        # the setting off: nothing, id or not
        with mock.patch.object(
            base.utilities.ADDON, "getSettingBool", lambda key: False
        ):
            self.assertFalse(art.wanted(path))

    def test_the_files_id_beats_the_names(self):
        name = f"Franz Marc - 'Tiger' (1912) [Q45585].jpg"  # Starry Night's: wrong
        self.write({"files": {name: {"qid": TIGER}}})
        self.assertEqual(art.look_up(f"{self.folder}{name}", base.ALIVE)["qid"], TIGER)
        self.assertNotIn("entities Q45585", self.asked)

    def test_qid_null_asks_nothing(self):
        art.mark(self.folder, True)
        self.write({"files": {TIGER_NAME: {"qid": None, "title": "Mine"}}})
        path = f"{self.folder}{TIGER_NAME}"
        self.assertFalse(art.wanted(path))
        self.assertEqual(self.serve(path)["art_title"], "Mine")
        Path(path).write_bytes(b"")  # the walk passes it over
        self.assertEqual(art.look_up_folder(self.folder), 0)
        self.assertEqual(self.asked, [])

    def test_a_changed_id_is_looked_up_again(self):
        path = f"{self.folder}{TIGER_NAME}"
        art.mark(self.folder, True)
        art.look_up(path, base.ALIVE)  # by the name's search
        self.assertEqual(art.verdict(path)["qid"], TIGER)
        self.write({"files": {TIGER_NAME: {"qid": "Q45585"}}})
        details.visit()
        self.assertIsNone(art.verdict(path))  # matched under another id: asked again
        self.assertEqual(art.look_up(path, base.ALIVE)["qid"], "Q45585")
        self.assertEqual(art.verdict(path)["qid"], "Q45585")

    def test_the_artwork_serve_carries_a_pictures_details(self):
        # art_details=true on info=artwork: its background picture's properties, as
        # info=art_details serves them; a plain plugin call asks nothing, never pending
        started = self.asides()
        self.write({"files": {TIGER_NAME: {"qid": TIGER, "collection": None}}})
        path = f"{self.folder}{TIGER_NAME}"
        artwork = base.handlers.PluginHandlers(
            {"info": "artwork", "art_details": "true"}, query="info=artwork"
        )
        props = artwork._picture_details(path)
        self.assertEqual((props["art_qid"], props["art_pending"]), (TIGER, ""))
        self.assertEqual(props["art_title"], "")  # not looked up: the entry alone
        self.assertEqual(started, [])
        art.look_up(path, base.ALIVE)
        props = artwork._picture_details(path)
        self.assertEqual(props, self.serve(path))
        self.assertEqual(
            (props["art_artist"], props["art_title"]), ("Franz Marc", "Tiger")
        )
        # not asked for, or no picture: nothing
        artwork.params.pop("art_details")
        self.assertEqual(artwork._picture_details(path), {})
        artwork.params["art_details"] = "true"
        self.assertEqual(artwork._picture_details(f"{self.folder}a.mp4"), {})

    def test_a_stated_id_with_no_item_is_a_miss(self):
        self.write({"files": {"x.jpg": {"qid": "Q999999999"}}})
        self.assertEqual(art.look_up(f"{self.folder}x.jpg", base.ALIVE), {})


FOXES_NAME = "Franz Marc - 'Foxes' (1913).jpg"
STARRY_NAME = "Vincent Van Gogh - 'Starry Night' (1890).jpg"
MARC = {"artist": "Franz Marc", "artist_qid": "Q44054"}


class StarterTest(unittest.TestCase):
    """Make details file (art_details_file): a starter details.json in a real folder."""

    answer, exists = DetailsTest.answer, DetailsTest.exists
    picture, serve, write = DetailsTest.picture, DetailsTest.serve, DetailsTest.write

    def setUp(self):
        DetailsTest.setUp(self)
        self.toasts = []
        dialog = SimpleNamespace(
            notification=lambda heading, message: self.toasts.append((heading, message))
        )
        patcher = mock.patch.object(base.actions.xbmcgui, "Dialog", lambda: dialog)
        patcher.start()
        self.addCleanup(patcher.stop)

    def pictures(self, *names, matched=()):
        """Files in the test's folder; those matched looked up, as a walk keeps them."""
        art.mark(self.folder, True)
        for name in names:
            Path(self.folder, name).write_bytes(b"")
        for name in matched:
            self.assertTrue(art.look_up(f"{self.folder}{name}", base.ALIVE))
        art.mark(self.folder, False)
        self.asked.clear()

    def make(self, path=None):
        """Run the action on the test's folder: the file written, or None."""
        base.actions.art_details_file(path=path or self.folder)
        written = Path(self.folder, details.NAME)
        return json.loads(written.read_text("utf-8")) if written.exists() else None

    def toast(self, string_id):
        """A toast of the string's, the folder's name under it."""
        name = Path(self.folder).name
        return base.actions.ADDON.getLocalizedString(string_id), name

    def test_one_artist_goes_in_defaults(self):
        os.mkdir(f"{self.folder}Sketches")  # a subfolder's pictures aren't listed
        Path(self.folder, "Sketches", "a.jpg").write_bytes(b"")
        others = "IMG_2041.jpg", "notes.txt", "comic.cbz"
        self.pictures(*others, TIGER_NAME, FOXES_NAME, matched=(TIGER_NAME, FOXES_NAME))
        base.HOME.setProperty("art_details_no_file", self.folder)
        written = self.make()
        self.assertEqual(
            written,
            {
                "version": 1,
                "defaults": MARC,
                "files": {FOXES_NAME: {}, TIGER_NAME: {}, "IMG_2041.jpg": {}},
            },
        )
        self.assertEqual([*written["files"]], [FOXES_NAME, TIGER_NAME, "IMG_2041.jpg"])
        self.assertEqual(self.asked, [])  # nothing asked of Wikidata
        self.assertEqual(self.toasts, [self.toast(32247)])
        self.assertEqual(base.HOME.getProperty("art_details_no_file"), "")
        # the kept matches still stand (no qid written), and the next visit reads the
        # file: the unmatched picture shows the folder's artist
        self.assertEqual(art.verdict(f"{self.folder}{TIGER_NAME}")["qid"], TIGER)
        props = self.serve(f"{self.folder}IMG_2041.jpg")
        self.assertEqual((props["art_artist"], props["art_title"]), ("Franz Marc", ""))
        self.assertEqual(self.asked, [])

    def test_two_artists_go_in_their_own_entries(self):
        self.pictures(
            "IMG_2041.jpg", TIGER_NAME, STARRY_NAME, matched=(TIGER_NAME, STARRY_NAME)
        )
        starry = {"artist": "Vincent van Gogh", "artist_qid": "Q5582"}
        self.assertEqual(
            self.make(),
            {
                "version": 1,
                "files": {TIGER_NAME: MARC, "IMG_2041.jpg": {}, STARRY_NAME: starry},
            },
        )

    def test_no_match_kept(self):
        # never looked up, or a miss: empty entries, no defaults, nothing asked
        name = "Natalia Goncharova - Los Gatos (1913).jpg"
        self.pictures(name, TIGER_NAME)
        art.mark(self.folder, True)
        self.assertEqual(art.look_up(f"{self.folder}{name}", base.ALIVE), {})
        art.mark(self.folder, False)
        self.asked.clear()
        written = self.make()
        self.assertEqual(written, {"version": 1, "files": {name: {}, TIGER_NAME: {}}})
        self.assertEqual(self.asked, [])

    def test_a_miss_named_for_another_artist_keeps_defaults_out(self):
        # defaults would lend the Goncharova Franz Marc: the file wins field by field
        name = "Natalia Goncharova - Los Gatos (1913).jpg"
        self.pictures(name, TIGER_NAME, matched=(TIGER_NAME,))
        art.mark(self.folder, True)
        self.assertEqual(art.look_up(f"{self.folder}{name}", base.ALIVE), {})
        written = self.make()
        self.assertEqual(written, {"version": 1, "files": {name: {}, TIGER_NAME: MARC}})
        self.assertEqual(self.serve(f"{self.folder}{name}").get("art_artist", ""), "")

    def test_a_given_id_named_for_another_artist_still_matches(self):
        # unmarked, not looked up yet: defaults' Franz Marc would fail the id's
        # creator check, a miss kept under an unchanged given id
        starry = "Vincent van Gogh - 'The Starry Night' [Q45585].jpg"
        self.pictures(starry, TIGER_NAME, matched=(TIGER_NAME,))
        written = self.make()
        self.assertEqual(written["files"], {starry: {}, TIGER_NAME: MARC})
        self.assertNotIn("defaults", written)
        details.visit()
        found = art.look_up(f"{self.folder}{starry}", base.ALIVE)
        self.assertEqual(
            (found["qid"], found["artist"]), ("Q45585", "Vincent van Gogh")
        )

    def test_a_name_for_the_same_artist_keeps_defaults(self):
        # unmatched, but named for the matches' artist (or for none): defaults stand
        study = "Marc - 'Study of a Horse'.jpg"
        self.pictures(study, "IMG_2041.jpg", TIGER_NAME, matched=(TIGER_NAME,))
        written = self.make()
        self.assertEqual(written["defaults"], MARC)
        self.assertEqual(set(written["files"]), {study, "IMG_2041.jpg", TIGER_NAME})

    def test_a_name_with_an_id_must_name_the_artist_exactly(self):
        # Jacopo's "Tintoretto - … [Q…]" beside Domenico Tintoretto's matches: its
        # id's creator check (_given) wants the whole name, so defaults stay out
        jacopo = art.parse("Tintoretto - 'Paradise' [Q1].jpg")
        self.assertFalse(art._names(jacopo, "Domenico Tintoretto"))
        self.assertTrue(art._names(jacopo._replace(qid=""), "Domenico Tintoretto"))
        self.assertTrue(art._names(jacopo, "Tintoretto"))
        given = f"Marc - 'Study' [{TIGER}].jpg"
        self.pictures(given, TIGER_NAME, matched=(TIGER_NAME,))
        written = self.make()
        self.assertEqual(
            written, {"version": 1, "files": {given: {}, TIGER_NAME: MARC}}
        )
        # named whole, its id keeps the defaults
        Path(self.folder, details.NAME).unlink()
        Path(self.folder, given).rename(Path(self.folder, f"Franz {given}"))
        self.assertEqual(self.make()["defaults"], MARC)

    def test_hidden_and_undecodable_names_left_out(self):
        # macOS's ._ files (shown with hidden files on); a name that isn't UTF-8,
        # listed surrogate-escaped, logged and left out so the rest is written
        self.pictures("._" + TIGER_NAME, TIGER_NAME, matched=(TIGER_NAME,))
        try:
            os.close(os.open(os.fsencode(self.folder) + b"Caf\xe9.jpg", os.O_CREAT))
            undecodable = 1
        except OSError:  # APFS refuses a name that isn't UTF-8 (EILSEQ)
            undecodable = 0
        with mock.patch.object(art.log, "warning") as warned:
            written = self.make()
        self.assertEqual(warned.call_count, undecodable)
        self.assertEqual(
            written, {"version": 1, "defaults": MARC, "files": {TIGER_NAME: {}}}
        )
        self.assertEqual(self.toasts, [self.toast(32247)])

    def test_never_over_a_file_there(self):
        self.pictures(TIGER_NAME, matched=(TIGER_NAME,))
        for mine in (
            '{"version": 1, "folder": {"artist_qid": "Q44054"}, "files": {}}',
            '{"files": {"a.jpg": {"title": "A",}}}',  # one that doesn't parse
        ):
            with self.subTest(mine=mine):
                self.toasts = []
                base.HOME.setProperty("art_details_no_file", self.folder)
                path = self.write(mine)
                base.actions.art_details_file(path=self.folder)
                self.assertEqual(path.read_text("utf-8"), mine)
                self.assertEqual(self.toasts, [self.toast(32248)])
                self.assertEqual(base.HOME.getProperty("art_details_no_file"), "")

    def test_one_that_appears_meanwhile_is_kept(self):
        self.pictures(TIGER_NAME)
        theirs = '{"files": {"b.jpg": {"title": "Theirs"}}}'
        starter = art.starter

        def appearing(path):
            found = starter(path)
            self.write(theirs)  # another device, as the folder lists
            return found

        with mock.patch.object(art, "starter", appearing), mock.patch.object(
            base.actions.log, "exception"
        ) as logged:
            self.make()
        logged.assert_called()
        self.assertEqual(Path(self.folder, details.NAME).read_text("utf-8"), theirs)
        self.assertEqual(self.toasts, [self.toast(32250)])

    def test_no_pictures(self):
        os.mkdir(f"{self.folder}Sketches")
        Path(self.folder, "Sketches", "a.jpg").write_bytes(b"")
        base.HOME.setProperty("art_details_no_file", self.folder)
        self.assertIsNone(self.make())
        self.assertEqual(self.toasts, [self.toast(32249)])
        # the item stays: the folder still holds no file
        self.assertEqual(base.HOME.getProperty("art_details_no_file"), self.folder)

    def test_cant_be_written_or_listed(self):
        self.pictures(TIGER_NAME)

        def refused(path, data):
            raise PermissionError(path)

        with mock.patch.object(details, "replace_file", refused), mock.patch.object(
            base.actions.log, "exception"
        ) as logged:
            self.assertIsNone(self.make())
        logged.assert_called()
        self.assertEqual(self.toasts, [self.toast(32250)])
        # a share asleep: Kodi lists it as empty, and it isn't there
        gone = f"{self.folder}gone/"
        self.toasts = []
        with mock.patch.object(base.actions.log, "exception"):
            base.actions.art_details_file(path=gone)
        self.assertEqual(self.toasts, [(self.toast(32250)[0], "gone")])
        self.assertFalse(os.path.exists(gone))

    def test_a_path_as_kodi_shows_it(self):
        # no user details, as a walk lists it; a folder no walk can list is refused
        with mock.patch.object(
            art, "starter", return_value={"files": {"a.jpg": {}}}
        ) as starter, mock.patch.object(details, "make") as make, mock.patch.object(
            base.actions.xbmcvfs, "exists", return_value=False
        ):
            base.actions.art_details_file(path="smb://ash:pw@nas/Art/Marc")
            for path in ("multipath://a/", "zip://x.zip/", "plugin://p/", "upnp://u/"):
                base.actions.art_details_file(path=path)
        starter.assert_called_once_with("smb://nas/Art/Marc/")
        self.assertEqual(make.call_args[0][0], "smb://nas/Art/Marc/")
        self.assertEqual(
            self.toasts, [(base.actions.ADDON.getLocalizedString(32247), "Marc")]
        )

    def test_the_serve_offers_the_item(self):
        # on a folder with no details.json, whatever the setting (the item tests it)
        painter = f"{self.folder}Franz Marc/"
        os.mkdir(painter)
        off = mock.patch.object(
            base.utilities.ADDON, "getSettingBool", lambda key: False
        )
        with off:
            self.serve(painter)
        self.assertEqual(base.HOME.getProperty("art_details_no_file"), painter)
        self.write("{not json", folder=painter)  # one there, read or not
        details.visit()
        with mock.patch.object(details.log, "exception"):
            self.serve(painter)
        self.assertEqual(base.HOME.getProperty("art_details_no_file"), "")
        # nor where a walk couldn't list it
        for path in ("multipath://abc/", "zip://x.zip/"):
            base.HOME.setProperty("art_details_no_file", path)
            self.serve(path)
            self.assertEqual(base.HOME.getProperty("art_details_no_file"), "")

    def test_the_context_item(self):
        addon = ET.parse(base.HELPER / "addon.xml").getroot()
        (item,) = [
            i for i in addon.iter("item") if i.get("args") == "action=art_details_file"
        ]
        self.assertEqual(item.findtext("label"), "32853")
        # every test must hold: the setting's gate is one of them, not an alternative
        tests = item.findtext("visible").split(" + ")
        self.assertCountEqual(
            tests,
            [
                "!String.IsEmpty(Window(home).Property(helper_active))",
                "Addon.SettingBool(script.copacetic.helper,wikidata)",
                "Window.IsActive(pictures)",
                "ListItem.IsFolder",
                "String.IsEqual(Window(home).Property(art_details_no_file),"
                "ListItem.FolderPath)",
            ],
        )


if __name__ == "__main__":
    unittest.main()
