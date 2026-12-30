# author: realcopacetic

"""
Which library films and shows share a place, subject, universe, award or artist, and
which artists an award, by Wikidata's ids, kept for the whole library so a chip or an
artist can list them. Called by plugin/areas (metadata's story_paths, credits, music's
soundtracks) and service/monitor.py, which looks ahead while Kodi is idle.
"""

import time
from collections import defaultdict
from itertools import islice
from typing import Any, Callable, Iterable, Iterator, NamedTuple
from urllib.parse import quote, urlencode

from resources.lib.apis import wikidata
from resources.lib.apis.cache import DAY, TTL_DOWN, Asker, Asides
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

# Fresh while the links match the library, a day at most as another device can share it
# (TTL_DOWN after a refusal). Raise the version when a look covers more.
CHECKED = "wikidata:linked:3"
# api_cache row: each media's library titles, {dbid: [id, title]}, and when each id was
# last asked about, under ASKED.
TITLES = "wikidata:linked:titles"
# Raise the version when a title is asked for more: all are asked again, their links
# kept until answered.
ASKED = "asked:2"
METHODS = {
    "movie": "VideoLibrary.GetMovies",
    "tvshow": "VideoLibrary.GetTVShows",
    "artist": "AudioLibrary.GetArtists",
}
FIELDS = dict.fromkeys(METHODS, ["title", "uniqueid"]) | {
    "artist": ["musicbrainzartistid"]
}
# The queries in turn: which of a title's two ids, and its property. IMDb's go last, as
# few titles need them and their answers can take the longest.
ASKS = ((0, TMDB | {"artist": "P434"}), (1, dict.fromkeys(TMDB, "P345")))
# An artist's awards are a kind of their own: its list holds artists, a film's none.
ARTIST_AWARD = "artist_award"
# A film's or show's artists, by MusicBrainz id: who scored it, is its subject or acts.
ARTIST = "artist"
# The kind of link a story band column's chips are; the period in Set in is a subject.
KINDS = {
    "set_in": "set",
    "about": "about",
    "universe": "universe",
    "filmed_in": "filmed",
    "awards": "award",
}


def _ids(row: dict[str, Any]) -> tuple[str, str]:
    """A title's TMDb and IMDb ids, or an artist's MusicBrainz one; "" for none."""
    if mbids := row.get("musicbrainzartistid"):
        return mbids[0], ""
    uniqueid = row.get("uniqueid", {})
    return uniqueid.get("tmdb", ""), uniqueid.get("imdb", "")


def checked() -> bool:
    """Whether the links are up to date with the library."""
    return bool((row := ApiCacheHandler().get(CHECKED)) and row[1])


def _ask(
    prop: str, asked: dict[str, str], live: Callable[[], bool]
) -> dict[str, set[tuple[str, str]]]:
    """
    Titles' links by one of their ids; raises Unanswered.

    :param prop: The ids' property.
    :param asked: The id the links keep of each title, by the id to ask by.
    :param live: Tested before the request; False stops the look-up.
    :return: The (kind, value) pairs of each title it finds any for.
    """
    award = ARTIST_AWARD if prop == "P434" else "award"
    found = {
        asked[value]: {
            (award, _award(name)) if kind == "award" else (kind, name)
            for kind, name in pairs
        }
        for value, pairs in answer(live, wikidata.story, prop, [*asked]).items()
    }
    # The links keep it from here.
    ApiCacheHandler().drop(wikidata.story_key(prop, [*asked]))
    return found


def _award(name: str) -> str:
    """An award's family as the links keep it."""
    return family_key(award_families([name])[0])


def sync(live: Callable[[], bool], landed: Callable[[], None]) -> None:
    """
    Match the links to the library: titles added since, or last asked over a month
    ago, are asked about in batches (ASKS), each kept as it lands, by IMDb id only
    those with no answer yet; those gone are dropped. An artist counts as a title.

    :param live: Tested before each request; False stops it, to go on next time.
    :param landed: Called after each change to the links.
    """
    cache, links = ApiCacheHandler(), StoryLinksHandler()
    kept = (cache.get(TITLES) or (None,))[0] or {}
    if not kept:
        # The first look, or the answers were cleared.
        links.clear_all()
        cache.put(TITLES, kept, wikidata.TTL_HIT)
    # The service drops it if the library changes meanwhile: then it stays unchecked.
    cache.put(CHECKED, None, 0)
    due, stale = {}, time.time() - wikidata.TTL_HIT
    for media, method in METHODS.items():
        rows = fetch_raw(
            method, media, [], None, "story_links", properties=FIELDS[media]
        )
        # A library out of reach reads as empty too, so keep what there is.
        if not rows:
            continue
        # The cache was cleared meanwhile, here or below: the next look starts again.
        if not cache.get(TITLES):
            return
        rows = [(row, ids) for row in rows if any(ids := _ids(row))]
        titles = {tmdb or imdb: (tmdb, imdb) for _, (tmdb, imdb) in rows}
        old = kept.get(media, {"titles": {}})
        gone = {uid for uid, _ in old["titles"].values()} - titles.keys()
        asked = {u: when for u, when in old.get(ASKED, {}).items() if u in titles}
        kept[media] = {
            "titles": {
                str(row[f"{media}id"]): [
                    tmdb or imdb,
                    row.get("title", row.get("artist")),
                ]
                for row, (tmdb, imdb) in rows
            },
            ASKED: asked,
        }
        for batch in _batches(gone):
            links.put(media, dict.fromkeys(batch, ()))
            landed()
        # Kept before any refusal, or each look would find the same ones gone.
        cache.put(TITLES, kept, wikidata.TTL_HIT)
        due[media] = {u: titles[u] for u in titles if asked.get(u, 0) < stale}
    for n, props in ASKS:
        for media, prop in props.items():
            left = due.get(media, {})
            for batch in _batches([uid for uid, ids in left.items() if ids[n]], prop):
                try:
                    found = _ask(prop, {left[u][n]: u for u in batch}, live)
                except Unanswered:
                    if cache.get(CHECKED):
                        cache.put(CHECKED, None, TTL_DOWN)
                    return
                if not cache.get(TITLES):
                    return
                # The rest have an IMDb id still to try.
                done = [u for u in batch if u in found or n or not left[u][1]]
                links.put(media, {uid: found.get(uid, ()) for uid in done})
                for uid in done:
                    del left[uid]
                    kept[media][ASKED][uid] = int(time.time())
                cache.put(TITLES, kept, wikidata.TTL_HIT)
                landed()
    if cache.get(CHECKED):
        # One read as empty that had titles, or all: likely out of reach, not emptied.
        read = due and due.keys() == kept.keys()
        cache.put(CHECKED, True, DAY if read else TTL_DOWN)


def _batches(uids: Iterable[str], prop: str = "") -> Iterator[list[str]]:
    """Ids in lots a query by a property takes."""
    uids, size = iter(uids), wikidata.STORY_IDS
    if prop == "P434":
        size = wikidata.ARTIST_IDS
    while batch := [*islice(uids, size)]:
        yield batch


# One look over the library at a time, on past the page that asked for it; each batch
# is told as it lands, so its end is no news.
ASIDES = Asides(lambda key, live: _look())
# The last page to ask: its details key and details, and the paths it was served.
_page = {}


def ask(
    key: tuple[str, ...],
    found: dict[str, Any],
    served: dict[str, dict[str, str]],
    again: Asker,
) -> None:
    """
    Look over the library aside for a page, served again whenever its paths change.

    :param key: Its item's details key (wikidata_details.kept).
    :param found: Its kept details.
    :param served: Its paths now.
    :param again: The served call's re-serve.
    """
    ASIDES.ask("library", again)
    # Once it has joined, so links that land first still tell it at the look's end.
    _page["last"] = key, found, served


def _look() -> None:
    """A look over the library, and the page once more, as it may have just asked."""
    sync(wanted, _landed)
    _landed()


def _landed() -> None:
    """Links landed or went: serve the page again if they change its paths."""
    if last := _page.get("last"):
        key, found, served = last
        if (now := paths(key, found)) != served:
            _page["last"] = key, found, now
            ASIDES.tell("library")


class Ahead(NamedTuple):
    """The service's asker of a look over the library with no page open to serve."""

    settled: str = ""

    def __call__(self) -> None:
        """Nothing: a page that shows links asks for itself."""

    def current(self) -> bool:
        """Always wanted."""
        return True

    def open(self) -> bool:
        """No page: a 429's hold isn't waited out again."""
        return False

    def settle(self) -> None:
        """Nothing: it never masks a wait."""

    def unsettle(self) -> None:
        """Nothing: it never masks a wait."""


def look_ahead() -> bool:
    """
    Look over the library aside, if it's due, before a page needs the links.

    :return: Whether it was due.
    """
    if due := wanted() and not checked():
        ASIDES.ask("library", Ahead())
    return due


def paths(key: tuple[str, ...], found: dict[str, Any]) -> dict[str, dict[str, str]]:
    """
    The listings an item's story values open: those another library title shares.

    :param key: The item's details key (wikidata_details.kept).
    :param found: Its kept details.
    :return: By kind (KINDS), each value's story_titles path by its label.
    """
    media, *ids = key
    named = found.get("links", {}) | {
        ARTIST_AWARD if media == "artist" else "award": {
            name: family_key(name) for name in award_families(found.get("awards", []))
        }
    }
    pairs = {(kind, v) for kind, values in named.items() for v in values.values()}
    shared = StoryLinksHandler().shared(media, next(filter(None, ids)), pairs)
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

    :param kind: set, about, filmed, universe, award, artist_award or artist.
    :param value: Its Q-id, an award family's key, or an artist's MusicBrainz id.
    :return: By media (movie, tvshow, artist), each title by its library id.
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


def artists(mbids: list[str]) -> dict[int, str]:
    """
    The library's artists by their MusicBrainz ids, as the last look found them.

    :param mbids: The ids, such as a film's kept composers.
    :return: Each one's name by its library id, in the ids' order; none before a look.
    """
    kept = (ApiCacheHandler().get(TITLES) or (None,))[0] or {}
    rows = kept.get("artist", {"titles": {}})["titles"].items()
    return {
        int(dbid): name for mbid in mbids for dbid, (uid, name) in rows if uid == mbid
    }
