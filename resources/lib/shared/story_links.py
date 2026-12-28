# author: realcopacetic

"""
Which library films and shows share a place, subject, universe or award, by Wikidata's
ids, kept for the whole library so a story band's chip can list them. Called by
plugin/areas (metadata's story_paths, credits' story_titles) and service/monitor.py.
"""

import time
from collections import defaultdict
from itertools import islice
from typing import Any, Callable, Iterable, Iterator
from urllib.parse import quote, urlencode

from resources.lib.apis import wikidata
from resources.lib.apis.cache import DAY, TTL_DOWN, Asides
from resources.lib.library.library import fetch_raw
from resources.lib.shared.sqlite import ApiCacheHandler, StoryLinksHandler
from resources.lib.shared.utilities import ADDON_ID
from resources.lib.shared.wikidata_details import (
    TMDB,
    Unanswered,
    answer,
    award_families,
    family_key,
    wanted,
)

# api_cache row: fresh while the links match the library (the service drops it on a
# change), for a day as another device can share it; TTL_DOWN after a refusal.
CHECKED = "wikidata:linked"
# api_cache row: each media's library titles, {dbid: [id, title]}, and when each id was
# last asked about.
TITLES = "wikidata:linked:titles"
METHODS = {"movie": "VideoLibrary.GetMovies", "tvshow": "VideoLibrary.GetTVShows"}
# The kind of link a story band column's chips are; the period in Set in is a subject.
KINDS = {
    "set_in": "set",
    "about": "about",
    "universe": "universe",
    "filmed_in": "filmed",
    "awards": "award",
}


def _ids(row: dict[str, Any]) -> tuple[str, str]:
    """A library row's TMDb and IMDb ids, "" for none."""
    uniqueid = row.get("uniqueid", {})
    return uniqueid.get("tmdb", ""), uniqueid.get("imdb", "")


def checked() -> bool:
    """Whether the links are up to date with the library."""
    return bool((row := ApiCacheHandler().get(CHECKED)) and row[1])


def _ask(
    media: str, batch: dict[str, tuple[str, str]], live: Callable[[], bool]
) -> dict[str, set[tuple[str, str]]]:
    """
    Titles' links, by TMDb id, then by IMDb id for those it finds none for; raises
    Unanswered.

    :param media: movie or tvshow.
    :param batch: Each title's TMDb and IMDb ids, by the id the links keep.
    :param live: Tested before each request; False stops the look-up.
    :return: Each title's (kind, value) pairs, empty for none.
    """
    cache, found = ApiCacheHandler(), {uid: set() for uid in batch}
    for n, prop in enumerate((TMDB[media], "P345")):
        asked = {ids[n]: uid for uid, ids in batch.items() if ids[n] and not found[uid]}
        if not asked:
            continue
        for value, pairs in answer(live, wikidata.story, prop, [*asked]).items():
            found[asked[value]] = {
                (kind, _award(name) if kind == "award" else name)
                for kind, name in pairs
            }
        # The links keep it from here.
        cache.drop(wikidata.story_key(prop, [*asked]))
    return found


def _award(name: str) -> str:
    """An award's family as the links keep it."""
    return family_key(award_families([name])[0])


def sync(live: Callable[[], bool]) -> bool | None:
    """
    Match the links to the library: titles added since, or last asked over a month
    ago, are asked about in batches, each kept as it lands; those gone are dropped.

    :param live: Tested before each request; False stops it, to go on next time.
    :return: True for any change; None for none, or stopped before one.
    """
    cache, links = ApiCacheHandler(), StoryLinksHandler()
    kept = (cache.get(TITLES) or (None,))[0] or {}
    if not kept:
        # The first look, or the answers were cleared.
        links.clear_all()
        cache.put(TITLES, kept, wikidata.TTL_HIT)
    # The service drops it if the library changes meanwhile: then it stays unchecked.
    cache.put(CHECKED, None, 0)
    changed, stale = False, time.time() - wikidata.TTL_HIT
    for media, method in METHODS.items():
        rows = fetch_raw(
            method, media, [], None, "story_links", properties=["title", "uniqueid"]
        )
        # A library out of reach reads as empty too, so keep what there is.
        if not rows:
            continue
        # The cache was cleared meanwhile, here or below: the next look starts again.
        if not cache.get(TITLES):
            return True
        rows = [(row, ids) for row in rows if any(ids := _ids(row))]
        titles = {tmdb or imdb: (tmdb, imdb) for _, (tmdb, imdb) in rows}
        old = kept.get(media, {}).get("asked", {})
        asked = {uid: when for uid, when in old.items() if uid in titles}
        kept[media] = {
            "titles": {
                str(row[f"{media}id"]): [tmdb or imdb, row["title"]]
                for row, (tmdb, imdb) in rows
            },
            "asked": asked,
        }
        for batch in _batches(old.keys() - titles.keys()):
            links.put(media, dict.fromkeys(batch, ()))
            changed = True
        # Kept before any refusal, or each look would find the same ones gone.
        cache.put(TITLES, kept, wikidata.TTL_HIT)
        for batch in _batches(u for u in titles if asked.get(u, 0) < stale):
            try:
                found = _ask(media, {uid: titles[uid] for uid in batch}, live)
            except Unanswered:
                if cache.get(CHECKED):
                    cache.put(CHECKED, None, TTL_DOWN)
                return changed or None
            if not cache.get(TITLES):
                return True
            links.put(media, found)
            asked |= dict.fromkeys(batch, int(time.time()))
            cache.put(TITLES, kept, wikidata.TTL_HIT)
            changed = True
    if cache.get(CHECKED):
        cache.put(CHECKED, True, DAY)
    return changed or None


def _batches(uids: Iterable[str]) -> Iterator[list[str]]:
    """Ids in lots a query takes (STORY_IDS)."""
    uids = iter(uids)
    while batch := [*islice(uids, wikidata.STORY_IDS)]:
        yield batch


# One look over the library at a time, on past the page that asked for it.
ASIDES = Asides(lambda key, live: sync(wanted))


def paths(key: tuple[str, ...], found: dict[str, Any]) -> dict[str, dict[str, str]]:
    """
    The listings an item's story values open: those another library title shares.

    :param key: The item's details key (wikidata_details.kept).
    :param found: Its kept details.
    :return: By kind (KINDS), each value's story_titles path by its label.
    """
    media, tmdb, imdb = key
    named = found.get("links", {}) | {
        "award": {
            name: family_key(name) for name in award_families(found.get("awards", []))
        }
    }
    pairs = {(kind, v) for kind, values in named.items() for v in values.values()}
    shared = StoryLinksHandler().shared(media, tmdb or imdb, pairs)
    opened = defaultdict(dict)
    for kind, values in named.items():
        for label, value in values.items():
            if (kind, value) in shared:
                query = {"info": "story_titles", "kind": kind, "value": value}
                query = urlencode(query | {"label": label}, quote_via=quote)
                opened[kind][label] = f"plugin://{ADDON_ID}/?{query}"
    return dict(opened)


def titles(kind: str, value: str) -> dict[str, dict[int, str]]:
    """
    The library's titles that share a value.

    :param kind: set, about, filmed, universe or award.
    :param value: Its Q-id, or an award family's key.
    :return: By media (movie, tvshow), each title by its library id.
    """
    kept = (ApiCacheHandler().get(TITLES) or (None,))[0] or {}
    shared = StoryLinksHandler().titles(kind, value)
    return {
        media: {
            int(dbid): title
            for dbid, (uid, title) in rows["titles"].items()
            if (media, uid) in shared
        }
        for media, rows in kept.items()
    }
