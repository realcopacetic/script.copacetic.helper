"""
Offline checks for the skip pictures (resources/lib/service/seek_pictures.py) against
the file tools/seek_pictures.py packs: one picture for each 10 s, named as the skin
asks for it; Emby's numbering; the last video's folder dropped; no file, a file that
isn't one, or a stream gives none.
Run from the helper root: python tests/seek_pictures_offline.py
"""

import struct
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from build_offline import HELPER, install_stubs

STAGE = Path(tempfile.mkdtemp())
install_stubs(HELPER, STAGE, STAGE, verbose=False)


class File:
    """xbmcvfs.File over a local path."""

    def __init__(self, path: str) -> None:
        self.readBytes = Path(path).read_bytes

    def __enter__(self) -> "File":
        return self

    def __exit__(self, *_: object) -> None:
        pass


vars(sys.modules["xbmcvfs"]).update(
    File=File,
    exists=lambda path: Path(path).exists(),
    Stat=lambda path: SimpleNamespace(st_mtime=lambda: 1),
    translatePath=lambda path: path.replace("special://temp", str(STAGE)),
)
sys.path[:0] = [str(HELPER), str(HELPER / "tools")]

import seek_pictures as tool  # noqa: E402

from resources.lib.service.seek_pictures import unpack  # noqa: E402


class SeekPictures(unittest.TestCase):
    """Each test's film is its own file, so its own folder."""

    def film(self, name: str, data: bytes | None, suffix: str = tool.SUFFIX) -> str:
        """A film's path, with its pictures' file beside it."""
        if data is not None:
            (STAGE / f"{name}{suffix}").write_bytes(data)
        return str(STAGE / f"{name}.mkv")

    def shown(self, path: str) -> dict[str, bytes]:
        """The unpacked files by name."""
        folder = unpack(path, lambda: False).replace("special://temp", str(STAGE))
        return {f.name: f.read_bytes() for f in Path(folder).iterdir()}

    def test_one_picture_for_each_ten_seconds(self):
        pictures = [b"%d" % n for n in range(400)]
        shown = self.shown(self.film("long", tool.pack(pictures)))
        self.assertEqual(len(shown), 400)
        self.assertEqual(shown["00000.jpg"], b"0")
        self.assertEqual(shown["00005.jpg"], b"5")
        self.assertEqual(shown["01063.jpg"], b"399")

    def test_emby_numbering(self):
        head = tool.MAGIC + struct.pack("<3I", 0, 2, 10_000)
        index = struct.pack("<6I", 0, 88, 1, 89, 0xFFFFFFFF, 90)
        film = self.film("emby", head.ljust(64, b"\0") + index + b"ab", "-320-10.bif")
        self.assertEqual(self.shown(film), {"00000.jpg": b"a", "00001.jpg": b"b"})

    def test_the_last_videos_go(self):
        first = unpack(self.film("one", tool.pack([b"1"])), lambda: False)
        second = unpack(self.film("two", tool.pack([b"2"])), lambda: False)
        kept = [
            f"special://temp/seek_pictures/{f.name}/"
            for f in (STAGE / "seek_pictures").iterdir()
        ]
        self.assertNotEqual(first, second)
        self.assertEqual(kept, [second])

    def test_none(self):
        for path in (
            self.film("bare", None),
            self.film("other", b"not pictures"),
            self.film("empty", tool.pack([])),
            "plugin://plugin.video.x/film.mkv",
        ):
            self.assertEqual(unpack(path, lambda: False), "")


if __name__ == "__main__":
    unittest.main()
