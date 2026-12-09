"""
Offline checks for the helper's image files, with Kodi's xbmcvfs folder rules stubbed
(exists and rmdir see a folder only with a trailing separator). Clear add-on cache
(shared/utilities.py clear_cache): the blur, crop, text and temp folders emptied and
kept, the Commons pictures kept, the image folders older helpers kept in addon_data
deleted, then the service told to serve its lists again; a file that goes or can't go
meanwhile is skipped and the rest still go, nor does one that goes as its size is
counted stop the clear. Kodi's cache box (art/policy.py cache_box,
Picture.cpp CacheTexture): 1280x720, 1920x1080 for 16:9; a logo crop kept within it
(art/processor.py crop).
Run from the helper root: python tests/image_files_offline.py
"""

import sys
import tempfile
import unittest
from pathlib import Path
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
from resources.lib.shared import utilities  # noqa: E402
from resources.lib.shared.sqlite import (  # noqa: E402
    ApiCacheHandler,
    ArtworkCacheHandler,
    TruncateCacheHandler,
)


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

    def test_images_deleted_commons_and_folders_kept(self):
        folders = utilities.BLURS, utilities.CROPS, utilities.TEXTS, utilities.TEMPS
        for folder in folders:
            self.picture(folder)
        kept = self.picture(commons.FOLDER)
        old = [self.picture(Path(STAGE, name)) for name in ("blur", "commons")]
        toast, json_call = self.clear()
        for folder in folders:
            self.assertTrue(Path(folder).is_dir())
            self.assertEqual(list(Path(folder).iterdir()), [])
        self.assertTrue(kept.exists())
        self.assertFalse(any(file.parent.exists() for file in old))
        self.assertNotIn("0.0 bytes", toast)
        json_call.assert_called_once_with(
            "JSONRPC.NotifyAll",
            params={"sender": utilities.ADDON_ID, "message": "cache_cleared"},
            parent="clear_cache",
        )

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
