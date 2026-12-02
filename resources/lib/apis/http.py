# author: realcopacetic

import json
from typing import Any
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit

from resources.lib.shared import logger as log
from resources.lib.shared.utilities import ADDON, to_int

USER_AGENT = (
    f"script.copacetic.helper/{ADDON.getAddonInfo('version')}"
    " ( https://github.com/realcopacetic/script.copacetic.helper )"
)


MAX_BODY = 8_000_000  # bytes read of an answer; a longer one is cut short
MAX_FILE = 64_000_000  # bytes a file may have: a picture at 3840 wide is 2 to 10 MB


class HttpError(Exception):
    """
    A failed request: HTTP status (None when unreachable), seconds to wait and the
    error body's "code" ("" when none).
    """

    def __init__(
        self, status: int | None, retry_after: int = 0, code: str = ""
    ) -> None:
        super().__init__(status)
        self.status, self.retry_after, self.code = status, retry_after, code


def _error_code(exc: HTTPError) -> str:
    """The error body's top-level "code" (TheIntroDB's reason), "" when none."""
    from http.client import HTTPException

    try:
        return str(json.loads(exc.read(MAX_BODY)).get("code") or "")
    except (OSError, ValueError, AttributeError, RecursionError, HTTPException):
        return ""  # unreadable, not JSON, or not an object


def get_json(
    url: str,
    params: dict | None = None,
    headers: dict | None = None,
    timeout: float = 5,
    body: Any = None,
) -> Any:
    """
    GET url with params (POST body as JSON when given) and decode its JSON, sending
    the helper's contact User-Agent. Logs one debug line: status and path.

    :param url: Endpoint URL without a query string.
    :param params: Query parameters.
    :param headers: Extra headers (e.g. Authorization).
    :param timeout: Seconds to wait for the server.
    :param body: JSON-serialisable request body; makes the request a POST.
    :return: Decoded JSON.
    :raises HttpError: On an HTTP error status, no connection or bad JSON.
    """
    answer = _read(
        "get_json",
        f"{url}?{urlencode(params)}" if params else url,
        {"Accept": "application/json", "Content-Type": "application/json"}
        | (headers or {}),
        timeout,
        MAX_BODY,
        None if body is None else json.dumps(body).encode(),
    )
    try:
        return json.loads(answer)  # cut short: bad JSON
    except (ValueError, RecursionError) as exc:
        log.debug(f"get_json → {exc!r} {urlsplit(url).path}")
        raise HttpError(None) from None


def get_bytes(url: str, timeout: float = 30) -> bytes:
    """
    GET a file whole, such as a picture, sending the helper's contact User-Agent.

    :param url: The file's URL, its query included.
    :param timeout: Seconds to wait for the server.
    :return: Its bytes.
    :raises HttpError: On an HTTP error status, no connection or over MAX_FILE.
    """
    if len(answer := _read("get_bytes", url, {}, timeout, MAX_FILE + 1)) > MAX_FILE:
        log.debug(f"get_bytes → over {MAX_FILE} bytes {urlsplit(url).path}")
        raise HttpError(None)
    return answer


def _read(
    caller: str,
    url: str,
    headers: dict,
    timeout: float,
    limit: int,
    data: bytes | None = None,
) -> bytes:
    """
    A request's answer, limit bytes at most, logging one debug line: status and path.
    An answer short of its Content-Length (cut off, or over limit) is a failure.

    :param caller: The line's prefix: get_json's is counted per source in testing.
    :param url: The URL, its query included.
    :param headers: Headers beside the User-Agent.
    :param timeout: Seconds to wait for the server.
    :param limit: The most bytes read; a longer answer is cut short.
    :param data: A POST body; None for a GET.
    :return: The answer's bytes.
    :raises HttpError: On an HTTP error status, no connection or a body cut short.
    """
    # Here, not at the top: every plugin call imports this module through apis/cache,
    # and these bring in ssl and email (about 30 ms), which only a request needs
    from http.client import HTTPException
    from urllib.request import Request, urlopen

    request = Request(url, data, headers={"User-Agent": USER_AGENT, **headers})
    path = urlsplit(url).path
    try:
        with urlopen(request, timeout=timeout) as response:
            log.debug(f"{caller} → {response.status} {path}")
            answer = response.read(limit)
            if response.length:  # its Content-Length not all read: cut off, or too long
                raise HTTPException(f"{response.length} bytes short")
            return answer
    except HTTPError as exc:  # before OSError: it is one
        log.debug(f"{caller} → {exc.code} {path}")
        wait = exc.headers.get("Retry-After") or exc.headers.get("X-RateLimit-Reset-In")
        raise HttpError(exc.code, to_int(wait), _error_code(exc)) from None
    except (OSError, ValueError, HTTPException) as exc:
        # URLError, timeout; a malformed URL; a body cut short (IncompleteRead too)
        log.debug(f"{caller} → {exc!r} {path}")
        raise HttpError(None) from None
