"""
Offline checks for saving an artwork (the art_save action, shared/art_details.py's
saving, http.get_bytes): the file name, made safe, read back by parse, room kept for
its Q-id, Untitled for a work with no title;
Save to Pictures beside the picture its page was opened from, or in the artist's
folder beside that picture's when it is named for its painter, else into the artist's
folder under the art_save_folder setting, asked once when empty, and Save to… into a
folder and name the user picks; the Q-id merged into the folder's details.json (a
hand-edited one kept as written, one that doesn't parse left alone and the id put in
the name, as where details.json can't be written; a name another work has taken with
its id); a file already there not fetched again; a picture Commons serves whole as a
PNG converted to JPEG; a failure toasted and logged with its traceback, leaving no
file; the saved file's art details kept at once, by its path and mtime, read by the
serve in any folder, as given its id; an open Pictures window listed again only when
it lists the saved file's folder or that folder's parent (no user details, either
separator); the context items on works only.

Wikidata answers come from art_details_offline's fixtures and stubs, with J. M. W.
Turner's works added; Commons and Kodi's dialogs are stubbed. Run from the helper
root:
python tests/art_save_offline.py
"""

import importlib.util
import io
import json
import os
import shutil
import tempfile
import unittest
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import art_details_offline as base  # its Kodi stubs and Wikidata answers

from resources.lib.apis import http  # noqa: E402
from resources.lib.apis.http import HttpError  # noqa: E402
from resources.lib.script import actions  # noqa: E402
from resources.lib.shared import art_details as art  # noqa: E402
from resources.lib.shared.paths import shown_by  # noqa: E402
from resources.lib.shared.utilities import fold  # noqa: E402

TURNER, DIDO = base.TURNER, "Q910201"
RAIL_PATH = f"plugin://script.copacetic.helper/art_rail/{TURNER}/{DIDO}"
NAME = "J. M. W. Turner - 'Dido Building Carthage' (1815)"
JPEG = b"\xff\xd8\xff\xe0 a JPEG's bytes"
UNSAFE = '<>:"/\\|?*'
# Turner as the works search finds him, and Dido's own fields
WORKS = {
    "qid": TURNER,
    "label": "J. M. W. Turner",
    "works": [[DIDO, 12, [1815], ["Dido Building Carthage"]]],
}
DIDO_ROWS = [["title", "Dido Building Carthage"], ["inception", "1815-01-01T00:00:00Z"]]


class File:
    """xbmcvfs.File on the local disk: write answers True, as Kodi's."""

    def __init__(self, path, mode="rb"):
        self.file = open(path, mode)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.file.close()

    def readBytes(self):
        return self.file.read()

    def write(self, data):
        self.file.write(data)
        return True


def listdir(path):
    """xbmcvfs.listdir on the local disk: its folders' and files' names."""
    children = [*Path(path).iterdir()]
    return [c.name for c in children if c.is_dir()], [
        c.name for c in children if c.is_file()
    ]


def stat(path):
    """xbmcvfs.Stat on the local disk: a file's mtime, 0 for none."""
    return SimpleNamespace(
        st_mtime=lambda: os.stat(path).st_mtime if os.path.exists(path) else 0
    )


class ArtSaveTest(unittest.TestCase):
    """Wikidata answers as in art_details_offline; each Commons fetch in self.fetched."""

    answer, exists = base.ArtDetailsTest.answer, base.ArtDetailsTest.exists
    picture = base.ArtDetailsTest.picture

    def setUp(self):
        base.ArtDetailsTest.setUp(self)
        self.root = Path(tempfile.mkdtemp())
        self.settings = {"art_save_folder": f"{self.root}/"}
        self.fetched, self.toasts, self.browsed = [], [], []
        self.browse, self.typed, self.body = "", None, JPEG
        dialog = SimpleNamespace(
            notification=lambda heading, message, time=5000: self.toasts.append(
                (heading, message)
            ),
            browse=self.browse_folder,
            input=lambda heading, defaultt="": (
                defaultt if self.typed is None else self.typed
            ),
        )
        for target, name, value in (
            (base.FIXTURE["artists"], "J. M. W. Turner", WORKS),
            (base.PAINTERS, TURNER, WORKS),
            (base.FIXTURE["paintings"], DIDO, DIDO_ROWS),
            (base.ENTITIES, DIDO, ("Dido Building Carthage", (TURNER,))),
            (base.ENTITIES, TURNER, ("J. M. W. Turner", ())),
        ):
            patcher = mock.patch.dict(target, {name: value})
            patcher.start()
            self.addCleanup(patcher.stop)
        for target, name, value in (
            (art.http, "get_bytes", self.get_bytes),
            (art.xbmcvfs, "File", File),
            (art.xbmcvfs, "listdir", listdir),
            (art.xbmcvfs, "Stat", stat),
            (art.xbmcvfs, "rename", lambda old, new: os.rename(old, new) or True),
            (actions.xbmcgui, "Dialog", lambda: dialog),
            (actions.ADDON, "getSettingString", self.settings.get),
            (actions.ADDON, "setSettingString", self.settings.__setitem__),
        ):
            patcher = mock.patch.object(target, name, value, create=True)
            patcher.start()
            self.addCleanup(patcher.stop)
        # The page is open: its rail and artist are kept, as the serve keeps them
        base.wikidata.artist(TURNER)
        base.wikidata.rail("gallery", TURNER)
        self.asked = []

    def get_bytes(self, url, timeout=30):
        self.fetched.append(url)
        if isinstance(self.body, Exception):
            raise self.body
        return self.body

    def browse_folder(self, type, heading, shares, defaultt=""):
        """Kodi's browser: its pick, else (a cancel) the folder it started in."""
        self.browsed.append((type, heading, shares, defaultt))
        return self.browse or defaultt

    def saved(self, directory=None):
        """The pictures saved under the root, as paths relative to it."""
        return sorted(
            str(p.relative_to(directory or self.root))
            for p in (directory or self.root).rglob("*.jpg")
        )

    def string(self, string_id):
        return actions.ADDON.getLocalizedString(string_id)

    def toast(self, string_id):
        """A toast of the string's, Dido's title under it."""
        return self.string(string_id), "Dido Building Carthage"

    def parts(self):
        """Part files left anywhere under the root."""
        return [*self.root.rglob("*.part")]

    def test_name_reads_back(self):
        for (artist, title, year, qid), expected in (
            (("J. M. W. Turner", "Dido Building Carthage", "1815", DIDO), None),
            (("Edgar Degas", "L'Absinthe", "1876", "Q1"), None),  # an apostrophe stays
            (("Hokusai", "Fine Wind, Clear Morning", "", "Q2"), None),  # no year
            (
                ("René Magritte", 'Ceci: "The Treachery" of Images?', "1929", "Q3"),
                "Ceci The Treachery of Images",
            ),
            (("A <B> | C*", "Day/Night\\Dusk\tII.", "1900", "Q4"), "Day-Night-Dusk II"),
        ):
            with self.subTest(title=title):
                name = art.save_name(artist, title, year, qid)
                self.assertFalse(set(name) & set(UNSAFE))
                parsed = art.parse(f"/pictures/{art.save_artist(artist)}/{name}.jpg")
                self.assertEqual(parsed.artist, art.save_artist(artist))
                self.assertEqual(parsed.title, expected or title)
                self.assertEqual(parsed.years, (int(year),) * 2 if year else None)
                self.assertEqual(parsed.qid, "")  # clean: the id is details.json's
                tagged = art.parse(f"{art.tagged(name, qid)}.jpg")
                self.assertEqual(tagged._replace(qid=""), parsed._replace(qid=""))
                self.assertEqual(tagged.qid, qid)  # where details.json can't take it
        self.assertEqual(
            art.save_name("J. M. W. Turner", "Dido Building Carthage", "1815", DIDO),
            NAME,
        )
        self.assertEqual(art.safe("Brueghel the Elder."), "Brueghel the Elder")
        # a title made safe to nothing: Untitled, as for no label
        dots = "." * 300 + " Canal"  # cut to its dots alone
        for title in ("?", "...", "“”", "*:", "", "‘.’", ".‘", "‘ . ’", dots):
            with self.subTest(title=title):
                self.assertEqual(
                    art.save_name("J. M. W. Turner", title, "", "Q5"),
                    "J. M. W. Turner - 'Untitled'",
                )
        # a saved file's artist folds as its label: the look-up's [Q-id] test holds
        for label in (
            'Master of the "Small" Passion: Circle / Workshop?',
            "A - B.",
            "A '- B",  # a quote mark gone leaves a dash between spaces
            "A - '",  # or one at the end, which " - " would follow
            "x – ’",
            "A /.’",  # a dot gone after the quote mark: a slash's hyphen at the end
        ):
            with self.subTest(label=label):
                name = art.save_name(label, "Title", "", "Q1")
                parsed = art.parse(f"{name}.jpg")
                self.assertEqual(fold(parsed.artist), fold(label))
                self.assertEqual(parsed.artist, art.save_artist(label))  # its folder

    def test_long_titles_fit(self):
        for title in (
            "A View of the Grand Canal " * 20,  # cut at a word
            "富嶽三十六景" * 40,  # no spaces, three bytes a character
            "Edo " + "富嶽三十六景" * 40,  # one space early: not cut back to "Edo"
        ):
            with self.subTest(title=title[:12]):
                name = art.tagged(
                    art.save_name("J. M. W. Turner", title, "1815", DIDO), DIDO
                )
                self.assertLessEqual(len(f"{name}.jpg".encode()), art.NAME_BYTES)
                parsed = art.parse(f"{name}.jpg")
                self.assertTrue(title.startswith(parsed.title))
                self.assertGreater(len(parsed.title.encode()), 150)
                self.assertEqual((parsed.years, parsed.qid), ((1815, 1815), DIDO))

    def test_long_artists_fit(self):
        # an artist cut at ARTIST_BYTES, at a word, in the name and its folder alike:
        # Untitled whole, a long title keeping what is left, the Q-id always there
        qid = "Q1234567890"  # longer than any Wikidata id yet
        for artist in (
            "Master of the Legend of Saint Ursula and Workshop " * 6,  # at a word
            "歌川広重" * 30,  # no spaces, three bytes a character
            "Atelier. " * 20,  # a cut ending in a dot
            "X" * 149 + "'" + "Y" * 30,  # a cut ending on a quote mark parse drops
        ):
            cut = art.save_artist(artist)
            self.assertLessEqual(len(cut.encode()), art.ARTIST_BYTES)
            self.assertEqual(cut, art.safe(cut))  # no edge Windows drops
            for title in ("?", "Dido Building Carthage", "富嶽三十六景" * 40):
                with self.subTest(artist=artist[:8], title=title[:8]):
                    name = art.tagged(art.save_name(artist, title, "1815", qid), qid)
                    self.assertLessEqual(len(f"{name}.jpg".encode()), art.NAME_BYTES)
                    parsed = art.parse(f"{name}.jpg")
                    self.assertEqual((parsed.artist, parsed.qid), (cut, qid))
                    if title == "?":
                        self.assertEqual(parsed.title, "Untitled")  # whole
                    else:  # whole, or cut keeping at least 70 bytes
                        self.assertTrue(title.startswith(parsed.title))
                        self.assertGreaterEqual(
                            len(parsed.title.encode()), min(len(title.encode()), 70)
                        )
        self.assertEqual(
            art.save_name("Master of " * 20, "?", "", "Q1"),
            ("Master of " * 15).rstrip() + " - 'Untitled'",  # at a word
        )
        # a name that fits is as before: no cut
        self.assertEqual(art.save_artist("J. M. W. Turner"), "J. M. W. Turner")
        # nor one that fits once its spaced dashes close up, measured as saved
        for parts in (["A" * 74, "B" * 75], ["Abcdefghijklmnopqrst"] * 7):
            with self.subTest(parts=len(parts)):
                label = " - ".join(parts)
                self.assertGreater(len(label.encode()), art.ARTIST_BYTES)
                self.assertEqual(art.save_artist(label), "-".join(parts))
        # nor one that fits once a stray quote mark and its space are gone
        label = "A" * 147 + " ' BB"
        self.assertGreater(len(label.encode()), art.ARTIST_BYTES)
        self.assertEqual(art.save_artist(label), "A" * 147 + " BB")

    def test_a_255_byte_name_saves(self):
        # the longest name a folder takes, its part file beside it named by a token
        long = "富嶽三十六景" * 40
        name = art.tagged(art.save_name("J. M. W. Turner", long, "1815", DIDO), DIDO)
        self.assertGreater(len(f"{name}.jpg".encode()), 250)
        path = art.save_path(str(self.root), name)
        self.assertTrue(art.save(JPEG, path))
        self.assertEqual(self.saved(), [f"{name}.jpg"])
        self.assertEqual(self.parts(), [])

    def test_save_to_pictures(self):
        actions.art_save(path=RAIL_PATH)
        self.assertEqual(self.saved(), [f"J. M. W. Turner/{NAME}.jpg"])
        path = self.root / "J. M. W. Turner" / f"{NAME}.jpg"
        self.assertEqual(path.read_bytes(), JPEG)
        self.assertEqual(
            self.fetched,
            [
                "https://commons.wikimedia.org/wiki/Special:FilePath/"
                "Dido%20building%20Carthage.jpg?width=3840"
            ],
        )
        self.assertEqual(self.toasts, [self.toast(32245), self.toast(32241)])
        self.assertEqual(self.parts(), [])
        self.assertEqual(self.browsed, [])  # the setting's folder: no dialog
        # its id in the folder's details.json, the name kept clean
        written = json.loads((path.parent / "details.json").read_text("utf-8"))
        self.assertEqual(
            written, {"version": 1, "files": {f"{NAME}.jpg": {"qid": DIDO}}}
        )
        # the page's answers were kept: only the file's look-up asks, by its Q-id
        self.assertEqual(
            self.asked, [f"entities {DIDO}", f"entities {TURNER}", f"painting {DIDO}"]
        )
        found = art.verdict(str(path))
        self.assertEqual(
            (found["qid"], found["title"], found["artist"], found["year"]),
            (DIDO, "Dido Building Carthage", "J. M. W. Turner", "1815"),
        )
        os.utime(path, (1, 1))  # changed since: no verdict, as for any file
        self.assertIsNone(art.verdict(str(path)))

    def test_no_english_title_saves_as_untitled(self):
        # the rail's sketch has no English label, nor a year: Untitled, its Q-id in
        # details.json; a second untitled work of his, with a year, beside it
        self.untitled_pair("1820")

    def test_two_untitled_works_with_no_year(self):
        # the same name for two works: the second takes its Q-id in the name
        self.untitled_pair("")

    def untitled_pair(self, year):
        sketch, study = "Q910202", "Q910203"
        rail = base.ARTIST["rails"][f"gallery:{TURNER}"]
        row = [f"http://www.wikidata.org/entity/{study}", "", rail[1][2], year]
        with mock.patch.dict(
            base.ARTIST["rails"], {f"gallery:{TURNER}": [*rail, row]}
        ), mock.patch.dict(
            base.ENTITIES, {sketch: ("", (TURNER,)), study: ("", (TURNER,))}
        ):
            gallery = base.wikidata.RAIL_KINDS["gallery"]
            base.ApiCacheHandler().drop(f"wikidata:{gallery}:{TURNER}")
            base.wikidata.rail("gallery", TURNER)  # the page shows the study too
            for qid in (sketch, study):
                actions.art_save(path=f"{RAIL_PATH[:-len(DIDO)]}{qid}")
        names = {
            sketch: "J. M. W. Turner - 'Untitled'",
            study: (
                f"J. M. W. Turner - 'Untitled' ({year})"
                if year
                else f"J. M. W. Turner - 'Untitled' [{study}]"
            ),
        }
        self.assertEqual(
            self.saved(), sorted(f"J. M. W. Turner/{n}.jpg" for n in names.values())
        )
        untitled = [(self.string(32245), "Untitled"), (self.string(32241), "Untitled")]
        self.assertEqual(self.toasts, untitled * 2)
        # each read back by its own id, as any saved work, titled Untitled
        for qid, name in names.items():
            with self.subTest(qid=qid):
                found = art.verdict(f"{self.root}/J. M. W. Turner/{name}.jpg")
                self.assertEqual((found["qid"], found["title"]), (qid, "Untitled"))

    def test_a_namesake_never_matches(self):
        # the search would find another J. M. W. Turner, not a painter of Dido's
        other = {"qid": "Q1", "label": "J. M. W. Turner", "works": []}
        with mock.patch.dict(base.FIXTURE["artists"], {"J. M. W. Turner": other}):
            actions.art_save(path=RAIL_PATH)
        path = f"{self.root}/J. M. W. Turner/{NAME}.jpg"
        self.assertEqual(art.verdict(path)["artist_qid"], TURNER)
        self.assertNotIn("search J. M. W. Turner", self.asked)
        # and nothing is kept for the name: the search answers as ever
        self.assertIsNone(base.ApiCacheHandler().get("wikidata:artist:jmwturner"))

    def test_a_name_typed_over(self):
        # Save to… under another artist's name: the id isn't that artist's work
        # but details.json states the id the save wrote: the work, by Wikidata's artist
        self.browse, self.typed = f"{self.root}/", "Claude Monet - 'Dido' [Q910201]"
        path = f"{self.root}/Claude Monet - 'Dido' [Q910201].jpg"
        actions.art_save(path=RAIL_PATH, choose="true")
        self.assertNotIn("search Claude Monet", self.asked)
        self.assertEqual(art.verdict(path)["artist"], "J. M. W. Turner")
        # where details.json didn't take it, the name's id: the name's search, a miss
        (self.root / "details.json").unlink()
        art.details.visit()
        art.mark(f"{self.root}/", True)
        art.forget(path)
        art.look_up(path, lambda: True)
        self.assertIn("search Claude Monet", self.asked)
        self.assertEqual(art.verdict(path), {})

    def test_kept_answers_whatever_their_age(self):
        cache = base.ApiCacheHandler()
        kinds = base.wikidata.PAGE, base.wikidata.RAIL_KINDS["gallery"]
        for kind in kinds:  # stale: kept, past 30 days
            key = f"wikidata:{kind}:{TURNER}"
            cache.put(key, cache.get(key)[0], -1)
        found = art.gallery_work(TURNER, DIDO)
        self.assertEqual(
            found[:3], ("J. M. W. Turner", "Dido Building Carthage", "1815")
        )
        self.assertEqual(self.asked, [])  # none asked again
        cache.clear("wikidata:%")  # none kept: asked
        self.assertEqual(art.gallery_work(TURNER, DIDO), found)
        self.assertEqual(self.asked, [f"artist {TURNER}", f"gallery {TURNER}"])

    def test_no_look_up_with_the_setting_off(self):
        with mock.patch.object(
            actions.ADDON, "getSettingBool", lambda key: key != "wikidata"
        ):
            actions.art_save(path=RAIL_PATH)
        self.assertEqual(self.saved(), [f"J. M. W. Turner/{NAME}.jpg"])
        self.assertEqual(self.asked, [])  # saved, but nothing asked of Wikidata

    def test_read_by_its_id_in_any_folder(self):
        actions.art_save(path=RAIL_PATH)
        path = f"{self.root}/J. M. W. Turner/{NAME}.jpg"
        plugin = base.handlers.PluginHandlers(
            {"info": "art_details"}, query=f"info=art_details&path={path}"
        )
        serve = lambda: plugin.art_details()[0]["properties"]
        self.assertEqual(serve()["art_qid"], DIDO)  # given its id: read unmarked
        art.mark(f"{self.root}/", True)  # the root: the artist's folder follows
        self.assertEqual(serve()["art_qid"], DIDO)
        self.assertEqual(self.asked[-1], f"painting {DIDO}")  # the serve asked nothing

    def test_kept_by_the_path_without_user_details(self):
        saved = "smb://ash:pw@nas/Art/J. M. W. Turner/x.jpg"
        with mock.patch.object(art, "save_path", return_value=saved), mock.patch.object(
            art, "save", return_value=True
        ), mock.patch.object(
            art.details, "write_qid", return_value=True
        ), mock.patch.object(
            art, "look_up"
        ) as look_up:
            actions.art_save(path=RAIL_PATH)
        self.assertEqual(look_up.call_args[0][0], "smb://nas/Art/J. M. W. Turner/x.jpg")

    def test_merged_into_a_hand_edited_details_file(self):
        # Ash's own file: everything kept as written, the id merged into his entry
        # for the same file (named in another case)
        folder = self.root / "J. M. W. Turner"
        folder.mkdir()
        mine = {
            "version": 1,
            "_note": "hand-written",
            "folder": {"artist_qid": TURNER},
            "defaults": {"artist": "J. M. W. Turner"},
            "files": {
                "other.jpg": {"title": "Other", "future_key": [1, 2]},
                NAME.upper() + ".jpg": {"year": "c. 1815"},
            },
        }
        (folder / "details.json").write_text(json.dumps(mine), "utf-8")
        actions.art_save(path=RAIL_PATH)
        written = json.loads((folder / "details.json").read_text("utf-8"))
        key = NAME.upper() + ".jpg"
        mine["files"][key]["qid"] = DIDO
        self.assertEqual(written, mine)
        self.assertEqual(self.saved(folder), [f"{NAME}.jpg"])
        self.assertEqual(self.toasts[-1], self.toast(32241))
        self.assertEqual([*folder.glob("*.tmp")], [])

    def test_a_details_file_that_doesnt_parse_is_left_alone(self):
        folder = self.root / "J. M. W. Turner"
        folder.mkdir()
        broken = b'{"files": {"a.jpg": {"title": "A",}}}'
        (folder / "details.json").write_bytes(broken)
        with mock.patch.object(art.details.log, "exception") as logged:
            actions.art_save(path=RAIL_PATH)
        logged.assert_called()
        self.assertEqual((folder / "details.json").read_bytes(), broken)
        # the id in the name, as before details.json, and the toast says so
        self.assertEqual(self.saved(folder), [f"{art.tagged(NAME, DIDO)}.jpg"])
        self.assertEqual(self.toasts[-1], self.toast(32246))
        found = art.verdict(str(folder / f"{art.tagged(NAME, DIDO)}.jpg"))
        self.assertEqual(found["qid"], DIDO)
        # saved again: there by the name's id
        self.toasts = []
        with mock.patch.object(art.details.log, "exception"):
            actions.art_save(path=RAIL_PATH)
        self.assertEqual(self.toasts[-1], self.toast(32242))

    def test_a_details_file_that_cant_be_written(self):
        def refused(path, data):
            raise PermissionError(path)

        with mock.patch.object(art.details, "replace_file", refused), mock.patch.object(
            art.details.log, "exception"
        ):
            actions.art_save(path=RAIL_PATH)
        folder = self.root / "J. M. W. Turner"
        self.assertEqual(self.saved(folder), [f"{art.tagged(NAME, DIDO)}.jpg"])
        self.assertFalse((folder / "details.json").exists())
        self.assertEqual(self.toasts[-1], self.toast(32246))

    def share(self, rename=None, exists=None):
        """
        xbmcvfs on a share smb://nas/, kept in a local folder; Kodi's rename won't
        replace a file. :return: The folder and a patcher.
        """
        share = self.root / "share"
        share.mkdir(exist_ok=True)
        local = lambda path: path.replace("smb://nas/", f"{share}/")

        def refusing(old, new):
            if os.path.exists(local(new)):
                return False
            os.rename(local(old), local(new))
            return True

        return share, mock.patch.multiple(
            art.details.xbmcvfs,
            File=lambda path, mode="rb": File(local(path), mode),
            rename=rename or refusing,
            delete=lambda path: os.remove(local(path)) or True,
            exists=exists or (lambda path: os.path.exists(local(path))),
            listdir=lambda path: listdir(local(path)),
            create=True,
        )

    def test_a_details_file_on_a_share(self):
        # made through a part file renamed in; where the share won't rename over the
        # file, the old one is set aside until the new one is in
        share, patcher = self.share()
        for target_there in (False, True):
            with self.subTest(target_there=target_there), patcher:
                self.assertTrue(art.details.write_qid("smb://nas/a.jpg", DIDO))
                written = json.loads((share / "details.json").read_text("utf-8"))
                self.assertEqual(written["files"]["a.jpg"], {"qid": DIDO})
                self.assertEqual([*share.glob("*.part")] + [*share.glob("*.old")], [])

    def test_a_failed_rename_keeps_the_file(self):
        # the share drops between the renames: the hand-written file is put back
        share, patcher = self.share()
        mine = b'{"files": {"b.jpg": {"title": "Mine"}}}'
        (share / "details.json").write_bytes(mine)
        calls = []

        def rename(old, new):
            calls.append(new)
            local = lambda p: p.replace("smb://nas/", f"{share}/")
            # refused over the file, then the part file's rename in fails
            if os.path.exists(local(new)) or old.endswith(".part"):
                return False
            os.rename(local(old), local(new))
            return True

        _, patcher = self.share(rename=rename)
        with patcher, mock.patch.object(art.details.log, "exception"):
            self.assertFalse(art.details.write_qid("smb://nas/a.jpg", DIDO))
        self.assertEqual((share / "details.json").read_bytes(), mine)
        self.assertEqual([*share.glob("*.part")] + [*share.glob("*.old")], [])
        # the share gone before the rename back too: an error names the .old file
        dropped = lambda old, new: not old.endswith(("part", ".old")) and rename(
            old, new
        )
        _, patcher = self.share(rename=dropped)
        with patcher, mock.patch.object(
            art.details.log, "exception"
        ), mock.patch.object(art.details.log, "error") as error:
            self.assertFalse(art.details.write_qid("smb://nas/a.jpg", DIDO))
        (old,) = share.glob("*.old")
        self.assertEqual(old.read_bytes(), mine)
        self.assertIn(f"smb://nas/{old.name}", error.call_args[0][0])

    def test_never_written_over_a_file_not_read(self):
        # a share that says the file isn't there on a stat error (just woken, a
        # dropped session): nothing written, the id in the name instead
        share, _ = self.share()
        mine = b'{"files": {"b.jpg": {"title": "Mine"}}}'
        (share / "details.json").write_bytes(mine)
        for case, exists in (
            ("exists fails", lambda path: False),
            ("only the file's fails", lambda path: path.endswith("/")),
        ):
            with self.subTest(case=case):
                _, patcher = self.share(exists=exists)
                with patcher, mock.patch.object(art.details.log, "exception"):
                    self.assertFalse(art.details.write_qid("smb://nas/a.jpg", DIDO))
                self.assertEqual((share / "details.json").read_bytes(), mine)
        # a read that fails: left alone too
        _, patcher = self.share()
        broken = lambda path, mode="rb": (_ for _ in ()).throw(OSError(path))
        with patcher, mock.patch.object(
            art.details.xbmcvfs, "File", broken
        ), mock.patch.object(art.details.log, "exception"):
            self.assertFalse(art.details.write_qid("smb://nas/a.jpg", DIDO))
        self.assertEqual((share / "details.json").read_bytes(), mine)

    def test_a_file_that_appears_meanwhile_is_kept(self):
        # made only where none is there: one written meanwhile (another device) stays
        share, patcher = self.share()
        theirs = b'{"files": {"c.jpg": {"qid": "Q7"}}}'
        real = File

        def appearing(path, mode="rb"):
            if "w" in mode:
                (share / "details.json").write_bytes(theirs)
            return real(path.replace("smb://nas/", f"{share}/"), mode)

        with patcher, mock.patch.object(
            art.details.xbmcvfs, "File", appearing
        ), mock.patch.object(art.details.log, "exception"):
            self.assertFalse(art.details.write_qid("smb://nas/a.jpg", DIDO))
        self.assertEqual((share / "details.json").read_bytes(), theirs)
        self.assertEqual([*share.glob("*.part")], [])

    def test_already_there(self):
        actions.art_save(path=RAIL_PATH)
        path = self.root / "J. M. W. Turner" / f"{NAME}.jpg"
        path.write_bytes(b"Ash's own")
        self.fetched, self.toasts = [], []
        actions.art_save(path=RAIL_PATH)
        self.assertEqual(self.fetched, [])  # nothing fetched
        self.assertEqual(path.read_bytes(), b"Ash's own")  # nor overwritten
        self.assertEqual(self.toasts, [self.toast(32245), self.toast(32242)])

    def test_pictures_listed_again(self):
        # a save lists an open Pictures window again when it lists the saved file's
        # folder (read without its separator) or the one the artist's folder was made
        # in; a folder further up, the sources, or a work already there, isn't (a
        # cancelled relist would fall back to the root)
        saved_in = f"{self.root}/J. M. W. Turner"
        for active, fresh, listed, expected in (
            (False, True, saved_in, []),
            (True, True, saved_in, ["Container.Refresh"]),
            (True, True, f"{self.root}/", ["Container.Refresh"]),
            (True, True, f"{self.root.parent}/", []),
            (True, True, "", []),
            (True, False, saved_in, []),
        ):
            executed = []
            labels = {"Container.FolderPath": listed}
            with self.subTest(
                active=active, fresh=fresh, listed=listed
            ), mock.patch.object(
                actions, "condition", {"Window.IsActive(pictures)": active}.get
            ), mock.patch.object(
                actions, "infolabel", lambda label: labels.get(label, "")
            ), mock.patch.object(
                actions.log, "execute", executed.append
            ):
                if fresh:
                    shutil.rmtree(self.root / "J. M. W. Turner", ignore_errors=True)
                actions.art_save(path=RAIL_PATH)
                self.assertEqual(executed, expected)

    def test_shown_by_the_listed_folder(self):
        # Container.FolderPath has no user details, nor always its separator; a
        # listing shows its folders too (a new artist's beside the picture's)
        for path, listed, expected in (
            ("smb://ash:pw@nas/Art/a.jpg", "smb://nas/Art/", True),
            ("smb://ash@nas/Art/a.jpg", "smb://nas/Art", True),
            ("smb://nas/Art/Renoir/a.jpg", "smb://nas/Art/", True),
            ("smb://ash@nas/Art/Renoir/a.jpg", "smb://nas/Art", True),
            ("smb://nas/Art/Renoir/Old/a.jpg", "smb://nas/Art/", False),
            ("smb://nas/Art/a.jpg", "smb://nas/Art/Turner/", False),
            ("smb://nas/Art/a.jpg", "smb://nas/", True),
            ("smb://nas/Art/a.jpg", "", False),
            ("/Art/a.jpg", "", False),
            ("C:\\Art\\a.jpg", "C:\\Art", True),
            ("C:\\Art\\Renoir\\a.jpg", "C:\\Art", True),
            ("/home/ash/Art/a.jpg", "/home/ash/Art/", True),
            ("/home/ash/Art/Renoir/a.jpg", "/home/ash/", False),
        ):
            with self.subTest(path=path, listed=listed):
                self.assertIs(shown_by(path, listed), expected)

    def test_saved_before_under_another_title(self):
        # its Q-id's file in the artist's folder, under an older label or the id
        # itself (as helper #293 named a work with no label): the work is there
        folder = self.root / "J. M. W. Turner"
        folder.mkdir()
        for old in ("'Dido' (1815)", f"'{DIDO}'"):
            with self.subTest(old=old):
                path = folder / f"J. M. W. Turner - {old} [{DIDO.lower()}].JPG"
                path.write_bytes(b"saved before")
                self.toasts = []
                actions.art_save(path=RAIL_PATH)
                self.assertEqual(self.fetched, [])
                self.assertEqual(self.toasts, [self.toast(32245), self.toast(32242)])
                self.assertEqual([*folder.iterdir()], [path])  # no second copy
                path.unlink()
        # another id ending the same way, or a PNG of its own: not the work
        for other in (f"x [{DIDO}1].jpg", f"x [{DIDO}].png", f"x [{DIDO}].jpg.txt"):
            (folder / other).write_bytes(b"")
        actions.art_save(path=RAIL_PATH)
        self.assertIn(f"{NAME}.jpg", self.saved(folder))
        # Save to… names its own file: the old one beside it isn't tested
        (folder / f"{NAME}.jpg").rename(folder / f"Dido [{DIDO}].jpg")
        self.browse, self.typed = f"{folder}/", None
        actions.art_save(path=RAIL_PATH, choose="true")
        self.assertIn(f"{NAME}.jpg", self.saved(folder))

    def test_a_second_press(self):
        # another save takes the path while this one downloads: its part is dropped
        path = self.root / "J. M. W. Turner" / f"{NAME}.jpg"

        def meanwhile(url, timeout=30):
            path.write_bytes(b"the first press's")
            return JPEG

        with mock.patch.object(art.http, "get_bytes", meanwhile):
            actions.art_save(path=RAIL_PATH)
        self.assertEqual(path.read_bytes(), b"the first press's")
        self.assertEqual(self.parts(), [])
        self.assertEqual(self.toasts, [self.toast(32245), self.toast(32242)])

    def test_folder_missing(self):
        # a share offline or read-only: the folder isn't made, nothing is fetched
        with mock.patch.object(
            art.xbmcvfs, "mkdirs", lambda path: False
        ), mock.patch.object(actions.log, "exception") as logged:
            actions.art_save(path=RAIL_PATH)
        self.assertEqual((self.fetched, self.saved()), ([], []))
        self.assertEqual(self.toasts, [self.toast(32245), self.toast(32243)])
        self.assertIn(DIDO, logged.call_args[0][0])

    def test_an_existing_folder_is_not_made_again(self):
        # Kodi's mkdirs can walk a share from its root, logging each parent it can't make
        (self.root / "J. M. W. Turner").mkdir()
        with mock.patch.object(art.xbmcvfs, "mkdirs") as mkdirs:
            actions.art_save(path=RAIL_PATH)
        mkdirs.assert_not_called()
        self.assertEqual(self.saved(), [f"J. M. W. Turner/{NAME}.jpg"])

    def test_folder_asked_once(self):
        self.settings["art_save_folder"] = ""
        actions.art_save(path=RAIL_PATH)  # cancelled: Kodi gives back its start, ""
        self.assertEqual((self.saved(), self.fetched), ([], []))
        self.assertEqual(self.toasts, [self.toast(32245)])  # Saving…, then nothing
        self.assertEqual(self.settings["art_save_folder"], "")
        self.browse = f"{self.root}/"
        actions.art_save(path=RAIL_PATH)
        self.assertEqual(self.browsed[-1], (3, self.string(32050), "pictures", ""))
        self.assertEqual(self.settings["art_save_folder"], f"{self.root}/")
        self.assertEqual(self.saved(), [f"J. M. W. Turner/{NAME}.jpg"])
        actions.art_save(path=RAIL_PATH)
        self.assertEqual(len(self.browsed), 2)  # kept: not asked again

    def opened_from(self, picture):
        """The artist page opened from a picture: the file made, and Kodi's current
        slide (picture info sets it) answering the Slideshow labels."""
        picture.parent.mkdir(parents=True, exist_ok=True)
        picture.write_bytes(JPEG)
        labels = {
            "Slideshow.Path": f"{picture.parent}/",
            "Slideshow.Filename": picture.name,
        }
        patcher = mock.patch.object(actions, "infolabel", labels.get)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_beside_the_picture_opened_from(self):
        # one folder of every painter's pictures: the work saves beside the picture
        paintings, scream = self.root / "Paintings", "Edvard Munch - 'The Scream'.jpg"
        self.opened_from(paintings / scream)
        (self.root / "J. M. W. Turner").mkdir()  # the setting's folder isn't read
        actions.art_save(path=RAIL_PATH)
        self.assertEqual(self.saved(paintings), sorted([scream, f"{NAME}.jpg"]))
        self.assertEqual(self.browsed, [])
        self.assertEqual(self.toasts, [self.toast(32245), self.toast(32241)])
        self.toasts = []
        actions.art_save(path=RAIL_PATH)  # its [Q-id] in that folder: already there
        self.assertEqual(self.toasts, [self.toast(32245), self.toast(32242)])

    def test_the_setting_when_beside_cant_be_written(self):
        # the picture's share is read-only (or its sign-in is missing): the artist's
        # folder under the setting, asked once when empty; Saving… before the share
        paintings = self.root / "Paintings"
        self.opened_from(paintings / "Edvard Munch - 'The Scream'.jpg")
        read_only = type(
            "ReadOnly",
            (File,),
            {"write": lambda self, data: "Paintings" not in self.file.name},
        )
        save_folder, seen = art.save_folder, []

        def toasted_first(*args):
            seen.append(len(self.toasts))
            return save_folder(*args)

        with mock.patch.object(art.xbmcvfs, "File", read_only), mock.patch.object(
            art, "save_folder", toasted_first
        ), mock.patch.object(actions.log, "exception") as logged:
            actions.art_save(path=RAIL_PATH)
            self.assertEqual(seen, [1])
            self.assertIn(str(paintings), logged.call_args[0][0])
            self.assertEqual(
                self.saved(),
                [
                    f"J. M. W. Turner/{NAME}.jpg",
                    "Paintings/Edvard Munch - 'The Scream'.jpg",
                ],
            )
            self.assertEqual(self.toasts, [self.toast(32245), self.toast(32241)])
            self.assertEqual(self.parts(), [])
            self.assertEqual(len(self.fetched), 1)  # fetched once, for both folders
            # neither can be written, the setting's browse cancelled: Couldn't save
            (self.root / "J. M. W. Turner" / f"{NAME}.jpg").unlink()
            self.settings["art_save_folder"], self.toasts = "", []
            with mock.patch.object(
                art.xbmcvfs, "File", type("None", (File,), {"write": lambda s, d: 0})
            ):
                actions.art_save(path=RAIL_PATH)
            self.assertEqual(self.toasts, [self.toast(32245), self.toast(32243)])
            self.assertEqual(self.browsed, [(3, self.string(32050), "pictures", "")])

    def test_into_the_artist_folder_beside(self):
        # a folder per painter: the work's painter's folder beside it, made if missing,
        # or one already named for him another way (his surname, surname first)
        scream = "Edvard Munch - 'The Scream' (1893).jpg"
        for library, own in (
            ("made", ""),
            ("surname", "Turner"),
            ("first", "Turner, J. M. W."),
        ):
            with self.subTest(library=library):
                paintings = self.root / library
                if own:
                    (paintings / own).mkdir(parents=True)
                self.opened_from(paintings / "Munch" / scream)
                actions.art_save(path=RAIL_PATH)
                turner = own or "J. M. W. Turner"
                self.assertEqual(
                    self.saved(paintings),
                    sorted([f"Munch/{scream}", f"{turner}/{NAME}.jpg"]),
                )

    def test_artist_folder_by_the_kept_match(self):
        # the file names him by surname; its kept match names the folder's painter
        picture = self.root / "Paintings" / "Edvard Munch" / "Munch - 'Scream'.jpg"
        self.opened_from(picture)
        self.assertEqual(
            art.save_folder(str(picture), "J. M. W. Turner"), f"{picture.parent}/"
        )
        kept = {"title": "The Scream", "artist": "Edvard Munch", "artist_qid": "Q41406"}
        mtime = int(os.stat(picture).st_mtime)
        base.ApiCacheHandler().put(
            f"wikidata:file:{picture}", {"mtime": mtime, "fields": kept}, 100
        )
        self.assertEqual(
            art.save_folder(str(picture), "J. M. W. Turner"),
            f"{self.root}/Paintings/J. M. W. Turner/",
        )

    def test_folder_names(self):
        for name, artist, expected in (
            ("Edvard Munch", "Edvard Munch", True),
            ("Munch", "Edvard Munch", True),
            ("Van Gogh", "Vincent van Gogh", True),
            ("Munch, Edvard", "Edvard Munch", True),
            ("Hokusai", "Katsushika Hokusai", True),
            ("Renée Sintenis", "Renee Sintenis", True),  # accents fold
            # initials with or without their points
            ("JMW Turner", "J. M. W. Turner", True),
            ("J.M.W. Turner", "J. M. W. Turner", True),
            ("Turner, JMW", "J. M. W. Turner", True),
            ("JAM Whistler", "J. A. M. Whistler", True),
            ("W. Turner", "J. M. W. Turner", True),
            ("LEE", "Laurie Lee", True),
            ("JW Turner", "J. M. W. Turner", False),
            ("E. L. Kirchner", "Albert Emil Kirchner", False),
            ("Jo Davidson", "J. O. Davidson", False),
            ("JMW Turner", "William Turner", False),
            ("Paintings", "Edvard Munch", False),
            ("Bruegel", "Pieter Bruegel the Elder", True),
            ("Holbein", "Hans Holbein the Younger", True),
            ("Edvard", "Edvard Munch", False),  # a first name alone
            ("Art", "Edvard Munch", False),
            ("Munch", "", False),
            ("", "Edvard Munch", False),
        ):
            with self.subTest(name=name, artist=artist):
                self.assertEqual(art._named(name, artist), expected)

    def test_save_to(self):
        elsewhere = Path(tempfile.mkdtemp())
        self.browse, self.typed = f"{elsewhere}/", "Dido: Carthage?"
        actions.art_save(path=RAIL_PATH, choose="true")
        self.assertEqual(
            self.browsed, [(3, self.string(32852), "pictures", f"{self.root}/")]
        )
        self.assertEqual(self.saved(elsewhere), ["Dido Carthage.jpg"])  # no subfolder
        self.assertEqual(self.settings["art_save_folder"], f"{self.root}/")
        self.typed = None  # the name as offered
        actions.art_save(path=RAIL_PATH, choose="true")
        self.assertEqual(self.saved(elsewhere), ["Dido Carthage.jpg", f"{NAME}.jpg"])
        self.typed, self.fetched = "", []  # a name cleared: nothing
        actions.art_save(path=RAIL_PATH, choose="true")
        self.assertEqual(self.fetched, [])
        self.assertEqual(len(self.saved(elsewhere)), 2)

    def test_save_to_opens_beside_the_picture(self):
        # the browser starts in the picture's folder, not at the sources and drives
        paintings = self.root / "Paintings"
        self.opened_from(paintings / "Munch" / "Edvard Munch - 'The Scream'.jpg")
        self.browse = f"{paintings}/"
        actions.art_save(path=RAIL_PATH, choose="true")
        self.assertEqual(
            self.browsed, [(3, self.string(32852), "pictures", f"{paintings}/Munch/")]
        )
        self.assertIn(f"{NAME}.jpg", self.saved(paintings))  # where it was browsed to

    @unittest.skipUnless(importlib.util.find_spec("PIL"), "needs Pillow")
    def test_png_converted(self):
        from PIL import Image

        png = io.BytesIO()
        Image.new("RGBA", (4, 3), (200, 10, 10, 128)).save(png, "PNG")
        self.body = png.getvalue()
        actions.art_save(path=RAIL_PATH)
        path = self.root / "J. M. W. Turner" / f"{NAME}.jpg"
        self.assertTrue(path.read_bytes().startswith(b"\xff\xd8\xff"))
        with Image.open(path) as picture:
            self.assertEqual(picture.size, (4, 3))

    def test_failure(self):
        self.body = HttpError(503)
        with mock.patch.object(actions.log, "exception") as logged:
            actions.art_save(path=RAIL_PATH)
        self.assertEqual(self.saved(), [])
        self.assertEqual(self.toasts, [self.toast(32245), self.toast(32243)])
        self.assertIn(DIDO, logged.call_args[0][0])
        # a work the kept rail doesn't hold: no title to show, nothing fetched
        self.toasts, self.fetched, self.body = [], [], JPEG
        with mock.patch.object(actions.log, "exception"):
            actions.art_save(path=f"{RAIL_PATH[:-len(DIDO)]}Q1")
        self.assertEqual((self.toasts, self.fetched), ([(self.string(32243), "")], []))

    @unittest.skipUnless(importlib.util.find_spec("PIL"), "needs Pillow")
    def test_a_bad_picture_isnt_the_folders_fault(self):
        # Commons answers with no picture, or a cut one: Couldn't save, at once, with
        # no second fetch and no folder browser (Pillow's errors are OSErrors)
        self.opened_from(self.root / "Paintings" / "Edvard Munch - 'The Scream'.jpg")
        self.settings["art_save_folder"] = ""
        for body in (b"<html>busy</html>", b"\x89PNG\r\n\x1a\n cut"):
            with self.subTest(body=body[:6]):
                self.body, self.fetched, self.toasts = body, [], []
                with mock.patch.object(actions.log, "exception"):
                    actions.art_save(path=RAIL_PATH)
                self.assertEqual(self.toasts, [self.toast(32245), self.toast(32243)])
                self.assertEqual((len(self.fetched), self.browsed), (1, []))
                self.assertEqual(self.parts(), [])

    def test_torn_file_removed(self):
        broken = type("Broken", (File,), {"write": lambda self, data: False})
        with mock.patch.object(art.xbmcvfs, "File", broken), mock.patch.object(
            actions.log, "exception"
        ):
            actions.art_save(path=RAIL_PATH)
        self.assertEqual((self.saved(), self.parts()), ([], []))
        self.assertEqual(self.toasts, [self.toast(32245), self.toast(32243)])


class ContextItemsTest(unittest.TestCase):
    def test_works_only(self):
        addon = ET.parse(base.HELPER / "addon.xml").getroot()
        items = {
            item.get("args"): item
            for item in addon.iter("item")
            if item.get("args").startswith("action=art_save")
        }
        self.assertEqual(set(items), {"action=art_save", "action=art_save,choose=true"})
        for item in items.values():
            visible = item.findtext("visible")
            for test in (
                "!String.IsEmpty(ListItem.Property(creator))",
                "String.StartsWith(ListItem.FileNameAndPath,"
                "plugin://script.copacetic.helper/art_rail/)",
                "Addon.SettingBool(script.copacetic.helper,wikidata)",
            ):
                self.assertIn(test, visible)
            # a work with no English label, so none, saves as Untitled
            self.assertNotIn("ListItem.Label", visible)
        self.assertEqual(
            [items[a].findtext("label") for a in sorted(items)], ["32851", "32852"]
        )


class Response(io.BytesIO):
    """urlopen's answer: length counts down what its Content-Length has left."""

    status = 200

    def __init__(self, body, length=None):
        super().__init__(body)
        self.length = length

    def read(self, amount=-1):
        data = super().read(amount)
        if self.length is not None:
            self.length -= len(data)
        return data


class GetBytesTest(unittest.TestCase):
    def setUp(self):
        self.requests, self.answers = [], []

        def urlopen(request, timeout):
            self.requests.append(request)
            return self.answers.pop(0)

        patcher = mock.patch.object(urllib.request, "urlopen", urlopen)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_user_agent_and_limit(self):
        self.answers = [Response(JPEG, len(JPEG)), Response(JPEG)]
        self.assertEqual(http.get_bytes("https://example.org/x.jpg?width=3840"), JPEG)
        self.assertRegex(
            self.requests[0].get_header("User-agent"), r"^script\.copacetic\.helper/"
        )
        with mock.patch.object(http, "MAX_FILE", len(JPEG) - 1):
            with self.assertRaises(HttpError):  # no Content-Length: counted
                http.get_bytes("https://example.org/x.jpg")

    def test_short_of_content_length(self):
        # the connection closed early, or a longer body than the limit: a failure
        self.answers = [Response(JPEG, len(JPEG) + 10), Response(b"[]", 400)]
        with self.assertRaises(HttpError):
            http.get_bytes("https://example.org/x.jpg")
        with mock.patch.object(http.log, "debug") as debug:
            with self.assertRaises(HttpError):
                http.get_json("https://example.org/x")
        # JSON calls keep their own prefix, which a test counts per source
        self.assertTrue(debug.call_args[0][0].startswith("get_json → "))


if __name__ == "__main__":
    unittest.main(verbosity=1)
