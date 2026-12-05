# author: realcopacetic

"""
Deezer, keyless: matches a library artist to its Deezer artist and reads its top
tracks, related artists and the daily artist chart, cached through apis/cache.
Rankings for library/music.py.
"""

from operator import itemgetter
from typing import Any, Callable

from resources.lib.apis import http
from resources.lib.apis.cache import DAY, cached
from resources.lib.apis.http import HttpError
from resources.lib.shared.sqlite import ApiCacheHandler
from resources.lib.shared.utilities import ADDON, VERSION, fold

API = "https://api.deezer.com/"
TTL_ARTIST, TTL_NO_ARTIST, TTL_TOP, TTL_NO_TOP = 90 * DAY, 7 * DAY, 7 * DAY, DAY
CANDIDATES = 3
# Unconfirmed by songs, the most followed namesake
# needs LEAD times the next one's fans and over FANS.
LEAD = 10
FANS = 1000
RELATED = 20
# Deezer's chart answers 10 places unless asked for more.
CHART = 100
# Deezer answers errors with a 200 and a code;
# each maps to the HTTP status meaning the same.
_STATUS = {
    4: 429,
    501: 400,
    600: 400,
    700: 503,
    800: 404,
}
# Deezer's titles are untrusted input, so each is cut to this many characters.
TITLE = 500


def enabled() -> bool:
    """True while Rank music with Deezer is on (the default); off sends nothing."""
    return ADDON.getSettingBool("deezer")


def get_json(path: str, **params: Any) -> Any:
    """
    GET a Deezer endpoint; Deezer's error answers raised as HTTP's.

    :param path: Endpoint path after the host.
    :param params: Query parameters.
    :return: Decoded JSON.
    :raises HttpError: On Deezer's error, an HTTP error, no connection or bad JSON.
    """
    data = http.get_json(f"{API}{path}", params, timeout=3)
    if error := data.get("error"):
        raise HttpError(_STATUS.get(error.get("code")))
    return data


def artist_key(mbid: str, name: str) -> str:
    """
    How a library artist's Deezer rows are keyed: its MBID, else its folded name.

    :param mbid: MusicBrainz artist id; empty when untagged.
    :param name: Artist name.
    :return: Key part.
    """
    return mbid or fold(name)


def _top(artist: int) -> list[list[str]]:
    """
    A Deezer artist's top 100 tracks, in Deezer's order (what is streamed now).

    :param artist: Deezer artist id.
    :return: ["", title without version, album title] rows, like ListenBrainz's.
    """
    rows = get_json(f"artist/{artist}/top", limit=100)["data"][:100]
    return [
        ["", title[:TITLE], album[:TITLE]]
        for row in rows
        if isinstance(title := row["title_short"], str)
        and isinstance(album := row["album"]["title"], str)
    ]


def _releases(artist: int, folded: str) -> list[str]:
    """
    Titles of a Deezer artist's first 100 releases but singles, compilations and
    self-titled ones, which a namesake shares as easily as an album.

    :param artist: Deezer artist id.
    :param folded: The artist's folded name.
    :return: Release titles.
    """
    rows = get_json(f"artist/{artist}/albums", limit=100)["data"][:100]
    return [
        title[:TITLE]
        for row in rows
        if row["record_type"] not in ("single", "compile")
        and isinstance(title := row["title"], str)
        # Self-titled releases are skipped, versions such as "Genesis - Live" too.
        and fold(VERSION.sub("", title)) != folded
    ]


def _artist(key: str, name: str, accept: Callable[..., bool | None]) -> tuple:
    """
    A library artist's Deezer artist: the first of its most followed namesakes whose
    top tracks accept takes; else the most followed, if far ahead (LEAD, FANS) with
    too few titles to tell, or if accept takes its top tracks with its _releases.

    :param key: artist_key of the library artist.
    :param name: Its name, searched for.
    :param accept: accept(top rows, releases=list): whether they are the artist's.
    :return: ([Deezer id, fans] or None, {id: top rows} fetched by this search).
    """
    accepted = {}
    if not (folded := fold(name)):
        # A name that folds to nothing would match every such name.
        return None, accepted

    def find() -> list[int] | None:
        found = get_json("search/artist", q=name, limit=10)["data"][:10]
        named = [row for row in found if fold(row["name"]) == folded]
        named.sort(key=itemgetter("nb_fan"), reverse=True)
        tops, unsure = {}, False
        for row in named[:CANDIDATES]:
            artist = int(row["id"])
            try:
                tops[artist] = _top(artist)
            except HttpError as exc:
                if exc.status == 404:
                    continue
                # Any other failure ends the search, which is asked again soon.
                raise
            if verdict := accept(tops[artist]):
                accepted[artist] = tops[artist]
                return [artist, int(row["nb_fan"])]
            unsure = verdict is None
        if tops and (artist := int(named[0]["id"])) in tops:
            fans = [row["nb_fan"] for row in named[:2]]
            # Too few titles to tell: take the far-ahead leader,
            # or look for a library album in its releases.
            if (unsure and fans[0] > max(LEAD * sum(fans[1:]), FANS)) or accept(
                tops[artist], lambda: _releases(artist, folded)
            ):
                accepted[artist] = tops[artist]
                return [artist, int(fans[0])]

    match = cached(f"deezer:match:{key}", find, (TTL_ARTIST, TTL_NO_ARTIST))
    return match, accepted


def artist_match(
    key: str, name: str, accept: Callable[..., bool | None]
) -> list[int] | None:
    """
    A library artist's Deezer artist and following (_artist finds it).

    :param key: artist_key of the library artist.
    :param name: Its name, searched for.
    :param accept: accept(top rows, releases=list): whether they are the artist's.
    :return: [Deezer id, fans]; None with no match.
    """
    return _artist(key, name, accept)[0]


def chart() -> list[int]:
    """
    Ids of the artists in Deezer's artist chart today, best first; one request a day
    for the whole library.

    :return: Up to CHART Deezer artist ids, possibly empty.
    """
    return (
        cached(
            "deezer:chart:artists",
            lambda: [
                int(row["id"])
                for row in get_json("chart/0/artists", limit=CHART)["data"][:CHART]
            ],
            (DAY, DAY),
        )
        or []
    )


def top_tracks(key: str, name: str, accept: Callable[..., bool | None]) -> list[list]:
    """
    A library artist's Deezer top tracks (_artist finds its Deezer artist).

    :param key: artist_key of the library artist.
    :param name: Its name, searched for.
    :param accept: accept(top rows, releases=list): whether they are the artist's.
    :return: ["", title, album title] rows; empty for a name of symbols only.
    """
    match, accepted = _artist(key, name, accept)
    if not match:
        return []
    artist = match[0]
    return (
        cached(
            f"deezer:top:{artist}",
            lambda: accepted.pop(artist, None) or _top(artist),
            (TTL_TOP, TTL_NO_TOP),
        )
        or []
    )


def related(key: str, name: str, accept: Callable[..., bool | None]) -> list[str]:
    """
    Names of a library artist's related Deezer artists, closest first.

    :param key: artist_key of the library artist.
    :param name: Its name, searched for.
    :param accept: accept(top rows, releases=list): whether they are the artist's.
    :return: Artist names, possibly empty.
    """
    if not (match := _artist(key, name, accept)[0]):
        return []
    artist = match[0]
    return (
        cached(
            f"deezer:related:{artist}",
            lambda: [
                similar[:TITLE]
                for row in get_json(f"artist/{artist}/related", limit=RELATED)["data"]
                if isinstance(similar := row["name"], str)
            ][:RELATED],
            (TTL_TOP, TTL_NO_TOP),
        )
        or []
    )


def patterns(key: str) -> list[str]:
    """
    LIKE patterns for one library artist's rows: its Deezer match, that id's tracks
    and related artists.

    :param key: artist_key of the library artist.
    :return: Patterns for ApiCacheHandler.expire.
    """
    match = (ApiCacheHandler().get(f"deezer:match:{key}") or (None,))[0]
    by_id = (
        [f"deezer:{kind}:{match[0]}" for kind in ("top", "related")] if match else []
    )
    return [f"deezer:match:{key}", *by_id]
