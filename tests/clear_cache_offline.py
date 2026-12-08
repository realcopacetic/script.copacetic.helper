"""
Offline checks for Clear add-on cache (shared/utilities.py clear_cache), with Kodi's
xbmcvfs folder rules stubbed (exists and rmdir see a folder only with a trailing
separator): the blur, crop, text and temp folders emptied and kept, the Commons
pictures kept, and the image folders older helpers kept in addon_data deleted.
Run from the helper root: python tests/clear_cache_offline.py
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

    def test_images_deleted_commons_and_folders_kept(self):
        folders = utilities.BLURS, utilities.CROPS, utilities.TEXTS, utilities.TEMPS
        for folder in folders:
            self.picture(folder)
        kept = self.picture(commons.FOLDER)
        old = [self.picture(Path(STAGE, name)) for name in ("blur", "commons")]
        # The lookup database made first, so the freed size counts only the pictures.
        ArtworkCacheHandler(), ApiCacheHandler(), TruncateCacheHandler().vacuum()
        notified = []
        dialog = Mock(notification=lambda heading, text: notified.append(text))
        with patch.object(utilities, "Dialog", lambda: dialog):
            utilities.clear_cache()
        for folder in folders:
            self.assertTrue(Path(folder).is_dir())
            self.assertEqual(list(Path(folder).iterdir()), [])
        self.assertTrue(kept.exists())
        self.assertFalse(any(file.parent.exists() for file in old))
        self.assertNotIn("0.0 bytes", notified[0])


if __name__ == "__main__":
    unittest.main()
