# author: realcopacetic

"""
Wikimedia Commons pictures, each fetched once by the helper into its own folder, so
Kodi reads a local file and never asks Commons itself. Queued a second apart, one
at a time; a 429 holds the host. Used by shared/art_details.py.
"""

import hashlib
import io
import time
from pathlib import Path
from threading import Lock

from resources.lib.apis import http
from resources.lib.apis.cache import DAY, cached, held, hold
from resources.lib.art.policy import cache_box
from resources.lib.shared import logger as log
from resources.lib.shared.sqlite import ApiCacheHandler
from resources.lib.shared.utilities import IMAGES, replace_file

NEXT_CALL = "copacetic.commons_next"
FOLDER = Path(IMAGES, "commons")
# A file is fetched again after this, as the rails' answers are.
KEEP = 30 * DAY
# Bytes the daily prune trims the folder to, the latest fetched kept: a file's mtime
# is its fetch time, which KEEP is counted from.
CAP = 200 * 1024 * 1024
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


def _in(file: Path) -> bool:
    """Whether a picture's file is in: there and not empty (a power cut leaves one)."""
    try:
        return file.stat().st_size > 0
    except FileNotFoundError:
        return False


def kept(image: str, width: int) -> str:
    """A picture's local file at a width; "" until it is fetched."""
    return str(file) if _in(file := _file(image, width)) else ""


def refused(image: str, width: int) -> bool:
    """Whether a picture's fetch failed lately: it is asked again once its wait ends."""
    # A fetched picture's row is never fresh, so a fresh one is a failure's.
    row = ApiCacheHandler().get(f"commons:{_file(image, width).stem}")
    return bool(row and row[1])


def refuse(image: str, width: int) -> None:
    """Refuse a picture for the rest of the host's hold: one a 429 refused twice."""
    seconds = float(hold(NEXT_CALL) or 0) - time.time()
    ApiCacheHandler().put(f"commons:{_file(image, width).stem}", None, int(seconds) + 1)


def fetch(image: str, width: int) -> None:
    """
    Fetch a picture at a width into its file, unless kept or refused lately (a 404
    for a week, another failure for 5 minutes, a 429 for its hold): cached and queued.

    :param image: Its Commons URL, as Wikidata gives it.
    :param width: Its width in pixels.
    """
    if _in(file := _file(image, width)):
        return

    def download() -> str:
        with _one:
            # Fetched by another thread while this one waited, or a hold another
            # thread's 429 began: no request; "" keeps no refusal.
            if _in(file):
                return file.name
            if held(NEXT_CALL):
                return ""
            body = http.get_bytes(url(image, width), TIMEOUT)
        try:
            FOLDER.mkdir(parents=True, exist_ok=True)
            replace_file(file, jpeg(body, fit=True))
        except OSError as exc:
            # Not a picture PIL reads (Commons sends a narrower original whole: a PDF),
            # or a full disk: refused as a failed request is.
            log.warning(f"commons → not kept {url(image, width)}: {exc!r}")
            raise http.HttpError(None) from exc
        return file.name

    # Never fresh once fetched: the file is the answer, and a pruned one is asked again.
    cached(f"commons:{file.stem}", download, (0, 0), NEXT_CALL)


def jpeg(body: bytes, fit: bool = False) -> bytes:
    """
    A picture as a JPEG: one in another format (a PNG, GIF or TIFF) converted. With
    fit, no larger than Kodi's cached copy would be, as Kodi draws a kept file as is.
    """
    if (is_jpeg := body.startswith(b"\xff\xd8\xff")) and not fit:
        return body
    from PIL import Image

    with Image.open(io.BytesIO(body)) as image:
        box = cache_box(*image.size) if fit else image.size
        if is_jpeg and image.width <= box[0] and image.height <= box[1]:
            return body
        image = image.convert("RGB")
    image.thumbnail(box)
    converted = io.BytesIO()
    image.save(converted, "JPEG", quality=95)
    return converted.getvalue()


def prune() -> None:
    """
    Delete the pictures fetched over KEEP ago, and the oldest past the newest CAP
    bytes: the next serve asks again. A folder or file it can't read or delete is
    logged and passed over: the service's loop runs it.
    """
    try:
        files = [*FOLDER.iterdir()]
    except FileNotFoundError:
        return
    except OSError:
        log.exception("commons → prune")
        return
    found = []
    for file in files:
        try:
            found.append((file.stat(), file))
        except FileNotFoundError:
            # A part file a fetch renamed in meanwhile.
            continue
        except OSError:
            log.exception(f"commons → prune {file.name}")
    found.sort(key=lambda pair: pair[0].st_mtime, reverse=True)
    old, size = time.time() - KEEP, 0
    for stat, file in found:
        size += stat.st_size
        if stat.st_mtime < old or size > CAP:
            try:
                file.unlink(missing_ok=True)
            except OSError:
                log.exception(f"commons → prune {file.name}")
