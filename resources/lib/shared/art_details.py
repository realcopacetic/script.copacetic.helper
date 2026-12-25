# author: realcopacetic

"""
Art details: a picture named "Artist - 'Title' (Year)" in a marked folder, or given a
Q-id, matched to its painting on Wikidata, the verdict kept by path and mtime, its
details.json entry laid over it, a folder's starter details.json; its artist's page;
a gallery work saved to Pictures.
Called by plugin/areas/metadata.py, script/actions.py and service/monitor.py.
"""

import json
import math
import posixpath
import re
import unicodedata
from contextlib import suppress
from difflib import SequenceMatcher
from functools import cache, partial
from operator import itemgetter
from pathlib import Path
from secrets import token_hex
from threading import Lock, Thread
from typing import Any, Callable, Iterator, NamedTuple

import xbmcvfs
from xbmc import Monitor, getLocalizedString, getSupportedMedia

from resources.lib.apis import commons, http, wikidata
from resources.lib.apis.cache import DAY, Asides, Asker, busy, hold, while_live
from resources.lib.shared import details
from resources.lib.shared import logger as log
from resources.lib.shared.paths import folder, walkable
from resources.lib.shared.sqlite import ApiCacheHandler
from resources.lib.shared.utilities import (
    ADDON,
    ADDONDATA,
    condition,
    file_label,
    fold,
    home,
    infolabel,
    replace_file,
    to_int,
    window_property,
)
from resources.lib.shared.wikidata_details import BIOS, Unanswered, answer

FOLDERS = Path(ADDONDATA, "art_details_folders.json")
WALKS = Path(ADDONDATA, "art_details_walks.json")
# Walks a folder may end with pictures unanswered before it leaves the queue.
WALK_RUNS = 3
# One walk at a time; the walk queue is read and written under its own lock.
_walker, _queued = Lock(), Lock()
# Folders walked since the service started: one cut short waits for its next start,
# unless it is marked again.
_tried = set()
# A year, so the row of a moved or deleted file is pruned in time.
TTL_FILE = 365 * DAY
THRESHOLD = 0.8
# SHARE_MAX plus any year bonus stays under THRESHOLD (see title_score).
CONTAIN, CONTAIN_WORDS, SHARE_MAX = 0.75, 3, 0.6
# Kodi browses these as folders, so a mark inside one never matches its own path again
ARCHIVES = ("zip://", "rar://", "archive://")
# Kodi's picture extensions it lists as folders or feeds, not pictures
NOT_PICTURES = frozenset((".cbz", ".cbr", ".zip", ".rar", ".rss"))
# Supports taken as the painting surface when no applies-to-part qualifier says so.
SURFACES = frozenset(
    "canvas, panel, wood, paper, board, cardboard, paperboard, copper, linen, "
    "oak panel, poplar panel, wood panel, hardboard, plywood, vellum, parchment, "
    "silk".split(", ")
)
YEAR_SAME, YEAR_NEAR, YEAR_FAR = 0.15, 0.05, -0.1
# Wikidata's "anonymous" and "unknown": creators that name no artist, so no page.
NO_ARTIST = frozenset(("Q4233718", "Q24238356"))
DEPICTS = 3
NAMES = 2
BIO_KINDS = ("member_of", *BIOS["painter"][0])
# Demonym adjective endings, as Wikidata also lists a country's noun (Briton).
ADJECTIVES = ("sh", "ch", "an", "ese", "ic", "i")
_ORDINALS = {1: "st", 2: "nd", 3: "rd"}
# Commons' standard widths (others round up): a 600 square's, kept no larger than Kodi's
# copy would be (commons.jpeg), soft outside 5:6 to 16:10; full screen.
TILE, FULL = 960, 1920
# A rail's tiles on screen at once: fetched first, then two screens a turn, each
# turn served as it lands.
SCREEN = 6
_MINOR = frozenset(
    "a an the of off at in on by to and with from over under "
    "la le les l los las el il der die das de het".split()
)
_NUMERALS = "i ii iii iv v vi vii viii ix x xi xii xiii xiv xv xvi xvii xviii xix xx"
_NUMBERS = (
    "one two three four five six seven eight nine ten eleven twelve thirteen "
    "fourteen fifteen sixteen seventeen eighteen nineteen twenty"
)
_ROMAN = {
    **dict(zip(_NUMBERS.split(), _NUMERALS.split())),
    **{str(n): numeral for n, numeral in enumerate(_NUMERALS.split(), 1)},
}
_NAME = re.compile(r"(?P<artist>.+?)\s+[-–—]\s+(?P<title>.+)")
_YEARS = re.compile(r"\((\d{3,4})(?:\s*[-–]\s*(\d{2,4}))?\)")
_QID = re.compile(r"\s*\[([Qq][1-9][0-9]*)\]$")
_QUOTE = r"['‘’\"“”]"
_FROM = re.compile(rf"(.*?{_QUOTE})\s+from\s.*", re.I)
_QUOTES = re.compile(rf"(?<!\w){_QUOTE}|{_QUOTE}(?!\w)")


class Name(NamedTuple):
    """What a file's name says: the artist, the title, its years and a given Q-id."""

    artist: str
    title: str
    years: tuple[int, int] | None
    qid: str = ""


def parse(path: str) -> Name | None:
    """
    A file's "Artist - Title (Year) [Q-id]": quotes optional, a year range allowed,
    words after a quoted title's "from" (a cycle or series) dropped.

    :param path: The picture's path or file name.
    :return: The name's parts; None for a name with no " - ".
    """
    base = re.split(r"[/\\]", path)[-1]
    base = (base.rpartition(".")[0] or base).strip()
    qid = given[1].upper() if (given := _QID.search(base)) else ""
    if not (name := _NAME.fullmatch(_QID.sub("", base))):
        return None
    title, years = name["title"], None
    if found := [*_YEARS.finditer(title)]:
        first, last = found[-1].groups()
        last = last or first
        # A short range's end takes the first year's century: (1894-95).
        last = int(first[: -len(last)] + last)
        years, title = (int(first), last), title[: found[-1].start()]
    if cut := _FROM.fullmatch(title.strip()):
        title = cut[1]
    return Name(_unquote(name["artist"]), _unquote(title), years, qid)


def _unquote(text: str) -> str:
    """Text without its quote marks; an apostrophe inside a word stays."""
    return _QUOTES.sub("", text).strip()


def words(text: str) -> list[str]:
    """
    A title as matched: accents folded, no case or punctuation, small words dropped,
    numbers to twenty as Roman numerals.

    :param text: A title, a label or an alias.
    :return: Its words.
    """
    text = unicodedata.normalize("NFKD", text.casefold())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return [_ROMAN.get(w, w) for w in re.findall(r"\w+", text) if w not in _MINOR]


def year_score(years: tuple[int, int] | None, inception: list[int]) -> float:
    """
    The year's part of a score: a bonus for a year in the file's range or one off,
    a cost for one further; nothing when either side has none.

    :param years: The file's first and last year.
    :param inception: The work's inception years.
    :return: Added to the title's score.
    """
    if not (years and inception):
        return 0
    gap = min(max(years[0] - year, year - years[1], 0) for year in inception)
    return YEAR_SAME if not gap else YEAR_NEAR if gap == 1 else YEAR_FAR


def title_score(title: list[str], labels: list[str], floor: float = 0) -> float:
    """
    The best of a work's labels against a title: their similarity; a label whose
    words are some of the title's, by the share it covers (from CONTAIN for
    CONTAIN_WORDS or more covering half; else at most SHARE_MAX).

    :param title: The file's title words.
    :param labels: The work's labels and aliases, as Wikidata has them.
    :param floor: Similarities at or under it aren't worked out: they can't match.
    :return: 0 to 1.
    """
    have, best = set(title), 0
    # Set as b, which SequenceMatcher indexes once, as the labels change seq1.
    matcher = SequenceMatcher(b=" ".join(title))
    for label in labels:
        if not (own := words(label)):
            continue
        if (part := set(own)) < have:
            share = len(part) / len(have)
            if len(part) >= max(CONTAIN_WORDS, len(have) / 2):
                share = CONTAIN + (1 - CONTAIN) * share
            else:
                share = min(share, SHARE_MAX)
            best = max(best, share)
            continue
        matcher.set_seq1(" ".join(own))
        # The quick ratios are upper bounds of ratio, so they reject cheaply.
        bar = max(best, floor)
        if matcher.real_quick_ratio() > bar and matcher.quick_ratio() > bar:
            best = max(best, matcher.ratio())
    return best


def match(name: Name, works: list[list]) -> tuple[str, float] | None:
    """
    The file's work among an artist's: the best title and year score, ties to the
    work with the most sitelinks (the famous version), at THRESHOLD or above; a
    title of Untitled alone matches none.

    :param name: The file's name.
    :param works: The artist's works, as wikidata.works gives them.
    :return: The work's Q-id and its score; None below the threshold.
    """
    # An artist may have dozens of Untitled works: a bare Untitled would match one.
    if not (title := words(name.title)) or title == words(UNTITLED):
        return None
    floor = THRESHOLD - YEAR_SAME

    def score(labels: list[str], inception: list[int]) -> float:
        """A work's score, to two places: closer than that is a tie."""
        total = title_score(title, labels, floor) + year_score(name.years, inception)
        return round(total, 2)

    best, _, qid = max(
        (score(labels, years), links, qid) for qid, links, years, labels in works
    )
    return (qid, best) if best >= THRESHOLD else None


def _cm(metres: float) -> str:
    """A size in metres as centimetres to one place, with no needless ".0"."""
    return f"{metres * 100:.1f}".removesuffix(".0")


def _medium(materials: list[list]) -> str:
    """
    Materials as a caption: paint on its surface ("Oil on canvas" from oil paint
    and canvas, the painting surface, or a support SURFACES names), else in turn.

    :param materials: [label, is the painting surface] pairs.
    :return: The medium, or "".
    """
    paints, surfaces = {}, {}
    for label, surface in materials:
        on = surface or label.casefold() in SURFACES
        (surfaces if on else paints)[label.removesuffix(" paint")] = None
    text = " on ".join(filter(None, (" and ".join(paints), " and ".join(surfaces))))
    return text[:1].upper() + text[1:]


def fields(name: Name, artist: dict[str, Any], qid: str, work: dict, text: str) -> dict:
    """
    A match's standard fields, as served: one value each, depicts up to DEPICTS;
    a collection Wikidata knows only as unknown is None (a private one); its kind
    the first in wikidata.TYPES it is, "" for none.

    :param name: The file's name, for what Wikidata lacks.
    :param artist: wikidata.works's answer.
    :param qid: The work's Q-id.
    :param work: wikidata.painting's answer.
    :param text: The English Wikipedia summary, or "".
    :return: Fields by name.
    """

    def first(kind: str) -> Any:
        """The kind's first value Wikidata names; "" for none."""
        return next(filter(None, work.get(kind, [])), "")

    height, width = first("height"), first("width")
    year = min(work.get("inception", [0])) or (name.years and name.years[0])
    types = work.get("type", [])
    return {
        "qid": qid,
        "kind": next((kind for q, kind in wikidata.TYPES.items() if q in types), ""),
        "title": first("title") or _untitled(name.title, name.qid),
        "artist": artist["label"] or name.artist,
        "artist_qid": _artist_qid(artist["qid"]),
        "year": str(year or ""),
        "medium": _medium(work.get("material", [])),
        "genre": first("genre"),
        "collection": first("collection") or (None if "collection" in work else ""),
        "dimensions": f"{_cm(height)} × {_cm(width)} cm" if height and width else "",
        "depicts": [*dict.fromkeys(filter(None, work.get("depicts", [])))][:DEPICTS],
        "summary": text,
        "enwiki": first("enwiki"),
    }


def _untitled(title: str, qid: str) -> str:
    """
    A match's title as shown: UNTITLED for none, or for its own Q-id, the title a work
    with no English label was saved under before it saved as Untitled.
    """
    return UNTITLED if title.upper() in ("", qid) else title


def _artist_qid(qid: str) -> str:
    """A creator's Q-id as served: "" for one that names no artist (NO_ARTIST)."""
    return "" if qid in NO_ARTIST else qid


# Each field's value when neither the details file nor Wikidata has one.
BLANK = dict.fromkeys(
    "qid kind title artist artist_qid year medium genre collection dimensions "
    "summary enwiki".split(),
    "",
) | {"depicts": [], "extra": []}
# A photograph's own fields; print_type stands for its medium.
PHOTO = details.PHOTO
# The fields shown as chips, in order; a details entry's extra ones follow. The issue
# shares published_in's chip (metadata's _art_properties).
CHIPS = (
    "medium",
    "genre",
    "collection",
    "dimensions",
    "published_in",
    "commissioned_by",
)


def overlay(
    found: dict[str, Any], entry: dict[str, Any], qid: str = ""
) -> dict[str, Any]:
    """
    A file's fields as served: its details entry's over its match's, one the entry
    sets to null hidden (a private collection too) and listed in hidden, so a skin's
    fallback to the tags leaves it out too; its kind as _kind gives it.

    :param found: The match's fields; {} for none.
    :param entry: Its details entry, as details.entry gives it.
    :param qid: The Q-id the file is given (given); "" for none.
    :return: The fields; {} with neither.
    """
    if not (found or entry):
        return {}
    shown = {key: BLANK.get(key, "") if v is None else v for key, v in entry.items()}
    hidden = [key for key, value in entry.items() if value is None]
    kind = _kind(found, entry, qid)
    fields = BLANK | found | shown | {"hidden": hidden, "kind": kind}
    # Only a kind that says otherwise drops them: one left unsaid keeps the entry's.
    if fields["kind"] not in ("photograph", ""):
        fields = {key: value for key, value in fields.items() if key not in PHOTO}
    elif fields.get("print_type"):
        fields["medium"] = fields["print_type"]
    return fields


def _kind(found: dict[str, Any], entry: dict[str, Any], qid: str) -> str:
    """
    A file's kind: its entry's ("" for null); else photograph for an entry with a PHOTO
    field; else its match's type; else painting for a match or a given id (unanswered,
    not found, the setting off), as the search finds painters'; else "", for the tags.
    """
    if "kind" in entry:
        return entry["kind"] or ""
    if any(entry.get(key) for key in PHOTO):
        return "photograph"
    return found.get("kind") or ("painting" if found or qid else "")


def given(path: str) -> str | None:
    """
    The Q-id a picture is given: its details entry's, else its name's [Q-id].

    :param path: The picture's path.
    :return: The id; "" for none; None for an entry's null, which asks nothing.
    """
    if "qid" in (entry := details.entry(path)):
        return entry["qid"]
    return name.qid if (name := parse(path)) else ""


def _kept(path: str, fields: dict[str, Any]) -> dict[str, Any]:
    """
    A kept verdict's fields, as fields gives them: a match kept before may hold its
    file's Q-id, merged since or not, as its title, or a NO_ARTIST creator's Q-id.

    :param path: The picture's path.
    :param fields: Its kept fields; {} for a miss.
    :return: The fields as served.
    """
    if not fields:
        return fields
    # The file's own Q-id, not qid: a merged match's qid is the id it went into.
    given = name.qid if (name := parse(path)) else ""
    return fields | {
        "title": _untitled(fields["title"], given),
        "artist_qid": _artist_qid(fields["artist_qid"]),
    }


def _mtime(path: str) -> int:
    """The file's modification time; 0 for one Kodi can't stat."""
    return int(xbmcvfs.Stat(path).st_mtime())


def _key(path: str) -> str:
    """The api_cache key of a file's verdict."""
    return f"wikidata:file:{path}"


def verdict(path: str) -> dict[str, Any] | None:
    """
    A file's kept verdict, while the file and the Q-id it is given are unchanged.

    :param path: The picture's path.
    :return: Its fields; {} for a miss; None when not looked up (or changed since).
    """
    row = ApiCacheHandler().get(_key(path))
    if not (row and row[0] and row[0]["mtime"] == _mtime(path)):
        return None
    # A verdict kept with no given id was looked up by the name's.
    name = parse(path)
    if row[0].get("given", name.qid if name else "") != given(path):
        return None
    return _kept(path, row[0]["fields"])


def look_up(path: str, live: Callable[[], bool]) -> dict[str, Any] | None:
    """
    Match a file to its painting and keep the verdict; a request not answered
    (busy, refused, failed), or a look-up no longer live, keeps none.

    :param path: The picture's path.
    :param live: Tested before each request; False stops the look-up.
    :return: Its fields; {} for a miss; None when unanswered or stopped.
    """
    qid = given(path)
    with while_live(live):
        found = _found(path, live, qid or "")
    # A look-up stopped meanwhile keeps no verdict, as its answer may be stale.
    if found is None or not live():
        return None
    kept = {"mtime": _mtime(path), "fields": found, "given": qid}
    ApiCacheHandler().put(_key(path), kept, TTL_FILE)
    return found


def _found(path: str, live: Callable[[], bool], qid: str) -> dict[str, Any] | None:
    """
    look_up's answer, asked of Wikidata and Wikipedia in turn, each request waiting
    out a busy queue as the info screens' look-ups do (wikidata_details.answer).

    :param path: The picture's path.
    :param live: Tested before each request; False stops the look-up.
    :param qid: The Q-id it is given (given); "" for none.
    :return: Its fields; {} for a miss; None when unanswered or stopped.
    """
    name, entry = parse(path), details.entry(path)
    stated = bool(qid) and entry.get("qid") == qid
    artist = entry.get("artist") or (name.artist if name else "")
    # A name's id needs its artist to check; with none, no search either.
    if not (stated or fold(artist)):
        return {}
    ask = partial(answer, live)
    try:
        # A given Q-id by the named artist matches by id, so no namesake ranks first.
        if qid and (found := _given(qid, artist, ask, stated)):
            (qid, artist), score = found, 1.0
            name = name or Name(artist["label"], file_label(path), None)
        else:
            # An artist that folds empty would search for "", which finds any painter;
            # an id given outside a marked folder asks no search (callers test wanted).
            if not (name and fold(name.artist)) or qid and not covers(marked(), path):
                return {}
            if not (artist := ask(wikidata.works, name.artist, live)):
                return {}
            if qid in {work[0] for work in artist["works"]}:
                best = qid, 1.0
            elif not (best := match(name, artist["works"])):
                return {}
            qid, score = best
        work = ask(wikidata.painting, qid)
        article = next(iter(work.get("enwiki", [])), "")
        text = ask(wikidata.summary, article) if article else ""
    except Unanswered:
        return None
    log.debug(f"art_details → {qid} at {score} for {path}")
    return fields(name, artist, qid, work, text)


def _given(
    qid: str, artist: str, ask: Callable, stated: bool
) -> tuple[str, dict[str, str]] | None:
    """
    A given Q-id, read by id, when one of the work's creators (P170) is the file's
    artist (folded, or as a save cuts it), so a typo'd id isn't the match; an id the
    details file states needs only the item. A merged id gives the one it went into.

    :param qid: The Q-id given.
    :param artist: The artist the details entry or the name gives; "" for none.
    :param ask: answer, bound to the look-up's live test.
    :param stated: The details file states the id: any creator, or none, will do.
    :return: The work's Q-id and its creator's qid and label; None for none.
    """
    item = ask(wikidata.items, [qid])[qid]
    creators = item["claims"].get("P170", [])
    labels, artist = ask(wikidata.labels, creators) if creators else {}, fold(artist)

    def named(label: str) -> bool:
        """The file names this creator: its label, or the label as a save cuts it."""
        return artist in (fold(label), fold(save_artist(label)))

    found = [creator for creator in creators if named(labels[creator])]
    # An item that isn't there has no label or claims.
    if not (found or stated and (item["label"] or item["claims"])):
        return None
    creator = next(iter(found or creators), "")
    return item.get("merged", qid), {"qid": creator, "label": labels.get(creator, "")}


def search(query: str, limit: int) -> list[tuple[str, dict]]:
    """
    Kept verdicts of pictures in marked folders, or given an id, whose details (their
    details.json entries laid over), or file name, hold every word of a query, best
    first; with no query, every match. Asks nothing.

    :param query: The words to find.
    :param limit: The most hits: the best so many, those gone from disk left out.
    :return: (path, fields) pairs; fields {} for a picture no painting matched.
    """
    typed = query.split()
    if not (terms := [*filter(None, map(fold, typed))]) and typed:
        return []
    folders, movements = marked(), {}

    def movement(qid: str) -> str:
        """The artist's movements, from its kept page; "" with none kept."""
        if qid not in movements:
            page = wikidata.kept("painter", qid)[0] or {}
            movements[qid] = " ".join(label for _, label in page.get("movement", []))
        return movements[qid]

    def rank(path: str, fields: dict) -> int | None:
        """0 the title holds the words, 1 the artist, 2 the details, 3 the name."""
        details = [fields.get(key) or "" for key in ("title", "artist", "collection")]
        details += [*fields.get("depicts", []), movement(fields.get("artist_qid", ""))]
        tiers = (details[:1], details[1:2], details, [_QID.sub("", file_label(path))])
        for tier, texts in enumerate(tiers):
            texts = [*map(fold, texts)]
            if all(any(term in text for text in texts) for term in terms):
                return tier
        return None

    found = []
    prefix = _key("")
    for key, kept in ApiCacheHandler().starting(prefix):
        path = key.removeprefix(prefix)
        if not (is_picture(path) and (covers(folders, path) or kept.get("given"))):
            continue
        entry = details.entry(path)
        fields = overlay(_kept(path, kept["fields"]), entry, given(path) or "")
        if (tier := rank(path, fields)) is None:
            continue
        if fields or terms:
            found.append((tier, path, fields))
    found.sort(
        key=lambda hit: (
            hit[0],
            not hit[2],
            fold(hit[2].get("artist", "")),
            # A details file's year is text as it reads: c. 1912, 1911–12.
            int(next(iter(re.findall(r"\d+", hit[2].get("year") or "")), 0)),
            fold(hit[2].get("title") or file_label(hit[1])),
        )
    )
    # Only the page returned is checked for gone files: each check can stall on a NAS.
    return [(path, fields) for _, path, fields in found[:limit] if xbmcvfs.exists(path)]


def forget(path: str) -> None:
    """
    Drop a file's verdict, and mark the answers it came from stale (its artist's
    works, the painting, the summary) and its artist's page, so both ask again.

    :param path: The picture's path.
    """
    db, name, qid = ApiCacheHandler(), parse(path), given(path) or ""
    row = db.get(_key(path))
    found = row and row[0] and row[0]["fields"] or {}
    matched = found.get("qid") or qid
    wikidata.forget(
        name.artist if name else "",
        matched,
        found.get("enwiki", ""),
        found.get("artist_qid", ""),
    )
    # A merged id's own item is the row _given read.
    if qid and qid != matched:
        db.expire(f"wikidata:{wikidata.ITEMS}:{qid}")
    # Exactly this key: a path's % or _ would match other files.
    db.drop(_key(path))


"""Marked folders"""


def marked() -> list[str]:
    """The folders marked for look-ups, as their paths."""
    return json.loads(FOLDERS.read_text("utf-8")) if FOLDERS.exists() else []


def covers(folders: list[str], path: str) -> bool:
    """
    Whether a path is in a marked folder or is one: subfolders follow.

    :param folders: The marked folders.
    :param path: A file's or folder's path.
    """
    return path.startswith(tuple(folders))


def wanted(path: str) -> bool:
    """
    Whether a picture may be looked up now: the setting on, and its folder marked or
    a Q-id given. A look-up tests it before each of its requests: none goes out once
    either is undone.

    :param path: The picture's path.
    """
    return ADDON.getSettingBool("wikidata") and askable(marked(), path)


def askable(folders: list[str], path: str) -> bool:
    """
    Whether a picture is looked up with the setting on: given a Q-id (given), or in a
    marked folder, unless its details entry sets qid to null.

    :param folders: The marked folders.
    :param path: The picture's path.
    """
    return (qid := given(path)) is not None and bool(qid or covers(folders, path))


def is_picture(path: str) -> bool:
    """Whether Kodi shows a file as a picture: its extension, not an archive's."""
    extension = posixpath.splitext(path)[1].lower()
    return extension in _picture_extensions() and extension not in NOT_PICTURES


@cache
def _picture_extensions() -> frozenset[str]:
    """Kodi's picture extensions, image decoder add-ons' included."""
    return frozenset(getSupportedMedia("picture").lower().split("|"))


def publish(folders: list[str], path: str) -> None:
    """
    A folder's state, for the context menu's items to compare with its path:
    art_details_marked (itself marked), _unmarked (neither it nor a folder above).

    :param folders: The marked folders.
    :param path: The folder's path, as ListItem.FolderPath shows it.
    """
    window_property("art_details_marked", value=folder(path) in folders and path)
    window_property("art_details_unmarked", value=not covers(folders, path) and path)


def mark(path: str, on: bool) -> list[str]:
    """
    Mark a folder for look-ups, or unmark it (its subfolders' own marks stay).

    :param path: The folder's path.
    :param on: True to mark it.
    :return: The marked folders after.
    """
    path, folders = folder(path), marked()
    folders = [f for f in folders if f != path] + [path] * on
    replace_file(FOLDERS, json.dumps(folders, indent=1).encode())
    return folders


def pictures(path: str) -> Iterator[str]:
    """
    Every picture in a folder and in the folders inside it, a folder at a time.

    :param path: The folder's path.
    :return: The pictures' paths.
    :raises OSError: When a folder can't be listed (a share offline or asleep).
    """
    directory = folder(path)
    subfolders, files = _listed(directory)
    yield from (directory + file for file in files if is_picture(file))
    for subfolder in subfolders:
        yield from pictures(directory + subfolder)


def _listed(directory: str) -> tuple[list[str], list[str]]:
    """
    A folder's subfolders' and files' names.

    :raises OSError: When it can't be listed (a share offline or asleep).
    """
    subfolders, files = xbmcvfs.listdir(directory)
    # Kodi lists a folder it can't reach as empty: only an empty one that is there is.
    if not (subfolders or files) and not xbmcvfs.exists(directory):
        raise OSError(f"not listed: {directory}")
    return subfolders, files


def starter(path: str) -> dict[str, Any]:
    """
    A starter details file: each picture in a folder (not its subfolders') with an
    empty entry and its kept match's artist; one artist in defaults instead where no
    picture's match or name gives another. Asks nothing.

    :param path: The folder's path, ending in its separator.
    :return: The file's content; files empty for a folder with no pictures.
    :raises OSError: When the folder can't be listed.
    """
    names = sorted(filter(_listable, _listed(path)[1]), key=str.casefold)
    artists, others = {}, []
    for name in names:
        found = verdict(path + name) or {}
        artists[name] = {k: found[k] for k in ("artist", "artist_qid") if found.get(k)}
        if not artists[name] and (parsed := parse(name)) and fold(parsed.artist):
            others.append(parsed)
    named = {tuple(artist.items()) for artist in artists.values() if artist}
    one = dict(named.pop()) if len(named) == 1 else {}
    # Defaults reach every picture: one named for another artist would show this one,
    # and its given id's creator check would test it (a kept miss).
    if not one or not all(_names(other, one["artist"]) for other in others):
        return {"version": details.VERSION, "files": artists}
    files = {name: {} for name in names}
    return {"version": details.VERSION, "defaults": one, "files": files}


def _names(name: Name, artist: str) -> bool:
    """
    Whether a file's name names an artist: with a [Q-id], exactly, as _given checks
    the id's creator (Tintoretto isn't Domenico Tintoretto); else as _named reads it.
    """
    if name.qid:
        return fold(name.artist) in (fold(artist), fold(save_artist(artist)))
    return _named(name.artist, artist)


def _listable(name: str) -> bool:
    """
    Whether a starter lists a file: a picture, not hidden (macOS's ._ files), its name
    UTF-8 (Kodi lists other bytes surrogate-escaped, which JSON can't write; logged).
    """
    if name.startswith(".") or not is_picture(name):
        return False
    try:
        name.encode()
    except UnicodeEncodeError:
        log.warning(f"art_details → {name!r} left out of a starter file: not UTF-8")
        return False
    return True


def look_up_folder(path: str) -> int | None:
    """
    Look up each picture in a marked folder and the folders inside it with no verdict
    kept, one at a time, each once Wikidata's queues are clear, so a picture rested on
    goes first. Stops at Kodi's exit, or once the folder or the setting is undone.

    :param path: The marked folder's path.
    :return: How many pictures went unanswered; None when stopped.
    :raises OSError: When a folder can't be listed.
    """
    monitor, unanswered = Monitor(), 0
    for picture in pictures(path):
        # Its details entry asks nothing for it (qid null).
        if given(picture) is None:
            continue
        while any(map(busy, wikidata.queues())):
            if monitor.waitForAbort(1):
                return None

        def live() -> bool:
            """The picture is still wanted, and Kodi isn't exiting."""
            return wanted(picture) and not monitor.abortRequested()

        if not live():
            return None
        if verdict(picture) is None and look_up(picture, live) is None:
            unanswered += 1
    return unanswered


def _walks() -> dict[str, int]:
    """The walk queue: each folder and how many walks left some of it unanswered."""
    return json.loads(WALKS.read_text("utf-8")) if WALKS.exists() else {}


def walks() -> list[str]:
    """The marked folders queued for a walk, or cut short in one, oldest first."""
    return [*_walks()]


def _queue(path: str, runs: int | None) -> None:
    """Queue a folder's walk last, with its walks that left pictures unanswered; None
    drops it from the queue."""
    with _queued:
        queued = {p: n for p, n in _walks().items() if p != path}
        if runs is not None:
            queued[path] = runs
        replace_file(WALKS, json.dumps(queued, indent=1).encode())


def walk(path: str = "") -> None:
    """
    The service's walks of marked folders, one at a time on a thread of their own:
    queue a folder just marked (one walkable), then walk the queue. One cut short, by
    Kodi's exit or a picture unanswered, stays queued for the service's next start.

    :param path: A folder just marked; "" walks the queue (the service's start).
    """
    if path and walkable(path):
        _tried.discard(path := folder(path))
        _queue(path, 0)
    if walks() and ADDON.getSettingBool("wikidata"):
        Thread(target=_walk_queue, daemon=True).start()


def _walk_queue() -> None:
    """
    Walk the queued folders in turn, unless a walk runs; looked at again once done, so
    a folder queued as it ends is walked too. One walked whole, unmarked, or left
    unanswered WALK_RUNS times leaves; one that can't be listed stays.
    """
    while left := [path for path in walks() if path not in _tried]:
        if not _walker.acquire(blocking=False):
            return
        try:
            for path in left:
                _tried.add(path)
                try:
                    unanswered = look_up_folder(path)
                except OSError:
                    log.info(f"art_details → {path} not listed: walked at next start")
                    continue
                # Stopped: by Kodi's exit or the setting it stays, unmarked it leaves.
                if unanswered is None:
                    if not covers(marked(), path):
                        _queue(path, None)
                    continue
                # A picture never answered keeps its folder only WALK_RUNS walks.
                runs = _walks().get(path, 0) + 1
                _queue(path, runs if unanswered and runs < WALK_RUNS else None)
        finally:
            _walker.release()


# Pictures whose served look-up ended unanswered while still wanted, by path, with the
# visit it ended in.
_unanswered: dict[str, str] = {}


def _aside(path: str, live: Callable[[], bool]) -> dict[str, Any] | None:
    """
    A served call's look-up, rechecking before each request that the file is wanted;
    one unanswered while still wanted is noted for the visit (unanswered).
    """

    def still() -> bool:
        return live() and wanted(path)

    found = look_up(path, still)
    # With no visit yet (picture info over a slideshow), none would ever end it.
    if found is None and still() and details.token():
        _unanswered[path] = details.token()
    return found


def unanswered(path: str) -> bool:
    """Whether a picture's look-up ended unanswered this visit: not asked again in it."""
    return _unanswered.get(path) == details.token()


# Look-ups for served calls, one at a time, while the page is open.
ASIDES = Asides(_aside, open_only=True)


"""Artist page"""


def page(kind: str, qid: str) -> tuple[Any, bool]:
    """
    Part of an artist's page as kept, whatever its age: its fields, the biography
    in them, or a rail; and whether all of it is fresh.

    :param kind: painter, or a rail's kind.
    :param qid: The artist's Q-id.
    :return: (answer, fresh), as wikidata.kept gives them.
    """
    found, fresh = wikidata.kept(kind, qid)
    if kind != "painter" or not found:
        return found, fresh
    if not (article := next(iter(found.get("enwiki", [])), "")):
        return found | {"biography": ""}, fresh
    text, known = wikidata.kept("summary", article)
    return found | {"biography": text or ""}, fresh and known


def _ask(key: tuple[str, str], live: Callable[[], bool]) -> Any:
    """
    Fetch part of an artist's page, each request while the setting is on and an
    asker's page open, a busy queue waited out as the look-ups wait (answer); then
    the part as page reads it, so an unchanged one is no news.

    :param key: (kind, Q-id), as page takes them.
    :param live: Whether an asker's page is still open.
    :return: The part, as page gives it; None when stopped.
    """
    kind, qid = key

    def wanted() -> bool:
        return live() and ADDON.getSettingBool("wikidata")

    if not wanted():
        return None
    ask = partial(answer, wanted)
    with suppress(Unanswered), while_live(wanted):
        if kind != "painter":
            ask(wikidata.rail, kind, qid)
        elif found := ask(wikidata.artist, qid):
            # Fetched before the page lands, so its backdrop shows with it; during a
            # 429's hold, left to TILES, which waits it out.
            if found.get("portrait") and wanted() and not busy(commons.NEXT_CALL):
                commons.fetch(found["portrait"][0], TILE)
            if found.get("enwiki"):
                ask(wikidata.summary, found["enwiki"][0])
    # Stopped, None: a drop (Asides), so no closed page is served again and an asker
    # that moved on is owed its list.
    return page(kind, qid)[0] if wanted() else None


# An artist page's look-ups for served calls, one at a time, while the page is open.
PAGES = Asides(_ask, open_only=True)


class Row(NamedTuple):
    """A served call's pictures to fetch, in screen order, and the list showing them."""

    images: tuple[str, ...]
    # The skin's list, whose focus and cursor choose what comes first; "" for none.
    list_id: str = ""

    def focused(self) -> bool:
        """Whether its list has focus now."""
        return bool(self.list_id) and condition(f"Control.HasFocus({self.list_id})")

    def nearest(self) -> list[str]:
        """
        Its pictures, the ones about its list's cursor first while that has focus: a
        step on before a step back.
        """
        if not self.focused():
            return [*self.images]
        at = to_int(infolabel(f"Container({self.list_id}).CurrentItem"), 1) - 1
        steps = (n - at for n in range(len(self.images)))
        ranks = (step if step >= 0 else step * -1.5 for step in steps)
        return [image for _, image in sorted(zip(ranks, self.images))]

    def outranked(self) -> bool:
        """
        Whether another row asked goes first: one with no list (a portrait), then a
        focused list's (its whole row before its first screens), then the oldest asked.
        """

        def rank(row: Row) -> float:
            if not row.list_id:
                return math.inf
            return len(row.images) if row.focused() else 0

        return max([*TILES.asked], key=rank, default=self) != self


def tiles(
    images: list[str],
    asker: Asker | None,
    masked: bool = False,
    first: int | None = None,
    list_id: str = "",
) -> list[str]:
    """
    Pictures' local files, TILE wide, "" for one not fetched yet; a served call's
    missing ones (of the first so many) are fetched aside, served again as they land.

    :param images: Their Commons URLs, as Wikidata gives them, in screen order.
    :param asker: A served call's re-serve; None for a plugin call, which asks nothing.
    :param masked: It masked its wait: told when the turn ends, landed or not (settle).
    :param first: Fetch only so many from the start; None for all.
    :param list_id: The skin's list showing them, for Row; "" for none.
    :return: Each one's file, in order.
    """
    files = [commons.kept(image, TILE) for image in images]
    if asker and not all(files[:first]):
        row = Row(tuple(images[:first]), list_id)
        TILES.ask(row, asker, sum(map(bool, files[:first])), masked)
    return files


def _fetch_tiles(row: Row, live: Callable[[], bool]) -> int | None:
    """
    Fetch a row's pictures not in and not refused lately, nearest first, each while the
    page is open; one a 429 refused is asked again once its hold is waited out. A turn
    ends as a focused list's cursor, neighbours or screen are in, one of them new, at a
    turn's worth (SCREEN, then two), or as another row goes first.

    :param row: The pictures and their list.
    :param live: Whether an asker's page is still open.
    :return: How many of them are in after; None on Kodi's exit.
    """

    def wanted() -> bool:
        return live() and ADDON.getSettingBool("wikidata")

    def news() -> bool:
        # Read after each picture: the cursor may have moved to one this turn fetched.
        order = row.nearest()
        parts = [order[:size] for size in (1, 3, SCREEN)]
        return any(due.isdisjoint(p) and not new.isdisjoint(p) for p in parts)

    landed = sum(bool(commons.kept(image, TILE)) for image in row.images)
    due = {
        image
        for image in row.images
        if not commons.kept(image, TILE) and not commons.refused(image, TILE)
    }
    shown = due.isdisjoint(row.images[:SCREEN])
    turn, new, retried = 2 * SCREEN if shown else SCREEN, set(), set()
    with while_live(wanted):
        while due and len(new) < turn:
            while wanted() and busy(commons.NEXT_CALL):
                if Monitor().waitForAbort(1):
                    return None
            clear = 0 if row.outranked() else 2
            if new and not clear:
                break
            # Two looks in a row, as a row served again is asked anew a moment later.
            while wanted() and clear < 2:
                if Monitor().waitForAbort(1):
                    return None
                clear = 0 if row.outranked() else clear + 1
            if not wanted():
                break
            image = next(image for image in row.nearest() if image in due)
            last = hold(commons.NEXT_CALL)
            commons.fetch(image, TILE)
            if commons.kept(image, TILE):
                due.discard(image)
                new.add(image)
                if row.focused() and news():
                    break
            elif hold(commons.NEXT_CALL) == last:
                due.discard(image)
            elif image in retried:
                # Refused for the rest of the hold, so no serve asks it into one.
                commons.refuse(image, TILE)
                due.discard(image)
            else:
                # A hold began (its 429, or another thread's): asked again after it.
                retried.add(image)
    return landed + len(new)


# Commons fetches for served calls, a turn each. One row fetches at a time and the rest
# wait on their threads (Row.outranked), so there is one for every row a page can ask.
TILES = Asides(_fetch_tiles, workers=8, open_only=True)


def _julian(year: int, month: int, day: int) -> tuple[int, int, int]:
    """A proleptic Gregorian date as the Julian calendar's, by its Julian Day Number."""
    a = (14 - month) // 12
    y, m = year + 4800 - a, month + 12 * a - 3
    jdn = day + (153 * m + 2) // 5 + 365 * y + y // 4 - y // 100 + y // 400 - 32045
    c = jdn + 32082
    y = (4 * c + 3) // 1461
    e = c - 1461 * y // 4
    m = (5 * e + 2) // 153
    return y - 4800 + m // 10, m + 3 - 12 * (m // 10), e - (153 * m + 2) // 5 + 1


def _date(time: str, precision: int, calendar: str = "", limit: int = 14) -> str:
    """
    A Wikidata time to its precision, limit at the finest: day, month and year in
    Kodi's month names; a decade (1600s) or century (17th century, as Wikidata's); BC.
    """
    year, month, day = map(int, re.match(r"(-?\d+)-(\d\d)-(\d\d)", time).groups())
    # The query service gives a Julian date as Gregorian from a day's precision on.
    if calendar == wikidata.JULIAN and precision >= 11:
        year, month, day = _julian(year, month, day)
    # Years are astronomical (0 is 1 BC) from a year's precision on, not coarser.
    bc = 1 - year if precision >= 9 else -year
    era, year = (" BC", bc) if bc > 0 else ("", year)
    precision = min(precision, limit)
    if precision == 7:
        century = -(-year // 100)
        teens = century % 100 in (11, 12, 13)
        text = (
            f"{century}{'th' if teens else _ORDINALS.get(century % 10, 'th')} century"
        )
    elif precision == 8:
        text = f"{year // 10 * 10}s"
    elif precision < 10:
        text = str(year)
    else:
        # Kodi's strings 21 to 32 are January to December.
        name = getLocalizedString(20 + month)
        text = f"{day} {name} {year}" if precision > 10 else f"{name} {year}"
    return text + era


def artist_fields(found: dict[str, Any]) -> dict[str, str]:
    """
    An artist's page as served, one string each: the first NAMES teachers and
    influences named and the rest counted (_more), the first movement likewise, the
    first country's demonym.

    :param found: page's answer for the painter.
    :return: Fields by name; the portrait its Commons URL (for tiles), or "".
    """

    def first(kind: str) -> Any:
        """The kind's first value; "" for none."""
        return next(iter(found.get(kind, [])), "")

    def event(time: str, place: str) -> str:
        """A birth or death: its date to its precision, then its place's label."""
        date = first(time) and _date(*first(time))
        return ", ".join(filter(None, (date, first(place) and first(place)[1])))

    def named(kind: str, names: int) -> dict[str, str]:
        """Its first labels joined, and how many more, each once in Wikidata's order."""
        labels = _labels(found, kind)
        more = str(len(labels[names:]) or "")
        return {kind: ", ".join(labels[:names]), f"{kind}_more": more}

    occupations = dict(found.get("occupation", []))
    occupation = occupations.get(wikidata.PAINTER) or next(
        iter(occupations.values()), ""
    )
    # Limit 9 is Wikidata's year precision: a coarser one gives its decade or century.
    born, died = (
        first(kind) and _date(*first(kind), limit=9) for kind in ("born", "died")
    )
    # Earliest citizenship first; one with no start sorts first.
    countries = {}
    for country, _, name in sorted(found.get("nationality", []), key=itemgetter(1)):
        countries.setdefault(country, []).append(name)
    return {
        "name": first("name"),
        "occupation": occupation[:1].upper() + occupation[1:],
        "life": f"{born}–{died}" if died else born,
        "born": event("born", "birthplace"),
        "died": event("died", "deathplace"),
        **named("teacher", NAMES),
        **named("movement", 1),
        **named("influence", NAMES),
        "nationality": min(
            next(iter(countries.values()), [""]),
            key=lambda name: (not name.endswith(ADJECTIVES), len(name)),
        ),
        "paintings": str(first("paintings") or ""),
        "portrait": first("portrait"),
        "biography": found["biography"],
    }


def artist_bio(found: dict[str, Any]) -> dict[str, list[str]]:
    """
    A painter's Biography line and band from its page, as wikidata_details.bio_band
    takes them: each kind's labels (BIO_KINDS), each once in the page's order.

    :param found: page's answer for the painter.
    :return: member_of, known_for, genre and worked_in's labels.
    """
    return {kind: _labels(found, kind) for kind in BIO_KINDS}


def _labels(found: dict[str, Any], kind: str) -> list[str]:
    """
    A kind's labels from its (Q-id, label) pairs, each once in the page's order:
    Wikidata's, Known for's works (notable and famous) by sitelinks.
    """
    return [*dict.fromkeys(label for _, label in found.get(kind, []))]


"""Saving"""


# Saved width in pixels, a 4K screen's; Commons serves a narrower original whole.
SAVE = 3840
# Longest file name, in UTF-8 bytes, that most file systems and shares take.
NAME_BYTES = 255
# Artist name limit in bytes, leaving the title about 75 and Untitled whole.
ARTIST_BYTES = 150
# English, like the labels in every saved name, as details read the title back from it.
UNTITLED = "Untitled"
# Characters a Windows or SMB file name can't hold.
_UNSAFE = str.maketrans(
    dict.fromkeys(map(chr, range(32)))
    | dict.fromkeys('<>:"?*')
    | dict.fromkeys("\t\n\r", " ")
    | dict.fromkeys("/\\|", "-")
)
# A spaced dash in a saved artist name would end the name when parse reads it back.
_SPACED_DASH = re.compile(r"\s+([-–—])(?:\s+|$)")
# An artist's initials written as one word (JMW Turner).
_INITIALS = re.compile(r"\b[A-Z]{2,3}\b")


def safe(text: str) -> str:
    """
    Text as a file or folder name holds it: unsafe characters out, one space between
    words, no dot or space at its end (Windows drops them).
    """
    return " ".join(text.translate(_UNSAFE).split()).rstrip(". ")


def _cut(text: str, size: int) -> str:
    """Text in at most size UTF-8 bytes, cut at a word unless that loses half of it."""
    if len(text.encode()) <= size:
        return text
    cut = text.encode()[:size].decode(errors="ignore")
    head = cut.rpartition(" ")[0]
    return head if len(head) > len(cut) // 2 else cut


def save_artist(name: str) -> str:
    """
    An artist's name as a saved file's and its folder's: safe, with no quote mark
    parse would drop, nor a dash between spaces, which ends the name in parse; one
    over ARTIST_BYTES cut, at a word.
    """
    # Cleaned whole before the cut measures it, so a name that fits once clean is kept.
    name = _SPACED_DASH.sub(r"\1", safe(_unquote(safe(name))))
    # Cleaned again after the cut, which can end on a quote mark (as save_name's title).
    name = safe(_unquote(_cut(name, ARTIST_BYTES)))
    # Closed up again, as a dropped quote mark or dot can leave a dash at the end.
    return _SPACED_DASH.sub(r"\1", name)


def save_name(artist: str, title: str, year: str, qid: str) -> str:
    """
    A work's file name, without extension, as parse reads it back: "Artist - 'Title'
    (Year)", made safe, with no quote mark parse would drop; a title too long for
    NAME_BYTES with " [Q-id].jpg" (tagged's) cut at a word.

    :param artist: The artist's name.
    :param title: The work's title; one made safe to nothing is UNTITLED.
    :param year: Its first inception year; "" for none, and no "(Year)".
    :param qid: Its Wikidata id, room kept for it.
    :return: The name.
    """
    artist, year = save_artist(artist), f" ({year})" if year else ""
    room = NAME_BYTES - len(f"{artist} - ''{year} [{qid}].jpg".encode())
    title = _cut(_unquote(safe(title)) or UNTITLED, room)
    # Cleaned again, as a cut or a dropped quote mark can leave an edge safe drops.
    return f"{artist} - '{_unquote(safe(title)) or UNTITLED}'{year}"


def tagged(name: str, qid: str) -> str:
    """A saved name with its Q-id at the end, where details.json can't take the id."""
    return f"{name} [{qid}]"


# Words that end a name after the surname, as words() reads them.
_SUFFIXES = frozenset(("elder", "younger", "jr", "sr"))


def _named(name: str, artist: str) -> bool:
    """
    Whether a name (a folder's, or a file's artist) is an artist's: the whole name or
    as a save cuts it, its last words (Munch, Van Gogh; the Elder dropped), or its
    words in another order; JMW is J. M. W. too.
    """
    if _INITIALS.search(name + " " + artist):
        spaced = [_INITIALS.sub(lambda m: " ".join(m[0]), n) for n in (name, artist)]
        if _named(*spaced):
            return True
    mine, names = words(name), (words(artist), words(save_artist(artist)))
    # "Bruegel" is Pieter Bruegel the Elder's folder too.
    names += tuple(n[:-1] for n in names if n[-1:] and n[-1] in _SUFFIXES)
    return bool(mine) and any(
        theirs[-len(mine) :] == mine or sorted(theirs) == sorted(mine)
        for theirs in names
    )


def save_folder(picture: str, artist: str) -> str:
    """
    Where Save to Pictures saves a work: the folder of the picture its page was opened
    from; when that folder is named for that picture's own artist (a folder per
    artist), the work's artist's folder beside it, a new one if none is named so.

    :param picture: The picture the artist page was opened from.
    :param artist: The work's artist's name.
    :return: The folder's path, ending in its separator.
    """
    directory = picture[: max(picture.rfind("/"), picture.rfind("\\")) + 1]
    head = directory[:-1]
    cut = max(head.rfind("/"), head.rfind("\\")) + 1
    parent, own = head[:cut], head[cut:]
    name, found = parse(picture), verdict(picture) or {}
    painters = (name.artist if name else "", found.get("artist", ""))
    if not any(_named(own, painter) for painter in painters):
        return directory
    named = (sub for sub in xbmcvfs.listdir(parent)[0] if _named(sub, artist))
    return folder(parent + next(named, save_artist(artist)))


def gallery_work(artist: str, qid: str) -> tuple[str, str, str, str] | None:
    """
    A work on an artist's gallery rail as it saves: the kept answers, whatever their
    age (the page showed them), asked only when none is kept. A work with no English
    label is UNTITLED; its Q-id still tells it apart (save_work).

    :param artist: The artist's Q-id.
    :param qid: The work's Q-id.
    :return: Artist, title, year ("" for none) and the picture SAVE wide; None for none.
    """
    page, rail = (wikidata.kept(kind, artist)[0] for kind in ("painter", "gallery"))
    page = wikidata.artist(artist) if page is None else page
    rail = wikidata.rail("gallery", artist) if rail is None else rail
    found = next((row for row in rail or [] if row[0] == qid), None)
    if not (found and (name := next(iter((page or {}).get("name", [])), ""))):
        return None
    _, title, image, year = found
    return name, title or UNTITLED, year, commons.url(image, SAVE)


def save_path(directory: str, name: str, qid: str = "") -> str | None:
    """
    Where a work saves, its folder made first, so a share offline or a folder that
    can't be made fails before anything is fetched; with qid, a JPEG there given its
    Q-id (details.json's, or [Q-id] ending its name), under any title, is the work
    too, and a name another work has (two Untitled) is taken with the id (tagged).

    :param directory: The folder's path.
    :param name: The file's name, without extension.
    :param qid: The work's Q-id; "" tests the name alone.
    :return: The file's path; None when the file, or the work, is already there.
    :raises Unwritable: When the folder isn't there after making it.
    """
    directory = folder(directory)
    # With its trailing separator, exists tests a folder, past Kodi's cached listings:
    # mkdirs trusts them and, when they miss it, walks a share from its root.
    if not xbmcvfs.exists(directory):
        xbmcvfs.mkdirs(directory)
        if not xbmcvfs.exists(directory):
            raise Unwritable(f"no folder: {directory}")
    if qid and any(
        file.lower().endswith(".jpg")
        and (
            details.entry(directory + file).get("qid") == qid
            or (named := _QID.search(file[:-4]))
            and named[1].upper() == qid
        )
        for file in xbmcvfs.listdir(directory)[1]
    ):
        return None
    names = (name, tagged(name, qid)) if qid else (name,)
    return next(
        (path for n in names if not xbmcvfs.exists(path := f"{directory}{n}.jpg")),
        None,
    )


class Unwritable(OSError):
    """A folder that can't be made, or a file in it that can't be written."""


def save_work(
    fetch: Callable[[], bytes], directory: str, name: str, qid: str, any_title: bool
) -> tuple[str, bool] | None:
    """
    Save a work's picture into a folder: save_path, its Q-id written into the folder's
    details.json (details.write_qid), then save, fetched only then. Where details.json
    can't take the id, the id ends the file's name instead (tagged).

    :param fetch: The picture's JPEG bytes, as picture fetches them.
    :param directory: The folder's path.
    :param name: The file's name, without extension.
    :param qid: The work's Q-id.
    :param any_title: The work under any title is there too (save_path's qid).
    :return: (path, details.json took the id); None when it, or the work, is there.
    :raises Unwritable: When the folder can't be made or the file can't be written.
    """
    path = save_path(directory, name, qid if any_title else "")
    written = bool(path) and details.write_qid(path, qid)
    # A name save_path tagged already holds the id.
    if path and not written and f"[{qid}]" not in path:
        path = save_path(directory, tagged(name, qid))
    return (path, written) if path and save(fetch(), path) else None


def picture(url: str) -> bytes:
    """
    A picture fetched as a JPEG's bytes: one in another format converted (Commons
    serves a narrower picture whole).

    :param url: The picture's URL.
    :return: The JPEG's bytes.
    """
    return commons.jpeg(http.get_bytes(url))


def save(body: bytes, path: str) -> bool:
    """
    Write a JPEG through a part file of this save's own beside it, named by a token so
    its name is short, renamed in only while the path is free.

    :param body: The JPEG's bytes.
    :param path: The file to save, from save_path.
    :return: False when a file took the path meanwhile (another press's save).
    :raises Unwritable: When the part file can't be written or renamed.
    """
    folder_end = max(path.rfind("/"), path.rfind("\\")) + 1
    part = f"{path[:folder_end]}{token_hex(4)}.part"
    try:
        with xbmcvfs.File(part, "wb") as file:
            if not file.write(body):
                raise Unwritable(f"not written: {part}")
        if xbmcvfs.exists(path):
            xbmcvfs.delete(part)
            return False
        if not xbmcvfs.rename(part, path):
            raise Unwritable(f"not renamed: {part}")
    except BaseException:
        # Only this save's own part file, so a torn file never takes the path.
        xbmcvfs.delete(part)
        raise
    return True


# How many artists the artist page's Back steps through.
ARTIST_HISTORY = 10


def step_artist(prop: str, qid: str = "", ring: str = "") -> None:
    """
    The service's step of the skin's artist page, so quick presses queue: qid goes in
    prop and the one shown joins the Back history in prop_back; no qid steps back.
    Then the skin's ring, if it passes one.

    :param prop: The Home property the page reads its artist's Q-id from.
    :param qid: The artist to show; none for the one before.
    :param ring: A served ring to send once it is set (serve.md), with no is.
    """
    shown, trail = home().getProperty(prop), home().getProperty(f"{prop}_back").split()
    if qid == shown or not (qid or trail):
        return
    # A first artist, set this way, has none before it.
    if qid and shown:
        trail = [*trail, shown][-ARTIST_HISTORY:]
    elif not qid:
        qid = trail.pop()
    window_property(f"{prop}_back", value=" ".join(trail))
    window_property(prop, value=qid)
    if ring:
        from resources.lib.service.serve import ring as send

        send(ring)
