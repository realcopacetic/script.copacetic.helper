# author: realcopacetic

"""
Local details files: a details.json beside the pictures, read once a folder visit and
kept by its time, its entries laid over what the helper finds online. Called by
shared/art_details.py, plugin/areas/metadata.py and script/actions.py.
"""

import json
import unicodedata
from pathlib import Path
from secrets import token_hex
from typing import Any, NamedTuple

import xbmcvfs

from resources.lib.shared import logger as log
from resources.lib.shared.utilities import home, replace_file, window_property

NAME = "details.json"
VERSION = 1
# The Home property holding the visit: a new one has each folder's file checked again.
VISIT = "details_visit"
# The fields an entry may hold; any other key is ignored (a newer helper's, a typo).
FIELDS = frozenset(
    (
        "qid",
        "kind",
        "title",
        "artist",
        "artist_qid",
        "year",
        "medium",
        "genre",
        "collection",
        "dimensions",
        "depicts",
        "summary",
        "enwiki",
        "published_in",
        "issue",
        "commissioned_by",
        "print_type",
        "extra",
    )
)
LISTS = frozenset(("depicts",))
EXTRAS = 4


class Kept(NamedTuple):
    """A folder's file as read: its time (0 for none), the visit it was checked in."""

    mtime: int
    visit: str
    data: dict[str, Any]


# Each folder's file, by the folder's path; the service's served calls share it.
_kept: dict[str, Kept] = {}


def visit() -> None:
    """Start a visit: each folder's file is checked again, once, at its next read."""
    window_property(VISIT, value=token_hex(4))


def parent(path: str) -> str:
    """A file's folder, ending in its separator; a folder's path is its own."""
    return path[: max(path.rfind("/"), path.rfind("\\")) + 1]


def _key(name: str) -> str:
    """A file name as matched: case and Unicode form aside (macOS decomposes)."""
    return unicodedata.normalize("NFC", name).casefold()


def read(folder: str) -> dict[str, Any]:
    """
    A folder's details file as kept, its time checked once a visit; {} for none, or
    for one that doesn't parse (logged), until it changes.

    :param folder: The folder's path, ending in its separator.
    :return: Its folder and defaults entries, files by matched name (_key).
    """
    token, kept = home().getProperty(VISIT), _kept.get(folder)
    if kept and kept.visit == token:
        return kept.data
    path = folder + NAME
    mtime = int(xbmcvfs.Stat(path).st_mtime())
    if not (kept and kept.mtime == mtime):
        kept = Kept(mtime, token, _parse(path) if mtime else {})
    _kept[folder] = kept._replace(visit=token)
    return kept.data


def _parse(path: str) -> dict[str, Any]:
    """A details file as read: its entries cleaned (_entry); {} when it doesn't parse."""
    try:
        found = _load(path)
        if not isinstance(found, dict):
            raise ValueError("not an object")
        if (version := found.get("version")) != VERSION:
            log.debug(f"details → {path}: version {version}, read as {VERSION}")
        files = found.get("files") or {}
        return {
            "folder": _entry(path, found.get("folder")),
            "defaults": _entry(path, found.get("defaults")),
            "files": {_key(name): _entry(path, e) for name, e in files.items()},
        }
    except Exception:
        log.exception(f"details → {path} not read")
        return {}


def _load(path: str) -> Any:
    """A JSON file's content through Kodi's file system, a byte-order mark allowed."""
    with xbmcvfs.File(path) as file:
        return json.loads(file.readBytes().decode("utf-8-sig"))


def _entry(path: str, entry: dict | None) -> dict[str, Any]:
    """
    An entry's fields as served: text as text, a list field's single text a list of
    one, extra's chips up to EXTRAS; null or "" None, which hides the field.
    """
    fields = {}
    for key, value in (entry or {}).items():
        if key.startswith("_"):
            continue
        if key not in FIELDS:
            log.debug(f"details → {path}: {key} ignored")
        elif value in (None, "", []):
            fields[key] = None
        elif key == "extra":
            fields[key] = [
                {"label": str(chip.get("label") or ""), "value": str(chip["value"])}
                for chip in value
                if chip.get("value")
            ][:EXTRAS]
        elif key in LISTS:
            fields[key] = [*map(str, value)] if isinstance(value, list) else [value]
        else:
            fields[key] = str(value)
    return fields


def entry(path: str) -> dict[str, Any]:
    """
    A file's entry in its folder's details file: the defaults, its own entry over
    them; {} for none.

    :param path: The file's path.
    :return: Its fields, None for those it hides.
    """
    found = read(parent(path))
    own = found.get("files", {}).get(_key(path[len(parent(path)) :]), {})
    return found.get("defaults", {}) | own


def folder_entry(path: str) -> dict[str, Any]:
    """
    A folder's own entry, from the details file inside it (not its defaults).

    :param path: The folder's path, ending in its separator.
    :return: Its fields; {} for none.
    """
    return read(path).get("folder", {})


def write_qid(path: str, qid: str) -> bool:
    """
    Merge a file's Q-id into its folder's details file, made if missing, all else
    kept as written; written whole (_write). A file that doesn't parse is left alone.

    :param path: The file's path.
    :param qid: Its Wikidata id.
    :return: False when the details file doesn't parse or can't be written.
    """
    folder, name = parent(path), path[len(parent(path)) :]
    target = folder + NAME
    try:
        found = _load(target) if xbmcvfs.exists(target) else {"version": VERSION}
        files = found.setdefault("files", {})
        name = next((key for key in files if _key(key) == _key(name)), name)
        files.setdefault(name, {})["qid"] = qid
        _write(target, json.dumps(found, ensure_ascii=False, indent=2).encode())
    except Exception:
        log.exception(f"details → {qid} not written in {target}")
        return False
    _kept.pop(folder, None)
    visit()
    return True


def _write(path: str, data: bytes) -> None:
    """
    Write a file whole: a local one by replace_file; on a share, through a part file
    renamed in, replacing the file first where the share won't rename over it.

    :raises OSError: When the part file can't be written or renamed.
    """
    if path.startswith("special://"):
        path = xbmcvfs.translatePath(path)
    if "://" not in path:
        replace_file(Path(path), data)
        return
    part = f"{path}.{token_hex(4)}.part"
    with xbmcvfs.File(part, "wb") as file:
        if not file.write(data):
            raise OSError(f"not written: {part}")
    # The part file stays when the second rename fails, so nothing written is lost.
    if not xbmcvfs.rename(part, path) and not (
        xbmcvfs.delete(path) and xbmcvfs.rename(part, path)
    ):
        raise OSError(f"not renamed: {part}")
