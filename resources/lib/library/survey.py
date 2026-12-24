# author: realcopacetic

"""
A survey of Kodi's library: how much there is, how much of it has artwork, how it
splits by genre, and which titles are short of a picture or a description. Counts
are exact; the rest is read from the newest titles only, so a huge library costs no
more than a small one. For script/tailor.py to lay a skin's Home out by.
"""

import re
from collections import Counter

from resources.lib.shared.utilities import json_call

# Titles read per library: Kodi makes three queries a title for its art.
SAMPLE = 400
ART = ("poster", "fanart", "clearlogo")
# Genre sizes worth a count: enough for a tab (5), enough for a random genre row (10).
GENRE_SIZES = (5, 10)
# A title Kodi took from the file's name: release words, dots or underscores for spaces.
UNMATCHED = re.compile(
    r"\b(2160p|1080p|720p|480p|blu-?ray|web-?(dl|rip)|hdtv|dvdrip|x26[45]|h\.?26[45])\b"
    r"|^\S+[._]\S+[._]\S+$",
    re.IGNORECASE,
)
NEWEST = {"method": "dateadded", "order": "descending"}
STARTED = {"field": "inprogress", "operator": "true", "value": ""}
LIBRARIES = {
    "movies": (
        "VideoLibrary.GetMovies",
        ["art", "genre", "playcount", "plot", "title", "set"],
    ),
    "tvshows": (
        "VideoLibrary.GetTVShows",
        ["art", "genre", "plot", "title", "episode", "watchedepisodes"],
    ),
    "sets": ("VideoLibrary.GetMovieSets", ["art"]),
}
TOTALS = {
    "albums": ("AudioLibrary.GetAlbums", None),
    "artists": ("AudioLibrary.GetArtists", None),
    "songs": ("AudioLibrary.GetSongs", None),
    "episodes": ("VideoLibrary.GetEpisodes", None),
    "movies_started": ("VideoLibrary.GetMovies", STARTED),
    "tvshows_started": ("VideoLibrary.GetTVShows", STARTED),
}


def _newest(key: str) -> tuple[list[dict], int]:
    """
    A library's newest titles, and how many it holds in all.

    :param key: A LIBRARIES key, also the result's list name.
    :return: (up to SAMPLE titles, the library's total).
    """
    method, properties = LIBRARIES[key]
    result = json_call(
        method, properties=properties, sort=NEWEST, limit=SAMPLE, parent="survey"
    ).get("result", {})
    return result.get(key, []), result.get("limits", {}).get("total", 0)


def total(method: str, query_filter: dict | None = None) -> int:
    """
    How many items a list holds, reading one of them.

    :param method: JSON-RPC method, e.g. AudioLibrary.GetAlbums.
    :param query_filter: Kodi's filter object, to count only what matches.
    :return: The list's total; 0 when Kodi gives none.
    """
    result = json_call(method, query_filter=query_filter, limit=1, parent="survey").get(
        "result", {}
    )
    return result.get("limits", {}).get("total", 0)


def _share(part: int, whole: int) -> int:
    return round(100 * part / whole) if whole else 0


def _survey_videos(key: str, facts: dict[str, int]) -> list[int]:
    """
    Count one video library into ``facts`` (``movies``, ``movies_fanart`` …).

    :param key: movies or tvshows.
    :param facts: Facts so far, added to in place.
    :return: Ids of the newest titles with no poster, no fanart or no plot.
    """
    items, facts[key] = _newest(key)
    counts, genres, sets, gaps = Counter(), Counter(), Counter(), []
    for item in items:
        art = item.get("art", {})
        counts.update(kind for kind in ART if art.get(kind))
        genres.update(item.get("genre", []))
        sets[item.get("set", "")] += 1
        counts["watched"] += bool(
            item.get("playcount")
            or (item.get("episode") and item.get("watchedepisodes") == item["episode"])
        )
        unmatched = bool(UNMATCHED.search(item.get("title", "")))
        counts["unmatched"] += unmatched
        if unmatched or not (art.get("poster") and art.get("fanart") and item["plot"]):
            gaps.append(item[f"{key[:-1]}id"])
    for kind in (*ART, "watched"):
        facts[f"{key}_{kind}"] = _share(counts[kind], len(items))
    facts[f"{key}_unmatched"] = counts["unmatched"]
    facts[f"{key}_genre_largest"] = max(genres.values(), default=0)
    for size in GENRE_SIZES:
        facts[f"{key}_genres_{size}"] = sum(n >= size for n in genres.values())
    if key == "movies":
        del sets[""]
        facts["sets"] = sum(n > 1 for n in sets.values())
    return gaps


def survey(counts: dict[str, dict] | None = None) -> tuple[dict[str, int], dict]:
    """
    Count the library, reading the newest titles of each kind.

    :param counts: A skin's own counts, name → ``{"method", "filter"}``.
    :return: (facts by name, ids of titles with gaps by library key).
    """
    facts = {}
    gaps = {key: _survey_videos(key, facts) for key in ("movies", "tvshows")}
    sets = _newest("sets")[0]
    facts["sets_poster"] = _share(
        sum(bool(s["art"].get("poster")) for s in sets), len(sets)
    )
    for name, (method, query_filter) in TOTALS.items():
        facts[name] = total(method, query_filter)
    for name, spec in (counts or {}).items():
        facts[name] = total(spec["method"], spec.get("filter"))
    facts["gaps"] = sum(len(ids) for ids in gaps.values())
    facts["library"] = sum(facts[key] for key in ("movies", "tvshows", "albums"))
    return facts, gaps
