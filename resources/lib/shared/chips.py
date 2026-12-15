# author: realcopacetic

"""
The info screen's chips: the names two chips hold, a row's fit and each chip's start,
and each genre's listing in the item's library (genre ids cached to a scan's end).
Called by plugin/areas/metadata.py and DataHandler; service/monitor.py drops the
genre ids.
"""

from __future__ import annotations

from itertools import accumulate
from typing import Callable

from resources.lib.apis.cache import cached
from resources.lib.shared.utilities import json_call, xsp_path

# The VideoLibrary.GetGenres type of each type's genres; "" for the music library.
GENRE_LIBRARIES = {
    "movie": "movie",
    "set": "movie",
    "tvshow": "tvshow",
    "season": "tvshow",
    "episode": "tvshow",
    "musicvideo": "musicvideo",
    "album": "",
    "artist": "",
    "song": "",
}
# library_genres' cache key; the service drops it at a scan's end.
GENRE_IDS = "library:genres"
# Seconds: a scan on another device sharing the library sends no notice here.
GENRE_IDS_TTL = 3600


def chip_names(names: list[str], budget: int, key: str) -> dict[str, str]:
    """
    Two chips while both names and the second's " +N" fit budget characters, else
    one; {key}_more counts the rest, for a chip's "+N" (empty for none).

    :param names: The names (genres, moods), in order.
    :param budget: Characters the two chips' labels may hold together.
    :param key: The properties' prefix, e.g. "genre".
    :return: {key}_first, {key}_second (two chips only) and {key}_more; {} for none.
    """
    if not names:
        return {}
    first, *rest = names
    if rest:
        more = len(rest) - 1
        if len(first) + len(rest[0]) + (more and len(f" +{more}")) <= budget:
            return {
                f"{key}_first": first,
                f"{key}_second": rest[0],
                f"{key}_more": str(more or ""),
            }
    return {f"{key}_first": first, f"{key}_more": str(len(rest) or "")}


def chip_shifts(
    key: str, labels: list[str], chip: Callable[[str], float], gap: float
) -> dict[str, str]:
    """
    Each chip's start in a row, from the first's, as {key}_{n}_shift_b{bit} for its
    set bits, so a skin can slide the row by powers of two to any chip's start.

    :param key: The row's property prefix, e.g. "genre".
    :param labels: The chips' labels, in order.
    :param chip: A chip's width.
    :param gap: The gap between two chips.
    :return: The properties.
    """
    starts = accumulate((chip(label) + gap for label in labels), initial=0)
    return {
        f"{key}_{n}_shift_b{bit}": "1"
        for n, start in zip(range(1, len(labels) + 1), map(round, starts))
        for bit in range(start.bit_length())
        if start >> bit & 1
    }


def fit_chips(
    labels: list[str], width: Callable[[str], float], row: float, gap: float
) -> list[str]:
    """
    The chips a row holds, from the first: one too wide for the room left is left
    out whole, and the next one tried, so no chip is cut at the row's end.

    :param labels: The chips' labels, empty ones left out.
    :param width: A chip's drawn width for its label.
    :param row: The row's width.
    :param gap: The grouplist's itemgap.
    :return: The labels that fit.
    """
    used, kept = -gap, []
    for label in labels:
        if (wider := used + gap + width(label)) <= row:
            used = wider
            kept.append(label)
    return kept


def genre_paths(dbtype: str, names: list[str]) -> dict[str, str]:
    """
    Each genre's listing in the item's library, as genre_{n}_path: its genre node, or
    for one not a library genre (an artist's own), the items of the item's type with
    a genre holding it (ASCII only: SQLite's LIKE folds no other case).

    :param dbtype: The item's type; one GENRE_LIBRARIES lacks has none.
    :param names: The genres, in order (genre_1 …).
    :return: The properties; none for a genre no library genre holds.
    """
    if (kind := GENRE_LIBRARIES.get(dbtype)) is None:
        return {}
    ids = library_genres(kind)
    root, listing, items = (
        (f"videodb://{kind}s/genres", f"videodb://{kind}s/titles/", f"{kind}s")
        if kind
        else ("musicdb://genres", f"musicdb://{dbtype}s/", f"{dbtype}s")
    )
    paths = {}
    for n, name in enumerate(names, 1):
        if (key := name.casefold()) in ids:
            paths[f"genre_{n}_path"] = f"{root}/{ids[key]}/"
        elif key.isascii() and any(key in genre for genre in ids):
            rule = {"field": "genre", "operator": "contains", "value": [name]}
            paths[f"genre_{n}_path"] = xsp_path(listing, [rule], type=items)
    return paths


def library_genres(kind: str) -> dict[str, int]:
    """
    A library's genre ids by name in lower case, cached an hour or to a scan's or
    clean's end, or a video refresh of its library: VideoLibrary.GetGenres of a type,
    or AudioLibrary.GetGenres for "".

    :param kind: movie, tvshow or musicvideo; "" for music.
    :return: The ids; {} for none, or a first read that failed.
    """

    def fetch() -> dict[str, int]:
        method = "VideoLibrary.GetGenres" if kind else "AudioLibrary.GetGenres"
        params = {"type": kind} if kind else None
        rows = json_call(method, params=params, parent="genre_paths")["result"]
        return {row["label"].casefold(): row["genreid"] for row in rows["genres"]}

    ttl = (GENRE_IDS_TTL, GENRE_IDS_TTL)
    return cached(f"{GENRE_IDS}:{kind or 'music'}", fetch, ttl) or {}
