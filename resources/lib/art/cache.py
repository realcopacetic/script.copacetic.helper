# author: realcopacetic

"""
Texture-cache paths and processed-art lookups for one artwork URL: Kodi's cached
thumb (as its texture database names it, a web source fetched into it first), unique
output names and the artwork database rows. Used by editor.py and multiart.py.
"""

import sqlite3
import time
from contextlib import closing, suppress
from dataclasses import dataclass, replace
from functools import cache
from pathlib import Path
from typing import Any, Callable, Mapping
from urllib.parse import quote
from uuid import uuid4

import xbmc
import xbmcvfs

from resources.lib.apis.cache import Asides, Asker
from resources.lib.art import policy
from resources.lib.shared import logger as log
from resources.lib.shared.hash import kept_hash, short_hash
from resources.lib.shared.sqlite import ArtworkCacheHandler
from resources.lib.shared.utilities import (
    TEMPS,
    THUMB_DB,
    cache_version,
    infolabel,
    kodi_major,
    to_float,
    url_decode_path,
    validate_path,
    window_property,
)

# Seconds a failed web source is not asked for again.
DEAD_SOURCE_TTL = 900
WEB = ("http://", "https://")
# A process's rows with all of these unset are keyed without them: no read matches
# them, and no write makes one (a blur always sets edge_trim).
UNKEYED = {"blur": ("edge_trim", "darken_frame")}


@dataclass(frozen=True, slots=True)
class CacheContext:
    """Resolved, immutable cache context for a single artwork URL."""

    source_url: str
    decoded_url: str
    suffix: str
    cached_thumb: str
    cached_image_path: Path
    cached_file_hash: str | None
    cache_key: str
    dest_thumb: str
    # The count of Clears a file-writing process's key was built at; None for others.
    version: int | None = None


class ArtworkCacheManager:
    """Resolve texture-cache and processing paths for a given artwork URL."""

    def __init__(self, sqlite_handler: ArtworkCacheHandler) -> None:
        """
        Initialise cache manager dependencies and working folders.

        :param sqlite_handler: SQLite handler instance for artwork cache.
        """
        self.sqlite = sqlite_handler
        self.temp_folder = TEMPS

    def prepare(self, url: str, aside: Asker | None = None) -> CacheContext | None:
        """
        Resolve the copy Kodi draws for a URL and hash it (kodi_copy_path); a web
        source whose copy Kodi lacks (none, or gone) is fetched into its texture cache
        first, in place, or aside.

        :param url: Original artwork URL.
        :param aside: A served call's re-serve: the fetch runs aside and calls it.
        :return: CacheContext for the resolved source; None while fetched aside.
        """
        decoded_url = url_decode_path(url)
        suffix = ".png" if decoded_url.lower().endswith(".png") else ".jpg"
        cached_thumb = self.get_cached_thumb(decoded_url, suffix)
        own_path = Path(THUMB_DB) / cached_thumb[0] / cached_thumb
        cached_image_path = kodi_copy_path(decoded_url, own_path)
        gone = not (cached_image_path and cached_image_path.exists())
        if gone and decoded_url.startswith(WEB):
            if not _dead(decoded_url):
                if aside:
                    FETCHES.ask(decoded_url, aside)
                    return None
                if kodi_copy(decoded_url):
                    cached_image_path = kodi_copy_path(decoded_url, own_path)
        cached_image_path = cached_image_path or own_path
        suffix, cached_thumb = cached_image_path.suffix, cached_image_path.name
        return CacheContext(
            source_url=url,
            decoded_url=decoded_url,
            suffix=suffix,
            cached_thumb=cached_thumb,
            cached_image_path=cached_image_path,
            cached_file_hash=kept_hash(cached_image_path),
            cache_key=url,
            dest_thumb=cached_thumb,
        )

    @staticmethod
    def get_cached_thumb(url: str, suffix: str) -> str:
        """
        Build a Kodi cache-safe filename for a given URL and suffix.

        :param url: Artwork URL (decoded/encoded accepted).
        :param suffix: Desired file extension (e.g., ".jpg", ".png").
        :return: Cache-friendly filename (no directories).
        """
        return xbmc.getCacheThumbName(url).replace(".tbn", suffix)

    @staticmethod
    def _variant_token(expected: Mapping[str, object] | None) -> str:
        """
        Build a stable variant token from expected match fields.

        :param expected: Mapping of match field names to values.
        :return: Stable token string (or empty string).
        """
        return "&".join(f"{k}={v}" for k, v in sorted((expected or {}).items()))

    def with_process_variant(
        self,
        base: CacheContext,
        *,
        process: str,
        expected: Mapping[str, object] | None = None,
        folder: str | None = None,
        suffix: str | None = None,
    ) -> CacheContext:
        """
        Derive a per-process/per-variant cache context.

        :param base: Base CacheContext resolved from source_url.
        :param process: Process name (e.g., "blur", "crop", "darken").
        :param expected: Variant match parameters for this process.
        :param folder: Output folder when this process writes a file.
        :param suffix: The written file's extension; None keeps the source's.
        :return: Derived CacheContext with cache_key and dest_thumb.
        """
        # A file made after a Clear gets a new path, as Kodi doesn't reload a path whose
        # load failed (GUITexture.cpp AllocResources); a new key evicts the old file.
        version = cache_version() if folder else None
        if version:
            expected = {**(expected or {}), "cache_version": version}
        token = self._variant_token(expected)
        key_id = base.cached_file_hash or base.source_url
        cache_key = f"{key_id}|{process}" + (f"|{token}" if token else "")
        suffix = suffix or base.suffix

        # Only file-writing processes (given a folder) need a unique file name.
        if folder and token:
            stem = base.cached_file_hash or Path(base.cached_thumb).stem
            vhash = short_hash(token)
            dest_thumb = f"{stem}__{vhash}{suffix}"
        else:
            dest_thumb = str(Path(base.cached_thumb).with_suffix(suffix))
        return replace(
            base, cache_key=cache_key, dest_thumb=dest_thumb, version=version
        )

    def source_path(self, ctx: CacheContext) -> str | None:
        """
        The file to open the source from: Kodi's texture-cache copy, else a local file
        in place (a picture on disk), else a temp copy (a share, the web, image://).

        :param ctx: CacheContext for the source.
        :return: Path of the file, or None when the source can't be copied.
        """
        if validate_path(path := str(ctx.cached_image_path)):
            log.debug(f"{self.__class__.__name__} → texture-cache file → {path}")
            return path
        path = xbmcvfs.translatePath(ctx.decoded_url)
        if "://" not in path and validate_path(path):
            return path
        return self.source_temp_path(ctx)

    def source_temp_path(self, ctx: CacheContext) -> str | None:
        """
        Copy the source artwork to a temp file of this call's own (a parallel serve's
        copy would replace it mid-read); return its path. A web source that fails to
        copy is not asked for again for DEAD_SOURCE_TTL.
        """
        if _dead(ctx.decoded_url):
            return None
        temp_path = str(Path(self.temp_folder) / f"{uuid4().hex}_{ctx.cached_thumb}")
        if xbmcvfs.copy(ctx.decoded_url, temp_path):
            return temp_path
        if ctx.decoded_url.startswith(WEB):
            _mark_dead(ctx.decoded_url)
        return None

    def read_lookup(
        self,
        ctx: CacheContext,
        *,
        require: tuple[str, ...] = (),
    ) -> dict[str, Any] | None:
        """
        Read a cached row; a row missing its file or a required field is a miss.

        :param ctx: CacheContext with cache_key.
        :param require: Required field names that must be present.
        :return: Cached metadata dict if valid, else None.
        """
        if not (entry := self.sqlite.get_entry(ctx.cache_key)):
            return None
        processed = entry.get("processed_path")
        if "processed_path" in require and not validate_path(processed):
            return None
        cleaned = {k: v for k, v in entry.items() if v is not None}
        if set(require) - cleaned.keys():
            return None
        # The key holds the source's hash, so a changed source misses.
        return cleaned

    def write_lookup(self, meta: dict[str, Any], version: int | None = None) -> None:
        """
        Persist a cache row into SQLite. Evicts the source's rows of this process
        with the same variant: a different cache_key means its content changed.
        A row whose file was named before a Clear raised the count isn't kept.

        :param meta: Processed attributes including keys and hashes.
        :param version: The count its file's name was built at (CacheContext.version).
        """
        # Its eviction would take the newer count's file, remade then at the same path;
        # its own file stays, as the serve that made it goes on to read it (darken).
        if version is not None and version < cache_version():
            return
        cache_key = meta.get("cache_key")
        source_url = meta.get("source_url")
        process = meta.get("process")

        if not cache_key or not source_url or not process:
            log.error(
                f"{self.__class__.__name__} → write_lookup missing required keys → "
                f"{cache_key=}, {source_url=}, {process=}"
            )
            return

        new_path = meta.get("processed_path")
        # Every input field, unused ones as None: a row setting more is another variant.
        variant = {k: meta.get(k) for k in policy.ART_FIELDS_INPUT.get(process, ())}
        for row in self.sqlite.find_variants(source_url, process, variant):
            # Its own key is replaced by add_entry below; a kept file keeps its row.
            if row.get("cache_key") != cache_key and self._delete_file(row, new_path):
                self.sqlite.delete_entry(row.get("cache_key"))

        self.sqlite.add_entry(meta)

    def sweep_unkeyed(self) -> int:
        """
        Evict every row keyed without its process's UNKEYED fields, and its file: a
        source never processed again would keep them. Files first, then the rows in
        one transaction; a file Kodi can't delete keeps its row for the next sweep.

        :return: How many rows went.
        """
        gone = [
            row["cache_key"]
            for process, fields in UNKEYED.items()
            for row in self.sqlite.find_unset(process, fields)
            if self._delete_file(row)
        ]
        self.sqlite.delete_entries(gone)
        return len(gone)

    def _delete_file(self, row: Mapping[str, Any], keep: str | None = None) -> bool:
        """
        Delete a stale row's file.

        :param row: The stale artwork row.
        :param keep: A path not to delete, the replacing row's own file.
        :return: True when no file is left, so the row can go.
        """
        path = row.get("processed_path")
        if not path or path == keep:
            return True
        try:
            # xbmcvfs.delete is False if Kodi failed or the file was gone.
            kept = not xbmcvfs.delete(path) and xbmcvfs.exists(path)
            outcome = "could not delete" if kept else "evicted"
            log.debug(f"{self.__class__.__name__} → {outcome} stale file → {path}")
        except Exception:
            log.exception(
                f"{self.__class__.__name__} → could not delete {path}", log.DEBUG
            )
            kept = True
        return not kept


@cache
def texture_db() -> Path:
    """
    The running Kodi's texture database, always SQLite in the profile's database
    folder (Database.cpp InitSettings): schema 13 on Omega, 14 on Piers. An upgrade
    leaves the older file behind, frozen, so the schema comes from the version.

    :return: Its path.
    """
    schema = 13 if kodi_major() == 21 else 14
    return Path(xbmcvfs.translatePath(f"special://database/Textures{schema}.db"))


def kodi_cached_file(url: str) -> str | None:
    """
    The Thumbnails file Kodi draws url from, as its texture database names it; None
    when Kodi has no copy, or its database is missing, busy or unreadable.

    :param url: Decoded artwork URL, as Kodi keys it.
    :return: The cached file's path under the Thumbnails folder, or None.
    """
    try:
        # Closed at once, as an open read makes Kodi's writes wait in 100 ms retries
        # (sqlitedataset.cpp busy_callback); the timeout is in seconds.
        with closing(
            sqlite3.connect(f"{texture_db().as_uri()}?mode=ro", uri=True, timeout=0.1)
        ) as conn:
            # Kodi's own lookup (TextureDatabase.cpp GetCachedTexture).
            row = conn.execute(
                "SELECT cachedurl FROM texture JOIN sizes ON "
                "(texture.id=sizes.idtexture AND sizes.size=1) WHERE url = ?",
                (url,),
            ).fetchone()
    except sqlite3.DatabaseError:
        return None
    return row and row[0] or None


def kodi_copy_path(url: str, own_path: Path) -> Path | None:
    """
    The copy Kodi draws url from: the file its texture database names (its row removed
    when the file is gone, so Kodi caches url again), else the newer of own_path's .jpg
    and .png, as Kodi keeps the old one when a recache changes format.

    :param url: Decoded artwork URL, as Kodi keys it.
    :param own_path: The Thumbnails path Kodi would give url, with url's suffix.
    :return: The copy's path, which may be gone; None when Kodi has none.
    """
    if drawn := kodi_cached_file(url):
        if not (path := Path(THUMB_DB, drawn)).exists():
            from resources.lib.script.library import remove_textures

            # image:// opens trust the row and fail rather than recache (ImageFile.cpp).
            remove_textures([url])
        return path
    other = ".jpg" if own_path.suffix == ".png" else ".png"
    # The URL's own suffix goes first, so it wins when both have equal times.
    mtimes = {}
    for path in (own_path, own_path.with_suffix(other)):
        with suppress(FileNotFoundError):
            mtimes[path] = path.stat().st_mtime
    return max(mtimes, key=mtimes.get) if mtimes else None


def kodi_copy(url: str, live: Callable[[], bool] = lambda: True) -> bool | None:
    """
    Have Kodi's texture cache fetch a web picture (ImageFile.cpp Open caches it), so a
    draw of the same URL waits for this fetch rather than making its own. One that
    fails is not asked for again for DEAD_SOURCE_TTL.

    :param url: Decoded artwork URL, as Kodi keys it.
    :param live: Whether the fetch is still wanted.
    :return: Whether Kodi has its copy now; None when no longer wanted.
    """
    if not live():
        return None
    image = xbmcvfs.File(f"image://{quote(url, safe='')}/")
    # Kodi opens its cached copy, so a size means the fetch landed.
    fetched = image.size() > 0
    image.close()
    log.debug(f"artwork cache → Kodi fetched {url}: {fetched}")
    if not fetched:
        _mark_dead(url)
    return fetched


def _dead(url: str) -> bool:
    """Whether a web source failed within DEAD_SOURCE_TTL."""
    failed = to_float(infolabel(f"Window(home).Property({_dead_key(url)})"))
    return 0 <= time.time() - failed < DEAD_SOURCE_TTL


def _mark_dead(url: str) -> None:
    """Note a web source's failure, for _dead."""
    window_property(_dead_key(url), str(time.time()))


def _dead_key(url: str) -> str:
    """The Home property a web source's failure is noted in, by Kodi's name for it."""
    return f"artwork_dead_{Path(xbmc.getCacheThumbName(url)).stem}"


# Web sources of served calls, fetched aside: each asker is served again when it lands.
FETCHES = Asides(kodi_copy, workers=2)


def sweep() -> None:
    """
    The daily sweep of rows keyed without their UNKEYED fields, for a thread of its
    own; a busy database is logged and left for the next day's.
    """
    try:
        ArtworkCacheManager(ArtworkCacheHandler()).sweep_unkeyed()
    except sqlite3.OperationalError as e:
        log.warning(f"artwork cache → sweep: {e}")
