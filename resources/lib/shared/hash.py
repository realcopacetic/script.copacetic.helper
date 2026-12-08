"""
File and text hashes: a file's SHA-256, kept by path, mtime and size, and short
hashes for cache keys. Called by builders/, art/ (cache, editor, text) and
shared/helpers.py.
"""

import hashlib
import os
from functools import lru_cache
from pathlib import Path


def file_hash(file_path: str | Path) -> str | None:
    """
    Compute a SHA-256 file digest for cache validation.

    :param file_path: Absolute file path on disk.
    :return: SHA-256 hex digest, or None if file is missing.
    """
    digest = hashlib.sha256()
    try:
        with open(file_path, "rb") as f:
            while chunk := f.read(1 << 16):
                digest.update(chunk)
    except FileNotFoundError:
        return None
    return digest.hexdigest()


@lru_cache(maxsize=2048)
def _kept_digest(path: str, mtime_ns: int, size: int) -> str | None:
    """
    A file's SHA-256, kept by its identity: Kodi writes a re-cached thumb as a new
    file, so a kept digest is never stale (service-caches finding 6).

    :param path: Absolute file path on disk.
    :param mtime_ns: Its modification time, part of the key.
    :param size: Its size, part of the key.
    :return: SHA-256 hex digest, or None if it went before the read.
    """
    return file_hash(path)


def kept_hash(file_path: str | Path) -> str | None:
    """
    file_hash for a cached thumb: a file seen before at the same mtime and size
    reads no bytes. Not for files rewritten in place (the builder's outputs).

    :param file_path: Absolute file path on disk.
    :return: SHA-256 hex digest, or None if file is missing.
    """
    try:
        stat = os.stat(file_path)
    except FileNotFoundError:
        return None
    return _kept_digest(str(file_path), stat.st_mtime_ns, stat.st_size)


def short_hash(value: str, length: int = 8) -> str:
    """
    A stable prefix of a UTF-8 string's SHA-256 hex digest.

    :param value: Input string.
    :param length: Length of the returned hex digest prefix.
    :return: Short SHA-256 hex digest prefix.
    """
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:length]
