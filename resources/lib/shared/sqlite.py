# author: realcopacetic

"""
The add-on's SQLite caches, all in the one LOOKUPS file: artwork, clamped
text, API answers and story links, a handler each, one connection per thread. A
damaged file is deleted and made again.
"""

import json
import os
import sqlite3
import threading
import time
from contextlib import contextmanager, suppress
from datetime import timedelta
from pathlib import Path
from typing import Any, Collection, Iterator, Mapping

from resources.lib.shared import logger as log
from resources.lib.shared.utilities import LOOKUPS, create_dir, log_json

ART_DB_SCHEMA = (
    ("cache_key", "TEXT NOT NULL"),
    ("source_url", "TEXT NOT NULL"),
    ("process", "TEXT NOT NULL"),
    ("processed_path", "TEXT"),
    ("cached_file_hash", "TEXT"),
    ("width", "INTEGER"),
    ("height", "INTEGER"),
    ("opaque", "INTEGER"),
    ("blur_radius", "INTEGER"),
    ("edge_trim", "REAL"),
    ("darken_frame", "TEXT"),
    ("darken_rects", "TEXT"),
    ("darken_label", "TEXT"),
    ("darken_label_font", "TEXT"),
    ("darken_label_pitch", "INTEGER"),
    ("measure", "TEXT"),
    ("ratio", "REAL"),
    ("element_colors", "TEXT"),
    ("element_color", "TEXT"),
)
ART_DB_UNIQUE = ("cache_key",)

ART_DB_INDEXES = (("idx_source_url", ("source_url",)),)

ART_DB_FIELDS = tuple(name for name, _ in ART_DB_SCHEMA)

TRUNCATE_DB_SCHEMA = (
    ("cache_key", "TEXT NOT NULL UNIQUE"),
    ("result", "TEXT NOT NULL"),
    ("created_at", "INTEGER NOT NULL"),
)

TRUNCATE_DB_FIELDS = tuple(name for name, _ in TRUNCATE_DB_SCHEMA)

# sqlite3 refuses another thread's connection, so each thread keeps its own.
_threads = threading.local()
# (handler class, db path) pairs whose schema this process has checked.
_schemas = set()
# Held while a damaged file is replaced, and while a connection opens, so none opens
# a file being replaced; the new file's handlers enter it again.
_replacing = threading.RLock()


def damaged(error: sqlite3.DatabaseError) -> bool:
    """Whether an error says the file itself is bad, not locked or out of space."""
    return "malformed" in str(error) or "not a database" in str(error)


def _replace_damaged(path: str, inode: int) -> None:
    """
    Delete a damaged cache file and make every table again in a new one.

    :param path: The database file, one of the helper's own.
    :param inode: The damaged file's, as another thread may have replaced it already.
    """
    with _replacing:
        vars(_threads)["conns"].pop(path, None)
        try:
            if os.stat(path).st_ino != inode:
                return
            os.unlink(path)
        except OSError as e:
            # On Windows, another thread may have it open.
            log.error(f"sqlite → damaged {path} left as is: {e}")
            return
        for suffix in ("-wal", "-shm"):
            with suppress(OSError):
                os.unlink(f"{path}{suffix}")
        log.warning(f"sqlite → {path} was damaged: deleted and made again")
        _schemas.difference_update(key for key in list(_schemas) if key[1] == path)
        for handler in SQLiteHandler.__subclasses__():
            handler(path)


class _Connections(dict):
    """
    A thread's connections by path, closed as the thread ends: each is in a reference
    loop with its statement cache, so Python frees a dropped one only now and then.
    """

    def __del__(self) -> None:
        """The thread has ended, and its locals with it."""
        for conn in self.values():
            conn.close()


class _Connection(sqlite3.Connection):
    """A connection that replaces its file when a statement finds it damaged."""

    path, inode, closed = "", 0, False

    @contextmanager
    def _guard(self) -> Iterator[None]:
        """Replace the file if the block finds it damaged; that still raises."""
        try:
            yield
        except sqlite3.DatabaseError as e:
            if damaged(e):
                # Windows deletes no open file.
                self.closed = True
                self.close()
                _replace_damaged(self.path, self.inode)
            raise

    def execute(self, *args: Any) -> sqlite3.Cursor:
        """The statement's cursor."""
        with self._guard():
            return super().execute(*args)

    def rows(self, *args: Any) -> list[sqlite3.Row]:
        """Every row of a query, read here as a later one can meet the damage."""
        with self._guard():
            return super().execute(*args).fetchall()

    def __exit__(self, *error: Any) -> bool:
        """End the transaction, unless a damaged file closed the connection."""
        return False if self.closed else super().__exit__(*error)


class SQLiteHandler:
    """
    Base SQLite handler: one WAL connection per thread and file, kept for the thread,
    and shared CRUD helpers. Subclasses set TABLE_NAME, implement _initialize_database().
    """

    TABLE_NAME = None

    def __init__(self, db_path: str | None = None) -> None:
        """
        Initialise database path and ensure schema exists.

        :param db_path: Optional sqlite database path override.
        """
        self.db_path = db_path or LOOKUPS
        # Once per process and table, as the service builds handlers on every serve.
        if (key := (type(self), self.db_path)) not in _schemas:
            create_dir(str(Path(self.db_path).parent))
            try:
                self._initialize_database()
            except sqlite3.DatabaseError as e:
                if not damaged(e):
                    raise
                # In the file that has just replaced it.
                self._initialize_database()
            _schemas.add(key)

    def _initialize_database(self) -> None:
        """
        Create tables and indexes for the handler.
        Must be implemented by subclasses.
        """
        raise NotImplementedError

    @property
    def _conn(self) -> sqlite3.Connection:
        """
        This thread's connection to db_path, opened on first use and kept while the
        thread lives. WAL mode persists in the file, so it is set once per connection.
        """
        conns = vars(_threads).setdefault("conns", _Connections())
        if (conn := conns.get(self.db_path)) is None:
            with _replacing:
                conn = sqlite3.connect(self.db_path, timeout=5, factory=_Connection)
                conn.path, conn.inode = self.db_path, os.stat(self.db_path).st_ino
                conn.execute("PRAGMA journal_mode=WAL;")
                # No flush per commit: a power cut can lose a cache's last rows, never
                # corrupt a WAL file. Per connection, as SQLite doesn't keep it.
                conn.execute("PRAGMA synchronous=NORMAL;")
            conn.row_factory = sqlite3.Row
            # Kept only once it works.
            conns[self.db_path] = conn
        return conn

    def _insert_or_replace(
        self, columns: tuple[str, ...], values: tuple[Any, ...]
    ) -> None:
        """
        Insert or replace a row using dynamic columns.

        :param columns: Ordered column names to write.
        :param values: Ordered values matching the columns.
        """
        cols = ", ".join(columns)
        placeholders = ", ".join("?" for _ in columns)

        with self._conn as conn:
            conn.execute(
                f"""
                INSERT OR REPLACE INTO {self.TABLE_NAME} (
                    {cols}
                ) VALUES ({placeholders})
                """,
                values,
            )

    def _delete_where(self, where: str, params: tuple[Any, ...]) -> int:
        """
        Delete rows matching a WHERE clause.

        :param where: SQL WHERE clause (without the WHERE keyword).
        :param params: SQL parameters for the WHERE clause.
        :return: How many rows were deleted.
        """
        with self._conn as conn:
            return conn.execute(
                f"DELETE FROM {self.TABLE_NAME} WHERE {where}",
                params,
            ).rowcount

    def _get_one(
        self,
        where: str,
        params: tuple[Any, ...],
    ) -> dict[str, Any] | None:
        """
        Fetch a single row from a table.

        :param where: SQL WHERE clause (without the WHERE keyword).
        :param params: SQL parameters for the WHERE clause.
        :return: Row dict if found, else None.
        """
        rows = self._get_many(where, params)
        return rows[0] if rows else None

    def _get_many(
        self,
        where: str,
        params: tuple[Any, ...],
    ) -> list[dict[str, Any]]:
        """
        Fetch all rows matching a WHERE clause.

        :param where: SQL WHERE clause (without the WHERE keyword).
        :param params: SQL parameters for the WHERE clause.
        :return: List of row dicts (empty if no matches).
        """
        rows = self._conn.rows(f"SELECT * FROM {self.TABLE_NAME} WHERE {where}", params)
        return [dict(row) for row in rows]

    def clear_all(self) -> None:
        """
        Remove all rows from TABLE_NAME.
        Clears cached data entirely.
        """
        with self._conn as conn:
            conn.execute(f"DELETE FROM {self.TABLE_NAME}")

    def vacuum(self) -> None:
        """
        Rebuild the database file, then checkpoint the WAL that VACUUM wrote into,
        so the space freed by deletes returns to disk. Runs outside a transaction.
        """
        self._conn.execute("VACUUM")
        self._conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")


class ArtworkCacheHandler(SQLiteHandler):
    """
    Cache for processed artwork attributes.
    Stores paths, hashes, and color metadata.
    """

    TABLE_NAME = "artwork"

    def _initialize_database(self) -> None:
        """
        Create artwork cache table and indexes, adding any columns an older
        cache lacks so writes of every ART_DB_FIELDS column succeed.
        """
        cols_sql = ",\n".join(f"{name} {decl}" for name, decl in ART_DB_SCHEMA)
        unique_sql = ", ".join(ART_DB_UNIQUE)

        with self._conn as conn:
            conn.execute(f"""
                CREATE TABLE IF NOT EXISTS {self.TABLE_NAME} (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    {cols_sql},
                    UNIQUE ({unique_sql})
                )
                """)

            have = {
                row[1] for row in conn.execute(f"PRAGMA table_info({self.TABLE_NAME})")
            }
            missing = [(n, d) for n, d in ART_DB_SCHEMA if n not in have]
            for name, decl in missing:
                conn.execute(f"ALTER TABLE {self.TABLE_NAME} ADD COLUMN {name} {decl}")
            # An older cache: drop its rows from before two-pass, once.
            if missing:
                conn.execute(
                    f"DELETE FROM {self.TABLE_NAME}"
                    " WHERE process = 'analyze'"
                    " OR (process = 'darken' AND measure IS NULL)"
                )

            for idx_name, cols in ART_DB_INDEXES:
                idx_cols_sql = ", ".join(cols)
                conn.execute(f"""
                    CREATE INDEX IF NOT EXISTS {idx_name}
                    ON {self.TABLE_NAME}({idx_cols_sql})
                    """)

    def add_entry(self, attributes: dict[str, Any]) -> None:
        """
        Insert or replace an artwork cache record.

        :param attributes: Canonical artwork attributes for ART_DB_FIELDS.
        """
        row = tuple(attributes.get(col) for col in ART_DB_FIELDS)
        self._insert_or_replace(ART_DB_FIELDS, row)

    def get_entry(self, cache_key: str) -> dict[str, Any] | None:
        """
        Retrieve a cached artwork record by cache_key.

        :param cache_key: Unique key for a process+variant row.
        :return: Cached record dict, or None.
        """
        return self._get_one(
            where="cache_key = ?",
            params=(cache_key,),
        )

    def find_variants(
        self,
        source_url: str,
        process: str,
        variant: Mapping[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """
        Find rows for a sourceprocess whose stored variant fields equal `variant`.
        Used to identify stale rows when writing a new entry: same sourceprocessvariant
        but a different cache_key implies the underlying content has changed.

        :param source_url: Source URL column value.
        :param process: Process column value.
        :param variant: Variant field values to match exactly. None/empty matches all.
        :return: List of matching row dicts.
        """
        rows = self._get_many(
            where="source_url = ? AND process = ?",
            params=(source_url, process),
        )
        if not variant:
            return rows
        return [r for r in rows if all(r.get(k) == v for k, v in variant.items())]

    def delete_entry(self, cache_key: str) -> None:
        """
        Delete a single row by cache_key.

        :param cache_key: Unique key of the row to remove.
        """
        self._delete_where(
            where="cache_key = ?",
            params=(cache_key,),
        )

    def delete_sources(self, urls: Collection[str]) -> int:
        """
        Delete the rows made from these sources before Kodi cached them, keyed by URL;
        a row keyed by content misses once it changes, and its rewrite evicts the file.

        :param urls: Source URLs, in every form the skin may have passed.
        :return: How many rows were deleted.
        """
        if not urls:
            return 0
        where = (
            "cached_file_hash IS NULL AND "
            f"source_url IN ({', '.join('?' * len(urls))})"
        )
        return self._delete_where(where=where, params=tuple(urls))


class TruncateCacheHandler(SQLiteHandler):
    """Stores clamp_text results keyed by a hash of text and geometry."""

    TABLE_NAME = "truncate_cache"

    def _initialize_database(self) -> None:
        """Create the truncate cache table."""
        cols_sql = ",\n".join(f"{name} {decl}" for name, decl in TRUNCATE_DB_SCHEMA)
        with self._conn as conn:
            conn.execute(f"""
                CREATE TABLE IF NOT EXISTS {self.TABLE_NAME} (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    {cols_sql}
                )
                """)

    def get_entry(self, cache_key: str) -> str | None:
        """
        Retrieve a cached clamp result.

        :param cache_key: Hash of text, font, size, width and line count.
        :return: Clamped string, or None.
        """
        row = self._get_one(where="cache_key = ?", params=(cache_key,))
        return row["result"] if row else None

    def upsert_entry(self, cache_key: str, result: str) -> None:
        """
        Insert or replace a clamp result.

        :param cache_key: Hash of text, font, size, width and line count.
        :param result: Clamped string to store.
        """
        self._insert_or_replace(
            TRUNCATE_DB_FIELDS, (cache_key, result, int(time.time()))
        )


class ApiCacheHandler(SQLiteHandler):
    """
    Web API answers as JSON keyed "<api>:<what>:<id>"; the writer picks each
    row's expiry, a NULL payload is a negative entry, and reads never delete.
    """

    TABLE_NAME = "api_cache"

    def _initialize_database(self) -> None:
        """Create the API cache table and its expiry index; drop the old tmdb_cache."""
        with self._conn as conn:
            conn.execute(f"""
                CREATE TABLE IF NOT EXISTS {self.TABLE_NAME} (
                    key TEXT PRIMARY KEY,
                    payload TEXT,
                    expires_at INTEGER NOT NULL
                ) WITHOUT ROWID
                """)
            conn.execute(f"""
                CREATE INDEX IF NOT EXISTS idx_api_cache_expires
                ON {self.TABLE_NAME}(expires_at)
                """)
            # tmdb_cache was TMDb's own table before api_cache.
            conn.execute("DROP TABLE IF EXISTS tmdb_cache")

    def get(self, key: str) -> tuple[Any, bool] | None:
        """
        The cached answer for key, expired or not.

        :param key: Cache key.
        :return: (payload, fresh), payload None for a negative entry; None if absent.
        """
        if not (row := self._get_one(where="key = ?", params=(key,))):
            log.debug(f"api_cache → miss {key}")
            return None
        payload = row["payload"] and json.loads(row["payload"])
        fresh = row["expires_at"] > time.time()
        self._log(f"{'fresh' if fresh else 'stale'} {key}", payload)
        return payload, fresh

    def starting(self, prefix: str) -> list[tuple[str, Any]]:
        """
        Every row whose key starts with prefix, expired or not: a range on the key's
        index, exact, as a LIKE pattern would take a path's % or _ as wildcards.

        :param prefix: The keys' start.
        :return: (key, payload) pairs; payload None for a negative entry.
        """
        rows = self._get_many("key >= ? AND key < ?", (prefix, f"{prefix}\U0010ffff"))
        return [
            (row["key"], row["payload"] and json.loads(row["payload"])) for row in rows
        ]

    def put(self, key: str, payload: Any, ttl: int) -> None:
        """
        Store payload for key until ttl seconds from now.

        :param key: Cache key.
        :param payload: JSON-serialisable answer; None for a negative entry.
        :param ttl: Seconds the row stays fresh.
        """
        self._insert_or_replace(
            ("key", "payload", "expires_at"),
            (
                key,
                None if payload is None else json.dumps(payload, separators=(",", ":")),
                int(time.time()) + ttl,
            ),
        )
        self._log(f"stored {key} for {timedelta(seconds=ttl)}", payload)

    @staticmethod
    def _log(event: str, payload: Any) -> None:
        """
        One debug line: event and payload size; the payload itself with JSON logging.

        :param event: What happened, with the key.
        :param payload: The answer; None for a negative entry.
        """
        if payload is None:
            size = "negative"
        elif isinstance(payload, (list, dict)):
            size = f"{len(payload)} items"
        else:
            size = payload
        log.debug(f"api_cache → {event} ({size})")
        log_json(f"api_cache → {event}", payload)

    def clear(self, *patterns: str) -> None:
        """
        Delete rows whose key matches any of the SQL LIKE patterns, e.g. "tmdb:%".

        :param patterns: LIKE patterns.
        """
        if patterns:
            self._delete_where(" OR ".join(["key LIKE ?"] * len(patterns)), patterns)

    def drop(self, key: str) -> None:
        """
        Delete the row of exactly this key: a LIKE pattern (clear) would also take
        keys its % or _ match, or that differ only in case.

        :param key: Cache key.
        """
        self._delete_where("key = ?", (key,))

    def expire(self, *patterns: str) -> int:
        """
        Mark rows whose key matches any LIKE pattern stale: refetched when next read,
        still served if that fetch fails. A second past now, so prune keeps them.

        :param patterns: LIKE patterns.
        :return: How many rows were marked.
        """
        if not patterns:
            return 0
        where = " OR ".join(["key LIKE ?"] * len(patterns))
        with self._conn as conn:
            return conn.execute(
                f"UPDATE {self.TABLE_NAME} SET expires_at = ? WHERE {where}",
                (int(time.time()) - 1, *patterns),
            ).rowcount

    def expire_keys(self, keys: Collection[str]) -> int:
        """
        Mark the rows of exactly these keys stale, as expire does: one IN on the key's
        index, where a LIKE pattern a key would read the whole table for each.

        :param keys: Cache keys, exactly.
        :return: How many rows were marked.
        """
        if not keys:
            return 0
        with self._conn as conn:
            return conn.execute(
                f"UPDATE {self.TABLE_NAME} SET expires_at = ? "
                f"WHERE key IN ({', '.join('?' * len(keys))})",
                (int(time.time()) - 1, *keys),
            ).rowcount

    def expire_held(self, key: str, payload: Any) -> bool:
        """
        Mark key's row stale while it still holds payload, so an answer another call
        stored since stays fresh; a second past now, as expire.

        :param key: Cache key, exactly.
        :param payload: The answer the caller has (get, or what it put).
        :return: Whether the row was marked.
        """
        held = json.dumps(payload, separators=(",", ":"))
        with self._conn as conn:
            return bool(
                conn.execute(
                    f"UPDATE {self.TABLE_NAME} SET expires_at = ? "
                    "WHERE key = ? AND payload = ?",
                    (int(time.time()) - 1, key, held),
                ).rowcount
            )

    def prune(self, grace: int = 86400 * 30) -> None:
        """
        Delete rows expired more than grace seconds ago.

        :param grace: Seconds an expired row is kept to serve when a refresh fails.
        """
        self._delete_where("expires_at < ?", (int(time.time()) - grace,))


class StoryLinksHandler(SQLiteHandler):
    """
    What the library's films and shows are set in, about, filmed in, part of and won,
    their artists, and what its artists won, a row per value, keyed value first; and the
    library titles these are of, a row each in TITLES.
    """

    TABLE_NAME = "story_links"
    # Keyed by uid first, for the join; dbid, as a film added twice has two rows.
    TITLES = "library_titles"

    def _initialize_database(self) -> None:
        """Create the links and titles tables."""
        with self._conn as conn:
            conn.execute(f"""
                CREATE TABLE IF NOT EXISTS {self.TABLE_NAME} (
                    kind TEXT NOT NULL,
                    value TEXT NOT NULL,
                    media TEXT NOT NULL,
                    uid TEXT NOT NULL,
                    PRIMARY KEY (kind, value, media, uid)
                ) WITHOUT ROWID
                """)
            conn.execute(f"""
                CREATE TABLE IF NOT EXISTS {self.TITLES} (
                    media TEXT NOT NULL,
                    uid TEXT NOT NULL,
                    dbid INTEGER NOT NULL,
                    title TEXT NOT NULL,
                    asked INTEGER NOT NULL,
                    version INTEGER NOT NULL,
                    PRIMARY KEY (media, uid, dbid)
                ) WITHOUT ROWID
                """)

    def clear_all(self) -> None:
        """Remove the links and the titles at once, so a look under way finds neither."""
        with self._conn as conn:
            conn.execute(f"DELETE FROM {self.TABLE_NAME}")
            conn.execute(f"DELETE FROM {self.TITLES}")

    def match(self, media: str, titles: Collection[tuple[str, int, str]]) -> bool:
        """
        Match the titles to the library's, and drop the links of those gone.

        :param media: movie, tvshow or artist.
        :param titles: Each one's id, library id and title.
        :return: Whether any links went.
        """
        # Omega sends bytes that aren't UTF-8 as lone surrogates, which SQLite refuses.
        titles = [
            (uid, dbid, title.encode("utf-8", "replace").decode())
            for uid, dbid, title in titles
        ]
        with self._conn as conn:
            # Before the read, or a clear after it would be undone.
            conn.execute("BEGIN IMMEDIATE")
            asked = {
                row["uid"]: (row["asked"], row["version"])
                for row in conn.rows(
                    f"SELECT * FROM {self.TITLES} WHERE media = ?", (media,)
                )
            }
            conn.execute(f"DELETE FROM {self.TITLES} WHERE media = ?", (media,))
            conn.executemany(
                f"INSERT INTO {self.TITLES} VALUES (?, ?, ?, ?, ?, ?)",
                [(media, *title, *asked.get(title[0], (0, 0))) for title in titles],
            )
            return bool(
                conn.execute(
                    f"DELETE FROM {self.TABLE_NAME} WHERE media = ? AND uid NOT IN "
                    f"(SELECT uid FROM {self.TITLES} WHERE media = ?)",
                    (media, media),
                ).rowcount
            )

    def asked(self, media: str, version: int, since: int) -> set[str]:
        """
        The titles asked about lately.

        :param media: movie, tvshow or artist.
        :param version: What they are asked for now (put).
        :param since: The earliest time that counts.
        :return: Their ids.
        """
        rows = self._conn.rows(
            f"SELECT uid FROM {self.TITLES} "
            "WHERE media = ? AND version = ? AND asked >= ?",
            (media, version, since),
        )
        return {row["uid"] for row in rows}

    def media(self) -> set[str]:
        """The media that have titles."""
        rows = self._conn.rows(f"SELECT DISTINCT media FROM {self.TITLES}")
        return {row["media"] for row in rows}

    def put(
        self,
        media: str,
        found: Mapping[str, Collection[tuple[str, str]]],
        version: int,
    ) -> bool:
        """
        Replace titles' links, and mark them asked about now.

        :param media: movie, tvshow or artist.
        :param found: Each title's (kind, value) pairs by its id; empty for none.
        :param version: What they were asked for.
        :return: False if none of the titles is kept: cleared since match.
        """
        marks = ", ".join("?" * len(found))
        with self._conn as conn:
            kept = conn.execute(
                f"UPDATE {self.TITLES} SET asked = ?, version = ? "
                f"WHERE media = ? AND uid IN ({marks})",
                (int(time.time()), version, media, *found),
            ).rowcount
            if found and not kept:
                return False
            conn.execute(
                f"DELETE FROM {self.TABLE_NAME} WHERE media = ? AND uid IN ({marks})",
                (media, *found),
            )
            conn.executemany(
                f"INSERT OR IGNORE INTO {self.TABLE_NAME} VALUES (?, ?, ?, ?)",
                [(*pair, media, uid) for uid, pairs in found.items() for pair in pairs],
            )
        return True

    def shared(
        self, media: str, uid: str, pairs: Collection[tuple[str, str]]
    ) -> set[tuple[str, str]]:
        """
        Which values another title has too.

        :param media: The title's type: movie, tvshow or artist.
        :param uid: Its id.
        :param pairs: Its (kind, value) pairs.
        :return: Those of them another title shares.
        """
        if not pairs:
            return set()
        rows = self._conn.rows(
            f"""
            WITH chips(kind, value) AS (VALUES {", ".join(["(?, ?)"] * len(pairs))})
            SELECT kind, value FROM chips WHERE EXISTS (
                SELECT 1 FROM {self.TABLE_NAME} AS other
                WHERE other.kind = chips.kind AND other.value = chips.value
                AND NOT (other.media = ? AND other.uid = ?)
            )
            """,
            (*(part for pair in pairs for part in pair), media, uid),
        )
        return {(row["kind"], row["value"]) for row in rows}

    def titles(self, kind: str, value: str) -> list[tuple[str, int, str]]:
        """
        The library titles that share a value.

        :param kind: set, about, filmed, universe, award, artist_award or artist.
        :param value: Its Q-id, an award family's key, or an artist's MusicBrainz id.
        :return: Each one's media, library id and title, by media.
        """
        rows = self._conn.rows(
            f"SELECT media, dbid, title FROM {self.TABLE_NAME} "
            f"JOIN {self.TITLES} USING (media, uid) "
            "WHERE kind = ? AND value = ? ORDER BY media",
            (kind, value),
        )
        return [tuple(row) for row in rows]

    def by_id(self, media: str, uids: Collection[str]) -> list[tuple[str, int, str]]:
        """
        The library titles of these ids.

        :param media: movie, tvshow or artist.
        :param uids: The ids.
        :return: Each one's id, library id and title.
        """
        rows = self._conn.rows(
            f"SELECT uid, dbid, title FROM {self.TITLES} "
            f"WHERE media = ? AND uid IN ({', '.join('?' * len(uids))})",
            (media, *uids),
        )
        return [tuple(row) for row in rows]
