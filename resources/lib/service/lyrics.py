# author: realcopacetic

"""
Lyrics for the playing song: the file beside it, its tags or LRCLIB, published
line by line to Home properties while the service keeps the skin's lyric lists
in step. Used by service/player.py and the plugin's music area.
"""

import codecs
import json
import os
import sqlite3
import time
from bisect import bisect_right
from collections.abc import Callable, Sequence
from threading import Thread
from typing import Any, NamedTuple

import xbmcvfs

from resources.lib.apis import lrclib
from resources.lib.apis.cache import Asker, Asides
from resources.lib.shared import logger as log
from resources.lib.shared import tags
from resources.lib.shared.lrc import LINES, LONG, NEIGHBOURS, PLAIN, parse, plain
from resources.lib.shared.text import skin_metric, wrap_text
from resources.lib.shared.utilities import (
    condition,
    infolabel,
    to_int,
    window_property,
)

ENABLED = "Skin.HasSetting(lyrics)"
# Matches lyrics.xml txt_lyrics_current: two
# title_identity lines at 660, else a size down.
CURRENT_FONT, CURRENT_WIDTH, CURRENT_LINES = "title_identity", 660, 2
# The visualisation's follow list and the music OSD's browse list.
FOLLOW, BROWSE = 3510, 3511
# A playhead stalled just before a line (buffering) is polled at most 20 times a second.
MIN_WAIT = 0.05
SHOWN = "Window.IsActive(visualisation)"
# Callbacks run inside waitForAbort without ending it, so a reloaded list is fixed soon.
SHOWN_WAIT = 0.2
# Seconds a posted Control.Move has to land on the GUI thread before moving again.
SETTLE = 0.5
# Order matters: the lines, then the revision that refetches them, then the state.
PROPS = (
    LINES,
    LONG,
    "lyrics_revision",
    "lyrics_source",
    PLAIN,
    "lyrics_instrumental",
    "lyrics_index",
    *(f"lyrics_{key}" for key in NEIGHBOURS),
    "lyrics_state",
)
# The last song's source and instrumental mark stay with its state during the lookup.
SEARCHING = {
    "lyrics_source": "",
    "lyrics_instrumental": "",
    "lyrics_state": "searching",
}
# Seconds between passes while LRCLIB is asked, as its answer shows soon.
ASKING_WAIT = 0.2
# Fields: artist, title, album, seconds.
Song = tuple[str, str, str, int]
# Fields: source, synced, plain, instrumental.
Found = tuple[str, list | None, str | None, bool]
NONE = ("", None, None, False)
# A library song's LRCLIB key: what MusicPlayer.Artist, Title, Album and Duration read.
KEY_FIELDS = ("displayartist", "title", "album", "duration")
SONG_FIELDS = ["file", *KEY_FIELDS]
# LRCLIB lookups in flight, by song.
_fetches = {}


def clear() -> None:
    """Clear every published lyrics property."""
    for key in PROPS:
        window_property(key)


def around(index: int) -> dict[str, str]:
    """
    The current line's index and its neighbours', for the skin's distance fade.

    :param index: The current line; -1 before the first.
    :return: lyrics_index and lyrics_m2 ... lyrics_p5.
    """
    return {"lyrics_index": f"{index}"} | {
        f"lyrics_{key}": f"{index + step}" for key, step in NEIGHBOURS.items()
    }


def song(prefix: str = "MusicPlayer.") -> Song:
    """
    The playing song's tags and length, or a queued one's.

    :param prefix: MusicPlayer., or MusicPlayer.offset(n). for a queued song.
    :return: (artist, title, album, seconds); seconds 0 when unknown.
    """
    artist, title, album, clock = (
        infolabel(f"{prefix}{label}")
        for label in ("Artist", "Title", "Album", "Duration")
    )
    # Kodi's clock reads m:ss or h:mm:ss.
    parts = reversed(clock.split(":"))
    return artist, title, album, sum(to_int(p) * 60**i for i, p in enumerate(parts))


def _sidecar(path: str) -> str:
    """
    The text of a .lrc of the same name beside a song's file: UTF-16 by its byte
    order mark, else UTF-8, else Windows-1252.

    :param path: The song's file.
    :return: Its text; "" for none.
    """
    lrc = f"{os.path.splitext(path)[0]}.lrc"
    if not xbmcvfs.exists(lrc):
        return ""
    with xbmcvfs.File(lrc) as file:
        data = file.readBytes()
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return data.decode("utf-16", "replace")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        # An older file: Windows-1252, as most Western ones are.
        return data.decode("cp1252", "replace")


def _played(path: str) -> str:
    """
    The playing song's tagged lyrics, as Kodi read them from its file at play.

    :param path: Unused: the playing file's.
    :return: The text; "" for none.
    """
    return infolabel("MusicPlayer.Lyrics")


def find(path: str, library: bool = False) -> Found | None:
    """
    A song's lyrics from a .lrc beside it, else its tags: the playing song's as Kodi
    read them at play (a stream has no file beside it), or a library song's file's.

    :param path: The song's file.
    :param library: The song isn't the playing one: its tags are read from the file.
    :return: (source, synced lines, plain text, instrumental); None when neither has any.
    """
    readers = [("file", _sidecar), ("embedded", tags.lyrics if library else _played)]
    if not library and condition("Player.IsInternetStream"):
        del readers[0]
    for source, read in readers:
        text = read(path)
        if synced := parse(text):
            return source, synced, None, False
        # A .lrc holding only tags has no text.
        if text := plain(text):
            return source, None, text, False
    return None


def _wanted(song: Song) -> bool:
    """
    True when LRCLIB may be asked for a song: it is on, and the song's artist,
    title and length are known.

    :param song: (artist, title, album, seconds).
    """
    artist, title, _, seconds = song
    return bool(lrclib.enabled() and artist and title and seconds)


def _saved(song: Song) -> tuple[Any, bool]:
    """
    LRCLIB's cached answer for a song, read on the service thread (no request).

    :param song: (artist, title, album, seconds).
    :return: (payload, fresh); (None, False) when never asked, or the cache fails.
    """
    try:
        return lrclib.saved(*song) or (None, False)
    except sqlite3.Error:
        log.exception(f"lyrics → the LRCLIB cache failed for {song}")
        return None, False


def _found(payload: dict[str, Any] | None) -> Found:
    """
    An LRCLIB payload as find's tuple.

    :param payload: lrclib.lyrics' payload.
    :return: (source, synced lines, plain text, instrumental); NONE for none.
    """
    if not payload:
        return NONE
    return "lrclib", payload["synced"], payload["plain"], payload["instrumental"]


def library_song(details: dict[str, Any]) -> Song:
    """
    A library song as song() reads it playing, so both share one LRCLIB cache row:
    MusicPlayer.Artist is its display artist, MusicPlayer.Duration its length.

    :param details: Its details, KEY_FIELDS at least.
    :return: (artist, title, album, seconds).
    """
    return tuple(details[field] for field in KEY_FIELDS)


def _ask(song: Song, live: Callable[[], bool]) -> dict[str, Any] | None:
    """
    Ask LRCLIB for a library song, and cache its answer.

    :param song: (artist, title, album, seconds).
    :param live: Whether the answer is still wanted: if not, its search is skipped.
    :return: lrclib.lyrics' payload; None after a failure, or once unwanted.
    """
    try:
        return lrclib.lyrics(*song, lambda: not live())
    except lrclib.Aborted:
        return None


# Served calls' LRCLIB lookups for library songs, one at a time; answers re-serve lists.
ASIDES = Asides(_ask)


class Quiet(NamedTuple):
    """
    A served list's asker that keeps its lookup wanted but serves nothing again: a
    stale answer's refresh, which shows at the list's next open, not as a swap.
    """

    again: Asker

    def __call__(self) -> None:
        """Nothing: the list keeps the lines it shows."""

    def current(self) -> bool:
        """Whether the list's arrival is still current, so worth asking for."""
        return self.again.current()


def _plain(found: Found) -> str:
    """
    Found lyrics as plain text, synced lines without their times.

    :param found: (source, synced lines, plain text, instrumental).
    :return: The text; "" for none or an instrumental.
    """
    _, synced, text, instrumental = found
    if instrumental:
        return ""
    return "\n".join(line for _, line in synced).strip() if synced else text or ""


def library(song: dict[str, Any], again: Asker | None) -> str | None:
    """
    A library song's lyrics as plain text: a .lrc beside its file, its tags, else
    LRCLIB's kept answer. One stale or never kept is asked: in the call for a plugin;
    aside for a served call (again), serving stale lines meanwhile, else pending.

    :param song: Its details, SONG_FIELDS.
    :param again: A served list's re-serve; None for a plugin call.
    :return: The text; "" for none or an instrumental; None while LRCLIB is asked.
    """
    key = library_song(song)
    try:
        found = find(song["file"], library=True)
    except Exception:
        # A tag that breaks the reader counts as no lyrics.
        log.exception(f"lyrics → the tags of {song['file']} failed")
        found = None
    if not found and _wanted(key):
        payload, fresh = _saved(key)
        if not fresh and again:
            # The stale answer stays until the next open, so nothing swaps on screen.
            if stale := _plain(_found(payload)):
                ASIDES.ask(key, Quiet(again))
                return stale
            # The pending row's landing dip masks the answer.
            ASIDES.ask(key, again)
            return None
        # A failed refresh keeps the stale answer (cache.cached).
        if not fresh:
            payload = _ask(key, lambda: True)
        found = _found(payload)
    return _plain(found or NONE)


class Fetch(Thread):
    """
    A song's LRCLIB lookup off the service thread, the only one in flight for that
    song (in _fetches until done); found holds its payload once it has ended.
    """

    def __init__(self, song: Song, ask: Callable, aborted: Callable[[], bool]) -> None:
        """
        Start the lookup, unless Kodi is exiting: then it reads as done, with none.

        :param song: (artist, title, album, seconds).
        :param ask: lrclib.lyrics for the playing song, lrclib.prefetch for the next.
        :param aborted: abortRequested of a Monitor made on the service thread.
        """
        super().__init__(daemon=True)
        self.song, self.ask, self.aborted, self.found = song, ask, aborted, None
        # Kodi is exiting, so there's no thread to wait on; found stays None.
        if aborted():
            return
        _fetches[song] = self
        self.start()

    def run(self) -> None:
        """Ask; Kodi exiting or a cache failure (logged) leaves found None."""
        try:
            self.found = self.ask(*self.song, self.aborted)
        except lrclib.Aborted:
            log.debug(f"lyrics → Kodi is exiting: stopped asking for {self.song}")
        except sqlite3.Error:
            log.exception(f"lyrics → the LRCLIB cache failed for {self.song}")
        finally:
            del _fetches[self.song]


def long_lines(synced: list) -> list[int]:
    """
    The indexes of the synced lines that wrap past the playing line's box, as Kodi
    lays them out at the GUI's scale; none without the skin's font.

    :param synced: [[ms, text], ...].
    :return: Their indexes, in order.
    """
    if not (metric := skin_metric(CURRENT_FONT)):
        return []
    return [
        index
        for index, (_, text) in enumerate(synced)
        if len(wrap_text(metric, text, CURRENT_WIDTH)) > CURRENT_LINES
    ]


def publish(
    source: str, synced: list | None, text: str | None, instrumental: bool
) -> list:
    """
    Publish a song's lyrics: the lines before the revision that refetches them, the
    state, which shows them, last. A first line with text after 0 gets a gap before
    it, so an intro shows its dots row above that line.

    :param source: file, embedded or lrclib; "" for none.
    :param synced: [[ms, text], ...]; None unless synced.
    :param text: The plain text; None unless plain.
    :param instrumental: LRCLIB marks the song instrumental.
    :return: The synced lines, with that gap; empty unless synced.
    """
    if synced and synced[0][0] and synced[0][1]:
        synced = [[0, ""], *synced]
    long = long_lines(synced) if synced else []
    props = {
        LINES: json.dumps(synced) if synced else "",
        LONG: json.dumps(long) if long else "",
        "lyrics_revision": f"{time.monotonic_ns()}",
        "lyrics_source": source,
        PLAIN: text,
        "lyrics_instrumental": "true" if instrumental else "",
        "lyrics_state": "synced" if synced else "plain" if text else "none",
    }
    if synced:
        props |= around(-1)
    for key in PROPS:
        window_property(key, value=props.get(key) or "")
    return synced or []


def prefetch(aborted: Callable[[], bool]) -> None:
    """
    Ask LRCLIB on a thread for the song queued next, unless it is out or cached.

    :param aborted: abortRequested of a Monitor made on the service thread.
    """
    queued = song("MusicPlayer.offset(1).")
    if _wanted(queued) and queued not in _fetches and not _saved(queued)[1]:
        Fetch(queued, lrclib.prefetch, aborted)


def lookup(aborted: Callable[[], bool]) -> "Lyrics":
    """
    Publish the playing song's lyrics from a .lrc, its tags or LRCLIB's cache, else
    ask LRCLIB on a thread for the poller to publish; and ask ahead for the next song.
    A Monitor made in a request's thread after Kodi's abort never hears it.

    :param aborted: abortRequested of a Monitor made on the service thread.
    :return: Lyrics to follow; with no lines unless synced, or LRCLIB's on the way.
    """
    for key, value in SEARCHING.items():
        window_property(key, value=value)
    found, fetch = find(infolabel("Player.Filenameandpath")), None
    if not found and _wanted(playing := song()):
        payload, fresh = _saved(playing)
        if fresh:
            found = _found(payload)
        else:
            # The next song's prefetch may still be out; it serves.
            fetch = _fetches.get(playing) or Fetch(playing, lrclib.lyrics, aborted)
    # After, so the playing song's own request is never asked twice.
    prefetch(aborted)
    return Lyrics(fetch=fetch) if fetch else Lyrics(publish(*(found or NONE)))


class Lyrics:
    """
    A playing song's synced lines: publishes the line at the playhead with its
    neighbours and steps the skin's list in view to it.
    """

    def __init__(self, lines: Sequence[list] = (), fetch: Fetch | None = None) -> None:
        """
        Hold the lines' times, or the LRCLIB lookup that brings them; lookup has
        published the state before the first line.

        :param lines: [[ms, text], ...]; empty unless synced.
        :param fetch: The song's LRCLIB lookup, published at the first pass after it.
        """
        self.times = [ms for ms, _ in lines]
        self.fetch = fetch
        # The line last published.
        self.index = -1
        # The last move: (list, item it moves to, monotonic deadline).
        self.moved = None

    def tick(self, now: float) -> float:
        """
        Poller step: publish LRCLIB's answer once in, then the line at the playhead,
        and step the list in view. It waits until the next line, at most 1 s (1 s
        while paused or after the last line), or 0.2 s while the visualisation shows.

        :param now: The playhead in seconds.
        :return: Seconds to wait before the next tick.
        """
        if self.fetch:
            if self.fetch.is_alive():
                return ASKING_WAIT
            fetch, self.fetch = self.fetch, None
            if fetch.found is None and fetch.ask is lrclib.prefetch:
                # The prefetch this start took over failed:
                # ask now, so the failure is cached.
                self.fetch = _fetches.get(fetch.song) or Fetch(
                    fetch.song, lrclib.lyrics, fetch.aborted
                )
                return ASKING_WAIT
            self.times = [ms for ms, _ in publish(*_found(fetch.found))]
        if not self.times:
            return 1
        ms = now * 1000
        if (index := bisect_right(self.times, ms) - 1) != self.index:
            self.index = index
            for key, value in around(index).items():
                window_property(key, value=value)
        # Read once, as each condition waits on the GUI.
        shown = condition(SHOWN)
        self._step(index, shown)
        if index + 1 == len(self.times) or condition("Player.Paused"):
            wait = 1
        else:
            wait = max(MIN_WAIT, (self.times[index + 1] - ms) / 1000)
        return min(wait, SHOWN_WAIT if shown else 1)

    def _step(self, index: int, shown: bool) -> None:
        """
        Put the list in view on the line whenever it isn't (a step a dialog took, a
        list reloaded or shown again), by its distance from the selected item: the
        OSD's browse list unless it has focus, else the visualisation's follow list.

        :param index: The current line; -1 before the first (the first item then).
        :param shown: The visualisation is the active window.
        """
        if condition("Window.IsActive(musicosd)"):
            target = 0 if condition(f"Control.HasFocus({BROWSE})") else BROWSE
        else:
            target = FOLLOW if shown else 0
        # Like Control.Move, these read the topmost
        # dialog, so under another they read none.
        if not (
            target and (count := to_int(infolabel(f"Container({target}).NumItems")))
        ):
            return
        selected = to_int(infolabel(f"Container({target}).CurrentItem")) - 1
        if (
            self.moved
            and self.moved[0] == target
            and self.moved[1] != selected
            and time.monotonic() < self.moved[2]
        ):
            # The last move is still queued; another now would add to it.
            return
        self.moved = None
        # Clamped, as the list may still hold the last song's lines.
        line = min(max(index, 0), count - 1)
        if line != selected:
            log.execute(f"Control.Move({target},{line - selected})")
            self.moved = target, line, time.monotonic() + SETTLE
