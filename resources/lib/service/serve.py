# author: realcopacetic

"""
Served focus calls: when an item settles the skin rings, naming lists and the
probe labels holding their params, and the warm service fills each list in turn.
Also runs the skin's action rings, turns slide families and typed lines. The ring:
resources/docs/service/serve.md.
"""

import codecs
import json
import math
import secrets
import socket
import time
from contextlib import suppress
from itertools import chain, count, cycle, islice, takewhile
from queue import SimpleQueue
from threading import Event, Lock, RLock, Thread, Timer
from typing import TYPE_CHECKING, Callable, Iterator, NamedTuple

import xbmc
from xbmcgui import ListItem, Window, getCurrentWindowDialogId, getCurrentWindowId

from resources.lib.plugin.registry import runs_on
from resources.lib.service.trailer import TRAILER_PENDING
from resources.lib.shared import guimeter
from resources.lib.shared import logger as log
from resources.lib.shared.parser import parse_plugin_argv
from resources.lib.shared.text import row_width
from resources.lib.shared.utilities import (
    IMAGES,
    condition,
    get_total_size,
    home,
    infolabel,
    json_call,
    parse_bool,
    plugin_path,
    to_float,
    to_int,
    topmost_window_id,
)

if TYPE_CHECKING:
    from resources.lib.plugin.areas.artwork import Recipe
    from resources.lib.plugin.handlers import PluginHandlers

VERB = "serve"
# Script actions a ring runs in the service, skipping the interpreter start.
# They run one at a time, so only quick ones belong here.
CALLS = frozenset(
    {
        "art_artist",
        "chapter_focus",
        "close_editors",
        "container_reset",
        "focus",
        "lyrics_seek",
        "player_stream_refresh",
        "playlist_goto",
        "rate_song",
        "search_backspace",
        "set_edit",
        "set_search_query",
        "size_identity",
        "skip_segment",
    }
)
# These can wait on a dialog, a player or the web, so each gets a thread.
LONG_CALLS = frozenset(
    {
        "dynamic_settings_window",
        "info",
        "info_back",
        "info_swap",
        "load_profile",
        "play_album_resume",
        "play_item",
        "play_items",
        "play_trailer",
        "player_stream",
        "queue_select",
        "rails_reset",
        "search_speak",
        "shuffle",
        "start_mix",
        "trailer_fullscreen",
        "trailer_return",
    }
)
LOAD = "serve_load"
LOAD_DIALOG = "serve_load_dialog"
PLUGIN = "plugin://script.copacetic.helper/?"
WAIT, NONE = "wait", "none"
# Kodi's JSON-RPC socket (services.esenabled, its default port): a ring arrives there
# at once, where a Monitor's waits up to 100 ms for its thread's next look.
WIRE = ("127.0.0.1", 9090)
# Seconds a new socket has to prove it is this Kodi's, and between tries of one.
WIRE_WAIT, WIRE_RETRY = 3, 60
# Asks the socket for rings only (Other), so playback and scans send it nothing.
WIRE_RINGS = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "JSONRPC.SetConfiguration",
    "params": {
        "notifications": {
            "Application": False,
            "AudioLibrary": False,
            "GUI": False,
            "Input": False,
            "Other": True,
            "PVR": False,
            "Player": False,
            "Playlist": False,
            "System": False,
            "VideoLibrary": False,
        }
    },
}
POLL = 0.1
# Seconds a probe may say wait before it counts
# as none, so a lost rail isn't watched forever.
WAIT_MAX = 5
# A slide shows for the dwell it replaces (4.8 s pause, 0.2 s fade), made LEAD s early.
DWELL = 5.0
LEAD = 1.5
# How often a held turn asks whether its trailer request is still on its way.
HOLD_POLL = 0.25
# The most columns a grid has: a longer move is a jump.
ROW_MAX = 12
# Seconds the neighbours' images wait, so Kodi draws what an arrival bound first, and
# the pause between two of them.
AHEAD_WAIT = 0.06
AHEAD_GAP = 0.05
# Seconds an artwork list rests, nothing playing, before the rest of it is prepared.
REST = 3
# Bytes the helper's images may fill before a rest makes no more.
REST_ROOM = 256 << 20
# A row fit's bind timeout and poll, in seconds; Kodi binds on its next frame. A probe's
# first looks are as quick.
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
    wait: float = 0.0
    # The dialogs its lists are in; empty means the active window.
    windows: tuple[int, ...] = ()
    item: str = ""
    echo: str = ""
    again: bool = False
    # A list and one that reads it, served again after it.
    follow: tuple[tuple[int, int], ...] = ()

    @classmethod
    def parse(cls, query: str) -> "Request":
        """
        A ring's fields: lists as <list>:<probe> pairs, follow as <list>:<list>, ids
        dot-separated; no mark is the net's ring.

        :param query: The ring's query, past serve?.
        :return: The request.
        """
        params = parse_plugin_argv(["", "", query])
        lists, follow = (
            tuple(
                tuple(map(int, pair.split(":")))
                for pair in params.get(field, "").split(".")
                if pair
            )
            for field in ("lists", "follow")
        )
        return cls(
            lists,
            params.get("mark", ""),
            params.get("is", ""),
            int(params.get("wait") or 0) / 1000,
            _ids(params.get("window", "")),
            params.get("item", ""),
            params.get("echo", ""),
            follow=follow,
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
    list_id: int
    slides: tuple[int, ...]
    identity: str
    family: tuple[str, ...]
    hold: bool = False


class Ahead(NamedTuple):
    """An artwork list bound for an arrival, its neighbours' images still to make."""

    request: Request
    window_id: int
    query: str
    offsets: tuple[int, ...]
    rest: int


class Again(NamedTuple):
    """
    A served list's re-serve for its arrival, once a late answer lands (TMDb's,
    Deezer's); equal for one list and arrival, so a repeat serve asks once.
    """

    server: "Server"
    list_id: int
    value: str
    window_id: int
    # The probe's settled: the Home property the skin reads a settled arrival from.
    settled: str = ""

    def __call__(self) -> None:
        """Serve the list again, if its arrival still answers it."""
        self.server.again(self.list_id, self.value, self.window_id)

    def settle(self) -> None:
        """
        Its masked wait ended with nothing new: the probe's settled property names the
        arrival, which ends the wait with no bind; without one, serve the list again.
        """
        if self.settled:
            home().setProperty(self.settled, self.value)
        else:
            self()

    def unsettle(self) -> None:
        """
        A masked wait of its arrival begins (a re-ask once a 429's hold or a day ends):
        the settled property clears if it names the arrival, so the wait shows again.
        """
        if self.settled and home().getProperty(self.settled) == self.value:
            home().clearProperty(self.settled)

    def current(self) -> bool:
        """
        Whether its arrival still answers the list, so worth fetching for; never once
        the service stops (Kodi exiting), so nothing aside holds its exit.
        """
        return not self.server.stopped and self.server.current(
            self.value, self.window_id, self.list_id
        )

    def open(self) -> bool:
        """
        Whether it is current and its window still up: a dialog that closes rings
        nothing, so its arrival stays current until the next ring.
        """
        return self.current() and self.server._open(self.window_id)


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
    bind: str
    token: str
    fields: dict[str, str]
    item: tuple[str, str, str]


_FIT_LOCK = Lock()
_BINDS: dict[tuple[int, int], str] = {}
_FITS: dict[int, _Fit] = {}
_FIT_KEYS: dict[tuple[int, int], tuple[str, str, str, str, bool, str]] = {}
# A run's own tokens: a counter after a prefix no earlier service run shares.
_RUN, _BIND_IDS = secrets.token_hex(3), count(1)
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
    short = None
    measure = 0
    try:
        held = {fit.list_id: fit.bind, land[0]: land[1]}
        reads = {
            f"Container({i}).ListItemAbsolute(0).Property(bind)": t
            for i, t in held.items()
        }
        until = time.monotonic() + FIT_WAIT
        while any(infolabel(read) != token for read, token in reads.items()):
            if not (latest() and landed()):
                return
            if time.monotonic() > until:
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


class _Stranger(OSError):
    """The socket is not this Kodi's: it never rang the word, or isn't a Kodi's."""


def _wired(wire: socket.socket) -> Iterator[tuple[str, str]]:
    """
    A socket's announcements once it is this Kodi's (two on a machine share the port):
    after its first answer a word is rung, and all heard since follows the word.

    :param wire: The connected socket.
    :return: Each announcement's sender and method, until the socket closes.
    """
    word = f"wire{secrets.token_hex(4)}"
    wire.sendall(json.dumps(WIRE_RINGS).encode())
    until, proven, held, text = 0.0, False, [], ""
    parse = json.JSONDecoder().raw_decode
    decode = codecs.getincrementaldecoder("utf-8")("replace").decode
    while True:
        try:
            chunk = wire.recv(4096)
        except socket.timeout:
            # Silent since the word: another Kodi's. Before any answer: a slow one's.
            if until:
                raise _Stranger from None
            raise
        if not chunk:
            return
        text += decode(chunk)
        while text:
            try:
                message, end = parse(text)
            except ValueError:
                break
            text = text[end:].lstrip()
            if not isinstance(message, dict):
                raise _Stranger
            if not until:
                # Kodi has answered, so it has the socket and the word will reach it.
                until = time.monotonic() + WIRE_WAIT
                json_call(
                    "JSONRPC.NotifyAll",
                    params={"sender": log.ADDON_ID, "message": word},
                    parent="wire",
                )
            heard = message.get("params", {}).get("sender"), message.get("method", "")
            if proven:
                yield heard
            elif heard == (log.ADDON_ID, f"Other.{word}"):
                proven = True
                wire.settimeout(None)
                yield from (heard, *held)
            elif time.monotonic() > until:
                # Another Kodi's rings can keep a read from ever timing out.
                raise _Stranger
            else:
                held.append(heard)


class _Listener(xbmc.Monitor):
    """Hears the skin's rings; only records them (it can run inside a serve's wait)."""

    def __init__(self, hear: Callable[[str, str], None]) -> None:
        super().__init__()
        self.hear = hear

    def onNotification(self, sender: str, method: str, data: str) -> None:
        """
        Kodi event hook: a ring from the skin.

        :param sender: Announcement sender.
        :param method: As _hear takes it.
        :param data: Unused.
        """
        self.hear(sender, method)


class Server:
    """
    A listener thread, a pipeline thread (the newest request wins), a rotation
    thread (the newest family turns), a thread making neighbours' images (ahead) and a
    call thread (each action ring in turn, but LONG_CALLS).
    """

    def __init__(self) -> None:
        self.request, self.rung, self.stopped = Request(), Event(), False
        # Guards again's test and ring against the listener's ring.
        self.lock = RLock()
        self.heard = 0.0
        self.last = {}
        self.window = 0
        self.finished = {}
        self.ahead, self.asked = None, {}
        self.busy = False
        self.net = False
        self.failed = {}
        self.owed = {}
        self.lines = {}
        self.infos = {}
        self.binds = 0
        self.quiet = {}
        self.turn, self.handed = None, Event()
        # The neighbours to make, as the worker leaves the thread free to.
        self.next, self.noted, self.free = None, Event(), Event()
        self.places = {}
        # Each artwork list's last recipe, by window and target, the newest last (read
        # from the last session's by _prepare); and each list's items made (_made).
        self.recipes, self.rested, self.unkept = None, {}, False
        self.kept = {}
        self.calls = SimpleQueue()
        self.wire = None
        Thread(target=self._listen, daemon=True).start()
        Thread(target=self._work, daemon=True).start()
        Thread(target=self._rotate, daemon=True).start()
        Thread(target=self._prepare, daemon=True).start()
        Thread(target=self._call, daemon=True).start()

    def stop(self) -> None:
        """Release the threads: a Monitor's listener within a second, others at once."""
        from resources.lib.script.actions import close_editors

        self.stopped = True
        close_editors()
        if wire := self.wire:
            with suppress(OSError):
                wire.shutdown(socket.SHUT_RDWR)
        self.rung.set()
        self.handed.set()
        self.noted.set()
        self.free.set()
        self.calls.put(None)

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
            # The line follows, as a late answer can change its label (a tagline), as do
            # the lists the ring says read this one.
            follow = {reader for read, reader in arrival.follow if read == list_id}
            follow.add(self.lines.get(window_id))
            asked = {list_id, *(follow & {*arrival.ids})}
            if (ahead := self.ahead) and ahead[0] == place:
                reached = asked & {*ahead[1]}
                asked -= reached
                if not ahead[2]:
                    self.owed.update({(window_id, i): arrival.value for i in reached})
            if asked:
                self.asked.setdefault(place, set()).update(asked)
            if not (self.busy or self.rung.is_set()):
                self._again()

    def rest(self) -> None:
        """Playback stopped: the last artwork list's rest, put off, starts over."""
        if (ahead := self.next) and ahead.rest:
            # Kodi goes back to the list's window only after it tells of the stop.
            timer = Timer(REST, self.noted.set)
            timer.daemon = True
            timer.start()

    def refill(self) -> None:
        """
        Every list served, again for the arrival that answers it, as Clear add-on cache
        deleted their images: the window rung last's once the worker is free, the
        others' owed to their arrival's next ring.
        """
        with self.lock:
            for window_id in dict.fromkeys(window for window, _ in self.last):
                for place, arrival in self._arrivals(window_id):
                    self.asked.setdefault(place, set()).update(arrival.ids)
            self.rested = {}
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
        Under the lock, with the worker free: ring the first arrival a late answer asked
        for, with the lists asked (all its own if its serve stopped short). Lists another
        window's or a newer ring has taken are owed to their window's next ring.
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
        """The worker is free: the net may ring, or a late answer asked meanwhile."""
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
            if self.rung.is_set() and not self.net:
                self._requeue(self.request, 0)
            self.request, self.heard, self.net = request, time.perf_counter(), False
            self.quiet.clear()
            self.rung.set()

    def _hear(self, sender: str, method: str) -> None:
        """
        Record a ring from the skin, however it was heard.

        :param sender: Announcement sender.
        :param method: Other.serve?<fields>, Other.serve bare, or Other.<call>?<params>.
        """
        verb, _, query = method.removeprefix("Other.").partition("?")
        if sender != log.ADDON_ID:
            return
        if verb == VERB:
            self._ring(Request.parse(query))
        elif verb in CALLS | LONG_CALLS:
            self.calls.put((verb, parse_plugin_argv(["", "", query])))

    def _listen(self) -> None:
        """
        Hears rings on Kodi's socket while it answers, else through a Monitor (made
        here: Kodi calls one back on the thread that created it).
        """
        listener = _Listener(self._hear)
        # Once it hears, so a load after this rings it.
        self._load()
        # What it has heard so far, before a socket takes over from it.
        listener.waitForAbort(0.001)
        tries = True
        while not self.stopped:
            try:
                with socket.create_connection(WIRE, WIRE_WAIT) as self.wire:
                    # After the wire is kept, so a stop either side of here ends it.
                    for heard in () if self.stopped else _wired(self.wire):
                        # Proven: the socket hears alone, and a dropped Monitor's
                        # queued calls no longer run, so no ring is heard twice.
                        if listener:
                            log.debug(
                                f"{self.__class__.__name__} → hears on the socket"
                            )
                        listener = None
                        try:
                            self._hear(*heard)
                        except Exception:
                            log.exception(f"{self.__class__.__name__} → ring {heard}")
            except _Stranger:
                # Each try would cost the Monitor WIRE_WAIT of hearing nothing.
                tries = False
                log.debug(f"{self.__class__.__name__} → socket {WIRE} is another's")
            except OSError:
                pass
            except Exception:
                tries = False
                log.exception(f"{self.__class__.__name__} → socket {WIRE}")
            if self.stopped:
                return
            if not listener:
                log.debug(f"{self.__class__.__name__} → socket closed, a Monitor hears")
                listener = _Listener(self._hear)
            for _ in range(WIRE_RETRY) if tries else count():
                if self.stopped or listener.waitForAbort(1):
                    return

    def _call(self) -> None:
        """
        The skin's action rings, each run by its script action one at a time (but
        LONG_CALLS): a repeated focus finds the first one's focus, so its from moves
        nothing. Until stop.
        """
        from resources.lib.script.actions import REGISTRY

        while (call := self.calls.get()) is not None:
            verb, params = call
            run = (REGISTRY[verb], verb, params)
            if verb in LONG_CALLS:
                Thread(target=self._run, args=run, daemon=True).start()
            else:
                self._run(*run)

    @staticmethod
    def _run(action: Callable, verb: str, params: dict[str, str]) -> None:
        """
        One action ring, logged if it fails.

        :param action: The script action.
        :param verb: Its name.
        :param params: Its params.
        """
        try:
            action(**params)
        except Exception:
            log.exception(f"Server → {verb} ring {params}")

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
            dialog = None
        if window and dialog:
            with self.lock:
                place = self._key(getCurrentWindowId(), window)
                self.last[place] = window._replace(value=_token(window.mark))
        if request := dialog or window:
            self._ring(request._replace(value=_token(request.mark)))

    def _work(self) -> None:
        """
        Serve each newest request; a ring during a serve or a move's wait wins. A pass
        that raises is logged, once per traceback, and the next one runs.
        """
        import resources.lib.plugin.handlers  # noqa: F401 warm before the first ring

        seen = set()
        while not self.stopped:
            try:
                self._pass()
            except Exception:
                # The next pass starts free (_idle), so the next ring is served.
                log.exception_once(f"{self.__class__.__name__} → pass", seen)
        # A last pass may have cleared it after stop: the neighbours' thread ends too.
        self.free.set()

    def _pass(self) -> None:
        """One pass of the worker: free it, wait for a ring and serve it."""
        self._idle()
        self.free.set()
        self.rung.wait()
        self.free.clear()
        # Before the clear, so a net ring in between is let be.
        self.busy = True
        # Clear and take in one hold, so a ring between finds rung set.
        with self.lock:
            self.rung.clear()
            if self.stopped:
                return
            request, net, self.net = self.request, self.net, False
            if net:
                window_id = topmost_window_id()
                requests = [arrival for _, arrival in self._arrivals(window_id)]
            else:
                requests = [request]
        if not requests:
            return
        # Before the serve: what it answers.
        texts = net and self._texts(requests)
        if net and self.quiet.get(window_id) == texts:
            return
        moving = not (net or request.again) and request.wait
        if moving and self.rung.wait(request.wait):
            return
        binds = self.binds
        for request in requests:
            if net:
                with self.lock:
                    if self.rung.is_set():
                        break
                    self.request = request
            try:
                # One bad item costs one serve.
                self._serve(request, net)
            except Exception:
                log.exception(f"{self.__class__.__name__} → serve {request}")
            self.ahead = None
        if net and self.binds == binds and self._texts(requests) == texts:
            with self.lock:
                if not self.rung.is_set():
                    log.debug(f"{self.__class__.__name__} → net let be: {texts}")
                    self.quiet[window_id] = texts

    def _look_ahead(
        self, request: Request, window_id: int, query: str, fields: dict[str, str]
    ) -> None:
        """
        Note an artwork list's neighbours to prepare (ahead): the way focus came, one
        step and two, then one step back; across a grid's rows, the next row then the
        items either side.

        :param request: The arrival bound.
        :param window_id: Its window.
        :param query: The artwork probe's text.
        :param fields: Its params.
        """
        target = fields.get("target")
        container = f"Container({target})" if target else "Container"
        position = to_int(infolabel(f"{container}.CurrentItem"), 0)
        place = window_id, target
        last, step = self.places.get(place, (0, 1))
        # Another jump, a wrap or a letter, says nothing of the way on.
        if (moved := position - last) and last:
            step = moved if abs(moved) <= ROW_MAX else 1
        self.places[place] = position, step
        steps = (step, 2 * step, -step) if abs(step) == 1 else (step, 1, -1)
        steps = steps[: to_int(fields["ahead"], 0)]
        rest = to_int(fields.get("rest"), 0)
        self.next = Ahead(request, window_id, query, steps, rest)
        self.noted.set()

    def _prepare(self) -> None:
        """
        Make the last artwork list's neighbours' images, AHEAD_WAIT after its bind, then
        its rest's (_rest), while the worker is free or waits on a probe. A serve, a move
        or a dialog ends it between images; it goes on once the worker is free.
        """
        while self.noted.wait() and self.free.wait():
            from resources.lib.art.opts import ART_URLS
            from resources.lib.plugin.handlers import PluginHandlers

            self.noted.clear()
            if self.stopped:
                return
            if self.noted.wait(AHEAD_WAIT):
                continue
            request, window_id, query, offsets, rest = ahead = self.next
            over = lambda: (
                self.stopped
                or self.next is not ahead
                or topmost_window_id() != window_id
                or not request.live()
            )
            busy = lambda: not self.free.is_set() or over()
            params = parse_plugin_argv(["", "", query], raw=ART_URLS)
            # Named as a dialog's serve is; a window's reads the active one.
            window = window_id if request.windows else 0
            place = window_id, params.get("target")
            recipe = None
            try:
                if not busy():
                    handler = PluginHandlers(params, busy, window=window)
                    recipe = handler._recipe()
                if recipe and rest:
                    self._note_recipe(place, (query, recipe, window))
                    recipe = self.recipes[place][1]
                if recipe:
                    self._neighbours(handler, place, recipe, offsets)
            except Exception:
                log.exception(f"{self.__class__.__name__} → neighbours of {request}")
                continue
            if rest and recipe and self.free.is_set():
                try:
                    self._rest(window_id, rest, over)
                except Exception:
                    log.exception(f"{self.__class__.__name__} → rest of {request}")
            if not self.free.is_set() and not over():
                self.noted.set()

    def _note_recipe(self, place: tuple[int, str | None], made: tuple) -> None:
        """
        Note a list's recipe as the newest, with the art keys its last one found (an
        item may lack a logo); one that changed is kept at the next rest (unkept).

        :param place: The list's window and target.
        :param made: Its query, recipe and named window.
        """
        from resources.lib.plugin.areas.artwork import read_recipes

        if self.recipes is None:
            self.recipes = read_recipes()
        query, recipe, window = made
        last = self.recipes.pop(place, None)
        same = last and last[1].shape() == recipe.shape()
        if same:
            found = {art: key for art, key in recipe.keys.items() if key}
            recipe = recipe._replace(keys=last[1].keys | found)
        self.recipes[place] = query, recipe, window
        self.unkept |= not same or recipe.keys != last[1].keys

    def _made(
        self,
        place: tuple[int, str | None],
        container: str,
        total: int,
        recipe: "Recipe",
    ) -> set[int]:
        """
        The positions of a list's items already made; none once it reads differently.

        :param place: The list's window and target.
        :param container: Its infolabel prefix.
        :param total: How many items it has.
        :param recipe: How they are made.
        """
        # A list with the same ends holds the same items in the same order. Two shows'
        # seasons differ by path alone, two films' casts by label.
        ends = [
            infolabel(f"{container}.ListItemAbsolute({at}).{field}")
            for at in (0, total - 1)
            for field in ("FolderPath", "Label")
        ]
        reads = total, ends, recipe.shape(), sorted(recipe.keys.items())
        if self.rested.get(place, (None,))[0] != reads:
            self.rested[place] = reads, set()
        return self.rested[place][1]

    def _neighbours(
        self,
        handler: "PluginHandlers",
        place: tuple[int, str | None],
        recipe: "Recipe",
        offsets: tuple[int, ...],
    ) -> None:
        """
        Make a served item's neighbours' images, AHEAD_GAP apart, less those made before.

        :param handler: The list's handlers, superseded once the serve is.
        :param place: The list's window and target.
        :param recipe: How the served item was made.
        :param offsets: The neighbours, as offsets from it, in order.
        """
        container = handler.target_container
        if not (total := to_int(infolabel(f"{container}.NumItems"), 0)):
            return
        made, at = self._made(place, container, total, recipe), self.places[place][0]
        # The item itself was served.
        made.add(at % total)
        todo = [spot for n in offsets if (spot := at + n) % total not in made]
        for turn, spot in enumerate(todo):
            if turn and self.noted.wait(AHEAD_GAP):
                return
            whole = handler._prepare_items(recipe, (spot - at,))
            if whole is None:
                return
            # One whose art Kodi has yet to read or copy is tried again.
            if whole:
                made.add(spot % total)

    def _rest(self, window_id: int, rest: int, over: Callable[[], bool]) -> None:
        """
        Once a list has rested (REST) with nothing playing, make the images of the rest
        of it, nearest first, then of the window's other lists served before, cold art
        fetched first. A ring, playback or a dialog ends it between images.

        :param window_id: The rested list's window.
        :param rest: The items to make each way.
        :param over: Whether the rested list's serve no longer stands.
        """
        from resources.lib.art.opts import ART_URLS
        from resources.lib.plugin.areas.artwork import write_recipes
        from resources.lib.plugin.handlers import PluginHandlers

        busy = lambda: (
            self.noted.is_set()
            or not self.free.is_set()
            or over()
            or condition("Player.HasMedia")
        )
        if self.noted.wait(REST) or busy():
            return
        if self.unkept:
            write_recipes(self.recipes)
            self.unkept = False
        lists = [kv for kv in reversed(self.recipes.items()) if kv[0][0] == window_id]
        landings, steps = [], []
        for other, (place, (query, recipe, window)) in enumerate(lists):
            params = parse_plugin_argv(["", "", query], raw=ART_URLS)
            handler = PluginHandlers(params, busy, window=window)
            container = handler.target_container
            if not (total := to_int(infolabel(f"{container}.NumItems"), 0)):
                continue
            at = to_int(infolabel(f"{container}.CurrentItem"), 0)
            made = self._made(place, container, total, recipe)
            # The rested list's own item was served.
            if not other:
                made.add(at % total)
            near = chain.from_iterable((n, -n) for n in count(1))
            # Another list is landed on at its own item, which may be new since.
            offsets = (
                islice(chain((0,), near), min(rest, total))
                if other
                else islice(near, min(2 * rest, total - 1))
            )
            todo = [
                (handler, recipe, made, spot, offset)
                for offset in offsets
                if (spot := (at + offset) % total) not in made
            ]
            landing = todo[:1] if other and todo and not todo[0][4] else []
            landings += landing
            steps += todo[len(landing) :]
        # Each other list's own item first: where a move to it lands.
        if not (work := landings + steps) or get_total_size(IMAGES) >= REST_ROOM:
            return
        for handler, recipe, made, spot, offset in work:
            began = time.monotonic()
            whole = handler._prepare_items(recipe, (offset,), fetch=True)
            if whole is None:
                return
            # One whose fetch failed is tried again at the next rest.
            if whole:
                made.add(spot)
            # Kodi gets as long again.
            if self.noted.wait(time.monotonic() - began):
                return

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
            if net:
                self.window = window_id
            elif not request.again:
                self._keep(place, request)
        if not (net or arrival.windows or request.again) and self._aside(window_id):
            return
        # Stopped first: on Kodi's abort, live's GUI call would wait out its stop.
        stale = lambda: (
            self.stopped or self.request is not arrival or not request.live()
        )
        held, fetching, skipped = [], False, False
        reads = {reader: read for read, reader in request.follow}
        for i, (list_id, probe) in enumerate(request.lists):
            self.ahead = place, request.ids[i + 1 :], request.again
            # A first serve's probe says wait meanwhile, by the arrival; an again can't.
            if request.again and reads.get(list_id) in request.ids[:i]:
                self._land(window_id, reads[list_id], stale)
            retried = False
            # A wait can be for the late answer itself (a tagline, a page's art).
            yields = lambda: self._asked(place, list_id)
            while (params := self._turn(probe, window_id, stale, yields)) is not None:
                self.free.clear()
                if params == WAIT and fetching:
                    skipped = True
                if params in ("", WAIT):
                    break
                fields = parse_plugin_argv(["", "", params.removeprefix(PLUGIN)])
                info = fields.get("info", "")
                line = runs_on(info)
                if (line or not request.again) and self._answers(
                    request, window_id, list_id, params, line, net
                ):
                    held.append(list_id)
                    if source := fields.get("cursor_of"):
                        self._follow(window_id, list_id, source)
                    if fields.get("slides") and (
                        kept := self.kept.get((window_id, list_id))
                    ):
                        self._hand(kept._replace(request=request))
                    break
                again = Again(
                    self, list_id, request.value, window_id, fields.get("settled", "")
                )
                # A late answer this serve reached is served, not let be.
                if (
                    net
                    and self.failed.get((window_id, list_id)) == params
                    and self.owed.get((window_id, list_id)) != request.value
                ):
                    fetching |= self._fetching(place, again)
                    break
                if line:
                    # A line after a list whose art Kodi still fetches waits for that
                    # list's again (its colour comes from that art); the rest go on.
                    if fetching:
                        skipped = True
                        break
                    with self.lock:
                        self.lines[window_id] = list_id
                    # A late answer came while the line
                    # waited: its lists first, then the line.
                    if self._asked(place, list_id):
                        break
                item = self._item(request)
                # A line outlives its serve: only the service's stop ends it here.
                superseded = (lambda: self.stopped) if line else stale
                guimeter.take()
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
                # The names of a whole list stand wherever its focus has gone.
                stands = (
                    "cursor_of" in fields
                    and not self.stopped
                    and infolabel(f"Control.GetLabel({probe})") == params
                )
                if stale() and not stands:
                    self._cut(request, i)
                    return
                if items is None and not retried:
                    # Its guard or reads met a dialog and
                    # nothing rings after: read again on top.
                    retried = True
                    continue
                if items is None:
                    self.failed[(window_id, list_id)] = params
                    if not net:
                        return
                    fetching |= self._fetching(place, again)
                    break
                # A started line binds under a dialog too, as its item holds no reads.
                if line or topmost_window_id() == window_id:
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
                    if late:
                        _refit(window_id, list_id)
                    if source := fields.get("cursor_of"):
                        self._follow(window_id, list_id, source, len(items))
                    with self.lock:
                        self.binds += 1
                        self.quiet.pop(window_id, None)
                        self.failed.pop((window_id, list_id), None)
                        self.owed.pop((window_id, list_id), None)
                        if info:
                            self.infos[(window_id, info)] = list_id
                    if fields.get("ahead"):
                        self._look_ahead(request, window_id, params, fields)
                    # Format: <list>:<probe>.
                    slides = fields.get("slides", "")
                    if slides or (self.turn and self.turn[1:3] == (window_id, list_id)):
                        pair = tuple(map(int, slides.split(":"))) if slides else ()
                        family = self._family(items) if slides else ("", ())
                        hold = parse_bool(fields.get("trailer_hold"))
                        turn = Turn(request, window_id, list_id, pair, *family, hold)
                        self._hand(turn)
                        self.kept[(window_id, list_id)] = turn
                    log.debug(
                        f"{self.__class__.__name__} → {list_id} served: "
                        f"{(started - self.heard) * 1000:.0f}ms ring to start, "
                        f"{(handled - started) * 1000:.0f}ms handler, "
                        f"{(time.perf_counter() - handled) * 1000:.0f}ms bind, "
                        f"{guimeter.take()}, {request.mark} {request.value}"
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
            # Unfinished, so that again serves the skipped list too.
            if skipped:
                self.finished.pop(place, None)
            else:
                self.finished[place] = self.last.get(place)

    @staticmethod
    def _follow(window_id: int, list_id: int, source: str, size: int = 0) -> None:
        """
        Move a served list to the place of the list cursor_of names, unless it is there;
        a ".." row's place is the last.

        :param window_id: Window holding both.
        :param list_id: The served list.
        :param source: The id of the list it goes with.
        :param size: Its items, just bound; 0 for one bound before.
        """
        place = to_int(infolabel(f"Container({source}).CurrentItem"))
        if not size:
            size = to_int(infolabel(f"Container({list_id}).NumAllItems"))
            if to_int(infolabel(f"Container({list_id}).CurrentItem")) == (
                place or size
            ):
                return
        if size:
            # Kept while its control is used: Kodi crashes on one whose Window is gone.
            window = Window(window_id)
            window.getControl(list_id).selectItem((place or size) - 1)

    def _asked(self, place: tuple[int, str], list_id: int) -> bool:
        """
        Whether a late answer asked for other lists of an arrival; the one in hand, a
        line or one whose probe waits, is then asked too.

        :param place: Where the arrival is kept (_key).
        :param list_id: The list in hand.
        :return: True when it gives way to them.
        """
        with self.lock:
            if late := bool(self.asked.get(place, set()) - {list_id}):
                self.asked[place].add(list_id)
        return late

    def _fetching(self, place: tuple[int, str], again: Again) -> bool:
        """
        Whether a list's handler stopped for its web art, which Kodi fetches aside
        (art/cache.py FETCHES), and its again is yet to be served.

        :param place: Where its arrival is kept (_key).
        :param again: The list's re-serve for its arrival, as its handler was given.
        :return: True until its again is served.
        """
        from resources.lib.art.cache import FETCHES

        # FETCHES first: it holds an asker until told, and the telling asks it here.
        if FETCHES.waits(again):
            return True
        with self.lock:
            return again.list_id in self.asked.get(place, ())

    def _answers(
        self,
        request: Request,
        window_id: int,
        list_id: int,
        params: str,
        line: bool,
        net: bool,
    ) -> bool:
        """
        Whether a list already holds its answer: bound for this arrival from the same
        probe text (a layout rebuilt, the info tabs' return), owed no late answer and,
        for a ring, sized; a line, the same text while it stands. Read on top.

        :param request: The resolved request.
        :param window_id: Window the request is for.
        :param list_id: The served list.
        :param params: Its probe's text now.
        :param line: Whether its handler is ongoing.
        :param net: The net's ring, which lets an unsized logo be.
        :return: True when serving it again would bind what it holds.
        """
        # The first item, which the bind marks, as a list on screen may be scrolled.
        bound = f"Container({list_id}).ListItemAbsolute(0).Property"
        if infolabel(f"{bound}(params)") != params:
            return False
        if line:
            return not self._retired(params)
        if source := parse_plugin_argv(["", "", params]).get("cursor_of"):
            # Its text stands while the listing does, unless a file there was renamed.
            place = to_int(infolabel(f"Container({source}).CurrentItem"))
            path = f"Container({list_id}).ListItemAbsolute({place - 1}).Property(path)"
            return not place or infolabel(path) == infolabel(
                f"Container({source}).ListItem.FileNameAndPath"
            )
        # A logo left unsized as focus moved off mid-serve: the arrival's next ring
        # (focus back, its visit kept) sizes it.
        return (
            self.owed.get((window_id, list_id)) != request.value
            and infolabel(f"{bound}(current)") == request.value
            and (net or not infolabel(f"{bound}(unsized)"))
        )

    def _aside(self, window_id: int) -> bool:
        """
        Whether a window's ring came under a dialog the service serves (a move's, late,
        as info opened): waiting here would shut out the dialog's late answers and the
        net, so the net is rung for the dialog and serves the window once it closes.

        :param window_id: The window rung for.
        :return: True if its serve steps aside.
        """
        with self.lock:
            served = {window for window, _ in self.last} - {window_id}
        if not served or topmost_window_id() not in served:
            return False
        with self.lock:
            if not self.rung.is_set():
                self.heard, self.net = time.perf_counter(), True
                self.rung.set()
        return True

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
                return 0
            if self.rung.wait(POLL):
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
        from resources.lib.shared.typewriter import line_retired

        query = params.removeprefix(PLUGIN)
        target_id = parse_plugin_argv(["", "", query]).get("target_id")
        return bool(target_id) and line_retired(target_id)

    @staticmethod
    def _land(window_id: int, list_id: int, stale: Callable[[], bool]) -> None:
        """
        Wait for a list's bind to land, on Kodi's next frame, so a probe that reads the
        list reads its new items; under a dialog, or if none lands, FIT_WAIT at most.

        :param window_id: Window holding the list.
        :param list_id: The list bound.
        :param stale: Whether the request is over.
        """
        bind = _BINDS.get((window_id, list_id))
        read = f"Container({list_id}).ListItemAbsolute(0).Property(bind)"
        until = time.monotonic() + FIT_WAIT
        while infolabel(read) != bind and time.monotonic() < until and not stale():
            time.sleep(FIT_POLL)

    def _turn(
        self,
        probe: int,
        window_id: int,
        stale: Callable[[], bool],
        yields: Callable[[], bool] = lambda: False,
    ) -> str | None:
        """
        A list's probe once its window is on top (under a dialog Python reads the
        dialog's controls) and the probe doesn't say wait.

        :param probe: The served list's probe.
        :param window_id: Window the request is for.
        :param stale: Whether the request is over.
        :param yields: Whether a probe that waits gives way to a late answer.
        :return: The probe's text (empty: skip it; wait: it gave way); None once the
            request is over.
        """
        # From the first wait read; time under a dialog doesn't count.
        until = None
        while not (self.stopped or stale()):
            pause = POLL
            if topmost_window_id() == window_id:
                params = infolabel(f"Control.GetLabel({probe})")
                if topmost_window_id() != window_id:
                    # Read under a dialog that opened meanwhile: wait it out.
                    continue
                if params != WAIT:
                    return params
                if yields():
                    return WAIT
                now = time.monotonic()
                if until is None:
                    log.debug(f"{self.__class__.__name__} → {probe} says wait")
                    until = now + WAIT_MAX
                # The list before may have just answered it, which Kodi's next frame
                # shows: the first looks are quick, and the worker free after them.
                if until - now > WAIT_MAX - POLL:
                    pause = FIT_POLL
                else:
                    self.free.set()
                if now > until:
                    log.debug(f"{self.__class__.__name__} → {probe} waited out: none")
                    return NONE
            elif not self._open(window_id):
                return None
            if self.rung.wait(pause):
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
        from resources.lib.art.opts import ART_URLS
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
                    if self._held(turn):
                        break
                    # Asked after the read on top, which can
                    # wait out a frame in which a move lands.
                    on_top = slide and topmost_window_id() == turn.window_id
                    if not self._turning(turn):
                        break
                    if on_top:
                        params = infolabel(f"Control.GetLabel({probe})")
                        if topmost_window_id() != turn.window_id:
                            continue
                        if params != slide[1]:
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

    def _held(self, turn: Turn) -> bool:
        """
        Wait out a trailer request on its way, then a dwell from its end, for a turn
        opted in with trailer_hold, so no slide lands as the trailer opens.

        :param turn: The family turning.
        :return: True if the turn ended meanwhile.
        """
        if not (turn.hold and condition(TRAILER_PENDING)):
            return False
        while condition(TRAILER_PENDING):
            if self._waited(time.monotonic() + HOLD_POLL, turn):
                return True
        return self._waited(time.monotonic() + DWELL, turn)

    def _turning(self, turn: Turn) -> bool:
        """
        Whether a family still turns: its arrival still answers the artwork list (no
        newer ring has it), and its mark is still the skin's; never once stopped.

        :param turn: The family turning.
        :return: True while it does.
        """
        return (
            not self.stopped
            and self.current(turn.request.value, turn.window_id, turn.list_id)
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
        from resources.lib.art.opts import ART_URLS, read_art_urls
        from resources.lib.library.setter import set_items

        if topmost_window_id() != turn.window_id:
            return None
        if (query := infolabel(f"Control.GetLabel({turn.slides[1]})")) in ("", NONE):
            return None
        params = parse_plugin_argv(["", "", query], raw=ART_URLS)
        art = slide_art(params | read_art_urls(params, infolabel, True), url)
        if topmost_window_id() != turn.window_id:
            return None
        # A skin drawing no blur asks slide_check=open: the slide opens unprocessed.
        if params.get("slide_check") == "open":
            opened = slide_opens(url)
        else:
            opened = "background" in art
        if not opened:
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
        # Kodi can't take back a folder's path that isn't UTF-8 (read as surrogates).
        text = params.encode(errors="ignore").decode()
        listitems[0].setProperties(
            {"current": current, "item": item, "echo": echo, "params": text}
        )
        # Set before Kodi has the item: bind to see it
        # land, row_fit kept over a same-item re-serve.
        key, fit = (window_id, list_id), None
        with _FIT_LOCK:
            bind = _BINDS[key] = f"{_RUN}.{next(_BIND_IDS)}"
            if "row_texts=" in params:
                same = (params, current, item)
                kept = _FIT_KEYS.get(key)
                kept = kept if kept and kept[:3] == same else None
                token = kept[3] if kept and not again else bind
                pending = listitems[0].getProperty("tmdb_pending") == "true"
                flip = listitems[0].getProperty("row_flip")
                _FIT_KEYS[key] = (*same, token, pending, flip)
                fields = parse_plugin_argv(["", "", params.removeprefix(PLUGIN)])
                fit = _Fit(window_id, list_id, bind, token, fields, same)
                _FITS[window_id] = fit
                listitems[0].setProperty("row_fit", token)
                # A late answer to a TMDb wait, its row unturned (progressbar's
                # row_flip): a row shown through the wait keeps its measure meanwhile.
                if again and kept and kept[4] and kept[5] == flip:
                    listitems[0].setProperty("row_fit_was", kept[3])
        listitems[0].setProperty("bind", bind)
        # A new Window each bind: a kept one's ControlList rebinds all it was given.
        window = Window(window_id)
        window.getControl(list_id).addItems(listitems)
        # On a thread, as the bind lands on Kodi's next frame.
        if fit:
            Thread(target=_fit, args=(fit, (list_id, bind)), daemon=True).start()
