# author: realcopacetic

"""
Local details files: a details.json beside the pictures, read once a folder visit and
kept by its time, its entries laid over what the helper finds online. Called by
shared/art_details.py, plugin/areas/metadata.py and script/actions.py.
"""

import json
import re
import unicodedata
from pathlib import Path
from secrets import token_hex
from typing import Any, NamedTuple

import xbmcvfs

from resources.lib.shared import logger as log
from resources.lib.shared.utilities import home, replace_file, window_property

NAME = "details.json"
VERSION = 1
TOP = frozenset(("version", "folder", "defaults", "files"))
# The Home property holding the visit: a new one has each folder's file checked again.
VISIT = "details_visit"
# A forced visit's token starts so: each folder's file is read again, changed or not.
FORCED = "!"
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
# A photograph's own fields: in a file's own entry they outrank a kind from defaults.
PHOTO = ("published_in", "issue", "commissioned_by", "print_type")
LISTS = frozenset(("depicts",))
IDS = frozenset(("qid", "artist_qid"))
EXTRAS = 4
_QID = re.compile(r"[Qq][1-9][0-9]*")


class Kept(NamedTuple):
    """A folder's file as read: its time (0 for none), the visit it was checked in."""

    mtime: int
    visit: str
    data: dict[str, Any]


# Each folder's file, by the folder's path; the service's served calls share it.
_kept: dict[str, Kept] = {}


def visit(forced: bool = False) -> None:
    """
    Start a visit: each folder's file is checked again, once, at its next read.

    :param forced: Read each file again even where its time hasn't changed (Refresh).
    """
    window_property(VISIT, value=FORCED * forced + token_hex(4))


def token() -> str:
    """The current visit's token."""
    return home().getProperty(VISIT)


def parent(path: str) -> str:
    """A file's folder, ending in its separator; a folder's path is its own."""
    return path[: max(path.rfind("/"), path.rfind("\\")) + 1]


def _key(name: str) -> str:
    """A file name as matched: case and Unicode form aside (macOS decomposes)."""
    return unicodedata.normalize("NFC", name).casefold()


def _mtime(path: str) -> int:
    """
    A file's modification time; 0 for one that isn't there. Kodi fills Stat's buffer
    only for a file it finds, and NFS logs each failed stat.
    """
    return int(xbmcvfs.Stat(path).st_mtime()) if xbmcvfs.exists(path) else 0


def read(folder: str) -> dict[str, Any]:
    """
    A folder's details file as kept, its time checked once a visit; {} for none, or
    for one that doesn't parse (logged), until it changes.

    :param folder: The folder's path, ending in its separator.
    :return: Its folder and defaults entries, files by name and by matched name.
    """
    current, kept = token(), _kept.get(folder)
    if kept and kept.visit == current:
        return kept.data
    path = folder + NAME
    mtime = _mtime(path)
    if not (kept and kept.mtime == mtime and not current.startswith(FORCED)):
        kept = Kept(mtime, current, _parse(path) if mtime else {})
    _kept[folder] = kept._replace(visit=current)
    return kept.data


def _parse(path: str) -> dict[str, Any]:
    """
    A details file as read: its entries cleaned (_entry); {} when it doesn't parse.
    A wrong value drops only its field or entry, logged.
    """
    try:
        found = _load(path)
        for key in found.keys() - TOP:
            if not key.startswith("_"):
                log.debug(f"details → {path}: {key} ignored")
        if (version := found.get("version")) != VERSION:
            log.debug(f"details → {path}: version {version}, read as {VERSION}")
        files = found.get("files") or {}
        if not isinstance(files, dict):
            log.debug(f"details → {path}: files ignored, not an object")
            files = {}
        defaults = _entry(path, "defaults", found.get("defaults"))
        # A Q-id names one work, so only a file's own entry may give it; null (no
        # look-ups for the folder's pictures) stays.
        if defaults.get("qid"):
            del defaults["qid"]
            log.debug(f"details → {path}: defaults' qid ignored")
        files = {name: _entry(path, name, entry) for name, entry in files.items()}
        return {
            "folder": _entry(path, "folder", found.get("folder")),
            "defaults": defaults,
            "files": files,
            "keys": {_key(name): name for name in files},
        }
    except Exception:
        log.exception(f"details → {path} not read")
        return {}


def _load(path: str) -> Any:
    """A JSON file's content through Kodi's file system, a byte-order mark allowed."""
    with xbmcvfs.File(path) as file:
        return json.loads(file.readBytes().decode("utf-8-sig"))


def _entry(path: str, name: str, entry: Any) -> dict[str, Any]:
    """
    An entry's fields as served: text as text, a list field's single text a list of
    one, a Q-id upper-cased, extra's chips up to EXTRAS; null or "" None, which hides
    the field. A value of the wrong kind drops its field, logged.
    """
    if not isinstance(entry, dict):
        if entry is not None:
            log.debug(f"details → {path}: {name} ignored, not an object")
        return {}
    fields = {}
    for key, value in entry.items():
        if key.startswith("_"):
            continue
        if key not in FIELDS:
            log.debug(f"details → {path}: {name}'s {key} ignored")
        elif value in (None, "", []):
            fields[key] = None
        elif (shown := _value(key, value)) is None:
            log.debug(f"details → {path}: {name}'s {key} ignored: {value!r}")
        else:
            fields[key] = shown
    return fields


def _value(key: str, value: Any) -> Any:
    """A field's value as served; None for one of the wrong kind."""
    if key == "extra":
        if not isinstance(value, list):
            return None
        chips = [
            {"label": _text(chip.get("label")) or "", "value": _text(chip.get("value"))}
            for chip in value
            if isinstance(chip, dict) and _text(chip.get("value"))
        ]
        return chips[:EXTRAS] or None
    if key in LISTS:
        items = value if isinstance(value, list) else [value]
        return [*filter(None, map(_text, items))] or None
    text = _text(value)
    if key in IDS:
        return text.upper() if text and _QID.fullmatch(text) else None
    return text.lower() if key == "kind" and text else text


def _text(value: Any) -> str | None:
    """A value as text: a string as it is, a number as written; None for any other."""
    if isinstance(value, str):
        return value
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return str(value)
    return None


def entry(path: str) -> dict[str, Any]:
    """
    A file's entry in its folder's details file: the defaults, its own entry over
    them, a defaults kind left out where its own sets a PHOTO field; {} for none. Its
    name matched as written, else with case and form aside.

    :param path: The file's path.
    :return: Its fields, None for those it hides.
    """
    found, name = read(parent(path)), path[len(parent(path)) :]
    files = found.get("files", {})
    own = files.get(name) or files.get(found.get("keys", {}).get(_key(name)), {})
    defaults = found.get("defaults", {})
    if any(own.get(key) for key in PHOTO):
        defaults = {key: value for key, value in defaults.items() if key != "kind"}
    return defaults | own


def present(folder: str) -> bool:
    """
    Whether a folder holds a details file, one that doesn't parse included; checked
    once a visit, as read.

    :param folder: The folder's path, ending in its separator.
    """
    read(folder)
    return bool(_kept[folder].mtime)


def folder_entry(path: str) -> dict[str, Any]:
    """
    A folder's own entry, from the details file inside it (not its defaults).

    :param path: The folder's path, ending in its separator.
    :return: Its fields; {} for none.
    """
    return read(path).get("folder", {})


def write_qid(path: str, qid: str) -> bool:
    """
    Merge a file's Q-id into its folder's details file, all else kept as written;
    made only where the file is surely absent. A file that can't be read or parsed is
    left alone.

    :param path: The file's path.
    :param qid: Its Wikidata id.
    :return: False when the details file wasn't written.
    """
    folder, name = parent(path), path[len(parent(path)) :]
    target = folder + NAME
    try:
        if xbmcvfs.exists(target):
            found, made = _load(target), False
        elif _absent(folder):
            found, made = {"version": VERSION}, True
        else:
            raise OSError(f"not sure it is absent: {target}")
        files = found.setdefault("files", {})
        name = next((key for key in files if _key(key) == _key(name)), name)
        files.setdefault(name, {})["qid"] = qid
        _write(target, json.dumps(found, ensure_ascii=False, indent=2).encode(), made)
    except Exception:
        log.exception(f"details → {qid} not written in {target}")
        return False
    _kept.pop(folder, None)
    visit()
    return True


def make(folder: str, found: dict[str, Any]) -> None:
    """
    Make a folder's details file, only where it is surely absent: one there, or one
    that appears meanwhile, is never written over. Then a visit, so it is read.

    :param folder: The folder's path, ending in its separator.
    :param found: The file's content.
    :raises OSError: When one is there or may be, or it can't be written whole.
    """
    if not _absent(folder):
        raise FileExistsError(folder + NAME)
    data = json.dumps(found, ensure_ascii=False, indent=2).encode()
    _write(folder + NAME, data, True)
    _kept.pop(folder, None)
    visit()


def _absent(folder: str) -> bool:
    """
    Whether a folder surely holds no details file: it lists without one, and is there,
    since Kodi lists a folder it can't reach as empty and its exists answers False on
    any error.
    """
    return NAME not in xbmcvfs.listdir(folder)[1] and xbmcvfs.exists(folder)


def _write(path: str, data: bytes, made: bool) -> None:
    """
    Write a file whole: a local one by replace_file; on a share, through a part file
    renamed in, the old file set aside until the new one is in where the share won't
    rename over it. A made file is never written over one that has since appeared.

    :raises OSError: When it can't be written whole, or a made file found one there.
    """
    if path.startswith("special://"):
        path = xbmcvfs.translatePath(path)
    if "://" not in path:
        if made and xbmcvfs.exists(path):
            raise FileExistsError(path)
        replace_file(Path(path), data)
        return
    part = f"{path}.{token_hex(4)}.part"
    with xbmcvfs.File(part, "wb") as file:
        written = file.write(data)
    if not written or made and xbmcvfs.exists(path):
        xbmcvfs.delete(part)
        raise OSError(f"not written: {part}")
    if xbmcvfs.rename(part, path):
        return
    old = f"{path}.{token_hex(4)}.old"
    if made or not xbmcvfs.rename(path, old):
        xbmcvfs.delete(part)
        raise OSError(f"not renamed: {part}")
    if not xbmcvfs.rename(part, path):
        xbmcvfs.delete(part)
        if not xbmcvfs.rename(old, path):
            log.error(f"details → {path} set aside as {old}: rename it back")
        raise OSError(f"not renamed: {part}")
    xbmcvfs.delete(old)
