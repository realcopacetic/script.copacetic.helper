# author: realcopacetic

"""
The API cache's front door: cached() answers from api_cache or fetches, one queue
per host with 429 holds; Asides runs served calls' fetches on threads of their own.
Used by every apis/ client and the plugin's served lists.
"""

import time
from collections import Counter, deque
from collections.abc import Hashable, Iterator
from contextlib import AbstractContextManager, contextmanager
from contextvars import ContextVar
from functools import partial
from threading import Lock, Thread
from typing import Any, Callable, Protocol

from xbmc import Monitor

from resources.lib.apis.http import HttpError
from resources.lib.shared import logger as log
from resources.lib.shared.sqlite import ApiCacheHandler
from resources.lib.shared.utilities import home

MAX_WAIT = 3
DAY = 86400
TTL_INVALID, TTL_DOWN = 7 * DAY, 300
# A 429 for one film or episode holds only that key, not TheIntroDB's queue.
ONE_MEDIA = "specific_media_usage_limit_exceeded"
# Asides threads share each queue, so a slot is read and taken under one lock.
_slots = Lock()
# Per thread, so one thread's cache-only hold leaves the service's others online.
_offline = ContextVar("cache_only", default=False)
_live = ContextVar("while_live", default=lambda: True)
_unanswered = ContextVar("busy_unanswered", default=None)
_page = ContextVar("page_open", default=lambda: False)
_series = ContextVar("in_series", default=False)
_sending = ContextVar("sending", default=lambda: None)


@contextmanager
def _scoped(var: ContextVar, value: Any) -> Iterator[Any]:
    """
    A context variable set to a value for a with block, then reset.

    :param var: The context variable.
    :param value: Its value while held, also the block's ``as`` value.
    """
    token = var.set(value)
    try:
        yield value
    finally:
        var.reset(token)


def cache_only() -> AbstractContextManager[bool]:
    """
    While held, cached answers whatever their age and fetches nothing: for a plugin
    call (its own interpreter) that must not wait on the network.
    """
    return _scoped(_offline, True)


def while_live(live: Callable[[], bool]) -> AbstractContextManager[Callable]:
    """
    While held, a call that waited its queue slot tests live again before asking:
    none goes out once the look-up it serves has stopped.

    :param live: The look-up's live test.
    """
    return _scoped(_live, live)


def in_series() -> AbstractContextManager[bool]:
    """
    While held, a queue is free again once a request of it is answered, not a second
    after it began: for one look-up's few requests, never two at a time.
    """
    return _scoped(_series, True)


def page_open() -> bool:
    """
    Whether the page an Asides fetch runs for is still open (an asker's Asker.open),
    so a 429's hold is worth waiting out again; False outside an Asides fetch.
    """
    return _page.get()()


def sending() -> None:
    """
    A request is about to go out: the masked askers of the Asides fetch it runs for
    show their wait from now; nothing outside an Asides fetch.
    """
    _sending.get()()


def busy_unanswered() -> AbstractContextManager[list[str]]:
    """
    While held, a call cached skips for a busy queue or leaves to a 429's hold answers
    None, not a stale answer, its key noted in the list given, for a caller that asks
    again only those; one dropped for Kodi's exit or a stopped look-up, None unnoted.
    """
    return _scoped(_unanswered, [])


def _unasked(key: str, payload: Any) -> Any:
    """
    A call left unasked: None, its key noted, under busy_unanswered; else the payload.

    :param key: api_cache key.
    :param payload: The answer as kept; None for none.
    :return: None or the payload.
    """
    if (unasked := _unanswered.get()) is None:
        return payload
    unasked.append(key)
    return None


# An answer of an unexpected shape fails as a request does.
FAILURES = (HttpError, LookupError, TypeError, AttributeError, ValueError)


def failure_ttl(exc: HttpError, invalid: int = TTL_INVALID) -> int:
    """
    Seconds before asking again after a failed request.

    :param exc: The failure.
    :param invalid: Seconds a bad or unknown id (400, 404) waits.
    :return: invalid for a bad id, 429's wait, else (token refused too) 5 minutes.
    """
    if exc.status in (400, 404):
        return invalid
    if exc.status == 429:
        return exc.retry_after or 60
    return TTL_DOWN


def cached(
    key: str, fetch: Callable[[], Any], ttl: tuple[int, int], queue: str = ""
) -> Any:
    """
    The answer for key, fetched when stale (never under cache_only) and cached per
    answer kind; a failure, or an answer of another shape, keeps a stale answer, or
    a different one a racing call stored. With a queue, one a second but in_series.

    :param key: api_cache key, "<source>:<kind>:<id>".
    :param fetch: Returns the shaped payload; raises HttpError.
    :param ttl: Seconds an answer stays fresh: (answer, empty answer).
    :param queue: Home property holding the epoch of the next free slot; "" for none.
    :return: The payload; None when unknown, or left unasked (busy_unanswered).
    """
    cache = ApiCacheHandler()
    payload, fresh = cache.get(key) or (None, False)
    if fresh or _offline.get():
        return payload
    source = key.partition(":")[0]
    if queue:
        with _slots:
            now = time.time()
            slot = max(now, float(home().getProperty(queue) or 0))
            if slot - now > MAX_WAIT:
                log.debug(f"{source} → busy for {slot - now:.0f}s, skipped {key}")
                return _unasked(key, payload)
            home().setProperty(queue, f"{slot + 1}")
        sending()
        if slot > now:
            log.debug(f"{source} → queued {slot - now:.1f}s {key}")
            if Monitor().waitForAbort(slot - now) or not _live.get()():
                # On exit or a stopped look-up, return None unnoted so the caller stops.
                return None if _unanswered.get() is not None else payload
            if held(queue):
                # A 429 hold began meanwhile: the key is asked again once it passes.
                return _unasked(key, payload)
            payload, fresh = cache.get(key) or (payload, False)
            if fresh:
                # Another plugin call fetched it while this one waited.
                return payload
    else:
        sending()
    try:
        payload = fetch()
    except FAILURES as exc:
        if not isinstance(exc, HttpError):
            log.warning(f"{source} → unexpected answer for {key}: {exc!r}")
            exc = HttpError(None)
        if exc.status == 401:
            log.warning(f"{source} → refused the token (401)")
        wait = failure_ttl(exc)
        if holding := exc.status == 429 and queue and exc.code != ONE_MEDIA:
            # Never move back other calls' reserved slots, nor a longer earlier hold.
            end = slot + wait
            with _slots:
                for prop in (queue, f"{queue}.held"):
                    last = float(home().getProperty(prop) or 0)
                    home().setProperty(prop, f"{max(end, last)}")
        # A racing call's fresh answer stands over this failure's stale payload.
        if (row := cache.get(key)) and row[1] and row[0] != payload:
            return row[0]
        # No row while the queue is held, so a call waiting it out asks again.
        if holding:
            return _unasked(key, payload)
        cache.put(key, payload, wait)
        return payload
    cache.put(key, payload, ttl[0] if payload else ttl[1])
    if queue and _series.get():
        with _slots:
            # Unless another call has taken the next slot, or a 429 holds it.
            if home().getProperty(queue) == f"{slot + 1}":
                home().setProperty(queue, f"{time.time()}")
    return payload


def pace(queue: str, seconds: float) -> None:
    """
    Keep a queue's next free slot at least seconds from now: for a host that limits
    each client's processing time, the next request waits as long as one took.

    :param queue: Home property holding the epoch of the next free slot.
    :param seconds: The request's time.
    """
    with _slots:
        later = time.time() + seconds
        if later > float(home().getProperty(queue) or 0):
            home().setProperty(queue, f"{later}")


def hold(queue: str) -> str:
    """The end of a queue's 429 hold, the latest cached recorded; "" for none."""
    return home().getProperty(f"{queue}.held")


def held(queue: str) -> bool:
    """Whether a 429 holds a queue now."""
    return float(hold(queue) or 0) > time.time()


def busy(queue: str) -> bool:
    """Whether a queue's next free slot is over MAX_WAIT away: cached skips a call."""
    return float(home().getProperty(queue) or 0) - time.time() > MAX_WAIT


class Asker(Protocol):
    """
    A served call's re-serve once its late answer lands, its settle once a masked wait
    ends with nothing new, its unsettle as one begins, and whether its page is still
    open (serve.py's Again).
    """

    # The Home property a settle writes; "" when a settle serves the call again.
    settled: str

    def __call__(self) -> None: ...

    def current(self) -> bool: ...

    def open(self) -> bool: ...

    def settle(self) -> None: ...

    def unsettle(self) -> None: ...


class Asides:
    """
    Fetches for served calls, each on a daemon thread, at most `workers`: one fetch
    per key while queued or running; askers hear of news or a drop, followers of any
    end. A dead network queues fetches rather than holding Kodi's exit.
    """

    def __init__(
        self,
        fetch: Callable[[Hashable, Callable[[], bool]], Any],
        workers: int = 1,
        open_only: bool = False,
    ) -> None:
        """
        A queue with no worker yet.

        :param fetch: Fetches a key's answer, given a test of its askers; None for none.
        :param workers: Threads at most.
        :param open_only: The test is whether an asker's page is open, not just current.
        """
        self.fetch, self.workers, self.running = fetch, workers, 0
        self.open_only = open_only
        # Key to its askers and the answer they were served meanwhile.
        self.asked = {}
        # Key to the askers told when its fetch ends, news or not.
        self.followers = {}
        # Key to the masked askers, settled by an answer that is no news.
        self.masked = {}
        # Askers whose news waits for another key they masked: one serve shows both.
        self.held = set()
        # Keys whose request went out: a masked asker joining one unsettles at once.
        self.sent = set()
        # Askers of ended fetches, counted per fetch, until they are told.
        self.telling = Counter()
        self.queue = deque()
        self.lock = Lock()

    def ask(
        self, key: Hashable, asker: Asker, stale: Any = None, masked: bool = False
    ) -> None:
        """
        Queue a key's fetch, once while it is queued or running, starting a worker if
        fewer than `workers` run; an asker meanwhile joins it.

        :param key: What to fetch.
        :param asker: The served call's re-serve; an equal one asks once.
        :param stale: The answer the asker served meanwhile: one equal to it is no news.
        :param masked: Its wait is masked: shown once a request goes out, ended by no news.
        """
        unsettled = False
        while True:
            with self.lock:
                # Joined in the hold that reads sent, so a request going out finds it.
                if not (masked and key in self.sent and not unsettled):
                    start = self._join(key, asker, stale, masked)
                    break
            # Outside the lock: an Again clears a Home property, a graphics-lock wait.
            asker.unsettle()
            unsettled = True
        if start:
            Thread(target=self._drain, daemon=True).start()

    def _join(self, key: Hashable, asker: Asker, stale: Any, masked: bool) -> bool:
        """
        Add an asker to a key's fetch, queueing it if none is; under the lock.

        :param key: What to fetch.
        :param asker: The served call's re-serve.
        :param stale: The answer the asker served meanwhile.
        :param masked: Its wait is masked.
        :return: Whether a worker is to start.
        """
        if masked:
            self.masked.setdefault(key, set()).add(asker)
        if key in self.asked:
            self.asked[key][0].add(asker)
            return False
        self.asked[key] = {asker}, stale
        self.queue.append(key)
        if self.running == self.workers:
            return False
        self.running += 1
        return True

    def join(self, key: Hashable, asker: Asker) -> bool:
        """
        Follow a key's fetch while it is queued or running: told once it ends, news or
        not, so a serve that masked its wait can show; none starts for it.

        :param key: What is fetched.
        :param asker: A served call's re-serve.
        :return: Whether it joined one.
        """
        with self.lock:
            if joined := key in self.asked:
                self.followers.setdefault(key, set()).add(asker)
        return joined

    def waits(self, asker: Asker) -> bool:
        """
        Whether an asker waits on a fetch queued, running or ended but not yet told, so
        its re-serve is to come.

        :param asker: A served call's re-serve.
        :return: True while it does.
        """
        with self.lock:
            return asker in self.telling or any(
                asker in askers for askers, _ in self.asked.values()
            )

    def tell(self, key: Hashable) -> None:
        """
        Part of a running key's answer landed: its askers serve what there is.

        :param key: What its fetch, the caller, is on.
        """
        with self.lock:
            askers = [*self.asked[key][0]]
        for asker in askers:
            asker()

    def _drain(self) -> None:
        """A worker: fetch queued keys in turn; it ends, in one hold, with the queue."""
        while True:
            with self.lock:
                if not self.queue:
                    self.running -= 1
                    return
                key = self.queue.popleft()
            try:
                self._turn(key)
            except Exception:
                log.exception(f"Asides → {key!r}")

    def _turn(self, key: Hashable) -> None:
        """
        One key's fetch, skipped when no asker is current. Askers hear news or that they
        moved on, followers any end. A current masked one settles on another answer, or
        on a failure or drop if it has a settled property; one masked elsewhere waits.

        :param key: What to fetch.
        """
        answer, skipped, failed = None, False, False
        try:
            with self.lock:
                # Skip and drop in one hold, so no asker joins in between.
                if skipped := not any(asker.current() for asker in self.asked[key][0]):
                    askers, stale = self.asked.pop(key)
                    followers = self.followers.pop(key, set())
                    masked = self.masked.pop(key, set())
                    self.telling.update(askers)
            if not skipped:
                live = self._open if self.open_only else self._wanted
                with (
                    _scoped(_page, partial(self._open, key)),
                    _scoped(_sending, partial(self._send, key)),
                ):
                    answer = self.fetch(key, partial(live, key))
        except Exception:
            failed = True
            # This is the worker's own thread, so nothing above would log it.
            log.exception(f"Asides → {key!r}")
        if not skipped:
            with self.lock:
                # Popped after the fetch, so a later ask of the key queues its own.
                askers, stale = self.asked.pop(key)
                self.sent.discard(key)
                followers = self.followers.pop(key, set())
                masked = self.masked.pop(key, set())
                self.telling.update(askers)
        # A missing answer is news when no asker was current, so each asks again.
        news = (answer is not None and answer != stale) or (
            answer is None and (skipped or not any(asker.current() for asker in askers))
        )
        # Dropped for a closed page: those moved on are owed their lists, as on a skip.
        dropped = self.open_only and answer is None and not (skipped or failed)
        gone = {asker for asker in askers if not asker.current()} if dropped else set()
        tell = askers if news else gone
        with self.lock:
            # Masked on another key still fetched: served now, it would bind unmasked.
            waiting = askers & set().union(*self.masked.values())
            self.held |= waiting & tell
            owed = (self.held & askers) - waiting
            self.held -= owed
        told = ((tell | owed) - waiting) | followers
        # An unchanged answer ends a masked wait, so no list stays pending; a failure or
        # a drop only where a settle serves nothing, as a re-serve would ask again.
        settled = set()
        if not news and (answer is not None or failed or dropped):
            settled = {
                asker
                for asker in masked - waiting - told
                if asker.current() and (answer is not None or asker.settled)
            }
        for call in (*told, *(asker.settle for asker in settled)):
            try:
                call()
            except Exception:
                # One asker's error must not stop the others being told.
                log.exception(f"Asides → {key!r}: an asker")
        with self.lock:
            self.telling -= Counter(askers)

    def _send(self, key: Hashable) -> None:
        """
        A request of a running key goes out: its masked askers unsettle, once a turn,
        so a fetch that ends without one (cached, or held) never dips their wait.
        """
        with self.lock:
            if key in self.sent:
                return
            self.sent.add(key)
            masked = [*self.masked.get(key, ())]
        # Outside the lock: an Again clears a Home property, a graphics-lock wait.
        for asker in masked:
            asker.unsettle()

    def _wanted(self, key: Hashable) -> bool:
        """Whether any asker of a running key still wants it: a fetch's live test."""
        with self.lock:
            return any(asker.current() for asker in self.asked[key][0])

    def _open(self, key: Hashable) -> bool:
        """
        Whether any asker of a running key still has its page open: page_open, and an
        open_only fetch's live test.
        """
        with self.lock:
            askers = [*self.asked[key][0]]
        # Outside the lock: a window's state is a graphics-lock wait.
        return any(asker.open() for asker in askers)
