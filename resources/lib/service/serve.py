# author: realcopacetic

"""
Served focus calls: when an item settles the skin rings, naming lists and the
probe labels holding their params, and the warm service fills each list in turn.
Also turns slide families and typed lines. The ring: resources/docs/service/serve.md.
"""

import math
import secrets
import time
from itertools import chain, count, cycle, islice, takewhile
from threading import Event, Lock, RLock, Thread
from typing import Callable, NamedTuple

import xbmc
from xbmcgui import ListItem, Window, getCurrentWindowDialogId, getCurrentWindowId

from resources.lib.plugin.registry import runs_on
from resources.lib.shared import logger as log
from resources.lib.shared.parser import parse_plugin_argv
from resources.lib.shared.text import row_width
from resources.lib.shared.utilities import (
    condition,
    home,
    infolabel,
    plugin_path,
    to_float,
    topmost_window_id,
)

VERB = "serve"
# The window's load ring, without its is: the service's start.
LOAD = "serve_load"
# A dialog's load ring (window=), while it is still open.
LOAD_DIALOG = "serve_load_dialog"
PLUGIN = "plugin://script.copacetic.helper/?"
# A probe's "not yet" and "nothing for this item".
WAIT, NONE = "wait", "none"
# Seconds between looks while a dialog covers the window or a probe waits.
POLL = 0.1
# Seconds a probe may say wait before it counts
# as none, so a lost rail isn't watched forever.
WAIT_MAX = 5
# A slide shows for the dwell it replaces (4.8 s pause, 0.2 s fade), made LEAD s early.
DWELL = 5.0
LEAD = 1.5
# A row fit's bind timeout and poll, in seconds; Kodi binds on its next frame.
FIT_WAIT, FIT_POLL = 3.0, 0.02


def _ids(text: str) -> tuple[int, ...]:
    """
    A ring's dot-separated ids.

    :param text: The field's text.
    :return: The ids, in order.
    """
    return tuple(map(int, filter(None, text.split("."))))


class Request(NamedTuple):
    """
    One arrival, as the skin rang it: its lists and their probes in serving order, the
    Home property naming the arrival (mark) and its value at the ring (is), and how to
    serve it. again marks the helper's own re-serve.
    """

    lists: tuple[tuple[int, int], ...] = ()
    mark: str = ""
    value: str = ""
    # Seconds a newer ring may come first: a move's settle.
    wait: float = 0.0
    # The dialogs its lists are in; empty means the active window.
    windows: tuple[int, ...] = ()
    # The container whose item a bind names, read at the serve.
    item: str = ""
    # Bound back as Property(echo).
    echo: str = ""
    again: bool = False

    @classmethod
    def parse(cls, query: str) -> "Request":
        """
        A ring's fields: lists as <list>:<probe> pairs, ids dot-separated; no mark is
        the net's ring.

        :param query: The ring's query, past serve?.
        :return: The request.
        """
        params = parse_plugin_argv(["", "", query])
        pairs = filter(None, params.get("lists", "").split("."))
        return cls(
            tuple(tuple(map(int, pair.split(":"))) for pair in pairs),
            params.get("mark", ""),
            params.get("is", ""),
            int(params.get("wait") or 0) / 1000,
            _ids(params.get("window", "")),
            params.get("item", ""),
            params.get("echo", ""),
        )

    @property
    def ids(self) -> tuple[int, ...]:
        """Its lists, in serving order."""
        return tuple(list_id for list_id, _ in self.lists)

    @property
    def cursors(self) -> dict[str, str]:
        """Its mark by name, for a handler that keeps a settle's cursor."""
        return {self.mark: self.value}

    def live(self) -> bool:
        """Whether its mark is still the skin's: no arrival has come since."""
        return home_property(self.mark) == self.value


class Turn(NamedTuple):
    """A family to turn on the slides list its artwork row names, for that arrival."""

    request: Request
    window_id: int
    # The artwork list whose bind handed it.
    list_id: int
    # The slides list and its probe; empty for none.
    slides: tuple[int, ...]
    identity: str
    family: tuple[str, ...]


class Again(NamedTuple):
    """
    A served list's re-serve for its arrival, once a late answer lands (TMDb's,
    Deezer's); equal for one list and arrival, so a repeat serve asks once.
    """

    server: "Server"
    list_id: int
    value: str
    window_id: int

    def __call__(self) -> None:
        """Serve the list again, if its arrival still answers it."""
        self.server.again(self.list_id, self.value, self.window_id)

    def current(self) -> bool:
        """
        Whether its arrival still answers the list, so worth fetching for; never once
        the service stops (Kodi exiting), so nothing aside holds its exit.
        """
        return not self.server.stopped and self.server.current(
            self.value, self.window_id, self.list_id
        )


def home_property(key: str) -> str:
    """
    A Home property, through the kept Home: one graphics-lock wait, the GIL released
    (an infolabel read waits on the same lock holding it).

    :param key: Property name.
    :return: Its value, or empty.
    """
    return home().getProperty(key)


def _token(mark: str) -> str:
    """
    A new arrival's token, written to its mark first, as the skin writes a move's.

    :param mark: The Home property the ring names.
    :return: The token, the ring's is.
    """
    token = f"m{time.monotonic_ns()}"
    home().setProperty(mark, token)
    return token


def ring(message: str, **fields: str) -> None:
    """
    A ring from Python (a published search query, the view settings editor's row): the
    skin's message, with a new token in its mark as its is.

    :param message: The ring the skin passed: serve?…, with no is.
    :param fields: Fields to add (the editor's own window).
    """
    mark = Request.parse(message.partition("?")[2]).mark
    query = "".join(f"&{k}={v}" for k, v in (fields | {"is": _token(mark)}).items())
    xbmc.executebuiltin(f"NotifyAll({log.ADDON_ID},{message}{query})")


class _Fit(NamedTuple):
    """A row to measure (row_texts): the bind that asked, and what it writes."""

    window_id: int
    list_id: int
    # That list's bind token: the fit stands while it is the list's latest.
    bind: str
    # The row_fit it writes: the item's, kept over a re-serve of the same item.
    token: str
    # The probe's params.
    fields: dict[str, str]
    # What it measures: its probe text, is and item.
    item: tuple[str, str, str]


# Each list's newest bind token and each window's and list's last fit, for re-serves.
_FIT_LOCK = Lock()
_BINDS: dict[tuple[int, int], str] = {}
_FITS: dict[int, _Fit] = {}
_FIT_KEYS: dict[tuple[int, int], tuple[str, str, str, str]] = {}
# A run's own tokens: a counter after a prefix no earlier service run shares.
_RUN, _BIND_IDS = secrets.token_hex(3), count(1)
# Measures are numbered as they read the labels; per list, the last one written.
_MEASURES = count(1)
_WRITTEN: dict[tuple[int, int], tuple[str, int, str, str, tuple]] = {}


def _fit(fit: _Fit, land: tuple[int, str]) -> None:
    """
    A row's fit once its binds land: row_short and row_fit, if its bind is the list's
    latest and no later read wrote first. Failing, an unwritten token on the row's own
    bind writes fitting or its item's last measure; a re-measure's writes nothing.

    :param fit: The row, as its bind asked it.
    :param land: The list and bind to wait for: the row's, or a late answer's (_refit).
    """
    key = (fit.window_id, fit.list_id)
    latest = lambda: _BINDS.get(key) == fit.bind
    landed = lambda: _BINDS.get((fit.window_id, land[0])) == land[1]
    # What it writes: None until measured.
    short = None
    # Its number once it reads the labels; a later read is fresher.
    measure = 0
    try:
        # Its own bind lands too.
        held = {fit.list_id: fit.bind, land[0]: land[1]}
        reads = {
            f"Container({i}).ListItemAbsolute(0).Property(bind)": t
            for i, t in held.items()
        }
        until = time.monotonic() + FIT_WAIT
        while any(infolabel(read) != token for read, token in reads.items()):
            if not (latest() and landed()):
                # Bound again: that bind measures its own.
                return
            if time.monotonic() > until:
                # Covered (a menu reads instead), or left.
                return
            time.sleep(FIT_POLL)
        with _FIT_LOCK:
            measure = next(_MEASURES)
        fields = fit.fields
        width = row_width(fields["row_texts"], to_float(fields.get("row_fixed")))
        room = to_float(fields.get("row_width"), math.inf)
        short = "true" if width is not None and width > room else ""
        log.debug(f"Server → {fit.list_id} row: {width} of {room}")
    except Exception:
        log.exception(f"Server → {fit.list_id} row fit")
        # A failure, numbered or not.
        short, measure = None, 0
    finally:
        # Only the latest bind's last-read measure writes, never an older thread's.
        with _FIT_LOCK:
            bind, last, token, was, item = _WRITTEN.get(key, ("", 0, "", "", ()))
            # A failure keeps a written measure, else fails
            # open on its own bind or takes the last.
            if short is None and token != fit.token and land[0] == fit.list_id:
                short = was if item == fit.item else ""
            if short is not None and latest() and (bind != fit.bind or measure >= last):
                _WRITTEN[key] = (fit.bind, measure, fit.token, short, fit.item)
                window = Window(fit.window_id)
                window.setProperty("row_short", short)
                # Last, so row_short is current when row_fit changes.
                window.setProperty("row_fit", fit.token)


def _refit(window_id: int, list_id: int) -> None:
    """
    After a late answer bound into a window (an again, or one owed to its arrival), its
    last fit's row measured again once that bind lands, under the same token: the
    pill's word can change.

    :param window_id: The window bound into.
    :param list_id: The list just bound.
    """
    with _FIT_LOCK:
        fit, land = _FITS.get(window_id), _BINDS.get((window_id, list_id))
    if fit and land and fit.list_id != list_id:
        Thread(target=_fit, args=(fit, (list_id, land)), daemon=True).start()


class _Listener(xbmc.Monitor):
    """Hears the skin's rings; only records them (it can run inside a serve's wait)."""

    def __init__(self, ring: Callable[[Request], None]) -> None:
        super().__init__()
        self.ring = ring

    def onNotification(self, sender: str, method: str, data: str) -> None:
        """
        Kodi event hook: a ring from the skin.

        :param sender: Announcement sender.
        :param method: Other.serve?<fields>, or Other.serve bare.
        :param data: Unused.
        """
        verb, _, query = method.removeprefix("Other.").partition("?")
        if sender == log.ADDON_ID and verb == VERB:
            self.ring(Request.parse(query))


class Server:
    """
    A listener thread, a pipeline thread (the newest request wins) and a rotation
    thread (the newest family turns).
    """

    def __init__(self) -> None:
        self.request, self.rung, self.stopped = Request(), Event(), False
        # Guards again's test and ring against the listener's ring.
        self.lock = RLock()
        # When the newest request arrived, for the log.
        self.heard = 0.0
        # Each arrival's place (_key) → its last
        # arrival: one per window, one per dialog mark.
        self.last = {}
        # The window the newest arrival was served in.
        self.window = 0
        # Place → its arrival, once served whole.
        self.finished = {}
        # The running serve's place and unstarted
        # lists, and lists late answers asked again.
        self.ahead, self.asked = None, {}
        # A request is waiting or being served, so the net is let be.
        self.busy = False
        # The net rang: serve the top window's arrivals again.
        self.net = False
        # (window id, list) → the probe text its handler stopped on.
        self.failed = {}
        # (window id, list) → the arrival a late answer was refused for.
        self.owed = {}
        # Window id → the list its ongoing handler serves (the line).
        self.lines = {}
        # (window id, handler) → the list it last served.
        self.infos = {}
        # Binds so far: a net serve that adds none quiets its window.
        self.binds = 0
        # Window id → its probes' texts when a net bound nothing: let be till one moves.
        self.quiet = {}
        # The family last handed, and news of it.
        self.turn, self.handed = None, Event()
        # (window id, artwork list) → its last bind's turn, for a repeat.
        self.kept = {}
        Thread(target=self._listen, daemon=True).start()
        Thread(target=self._work, daemon=True).start()
        Thread(target=self._rotate, daemon=True).start()

    def stop(self) -> None:
        """Release the threads: the listener within a second, the others at once."""
        self.stopped = True
        self.rung.set()
        self.handed.set()

    def again(self, list_id: int, value: str = "", window_id: int = 0) -> None:
        """
        Serve a list again for the arrival that answers it (the helper's own events: an
        album's play counts, TMDb's answer) once the worker is free, never cutting a
        serve; if another ring has the list or the window, it is owed to the arrival.

        :param list_id: The list to serve.
        :param value: The arrival that asked, if only while it answers the list.
        :param window_id: Its window; none: the topmost one served, else the active.
        """
        with self.lock:
            window_id = self._served(window_id)
            owner = self._owner(window_id, list_id)
            if not (
                owner and self.current(value or owner[1].value, window_id, list_id)
            ):
                # A newer ring has it: the arrival's next ring serves it.
                if value and window_id:
                    self.owed[(window_id, list_id)] = value
                return
            place, arrival = owner
            # The line follows, as a late answer can change its label (a tagline).
            asked = {list_id, *({self.lines.get(window_id)} & {*arrival.ids})}
            # The serve in hand is for this place.
            if (ahead := self.ahead) and ahead[0] == place:
                reached = asked & {*ahead[1]}
                asked -= reached
                # A repeat or the net would read them as held.
                if not ahead[2]:
                    self.owed.update({(window_id, i): arrival.value for i in reached})
            if asked:
                self.asked.setdefault(place, set()).update(asked)
            # Otherwise once the worker is free.
            if not (self.busy or self.rung.is_set()):
                self._again()

    def current(self, value: str, window_id: int, list_id: int) -> bool:
        """
        Whether an arrival still answers a list: its window's newest naming it, in the
        window rung last, and no ring waiting names it (which serves it anyway).

        :param value: The arrival's value (is).
        :param window_id: Its window.
        :param list_id: The list.
        :return: True while it does.
        """
        with self.lock:
            owner = self._owner(window_id, list_id)
            pending = self.request
            # A ring heard, not yet served, naming the list (none: its window's lists).
            taken = (
                pending.value != value
                and not pending.again
                and pending not in self.last.values()
                and (list_id in pending.ids or not pending.lists)
            )
            return (
                window_id == self.window
                and bool(owner)
                and owner[1].value == value
                and not taken
            )

    def served(self, info: str) -> int:
        """
        The list the topmost window served last with a handler (an album's bar), for
        again.

        :param info: The handler's name.
        :return: The list's id; 0 for none.
        """
        with self.lock:
            return self.infos.get((self._served(), info), 0)

    def _served(self, window_id: int = 0) -> int:
        """
        A window the service has served: the one asked, else the topmost served, else
        the active one.

        :param window_id: The window asked; 0 for none.
        :return: Its id; 0 for none served.
        """
        ids = (window_id,) if window_id else (topmost_window_id(), getCurrentWindowId())
        served = {window for window, _ in self.last}
        return next((i for i in ids if i in served), 0)

    @staticmethod
    def _key(window_id: int, request: Request) -> tuple[int, str]:
        """
        Where an arrival is kept: a window's alone (its rings follow one focus), a
        dialog's by its mark (an info dialog's own item and its rails both stand).

        :param window_id: The window it was served in.
        :param request: The arrival.
        :return: Its window id and mark; no mark for a window's.
        """
        return window_id, request.mark if request.windows else ""

    def _keep(self, place: tuple[int, str], request: Request) -> None:
        """
        Keep a new arrival, its window's newest; an older one whose lists it names
        all answers nothing more and goes. Under the lock.

        :param place: Where it is kept (_key).
        :param request: The arrival.
        """
        gone = [
            key
            for key, older in self.last.items()
            if key[0] == place[0] and {*older.ids} <= {*request.ids}
        ]
        for key in (*gone, place):
            older = self.last.pop(key, None)
            self.finished.pop(key, None)
            # Unserved late answers: a new arrival serves
            # afresh; the same one rung again owes them.
            if (asked := self.asked.pop(key, ())) and older.value == request.value:
                self.owed.update({(place[0], i): request.value for i in asked})
        self.last[place] = request
        self.window = place[0]

    def _arrivals(self, window_id: int) -> list[tuple[tuple[int, str], Request]]:
        """
        A window's arrivals, newest first, each with only the lists no newer one names;
        one left with none is dropped. Under the lock.

        :param window_id: The window.
        :return: Each arrival's place (_key) and the arrival, cut to its own lists.
        """
        named, arrivals = set(), []
        for place, request in reversed(self.last.items()):
            if place[0] != window_id:
                continue
            if lists := tuple(pair for pair in request.lists if pair[0] not in named):
                arrivals.append((place, request._replace(lists=lists)))
            named.update(request.ids)
        return arrivals

    def _owner(
        self, window_id: int, list_id: int
    ) -> tuple[tuple[int, str], Request] | None:
        """
        The arrival that answers a list: its window's newest naming it. Under the lock.

        :param window_id: The window.
        :param list_id: The list.
        :return: Its place (_key) and the arrival, cut to its own lists; None for none.
        """
        return next((a for a in self._arrivals(window_id) if list_id in a[1].ids), None)

    def _again(self) -> None:
        """
        With the worker free, ring the first arrival a late answer asked for: the lists
        asked, all its own if its serve stopped short. Those of a window another ring has
        since, or that a newer ring names, are owed to its next ring. Under the lock.
        """
        while self.asked:
            place = next(iter(self.asked))
            ids = self.asked.pop(place)
            arrival = dict(self._arrivals(place[0])).get(place)
            owned = {*arrival.ids} if arrival and place[0] == self.window else set()
            value = self.last[place].value
            self.owed.update({(place[0], i): value for i in ids - owned})
            if not owned:
                continue
            whole = self.finished.get(place) is self.last[place]
            lists = tuple(p for p in arrival.lists if p[0] in ids or not whole)
            if lists:
                self._ring(arrival._replace(lists=lists, again=True))
                return

    def _cut(self, request: Request, start: int) -> None:
        """
        A serve that ended short: an again a newer ring cut has its lists from start
        on asked again (not one whose window closed, or the service's stop).

        :param request: The serve that ended.
        :param start: Its first list not bound.
        """
        with self.lock:
            if self.request is not request:
                self._requeue(request, start)

    def _requeue(self, request: Request, start: int) -> None:
        """
        An again cut before its binds: its lists from start on wait for the worker
        again, while its arrival is kept (a dialog opened over it may write its mark;
        a new arrival there drops them, its own rung again owes them). Under the lock.

        :param request: The again.
        :param start: Its first list not bound.
        """
        if not request.again:
            return
        for place, kept in self.last.items():
            if kept.value == request.value and place == self._key(place[0], request):
                self.asked.setdefault(place, set()).update(request.ids[start:])

    def _idle(self) -> None:
        """The worker is free: the net may ring, as may a late answer asked meanwhile."""
        with self.lock:
            self.busy = False
            if not self.rung.is_set():
                self._again()

    def _ring(self, request: Request) -> None:
        """
        Hand the worker the newest request; the net's ring is let be while one waits
        or is served, which answers it.

        :param request: The arrival heard; no mark: the net's.
        """
        with self.lock:
            if not request.mark:
                if not (self.busy or self.rung.is_set()):
                    self.heard, self.net = time.perf_counter(), True
                    self.rung.set()
                return
            # An again rung, not yet taken.
            if self.rung.is_set() and not self.net:
                self._requeue(self.request, 0)
            self.request, self.heard, self.net = request, time.perf_counter(), False
            # A ring: the net may heal what it binds.
            self.quiet.clear()
            self.rung.set()

    def _listen(self) -> None:
        """Made here: Kodi calls a Monitor back on the thread that created it."""
        listener = _Listener(self._ring)
        # Once it hears, so a load after this rings it.
        self._load()
        while not self.stopped and not listener.waitForAbort(1):
            pass

    @staticmethod
    def _texts(requests: list[Request]) -> tuple[str, ...]:
        """
        Requests' probes' texts now, for the net's quiet test.

        :param requests: The window's arrivals, as the net serves them.
        :return: Each probe's text, in serving order.
        """
        return tuple(
            infolabel(f"Control.GetLabel({probe})")
            for request in requests
            for _, probe in request.lists
        )

    def _load(self) -> None:
        """
        The loads rang before the service could hear them (Kodi start, a restart), under
        new tokens: a dialog's still open is rung, its window's kept for the net once
        it closes; else the window's is rung.
        """
        window, dialog = (
            Request.parse(message.partition("?")[2]) if message else None
            for message in map(home_property, (LOAD, LOAD_DIALOG))
        )
        if dialog and not any(
            condition(f"Window.IsActive({w})") for w in dialog.windows
        ):
            # Closed since its load.
            dialog = None
        if window and dialog:
            with self.lock:
                place = self._key(getCurrentWindowId(), window)
                self.last[place] = window._replace(value=_token(window.mark))
        if request := dialog or window:
            self._ring(request._replace(value=_token(request.mark)))

    def _work(self) -> None:
        """Serve each newest request; a ring during a serve or a move's wait wins."""
        import resources.lib.plugin.handlers  # noqa: F401 warm before the first ring

        while True:
            self._idle()
            self.rung.wait()
            # Before the clear, so a net ring in between is let be.
            self.busy = True
            # Clear and take in one hold, so a ring between finds rung set.
            with self.lock:
                self.rung.clear()
                if self.stopped:
                    return
                request, net, self.net = self.request, self.net, False
                # The top window's arrivals as they were, newest first.
                if net:
                    window_id = topmost_window_id()
                    requests = [arrival for _, arrival in self._arrivals(window_id)]
                else:
                    requests = [request]
            if not requests:
                continue
            # Before the serve: what it answers.
            texts = net and self._texts(requests)
            if net and self.quiet.get(window_id) == texts:
                # No probe has changed since a net found nothing to bind.
                continue
            # A move's settle (not an again's, which keeps its arrival's wait).
            moving = not (net or request.again) and request.wait
            if moving and self.rung.wait(request.wait):
                # Still moving: the next ring restarts the wait.
                continue
            binds = self.binds
            for request in requests:
                if net:
                    with self.lock:
                        if self.rung.is_set():
                            # A ring since has the window.
                            break
                        self.request = request
                try:
                    # One bad item costs one serve.
                    self._serve(request, net)
                except Exception:
                    log.exception(f"{self.__class__.__name__} → serve {request}")
                # A serve stopped short has none ahead either.
                self.ahead = None
            # Nothing it can bind: let be till a probe moves, if none moved meanwhile.
            if net and self.binds == binds and self._texts(requests) == texts:
                with self.lock:
                    # A ring since has the window.
                    if not self.rung.is_set():
                        log.debug(f"{self.__class__.__name__} → net let be: {texts}")
                        self.quiet[window_id] = texts

    def _serve(self, arrival: Request, net: bool = False) -> None:
        """
        Each list in turn while the arrival is the newest and live, in its window; one
        covered before its bind is owed. With no lists: the window's newest arrival
        again, under this arrival's mark.

        :param arrival: The request heard.
        :param net: The net's ring: a list whose handler stopped on this text is let be.
        """
        if not (window_id := self._window(arrival)):
            self._cut(arrival, 0)
            return
        request = arrival
        if not arrival.lists:
            with self.lock:
                kept = (
                    r for (w, _), r in reversed(self.last.items()) if w == window_id
                )
                newest = next(kept, None)
            if not newest:
                return
            request = arrival._replace(lists=newest.lists)
        place = self._key(window_id, request)
        with self.lock:
            # Its late answers are current again (a dialog closed with no ring).
            if net:
                self.window = window_id
            elif not request.again:
                # An again or the net serves a kept arrival.
                self._keep(place, request)
        stale = lambda: self.request is not arrival or not request.live()
        # Lists that already held their answer.
        held = []
        for i, (list_id, probe) in enumerate(request.lists):
            self.ahead = place, request.ids[i + 1 :], request.again
            retried = False
            while (params := self._turn(probe, window_id, stale)) is not None:
                if not params:
                    # Not mounted in this window.
                    break
                fields = parse_plugin_argv(["", "", params.removeprefix(PLUGIN)])
                info = fields.get("info", "")
                # A line types on past its answer.
                line = runs_on(info)
                # An again always serves; a line only once it no longer stands.
                if (line or not request.again) and self._answers(
                    request, window_id, list_id, params, line
                ):
                    held.append(list_id)
                    # It holds its family too: turned again
                    # if its turn ended, kept if it turns.
                    if fields.get("slides") and (
                        kept := self.kept.get((window_id, list_id))
                    ):
                        self._hand(kept._replace(request=request))
                    break
                if net and self.failed.get((window_id, list_id)) == params:
                    # Its handler stopped on this text, so the net lets it be.
                    break
                if line:
                    with self.lock:
                        self.lines[window_id] = list_id
                        # A late answer came while the line
                        # waited: its lists first, then the line.
                        if late := bool(self.asked.get(place, set()) - {list_id}):
                            self.asked[place].add(list_id)
                    if late:
                        break
                # Beside the probe: the item it was read for.
                item = self._item(request)
                again = Again(self, list_id, request.value, window_id)
                # A line outlives its serve: only the service's stop ends it here.
                superseded = (lambda: self.stopped) if line else stale
                started = time.perf_counter()
                items = (
                    self._handle(
                        params,
                        superseded,
                        again,
                        request.cursors,
                        window_id if request.windows else 0,
                    )
                    if params != NONE
                    else []
                )
                handled = time.perf_counter()
                if stale():
                    self._cut(request, i)
                    # A move came, so a ring follows.
                    return
                if items is None and not retried:
                    # Its guard or reads met a dialog and
                    # nothing rings after: read again on top.
                    retried = True
                    continue
                if items is None:
                    # Stopped twice on this text: the net lets it be and goes on.
                    self.failed[(window_id, list_id)] = params
                    if not net:
                        return
                    break
                # A started line binds under a dialog too, as its item holds no reads.
                if line or topmost_window_id() == window_id:
                    # A late answer: an again, or one owed to this arrival's next ring.
                    late = request.again or (
                        self.owed.get((window_id, list_id)) == request.value
                    )
                    self._bind(
                        window_id,
                        list_id,
                        items,
                        request.value,
                        item,
                        request.echo,
                        params,
                        again=late,
                    )
                    # A late answer can change a measured row.
                    if late:
                        _refit(window_id, list_id)
                    with self.lock:
                        self.binds += 1
                        # Its probes moved on.
                        self.quiet.pop(window_id, None)
                        self.failed.pop((window_id, list_id), None)
                        self.owed.pop((window_id, list_id), None)
                        if info:
                            self.infos[(window_id, info)] = list_id
                    # Format: <list>:<probe>.
                    slides = fields.get("slides", "")
                    if slides or (self.turn and self.turn[1:3] == (window_id, list_id)):
                        pair = tuple(map(int, slides.split(":"))) if slides else ()
                        family = self._family(items) if slides else ("", ())
                        turn = Turn(request, window_id, list_id, pair, *family)
                        self._hand(turn)
                        self.kept[(window_id, list_id)] = turn
                    log.debug(
                        f"{self.__class__.__name__} → {list_id} served: "
                        f"{(started - self.heard) * 1000:.0f}ms ring to start, "
                        f"{(handled - started) * 1000:.0f}ms handler, "
                        f"{(time.perf_counter() - handled) * 1000:.0f}ms bind, "
                        f"{request.mark} {request.value}"
                    )
                    break
            else:
                self._cut(request, i)
                return
        if held:
            log.debug(
                f"{self.__class__.__name__} → repeat, not served: "
                f"{'.'.join(map(str, held))} {request.value}"
            )
        with self.lock:
            self.ahead = None
            # Its arrival served whole, so its next again serves only the lists asked.
            self.finished[place] = self.last.get(place)

    def _answers(
        self, request: Request, window_id: int, list_id: int, params: str, line: bool
    ) -> bool:
        """
        Whether a list already holds its answer: bound for this arrival from the same
        probe text (a layout rebuilt, the info tabs' return) and owed no late answer; a
        line, the same text while it stands. Read with the window on top.

        :param request: The resolved request.
        :param window_id: Window the request is for.
        :param list_id: The served list.
        :param params: Its probe's text now.
        :param line: Whether its handler is ongoing.
        :return: True when serving it again would bind what it holds.
        """
        # The first item, which the bind marks, as a list on screen may be scrolled.
        bound = f"Container({list_id}).ListItemAbsolute(0).Property"
        if infolabel(f"{bound}(params)") != params:
            return False
        if line:
            return not self._retired(params)
        return self.owed.get((window_id, list_id)) != request.value and (
            infolabel(f"{bound}(current)") == request.value
        )

    def _window(self, arrival: Request) -> int:
        """
        The window a request's lists are in: the active window, or the one of the
        dialogs it names on top, waited for under a menu (which of two stacked is meant
        shows only once it closes); 0 once none is open or the request is over.

        :param arrival: The request heard.
        :return: The window id, or 0.
        """
        if not arrival.windows:
            return getCurrentWindowId()
        while self.request is arrival and not self.stopped:
            if (top := getCurrentWindowDialogId()) in arrival.windows:
                return top
            if not any(condition(f"Window.IsActive({w})") for w in arrival.windows):
                # The dialog closed.
                return 0
            if self.rung.wait(POLL):
                # A newer ring: rung stays set for the worker.
                return 0
        return 0

    @staticmethod
    def _item(request: Request) -> str:
        """
        The item served, as list/position/dbid/: the container the ring names, read
        now (a cursor names its list), so a return to it reads as served; else the
        part of is before its visit, empty for a token.

        :param request: The resolved request.
        :return: The item, or empty.
        """
        if not request.item:
            head, slash, _ = request.value.rpartition("/")
            # No visit, so a kept item matches.
            return head + slash
        if not (list_id := request.item.partition("/")[0]):
            return ""
        position, dbid = (
            infolabel(f"Container({list_id}).{label}")
            for label in ("CurrentItem", "ListItem.DBID")
        )
        return f"{list_id}/{position}/{dbid}/"

    @staticmethod
    def _retired(params: str) -> bool:
        """
        Whether the line a typewriter probe names is gone since it typed (the skin's
        scroll, a reset, its own stop): the same line then types again.

        :param params: The probe's text.
        :return: True once its control's lease says so.
        """
        from resources.lib.shared.helpers import TypewriterAnimation

        query = params.removeprefix(PLUGIN)
        target_id = parse_plugin_argv(["", "", query]).get("target_id")
        return bool(target_id) and TypewriterAnimation.retired(target_id)

    def _turn(
        self, probe: int, window_id: int, stale: Callable[[], bool]
    ) -> str | None:
        """
        A list's probe once its window is on top (under a dialog Python reads the
        dialog's controls) and the probe doesn't say wait.

        :param probe: The served list's probe.
        :param window_id: Window the request is for.
        :param stale: Whether the request is over.
        :return: The probe's text (empty: skip it); None once the request is over.
        """
        # From the first wait read; time under a dialog doesn't count.
        until = None
        while not (self.stopped or stale()):
            if topmost_window_id() == window_id:
                params = infolabel(f"Control.GetLabel({probe})")
                if topmost_window_id() != window_id:
                    # Read under a dialog that opened meanwhile: wait it out.
                    continue
                if params != WAIT:
                    return params
                if until is None:
                    log.debug(f"{self.__class__.__name__} → {probe} says wait")
                    until = time.monotonic() + WAIT_MAX
                if time.monotonic() > until:
                    log.debug(f"{self.__class__.__name__} → {probe} waited out: none")
                    return NONE
            elif not self._open(window_id):
                # Left, or the dialog closed.
                return None
            if self.rung.wait(POLL):
                # A newer ring: rung stays set for the worker.
                return None
        return None

    @staticmethod
    def _open(window_id: int) -> bool:
        """
        Whether a request's window is still up under whatever covers it: the active
        window, or a dialog still open.

        :param window_id: Window the request is for.
        :return: True while it is.
        """
        return getCurrentWindowId() == window_id or condition(
            f"Window.IsVisible({window_id})"
        )

    @staticmethod
    def _handle(
        params: str,
        superseded: Callable[[], bool],
        again: Again,
        cursors: dict[str, str] | None = None,
        window: int = 0,
    ) -> list[tuple] | None:
        """
        Run the handler a probe names, through plugin/main.py's dispatch; an error
        answers nothing (the blank item), so the skin's readers aren't held.

        :param params: The probe's text: info=…&… (a plugin URL's prefix is dropped).
        :param superseded: Whether a newer arrival has come, the guard's first test.
        :param again: Serves the list again for this arrival (TMDb's late answer).
        :param cursors: The arrival's mark by name (Request.cursors).
        :param window: The dialog its ring named, for a dialog serve; 0 for none.
        :return: Its items, none for an unknown info; None if its guard stopped it.
        """
        # Imported here, as the service loads without the plugin stack.
        from resources.lib.plugin.opts import ART_URLS
        from resources.lib.plugin.registry import info_handler

        query = params.removeprefix(PLUGIN)
        try:
            parsed = parse_plugin_argv(["", "", query], raw=ART_URLS)
            handler = info_handler(parsed, superseded, again, query, cursors, window)
            return handler() if handler else []
        except Exception:
            log.exception(f"Server → handler for {query}")
            return []

    @staticmethod
    def _family(items: list[tuple]) -> tuple[str, tuple[str, ...]]:
        """
        An artwork bind's identity and multiart family, read off its item (no GUI read).

        :param items: The handler's items, as bound.
        :return: The identity and the family's URLs, main first; empty for none.
        """
        if not items:
            return "", ()
        listitem = items[0][1]
        keys = chain(("multiart",), (f"multiart{i}" for i in count(1)))
        family = tuple(takewhile(bool, map(listitem.getArt, keys)))
        return listitem.getProperty("identity"), family

    def _hand(self, turn: Turn) -> None:
        """
        Give the rotation an artwork list's new bind: its family turns from slide 1
        (slide 0 is the list's own art), a family of one stops the last, and an again
        of the same arrival, lists, identity and family keeps the turn and its dwell.

        :param turn: The bind's arrival, window, lists, identity and family.
        """
        if self.turn and (self.turn.request.value, *self.turn[1:]) == (
            turn.request.value,
            *turn[1:],
        ):
            return
        self.turn = turn if turn.slides and len(turn.family) > 1 else None
        self.handed.set()

    def _rotate(self) -> None:
        """Turn the family last handed; a new one, or the service's stop, ends it."""
        from resources.lib.art.multiart import order_multiart

        while self.handed.wait():
            self.handed.clear()
            if self.stopped:
                return
            if not (turn := self.turn):
                continue
            slides, probe = turn.slides
            beat = time.monotonic()
            try:
                # One bad slide costs its family's turn.
                for url in islice(cycle(order_multiart(turn.family)), 1, None):
                    # From the last beat or a late bind, so
                    # a slow slide never bunches the rest.
                    beat = max(beat, time.monotonic()) + DWELL
                    if self._waited(beat - LEAD, turn):
                        break
                    started = time.perf_counter()
                    slide = self._slide(turn, url)
                    made = time.perf_counter() - started
                    if self.handed.wait(max(0.0, beat - time.monotonic())):
                        break
                    # Asked after the read on top, which can
                    # wait out a frame in which a move lands.
                    on_top = slide and topmost_window_id() == turn.window_id
                    if not self._turning(turn):
                        break
                    if on_top:
                        params = infolabel(f"Control.GetLabel({probe})")
                        if topmost_window_id() != turn.window_id:
                            # A dialog answered the read: no slide this beat.
                            continue
                        if params != slide[1]:
                            # Its params moved on (the rail is no longer focused).
                            break
                        self._bind(
                            turn.window_id, slides, slide[0], turn.request.value, ""
                        )
                        log.debug(
                            f"{self.__class__.__name__} → {slides} turned: "
                            f"{made * 1000:.0f}ms slide, {turn.request.value}"
                        )
            except Exception:
                log.exception(f"{self.__class__.__name__} → turn {turn.request}")
            if self.turn is turn:
                # Ended or failed: the same family handed again turns.
                self.turn = None

    def _waited(self, until: float, turn: Turn) -> bool:
        """
        Wait until a moment of the turn's dwell; True if the turn ended meanwhile.

        :param until: The monotonic time to wait for.
        :param turn: The family turning.
        :return: True once a new family or the stop is handed, or the turn is over.
        """
        return self.handed.wait(max(0.0, until - time.monotonic())) or not (
            self._turning(turn)
        )

    def _turning(self, turn: Turn) -> bool:
        """
        Whether a family still turns: its arrival still answers the artwork list (no
        newer ring has it), and its mark is still the skin's.

        :param turn: The family turning.
        :return: True while it does.
        """
        return (
            self.current(turn.request.value, turn.window_id, turn.list_id)
            and turn.request.live()
        )

    @staticmethod
    def _slide(turn: Turn, url: str) -> tuple[list[tuple], str] | None:
        """
        A slide's item (its art the slide's, its identity the artwork list's), made
        with the slide probe's params, the logo read whole by its source, while the
        window is on top (under a dialog Python reads the dialog's controls).

        :param turn: The family turning.
        :param url: The slide.
        :return: The item and the params it was made with; None for none.
        """
        from resources.lib.art.multiart import slide_art, slide_opens
        from resources.lib.plugin.opts import ART_URLS, read_art_urls
        from resources.lib.plugin.setter import set_items

        if topmost_window_id() != turn.window_id:
            return None
        if (query := infolabel(f"Control.GetLabel({turn.slides[1]})")) in ("", NONE):
            return None
        params = parse_plugin_argv(["", "", query], raw=ART_URLS)
        art = slide_art(params | read_art_urls(params, infolabel, True), url)
        if topmost_window_id() != turn.window_id:
            # A dialog that opened during the reads answered them.
            return None
        # A skin drawing no blur asks slide_check=open: the slide opens unprocessed.
        if params.get("slide_check") == "open":
            opened = slide_opens(url)
        else:
            opened = "background" in art
        if not opened:
            # It wouldn't open: the slide on screen holds.
            return None
        item = {
            "file": plugin_path("artwork"),
            "art": art,
            "properties": {"identity": turn.identity},
        }
        return set_items([item]), query

    @staticmethod
    def _bind(
        window_id: int,
        list_id: int,
        items: list[tuple],
        current: str,
        item: str,
        echo: str = "",
        params: str = "",
        again: bool = False,
    ) -> None:
        """
        Replace the list's items in one bind; the first names the arrival it answers,
        the item it served, the ring's echo and the probe text it was served from.

        :param window_id: Window holding the list.
        :param list_id: The served list.
        :param items: Handler items; none binds one blank item.
        :param current: The ring's is, as Property(current).
        :param item: The item served, list/position/dbid/ (or empty), Property(item).
        :param echo: The ring's echo, as Property(echo); empty for none.
        :param params: The probe's text, as Property(params), for the skin's net.
        :param again: A late answer's bind (an again, or one owed to its arrival).
        """
        listitems = []
        for url, listitem, _ in items:
            # A bind keeps no tuple url.
            listitem.setPath(url)
            listitems.append(listitem)
        listitems = listitems or [ListItem(offscreen=True)]
        listitems[0].setProperties(
            {"current": current, "item": item, "echo": echo, "params": params}
        )
        # Set before Kodi has the item: bind to see it
        # land, row_fit kept over a same-item re-serve.
        key, fit = (window_id, list_id), None
        with _FIT_LOCK:
            bind = _BINDS[key] = f"{_RUN}.{next(_BIND_IDS)}"
            if "row_texts=" in params:
                same = (params, current, item)
                kept = None if again else _FIT_KEYS.get(key)
                token = kept[3] if kept and kept[:3] == same else bind
                _FIT_KEYS[key] = (*same, token)
                fields = parse_plugin_argv(["", "", params.removeprefix(PLUGIN)])
                fit = _Fit(window_id, list_id, bind, token, fields, same)
                _FITS[window_id] = fit
                listitems[0].setProperty("row_fit", token)
        listitems[0].setProperty("bind", bind)
        # A new Window each bind: a kept one's ControlList rebinds all it was given.
        window = Window(window_id)
        window.getControl(list_id).addItems(listitems)
        # On a thread, as the bind lands on Kodi's next frame.
        if fit:
            Thread(target=_fit, args=(fit, (list_id, bind)), daemon=True).start()
