"""
Offline checks for the helper's image files, with Kodi's xbmcvfs folder rules stubbed
(exists and rmdir see a folder only with a trailing separator). Clear add-on cache
(shared/utilities.py clear_cache): the blur, crop, text, Commons and temp folders
emptied and kept, with the Commons refusals, the image folders older helpers kept in
addon_data deleted, then the service told to serve its lists again; a file that goes
or can't go meanwhile is skipped and the rest still go, nor does one that goes as its
size is counted stop the clear. Each Clear raises the kept count of Clears
(cache_version) once the images are gone, before the rows go, and publishes it on
Home; a blur, crop or text mask made after one has a new path and key, none changes
before any; a row named at a lower count is dropped, its file left to its serve,
never evicting a newer one; an empty or garbled count reads 0. A count or lookup
database an older helper kept in addon_data (move_lookups): the first start empties
the images, counts one higher and deletes the old files; a profile sharing images
already moved deletes only its own. A damaged lookup database (shared/sqlite.py) is
deleted and made again, by a Clear too. Kodi's cache box
(art/policy.py cache_box, Picture.cpp CacheTexture): 1280x720, 1920x1080 for 16:9; a
logo crop kept within it (art/processor.py crop).
Run from the helper root: python tests/image_files_offline.py
"""

import sqlite3
import sys
import tempfile
import unittest
from contextlib import suppress
from pathlib import Path
from threading import Barrier, Event, Thread
from unittest.mock import Mock, patch

from build_offline import HELPER, install_stubs

STAGE = Path(tempfile.mkdtemp())
install_stubs(HELPER, STAGE, STAGE, verbose=False)
sys.modules["xbmcvfs"].mkdirs = (
    lambda path: Path(path).mkdir(parents=True, exist_ok=True) or True
)
sys.path.insert(0, str(HELPER))

from resources.lib.apis import commons  # noqa: E402
from resources.lib.art import policy  # noqa: E402
from resources.lib.shared import sqlite, utilities  # noqa: E402
from resources.lib.shared.sqlite import (  # noqa: E402
    ApiCacheHandler,
    ArtworkCacheHandler,
    TruncateCacheHandler,
    damaged,
)


class DamagedDatabase(unittest.TestCase):
    """shared/sqlite.py: a damaged lookup database is deleted and made again."""

    def setUp(self):
        self.path = Path(tempfile.mkdtemp(), "_lookup.db")

    def garble(self, start: int = 0) -> None:
        """Overwrite the file from a byte on, as a bad power cut can."""
        data = self.path.read_bytes() if self.path.exists() else bytes(8192)
        self.path.write_bytes(data[:start] + b"\xa5" * (len(data) - start))

    def test_a_garbage_file_is_replaced_as_it_opens(self):
        self.garble()
        Path(f"{self.path}-wal").write_bytes(b"old")
        api = ApiCacheHandler(str(self.path))
        api.put("tmdb:1", {"a": 1}, 300)
        self.assertEqual(api.get("tmdb:1"), ({"a": 1}, True))
        # Every table, as a handler made earlier checks its own no more.
        self.assertIsNone(ArtworkCacheHandler(str(self.path)).get_entry("none"))

    def test_a_file_damaged_later_costs_one_call_in_each_thread(self):
        api = ApiCacheHandler(str(self.path))
        for n in range(200):
            api.put(f"tmdb:{n}", "x" * 200, 300)
        api.vacuum()
        other = []

        def read() -> None:
            """Another thread's connection, open since before the damage."""
            api.get("tmdb:1")
            opened.set()
            replaced.wait(5)
            # Not the key read above, whose page it keeps.
            with self.assertRaises(sqlite3.DatabaseError):
                api.get("tmdb:99")
            other.append(api.get("tmdb:new"))

        opened, replaced = Event(), Event()
        thread = Thread(target=read, daemon=True)
        thread.start()
        opened.wait(5)
        self.garble(4096)
        api._conn.execute("PRAGMA shrink_memory")  # the pages it keeps
        with self.assertRaises(sqlite3.DatabaseError):
            api.get("tmdb:1")
        api.put("tmdb:new", 1, 300)
        replaced.set()
        thread.join(5)
        # It finds the new file, and doesn't delete it for the old one's damage.
        self.assertEqual(other, [(1, True)])
        self.assertEqual(api.get("tmdb:new"), (1, True))

    def test_threads_opening_a_damaged_file_together_all_recover(self):
        for n in range(40):
            self.path = Path(tempfile.mkdtemp(), "_lookup.db")
            self.garble()
            start, stuck = Barrier(4), []

            def use(key: str) -> None:
                """A thread's first call may meet the damage; its next works."""
                start.wait(5)
                try:
                    with suppress(sqlite3.DatabaseError):
                        ApiCacheHandler(str(self.path))
                    api = ApiCacheHandler(str(self.path))
                    api.put(key, 1, 300)
                    assert api.get(key) == (1, True)
                except Exception as e:
                    stuck.append(e)

            threads = [Thread(target=use, args=(f"tmdb:{i}",)) for i in range(4)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(20)
            self.assertEqual(stuck, [], f"round {n}")

    def test_damage_met_partway_through_the_rows_is_replaced_too(self):
        api = ApiCacheHandler(str(self.path))
        for n in range(200):
            api.put(f"tmdb:{n:03}", "x" * 200, 300)
        api.vacuum()
        data = self.path.read_bytes()
        # The page with the last keys, so the first rows still read.
        leaf = data.rfind(b"tmdb:199") // 4096 * 4096
        self.path.write_bytes(data[:leaf] + b"\xa5" * 4096 + data[leaf + 4096 :])
        api._conn.execute("PRAGMA shrink_memory")  # the pages it keeps
        self.assertTrue(api._conn.execute("SELECT * FROM api_cache").fetchone())
        with self.assertRaises(sqlite3.DatabaseError):
            api.starting("tmdb:")
        self.assertEqual(api.starting("tmdb:"), [])

    def test_a_locked_file_is_left(self):
        ApiCacheHandler(str(self.path))
        self.assertFalse(damaged(sqlite3.OperationalError("database is locked")))

    def test_a_file_that_cant_be_deleted_is_left(self):
        self.garble()
        with patch.object(sqlite.os, "unlink", side_effect=PermissionError):
            with self.assertRaises(sqlite3.DatabaseError):
                ApiCacheHandler(str(self.path))
        self.assertTrue(self.path.exists())


class ClearCache(unittest.TestCase):
    def picture(self, folder, name="x.jpg"):
        """A picture of 1,000 bytes in a folder."""
        Path(folder).mkdir(parents=True, exist_ok=True)
        (file := Path(folder, name)).write_bytes(bytes(1000))
        return file

    def clear(self):
        """Clear add-on cache; the toast's text and the calls to Kodi's JSON-RPC."""
        # The lookup database made first, so the freed size counts only the pictures.
        ArtworkCacheHandler(), ApiCacheHandler(), TruncateCacheHandler().vacuum()
        notified = []
        dialog = Mock(notification=lambda heading, text: notified.append(text))
        with (
            patch.object(utilities, "Dialog", lambda: dialog),
            patch.object(utilities, "json_call") as json_call,
        ):
            utilities.clear_cache()
        return notified[0], json_call

    def test_images_and_commons_pictures_deleted_folders_kept(self):
        folders = (
            utilities.BLURS,
            utilities.CROPS,
            utilities.TEXTS,
            commons.FOLDER,
            utilities.TEMPS,
        )
        for folder in folders:
            self.picture(folder)
        old = [self.picture(Path(STAGE, name)) for name in ("blur", "commons")]
        ApiCacheHandler().put("commons:refused", None, 300)
        toast, json_call = self.clear()
        for folder in folders:
            self.assertTrue(Path(folder).is_dir())
            self.assertEqual(list(Path(folder).iterdir()), [])
        self.assertIsNone(ApiCacheHandler().get("commons:refused"))
        self.assertFalse(any(file.parent.exists() for file in old))
        self.assertNotIn("0.0 bytes", toast)
        json_call.assert_called_once_with(
            "JSONRPC.NotifyAll",
            params={"sender": utilities.ADDON_ID, "message": "cache_cleared"},
            parent="clear_cache",
        )

    def damage(self) -> None:
        """Rows in the lookup database, then all but its first page lost."""
        api = ApiCacheHandler()
        for n in range(200):
            api.put(f"tmdb:{n}", "x" * 200, 300)
        api.vacuum()
        data = Path(utilities.LOOKUPS).read_bytes()
        Path(utilities.LOOKUPS).write_bytes(data[:4096] + bytes(len(data) - 4096))
        api._conn.execute("PRAGMA shrink_memory")  # the pages it keeps

    def test_a_damaged_database_is_cleared_too(self):
        self.damage()
        dialog = Mock()
        with (
            patch.object(utilities, "Dialog", dialog),
            patch.object(utilities, "json_call"),
        ):
            utilities.clear_cache()
        dialog.return_value.notification.assert_called_once()
        self.assertIsNone(ApiCacheHandler().get("tmdb:1"))
        ApiCacheHandler().put("tmdb:1", 1, 300)
        self.assertEqual(ApiCacheHandler().get("tmdb:1"), (1, True))

    def test_a_damaged_database_that_cant_be_deleted_fails_the_clear(self):
        self.damage()
        unlink = sqlite.os.unlink

        def held(path, *args, **kwargs):
            """Another process has the database open, as on Windows."""
            if str(path) == str(utilities.LOOKUPS):
                raise PermissionError
            unlink(path, *args, **kwargs)

        dialog = Mock()
        with (
            patch.object(utilities, "Dialog", dialog),
            patch.object(sqlite.os, "unlink", held),
            self.assertRaises(sqlite3.DatabaseError),
        ):
            utilities.clear_cache()
        dialog.return_value.notification.assert_not_called()
        # Let go since: the next Clear works.
        with (
            patch.object(utilities, "Dialog", dialog),
            patch.object(utilities, "json_call"),
        ):
            utilities.clear_cache()
        dialog.return_value.notification.assert_called_once()

    def test_a_file_that_goes_or_stays_meanwhile_stops_nothing(self):
        evicted, held, *rest = (
            self.picture(utilities.BLURS, f"{name}.jpg") for name in "abcd"
        )
        rest.append(self.picture(utilities.TEXTS))
        unlink = utilities.os.unlink

        def contested(path):
            if path == str(evicted):
                unlink(path)  # the service evicts it after the folder is read
            if path == str(held):
                raise PermissionError(13, "in use", path)  # Kodi has it open
            unlink(path)

        with patch.object(utilities.os, "unlink", contested):
            _, json_call = self.clear()
        self.assertEqual(list(Path(utilities.BLURS).iterdir()), [held])
        self.assertFalse(any(file.exists() for file in rest))
        json_call.assert_called_once()  # the service still serves its lists again
        held.unlink()

    def test_a_file_that_goes_as_its_size_is_counted_stops_nothing(self):
        temp = self.picture(utilities.TEMPS, "copy.jpg")
        kept = self.picture(utilities.BLURS)
        walk = utilities.os.walk

        def evicted(path):
            for listed in walk(path):
                temp.unlink(missing_ok=True)  # a serve deletes its listed temp copy
                yield listed

        with patch.object(utilities.os, "walk", evicted):
            self.assertEqual(utilities.get_total_size(utilities.TEMPS), 0)
            _, json_call = self.clear()
        self.assertFalse(kept.exists())
        json_call.assert_called_once()

    def test_each_clear_raises_the_cache_version_after_the_delete_before_the_rows(self):
        self.addCleanup(utilities.CACHE_VERSION_FILE.unlink, missing_ok=True)
        self.addCleanup(utilities.window_property, "cache_version")
        utilities.CACHE_VERSION_FILE.unlink(missing_ok=True)
        self.assertEqual(utilities.cache_version(), 0)
        seen, rows = [], []
        empty, clear_all = utilities._empty, ArtworkCacheHandler.clear_all
        with (
            patch.object(
                utilities,
                "_empty",
                lambda folder: seen.append(utilities.cache_version()) or empty(folder),
            ),
            patch.object(
                ArtworkCacheHandler,
                "clear_all",
                lambda handler: rows.append(utilities.cache_version())
                or clear_all(handler),
            ),
        ):
            self.clear()
        # A new-count image made during the delete would go with the old ones.
        self.assertEqual(seen, [0] * 5)
        # An old-count row written once the rows have gone is dropped (write_lookup).
        self.assertEqual(rows, [1])
        home = sys.modules["xbmcgui"].Window()
        self.assertEqual(home.getProperty("cache_version"), "1")
        self.clear()
        self.assertEqual(utilities.CACHE_VERSION_FILE.read_text(), "2")
        self.assertEqual(home.getProperty("cache_version"), "2")


class MoveLookups(unittest.TestCase):
    """Lookups an older helper kept in add-on data: the first start clears them."""

    def setUp(self):
        self.addCleanup(utilities.CACHE_VERSION_FILE.unlink, missing_ok=True)
        utilities.CACHE_VERSION_FILE.unlink(missing_ok=True)
        Path(utilities.ADDONDATA).mkdir(parents=True, exist_ok=True)
        self.blur = Path(utilities.BLURS, "x.jpg")
        self.blur.parent.mkdir(parents=True, exist_ok=True)
        self.blur.write_bytes(bytes(10))
        self.addCleanup(self.blur.unlink, missing_ok=True)

    def old_files(self, count="4"):
        """This profile's old count and database files."""
        old_count, *old_db = utilities.OLD_LOOKUPS
        old_count.write_text(count)
        for path in old_db:
            path.write_bytes(b"x")

    def test_old_files_cleared_counted_higher_and_deleted(self):
        self.old_files()
        utilities.move_lookups()
        self.assertFalse(self.blur.exists())
        self.assertTrue(Path(utilities.BLURS).is_dir())
        self.assertEqual(utilities.cache_version(), 5)
        self.assertFalse(any(path.exists() for path in utilities.OLD_LOOKUPS))

    def test_never_cleared_profile_counts_1(self):
        self.old_files(count="")
        utilities.OLD_LOOKUPS[0].unlink()
        utilities.move_lookups()
        self.assertEqual(utilities.cache_version(), 1)
        self.assertFalse(any(path.exists() for path in utilities.OLD_LOOKUPS))

    def test_a_profile_sharing_moved_images_deletes_only_its_own(self):
        utilities.CACHE_VERSION_FILE.write_text("2")
        self.old_files(count="9")
        utilities.move_lookups()
        self.assertTrue(self.blur.exists())
        self.assertEqual(utilities.cache_version(), 2)
        self.assertFalse(any(path.exists() for path in utilities.OLD_LOOKUPS))

    def test_nothing_old_changes_nothing(self):
        utilities.move_lookups()
        self.assertTrue(self.blur.exists())
        self.assertFalse(utilities.CACHE_VERSION_FILE.exists())


class CacheVersionNames(unittest.TestCase):
    """An image made after a Clear has a new path and key; none changes before one."""

    def setUp(self):
        self.addCleanup(utilities.CACHE_VERSION_FILE.unlink, missing_ok=True)
        utilities.CACHE_VERSION_FILE.unlink(missing_ok=True)

    def at(self, version):
        """Blur, crop and measure contexts, and a text mask's path, at a version."""
        from resources.lib.art.cache import ArtworkCacheManager, CacheContext
        from resources.lib.art.text import TextRenderer

        if version:
            utilities.CACHE_VERSION_FILE.write_text(str(version))
        base = CacheContext(
            "image://a.jpg/",
            "image://a.jpg/",
            ".jpg",
            "ab12.jpg",
            Path(),
            "f00d",
            "",
            "",
        )
        variant = ArtworkCacheManager(None).with_process_variant
        renderer = TextRenderer.__new__(TextRenderer)
        return (
            variant(base, process="blur", expected={"blur_radius": 50}, folder="b"),
            variant(base, process="crop", folder="c", suffix=".png"),
            variant(base, process="darken", expected={"version": 1}),
            renderer._cache_path("plot", "font.ttf", 30),
        )

    def test_names_unchanged_before_any_clear(self):
        blur, crop, darken, text = self.at(0)
        self.assertEqual(blur.cache_key, "f00d|blur|blur_radius=50")
        self.assertEqual(crop.dest_thumb, "ab12.png")
        self.assertEqual(crop.cache_key, "f00d|crop")
        self.assertEqual(darken.cache_key, "f00d|darken|version=1")
        self.assertEqual(text, self.at(0)[3])

    def test_files_made_after_a_clear_get_new_paths_and_keys(self):
        before, after, again = self.at(0), self.at(1), self.at(2)
        for made in range(2):  # blur and crop write files
            paths = {ctx.dest_thumb for ctx in (before[made], after[made], again[made])}
            keys = {ctx.cache_key for ctx in (before[made], after[made], again[made])}
            self.assertEqual((len(paths), len(keys)), (3, 3))
        self.assertTrue(after[1].dest_thumb.startswith("f00d__"))
        self.assertEqual(len({before[3], after[3], again[3]}), 3)
        # A measurement writes no file: its row is kept across the count.
        self.assertEqual(before[2].cache_key, after[2].cache_key)

    def test_an_empty_or_garbled_count_reads_0(self):
        for text in ("", "1\x00\x00", "x"):  # a power cut's leftovers
            utilities.CACHE_VERSION_FILE.write_text(text)
            self.assertEqual(utilities.cache_version(), 0)

    def test_a_row_named_before_a_clear_never_evicts_a_newer_one(self):
        from resources.lib.art.cache import ArtworkCacheManager

        manager = ArtworkCacheManager(ArtworkCacheHandler())
        made = {}

        def write(ctx, name):
            path = Path(utilities.BLURS, ctx.dest_thumb)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(name.encode())
            meta = {
                "cache_key": ctx.cache_key,
                "source_url": "image://a.jpg/",
                "process": "blur",
                "blur_radius": 50,
                "processed_path": str(path),
            }
            manager.write_lookup(meta, ctx.version)
            made[name] = ctx.cache_key, path

        old = self.at(0)[0]  # a serve's blur named before the Clear
        write(self.at(0)[0], "before")  # one stored while the count is still 0
        self.assertIsNotNone(manager.sqlite.get_entry(made["before"][0]))
        new = self.at(1)[0]
        write(new, "new")  # the refill's, which evicts the count-0 row and file
        self.assertFalse(made["before"][1].exists())
        write(old, "straddler")  # lands after it: its row dropped
        self.assertIsNone(manager.sqlite.get_entry(old.cache_key))
        # Its file stays, as its serve reads it next (darken, band); nothing serves it.
        self.assertEqual(made["straddler"][1].read_bytes(), b"straddler")
        self.assertEqual(
            manager.sqlite.get_entry(new.cache_key)["cache_key"], new.cache_key
        )
        self.assertEqual(made["new"][1].read_bytes(), b"new")


class CacheBox(unittest.TestCase):
    def test_box(self):
        for size, box in (
            ((1920, 1080), (1920, 1080)),
            ((3840, 2160), (1920, 1080)),
            ((1918, 1080), (1920, 1080)),  # within 1 % of 16:9
            ((1600, 620), (1280, 720)),
            ((960, 1280), (1280, 720)),
            ((1000, 1000), (1280, 720)),
        ):
            self.assertEqual(policy.cache_box(*size), box, size)

    def test_logo_crop_kept_within_it(self):
        from PIL import Image

        from resources.lib.art.processor import ImageProcessor

        crop = ImageProcessor(policy.ColorConfig()).crop
        logo = Image.new("RGBA", (2000, 800))
        logo.paste((255, 255, 255, 255), (100, 100, 1900, 700))
        self.assertEqual(crop(logo)["image"].size, (1280, 427))  # cut to 1395x465
        small = Image.new("RGBA", (800, 310), (255, 255, 255, 255))
        self.assertEqual(crop(small)["image"].size, (800, 310))


if __name__ == "__main__":
    unittest.main()
