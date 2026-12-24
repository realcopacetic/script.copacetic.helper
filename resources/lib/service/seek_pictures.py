# author: realcopacetic

"""
Pictures of where a skip will land: the .bif file beside a video (Roku's layout, as
tools/seek_pictures.py makes) unpacked for the skin to draw. Used by service/player.py.
"""

import os
import shutil
import struct
from collections.abc import Callable
from pathlib import Path
from zlib import crc32

import xbmcvfs

from resources.lib.shared.paths import walkable

MAGIC = b"\x89BIF\r\n\x1a\n"
# The second is Emby's own name for its pictures.
SUFFIXES = "-480-10.bif", "-320-10.bif"
# Kodi draws from its temp folder with no copy in its texture cache.
FOLDER = "special://temp/seek_pictures/"
SLOT = 10_000


def _split(data: bytes) -> list[tuple[int, bytes]]:
    """
    A BIF file's pictures.

    :param data: The file.
    :return: (milliseconds, JPEG) in order; empty for any other file.
    """
    if not data.startswith(MAGIC):
        return []
    total, step = struct.unpack_from("<2I", data, 12)
    index = list(struct.iter_unpack("<2I", data[64 : 72 + 8 * total]))
    return [
        (number * (step or 1000), data[start:end])
        for (number, start), (_, end) in zip(index, index[1:])
    ]


def _name(slot: int) -> str:
    """A 10 s slot's file: hours, minutes and the tens of its seconds."""
    minutes, tens = divmod(slot, 6)
    return "{:02}{:02}{}.jpg".format(*divmod(minutes, 60), tens)


def unpack(path: str, aborted: Callable[[], bool]) -> str:
    """
    Unpack a video's pictures, one for each 10 s (the last by its middle), dropping
    the last video's.

    :param path: The playing file.
    :param aborted: Whether Kodi is exiting.
    :return: The folder, ending in its separator; empty with no pictures.
    """
    if not walkable(path):
        return ""
    stem = os.path.splitext(path)[0]
    source = next((s for x in SUFFIXES if xbmcvfs.exists(s := stem + x)), None)
    if not source:
        return ""
    stamp = f"{source}|{xbmcvfs.Stat(source).st_mtime()}"
    name = f"{crc32(stamp.encode()):08x}"
    root = Path(xbmcvfs.translatePath(FOLDER))
    if not (root / name).exists():
        with xbmcvfs.File(source) as file:
            pictures = _split(bytes(file.readBytes()))
        if not pictures:
            return ""
        shutil.rmtree(root, ignore_errors=True)
        (part := root / f"{name}.part").mkdir(parents=True)
        shown = 0
        for slot in range(pictures[-1][0] // SLOT + 1):
            if aborted():
                return ""
            middle = slot * SLOT + SLOT // 2
            while shown + 1 < len(pictures) and pictures[shown + 1][0] <= middle:
                shown += 1
            (part / _name(slot)).write_bytes(pictures[shown][1])
        part.rename(root / name)
    return f"{FOLDER}{name}/"
