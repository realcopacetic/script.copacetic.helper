# author: realcopacetic

"""
Library art upkeep for script/actions.py: lists items' art, checks links for broken
ones, removes Kodi's cached textures and refreshes an item's API answers.
"""

import errno
import socket
from collections import Counter
from collections.abc import Callable, Iterable
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from functools import cache
from http.client import HTTPException
from itertools import islice
from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Lock, Thread
from time import monotonic
from urllib.error import HTTPError, URLError
from urllib.parse import quote, unquote, urlsplit
from urllib.request import Request, urlopen

import xbmcvfs
from xbmc import getCacheThumbName

from resources.lib.apis.http import USER_AGENT
from resources.lib.shared.utilities import (
    BLURS,
    CROPS,
    DETAILS,
    json_call,
    url_decode_path,
)

# Each kind maps to its list method, result key, id key and set method.
LIBRARY = {
    "artists": (
        "AudioLibrary.GetArtists",
        "artists",
        "artistid",
        "AudioLibrary.SetArtistDetails",
    ),
    "albums": (
        "AudioLibrary.GetAlbums",
        "albums",
        "albumid",
        "AudioLibrary.SetAlbumDetails",
    ),
    "songs": ("AudioLibrary.GetSongs", "songs", "songid", None),
    "movies": (
        "VideoLibrary.GetMovies",
        "movies",
        "movieid",
        "VideoLibrary.SetMovieDetails",
    ),
    "sets": (
        "VideoLibrary.GetMovieSets",
        "sets",
        "setid",
        "VideoLibrary.SetMovieSetDetails",
    ),
    "tvshows": (
        "VideoLibrary.GetTVShows",
        "tvshows",
        "tvshowid",
        "VideoLibrary.SetTVShowDetails",
    ),
    "seasons": (
        "VideoLibrary.GetSeasons",
        "seasons",
        "seasonid",
        "VideoLibrary.SetSeasonDetails",
    ),
    "episodes": ("VideoLibrary.GetEpisodes", "episodes", "episodeid", None),
    "musicvideos": ("VideoLibrary.GetMusicVideos", "musicvideos", "musicvideoid", None),
}
# Only network shares, as a local path may exist on one device and not another.
SHARE_SCHEMES = ("smb://", "nfs://")
LOCAL_HOSTS = (".local", ".lan", ".home", ".internal", ".arpa")
DEAD_STATUS = {404, 410}
NO_HOST = {socket.EAI_NONAME, getattr(socket, "EAI_NODATA", socket.EAI_NONAME)}
CHECK_WORKERS = 8
# Seconds refresh_cached waits for its sources to answer.
READ_WITHIN = 6
URL_SAFE = ":/?&=%#+@;,!$'()*[]~"
# Past the GUI's filters: broken-art checks song artists and singles; cache cleaning
# every role.
CHECKED = {"artists": {"albumartistsonly": False}, "albums": {"includesingles": True}}
EVERYTHING = {**CHECKED, "artists": {"albumartistsonly": False, "allroles": True}}
SILENT_AFTER = 3
# A silenced host still gets one link in 50 checked, so it can come back.
PROBE_EVERY = 50
UNREACHABLE = {errno.EHOSTUNREACH, errno.ENETUNREACH}
# Failures and skips per host this run; past SILENT_AFTER its links are skipped bar
# probes.
_silence = Counter()


def library_art(
    kind: str, params: dict | None = None
) -> list[tuple[int, str, dict[str, str]]]:
    """
    Every item of a library kind that has art of its own; types inherited from a
    parent (tvshow.poster, album.thumb) are left out.

    :param kind: A LIBRARY key.
    :param params: Extra list params, e.g. EVERYTHING's.
    :return: (id, label, {art type: URL as Kodi returns it}) per item.
    """
    method, key, id_key, _ = LIBRARY[kind]
    # Songs ask for albumid, as Kodi reads song art quicker with it (AudioLibrary.cpp
    # GetSongs).
    properties = ["art", "albumid"] if kind == "songs" else ["art"]
    items = json_call(
        method, properties=properties, params=params, parent="library_art"
    )["result"]
    return [
        (item[id_key], item["label"], own)
        for item in items.get(key, [])
        if (own := {art: url for art, url in item["art"].items() if "." not in art})
    ]


def remove_art(kind: str, item_id: int, art_types: Iterable[str]) -> None:
    """
    Remove art types from one library item: Set*Details removes a type set to null.

    :param kind: A LIBRARY key with a set method.
    :param item_id: The item's library id.
    :param art_types: Art types to remove.
    """
    _, _, id_key, method = LIBRARY[kind]
    json_call(
        method,
        params={id_key: item_id, "art": dict.fromkeys(art_types)},
        parent="remove_art",
    )


def _details(type: str, dbid: int, *properties: str) -> dict:
    """
    One library item's details.

    :param type: A DETAILS key.
    :param dbid: The item's library id.
    :param properties: Properties to fetch.
    :return: The details object.
    """
    return json_call(
        DETAILS[type],
        properties=list(properties),
        params={f"{type}id": dbid},
        parent="refresh_cached",
    )["result"][f"{type}details"]


def api_rows(type: str, dbid: int) -> tuple[list[str], list[str]]:
    """
    An item's api_cache rows: LIKE patterns for a movie's TMDb and TheIntroDB rows, a
    show's (a season's or episode's), seasons' (TMDb) and episodes' (TheIntroDB), an
    artist's ListenBrainz and Deezer rows, a song's LRCLIB lyrics; Wikidata's keys.

    :param type: A DETAILS key.
    :param dbid: The item's library id.
    :return: (patterns, keys), none when the item has no id the APIs know it by.
    """
    from resources.lib.shared.wikidata_details import built_from, video_key

    if type == "artist":
        from resources.lib.apis import deezer

        artist = _details(type, dbid, "musicbrainzartistid")
        # An untagged artist has [""], so mbid is then empty.
        mbid = artist["musicbrainzartistid"][0]
        key = deezer.artist_key(mbid, artist["artist"])
        brainz = [f"listenbrainz:%:{mbid}"] if mbid else []
        wiki = built_from(("artist", mbid) if mbid else None)
        return [*brainz, *deezer.patterns(key)], wiki
    if type == "album":
        album = _details(type, dbid, "musicbrainzreleasegroupid")
        group = album["musicbrainzreleasegroupid"]
        return [], built_from(("album", group) if group else None)
    if type == "song":
        from resources.lib.apis import lrclib
        from resources.lib.service import lyrics

        song = _details(type, dbid, *lyrics.KEY_FIELDS)
        return [lrclib.song_key(*lyrics.library_song(song))], []
    if type in ("season", "episode"):
        type, dbid = "tvshow", _details(type, dbid, "tvshowid")["tvshowid"]
    if type not in ("movie", "tvshow"):
        return [], []
    ids = _details(type, dbid, "uniqueid")["uniqueid"]
    tmdb = ids.get("tmdb")
    from resources.lib.apis.theintrodb import IDS

    media = "movie" if type == "movie" else "episode"
    times = [f"theintrodb:{media}:{k}:{v}:%" for k in IDS if (v := ids.get(k))]
    wiki = built_from(video_key(type, ids))
    if type == "movie":
        return [*([f"tmdb:movie:{tmdb}:%"] if tmdb else []), *times], wiki
    shows = [f"tmdb:{kind}:{tmdb}:%" for kind in ("tvshow", "season_%")] if tmdb else []
    return shows + times, wiki


def remove_textures(urls: Iterable[str] = (), prefixes: Iterable[str] = ()) -> int:
    """
    Remove this device's cached copies of these images and of any under these path
    prefixes, so their next load reads them again.

    :param urls: Image URLs, wrapped or plain.
    :param prefixes: Plain path prefixes.
    :return: How many were removed.
    """
    exact, prefixes = {url_decode_path(url) for url in urls}, tuple(prefixes)
    rules = [
        *({"field": "url", "operator": "is", "value": url} for url in exact),
        *({"field": "url", "operator": "startswith", "value": p} for p in prefixes),
    ]
    if not rules:
        return 0
    # Kodi makes both operators an unescaped LIKE (DatabaseQuery.cpp), so match again
    # here.
    textures = [
        texture
        for texture in json_call(
            "Textures.GetTextures",
            properties=["url"],
            query_filter={"or": rules},
            parent="remove_textures",
        )["result"].get("textures", [])
        if (url := url_decode_path(texture["url"])) in exact or url.startswith(prefixes)
    ]
    for texture in textures:
        json_call(
            "Textures.RemoveTexture",
            params={"textureid": texture["textureid"]},
            parent="remove_textures",
        )
    return len(textures)


def refresh_cached(type: str, dbid: int) -> int:
    """
    Mark one item's API answers stale, forget its art's processed rows keyed by URL
    and this device's copies of its art, so each is made again when next shown.

    :param type: A DETAILS key.
    :param dbid: The item's library id.
    :return: How many answers, rows and copies it changed.
    """
    from resources.lib.shared.sqlite import ApiCacheHandler, ArtworkCacheHandler

    patterns, keys = api_rows(type, dbid)
    cache = ApiCacheHandler()
    count = cache.expire(*patterns) + cache.expire_keys(keys)
    art = [
        url
        for name, url in _details(type, dbid, "art")["art"].items()
        if "." not in name
    ]
    # Processed rows hold url_decode_path's form, older ones the URL unquoted once: try
    # all three.
    forms = set()
    for url in art:
        decoded = url_decode_path(url)
        forms |= {url, decoded, unquote(decoded)}
    count += ArtworkCacheHandler().delete_sources(forms)
    # Outputs of a source Kodi hadn't cached are named by its URL (art/cache.py): drop
    # Kodi's copies.
    stems = {
        getCacheThumbName(url_decode_path(form)).removesuffix(".tbn") for form in forms
    }
    prefixes = [str(Path(folder) / stem) for folder in (BLURS, CROPS) for stem in stems]
    # A source that can't be read now keeps its copy, as it may be the only one left.
    return count + remove_textures(readable(art), prefixes)


def readable(urls: list[str]) -> list[str]:
    """
    The art URLs whose source can be read now, checked at once on daemon threads
    (a hung share can't hold up Kodi's exit); unanswered within READ_WITHIN is not.

    :param urls: Art URLs as Kodi returns them.
    :return: Those that can be read.
    """
    answers = SimpleQueue()
    for url in urls:
        Thread(target=lambda u=url: answers.put((u, _readable(u))), daemon=True).start()
    deadline, found = monotonic() + READ_WITHIN, []
    for _ in urls:
        try:
            url, ok = answers.get(timeout=max(0, deadline - monotonic()))
        except Empty:
            break
        if ok:
            found.append(url)
    return found


def _readable(url: str) -> bool:
    """
    Whether an art URL's file exists, or its web address answers with an image
    (HEAD, then a one-byte GET); embedded art and transforms check the file they read.

    :param url: Art URL as Kodi returns it.
    :return: True when it can be read now.
    """
    path = _path(url)
    # Embedded art (music@, video@) and transforms are still wrapped.
    if path.startswith("image://"):
        body = path.removeprefix("image://").partition("/transform?")[0].rstrip("/")
        path = unquote(body.partition("@")[2] or body)
    if not path.startswith(("http://", "https://")):
        return xbmcvfs.exists(path)
    url = quote(path, safe=URL_SAFE)
    for method, extra in (("HEAD", {}), ("GET", {"Range": "bytes=0-0"})):
        headers = {"User-Agent": USER_AGENT, **extra}
        try:
            with urlopen(Request(url, method=method, headers=headers), timeout=5) as r:
                if r.headers.get_content_type().startswith("image/"):
                    return True
        # This also covers HTTPError and URLError.
        except (OSError, ValueError, HTTPException):
            pass
    return False


def online() -> bool:
    """Whether names resolve, so a host that doesn't is gone rather than offline."""
    return _resolves("image.tmdb.org")


def _path(url: str) -> str:
    """
    The file or web address an art URL opens, without Kodi's |Header=value options.

    :param url: Art URL as Kodi returns it (image:// wrapped).
    :return: Plain path or URL.
    """
    return url_decode_path(url).partition("|")[0]


def _gate(path: str) -> str:
    """
    The folder that must answer before a miss counts: an smb file's share root, an
    nfs file's grandparent (an NFSv3 export may sit deeper than the first folder).

    :param path: Share path.
    :return: Folder path ending in /.
    """
    if path.startswith("nfs://"):
        return path.rsplit("/", 2)[0] + "/"
    scheme, _, rest = path.partition("://")
    return f"{scheme}://" + "/".join(rest.split("/")[:2]) + "/"


_LISTING = Lock()


def _listing(folder: str) -> tuple[set[str], set[str]] | None:
    """
    A folder's sub-folder and file names, lower case, read once per run (one thread
    at a time, so eight never wait on the same asleep share); None if unreadable.

    :param folder: Folder path ending in /.
    :return: (folders, files), or None.
    """
    with _LISTING:
        return _read_listing(folder)


@cache
def _read_listing(folder: str) -> tuple[set[str], set[str]] | None:
    """
    A folder's names, lower case; None when it can't be read or is empty (Kodi's
    listdir can't tell those apart).

    :param folder: Folder path ending in /.
    :return: (folders, files), or None.
    """
    folders, files = xbmcvfs.listdir(folder)
    if not (folders or files):
        return None
    return {name.lower() for name in folders}, {name.lower() for name in files}


def _listed(name: str, names: set[str]) -> bool:
    """
    Whether a name is in a lower-cased listing, raw or URL-decoded.

    :param name: File or folder name from a library path.
    :param names: Lower-cased names from _listing.
    :return: True when listed.
    """
    return name.lower() in names or unquote(name).lower() in names


def _share_status(path: str) -> str | None:
    """
    "gone" when a share file is missing for certain: the share answers, the file
    doesn't, and its folder's listing lacks it (or the parent's lacks the folder).

    :param path: smb:// or nfs:// file path.
    :return: "gone", "skipped" (the share didn't answer) or None.
    """
    if _listing(_gate(path)) is None:
        # The share is asleep or refuses this device.
        return "skipped"
    if xbmcvfs.exists(path):
        return None
    if "/." in path:
        # Hidden names are left out of listings.
        return None
    folder, _, name = path.rpartition("/")
    if (listing := _listing(f"{folder}/")) is not None:
        return None if _listed(name, listing[1]) else "gone"
    parent, _, folder_name = folder.rpartition("/")
    if (listing := _listing(f"{parent}/")) is not None:
        return None if _listed(folder_name, listing[0]) else "gone"
    return None


def _resolves(host: str) -> bool:
    """
    Whether a host name resolves.

    :param host: Host name.
    :return: True when it resolves.
    """
    try:
        socket.getaddrinfo(host, 443)
    except OSError:
        return False
    return True


def _web_status(url: str) -> str | None:
    """
    How a web image answers: "gone" for 404 or 410 (HEAD, then a one-byte GET, as
    some servers refuse HEAD), "host" when its name doesn't resolve, else None.

    :param url: Plain http(s) URL.
    :return: "gone", "host", "skipped" (host silent, or a lookup failed for now), None.
    """
    try:
        host = urlsplit(url).hostname
    # A malformed host, such as an unclosed [, raises ValueError.
    except ValueError:
        return None
    if (failures := _silence[host]) >= SILENT_AFTER:
        # Counted before the request, so workers rarely probe one host at once.
        _silence[host] += 1
        if failures % PROBE_EVERY:
            return "skipped"
    # Quoted so a URL with a space or non-ASCII character is still checked.
    url = quote(url, safe=URL_SAFE)
    for method, extra in (("HEAD", {}), ("GET", {"Range": "bytes=0-0"})):
        headers = {"User-Agent": USER_AGENT, **extra}
        try:
            with urlopen(Request(url, method=method, headers=headers), timeout=10):
                _silence[host] = 0
                return None
        # Caught before URLError, as HTTPError is one.
        except HTTPError as exc:
            if exc.code not in DEAD_STATUS:
                _silence[host] = 0
                return None
        # Connecting failed: no name, refused or timed out.
        except URLError as exc:
            if isinstance(exc.reason, socket.gaierror):
                if exc.reason.errno in NO_HOST:
                    return "host"
                # The name lookup timed out or failed for now.
                _silence[host] += 1
                return "skipped"
            silent = isinstance(exc.reason, (TimeoutError, ConnectionRefusedError))
            if silent or getattr(exc.reason, "errno", None) in UNREACHABLE:
                _silence[host] += 1
                return "skipped"
            return None
        # Connected, then no reply: a hung server.
        except TimeoutError:
            _silence[host] += 1
            return "skipped"
        # A reset mid-reply, or a bad URL.
        except (OSError, ValueError, HTTPException):
            return None
    # Both answered 404 or 410, so the server is up.
    _silence[host] = 0
    return "gone"


def check(url: str) -> str | None:
    """
    Whether an art URL is gone: "gone" for a dead web image or a missing share
    file, "host" for a host name that didn't resolve, "skipped" if unanswered.

    :param url: Art URL as Kodi returns it (image:// wrapped).
    :return: "gone", "host", "skipped" or None (fine, or uncertain).
    """
    path = _path(url)
    if path.startswith(("http://", "https://")):
        return _web_status(path)
    if path.startswith(SHARE_SCHEMES):
        return _share_status(path)
    # Local paths, embedded art, transforms and add-on schemes aren't checked.
    return None


def broken_urls(
    urls: set[str], progress: Callable[[int], bool]
) -> tuple[set[str], dict[str, str], int] | None:
    """
    Check URLs in parallel, a few in flight at a time. A web host that didn't
    resolve is looked up again afterwards; only public names still failing count.

    :param urls: Art URLs to check.
    :param progress: Called with the count done; returns True to cancel.
    :return: (gone URLs, {URL: dead host}, URLs skipped), or None if cancelled/offline.
    """
    _read_listing.cache_clear()
    _silence.clear()
    found = {"gone": set(), "host": set(), "skipped": set()}
    checked, todo = 0, iter(urls)
    pool = ThreadPoolExecutor(max_workers=CHECK_WORKERS)
    pending = {pool.submit(check, url): url for url in islice(todo, 2 * CHECK_WORKERS)}
    try:
        while pending:
            done, _ = wait(pending, timeout=0.5, return_when=FIRST_COMPLETED)
            for future in done:
                url = pending.pop(future)
                found.get(future.result(), set()).add(url)
            checked += len(done)
            pending |= {pool.submit(check, url): url for url in islice(todo, len(done))}
            if progress(checked):
                return None
    finally:
        # Don't wait on running checks, so a cancel closes the dialog at once.
        pool.shutdown(wait=False, cancel_futures=True)
    if not online():
        return None
    host = {url: urlsplit(_path(url)).hostname or "" for url in found["host"]}
    public = {
        name
        for name in set(host.values())
        if "." in name and not name.endswith(LOCAL_HOSTS)
    }
    dead = {name for name in public if not _resolves(name)}
    dead_hosts = {url: host[url] for url in found["host"] if host[url] in dead}
    return found["gone"], dead_hosts, len(found["skipped"])
