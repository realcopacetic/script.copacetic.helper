# author: realcopacetic

"""
Video library reads for the plugin: JSON-RPC fetches with filters and seeded random
order built into directory items, genre picks, and role credits. Used by the
handlers, library/music.py and the roll_seed action.
"""

import json
import random
from collections import Counter
from functools import partial, wraps
from hashlib import blake2b
from operator import itemgetter
from typing import Any, Callable, Iterable

from resources.lib.library.json_map import JSON_PROPERTIES, json_to_canonical
from resources.lib.library.setter import TagApplier, apply_videoinfotag, set_items
from resources.lib.plugin.registry import LOG_TAG
from resources.lib.shared import logger as log
from resources.lib.shared.utilities import ADDON, json_call, set_plugincontent

DirectoryItem = tuple[str, Any, bool]


def title_filter(titles: Iterable[str], field: str = "title") -> dict[str, Any]:
    """
    Build an any-of exact-match filter rule from a collection of titles.
    De-duplicates and drops empty values.

    :param titles: Titles to match.
    :param field: Filter field name ("title", or "tvshow" for episode queries).
    :return: Filter rule dict.
    """
    return {
        "field": field,
        "operator": "is",
        "value": sorted({t for t in titles if t}),
    }


def folder_rules(folders: str, mode: str) -> list[dict[str, Any]]:
    """
    A path rule from folders (fragments split on ";"): items under any of them, or
    with mode "hide", under none.

    :param folders: Path fragments, e.g. "/kids/;/kids movies/"; empty for none.
    :param mode: "hide" to leave those folders out; anything else keeps only them.
    :return: The rule in a list, ready to AND; [] without folders.
    """
    if not (values := [f.strip() for f in folders.split(";") if f.strip()]):
        return []
    operator = "doesnotcontain" if mode == "hide" else "contains"
    return [{"field": "path", "operator": operator, "value": values}]


def fetch_raw(
    method: str,
    media_type: str,
    filters: list[dict[str, Any]],
    sort: dict[str, Any] | None,
    parent: str,
    params: dict[str, Any] | None = None,
    limit: int | None = None,
    properties: list[str] | None = None,
) -> list[dict[str, Any]]:
    """
    Fetch raw JSON-RPC library items.

    :param method: JSON-RPC method (e.g. "VideoLibrary.GetMovies").
    :param media_type: Logical content type (e.g. "movie", "episode").
    :param filters: List of filter dicts to AND together; empty for no filter.
    :param sort: Sort specification for JSON-RPC; None for server default order.
    :param parent: Parent name for logging.
    :param params: Optional extra params to pass to JSON-RPC.
    :param limit: Optional maximum number of items to fetch.
    :param properties: Property-list override; None selects the full JSON_PROPERTIES set.
    :return: List of raw item dicts.
    """
    if properties is None:
        properties = JSON_PROPERTIES.get(media_type)
        if properties is None:
            raise ValueError(f"fetch_raw: unknown media_type {media_type!r}")

    q = json_call(
        method,
        properties=properties,
        sort=sort,
        # An "and" filter needs at least one rule.
        query_filter={"and": filters} if filters else None,
        params=params,
        limit=limit,
        parent=parent,
    )
    return q.get("result", {}).get(f"{media_type}s", []) or []


def screen_rows(works: list[list], parent: str) -> list[tuple[str, str, int, int]]:
    """
    The library films and shows among an item's Wikidata screen works, by their TMDb
    and IMDb ids alone: each once, under its first role of music, about, cast.

    :param works: wikidata.screen's rows: [role, type ("" for either), id kind, id].
    :param parent: Caller name for logging.
    :return: (role, movie or tvshow, library id, year), a role's newest first.
    """
    order, found = ("music", "about", "cast"), []
    for type, method in (("movie", "Movies"), ("tvshow", "TVShows")):
        wanted = {}
        for role, of, kind, value in works:
            if of in (type, ""):
                first = wanted.get((kind, value), role)
                wanted[kind, value] = min(first, role, key=order.index)
        if not wanted:
            continue
        # JSON-RPC has no uniqueid filter: read every id.
        rows = fetch_raw(
            f"VideoLibrary.Get{method}",
            type,
            [],
            None,
            parent,
            properties=["uniqueid", "year"],
        )
        for row in rows:
            roles = [
                wanted[pair]
                for pair in row.get("uniqueid", {}).items()
                if pair in wanted
            ]
            if roles:
                role = min(roles, key=order.index)
                found.append((role, type, row[f"{type}id"], row["year"]))
    return sorted(found, key=lambda row: (order.index(row[0]), -row[3]))


def seeded_sort(
    items: Iterable[Any], seed: str, *pool: Any, key: Callable[[Any], Any] = str
) -> list[Any]:
    """
    Items ranked by a hash of seed, pool and key(item): one fixed order per seed
    and pool, in which an item added or removed moves no other.

    :param items: Items to rank.
    :param seed: Order seed; empty for a fresh order.
    :param pool: What chose the items, so each pool gets its own order.
    :param key: An item's stable identity.
    :return: The items in the seeded order.
    """
    salt = json.dumps([seed or random.getrandbits(64), *pool], sort_keys=True)
    return sorted(
        items, key=lambda item: blake2b(f"{salt}:{key(item)}".encode()).digest()
    )


def video_genre_sizes(
    method: str, media_type: str, parent: str, filters: list[dict[str, Any]]
) -> Counter:
    """
    Items per genre of a video type, from one read of the tables Kodi's genre rule
    reads.

    :param method: JSON-RPC list method (e.g. "VideoLibrary.GetMovies").
    :param media_type: movie or tvshow.
    :param parent: Caller name for logging.
    :param filters: Rules the counted items match, ANDed; [] for all.
    :return: Item count per genre name.
    """
    rows = fetch_raw(method, media_type, filters, None, parent, properties=["genre"])
    return Counter(genre for row in rows for genre in row["genre"])


def seeded_genres(sizes: Counter, least: int, seed: str, media_type: str) -> list[str]:
    """
    The genres holding least items or more, in the seed's order for media_type.

    :param sizes: Item count per genre name.
    :param least: Fewest items a genre must hold.
    :param seed: Order seed; empty for a fresh order.
    :param media_type: The genres' type, so each type gets its own order.
    :return: Genre names in the seeded order.
    """
    return seeded_sort(
        (genre for genre, size in sizes.items() if size >= least), seed, media_type
    )


def random_rows(
    fetch: Callable[..., list[dict[str, Any]]],
    filters: list[dict[str, Any]],
    keys: tuple[str, str],
    seed: str,
    limit: int | None,
    properties: list[str] | None = None,
) -> list[dict[str, Any]]:
    """
    Rows matching filters, ranked by a hash of seed, pool (keys, filters) and id, so
    each pool has its own order and a title added or removed moves no other: an id
    and label pool cut to limit, then one details fetch of the slice by name.

    :param fetch: Called as fetch(filters, properties=...) for a list of row dicts.
    :param filters: Filter rules, ANDed.
    :param keys: The rows' id key and the filter field that matches their label.
    :param seed: Order seed; empty for a fresh order.
    :param limit: Most rows; None for all.
    :param properties: Details for the slice; None for fetch's default set.
    :return: Rows in the seeded order.
    """
    id_key, name_field = keys
    pool = seeded_sort(
        fetch(filters, properties=[]), seed, keys, filters, key=itemgetter(id_key)
    )
    if not (picked := pool[:limit]):
        return []
    order = {row[id_key]: i for i, row in enumerate(picked)}
    names = title_filter((row["label"] for row in picked), name_field)
    rows = fetch([names], properties=properties)
    return sorted(
        (row for row in rows if row[id_key] in order), key=lambda r: order[r[id_key]]
    )


def build_items(
    raw_items: list[dict[str, Any]],
    media_type: str,
    tag_applier: TagApplier | None,
) -> list[DirectoryItem]:
    """
    Canonicalise raw library dicts and build directory ListItems.

    :param raw_items: Raw JSON-RPC item dicts.
    :param media_type: Logical content type for canonicalisation.
    :param tag_applier: Optional tag-applier for the VideoInfoTag.
    :return: List of (file, xbmcgui.ListItem, isFolder) tuples.
    """
    canonical_items = [json_to_canonical(raw, media_type) for raw in raw_items]
    return set_items(
        canonical_items,
        media_type=media_type,
        tag_applier=tag_applier,
    )


def fetch_and_add(
    method: str,
    media_type: str,
    filters: list[dict[str, Any]],
    sort: dict[str, Any],
    parent: str,
    tag_applier: TagApplier | None,
    params: dict[str, Any] | None = None,
    limit: int | None = None,
    postprocess: Callable[[list[dict[str, Any]]], None] | None = None,
    properties: list[str] | None = None,
) -> list[DirectoryItem]:
    """
    Fetch JSON-RPC library items and build canonical ListItems.

    :param method: JSON-RPC method (e.g. "VideoLibrary.GetMovies").
    :param media_type: Logical content type (e.g. "movie", "episode").
    :param filters: List of filter dicts to AND together.
    :param sort: Sort specification for JSON-RPC.
    :param parent: Parent name for logging.
    :param tag_applier: Optional tag-applier for the VideoInfoTag.
    :param params: Optional extra params to pass to JSON-RPC.
    :param limit: Optional maximum number of items to fetch.
    :param postprocess: Optional in-place mutator for the raw item list.
    :param properties: Optional property-list override; defaults to JSON_PROPERTIES.
    :return: List of (file, xbmcgui.ListItem, isFolder) tuples.
    """
    items = fetch_raw(
        method,
        media_type,
        filters,
        sort=sort,
        parent=parent,
        params=params,
        limit=limit,
        properties=properties,
    )
    if not items:
        log.debug(f"{LOG_TAG} → {parent}: No {media_type}s found.")
        return []

    if postprocess is not None:
        postprocess(items)

    return build_items(items, media_type, tag_applier)


def enrich_with_tvshow(episodes: list[dict[str, Any]], parent: str) -> None:
    """
    Enrich episodes with studio/mpaa from their parent TV show.
    Required because these fields are not in the Video.Fields.Episode enum.
    Uses a single title-filtered GetTVShows.

    :param episodes: Episode dicts to enrich (in place).
    :param parent: Parent name for logging.
    """

    wanted = {ep["tvshowid"] for ep in episodes if ep.get("tvshowid")}
    if not wanted:
        return

    rule = title_filter(ep.get("showtitle", "") for ep in episodes)
    q = json_call(
        "VideoLibrary.GetTVShows",
        properties=["studio", "mpaa"],
        query_filter={"and": [rule]} if rule["value"] else None,
        parent=parent,
    )
    meta = {
        s["tvshowid"]: s
        for s in q.get("result", {}).get("tvshows", [])
        if s.get("tvshowid") in wanted
    }
    for ep in episodes:
        s = meta.get(ep.get("tvshowid"))
        if s:
            ep["studio"] = s.get("studio")
            ep["mpaa"] = s.get("mpaa")


def role_credits(
    field: str,
    label: str,
    filter_exclude: dict[str, Any] | None,
    sources: list[tuple[str, str]],
    sort: dict[str, Any],
    parent: str,
    tag_applier: TagApplier | None,
    postprocess: Callable[[list[dict[str, Any]]], None] | None = None,
    limit: int | None = None,
    seed: str = "",
) -> list[DirectoryItem] | None:
    """
    The library items one name is credited on: an actor, director, writer, artist,
    genre or studio. A random sort is ranked in Python by seed, so a refetch keeps
    the order.

    :param field: VideoLibrary filter field ("actor", "director", "writers" …).
    :param label: Name to filter by; " / " joined names (Kodi's) match any.
    :param filter_exclude: Optional exclusion filter dict appended to the filter list.
    :param sources: List of (method, media_type) pairs to query.
    :param sort: Sort specification for JSON-RPC.
    :param parent: Parent name for logging.
    :param tag_applier: Optional tag-applier for the VideoInfoTag.
    :param postprocess: Optional in-place mutator for the raw item list.
    :param limit: Most items per source, after the sort; None for all.
    :param seed: Order seed for a random sort; empty for a fresh order.
    :return: List of (file, ListItem, isFolder) tuples, or None if empty.
    """
    results = []
    filters = [
        {"field": field, "operator": "is", "value": label.split(" / ")},
    ]
    if filter_exclude:
        filters.append(filter_exclude)

    for method, media_type in sources:
        if sort["method"] == "random":
            fetch = partial(fetch_raw, method, media_type, sort=None, parent=parent)
            keys = (f"{media_type}id", "title")
            rows = random_rows(fetch, filters, keys, seed, limit)
        else:
            rows = fetch_raw(method, media_type, filters, sort, parent, limit=limit)
        if postprocess:
            postprocess(rows)
        results.extend(build_items(rows, media_type, tag_applier))

    return results or None


def role_endpoint(
    *,
    field: str,
    category_id: int,
    sources: list[tuple[str, str]],
    parent: str,
    postprocess: Callable[[list[dict[str, Any]]], None] | None = None,
):
    """
    Decorator for role-based credits endpoints: injects static configuration and
    dispatches into ``role_credits()`` with the path's sort= (a JSON-RPC sort
    method, descending; default year; random is seeded by randomise=) and limit=.

    :param field: Kodi JSON filter field (``"actor"``, ``"writers"``, ``"genre"`` …).
    :param category_id: Localized string ID for the plugin category label.
    :param sources: List of ``(method, media_type)`` JSON-RPC pairs.
    :param parent: Parent name for logging.
    :param postprocess: Optional in-place postprocessor for episode lists.
    :return: Wrapped handler returning directory items or None.
    """

    def decorator(func: Callable) -> Callable[[Any], list[DirectoryItem] | None]:
        @wraps(func)
        def wrapper(self, *args, **kwargs) -> list[DirectoryItem] | None:
            set_plugincontent(
                content="videos",
                category=ADDON.getLocalizedString(category_id),
            )
            return role_credits(
                field=field,
                label=self.label,
                filter_exclude=self.filter_exclude,
                # type= keeps one media type, such as movies only.
                sources=[s for s in sources if self.dbtype in ("", s[1])],
                sort={"method": self.params.get("sort", "year"), "order": "descending"},
                parent=parent,
                tag_applier=apply_videoinfotag,
                postprocess=postprocess,
                limit=self.limit,
                seed=self.randomise,
            )

        return wrapper

    return decorator
