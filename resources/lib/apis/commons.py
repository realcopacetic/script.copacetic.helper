# author: realcopacetic

"""
Wikimedia Commons pictures, each fetched once by the helper into its own folder, so
Kodi reads a local file and never asks Commons itself. Queued a second apart, one
at a time; a 429 holds the host. Used by shared/art_details.py.
"""

import hashlib
import io
import time
from contextlib import suppress
from pathlib import Path
from threading import Lock

from resources.lib.apis import http
from resources.lib.apis.cache import DAY, cached
from resources.lib.shared import logger as log
from resources.lib.shared.sqlite import ApiCacheHandler
from resources.lib.shared.utilities import ADDONDATA, replace_file

NEXT_CALL = "copacetic.commons_next"
FOLDER = Path(ADDONDATA, "commons")
# A file is fetched again after this, as the rails' answers are.
KEEP = 30 * DAY
# Seconds; Kodi's exit waits for a running request.
TIMEOUT = 10
# Asides threads share the host, so a request waits for another's to end.
_one = Lock()


def url(image: str, width: int) -> str:
    """A Commons file's URL, as Wikidata gives it, scaled to a width over https."""
    return f"{image.replace('http://', 'https://', 1)}?width={width}"


def _file(image: str, width: int) -> Path:
    """Where a picture at a width is kept, named by its URL's hash (its cache key's)."""
    return FOLDER / f"{hashlib.sha1(url(image, width).encode()).hexdigest()}.jpg"


def kept(image: str, width: int) -> str:
    """A picture's local file at a width; "" until it is fetched."""
    return str(file) if (file := _file(image, width)).exists() else ""


def refused(image: str, width: int) -> bool:
    """Whether a picture's fetch failed lately: it is asked again once its wait ends."""
    # A fetched picture's row is never fresh, so a fresh one is a failure's.
    row = ApiCacheHandler().get(f"commons:{_file(image, width).stem}")
    return bool(row and row[1])


def fetch(image: str, width: int) -> None:
    """
    Fetch a picture at a width into its file, unless kept or refused lately (a 404
    for a week, another failure for 5 minutes, a 429 for its hold): cached and queued.

    :param image: Its Commons URL, as Wikidata gives it.
    :param width: Its width in pixels.
    """
    if (file := _file(image, width)).exists():
        return

    def download() -> str:
        with _one:
            body = http.get_bytes(url(image, width), TIMEOUT)
        try:
            FOLDER.mkdir(exist_ok=True)
            replace_file(file, jpeg(body))
        except OSError as exc:
            # Not a picture PIL reads (Commons sends a narrower original whole: a PDF),
            # or a full disk: refused as a failed request is.
            log.warning(f"commons → not kept {url(image, width)}: {exc!r}")
            raise http.HttpError(None) from exc
        return file.name

    # Never fresh once fetched: the file is the answer, and a pruned one is asked again.
    cached(f"commons:{file.stem}", download, (0, 0), NEXT_CALL)


def jpeg(body: bytes) -> bytes:
    """A picture as a JPEG: one in another format (a PNG, GIF or TIFF) converted."""
    if body.startswith(b"\xff\xd8\xff"):
        return body
    from PIL import Image

    converted = io.BytesIO()
    Image.open(io.BytesIO(body)).convert("RGB").save(converted, "JPEG", quality=95)
    return converted.getvalue()


def prune() -> None:
    """Delete the pictures fetched over KEEP ago: the next serve asks again."""
    if not FOLDER.exists():
        return
    old = time.time() - KEEP
    for file in FOLDER.iterdir():
        # A part file a fetch renames in meanwhile is gone.
        with suppress(FileNotFoundError):
            if file.stat().st_mtime < old:
                file.unlink()
