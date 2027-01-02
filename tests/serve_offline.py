"""
Offline checks for the served focus calls (resources/lib/service/serve.py): a ring
names its lists and their probes, the mark and its value (is), its wait, dialogs, item
and echo; other senders and verbs are ignored, and a bare serve is the net's; a focus
ring runs the focus action, one at a time (a second Left's from moves nothing), one
that raises is logged and the next runs, as does a worker's pass; a probe's
params are handled (a plugin prefix dropped) and bound with the ring's is, the item
before its visit and the probe text, none binds one blank item, an empty probe nothing,
wait is read again (5 s at most); under a dialog the request waits, or steps aside for
the net under one the service serves (a probe, line or
slide read a new dialog answered too; a handler that stopped is read again once), and a
newer ring, a window change or a moved mark drops it unbound; a list a dialog covered
mid-run is owed again; a list bound for the arrival from the same probe text
(Property(params)) is not served again, any other list is, as is a logo left unsized
(Property(unsized)) at a ring, not the net's; the net's bare serve serves
the window on top's last request, is let be while a request waits or runs, and lets be
a list whose handler stopped twice on the same text, and a bind clears its quiet (an
info dialog's swap back is served); a ring with no lists serves the
window's last request under its own mark; again() serves one list of it (the whole
arrival once its serve stopped short, only for the arrival that asked, as a handler's
late answer asks, once per list and arrival; its settle names the arrival in the
Home property the probe's settled names, else serves again; one asked while the
worker is busy cuts nothing and is served once it is free, unless the serve has yet to reach it, and none
is lost as the worker frees; one refused while a newer ring has the list or the window
is owed to its arrival's next ring, as is one its arrival rings again for first, one a
newer ring names by the time the worker frees, and one for a list a repeat or the net
has yet to reach; one whose serve a ring cuts, or replaces before it is taken, is asked
again; the net's serve makes its window the one rung last); a cleared cache asks
each kept arrival's own lists again, the window rung last's served once the worker is
free, one at a time, the other windows' owed; a
window keeps one arrival whatever its mark, a dialog one per mark (video info's item
and its rails): the item's late answer is served while a rail has focus, a list both
name is the newer's, the net serves each, newest first, a family turns through the
other's again, and an arrival whose lists a newer one names all goes;
a window names the list it served with a handler (an album's bar); a ring's item is
its container's, read before its handler; the start serves the window's load ring
under a new token, and a ring from Python writes its token first; a dialog's ring is
served in the dialog it names, waited for under a menu until one it names is on top, is
dropped once that dialog closes, and binds its echo; clean_name reads the query it was
served with, not argv; a favourite with no library item answers the blank item; a
guard's superseded test comes first; Font.xml is read once per version, and a clamp and a
darken's measurement are keyed by the font's file and size; a bind sets each item's path
and uses a new Window;
SQLite keeps one connection per thread, closed as it ends, and cache_only holds one
thread only; served
artwork fetches TMDb's extras aside, noting no miss; a thumb's digest is kept by its
file's identity; a serve's opened images are closed; an artwork row naming slides hands
the rotation its family (one image stops it; an again of the same family keeps the
turn), which turns from slide 1, each slide made from the slides probe on top LEAD
before its beat and bound with the artwork list's identity on it, none under a dialog,
none on a short rest, none that won't open, and a late bind pushes the next beats back;
a new family or an error ends a turn, not the thread; a repeat keeps a turn, or turns
the family again once its turn ended; a newer ring, a moved mark or a
slide probe that moved on ends it, a move during the beat's read on top too. The line
(an ongoing handler's, the typewriter) starts on a thread of its own and answers at
once (a plugin call types it inline); only the service's stop ends a line from here
(its lease and guard do the rest); the same line, item and label, stands through a new
mark until its lease is no longer its run's (a stopped line hands it back), binds under
a dialog too, and a repeat serves only a retired line; an again asks the line too,
after a serve that has passed it, and a late answer while the line waits serves its
lists before the line; any list whose probe waits for that answer gives way; a line skipped while art is fetched lets the lists after
it go; a repeat whose line probe waits is served alone; a claim and a
hand-back share one lock; live() reads the kept Home. A music OSD rail's settle is
served in the OSD over the visualisation, its echo bound; the OSD closing (its unload
clears the cursor) binds nothing more, in it or in the window under it, drops a ring
and ends a slide's turn; back from Info over a rail, the OSD's repeat turns its slides
again; a dialog serve reads its dialog, never the window under it. A probe naming
row_texts tokens its bind and, once the list holds it, measures the labels it names
(fixed px, each text's own px, capitals) as the window's row_short, then row_fit: the
list's latest bind only (an older measure never writes over a newer, a superseded
wait stops at once; of one bind's measures the last to read wins), fitting on a wait
out, an error or an unknown font; the same item served again by the net keeps its
token (and its measure if the new one fails), an again's takes a new one; a late
answer bound into the window measures it again.
Run from the helper root: python tests/serve_offline.py
"""

import json
import os
import socket
import sys
import tempfile
import time
import unittest
from functools import partial
from pathlib import Path
from queue import SimpleQueue
from threading import Event, RLock, Thread
from typing import Callable
from unittest.mock import ANY, MagicMock, Mock, call, patch

from build_offline import HELPER, install_stubs

STAGE = Path(tempfile.mkdtemp())
install_stubs(HELPER, STAGE, STAGE, verbose=False)
sys.modules["xbmc"].Monitor = type("Monitor", (), {"__init__": lambda self: None})
sys.path.insert(0, str(HELPER))

from resources.lib.apis import cache  # noqa: E402
from resources.lib.art import editor  # noqa: E402
from resources.lib.art.opts import ArtOpts  # noqa: E402
from resources.lib.plugin import handlers, registry  # noqa: E402

from areas import patch_areas  # noqa: E402
from resources.lib.plugin.areas import base  # noqa: E402
from resources.lib.service import serve  # noqa: E402
from resources.lib.shared import placement, sqlite, text, typewriter  # noqa: E402
from resources.lib.shared import logger as log  # noqa: E402
from resources.lib.shared.hash import file_hash, kept_hash  # noqa: E402

PARAMS = "info=progressbar&label=A, B"
CURSOR = "54/3/12/09:01:02Next"
# A skin's lists and probes, as Copacetic 2's rings name them
PROBES = {
    9040: 6904,
    9000: 6900,
    9100: 6901,
    9010: 6910,
    9300: 6930,
    9301: 6931,
    9020: 6920,
    9030: 6903,
    9360: 6936,
    9370: 6937,
}
INFO = (12003, 10135, 12001, 10146)


def _lists(*ids: int) -> tuple[tuple[int, int], ...]:
    """Lists and their probes, as a ring names them."""
    return tuple((list_id, PROBES[list_id]) for list_id in ids)


BAR = _lists(9010)
SETTLE = serve.Request(BAR, "artwork_cursor_primary", CURSOR)
MOVE = serve.Request(BAR, "moved_primary", "m1", 0.225)
# Video info's two rings: its own item's lists (9300 and 9010 on probes of their own)
# and its rails' settle, which names 9300 and 9010 too
ITEM_WORD = ((9030, 6903),)
ITEM = serve.Request(
    ((9000, 6900), (9300, 6933), *ITEM_WORD, (9010, 6911)),
    "moved_item",
    "m1",
    windows=INFO,
)
RAIL = serve.Request(
    _lists(9100, 9010, 9300), "artwork_cursor_primary", CURSOR, windows=INFO, echo="m1"
)
RAILS = (12003, "artwork_cursor_primary")  # where the rails' arrival is kept


def _server(*probes: str) -> serve.Server:
    """A Server without its threads, its probe reading probes in turn (the last stays)."""
    server = object.__new__(serve.Server)
    server.request, server.rung, server.stopped = serve.Request(), Event(), False
    server.lock = RLock()
    server.heard, server.last, server.window, server.finished = 0.0, {}, 0, {}
    server.ahead, server.asked = None, {}
    server.busy, server.net, server.failed = False, False, {}
    server.owed, server.lines, server.infos = {}, {}, {}
    server.binds, server.quiet = 0, {}
    server.turn, server.handed, server.kept = None, Event(), {}
    server.next, server.noted, server.free = None, Event(), Event()
    server.places = {}
    server.recipes, server.rested, server.unkept = None, {}, False
    server.calls = SimpleQueue()
    server.wire = None
    blank = Mock(**{"getArt.return_value": ""})  # no family
    server._handle = Mock(return_value=[("plugin://x/1", blank, False)])
    server._bind = Mock()
    server.probes = list(probes or (PARAMS,))
    server.bound = {}  # list → the properties its bind reads back
    server._bind.side_effect = (
        lambda w, i, items, current, item, echo="", params="", again=False: (
            server.bound.update(
                {i: {"current": current, "item": item, "params": params}}
            )
        )
    )
    return server


def _reads(server: serve.Server) -> Callable[[str], str]:
    """
    Kodi's reads: a list's bound properties, else the probes' texts in turn (the last
    stays), by probe id when server.probes maps each to its own.
    """

    def read(label: str) -> str:
        if label.startswith("Container("):  # Container(9010).ListItemAbsolute(0)...
            key = label.rpartition("Property(")[2][:-1]  # ... .Property(x)
            return server.bound.get(int(label[10:14]), {}).get(key, "")
        probes = server.probes
        if isinstance(probes, dict):  # Control.GetLabel(6910)
            probes = probes[int(label[17:-1])]
        return probes.pop(0) if len(probes) > 1 else probes[0]

    return read


def _kept(server: serve.Server, window_id: int, *arrivals: serve.Request) -> None:
    """Keep arrivals in a window, oldest first, as their serves would."""
    for arrival in arrivals:
        server._keep(server._key(window_id, arrival), arrival)


WINDOW = (10025, "")  # where a window's arrival is kept: one, whatever its mark


class ServeTest(unittest.TestCase):
    def setUp(self) -> None:
        self.props = {"artwork_cursor_primary": CURSOR, "moved_primary": "m1"}
        home = Mock(getProperty=lambda key: self.props.get(key, ""))
        self.patches = [
            patch.object(serve, "getCurrentWindowId", return_value=10025),
            patch.object(serve, "topmost_window_id", return_value=10025),
            patch.object(serve, "Window", return_value=home),
            patch.object(serve, "home_property", lambda k: self.props.get(k, "")),
            patch.object(serve, "POLL", 0),
            # No socket: the Monitor hears (WireTest has the socket's own).
            patch.object(serve.socket, "create_connection", side_effect=OSError),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self) -> None:
        for p in self.patches:
            p.stop()

    def _run(
        self, server: serve.Server, request: serve.Request, net: bool = False
    ) -> None:
        """Serve a request as the worker does: busy, then free (a late answer rings)."""
        server.request, server.busy = request, True
        with patch.object(serve, "infolabel", side_effect=_reads(server)):
            server._serve(request, net)
        server._idle()

    def test_a_ring_parses_its_fields(self) -> None:
        server, heard = _server(), []
        server._ring, server.calls = heard.append, Mock(put=heard.append)
        listener = serve._Listener(server._hear)
        sender = "script.copacetic.helper"
        rang = (
            f"serve?lists=9010:6910.9300:6930&mark=artwork_cursor_primary&is={CURSOR}",
            "serve?lists=9370:6937&mark=moved_preview&is=m1&wait=225&window=13001"
            "&item=54/3/12/v&echo=m7",
            "serve?mark=moved_primary&is=m2&wait=225",
            "serve",
        )
        for message in rang:
            listener.onNotification(sender, f"Other.{message}", "")
        listener.onNotification("other.addon", "Other.serve?mark=x&is=y", "")
        listener.onNotification(sender, f"Other.settle/primary/9010/{CURSOR}", "")
        self.assertEqual(
            heard,
            [
                serve.Request(_lists(9010, 9300), "artwork_cursor_primary", CURSOR),
                serve.Request(
                    _lists(9370),
                    "moved_preview",
                    "m1",
                    0.225,
                    (13001,),
                    "54/3/12/v",
                    "m7",
                ),
                serve.Request((), "moved_primary", "m2", 0.225),
                serve.Request(),  # the net's
            ],
        )

    def test_a_focus_ring_runs_the_focus_action_in_turn(self) -> None:
        from resources.lib.script import actions

        server, rings = _server(), Mock()
        server._ring = rings
        listener = serve._Listener(server._hear)
        sender = "script.copacetic.helper"
        left = (
            "focus?target=3299&select_container=3299&select_property=runtime_id"
            "&select_value=e5694a4a-f591-5dd8&from=3201"
        )
        listener.onNotification(sender, f"Other.{left}", "null")
        listener.onNotification(sender, f"Other.{left}", "null")  # a second tap
        listener.onNotification("other.addon", "Other.focus?target=3600", "null")
        listener.onNotification(sender, "Other.focus?from=3201", "null")  # no target
        listener.onNotification(sender, "Other.focus?target=3600", "null")
        rings.assert_not_called()
        focused, ran = ["3201"], []

        def execute(action: str, wait: bool = False) -> None:
            ran.append((action, wait))
            focused[0] = action[9:].partition(",")[0].rstrip(")")

        def has_focus(condition: str) -> bool:
            return condition == f"Control.HasFocus({focused[0]})"

        selected = "Container(3299).ListItem.Property(runtime_id)"
        with (
            patch.object(actions, "container_position", return_value=4) as position,
            patch.object(actions, "condition", side_effect=has_focus),
            patch.object(actions, "infolabel", {selected: "e5694a4a-f591-5dd8"}.get),
            patch.object(actions.log, "execute", side_effect=execute),
            patch.object(actions.xbmc, "Monitor", create=True) as monitor,
            patch.object(serve.log, "exception") as failed,
        ):
            monitor.return_value.waitForAbort.return_value = False
            server.calls.put(None)  # as stop() does
            server._call()  # returns at stop
        position.assert_called_with(
            "3299", "Property(runtime_id)", "e5694a4a-f591-5dd8"
        )
        # The second tap finds focus gone from 3201: one select, focus actions once.
        self.assertEqual(
            ran, [("SetFocus(3299,4,absolute)", True), ("SetFocus(3600)", False)]
        )
        failed.assert_called_once()  # the ring with no target; the thread runs on
        self.assertEqual(focused, ["3600"])

    def test_a_container_reset_ring_selects_in_the_topmost_window(self) -> None:
        from resources.lib.script import actions

        server = _server()
        listener = serve._Listener(server._hear)
        sender = "script.copacetic.helper"
        listener.onNotification(sender, "Other.container_reset?id=3220&item=5", "null")
        listener.onNotification(sender, "Other.container_reset?id=3200", "null")
        server.calls.put(None)
        with (
            patch.object(actions, "topmost_window_id", return_value=12006),
            patch.object(actions.xbmcgui, "Window", create=True) as window,
        ):
            server._call()
        window.assert_called_with(12006)
        get = window.return_value.getControl
        self.assertEqual([c.args for c in get.call_args_list], [(3220,), (3200,)])
        self.assertEqual(
            [c.args for c in get.return_value.selectItem.call_args_list], [(4,), (0,)]
        )

    def test_an_info_ring_blocks_no_other(self) -> None:
        from resources.lib.script import actions

        server, closed, ran = _server(), Event(), Event()
        calls = {"info": lambda **_: closed.wait(5), "focus": lambda **_: ran.set()}
        with patch.dict(actions.REGISTRY, calls):
            server.calls.put(("info", {}))
            server.calls.put(("focus", {}))
            server.calls.put(None)
            server._call()
        self.assertTrue(ran.is_set())
        closed.set()

    def test_a_ring_keeps_a_comma_and_an_inner_ring_in_its_values(self) -> None:
        from resources.lib.script import actions

        self.assertLessEqual(serve.CALLS | serve.LONG_CALLS, set(actions.REGISTRY))
        server, heard = _server(), []
        server.calls = Mock(put=heard.append)
        listener = serve._Listener(server._hear)
        for ring in (
            "size_identity?fit=600%2C90&id=4045&window=seekbar",
            "set_search_query?hold_while=Control.IsVisible(6008)&id=4200"
            "&ring=serve?lists=9040:6904%26mark=moved_primary%26wait=225",
        ):
            listener.onNotification("script.copacetic.helper", f"Other.{ring}", "null")
        self.assertEqual(
            heard,
            [
                ("size_identity", {"fit": "600,90", "id": "4045", "window": "seekbar"}),
                (
                    "set_search_query",
                    {
                        "hold_while": "Control.IsVisible(6008)",
                        "id": "4200",
                        "ring": "serve?lists=9040:6904&mark=moved_primary&wait=225",
                    },
                ),
            ],
        )

    def test_a_bind_names_the_arrival_and_its_item(self) -> None:
        self.assertEqual(serve.Server._item(SETTLE), "54/3/12/")  # a kept item's
        self.assertEqual(serve.Server._item(MOVE), "")  # a token names none
        self.assertEqual(SETTLE.cursors, {"artwork_cursor_primary": CURSOR})

    def test_probe_is_handled_and_bound_with_current(self) -> None:
        server = _server(f"{serve.PLUGIN}{PARAMS}")
        self._run(server, SETTLE)
        params, superseded, again, cursors, window = server._handle.call_args.args
        self.assertEqual(params, f"{serve.PLUGIN}{PARAMS}")
        self.assertFalse(superseded())
        self.assertEqual(again, serve.Again(server, 9010, CURSOR, 10025))
        self.assertEqual(cursors, {"artwork_cursor_primary": CURSOR})
        self.assertEqual(window, 0)  # the active window's ring names no dialog
        server._bind.assert_called_once_with(
            10025,
            9010,
            server._handle.return_value,
            CURSOR,
            "54/3/12/",
            "",
            f"{serve.PLUGIN}{PARAMS}",
            again=False,
        )
        self.assertEqual(server.finished, {WINDOW: SETTLE})
        self.assertEqual(server.window, 10025)

    def test_handle_drops_a_plugin_prefix(self) -> None:
        with patch("resources.lib.plugin.registry.info_handler") as dispatch:
            serve.Server._handle(f"{serve.PLUGIN}{PARAMS}", bool, bool)
            serve.Server._handle(PARAMS, bool, bool)
        self.assertEqual(dispatch.call_args_list[0], dispatch.call_args_list[1])
        self.assertEqual(dispatch.call_args.args[0]["label"], "A, B")

    def test_none_binds_blank(self) -> None:
        server = _server(serve.NONE)
        self._run(server, SETTLE)
        server._handle.assert_not_called()
        server._bind.assert_called_once_with(
            10025, 9010, [], CURSOR, "54/3/12/", "", serve.NONE, again=False
        )

    def test_unmounted_probe_binds_nothing(self) -> None:
        server = _server("")
        self._run(server, SETTLE)
        server._bind.assert_not_called()

    def test_wait_is_read_again(self) -> None:
        server = _server(serve.WAIT, serve.WAIT, PARAMS)
        self._run(server, SETTLE)
        server._bind.assert_called_once()

    def test_a_long_wait_counts_as_none(self) -> None:
        server = _server(serve.WAIT)
        with patch.object(serve, "WAIT_MAX", -1):
            self._run(server, SETTLE)
        server._handle.assert_not_called()
        self.assertEqual(server._bind.call_args.args[2], [])
        self.assertEqual(serve.WAIT_MAX, 5)  # the net serves a rail that lands later

    def test_a_wait_is_looked_at_quickly_then_slowly(self) -> None:
        server = _server(*[serve.WAIT] * 3, PARAMS)
        server.free.clear()
        waits = []
        server.rung = Mock(
            wait=lambda s: waits.append((s, server.free.is_set())) or False
        )
        times = iter([10, 10.05, 10.2])
        with (
            patch.object(serve, "POLL", 0.1),
            patch.object(serve.time, "monotonic", lambda: next(times)),
            patch.object(serve, "infolabel", side_effect=_reads(server)),
        ):
            self.assertEqual(server._turn(6900, 10025, lambda: False), PARAMS)
        self.assertEqual(waits, [(0.02, False), (0.02, False), (0.1, True)])

    def test_dialog_waits_and_a_new_ring_drops(self) -> None:
        server = _server()
        server.rung.set()  # a newer ring while the dialog is up
        with patch.object(serve, "topmost_window_id", return_value=10106):
            self._run(server, SETTLE)
        server._bind.assert_not_called()

    def test_dialog_waits_and_a_window_change_drops(self) -> None:
        server = _server()
        with (
            patch.object(serve, "topmost_window_id", return_value=10106),
            patch.object(
                serve, "getCurrentWindowId", side_effect=[10025] * 3 + [10000]
            ),
        ):
            self._run(server, SETTLE)
        server._bind.assert_not_called()

    def test_a_window_ring_under_a_served_dialog_steps_aside(self) -> None:
        server = _server()
        _kept(server, 12003, ITEM)  # info, opened as the move's late ring came
        with patch.object(serve, "topmost_window_id", return_value=12003):
            self._run(server, SETTLE)
        server._handle.assert_not_called()
        self.assertIs(server.last[WINDOW], SETTLE)  # the net's once info closes
        self.assertTrue(server.net and server.rung.is_set())  # the net's, for info

    def test_a_moved_cursor_drops(self) -> None:
        server = _server()
        server._handle.side_effect = (
            lambda *a: self.props.update(artwork_cursor_primary="54/4/13/v") or []
        )
        self._run(server, SETTLE)
        server._bind.assert_not_called()
        self.assertEqual(server.finished, {})

    def test_a_newer_ring_while_handling_binds_nothing(self) -> None:
        server = _server()
        newer = SETTLE._replace(value="54/4/13/v")
        server._handle.side_effect = lambda *a: setattr(server, "request", newer) or []
        self._run(server, SETTLE)
        server._bind.assert_not_called()

    def test_a_guard_stop_binds_nothing(self) -> None:
        server = _server()
        server._handle.return_value = None
        self._run(server, SETTLE)
        server._bind.assert_not_called()

    def test_a_window_list_whose_handler_stopped_is_read_again_once(self) -> None:
        server = _server()
        server._handle.side_effect = [None, [("plugin://x/1", Mock(), False)]]
        self._run(server, SETTLE)  # a dialog flashed by inside its run
        self.assertEqual(server._handle.call_count, 2)
        server._bind.assert_called_once()

    def test_covered_mid_run_is_owed_again(self) -> None:
        server = _server()
        # turn and its read, bind test, owed, turn and its read, bind
        tops = iter([10025, 10025, 10106, 10106, 10025, 10025, 10025])
        with patch.object(serve, "topmost_window_id", side_effect=lambda: next(tops)):
            self._run(server, SETTLE)
        self.assertEqual(server._handle.call_count, 2)
        server._bind.assert_called_once()

    def test_a_probe_read_under_a_new_dialog_is_read_again(self) -> None:
        server = _server("", PARAMS)  # the menu's empty answer, then the probe's
        tops = iter([10025, 10106, 10106, 10025, 10025, 10025])  # opened mid-read
        with patch.object(serve, "topmost_window_id", side_effect=lambda: next(tops)):
            self._run(server, SETTLE)
        server._handle.assert_called_once()
        server._bind.assert_called_once()

    def test_a_repeat_does_nothing(self) -> None:
        server = _server()
        self._run(server, SETTLE)
        self._run(server, SETTLE._replace())
        server._handle.assert_called_once()

    def test_a_list_holds_its_answer_only_from_its_probes_text(self) -> None:
        server = _server(serve.NONE)  # art not yet loaded (a skin reload): none
        self._run(server, SETTLE)
        self.assertEqual(server.bound[9010]["params"], serve.NONE)
        self._run(server, SETTLE._replace())  # still none: a repeat
        server._bind.assert_called_once()
        server.probes = [PARAMS]  # the art landed: the same cursor rings again
        self._run(server, SETTLE._replace())
        server._handle.assert_called_once()
        self._run(server, SETTLE._replace())  # answered now: a repeat
        server._handle.assert_called_once()

    def test_a_repeat_serves_only_the_lists_that_dont_hold_it(self) -> None:
        server = _server()
        settle = SETTLE._replace(lists=_lists(9000, 9010))
        self._run(server, settle)
        del server.bound[9010]  # emptied by a skin reload
        self._run(server, settle._replace())
        handled = [c.args[2].list_id for c in server._handle.call_args_list]
        self.assertEqual(handled, [9000, 9010, 9010])
        server.bound[9000]["current"] = "54/3/12/v0"  # another visit's bind
        self._run(server, settle._replace())
        self.assertEqual(server._handle.call_count, 4)

    def test_a_logo_left_unsized_is_served_again_by_a_ring(self) -> None:
        # focus moved off as it was served: its return, the same arrival, serves it
        server = _server()
        self._run(server, SETTLE)
        server.bound[9010]["unsized"] = "true"
        self._run(server, SETTLE._replace(), net=True)  # the net lets it be
        server._handle.assert_called_once()
        self._run(server, SETTLE._replace())
        self.assertEqual(server._handle.call_count, 2)
        self._run(server, SETTLE._replace())  # sized now: a repeat
        self.assertEqual(server._handle.call_count, 2)

    def test_the_net_serves_the_last_request_on_top(self) -> None:
        server = _server()
        served = []

        def serve_(request: serve.Request, net: bool) -> None:
            served.append((request, net, server.request))
            server.stopped = True
            server.rung.set()

        server._serve = serve_
        server.last = {WINDOW: SETTLE}
        server._ring(serve.Request())
        worker = Thread(target=server._work)
        with patch.dict(sys.modules, {"resources.lib.plugin.handlers": Mock()}):
            worker.start()
            worker.join(2)
        self.assertEqual(served, [(SETTLE, True, SETTLE)])  # its request, as it was

    def _worker(self, server: serve.Server, rings: list, probe: list) -> None:
        """
        Ring each in turn into a running worker, waiting until it is served or let
        be; a str sets probe 6910's text first. Patches stay for the worker's thread.
        """
        worker = Thread(target=server._work)
        with (
            patch.dict(sys.modules, {"resources.lib.plugin.handlers": Mock()}),
            patch.object(serve, "infolabel", side_effect=lambda label: probe[0]),
        ):
            worker.start()
            for ring in rings:
                if isinstance(ring, str):
                    probe[0] = ring
                    continue
                server._ring(ring)
                while server.rung.is_set() or server.busy:  # served, or let be
                    time.sleep(0.005)
            server.stopped = True
            server.rung.set()
            worker.join(2)

    def test_a_net_serve_that_binds_nothing_lets_the_window_be(self) -> None:
        server = _server()
        served = []
        server._serve = lambda request, net: served.append(net)  # binds nothing
        server.last = {WINDOW: SETTLE}
        net = serve.Request()
        self._worker(server, [net, net, "T2", net, SETTLE, net], [PARAMS])
        # The net; one let be (no probe moved); one after the probe moved; a ring;
        # the net once the ring has cleared it
        self.assertEqual(served, [True, True, False, True])

    def test_a_ring_during_a_net_serve_keeps_its_window_netted(self) -> None:
        server = _server()
        served = []
        moved = SETTLE._replace(value="54/4/13/v")

        def serve_(request: serve.Request, net: bool) -> None:
            served.append(request.value)
            if net and len(served) == 1:
                server.last[WINDOW] = moved  # a move lands as the net serve runs
                server._ring(moved)

        server._serve = serve_
        server.last = {WINDOW: SETTLE}
        net = serve.Request()
        self._worker(server, [net, net], [PARAMS])
        # The cut net serve quiets nothing: the moved arrival's net still serves
        self.assertEqual(served, [CURSOR, moved.value, moved.value])

    def test_a_probe_that_moves_during_an_empty_net_serve_quiets_nothing(self) -> None:
        server = _server()
        served, probe = [], [PARAMS]

        def serve_(request: serve.Request, net: bool) -> None:
            served.append(net)
            probe[0] = "T2" if len(served) == 1 else probe[0]  # a swap as it runs

        server._serve = serve_
        server.last = {WINDOW: SETTLE}
        net = serve.Request()
        self._worker(server, [net, PARAMS, net, net], probe)
        # Back to the text read before the first: not quiet, so served, then let be
        self.assertEqual(served, [True, True])
        self.assertEqual(server.quiet, {10025: (PARAMS,)})

    def _net_world(self, server: serve.Server, handle: Callable) -> dict:
        """
        Wire a Server's serve to labels (probes and bound properties) and the
        handler given; returns the labels, which binds write back to.
        """
        labels = {}

        def bind(window_id, list_id, items, current, item, echo="", params="", **_):
            server.binds_seen.append((list_id, params))
            prop = f"Container({list_id}).ListItemAbsolute(0).Property"
            labels.update({f"{prop}(params)": params, f"{prop}(current)": current})

        server.binds_seen = []
        server._bind, server._handle = bind, handle
        return labels

    def _drive(self, server: serve.Server, labels: dict, steps: list) -> None:
        """Run the worker through steps: a ring, or a callable run between them."""
        worker = Thread(target=server._work)
        with (
            patch.dict(sys.modules, {"resources.lib.plugin.handlers": Mock()}),
            patch.object(serve, "infolabel", side_effect=lambda t: labels.get(t, "")),
        ):
            worker.start()
            for step in steps:
                if callable(step):
                    step()
                    continue
                server._ring(step)
                while server.rung.is_set() or server.busy:
                    time.sleep(0.005)
            server.stopped = True
            server.rung.set()
            worker.join(2)

    def test_a_probe_that_moves_during_a_net_serve_still_heals(self) -> None:
        server = _server()
        settle = SETTLE._replace(lists=_lists(9000, 9300))

        def handle(params, superseded, again, cursors, window):
            if params.endswith("stop"):  # 9300's guard stops; 9000's late art lands
                labels["Control.GetLabel(6900)"] = "info=metadata&art=late"
                return None
            return []

        labels = self._net_world(server, handle)
        labels |= {
            "Control.GetLabel(6900)": "info=metadata",
            "Control.GetLabel(6930)": "a",
        }
        stop = lambda: labels.update({"Control.GetLabel(6930)": "a&stop"})
        net = serve.Request()
        self._drive(server, labels, [settle, stop, net, net])
        self.assertIn((9000, "info=metadata&art=late"), server.binds_seen)

    def test_a_net_serve_goes_on_past_a_list_whose_handler_stopped(self) -> None:
        server = _server()
        settle = SETTLE._replace(lists=_lists(9300, 9301))
        handle = lambda params, superseded, again, cursors, window: (
            None if params.endswith("stop") else []
        )
        labels = self._net_world(server, handle)
        labels |= {"Control.GetLabel(6930)": "a", "Control.GetLabel(6931)": "logo"}
        late = lambda: labels.update(  # 9300 now stops; 9301's art landed late
            {"Control.GetLabel(6930)": "a&stop", "Control.GetLabel(6931)": "logo&late"}
        )
        self._drive(server, labels, [settle, late, serve.Request()])
        self.assertIn((9301, "logo&late"), server.binds_seen)
        self.assertEqual(server.failed, {(10025, 9300): "a&stop"})

    def test_a_net_serve_stops_at_a_list_whose_art_kodi_still_fetches(self) -> None:
        from resources.lib.art.cache import FETCHES

        server = _server()
        settle = SETTLE._replace(lists=_lists(9300, 9301, 9020))
        handle = lambda params, superseded, again, cursors, window: (
            None if params.endswith("stop") else []
        )
        labels = self._net_world(server, handle)
        typed = "info=typewriter&target_id=4020&label="
        labels |= {
            "Control.GetLabel(6930)": "a",
            "Control.GetLabel(6931)": "logo",
            "Control.GetLabel(6920)": f"{typed}A",
        }
        nets = []
        for net in range(2):  # the second finds 9300's text failed, as after its ring
            held = lambda net=net: labels.update(  # 9300's web art is fetched aside
                {
                    "Control.GetLabel(6930)": "b&stop",
                    "Control.GetLabel(6931)": f"logo&{net}",
                    "Control.GetLabel(6920)": f"{typed}B",
                }
            )
            nets += [held, server.quiet.clear, serve.Request()]
        with (
            patch.object(FETCHES, "waits", lambda again: again.list_id == 9300),
            # _drive stubs the handlers: the typewriter is a line as in Kodi.
            patch.object(serve, "runs_on", lambda info: info == "typewriter"),
        ):
            self._drive(server, labels, [settle, *nets])
        self.assertEqual(server.failed, {(10025, 9300): "b&stop"})
        # Lists after it are served; the line types only once 9300 holds its item.
        self.assertIn((9301, "logo&0"), server.binds_seen)
        self.assertIn((9301, "logo&1"), server.binds_seen)
        self.assertNotIn((9020, f"{typed}B"), server.binds_seen)
        server.asked = {WINDOW: {9300}}  # the fetch ended: its again is asked
        self.assertTrue(server._fetching(WINDOW, serve.Again(server, 9300, "", 10025)))

    def test_a_line_waiting_on_fetched_art_lets_the_lists_after_it_go(self) -> None:
        from resources.lib.art.cache import FETCHES

        server = _server()
        settle = SETTLE._replace(lists=_lists(9300, 9020, 9301))
        handle = lambda params, superseded, again, cursors, window: (
            None if params.endswith("stop") else []
        )
        labels = self._net_world(server, handle)
        typed = "info=typewriter&target_id=4020&label="
        labels |= {
            "Control.GetLabel(6930)": "a",
            "Control.GetLabel(6920)": f"{typed}A",
            "Control.GetLabel(6931)": "logo",
        }
        held = lambda: labels.update(  # 9300's web art is fetched aside
            {
                "Control.GetLabel(6930)": "b&stop",
                "Control.GetLabel(6920)": f"{typed}B",
                "Control.GetLabel(6931)": "logo&b",
            }
        )
        nets = [held, server.quiet.clear, serve.Request()] * 2
        with (
            patch.object(FETCHES, "waits", lambda again: again.list_id == 9300),
            patch.object(serve, "runs_on", lambda info: info == "typewriter"),
        ):
            self._drive(server, labels, [settle, *nets])
        self.assertIn((9301, "logo&b"), server.binds_seen)
        self.assertNotIn((9020, f"{typed}B"), server.binds_seen)
        # Unfinished though the settle finished: the again serves every list.
        self.assertNotIn(WINDOW, server.finished)
        # The fetch's again asks the skipped line too.
        server.busy = True
        server.again(9300, server.last[WINDOW].value, 10025)
        self.assertEqual(server.asked, {WINDOW: {9300, 9020}})

    def test_a_net_serves_a_failed_list_owed_a_late_answer(self) -> None:
        server = _server()
        settle = SETTLE._replace(lists=_lists(9300, 9301))
        stop = iter([True, True])  # the ring's run and its retry stop
        labels = self._net_world(
            server,
            lambda params, superseded, again, cursors, window: (
                None if next(stop, False) else []
            ),
        )
        labels |= {"Control.GetLabel(6930)": "a", "Control.GetLabel(6931)": "logo"}
        # Its again landed while a net served ahead of it: owed to this serve.
        owe = lambda: server.owed.update({(10025, 9300): CURSOR})
        self._drive(server, labels, [settle, owe, serve.Request()])
        self.assertIn((9300, "a"), server.binds_seen)

    def test_a_bind_clears_the_net_quiet(self) -> None:
        server = _server()
        settle = SETTLE._replace(lists=_lists(9000))
        labels = self._net_world(
            server, lambda params, superseded, again, cursors, window: []
        )
        show = lambda item: lambda: labels.update(
            {"Control.GetLabel(6900)": f"info=metadata&item={item}"}
        )
        show("a")()
        net = serve.Request()
        # A net on a binds nothing (it holds a); Information swaps to b, then back
        self._drive(server, labels, [settle, net, show("b"), net, show("a"), net])
        served = [params for _, params in server.binds_seen]
        self.assertEqual(served, [f"info=metadata&item={i}" for i in "aba"])

    def test_a_net_ring_as_the_worker_wakes_never_replaces_the_arrival(self) -> None:
        server = _server()
        served = []

        class Rung(Event):
            def clear(self) -> None:  # the net rings as the worker takes the request
                super().clear()
                server._ring(serve.Request())

        def serve_(request: serve.Request, net: bool) -> None:
            served.append((request, net))
            server.stopped = True
            server.rung.set()

        server.rung, server._serve = Rung(), serve_
        server.last = {WINDOW: SETTLE._replace(value="54/1/1/v")}  # an older arrival
        server._ring(SETTLE)
        worker = Thread(target=server._work)
        with patch.dict(sys.modules, {"resources.lib.plugin.handlers": Mock()}):
            worker.start()
            worker.join(2)
        self.assertEqual(served, [(SETTLE, False)])

    def test_the_net_is_let_be_while_a_request_waits_or_runs(self) -> None:
        server = _server()
        server.busy = True  # a serve in hand answers the net itself
        server._ring(serve.Request())
        self.assertFalse(server.net or server.rung.is_set())
        server.busy = False
        server.rung.set()  # a request waits: so does the net
        server._ring(serve.Request())
        self.assertFalse(server.net)
        server.rung.clear()
        server._ring(serve.Request())
        self.assertTrue(server.net and server.rung.is_set())
        server._ring(SETTLE)  # a ring after it wins
        self.assertFalse(server.net)
        self.assertIs(server.request, SETTLE)

    def test_a_list_whose_handler_stopped_twice_is_let_be_by_the_net(self) -> None:
        server = _server()
        server._handle.return_value = None
        self._run(server, SETTLE)
        self.assertEqual(server.failed, {(10025, 9010): PARAMS})
        self._run(server, SETTLE._replace(), net=True)  # the same text: let be
        self.assertEqual(server._handle.call_count, 2)
        self._run(server, SETTLE._replace())  # a ring tries it again
        self.assertEqual(server._handle.call_count, 4)
        server._handle.return_value = [("plugin://x/1", Mock(), False)]
        server.probes = ["info=progressbar&id=2"]  # its text changed
        self._run(server, SETTLE._replace(), net=True)
        self.assertEqual(server.failed, {})
        server._bind.assert_called_once()

    def test_a_mark_that_flips_back_records_no_failure(self) -> None:
        server = _server()
        marks = []  # the mark after the handler: moved, then back

        def handle(params, superseded, again, cursors, window):
            marks.extend(("m2", CURSOR))
            return None

        home = lambda key: (
            marks.pop(0) if key == SETTLE.mark and marks else self.props.get(key, "")
        )
        server._handle = handle
        with patch.object(serve, "home_property", home):
            self._run(server, SETTLE)  # stale() reads True, then False
        self.assertEqual(server.failed, {})

    def test_a_whole_lists_names_bind_though_focus_moved_on(self) -> None:
        for names, binds in (("info=clean_names&cursor_of=50", 1), ("info=x", 0)):
            server = _server()
            server.probes = [names]

            def handle(params, superseded, again, cursors, window):
                self.props[SETTLE.mark] = "m2"
                return [("plugin://x/1", Mock(), False)]

            server._handle = handle
            with (
                patch.dict(self.props),
                patch.object(serve.Server, "_follow"),
                patch.object(serve, "infolabel", lambda key: names),
            ):
                self._run(server, SETTLE)
            self.assertEqual(server._bind.call_count, binds)

    def test_a_finished_again_leaves_the_next_one_its_own_list(self) -> None:
        server = _server()
        arrival = SETTLE._replace(lists=_lists(9000, 9010))
        self._run(server, arrival)
        self._run(server, arrival._replace(lists=BAR, again=True))
        self.assertIs(server.finished[WINDOW], arrival)  # done: served whole
        server._ring = Mock()
        server.again(9000)  # not 9010 again: that again has ended
        server._ring.assert_called_once_with(
            arrival._replace(lists=_lists(9000), again=True)
        )

    def _dialog(self, server: serve.Server, request: serve.Request) -> None:
        """Serve an info dialog's ring, on top in 12003."""
        with (
            patch.object(serve, "getCurrentWindowDialogId", return_value=12003),
            patch.object(serve, "topmost_window_id", return_value=12003),
        ):
            self._run(server, request)

    def test_a_dialogs_ring_hands_its_dialog_to_the_handler(self) -> None:
        self.props["moved_item"] = "m1"
        server = _server()
        self._dialog(server, serve.Request(BAR, "moved_item", "m1", windows=INFO))
        self.assertEqual(server._handle.call_args.args[4], 12003)

    def test_a_served_dialog_serve_reads_the_dialog_its_ring_named(self) -> None:
        params = {"info": "artwork", "dialog": "true"}
        topmost = MagicMock()
        with patch_areas(topmost_window_id=topmost):
            served = handlers.PluginHandlers(params, window=11192)
            self.assertEqual(served.window_id, 11192)  # a skin's own dialog
            topmost.assert_not_called()
            topmost.return_value = 10120
            self.assertEqual(handlers.PluginHandlers(params).window_id, 10120)

    def test_a_dialogs_ring_again_serves_only_what_has_changed(self) -> None:
        self.props["moved_item"] = "m1"
        server = _server()
        item = serve.Request(BAR, "moved_item", "m1", windows=INFO)
        self._dialog(server, item)
        self._dialog(server, item._replace())  # 9010 still answers m1
        self.assertEqual(server._handle.call_count, 1)
        server.bound[9010]["current"] = "3200/4/7/v"  # a rail's settle bound it since
        self._dialog(server, item._replace())
        self._dialog(server, item._replace(again=True))  # an again always serves
        self.assertEqual(server._handle.call_count, 3)

    def test_a_ring_with_no_lists_is_the_last_request(self) -> None:
        server = _server()
        self._run(server, SETTLE)
        back = serve.Request((), "moved_primary", "m1", 0.225)
        self._run(server, back)
        self.assertEqual(server._bind.call_args.args[3:], ("m1", "", "", PARAMS))
        self.assertEqual(server.finished, {WINDOW: back._replace(lists=BAR)})
        self.assertEqual(server.last, {WINDOW: back._replace(lists=BAR)})

    def test_a_ring_with_no_lists_and_no_last_serves_nothing(self) -> None:
        server = _server()
        self._run(server, serve.Request((), "moved_primary", "m1"))
        server._handle.assert_not_called()
        self.assertEqual(server.last, {})

    def test_a_moved_token_drops(self) -> None:
        server = _server()
        self._run(server, MOVE._replace(value="m0"))
        server._handle.assert_not_called()

    def test_again_serves_one_list_of_the_last(self) -> None:
        server = _server()
        server._ring = Mock()
        server.again(9010)  # nothing served yet in this window
        arrival = SETTLE._replace(lists=_lists(9000, 9010))
        _kept(server, 10025, arrival)
        server.finished[WINDOW] = server.request = arrival
        server.again(9300)  # not one of its lists
        server.request = SETTLE._replace(value="54/4/13/v")  # a newer ring waits
        server.again(9010)
        server.request = arrival
        server.again(9010, value="54/4/13/v")  # asked by an arrival that has gone
        server.again(9010)
        server.again(9010, value=CURSOR)
        self.assertEqual(
            server._ring.call_args_list, [call(SETTLE._replace(again=True))] * 2
        )

    def test_a_list_the_ring_says_reads_it_follows_an_again(self) -> None:
        server = _server()
        server._ring = Mock()
        parsed = serve.Request.parse(
            "lists=9000:6900.9302:6929&follow=9000:9302.9000:9"
        )
        self.assertEqual(parsed.follow, ((9000, 9302), (9000, 9)))
        arrival = SETTLE._replace(
            lists=_lists(9000, 9010, 9300), follow=((9000, 9300), (9000, 9))
        )
        _kept(server, 10025, arrival)
        server.finished[WINDOW] = server.request = arrival
        server.again(9000)
        server.again(9010)  # read by none
        self.assertEqual(
            [asked.args[0].ids for asked in server._ring.call_args_list],
            [(9000, 9300), (9010,)],
        )

    def test_a_reader_waits_for_the_bind_it_reads(self) -> None:
        server = _server()
        arrival = SETTLE._replace(
            lists=_lists(9000, 9300), follow=((9000, 9300),), again=True
        )
        server._land = Mock()
        self._run(server, arrival)
        server._land.assert_called_once_with(10025, 9000, ANY)
        server._land.reset_mock()
        self._run(server, arrival._replace(again=False))
        server._land.assert_not_called()

    def test_a_bind_lands_once_its_list_names_it(self) -> None:
        reads = ["1", "1", "2", "2"]
        with (
            patch.dict(serve._BINDS, {(10025, 9000): "2"}),
            patch.object(serve, "infolabel", side_effect=lambda _: reads.pop(0)),
            patch.object(serve.time, "sleep"),
        ):
            serve.Server._land(10025, 9000, lambda: False)
        self.assertEqual(reads, ["2"])

    def test_a_cleared_cache_serves_every_list_again(self) -> None:
        self.props["moved_item"] = "m1"
        server = _server()
        server._ring = Mock()
        home = SETTLE._replace(lists=_lists(9000, 9010))
        _kept(server, 10025, home)
        _kept(server, 12003, ITEM, RAIL)  # video info over Home, a rail focused
        server.busy = True  # a serve in hand: cut by nothing
        server.refill()
        server._ring.assert_not_called()
        server._idle()
        server._ring.assert_called_once_with(RAIL._replace(again=True))
        # Home's lists wait for its next ring; the item's own for the worker.
        self.assertEqual(server.owed, {(10025, 9000): CURSOR, (10025, 9010): CURSOR})
        self.assertEqual(server.asked, {(12003, "moved_item"): {9000, 9030}})
        server._idle()
        server._ring.assert_called_with(
            ITEM._replace(lists=((9000, 6900), *ITEM_WORD), again=True)
        )
        self.assertEqual(server.asked, {})

    def test_again_after_a_serve_stopped_short_serves_the_arrival_whole(self) -> None:
        server = _server()
        server._ring = Mock()
        _kept(server, 10025, SETTLE._replace(lists=_lists(9000, 9010)))
        server.request = server.last[WINDOW]
        server.again(9010)  # not finished (a guard stopped it), and none runs
        server._ring.assert_called_once_with(
            SETTLE._replace(lists=_lists(9000, 9010), again=True)
        )

    def test_an_again_its_handler_stops_is_rung_once(self) -> None:
        server = _server()
        server._ring = Mock()
        arrival = SETTLE._replace(lists=_lists(9000, 9010))
        _kept(server, 10025, arrival)
        server.finished[WINDOW] = server.request = arrival
        server.again(9010)
        again = SETTLE._replace(again=True)
        server._ring.assert_called_once_with(again)
        server._handle.return_value = None  # its guard stops it, read again too
        self._run(server, again)
        server._bind.assert_not_called()
        server._ring.assert_called_once()  # unbound, but asked no more
        self.assertEqual((server.asked, server.owed), ({}, {}))

    def test_an_again_mid_serve_serves_its_list_after_it(self) -> None:
        server = _server()
        arrival = SETTLE._replace(lists=_lists(9000, 9010))
        late = iter([True])

        def handle(params, superseded, again, cursors, window) -> list:
            if again.list_id == 9000 and next(late, False):
                again()  # TMDb's answer lands while 9000 is being served
            return []

        server._handle.side_effect = handle
        self._run(server, arrival)
        bound = [c.args[1] for c in server._bind.call_args_list]
        self.assertEqual(bound, [9000, 9010])  # not cut
        self.assertEqual(
            server.request, arrival._replace(lists=_lists(9000), again=True)
        )
        self._run(server, server.request)
        handled = [c.args[2].list_id for c in server._handle.call_args_list]
        self.assertEqual(handled, [9000, 9010, 9000])
        self.assertIs(server.last[WINDOW], arrival)
        self.assertEqual(server.asked, {})

    def test_a_late_answer_during_an_again_serves_its_list_from_the_arrival(
        self,
    ) -> None:
        server = _server()
        arrival = SETTLE._replace(lists=_lists(9000, 9010, 9020))
        _kept(server, 10025, arrival)
        server.finished[WINDOW] = arrival
        server.lines = {10025: 9020}
        again = arrival._replace(lists=BAR, again=True)  # 9010's again, in flight

        def handle(params, superseded, again_, cursors, window) -> list:
            server.again(9000, CURSOR, 10025)  # 9000's answer lands meanwhile
            return []

        server._handle.side_effect = handle
        server._ring = Mock()
        self._run(server, again)
        server._ring.assert_called_once_with(
            arrival._replace(lists=_lists(9000, 9020), again=True)
        )

    def test_an_again_for_a_list_not_yet_reached_adds_nothing(self) -> None:
        server = _server()
        arrival = SETTLE._replace(lists=_lists(9000, 9010))

        def handle(params, superseded, again, cursors, window) -> list:
            if again.list_id == 9000:
                again.server.again(9010, again.value, again.window_id)
            return []

        server._handle.side_effect = handle
        self._run(server, arrival)
        handled = [c.args[2].list_id for c in server._handle.call_args_list]
        self.assertEqual(handled, [9000, 9010])  # 9010 read the answer itself
        self.assertIs(server.request, arrival)
        self.assertIsNone(server.ahead)
        self.assertEqual(server.asked, {})

    def test_again_beside_an_again_waits_for_it(self) -> None:
        server = _server()
        server._ring = Mock()
        arrival = SETTLE._replace(lists=_lists(9040, 9000, 9010))
        _kept(server, 10025, arrival)
        server.finished[WINDOW] = arrival
        server.request = arrival._replace(lists=BAR, again=True)  # rung, not yet run
        server.rung.set()
        server.again(9000)
        server._ring.assert_not_called()  # it would replace the one rung
        self.assertEqual(server.asked, {WINDOW: {9000}})
        server.rung.clear()
        server._idle()  # served: the worker is free
        server._ring.assert_called_once_with(
            arrival._replace(lists=_lists(9000), again=True)
        )

    def test_an_again_keeps_the_arrival_for_the_next_ring(self) -> None:
        server = _server()
        arrival = SETTLE._replace(lists=_lists(9000, 9010))
        self._run(server, arrival)
        self._run(server, arrival._replace(lists=BAR, again=True))
        self.assertIs(server.last[WINDOW], arrival)
        self.assertIs(server.finished[WINDOW], arrival)
        self._run(server, serve.Request((), "moved_primary", "m1"))
        self.assertEqual(server.finished[WINDOW].ids, (9000, 9010))

    def test_a_late_answer_serves_its_list_again_while_current(self) -> None:
        server = _server()
        server._handle.side_effect = lambda *a: setattr(server, "late", a[2]) or []
        self._run(server, SETTLE)
        self.assertIs(server.finished[WINDOW], SETTLE)
        server._ring = Mock()
        server.late()  # TMDb's answer landed: the arrival is still the last one
        server._ring.assert_called_once_with(SETTLE._replace(again=True))
        moved = SETTLE._replace(value="54/4/13/v")
        _kept(server, 10025, moved)
        server.request = server.finished[WINDOW] = moved
        server.late()  # it has moved on: the new arrival serves its own
        server._ring.assert_called_once()

    def test_a_late_answer_a_newer_ring_had_is_owed_to_its_arrival(self) -> None:
        self.props["moved_item"] = "m1"
        server = _server()
        server._ring = Mock()
        _kept(server, 12003, ITEM, RAIL)  # a rail has focus as TMDb answers the item
        server.request = RAIL
        server.again(9300, "m1", 12003)  # the rails' floor now: not the item's
        server._ring.assert_not_called()
        self.assertEqual(server.owed, {(12003, 9300): "m1"})
        del server._ring
        held = {"current": "m1", "params": PARAMS}  # every list still answers m1
        server.bound = {i: dict(held) for i in (9000, 9300, 9030, 9010)}
        self._dialog(server, ITEM._replace())  # the tabs' return: what was owed alone
        self.assertEqual([c.args[1] for c in server._bind.call_args_list], [9300])
        self.assertTrue(server._bind.call_args.kwargs["again"])  # a new row_fit token
        self.assertEqual(server.owed, {})

    def test_a_dialogs_item_answers_late_while_its_rails_have_focus(self) -> None:
        self.props.update(moved_item="m1")
        server = _server()
        self._dialog(server, ITEM)
        self._dialog(server, RAIL)  # Down to a rail: its settle is the newest
        self.assertEqual(list(server.last), [(12003, "moved_item"), RAILS])
        server._ring = Mock()
        late = serve.Again(server, 9030, "m1", 12003)  # the item's popularity word
        self.assertTrue(late.current())
        self.assertFalse(serve.Again(server, 9300, "m1", 12003).current())
        late()  # served at once, under the item's own mark and echo
        server._ring.assert_called_once_with(ITEM._replace(lists=ITEM_WORD, again=True))
        server._ring.reset_mock()
        serve.Again(server, 9100, CURSOR, 12003)()  # a rail item's: the rails' own
        server._ring.assert_called_once_with(
            RAIL._replace(lists=_lists(9100), again=True)
        )

    def test_a_late_answer_while_another_arrival_serves_waits_for_it(self) -> None:
        self.props.update(moved_item="m1")
        server = _server()
        self._dialog(server, ITEM)

        def handle(params, superseded, again, cursors, window) -> list:
            if again.list_id == 9100:  # the item's word lands as the rail serves
                server.again(9030, "m1", 12003)
            return []

        server._handle.side_effect = handle
        self._dialog(server, RAIL)
        bound = [c.args[1] for c in server._bind.call_args_list[len(ITEM.lists) :]]
        self.assertEqual(bound, [9100, 9010, 9300])  # the rail's serve not cut
        self.assertEqual(server.request, ITEM._replace(lists=ITEM_WORD, again=True))
        self._dialog(server, server.request)
        self.assertEqual(server._bind.call_args.args[1:2], (9030,))
        self.assertEqual(server._bind.call_args.args[3], "m1")

    def test_a_late_answer_its_arrival_rings_again_for_is_served_by_it(self) -> None:
        self.props["moved_item"] = "m1"
        server = _server()
        self._dialog(server, ITEM)
        self._dialog(server, RAIL)
        server.busy = True  # the rail's serve in hand as the item's word lands
        server.again(9030, "m1", 12003)
        server.rung.set()  # Up: the tabs ring the item again before it is free
        server._idle()
        server.rung.clear()
        server._handle.reset_mock()
        self._dialog(server, ITEM._replace())
        handled = [c.args[2].list_id for c in server._handle.call_args_list]
        self.assertEqual(handled, [9300, 9030, 9010])  # the rails' two, and the word
        self.assertEqual((server.asked, server.owed), ({}, {}))
        server._handle.reset_mock()
        server.asked[(12003, "moved_item")] = {9030}
        self.props["moved_item"] = "m2"  # a hop: all of the next item, nothing owed
        self._dialog(server, ITEM._replace(value="m2"))
        self.assertEqual(server._handle.call_count, 4)
        self.assertEqual((server.asked, server.owed), ({}, {}))

    def _late_word_cut(self, server: serve.Server, cut: Callable) -> None:
        """The item's late word rung while a rail has focus, a ring cutting its serve."""
        self._dialog(server, ITEM)
        self._dialog(server, RAIL)
        server.again(9030, "m1", 12003)  # the worker free: rung at once
        again = server.request
        self.assertEqual(again, ITEM._replace(lists=ITEM_WORD, again=True))

        def handle(params, superseded, again_, cursors, window) -> list:
            if again_.list_id == 9030 and server.request is again:
                cut()  # a ring lands as its handler runs
            return []

        server._handle.side_effect = handle
        server.rung.clear()
        self._dialog(server, again)
        server._handle.reset_mock()

    def test_a_late_answer_whose_serve_a_rail_move_cuts_is_served_after(self) -> None:
        self.props["moved_item"] = "m1"
        server = _server()
        moved = RAIL._replace(value="3200/4/7/v")

        def move() -> None:
            self.props["artwork_cursor_primary"] = moved.value
            server._ring(moved)

        self._late_word_cut(server, move)
        self.assertEqual(server.asked, {(12003, "moved_item"): {9030}})
        server.rung.clear()
        self._dialog(server, moved)  # the move's serve, then the word once free
        self.assertEqual(server.request, ITEM._replace(lists=ITEM_WORD, again=True))
        server._ring(ITEM._replace())  # Up before the worker takes it: asked again
        self.assertEqual(server.asked, {(12003, "moved_item"): {9030}})
        server.rung.clear()
        server._handle.reset_mock()
        self._dialog(server, server.request)  # the tabs' ring owes it, so serves it
        handled = [c.args[2].list_id for c in server._handle.call_args_list]
        self.assertEqual(handled, [9300, 9030, 9010])
        self.assertEqual((server.asked, server.owed), ({}, {}))

    def test_a_late_answer_whose_serve_the_tabs_cut_is_served_by_them(self) -> None:
        self.props["moved_item"] = "m1"
        server = _server()
        self._late_word_cut(server, lambda: server._ring(ITEM._replace()))
        server.rung.clear()
        self._dialog(server, server.request)  # Up: the tabs' ring
        handled = [c.args[2].list_id for c in server._handle.call_args_list]
        self.assertEqual(handled, [9300, 9030, 9010])
        self.assertEqual((server.asked, server.owed), ({}, {}))

    def test_a_served_again_is_not_asked_again_by_a_ring_after_the_net(self) -> None:
        self.props["moved_item"] = "m1"
        server = _server()
        self._dialog(server, ITEM)
        self._dialog(server, RAIL)
        server.again(9030, "m1", 12003)
        server.rung.clear()
        self._dialog(server, server.request)  # the word, served and bound
        server._ring(serve.Request())  # the net: rung, the served again left in hand
        self.assertTrue(server.net and server.rung.is_set())
        server._ring(RAIL._replace(value="3200/4/7/v"))  # a move before it is taken
        self.assertEqual(server.asked, {})

    def test_a_ring_as_the_worker_takes_an_again_never_replaces_it(self) -> None:
        self.props["moved_item"] = "m1"
        server = _server()
        _kept(server, 12003, ITEM, RAIL)
        server.finished[(12003, "moved_item")] = ITEM
        again = ITEM._replace(lists=ITEM_WORD, again=True)
        served, rings = [], []

        class Rung(Event):
            def clear(self) -> None:  # a ring from the listener as the worker takes
                super().clear()
                if not rings:
                    rings.append(Thread(target=server._ring, args=(RAIL,)))
                    rings[0].start()
                    rings[0].join(0.1)

        def serve_(request: serve.Request, net: bool) -> None:
            served.append(request)
            server.stop()

        server.rung, server._serve = Rung(), serve_
        server._ring(again)
        worker = Thread(target=server._work)
        with patch.dict(sys.modules, {"resources.lib.plugin.handlers": Mock()}):
            worker.start()
            worker.join(2)
        rings[0].join(2)
        self.assertEqual(served, [again])  # taken whole; the ring lands after it
        self.assertIs(server.request, RAIL)

    def test_an_again_cut_as_another_info_dialog_opens_waits_for_its_return(
        self,
    ) -> None:
        self.props["moved_item"] = "m1"
        server = _server()
        with (
            patch.object(serve, "getCurrentWindowDialogId", return_value=12001),
            patch.object(serve, "topmost_window_id", return_value=12001),
        ):
            self._run(server, ITEM)  # album info
            server.again(9030, "m1", 12001)
            again = server.request

            def handle(params, superseded, again_, cursors, window) -> list:
                if again_.list_id == 9030 and server.request is again:
                    self.props["moved_item"] = "m2"  # song info opens over it
                    server._ring(ITEM._replace(value="m2"))
                return []

            server._handle.side_effect = handle
            server.rung.clear()
            self._run(server, again)
        self.assertEqual(server.asked, {(12001, "moved_item"): {9030}})
        with (
            patch.object(serve, "getCurrentWindowDialogId", return_value=10135),
            patch.object(serve, "topmost_window_id", return_value=10135),
        ):
            server.rung.clear()
            server._handle.side_effect = None
            self._run(server, server.request)  # song info's own serve
        self.assertEqual(server.owed, {(12001, 9030): "m1"})  # the album's return

    def test_a_pass_that_raises_is_logged_and_the_next_ring_served(self) -> None:
        server = _server()
        served = []

        def texts(requests: list) -> tuple:
            server._ring(SETTLE)
            raise RuntimeError("no window")

        def serve_(request: serve.Request, net: bool) -> None:
            served.append(request)
            server.stop()

        server.last = {WINDOW: MOVE}
        server._texts, server._serve = texts, serve_
        server._ring(serve.Request())
        with (
            patch.dict(sys.modules, {"resources.lib.plugin.handlers": Mock()}),
            patch.object(log, "exception") as logged,
        ):
            worker = Thread(target=server._work, daemon=True)
            worker.start()
            worker.join(2)
        self.assertEqual(served, [SETTLE])
        logged.assert_called_once()

    def test_an_again_keeps_no_moves_settle(self) -> None:
        server = _server()
        server._serve = Mock(side_effect=lambda request, net: server.stop())
        server._ring(MOVE._replace(wait=5.0, again=True))
        started = time.monotonic()
        with patch.dict(sys.modules, {"resources.lib.plugin.handlers": Mock()}):
            server._work()
        self.assertLess(time.monotonic() - started, 1)
        server._serve.assert_called_once()

    def test_a_late_answer_a_newer_ring_took_since_it_was_asked_is_owed(self) -> None:
        self.props["moved_item"] = "m1"
        server = _server()
        server._ring = Mock()
        _kept(server, 12003, ITEM)
        server.request = server.finished[(12003, "moved_item")] = ITEM
        server.busy = True
        server.again(9300, "m1", 12003)  # the item's floor, as the rail rings
        server.again(9030, "m1", 12003)
        _kept(server, 12003, RAIL)  # served first: it names 9300
        server.request = RAIL
        server._idle()
        server._ring.assert_called_once_with(ITEM._replace(lists=ITEM_WORD, again=True))
        self.assertEqual(server.owed, {(12003, 9300): "m1"})

    def test_a_late_answer_for_a_list_a_repeat_has_yet_to_reach_is_owed(self) -> None:
        server = _server()
        arrival = SETTLE._replace(lists=_lists(9000, 9010))
        self._run(server, arrival)  # both bound for this arrival
        server._handle.reset_mock()
        answers = server._answers

        def answers_(request, window_id, list_id, params, line, net) -> bool:
            if list_id == 9000:  # 9010's answer lands as the repeat reads 9000
                server.again(9010, CURSOR, 10025)
            return answers(request, window_id, list_id, params, line, net)

        server._answers = answers_
        self._run(server, arrival._replace())  # the same arrival rung again
        handled = [c.args[2].list_id for c in server._handle.call_args_list]
        self.assertEqual(handled, [9010])  # it reads 9010 again: owed, not held
        self.assertEqual((server.asked, server.owed), ({}, {}))

    def test_the_nets_serve_makes_its_window_current(self) -> None:
        self.props.update(moved_picture="p1", art_artist_moved="a1")
        server = _server()
        lists = _lists(9000, 9360)
        picture = serve.Request(lists, "moved_picture", "p1", windows=(10139,))
        artist = serve.Request(lists, "art_artist_moved", "a1", windows=(11192,))
        for window_id, request in ((10139, picture), (11192, artist)):
            with (
                patch.object(serve, "getCurrentWindowDialogId", return_value=window_id),
                patch.object(serve, "topmost_window_id", return_value=window_id),
            ):
                self._run(server, request)
        again = serve.Again(server, 9000, "p1", 10139)
        self.assertFalse(again.current())  # the artist page over picture info
        with (  # it closed with no ring back: the net serves picture info
            patch.object(serve, "getCurrentWindowDialogId", return_value=10139),
            patch.object(serve, "topmost_window_id", return_value=10139),
        ):
            self._run(server, picture, net=True)
        self.assertEqual(server.window, 10139)
        self.assertTrue(again.current())

    def test_a_window_keeps_one_arrival_whatever_its_mark(self) -> None:
        self.props["artwork_cursor_secondary"] = "3100/2/5/v"
        server = _server()
        server._ring = Mock()
        secondary = serve.Request(
            _lists(9100, 9010), "artwork_cursor_secondary", "3100/2/5/v"
        )
        self._run(server, SETTLE._replace(lists=_lists(9000, 9010)))
        self._run(server, secondary)  # its probes follow focus: 9000 is no one's
        self.assertEqual(server.last, {WINDOW: secondary})
        server.again(9000, CURSOR, 10025)
        server._ring.assert_not_called()
        self.assertEqual(server.owed, {(10025, 9000): CURSOR})

    def test_an_arrival_under_another_windows_ring_is_owed(self) -> None:
        self.props["moved_item"] = "m1"
        server = _server()
        server._ring = Mock()
        _kept(server, 12003, ITEM)
        server.request = server.finished[(12003, "moved_item")] = ITEM
        server.busy = True  # a serve in hand: the item's word waits for it
        server.again(9030, "m1", 12003)
        self.assertEqual(server.asked, {(12003, "moved_item"): {9030}})
        addon = ITEM._replace(value="m2")  # add-on info opened over it, served
        _kept(server, 10146, addon)
        server.request = addon
        server._idle()
        server._ring.assert_not_called()
        self.assertEqual(server.owed, {(12003, 9030): "m1"})
        server.again(9000, "m1", 12003)  # asked while it is on top: owed too
        self.assertEqual(server.owed, {(12003, 9030): "m1", (12003, 9000): "m1"})

    def test_a_newer_arrival_naming_all_an_older_ones_lists_lets_it_go(self) -> None:
        server = _server()
        for i in range(50):  # each settle replaces its window's arrival
            _kept(server, 10025, SETTLE._replace(value=f"54/{i}/1/v"))
        for i in range(50):  # the item and its rails, turn about
            _kept(server, 12003, ITEM._replace(value=f"m{i}"), RAIL)
        self.assertEqual(list(server.last), [WINDOW, (12003, "moved_item"), RAILS])
        server.finished[RAILS] = RAIL
        server.asked[RAILS] = {9020}
        whole = serve.Request(  # a mark naming every list of the rails'
            RAIL.lists + _lists(9020), "moved_rails", "t1", windows=INFO
        )
        _kept(server, 12003, whole)
        self.assertEqual(
            list(server.last), [WINDOW, (12003, "moved_item"), (12003, "moved_rails")]
        )
        self.assertEqual((server.finished, server.asked), ({}, {}))

    def test_the_net_serves_each_arrival_of_a_dialog_newest_first(self) -> None:
        self.props["moved_item"] = "m1"
        server = _server()
        item, rail = (r._replace(windows=(10025,)) for r in (ITEM, RAIL))
        labels = self._net_world(
            server, lambda params, superseded, again, cursors, window: []
        )
        probes = (6900, 6933, 6903, 6901, 6910, 6930)
        labels |= {f"Control.GetLabel({p})": f"p{p}" for p in probes}
        late = lambda: labels.update(  # the item's word, a rail item's details
            {"Control.GetLabel(6903)": "word", "Control.GetLabel(6901)": "rail"}
        )
        net = serve.Request()
        with patch.object(serve, "getCurrentWindowDialogId", return_value=10025):
            self._drive(server, labels, [item, rail, late, net, net])
        self.assertEqual(server.binds_seen[-2:], [(9100, "rail"), (9030, "word")])
        self.assertEqual(
            server.quiet,
            {
                10025: tuple(
                    labels[f"Control.GetLabel({p})"]
                    for p in (6901, 6910, 6930, 6900, 6903)
                )
            },
        )

    def test_an_again_as_the_worker_frees_is_never_lost(self) -> None:
        server = _server()
        ids = tuple(range(9500, 9580))
        arrival = SETTLE._replace(lists=tuple((i, i - 3000) for i in ids))
        _kept(server, 10025, arrival)
        server.finished[WINDOW] = server.request = arrival
        served = set()

        def serve_(request: serve.Request, net: bool) -> None:
            served.update(request.ids)
            time.sleep(0.001)  # a serve takes a moment: agains meanwhile queue

        server._serve = serve_
        worker = Thread(target=server._work)
        askers = [
            Thread(target=lambda part=ids[i::4]: [server.again(j) for j in part])
            for i in range(4)
        ]
        with patch.dict(sys.modules, {"resources.lib.plugin.handlers": Mock()}):
            worker.start()
            for asker in askers:
                asker.start()
            for asker in askers:
                asker.join(2)
            deadline = time.monotonic() + 2
            while (server.asked or server.busy or server.rung.is_set()) and (
                time.monotonic() < deadline
            ):
                time.sleep(0.005)
            server.stopped = True
            server.rung.set()
            worker.join(2)
        self.assertEqual(served, set(ids))

    def test_an_again_is_one_per_list_and_arrival(self) -> None:
        server = _server()
        asked = {serve.Again(server, 9000, "m1", 10025) for _ in "ab"}
        asked.add(serve.Again(server, 9100, "m1", 10025))
        self.assertEqual(len(asked), 2)  # a repeat serve's asks once

    def test_an_again_settles_through_its_probes_property(self) -> None:
        # N291: a masked wait that ends with no news names its arrival in the Home
        # property the probe's settled names, binding nothing; with none, served again
        server = _server(f"{serve.PLUGIN}{PARAMS}&settled=info_settled")
        self._run(server, SETTLE)
        again = server._handle.call_args.args[2]
        self.assertEqual(
            again, serve.Again(server, 9010, CURSOR, 10025, "info_settled")
        )
        home = Mock()
        with (
            patch.object(serve, "home", return_value=home),
            patch.object(server, "again") as served,
        ):
            again.settle()
            home.setProperty.assert_called_once_with("info_settled", CURSOR)
            served.assert_not_called()
            again._replace(settled="").settle()
            served.assert_called_once_with(9010, CURSOR, 10025)
            # a masked re-ask for the same arrival (a 429's hold over) waits again
            home.getProperty.return_value = "m9"  # another arrival's settle
            again.unsettle()
            home.clearProperty.assert_not_called()
            home.getProperty.return_value = CURSOR
            again._replace(settled="").unsettle()
            again.unsettle()
            home.clearProperty.assert_called_once_with("info_settled")

    def test_an_again_is_current_while_its_arrival_is_the_last(self) -> None:
        server = _server()
        self._run(server, SETTLE)
        again = serve.Again(server, 9010, CURSOR, 10025)
        self.assertTrue(again.current())
        server.request = SETTLE._replace(value="54/4/13/v")  # a newer ring waits
        self.assertFalse(again.current())

    def test_an_again_is_open_while_its_window_is_up(self) -> None:
        # a 429's hold is waited out again only while its page is open (N315)
        server = _server()
        self._run(server, SETTLE)
        again = serve.Again(server, 9010, CURSOR, 10025)
        self.assertTrue(again.open())  # the active window
        with (
            patch.object(serve, "getCurrentWindowId", return_value=10000),
            patch.object(serve, "condition", return_value=False) as visible,
        ):
            self.assertTrue(again.current())  # nothing rang as it closed
            self.assertFalse(again.open())
        visible.assert_called_once_with("Window.IsVisible(10025)")
        server.request = SETTLE._replace(value="54/4/13/v")  # a newer ring waits
        self.assertFalse(again.open())

    def test_an_open_only_aside_stops_once_its_window_closes(self) -> None:
        # N331: TMDb's and the Commons tiles' fetches test Again.open, so a dialog that
        # closed, its arrival still current, is fetched nothing and served nothing; its
        # masked wait settles through the probe's settled, so a return to the same
        # arrival (a trailer's end, a repeat ring that serves nothing) isn't left waiting
        server, lives = _server(), []
        self._run(server, SETTLE)
        again = serve.Again(server, 9010, CURSOR, 10025, "info_settled")

        def fetch(key, live):
            lives.append(live())
            return "answer" if lives[-1] else None

        asides, home = cache.Asides(fetch, open_only=True), Mock()
        with (
            patch.object(cache, "Thread"),
            patch.object(serve, "home", return_value=home),
            patch.object(server, "again") as served,
        ):
            asides.ask("item", again)
            asides._drain()  # the active window: news, served again
            served.assert_called_once_with(9010, CURSOR, 10025)
            with (
                patch.object(serve, "getCurrentWindowId", return_value=10000),
                patch.object(serve, "condition", return_value=False),
            ):
                asides.ask("item", again, "answer", masked=True)
                asides._drain()
        self.assertEqual(lives, [True, False])
        served.assert_called_once()  # not again for the closed dialog
        home.setProperty.assert_called_once_with("info_settled", CURSOR)

    def test_an_again_is_never_current_once_the_service_stops(self) -> None:
        server = _server()
        self._run(server, SETTLE)
        again = serve.Again(server, 9010, CURSOR, 10025)
        server.stop()  # Kodi exiting: an aside fetch for it is skipped
        self.assertFalse(again.current())

    def test_again_is_never_a_repeat(self) -> None:
        server = _server()
        self._run(server, SETTLE)
        self._run(server, SETTLE._replace(again=True))
        self.assertEqual(server._handle.call_count, 2)

    def test_a_repeat_whose_list_was_emptied_serves(self) -> None:
        server = _server()
        self._run(server, SETTLE)
        server.bound.clear()  # a skin reload rebuilt the window
        self._run(server, SETTLE._replace())
        self.assertEqual(server._handle.call_count, 2)

    def test_a_window_names_the_list_it_served_with_a_handler(self) -> None:
        server = _server()
        self._run(server, SETTLE)
        self.assertEqual(server.served("progressbar"), 9010)  # an album's bar
        self.assertEqual(server.served("artwork"), 0)

    def test_a_line_is_an_ongoing_handlers(self) -> None:
        self.assertTrue(registry.runs_on("typewriter"))
        self.assertFalse(registry.runs_on("progressbar"))
        self.assertFalse(registry.runs_on(""))

    def test_wait_time_under_a_dialog_doesnt_count(self) -> None:
        server = _server(serve.WAIT, PARAMS)
        tops = iter([10106] * 3 + [10025] * 5)
        with (
            patch.object(serve, "topmost_window_id", side_effect=lambda: next(tops)),
            patch.object(serve, "WAIT_MAX", 0.5),
            patch.object(serve.time, "monotonic", side_effect=[0, 0.1, 9, 9]),
        ):
            self._run(server, SETTLE)
        server._handle.assert_called_once()

    def test_a_handler_error_binds_blank(self) -> None:
        with patch(
            "resources.lib.plugin.registry.info_handler", side_effect=ValueError
        ):
            self.assertEqual(serve.Server._handle(PARAMS, bool, bool), [])

    def test_start_serves_the_windows_load_ring_once_it_hears(self) -> None:
        self.props[serve.LOAD] = "serve?lists=9010:6910&mark=moved_primary&wait=225"
        order = []
        listener = Mock(waitForAbort=Mock(return_value=True))
        with (
            patch.object(serve, "Thread"),
            patch.object(serve, "_token", return_value="m9") as token,
            patch.object(
                serve, "_Listener", side_effect=lambda *_: order.append("hears")
            ),
        ):
            server = serve.Server()
            self.assertEqual(server.request, serve.Request())  # not before it hears
            serve._Listener.side_effect = lambda *_: order.append("hears") or listener
            server._ring = Mock(side_effect=lambda r: order.append(r))
            server._listen()
            token.assert_called_once_with("moved_primary")
            self.assertEqual(order, ["hears", MOVE._replace(value="m9")])
            del self.props[serve.LOAD]  # no window has loaded: nothing to serve
            server._ring.reset_mock()
            server._listen()
        server._ring.assert_not_called()

    def test_start_serves_a_dialog_still_open_and_keeps_its_windows_for_the_net(
        self,
    ) -> None:
        self.props[serve.LOAD] = "serve?lists=9010:6910&mark=moved_primary&wait=225"
        self.props[serve.LOAD_DIALOG] = (
            "serve?lists=9000:6900&mark=moved_item&window=12003"
        )
        server = _server()
        server._ring, open_ = Mock(), [True]
        with (
            patch.object(serve, "_token", side_effect=lambda mark: f"t:{mark}"),
            patch.object(serve, "condition", side_effect=lambda c: open_[0]),
        ):
            server._load()
            dialog = serve.Request(((9000, 6900),), "moved_item", "t:moved_item")
            server._ring.assert_called_once_with(dialog._replace(windows=(12003,)))
            self.assertEqual(
                server.last, {WINDOW: MOVE._replace(value="t:moved_primary")}
            )
            open_[0], server.last = False, {}  # closed since: the window's is rung
            server._ring.reset_mock()
            server._load()
        server._ring.assert_called_once_with(MOVE._replace(value="t:moved_primary"))
        self.assertEqual(server.last, {})

    def test_a_ring_from_python_writes_its_token_first(self) -> None:
        calls = []
        home = Mock(setProperty=lambda key, value: calls.append((key, value)))
        message = "serve?lists=9370:6937&mark=moved_preview&wait=225"
        with (
            patch.object(serve, "home", return_value=home),
            patch.object(serve.xbmc, "executebuiltin", calls.append, create=True),
        ):
            serve.ring(message, window="13001")
        (key, token), rang = calls
        self.assertEqual(key, "moved_preview")
        self.assertEqual(
            rang,
            f"NotifyAll(script.copacetic.helper,{message}&window=13001&is={token})",
        )

    def test_a_dialogs_ring_is_served_in_it(self) -> None:
        self.props["moved_preview"] = "m1"
        server = _server()
        read = []
        move = serve.Request(_lists(9370), "moved_preview", "m1", windows=(13001,))
        with (
            patch.object(serve, "getCurrentWindowDialogId", return_value=13001),
            patch.object(serve, "topmost_window_id", return_value=13001),
            patch.object(
                serve,
                "infolabel",
                side_effect=lambda label: read.append(label) or PARAMS,
            ),
        ):
            server.request = move
            server._serve(move)
        self.assertEqual(
            read,
            [
                "Control.GetLabel(6937)",
                "Container(9370).ListItemAbsolute(0).Property(params)",
                "Container(9370).ListItemAbsolute(0).Property(current)",  # not this move's
            ],
        )
        server._bind.assert_called_once_with(
            13001, 9370, server._handle.return_value, "m1", "", "", PARAMS, again=False
        )
        self.assertEqual(server.last, {(13001, "moved_preview"): move})

    def test_a_rails_settle_in_a_dialog_answers_the_cursor_it_names(self) -> None:
        rail = serve.Request(
            _lists(9100), "artwork_cursor_primary", CURSOR, windows=INFO
        )
        self.assertTrue(rail.live())
        self.props["artwork_cursor_primary"] = "3207/2/9/v"
        self.assertFalse(rail.live())

    def test_a_dialogs_window_is_the_one_on_top_waited_for_under_a_menu(self) -> None:
        server = _server()
        rail = serve.Request(
            _lists(9100), "artwork_cursor_primary", CURSOR, windows=INFO
        )
        server.request = rail
        self.assertEqual(server._window(SETTLE), 10025)  # no dialogs: the active window
        # Add-on info over video info, a menu over both: the one on top once it closes
        tops = iter([10106, 10106, 10146])
        with (
            patch.object(
                serve, "getCurrentWindowDialogId", side_effect=lambda: next(tops)
            ),
            patch.object(serve, "condition", return_value=True),
        ):
            self.assertEqual(server._window(rail), 10146)
        with (
            patch.object(serve, "getCurrentWindowDialogId", return_value=10106),
            patch.object(serve, "condition", return_value=False),  # all closed
        ):
            self.assertEqual(server._window(rail), 0)
        server.rung.set()  # a newer ring while the menu is up
        with (
            patch.object(serve, "getCurrentWindowDialogId", return_value=10106),
            patch.object(serve, "condition", return_value=True),
        ):
            self.assertEqual(server._window(rail), 0)
        self.assertTrue(server.rung.is_set())

    def test_an_info_dialogs_item_binds_in_it(self) -> None:
        self.props["moved_item"] = "m1movie:7"
        server = _server()
        move = serve.Request(
            _lists(9000, 9360), "moved_item", "m1movie:7", windows=INFO
        )
        self._dialog(server, move)
        self.assertEqual(
            [c.args[:2] for c in server._bind.call_args_list],
            [(12003, 9000), (12003, 9360)],
        )
        self.assertEqual(server.last, {(12003, "moved_item"): move})
        again = server._handle.call_args.args[2]
        self.assertEqual(again, serve.Again(server, 9360, "m1movie:7", 12003))

    def test_again_and_current_ask_their_window(self) -> None:
        server = _server()
        server._ring = Mock()
        item = serve.Request(_lists(9000, 9030), "moved_item", "m1", windows=INFO)
        _kept(server, 10025, SETTLE)
        _kept(server, 12003, item)  # the dialog rung last
        server.request = server.finished[(12003, "moved_item")] = item
        self.assertTrue(server.current("m1", 12003, 9030))
        self.assertFalse(server.current("m1", 10025, 9010))
        self.assertFalse(server.current(CURSOR, 10025, 9010))  # under the dialog
        with patch.object(serve, "topmost_window_id", return_value=12003):
            server.again(9030)  # the topmost served: the dialog
        server.again(9030, "m1", 12003)
        server.again(9030, "m1", 10025)  # not that window's arrival
        self.assertEqual(
            server._ring.call_args_list,
            [call(item._replace(lists=_lists(9030), again=True))] * 2,
        )

    def test_a_ring_rung_again_rings(self) -> None:
        server = _server()
        item = serve.Request(_lists(9000), "moved_item", "m1", windows=INFO)
        server._ring(item)
        server.rung.clear()
        server._ring(item._replace())  # a recovery: what it bound already is skipped
        self.assertTrue(server.rung.is_set())

    def test_a_dialog_list_whose_guard_read_a_menu_is_read_again_once(self) -> None:
        self.props["moved_item"] = "m1"
        server = _server()
        server._handle.side_effect = [None, [("plugin://x/1", Mock(), False)]]
        plot = serve.Request(_lists(9360), "moved_item", "m1", windows=INFO)
        self._dialog(server, plot)
        self.assertEqual(server._handle.call_count, 2)
        server._bind.assert_called_once()
        server._handle.side_effect = [None, None]  # twice: the serve ends
        self._dialog(server, plot._replace(again=True))
        self.assertEqual(server._handle.call_count, 4)
        server._bind.assert_called_once()

    def test_a_dialog_bind_names_its_echo(self) -> None:
        self.props.update(moved_item="m1", artwork_cursor_primary="3207/2/9/v")
        server = _server()
        rail = serve.Request(
            _lists(9100),
            "artwork_cursor_primary",
            "3207/2/9/v",
            windows=INFO,
            echo="m1",
        )
        self._dialog(server, rail)
        self.assertEqual(
            server._bind.call_args.args[3:],
            ("3207/2/9/v", "3207/2/9/", "m1", PARAMS),
        )

    def test_a_closed_dialog_drops(self) -> None:
        self.props["moved_preview"] = "m1"
        server = _server()
        move = serve.Request(_lists(9370), "moved_preview", "m1", windows=(13001,))
        with (
            patch.object(serve, "getCurrentWindowDialogId", return_value=13001),
            patch.object(serve, "condition", return_value=False) as visible,
        ):
            self._run(server, move)
        visible.assert_called_once_with("Window.IsVisible(13001)")
        server._bind.assert_not_called()

    def test_a_rings_item_is_its_containers_now(self) -> None:
        labels = {
            "Container(54).CurrentItem": "7",
            "Container(54).ListItem.DBID": "20",
            "Container(3200).CurrentItem": "2",
            "Container(3200).ListItem.DBID": "",
        }
        with patch.object(serve, "infolabel", side_effect=labels.get):
            self.assertEqual(  # a cursor names its list (the view)
                serve.Server._item(MOVE._replace(item=CURSOR)), "54/7/20/"
            )
            self.assertEqual(serve.Server._item(MOVE._replace(item="3200")), "3200/2//")
            self.assertEqual(serve.Server._item(MOVE), "")
            self.assertEqual(serve.Server._item(MOVE._replace(item="/")), "")
        self.assertEqual(serve.Server._item(SETTLE), "54/3/12/")

    def test_a_rings_item_is_read_before_its_handler(self) -> None:
        server = _server()
        order = []
        server._item = Mock(side_effect=lambda r: order.append("item") or "54/7/20/")
        server._handle.side_effect = lambda *a: order.append("handle") or []
        self._run(server, MOVE._replace(item=CURSOR))
        self.assertEqual(order, ["item", "handle"])
        self.assertEqual(server._bind.call_args.args[4], "54/7/20/")

    def test_bind_sets_paths_and_a_new_window(self) -> None:
        items = [("plugin://x/1", Mock(), False), ("plugin://x/2", Mock(), False)]
        with patch.object(serve, "Window") as window, patch.object(serve, "ListItem"):
            serve.Server._bind(10025, 9010, items, "c", "i", "e", "p")
            serve.Server._bind(10025, 9010, [], "c", "i")
        items[0][1].setPath.assert_called_once_with("plugin://x/1")
        items[1][1].setPath.assert_called_once_with("plugin://x/2")
        items[0][1].setProperties.assert_called_once_with(
            {"current": "c", "item": "i", "echo": "e", "params": "p"}
        )
        self.assertEqual(window.call_count, 2)
        bound = window.return_value.getControl.return_value.addItems.call_args_list
        self.assertEqual(bound[0].args[0], [items[0][1], items[1][1]])
        self.assertEqual(len(bound[1].args[0]), 1)  # the blank item


class WireTest(unittest.TestCase):
    """The listener on a socket that stands in for Kodi's JSON-RPC one."""

    RING = "serve?lists=9010:6910&mark=moved_primary&is=m1&wait=225"

    def setUp(self) -> None:
        self.kodi = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(self.kodi.close)
        self.server = _server()
        self.server._ring, self.server._load = Mock(), Mock()
        # Each Monitor made hears nothing and reports Kodi's abort, ending the listener.
        self.monitors = Mock(side_effect=lambda *_: Mock(waitForAbort=lambda s: True))
        for p in (
            patch.object(serve, "WIRE", self.kodi.getsockname()),
            patch.object(serve, "WIRE_WAIT", 0.2),
            patch.object(serve, "_Listener", self.monitors),
        ):
            self.enterContext(p)

    @staticmethod
    def _announce(message: str, sender: str = "script.copacetic.helper") -> bytes:
        """An announcement as Kodi writes it."""
        params = {"data": None, "sender": sender}
        note = {"jsonrpc": "2.0", "method": f"Other.{message}", "params": params}
        return json.dumps(note, ensure_ascii=False).encode()

    def _listen(self, *sent: Callable[[socket.socket, str], None]) -> None:
        """Run the listener against a Kodi that answers, then does each step at the word."""
        rung = SimpleQueue()

        def kodi() -> None:
            client, _ = self.kodi.accept()
            self.addCleanup(client.close)
            client.recv(4096)  # its SetConfiguration
            client.sendall(b'{"id":1,"jsonrpc":"2.0","result":{}}')
            word = rung.get()
            for step in sent:
                step(client, word)

        Thread(target=kodi, daemon=True).start()
        notify = lambda method, params, parent: rung.put(params["message"])
        with patch.object(serve, "json_call", side_effect=notify):
            self.server._listen()

    def test_the_socket_hears_once_proven_and_the_monitor_goes(self) -> None:
        def kodi(client: socket.socket, word: str) -> None:
            early, ring = self._announce(self.RING + "&echo=1"), self._announce(
                self.RING
            )
            other = self._announce(self.RING, sender="another.addon")
            late = self._announce("serve?mark=é&is=m2")
            cut = late.index("é".encode()) + 1
            # A ring heard before the word follows it; then objects back to back,
            # one split across reads and one split inside a two-byte letter.
            client.sendall(early + self._announce(word) + other + ring[:20])
            time.sleep(0.05)
            client.sendall(ring[20:] + late[:cut])
            time.sleep(0.05)
            client.sendall(late[cut:])
            client.close()

        self._listen(kodi)
        self.assertEqual(
            self.server._ring.call_args_list,
            [
                call(MOVE._replace(echo="1")),
                call(MOVE),
                call(serve.Request(mark="é", value="m2")),
            ],
        )
        # One Monitor until the word, one more once Kodi closed the socket.
        self.assertEqual(self.monitors.call_count, 2)

    def test_a_socket_that_never_rings_the_word_is_left_for_good(self) -> None:
        for sent in (self._announce(self.RING), b"220 ready\r\n"):
            with self.subTest(sent=sent):
                waits = iter([False] * 200 + [True])
                self.monitors.reset_mock()
                self.monitors.side_effect = lambda *_: Mock(
                    waitForAbort=lambda s: next(waits)
                )
                self._listen(lambda client, word: client.sendall(sent))
                self.server._ring.assert_not_called()
                self.assertEqual(self.monitors.call_count, 1)  # it hears throughout
                self.assertIsNone(next(waits, None))  # past 60 waits with no new try

    def test_no_socket_or_no_answer_keeps_the_monitor_and_tries_again(self) -> None:
        refused = Mock(side_effect=ConnectionRefusedError)
        silent = Mock(side_effect=socket.create_connection)  # never accepted
        for tries in (refused, silent):
            with self.subTest(tries=tries):
                waits = iter([False] * 131 + [True])
                self.monitors.reset_mock()
                self.monitors.side_effect = lambda *_: Mock(
                    waitForAbort=lambda s: next(waits)
                )
                with patch.object(serve.socket, "create_connection", tries):
                    self.server._listen()
                self.assertEqual(tries.call_count, 3)  # at the start, then each 60 s
                self.assertEqual(self.monitors.call_count, 1)

    def test_a_bad_ring_costs_itself_not_the_listener(self) -> None:
        def kodi(client: socket.socket, word: str) -> None:
            bad = self._announce("serve?lists=x:y&mark=moved_primary&is=m0")
            client.sendall(self._announce(word) + bad + self._announce(self.RING))
            client.close()

        with patch.object(serve.log, "exception") as failed:
            self._listen(kodi)
        failed.assert_called_once()
        self.server._ring.assert_called_once_with(MOVE)

    def test_stop_ends_a_listener_waiting_on_the_socket(self) -> None:
        proven = Event()

        def kodi(client: socket.socket, word: str) -> None:
            client.sendall(self._announce(word) + self._announce(self.RING))

        self.server._ring.side_effect = lambda _: proven.set()
        listener = Thread(target=self._listen, args=(kodi,), daemon=True)
        listener.start()
        self.assertTrue(proven.wait(2))
        self.server.stop()
        listener.join(2)
        self.assertFalse(listener.is_alive())
        self.assertEqual(self.monitors.call_count, 1)  # none made after the stop


class FitTest(unittest.TestCase):
    """
    A row's fit (row_texts): each bind's tokens, the wait for Kodi to hold the bind,
    the measure, and the window's writes, the latest bind's only, failing open.
    """

    TEXTS = "row_texts=6912:meta:10:upper,6913:meta:130,6914:font:50"

    def setUp(self) -> None:
        for kept in (serve._BINDS, serve._FITS, serve._FIT_KEYS, serve._WRITTEN):
            kept.clear()
        # no second label: no 130; 20 + "2H LEFT" 71 + 10 + "New" 30 + 50 = 181
        self.labels = {6912: "2h left", 6913: "", 6914: "New"}
        self.held, self.lands = {}, {}  # list → the bind Kodi holds; to hold next read
        self.threads, self.writes, self.waits = [], [], 0
        metric = Mock(getlength=lambda t: 10 * len(t) + t.isupper())  # capitals: +1

        def read(label: str) -> str:
            if label.startswith("Container("):  # ….ListItemAbsolute(0).Property(bind)
                self.waits += 1
                list_id = int(label[10:14])
                held = self.held.get(list_id, "")  # this frame's, then the next
                if list_id in self.lands:
                    self.held[list_id] = self.lands.pop(list_id)
                return held
            if label.startswith("System.Screen"):
                return "1920"
            return self.labels[int(label[17:-1])]

        def window(window_id: int) -> Mock:
            write = lambda key, value: self.writes.append((window_id, key, value))
            return Mock(**{"setProperty.side_effect": write})

        def thread(target, args, daemon) -> Mock:
            return Mock(start=lambda: self.threads.append((target, args)))

        for target, name, value in (
            (serve, "Window", window),
            (serve, "infolabel", read),
            (serve, "Thread", thread),
            (serve, "FIT_POLL", 0),
            (text, "infolabel", read),
            (text, "skin_font", lambda name: None if name == "gone" else (name, 1)),
            (text, "_row_metric", lambda spec, w, h: spec and metric),
        ):
            self.enterContext(patch.object(target, name, value))

    def bind(
        self,
        list_id=9010,
        width="181",
        item="54/3/12/",
        fit=True,
        again=False,
        pending=False,
        flip="",
    ) -> dict:
        """One bind, as _serve makes it; its first item's properties."""
        listitem = Mock()
        pending = "true" if pending else ""
        listitem.getProperty.side_effect = {
            "tmdb_pending": pending,
            "row_flip": flip,
        }.get
        params = f"info=progressbar&row_fixed=20&row_width={width}&{self.TEXTS}"
        params = params if fit else PARAMS
        serve.Server._bind(
            10025, list_id, [("x", listitem, False)], "c", item, "", params, again
        )
        return {c.args[0]: c.args[1] for c in listitem.setProperty.call_args_list}

    def run_threads(self) -> None:
        while self.threads:
            target, args = self.threads.pop(0)
            target(*args)

    def test_a_row_is_measured_once_its_bind_lands(self) -> None:
        for width, short in (("181", ""), ("180", "true")):  # at the edge fits
            self.writes.clear()
            props = self.bind(width=width, item=width)
            self.assertEqual(props["row_fit"], props["bind"])  # a new item's own
            self.lands[9010] = props["bind"]  # Kodi's last frame first, then it
            self.run_threads()
            self.assertEqual(
                self.writes,
                [(10025, "row_short", short), (10025, "row_fit", props["row_fit"])],
            )

    def test_an_older_fit_never_writes_over_a_newer(self) -> None:
        first = self.bind(item="a")
        self.held[9010] = first["bind"]  # landed: it measures, slowly
        second = self.bind(item="b")  # bound meanwhile
        target, args = self.threads.pop(0)
        target(*args)  # the first's measure ends after the second's bind
        self.assertEqual(self.writes, [])
        self.held[9010] = second["bind"]
        self.run_threads()
        self.assertEqual(self.writes[-1], (10025, "row_fit", second["row_fit"]))

    def test_a_superseded_wait_stops_at_once(self) -> None:
        self.bind(item="a")  # never lands
        self.bind(item="b")
        self.threads[:] = self.threads[:1]  # the first's thread alone
        self.run_threads()
        self.assertEqual((self.waits, self.writes), (1, []))

    def test_a_wait_out_or_an_error_fails_open(self) -> None:
        with patch.object(serve, "FIT_WAIT", 0):  # covered: Kodi reads a menu instead
            props = self.bind(width="10")
            self.run_threads()
        fits = [(10025, "row_short", ""), (10025, "row_fit", props["row_fit"])]
        self.assertEqual(self.writes, fits)
        self.writes.clear()
        with patch.object(serve, "row_width", Mock(side_effect=ValueError)):
            props = self.bind(width="10", item="other")
            self.held[9010] = props["bind"]
            self.run_threads()
        self.assertEqual(self.writes[0], (10025, "row_short", ""))

    def test_an_unknown_font_fits(self) -> None:
        self.TEXTS = "row_texts=6912:gone:0"
        props = self.bind(width="1")
        self.held[9010] = props["bind"]
        self.run_threads()
        self.assertEqual(self.writes[0], (10025, "row_short", ""))

    def test_the_same_item_served_again_keeps_its_measure(self) -> None:
        first = self.bind()
        again = self.bind()  # a song heard, the net: same probe, arrival and item
        self.assertNotEqual(first["bind"], again["bind"])
        self.assertEqual(again["row_fit"], first["row_fit"])
        self.assertNotEqual(self.bind(item="other")["row_fit"], first["row_fit"])

    def test_a_late_answer_measures_the_row_again(self) -> None:
        props = self.bind()
        self.held[9010] = props["bind"]
        self.run_threads()
        self.labels[6914] = "Your #1 album"  # 9030's word, served again
        word = self.bind(list_id=9030, fit=False)
        self.assertNotIn("row_fit", word)
        self.assertEqual(self.threads, [])  # its own bind measures nothing
        serve._refit(10025, 9010)  # the row's own list: its bind measures it
        self.assertEqual(self.threads, [])
        serve._refit(10025, 9030)
        self.lands[9030] = word["bind"]
        self.run_threads()
        self.assertEqual(
            self.writes[-2:],
            [(10025, "row_short", "true"), (10025, "row_fit", props["row_fit"])],
        )

    def test_no_row_texts_no_measure(self) -> None:
        props = self.bind(fit=False)
        self.assertEqual(list(props), ["bind"])
        self.assertEqual(self.threads, [])

    def measured(self, **bind) -> dict:
        """A bind that lands and is measured; its first item's properties."""
        props = self.bind(**bind)
        self.held[bind.get("list_id", 9010)] = props["bind"]
        self.run_threads()
        return props

    def test_a_late_answer_for_the_same_item_is_measured_afresh(self) -> None:
        self.labels[6912] = ""  # TMDb's wait: the labels hidden, nothing to measure
        first = self.measured()
        self.assertEqual(self.writes[-2][2], "")
        self.labels[6912] = "Special next 12x01 today"  # TMDb's answer, an again
        again = self.bind(again=True)  # same probe, arrival and item
        self.assertNotEqual(again["row_fit"], first["row_fit"])  # waits to be measured
        self.held[9010] = again["bind"]
        self.run_threads()
        self.assertEqual(
            self.writes[-2:],
            [(10025, "row_short", "true"), (10025, "row_fit", again["row_fit"])],
        )

    def test_the_answer_ending_a_tmdb_wait_names_the_waiting_measure(self) -> None:
        waiting = self.measured(pending=True)  # M656: a next row shown meanwhile
        answer = self.bind(again=True)
        self.assertNotEqual(answer["row_fit"], waiting["row_fit"])  # measured afresh
        self.assertEqual(answer["row_fit_was"], waiting["row_fit"])  # kept meanwhile
        self.assertNotIn("row_fit_was", self.bind(again=True))  # no wait before it
        self.measured(pending=True)
        self.assertNotIn("row_fit_was", self.bind(again=True, item="other"))
        waiting = self.measured(pending=True)
        still = self.bind(again=True, pending=True)  # an again while still waiting
        self.assertEqual(still["row_fit_was"], waiting["row_fit"])
        self.assertEqual(self.bind(again=True)["row_fit_was"], still["row_fit"])
        self.measured(pending=True)
        changed = self.bind(again=True, flip="true")  # a library change came too
        self.assertNotIn("row_fit_was", changed)
        self.measured(pending=True)
        self.assertNotIn("row_fit_was", self.bind())  # the net's: its token kept

    def test_a_kept_token_that_fails_keeps_its_measure(self) -> None:
        self.labels[6914] = "New episodes"  # 20 + 71 + 10 + 120 + 50 = 271
        first = self.measured()
        self.assertEqual(self.writes[-2][2], "true")
        self.writes.clear()
        with patch.object(serve, "FIT_WAIT", 0):  # the net's re-serve, covered
            kept = self.bind()
            self.run_threads()
        self.assertEqual(kept["row_fit"], first["row_fit"])
        self.assertEqual(self.writes, [])  # not written fitting over "true"

    def test_measures_of_one_bind_write_in_the_order_they_read(self) -> None:
        props = self.bind()
        self.held[9010] = props["bind"]
        word = self.bind(list_id=9030, fit=False)
        self.held[9030] = word["bind"]
        serve._refit(10025, 9030)  # the pill's late word, measured aside
        own, refit = self.threads
        self.threads.clear()
        measure = serve.row_width

        def slow(*args):  # the row's own measure reads, then the refit reads anew
            width = measure(*args)
            if self.labels[6914] == "New":
                self.labels[6914] = "Your #1 album"
                refit[0](*refit[1])  # numbered later: writes "true"
            return width

        with patch.object(serve, "row_width", slow):
            own[0](*own[1])  # finishes last, read first: writes nothing
        self.assertEqual(
            self.writes,
            [(10025, "row_short", "true"), (10025, "row_fit", props["row_fit"])],
        )

    def test_an_error_after_its_number_never_writes_over_a_measure(self) -> None:
        props = self.bind()
        self.held[9010] = props["bind"]
        word = self.bind(list_id=9030, fit=False)
        self.held[9030] = word["bind"]
        self.labels[6914] = "Your #1 album"
        serve._refit(10025, 9030)
        own, refit = self.threads
        self.threads.clear()
        refit[0](*refit[1])  # the pill's late word measured first: "true"
        with patch.object(serve, "row_width", Mock(side_effect=ValueError)):
            own[0](*own[1])  # numbered after it, then fails: writes nothing
        self.assertEqual(
            self.writes,
            [(10025, "row_short", "true"), (10025, "row_fit", props["row_fit"])],
        )

    def test_a_kept_token_never_written_fails_open(self) -> None:
        first = self.bind()  # never lands: the net serves the same item again
        with patch.object(serve, "FIT_WAIT", 0):  # and that one is covered
            kept = self.bind()
            self.run_threads()  # the first stops (bound again), the kept one waits out
        self.assertEqual(kept["row_fit"], first["row_fit"])
        self.assertEqual(
            self.writes,
            [(10025, "row_short", ""), (10025, "row_fit", first["row_fit"])],
        )

    def test_a_late_answer_that_fails_keeps_the_items_measure(self) -> None:
        self.labels[6914] = "New episodes"  # 20 + 71 + 10 + 120 + 50 = 271
        self.measured()
        self.assertEqual(self.writes[-2][2], "true")
        with patch.object(serve, "FIT_WAIT", 0):  # a dialog opened over it
            again = self.bind(again=True)
            self.run_threads()
        self.assertEqual(
            self.writes[-2:],
            [(10025, "row_short", "true"), (10025, "row_fit", again["row_fit"])],
        )
        self.writes.clear()
        with patch.object(serve, "FIT_WAIT", 0):  # another item's still fails open
            other = self.bind(item="other", again=True)
            self.run_threads()
        self.assertEqual(
            self.writes,
            [(10025, "row_short", ""), (10025, "row_fit", other["row_fit"])],
        )

    def test_late_answers_cut_then_failing_keep_the_items_measure(self) -> None:
        self.labels[6914] = "New episodes"
        self.measured()  # "true"
        self.bind(again=True)  # cut by the next: never written
        again = self.bind(again=True)
        with patch.object(serve, "FIT_WAIT", 0):
            self.run_threads()
        self.assertEqual(
            self.writes[-2:],
            [(10025, "row_short", "true"), (10025, "row_fit", again["row_fit"])],
        )

    def test_a_refit_never_fails_open(self) -> None:
        self.labels[6914] = "Your #1 album"  # 20 + 71 + 10 + 130 + 50: "true"
        props = self.bind()
        self.held[9010] = props["bind"]
        word = self.bind(list_id=9030, fit=False)
        self.held[9030] = word["bind"]
        serve._refit(10025, 9030)
        own, refit = self.threads
        self.threads.clear()
        with patch.object(serve, "row_width", Mock(side_effect=ValueError)):
            refit[0](*refit[1])  # before the row's own measure: never "fits"
        self.assertEqual(self.writes, [])
        own[0](*own[1])
        self.assertEqual(
            self.writes,
            [(10025, "row_short", "true"), (10025, "row_fit", props["row_fit"])],
        )

    def test_a_refit_overtaken_writes_nothing(self) -> None:
        self.bind()  # its own measure still waits: never written
        self.bind(list_id=9030, fit=False)
        serve._refit(10025, 9030)
        self.bind(list_id=9030, fit=False)  # a newer late word: its refit measures
        self.threads[:] = self.threads[1:]  # the first refit alone
        self.run_threads()
        self.assertEqual(self.writes, [])


class GuardTest(unittest.TestCase):
    def test_superseded_is_the_first_test(self) -> None:
        reads = Mock()
        guard = base._FocusGuard(
            "progressbar", "3", reads, 10025, False, superseded=lambda: True
        )
        with patch_areas(getCurrentWindowDialogId=reads):
            self.assertFalse(guard.alive())
        reads.assert_not_called()

    def test_plugin_handlers_hand_it_to_their_guards(self) -> None:
        superseded = Mock(return_value=False)
        ph = handlers.PluginHandlers({"info": "progressbar"}, superseded)
        with patch_areas(getCurrentWindowId=MagicMock(return_value=10025)):
            self.assertIs(ph._guard().superseded, superseded)

    def test_an_info_dialog_is_asked_for_only_under_a_modal(self) -> None:
        asked = Mock(return_value=True)
        for modal, opened in ((base.NO_DIALOG, False), (12003, True)):
            with patch_areas(getCurrentWindowDialogId=lambda: modal, condition=asked):
                self.assertIs(base._info_open(), opened)
        asked.assert_called_once_with(base._INFO_OPEN)


class PlacementTest(unittest.TestCase):
    """reposition_control on one control, its probe answered and its height kept."""

    def setUp(self) -> None:
        self.probe = Mock(return_value=True)
        self.control = Mock(**{"getHeight.return_value": 90})
        self.window = Mock(**{"getControl.return_value": self.control})
        for patcher in (
            patch.object(placement, "condition", self.probe),
            patch.object(placement, "topmost_window_id", return_value=10000),
            patch.object(placement, "Window", return_value=self.window),
            patch.object(placement, "_FOUND", set()),
        ):
            self.enterContext(patcher)

    def test_a_control_found_once_is_not_probed_again(self) -> None:
        self.assertTrue(placement.reposition_control(4043, h=60))
        self.assertTrue(placement.reposition_control(4043, h=80))
        self.probe.assert_called_once()
        self.assertEqual(self.control.setHeight.call_args_list, [((60,),), ((80,),)])

    def test_a_height_it_has_is_not_set(self) -> None:
        self.assertTrue(placement.reposition_control(4043, h=90))
        self.control.setHeight.assert_not_called()

    def test_a_control_gone_with_its_layout_is_probed_again(self) -> None:
        placement.reposition_control(4043, h=60)
        self.window.getControl.side_effect = RuntimeError
        self.assertFalse(placement.reposition_control(4043, h=60))
        self.probe.return_value = False
        self.assertFalse(placement.reposition_control(4043, h=60))
        self.assertEqual(self.window.getControl.call_count, 2)  # the last not looked up


class FavouriteTest(unittest.TestCase):
    def test_no_library_item_is_a_blank_not_a_stop(self) -> None:
        ph = handlers.PluginHandlers({"info": "favourite", "path": "plugin://a/"})
        guard = Mock()
        with (
            patch.object(handlers.PluginHandlers, "_guard", return_value=guard),
            patch("resources.lib.library.favourites.library_key", return_value=""),
        ):
            self.assertEqual(ph.favourite(), [])  # served: 9040's blank, then 9000
            guard.alive.return_value = False
            self.assertIsNone(ph.favourite())  # a move: the request stops


class CleanNameTest(unittest.TestCase):
    def test_it_reads_its_query_not_argv(self) -> None:
        query = "info=clean_name&path=/media/Who%20Am%20I%3F.mkv&label=Who%20Am"
        clean = MagicMock(return_value={"title": "T"})
        with (
            patch.object(sys, "argv", [""]),  # a service's (engine law)
            patch_areas(file_clean_name=clean),
            patch_areas(set_items=MagicMock(side_effect=lambda items: items)),
        ):
            params = serve.parse_plugin_argv(["", "", query])
            items = handlers.PluginHandlers(params, query=query).clean_name()
            clean.assert_called_once_with("/media/Who%20Am%20I%3F.mkv")
        self.assertEqual(
            items[0]["properties"], {"clean_title": "T", "clean_name": "T"}
        )
        self.assertEqual(items[0].get("label"), "Who%20Am")  # as the skin's own label

    def test_near_items_named_by_their_paths(self) -> None:
        near = {
            "ListItem(-1).FileNameAndPath": "/tv/Show.S01E01.mkv",
            "ListItem(1).FileNameAndPath": "/tv/Show.S01E03.Title.mkv",
            "ListItem(2).FileNameAndPath": "/tv/Film.mkv",
            "ListItem(2).DBID": "7",  # a library item keeps its own title
        }
        names = {
            "/tv/Show.S01E01.mkv": {"tvshowtitle": "Show", "episode": "1x01"},
            "/tv/Show.S01E02.mkv": {"tvshowtitle": "Show", "episode": "1x02"},
            "/tv/Show.S01E03.Title.mkv": {
                "tvshowtitle": "Show",
                "episode": "1x03",
                "title": "Title",
            },
        }
        query = "info=clean_name&near=-1,1,2&path=/tv/Show.S01E02.mkv&label=A"
        with (
            patch_areas(file_clean_name=names.__getitem__),
            patch_areas(set_items=MagicMock(side_effect=lambda items: items)),
            patch_areas(
                get_infolabels=lambda target, keys: {
                    key: near.get(f"{target}.{key}", "") for key in keys
                }
            ),
        ):
            params = serve.parse_plugin_argv(["", "", query])
            items = handlers.PluginHandlers(params, query=query).clean_name()
            query = "info=clean_name&near=-1,1,2&path=&label=.."  # a ".." row
            params = serve.parse_plugin_argv(["", "", query])
            names[""] = {}
            parent = handlers.PluginHandlers(params, query=query).clean_name()
        self.assertEqual(parent[0]["properties"]["near_name_2"], "1x03 • Title")
        properties = items[0]["properties"]
        self.assertEqual(properties["clean_name"], "Show • 1x02")
        self.assertEqual(
            {k: v for k, v in properties.items() if k.startswith("near_")},
            {
                "near_path_1": "/tv/Show.S01E01.mkv",
                "near_name_1": "Show • 1x01",
                "near_path_2": "/tv/Show.S01E03.Title.mkv",
                "near_name_2": "1x03 • Title",
            },
        )

    def test_clean_names_in_the_lists_order_parent_last(self) -> None:
        rows = [
            ("/tv/", "", ".."),
            ("/tv/a.S01E01.mkv", "", "a.S01E01.mkv"),
            ("/tv/\udce9.mkv", "", "é.mkv"),
            ("/tv/b.mkv", "Library Title", "b.mkv"),
        ]

        def read(text: str) -> str:
            if text.endswith("Items"):
                return "4" if "All" in text else "3"
            return "".join(f"{value}\t" for row in rows for value in row)

        with (
            patch_areas(infolabel=read),
            patch_areas(
                file_clean_name=lambda path: {"title": "A"} if "/a." in path else {}
            ),
            patch_areas(set_items=MagicMock(side_effect=lambda items: items)),
        ):
            items = handlers.PluginHandlers({"cursor_of": "50"}).clean_names()
            rows.pop()  # the listing changed under the read
            self.assertIsNone(
                handlers.PluginHandlers({"cursor_of": "50"}).clean_names()
            )
        self.assertEqual(
            [(item["label"], item["properties"]["path"]) for item in items],
            [
                ("A", "/tv/a.S01E01.mkv"),
                ("é.mkv", "/tv/.mkv"),
                ("Library Title", "/tv/b.mkv"),
                ("..", "/tv/"),
            ],
        )

    def test_a_list_with_a_cursor_goes_to_its_lists_place(self) -> None:
        reads = {"Container(50).CurrentItem": "0", "Container(9070).NumAllItems": "4"}
        with (
            patch.object(serve, "infolabel", lambda key: reads.get(key, "4")),
            patch.object(serve, "Window") as window,
        ):
            select = window.return_value.getControl.return_value.selectItem
            serve.Server._follow(10025, 9070, "50")
            select.assert_not_called()  # already last, a ".." row's place
            reads["Container(50).CurrentItem"] = "2"
            serve.Server._follow(10025, 9070, "50")
            select.assert_called_once_with(1)

    def test_the_service_hands_its_query_on(self) -> None:
        with patch("resources.lib.plugin.registry.info_handler") as dispatch:
            serve.Server._handle(f"{serve.PLUGIN}{PARAMS}", bool, bool)
        self.assertEqual(dispatch.call_args.args[3], PARAMS)


class FontsTest(unittest.TestCase):
    FONT = (
        "<fontset id='Default'><font><name>{}</name><filename>{}</filename>"
        "<size>{}</size></font></fontset>"
    )

    def test_skin_font_reads_font_xml_once_per_version(self) -> None:
        xml = STAGE / "fonts" / "16x9" / "Font.xml"
        xml.parent.mkdir(parents=True, exist_ok=True)
        xml.write_text(self.FONT.format("body", "a.ttf", 30))
        with (
            patch.object(text, "skin_path", return_value=str(xml)),
            patch.object(text, "font_file", side_effect=lambda name: name),
        ):
            reads = text._font_spec.cache_info().misses
            self.assertEqual(text.skin_font("body"), ("a.ttf", 30))
            self.assertEqual(text.skin_font("body"), ("a.ttf", 30))
            self.assertEqual(text._font_spec.cache_info().misses, reads + 1)
            xml.write_text(self.FONT.format("body", "b.ttf", 32))  # a skin update
            os.utime(xml, ns=(1, xml.stat().st_mtime_ns + 1))
            self.assertEqual(text.skin_font("body"), ("b.ttf", 32))

    def test_skin_font_reads_the_loaded_fontset_else_the_first(self) -> None:
        xml = STAGE / "fontsets" / "16x9" / "Font.xml"
        xml.parent.mkdir(parents=True, exist_ok=True)
        xml.write_text(
            "<fonts>"
            + self.FONT.format("body", "a.ttf", 30)
            + self.FONT.format("body", "sc.ttf", 30).replace("Default", "Noto Sans SC")
            + "</fonts>"
        )
        label = {"icon_darken_label": "T", "icon_darken_label_font": "body"}
        with (
            patch.object(text, "skin_path", return_value=str(xml)),
            patch.object(text, "font_file", side_effect=lambda name: name),
        ):
            for fontset, expected in (
                ("noto sans sc", "sc.ttf"),  # Kodi matches the id in any case
                ("Default", "a.ttf"),
                ("Gone", "a.ttf"),  # an unknown id loads the first fontset
            ):
                with patch.object(text, "infolabel", return_value=fontset):
                    self.assertEqual(text.skin_font("body"), (expected, 30))
                    # The darken's measurement is kept per font, not per font name.
                    fields = ArtOpts.from_params(label, "icon").match_fields()
                    self.assertEqual(fields["darken_label_font"], f"{expected}|30")

    def test_font_file_looks_where_kodi_does(self) -> None:
        addon = STAGE / "resource.fonts.x"
        sc = str(addon / "resources" / "sc.ttf")
        found = {"special://skin/fonts/a.ttf", sc, "special://xbmc/media/Fonts/sc.ttf"}
        answer = {"result": {"addons": [{"path": str(addon)}]}}
        text._FONT_FILES.clear()
        with (
            patch.object(text.xbmcvfs, "exists", side_effect=found.__contains__),
            patch.object(text, "json_call", return_value=answer) as call_,
        ):
            self.assertEqual(text.font_file("a.ttf"), "special://skin/fonts/a.ttf")
            call_.assert_not_called()  # the skin's own font needs no add-on list
            self.assertEqual(text.font_file("sc.ttf"), sc)  # add-ons before xbmc's
            arial = "special://xbmc/media/Fonts/arial.ttf"
            self.assertEqual(
                text.font_file("gone.ttf"), "special://skin/fonts/arial.ttf"
            )
            found.add(arial)
            self.assertEqual(text.font_file("gone.ttf"), arial)  # Kodi's fallback
            found.add("special://home/media/Fonts/gone.ttf")  # installed since
            self.assertEqual(
                text.font_file("gone.ttf"), "special://home/media/Fonts/gone.ttf"
            )
            calls = call_.call_count
            text.font_file("sc.ttf")
            self.assertEqual(call_.call_count, calls)  # a found path is kept

    def test_sentence_cap_ends_at_a_cjk_full_stop(self) -> None:
        self.assertEqual(text.sentence_cap("他来了。她走了。然后"), "他来了。她走了。")
        self.assertEqual(text.sentence_cap("他说：“走吧。”然后"), "他说：“走吧。”")

    def test_a_cjk_line_drops_a_character_for_the_ellipsis(self) -> None:
        font = Mock(getlength=len)
        lines = text.fit_lines(font, "一二三四 五六 七八九十", 9, 1, sentences=False)
        self.assertEqual(lines, ["一二三四 五..."])

    def test_a_clamp_is_keyed_by_the_fonts_file_and_size(self) -> None:
        keys = []
        hit = Mock(return_value="kept")
        with (
            patch.object(text, "infolabel", return_value="1920"),
            patch("resources.lib.shared.sqlite.TruncateCacheHandler") as cache,
            patch(
                "resources.lib.shared.hash.short_hash",
                side_effect=lambda joined, length: keys.append(joined),
            ),
        ):
            cache.return_value.get_entry = hit
            for spec in (("a.ttf", 30), ("b.ttf", 30)):
                with patch.object(text, "font_entry", return_value=spec):
                    text.clamp_text(text="T", font="body", max_width=9, max_lines=1)
        self.assertNotEqual(*keys)
        self.assertNotIn("body", keys[0])
        self.assertIn("a.ttf|30", keys[0])

    def test_a_clamped_line_leaves_room_for_kodis_shaping(self) -> None:
        with (
            patch.object(text, "infolabel", return_value="1920"),
            patch.object(text, "font_entry", return_value=("a.ttf", 30)),
            patch.object(text, "font_file"),
            patch.object(text, "load_font"),
            patch.object(text, "KodiMetric", return_value=Mock(getlength=len)),
            patch("resources.lib.shared.sqlite.TruncateCacheHandler") as cache,
        ):
            cache.return_value.get_entry.return_value = None
            for width, clamped in ((9, "one[CR]three"), (10, "one three")):
                fitted = text.clamp_text(
                    text="one three", font="body", max_width=width, max_lines=2
                )
                self.assertEqual(fitted, clamped)


class ThreadsTest(unittest.TestCase):
    def test_sqlite_keeps_a_connection_per_thread(self) -> None:
        path = str(STAGE / "threads.db")
        mine = [sqlite.ApiCacheHandler.__new__(sqlite.ApiCacheHandler) for _ in "ab"]
        for handler in mine:
            handler.db_path = path
        theirs = []
        thread = Thread(target=lambda: theirs.append(mine[0]._conn))
        # Closed as the thread ends, not at some later garbage collection.
        with patch.object(sqlite._Connection, "close") as close:
            thread.start()
            thread.join()
        close.assert_called_once_with()
        self.assertIs(mine[0]._conn, mine[1]._conn)
        self.assertIsNot(mine[0]._conn, theirs[0])
        # NORMAL (1): no disk flush per commit.
        self.assertEqual(mine[0]._conn.execute("PRAGMA synchronous").fetchone()[0], 1)

    def test_schema_once_per_process(self) -> None:
        path = str(STAGE / "schema.db")
        with (
            patch.object(sqlite, "create_dir"),
            patch.object(sqlite.ApiCacheHandler, "_initialize_database") as init,
        ):
            sqlite.ApiCacheHandler(path)
            sqlite.ApiCacheHandler(path)
        init.assert_called_once()

    def test_cache_only_holds_its_thread_only(self) -> None:
        seen = []
        with cache.cache_only():
            thread = Thread(target=lambda: seen.append(cache._offline.get()))
            thread.start()
            thread.join()
            seen.append(cache._offline.get())
        self.assertEqual(seen, [False, True])


class ArtworkTest(unittest.TestCase):
    def tmdb_ask(self, again: Mock | None) -> dict:
        """
        What a TMDb-extended family read asks _get_tmdb_item.

        :param again: The served list's re-serve; None for a plugin call.
        :return: The ask's keywords.
        """
        asked = {}
        params = {"info": "artwork", "target": "50", "get_extra_multiart": "true"}
        ph = handlers.PluginHandlers(params, (lambda: False) if again else None, again)
        with (
            patch.object(
                handlers.PluginHandlers,
                "_get_tmdb_item",
                lambda self, **kwargs: (asked.update(kwargs), False),
            ),
            patch_areas(infolabel=MagicMock(return_value="")),
            patch("resources.lib.art.multiart.build_multiart_dict", return_value={}),
        ):
            ph._multiart_dict("Container(50).ListItem", "fanart")
        return asked

    def test_served_tmdb_extras_are_fetched_aside(self) -> None:
        again = Mock()
        asked = self.tmdb_ask(again)
        self.assertIs(asked["aside"], again)  # its news serves artwork again
        self.assertTrue(asked["cache_only"])

    def test_a_plugin_call_reads_the_cache_only(self) -> None:
        asked = self.tmdb_ask(None)
        self.assertIsNone(asked["aside"])
        self.assertTrue(asked["cache_only"])


class HashTest(unittest.TestCase):
    def test_a_thumbs_digest_is_kept_by_the_files_identity(self) -> None:
        thumb = STAGE / "thumb.jpg"
        thumb.write_bytes(b"one")
        first = kept_hash(thumb)
        with patch("builtins.open", side_effect=AssertionError("read again")):
            self.assertEqual(kept_hash(thumb), first)
        thumb.write_bytes(b"two")  # Kodi re-caches: a new file
        os.utime(thumb, ns=(1, thumb.stat().st_mtime_ns + 1))
        self.assertNotEqual(kept_hash(thumb), first)
        thumb.unlink()  # Refresh removes the copy
        self.assertIsNone(kept_hash(thumb))

    def test_the_builders_digest_reads_the_file_each_time(self) -> None:
        output = STAGE / "output.xml"
        output.write_bytes(b"one")
        first = file_hash(output)
        mtime = output.stat().st_mtime_ns
        output.write_bytes(b"two")  # a rewrite of the same size, same mtime
        os.utime(output, ns=(1, mtime))
        self.assertNotEqual(file_hash(output), first)


class ImagesTest(unittest.TestCase):
    def test_a_serves_opened_sources_are_closed(self):
        image = Mock()

        def handle(**kwargs):
            kwargs["shared"]["images"]["u"] = image
            raise ValueError  # closed however the serve ends

        ed = object.__new__(editor.ImageEditor)
        with (
            patch.object(editor.ImageEditor, "_drafts", return_value={}),
            patch.object(editor.ImageEditor, "_handle_jobs", side_effect=handle),
        ):
            self.assertEqual(
                ed.image_processor({"background": ()}, {"background": 1}), {}
            )
        image.close.assert_called_once()

    def test_a_moved_item_stops_before_the_next_process(self):
        ed = object.__new__(editor.ImageEditor)
        ed.__dict__["cache_manager"] = Mock(**{"read_lookup.return_value": None})
        opts = Mock(url="u", **{"enabled.return_value": True})
        with (
            patch.object(editor.ImageEditor, "_drafts", return_value={}),
            patch.object(editor.ImageEditor, "_expected_from_spec", return_value={}),
            patch.object(editor.ImageEditor, "_run_processor") as run,
        ):
            art = ed.image_processor(
                {"background": ("blur",)}, {"background": opts}, alive=lambda: False
            )
        self.assertIsNone(art)
        run.assert_not_called()

    def test_a_moved_item_stops_its_band_part_way(self):
        from PIL import Image

        from resources.lib.art.darken import ColorDarken

        calls = []

        def check():
            calls.append(1)
            if len(calls) == 2:
                raise editor._Stopped

        darken = ColorDarken(Mock(cfg=Mock(band_tolerance=0.05)))
        area = Image.new("RGB", (64, 32), "#808080")
        with self.assertRaises(editor._Stopped):
            darken._change(
                area, [(8, 8, 56, 24)], 4, 0, 4.5, {"ff000000": "ffffffff"}, check
            )
        self.assertEqual(len(calls), 2)


FAMILY = ("a.jpg", "b.jpg")
TURN = serve.Turn(SETTLE, 10025, 9300, (9400, 6932), "54/3/12/v", FAMILY)
ART = _lists(9300)
ARTWORK = "info=artwork&slides=9400:6932"  # a row whose family turns on 9400


def _bound(family: tuple[str, ...], identity: str = "54/3/12/v") -> list[tuple]:
    """9300's bound item: its family as multiart keys, its identity."""
    art = dict(zip(["multiart", *(f"multiart{i}" for i in range(1, 9))], family))
    listitem = Mock(getArt=lambda key: art.get(key, ""), getProperty={}.get)
    listitem.getProperty = lambda key: identity if key == "identity" else ""
    return [("plugin://x/artwork", listitem, False)]


TYPED = "info=typewriter&target_id=4020&label=Heat • 1995"
LINE = SETTLE._replace(lists=_lists(9010, 9020))
TYPEWRITER = _lists(9020)


class _Home(dict):
    """Home's properties, as a Window(10000) reads and writes them."""

    def getProperty(self, key: str) -> str:
        return self.get(key, "")

    def setProperty(self, key: str, value: str) -> None:
        self[key] = value


class TypewriterTest(unittest.TestCase):
    """9020 last: its line starts on its own thread and stands while its params do."""

    setUp, tearDown, _run = ServeTest.setUp, ServeTest.tearDown, ServeTest._run

    def _standing(self, retired: bool = False):
        return patch.object(typewriter, "line_retired", return_value=retired)

    def test_only_the_services_stop_ends_a_line_here(self) -> None:
        server = _server(PARAMS, TYPED)
        self._run(server, LINE)
        bar, line = (c.args[1] for c in server._handle.call_args_list)
        server.request = SETTLE._replace(value="54/4/13/v")  # the next arrival
        self.props["artwork_cursor_primary"] = "54/4/13/v"
        self.assertTrue(bar())  # a list's serve is over
        self.assertFalse(line())  # the line's lease and guard stop it, not this
        server.stopped = True
        self.assertTrue(line())

    def test_the_same_line_stands_a_new_mark_too(self) -> None:
        server = _server(TYPED)
        self._run(server, LINE._replace(lists=TYPEWRITER))
        self.assertEqual(server.bound[9020]["params"], TYPED)
        server._handle.reset_mock(), server._bind.reset_mock()
        self.props["artwork_cursor_primary"] = "54/3/12/v2"
        with self._standing():  # Search's next key: a new mark, the same item
            self._run(server, LINE._replace(lists=TYPEWRITER, value="54/3/12/v2"))
        server._handle.assert_not_called(), server._bind.assert_not_called()
        server.probes = [TYPED.replace("Heat", "Heat (1995)")]  # its label changed
        with self._standing():
            self._run(server, LINE._replace(lists=TYPEWRITER, value="54/3/12/v2"))
        server._handle.assert_called_once()

    def test_a_started_line_binds_under_a_dialog(self) -> None:
        server = _server(TYPED)
        tops = iter([10025, 10025])  # its probe read on top, a menu at the bind
        with patch.object(
            serve, "topmost_window_id", side_effect=lambda: next(tops, 10106)
        ):
            self._run(server, LINE._replace(lists=TYPEWRITER))
        server._bind.assert_called_once()  # its item holds no reads
        self.assertEqual(server.bound[9020]["params"], TYPED)

    def test_a_started_line_a_move_cuts_binds_nothing(self) -> None:
        server = _server(TYPED)
        server._handle.side_effect = (
            lambda *a: self.props.update(
                artwork_cursor_primary="54/4/13/v"  # a move lands as it starts
            )
            or []
        )
        self._run(server, LINE._replace(lists=TYPEWRITER))
        server._bind.assert_not_called()  # the move's scroll retires it anyway
        self.assertEqual(server.failed, {})

    def test_a_none_binds_the_blank_each_time(self) -> None:
        server = _server(serve.NONE)  # a rail with no line, as Home's daily mixes
        request = LINE._replace(lists=TYPEWRITER)
        for mark in ("54/3/12/v", "54/4/13/v"):
            self.props["artwork_cursor_primary"] = mark
            self._run(server, request._replace(value=mark))
        self.assertEqual(server._bind.call_count, 2)  # a none is no line
        server._handle.assert_not_called()  # a none binds the blank, no handler
        # A real line after it still stands; after a none it types again
        for probe, mark in (
            (TYPED, "54/5/14/v"),
            (TYPED, "54/5/14/v2"),
            (serve.NONE, "54/6/15/v"),
            (TYPED, "54/5/14/v3"),
        ):
            server.probes = [probe]
            self.props["artwork_cursor_primary"] = mark
            with self._standing():
                self._run(server, request._replace(value=mark))
        self.assertEqual(server._handle.call_count, 2)
        self.assertEqual(server.bound[9020]["params"], TYPED)

    def test_a_retired_line_types_again(self) -> None:
        server = _server(TYPED)
        request = LINE._replace(lists=TYPEWRITER)
        self._run(server, request)
        self.props["artwork_cursor_primary"] = "54/3/12/v2"
        with self._standing(retired=True):
            self._run(server, request._replace(value="54/3/12/v2"))
        self.assertEqual(server._handle.call_count, 2)

    def test_a_repeat_serves_only_its_retired_line(self) -> None:
        server = _server()
        server.probes = {6910: [PARAMS], 6920: [TYPED]}
        with self._standing():
            self._run(server, LINE)
        server._handle.reset_mock()
        with self._standing():
            self._run(server, LINE)  # a repeat: nothing
        server._handle.assert_not_called()
        with self._standing(retired=True):
            self._run(server, LINE)
        server._handle.assert_called_once()  # 9020 alone
        self.assertEqual(server._bind.call_args.args[1], 9020)
        self.assertEqual(server.last[WINDOW], LINE)
        self.assertEqual(server.finished[WINDOW], LINE)

    def test_retired_is_any_lease_but_its_runs(self) -> None:
        home = _Home()
        with (
            patch.object(typewriter, "Window", return_value=home),
            patch.object(typewriter, "home", return_value=home),
        ):
            token = typewriter.claim_line(4020)
            self.assertFalse(serve.Server._retired(f"{serve.PLUGIN}{TYPED}"))
            for lease in ("scroll", "t2"):  # the skin's retire, another run's
                home["typewriter_current_4020"] = lease
                self.assertTrue(serve.Server._retired(TYPED))
            home["typewriter_current_4020"] = token
            self.assertFalse(serve.Server._retired("none"))  # it names no line

    def test_a_stopped_line_hands_its_lease_back(self) -> None:
        home = _Home()
        monitor = Mock(**{"abortRequested.return_value": False})
        monitor.waitForAbort.return_value = False
        windows = {10000: home, 10025: Mock()}
        took = lambda: home.setProperty("typewriter_current_4020", "t2") or False
        with (
            patch.object(typewriter, "Window", side_effect=lambda i: windows[i]),
            patch.object(typewriter, "home", return_value=home),
            patch.object(typewriter, "Monitor", return_value=monitor),
            patch.object(typewriter, "topmost_window_id", return_value=10025),
        ):
            line = partial(
                typewriter.type_line, 10025, 4020, "A", Mock(), max_lines=None
            )
            line(start_delay=0, alive=lambda: False)  # lost focus
            self.assertEqual(home["typewriter_current_4020"], "scroll")
            windows[10025].getControl.return_value.setText.assert_called_with("")
            line(start_delay=0, alive=took)  # another run took it
            self.assertEqual(home["typewriter_current_4020"], "t2")

    def _typed(
        self, texts: list, label: str = "A", max_time: float = 0, pages: int = 1
    ) -> tuple[list, Mock]:
        """Type label as the box reads texts, then its own; return reads and shows."""
        home = _Home()
        monitor = Mock(**{"abortRequested.return_value": False})
        monitor.waitForAbort.return_value = False
        box = Mock()
        windows = {10000: home, 10025: Mock(**{"getControl.return_value": box})}
        texts = iter(texts)
        events = []

        def reads(info: str) -> str:
            if info != "Control.GetLabel(4020)":
                return str(pages)  # NumPages
            # Once the scripted reads run out, the box reads what was last sent to it.
            events.append(shown := next(texts, box.setText.call_args.args[0]))
            return shown

        box.setVisible.side_effect = lambda shown: events.append(shown)
        with (
            patch.object(typewriter, "Window", side_effect=lambda i: windows[i]),
            patch.object(typewriter, "home", return_value=home),
            patch.object(typewriter, "Monitor", return_value=monitor),
            patch.object(typewriter, "infolabel", side_effect=reads),
            patch.object(typewriter, "compute_rect", return_value=(0, 0, 600, 30)),
            patch.object(typewriter, "topmost_window_id", return_value=10025),
        ):
            typewriter.type_line(
                10025,
                4020,
                label,
                Mock(track_h=30, valign="top"),
                max_lines=None,
                start_delay=0,
                alive=lambda: True,
                max_time=max_time,
            )
        return events, box

    def test_a_line_shows_once_its_box_reads_empty(self) -> None:
        events, box = self._typed(["Heat • 1995", ""])  # the clear lands a step late
        self.assertEqual(events[:3], ["Heat • 1995", "", True])
        box.setText.assert_called_with("A")

    def test_a_box_refilled_after_its_clear_shows_after_the_budget(self) -> None:
        late = ["Heat • 1995"] * typewriter._REVEAL_STEPS  # an older run's last text
        events, box = self._typed(late)
        self.assertEqual(events[: len(late) + 1], [*late, True])
        box.setText.assert_called_with("A")

    def test_a_label_past_max_time_types_evenly_over_its_lines_time(self) -> None:
        # 0.7 s is 28 steps; a second line adds half of that, a third a third.
        for size, lines, steps in (
            (27, 1, 27), (28, 1, 28), (31, 1, 28), (60, 1, 28),
            (31, 2, 31), (60, 2, 42), (120, 3, 51), (120, 4, 51),
        ):  # fmt: skip
            label = "x" * size
            _, box = self._typed([], label, max_time=0.7, pages=lines)
            sent = [call.args[0] for call in box.setText.call_args_list]
            # Growing the box resends the text it holds: count each text once.
            typed = [t for t in dict.fromkeys(s.partition("[")[0] for s in sent) if t]
            jumps = {len(b) - len(a) for a, b in zip(["", *typed], typed)}
            self.assertEqual((len(typed), typed[-1]), (steps, label))
            self.assertLessEqual(max(jumps) - min(jumps), 1)

    def test_a_tagged_label_is_never_sent_whole_to_count_its_lines(self) -> None:
        _, box = self._typed([], "[B]" + "x" * 60 + "[/B]", max_time=0.7, pages=3)
        sent = [call.args[0] for call in box.setText.call_args_list]
        self.assertFalse([text for text in sent if "COLOR" in text])
        _, box = self._typed([], "x" * 60 + " [Live]", max_time=0.7, pages=3)
        self.assertIn(
            "[COLOR 00ffffff]" + "x" * 60 + " [Live][/COLOR]",
            box.setText.call_args_list[1].args[0],
        )

    def test_a_word_is_sent_whole_so_it_wraps_before_it_types(self) -> None:
        clear = "[COLOR 00ffffff]{}[/COLOR]"
        self.assertEqual(typewriter._typed("Heat • 1995", 1), "H" + clear.format("eat"))
        self.assertEqual(typewriter._typed("Heat • 1995", 4), "Heat")
        self.assertEqual(
            typewriter._typed("Heat • 1995", 7), "Heat • " + clear.format("1995")
        )
        self.assertEqual(typewriter._typed("Heat • 1995", 11), "Heat • 1995")
        # The skin joins with no-break spaces, which Kodi doesn't wrap at.
        self.assertEqual(
            typewriter._typed("Heat •\xa01995", 5), "Heat " + clear.format("•\xa01995")
        )
        # Text with a tag up to the word's end is sent as typed.
        self.assertEqual(typewriter._typed("[B]Heat[/B] 1995", 4), "[B]H")
        tagged = "[COLOR ffabcdef]Heat 1995[/COLOR]"
        self.assertEqual(typewriter._typed(tagged, 15), tagged[:15])
        self.assertEqual(typewriter._typed(tagged, 22), tagged[:22])

    def test_an_again_asks_the_line_too(self) -> None:
        server = _server()
        server._ring = Mock()
        arrival = LINE._replace(lists=_lists(9000, 9010, 9020))
        _kept(server, 10025, arrival)
        server.finished[WINDOW] = server.request = arrival
        server.lines = {10025: 9020}  # the list its line was served in
        server.again(9000)
        server._ring.assert_called_once_with(
            LINE._replace(lists=_lists(9000, 9020), again=True)
        )

    def test_an_again_while_the_line_waits_serves_it_after_the_answer(self) -> None:
        server = _server()
        server._ring = Mock()
        request = LINE._replace(lists=_lists(9000, 9020))
        server.request = request
        server.probes = {6900: [PARAMS], 6920: [serve.WAIT, TYPED]}
        kodi = _reads(server)

        def reads(label: str) -> str:
            value = kodi(label)
            if value == serve.WAIT:
                server.again(9000)  # TMDb answers 9000 while 9020 waits
            return value

        server.busy = True  # the worker's: an again waits until it is free
        with patch.object(serve, "infolabel", side_effect=reads):
            server._serve(request)
        server._ring.assert_not_called()
        server._idle()
        self.assertEqual(server._handle.call_count, 1)  # 9000: the line holds off
        server._ring.assert_called_once_with(request._replace(again=True))
        server._handle.reset_mock()
        server.request = again = request._replace(again=True)
        with patch.object(serve, "infolabel", side_effect=kodi), self._standing():
            server._serve(again)
        self.assertEqual(server._handle.call_count, 2)  # 9000, then the line once

    def test_a_line_waiting_for_the_late_answer_itself_gives_way(self) -> None:
        server = _server()
        server._ring = Mock()
        request = LINE._replace(lists=_lists(9000, 9020, 9301))
        server.request, server.lines = request, {10000: 9020}  # Home's so far
        server.probes = {6900: [PARAMS], 6920: [serve.WAIT], 6931: [PARAMS]}
        kodi, looks = _reads(server), []

        def reads(label: str) -> str:
            if (value := kodi(label)) == serve.WAIT:
                looks.append(label)
                if len(looks) == 2:  # TMDb answers; the probe still waits
                    server.again(9000)
            return value

        server.busy = True
        with patch.object(serve, "infolabel", side_effect=reads):
            server._serve(request)
        self.assertEqual(len(looks), 2)
        self.assertEqual(server._handle.call_count, 2)  # 9000 and 9301, not the line
        server._idle()
        server._ring.assert_called_once_with(
            request._replace(lists=_lists(9000, 9020), again=True)
        )

    def test_a_bar_waiting_for_the_art_still_fetched_gives_way_once_it_lands(self):
        server = _server()
        server._ring = Mock()
        request = SETTLE._replace(lists=_lists(9300, 9010))
        server.request = request
        _kept(server, 10025, request)
        server.probes = {6930: [PARAMS], 6910: [serve.WAIT]}
        server._handle.side_effect = lambda *a: None  # 9300's art isn't cached yet
        server._fetching = Mock(return_value=True)
        kodi, looks = _reads(server), []

        def reads(label: str) -> str:
            if (value := kodi(label)) == serve.WAIT:
                looks.append(label)
                if len(looks) == 2:  # the art lands; the bar waits for its page
                    server.again(9300)
            return value

        server.busy = True
        with patch.object(serve, "infolabel", side_effect=reads):
            server._serve(request, net=True)
        self.assertEqual(len(looks), 2)
        server._idle()
        server._ring.assert_called_once_with(request._replace(again=True))

    def test_a_line_giving_way_while_art_is_fetched_leaves_its_serve_unfinished(self):
        server = _server()
        request = LINE._replace(lists=_lists(9300, 9020))
        server.request, server.lines = request, {10025: 9020}
        _kept(server, 10025, request)
        server.probes = {6930: [PARAMS], 6920: [serve.WAIT]}
        server._handle.side_effect = lambda *a: None  # 9300's art isn't cached yet
        server._fetching = Mock(return_value=True)
        server.asked = {WINDOW: {9000}}
        with patch.object(serve, "infolabel", side_effect=_reads(server)):
            server._serve(request, net=True)
        self.assertEqual(server.asked, {WINDOW: {9000, 9020}})
        self.assertNotIn(WINDOW, server.finished)

    def test_a_late_answer_for_a_list_ahead_leaves_the_line_be(self) -> None:
        server = _server(PARAMS, PARAMS, TYPED)
        server._ring = Mock()
        calls = iter([lambda: server.again(9010)])  # asked at 9000: 9010 is ahead
        server._handle.side_effect = lambda *a: next(calls, lambda: None)() or []
        self._run(server, LINE._replace(lists=_lists(9000, 9010, 9020)))
        self.assertEqual(server._handle.call_count, 3)  # the line typed in turn
        server._ring.assert_not_called()

    def test_a_repeat_whose_line_waits_serves_it_alone(self) -> None:
        server = _server()
        server.probes = {6910: [PARAMS], 6920: [TYPED]}
        self._run(server, LINE)
        server._handle.reset_mock()
        server.probes[6920] = [serve.WAIT, serve.WAIT, TYPED]  # the region's switch
        with self._standing(retired=True):  # the line was cleared meanwhile
            self._run(server, LINE)
        server._handle.assert_called_once()  # 9020 alone, once the wait is out
        self.assertEqual(server._bind.call_args.args[1], 9020)
        server._handle.reset_mock()
        server.probes[6920] = [serve.WAIT, TYPED]
        with self._standing():  # a line that still stands is left be
            self._run(server, LINE)
        server._handle.assert_not_called()

    def test_a_claim_and_a_hand_back_share_one_lock(self) -> None:
        home = _Home()
        lock = Mock(wraps=typewriter.LEASE_LOCK)
        lock.__enter__ = Mock(side_effect=lambda *a: lock._mock_wraps.acquire())
        lock.__exit__ = Mock(side_effect=lambda *a: lock._mock_wraps.release())
        windows = {10000: home, 10025: Mock()}
        monitor = Mock(**{"abortRequested.return_value": False})
        monitor.waitForAbort.return_value = False
        with (
            patch.object(typewriter, "LEASE_LOCK", lock),
            patch.object(typewriter, "Window", side_effect=lambda i: windows[i]),
            patch.object(typewriter, "home", return_value=home),
            patch.object(typewriter, "Monitor", return_value=monitor),
        ):
            typewriter.type_line(
                10025,
                4020,
                "A",
                Mock(),
                max_lines=None,
                start_delay=0,
                alive=lambda: False,
            )
        self.assertEqual(lock.__enter__.call_count, 2)  # the claim, the hand-back

    def test_live_reads_the_kept_home(self) -> None:
        with patch.object(serve, "home_property", return_value=CURSOR) as read:
            self.assertTrue(SETTLE.live())
        read.assert_called_once_with("artwork_cursor_primary")


class TypewriterHandlerTest(unittest.TestCase):
    """The handler: served, its line starts on a thread; a plugin call types it inline."""

    def _typewriter(self, superseded: Callable[[], bool] | None, **params: str):
        params = {"info": "typewriter", "target_id": "4020", **params}
        ph = handlers.PluginHandlers(params, superseded)
        guard = Mock(**{"alive.return_value": True})
        animation = MagicMock()
        thread = MagicMock()
        with (
            patch_areas(getCurrentWindowId=MagicMock(return_value=10025)),
            patch_areas(window_property=MagicMock()),
            patch.object(ph, "_guard", return_value=guard),
            patch_areas(type_line=animation),
            patch_areas(claim_line=MagicMock(return_value="t1")),
            patch_areas(reset_line=MagicMock()),
            patch_areas(Thread=thread),
        ):
            return ph.typewriter(), animation, thread

    def test_served_it_types_on_its_own_thread(self) -> None:
        items, animation, thread = self._typewriter(Mock(return_value=False), label="A")
        self.assertEqual(items, [])  # 9020 is bound: the arrival is answered
        animation.assert_not_called()
        run, label = thread.call_args.kwargs["args"]
        self.assertEqual(label, "A")
        thread.return_value.start.assert_called_once()
        run()
        animation.assert_called_once()
        self.assertEqual(animation.call_args.kwargs["token"], "t1")  # claimed first

    def test_a_plugin_call_types_inline(self) -> None:
        items, animation, thread = self._typewriter(None, label="A")
        self.assertEqual(items, [])
        animation.assert_called_once()
        self.assertNotIn("token", animation.call_args.kwargs)  # claims its own
        thread.assert_not_called()

    def test_a_reset_or_no_label_answers_a_stop_doesnt(self) -> None:
        self.assertEqual(self._typewriter(Mock(return_value=False))[0], [])
        self.assertEqual(self._typewriter(None, reset="true")[0], [])
        self.assertIsNone(self._typewriter(Mock(return_value=True), label="A")[0])

    def test_its_pos_is_the_identity_its_guard_checks(self) -> None:
        params = {"info": "typewriter", "target_id": "4020", "label": "A"}
        params["identity_labels"] = "Container(50).ListItem.DBID"
        ph = handlers.PluginHandlers(params, None)
        prop = MagicMock()
        with (
            patch_areas(getCurrentWindowId=MagicMock(return_value=10025)),
            patch_areas(window_property=prop),
            patch_areas(infolabel=MagicMock(return_value="42")),
            patch.object(base._FocusGuard, "alive", return_value=True),
            patch_areas(type_line=MagicMock()),
            patch_areas(claim_line=MagicMock(return_value="t1")),
        ):
            ph.typewriter()
        # No focus_guard: the identity read at the start, not empty.
        prop.assert_any_call("typewriter_pos", value="42")

    def test_a_lines_error_is_logged_on_its_thread(self) -> None:
        ph = handlers.PluginHandlers({"info": "typewriter"}, Mock())
        with patch.object(log, "exception") as logged:
            ph._type(Mock(side_effect=RuntimeError), "A")
        logged.assert_called_once()


class RotateTest(unittest.TestCase):
    """A family turns on its slides list: one slide a beat, made late in the dwell."""

    def setUp(self) -> None:
        self.props = {"artwork_cursor_primary": CURSOR}
        home = Mock(getProperty=lambda key: self.props.get(key, ""))
        self.patches = [
            patch.object(serve, "getCurrentWindowId", return_value=10025),
            patch.object(serve, "topmost_window_id", return_value=10025),
            patch.object(serve, "Window", return_value=home),
            patch.object(serve, "home_property", lambda k: self.props.get(k, "")),
            patch.object(serve, "infolabel", return_value="q"),  # the slide probe's
            patch.object(serve, "DWELL", 0),
        ]
        for p in self.patches:
            self.enterContext(p)

    def _serve(self, server: serve.Server, request: serve.Request) -> None:
        server.request = request
        with patch.object(serve, "infolabel", side_effect=_reads(server)):
            server._serve(request)

    def test_a_rows_slides_hand_its_family_and_identity(self) -> None:
        server = _server(ARTWORK)
        server._handle.return_value = _bound(FAMILY)
        request = SETTLE._replace(lists=ART)
        self._serve(server, request)
        self.assertEqual(server.turn, TURN._replace(request=request))
        self.assertTrue(server.handed.is_set())

    def test_a_row_naming_no_slides_hands_nothing_and_stops_its_lists(self) -> None:
        server = _server(PARAMS)
        server._handle.return_value = _bound(FAMILY)
        self._serve(server, SETTLE._replace(lists=ART))
        self.assertIsNone(server.turn)
        self.assertFalse(server.handed.is_set())
        server.turn = TURN  # turning on this list: its next bind stops it
        self.props["artwork_cursor_primary"] = "54/3/12/v2"
        self._serve(server, SETTLE._replace(lists=ART, value="54/3/12/v2"))
        self.assertIsNone(server.turn)
        self.assertTrue(server.handed.is_set())

    def test_a_repeat_turns_its_family_again_once_its_turn_ended(self) -> None:
        server = _server(ARTWORK)
        server._handle.return_value = _bound(FAMILY)
        request = SETTLE._replace(lists=ART)
        self._serve(server, request)
        server.handed.clear()
        self._serve(server, request._replace())  # a repeat while it turns: kept
        self.assertFalse(server.handed.is_set())
        server.turn = None  # a dialog's ring over it ended the turn
        self._serve(server, request._replace())
        server._handle.assert_called_once()  # held: no new serve
        self.assertEqual(server.turn, TURN._replace(request=request))
        self.assertTrue(server.handed.is_set())

    def test_a_family_of_one_or_none_stops_the_turn(self) -> None:
        server = _server()
        for items in (_bound(("a.jpg",)), []):
            server.turn = TURN
            family = serve.Server._family(items)
            server._hand(serve.Turn(SETTLE, 10025, 9300, (9400, 6932), *family))
            self.assertIsNone(server.turn)
            self.assertTrue(server.handed.is_set())

    def turn(
        self, server: serve.Server, beats: int, slide: Callable | None = None
    ) -> list[str]:
        """
        Run the rotation for so many beats, then stop the service: a beat asks
        whether the turn goes on before its slide is made and before its bind.

        :param server: A Server without its threads, its turn handed.
        :param beats: Beats to turn before the stop.
        :param slide: _slide's stand-in; by default each slide made and recorded.
        :return: The slides the default stand-in made, in order.
        """
        made = []
        ticks = iter(range(2 * beats))

        def turning(turn: serve.Turn) -> bool:
            if next(ticks, None) is None:
                server.stopped = True
                server.handed.set()
            return not server.stopped

        server._turning = turning
        server._slide = Mock(
            side_effect=slide
            or (lambda turn, url: made.append(url) or ([("s", url, False)], "q"))
        )
        server.handed.set()
        server._rotate()
        return made

    def test_turns_from_slide_1_round_again_binding_each(self) -> None:
        server = _server()
        server.request, server.turn = SETTLE, TURN
        made = self.turn(server, 3)
        self.assertEqual(made, ["b.jpg", "a.jpg", "b.jpg"])
        self.assertEqual(
            [c.args for c in server._bind.call_args_list],
            [(10025, 9400, [("s", url, False)], CURSOR, "") for url in made],
        )

    def test_a_short_rest_makes_nothing(self) -> None:
        server = _server()
        server.request, server.turn = SETTLE, TURN
        self.assertEqual(self.turn(server, 0), [])
        server._bind.assert_not_called()

    def test_a_beat_under_a_dialog_binds_nothing(self) -> None:
        server = _server()
        server.request, server.turn = SETTLE, TURN
        with patch.object(serve, "topmost_window_id", return_value=10106):
            self.turn(server, 2)
        server._bind.assert_not_called()

    def test_a_slide_not_made_binds_nothing_and_turns_on(self) -> None:
        server = _server()
        server.request, server.turn = SETTLE, TURN
        made = self.turn(server, 2, lambda turn, url: None)
        server._bind.assert_not_called()
        self.assertEqual(server._slide.call_count, 2)
        self.assertEqual(made, [])

    def test_a_new_family_ends_the_turn_and_starts_its_own(self) -> None:
        server = _server()
        server.request, server.turn = SETTLE, TURN
        other = TURN._replace(identity="54/4/13/v", family=("c.jpg", "d.jpg"))

        def slide(turn: serve.Turn, url: str) -> tuple[list[tuple], str]:
            if turn is TURN:
                server._hand(other)  # 9300 binds the next item mid-dwell
            return [("s", url, False)], "q"

        made = self.turn(server, 3, slide)
        self.assertEqual(made, [])
        self.assertEqual(
            [c.args[2][0][1] for c in server._bind.call_args_list], ["d.jpg", "c.jpg"]
        )

    def test_an_error_costs_the_turn_not_the_thread(self) -> None:
        server = _server()
        server.request, server.turn = SETTLE, TURN
        other = TURN._replace(family=("c.jpg", "d.jpg"))

        def slide(turn: serve.Turn, url: str) -> tuple[list[tuple], str]:
            if turn is TURN:
                server._hand(other)  # handed as the error lands: the thread turns it
                raise ValueError
            return [("s", url, False)], "q"

        self.turn(server, 2, slide)
        self.assertEqual(server._bind.call_args.args[2], [("s", "d.jpg", False)])

    def test_an_again_of_the_same_family_keeps_the_turn(self) -> None:
        server = _server()
        server.turn = TURN
        again = TURN._replace(request=SETTLE._replace(lists=ART, again=True))
        server._hand(again)
        self.assertIs(server.turn, TURN)
        self.assertFalse(server.handed.is_set())
        for changed in (
            again._replace(family=("a.jpg", "c.jpg")),  # TMDb's extras landed
            again._replace(request=SETTLE._replace(value="m2")),  # a new arrival
        ):
            server._hand(changed)
            self.assertIs(server.turn, changed)
            self.assertTrue(server.handed.is_set())
            server.handed.clear()

    def test_a_slow_slide_never_bunches_the_next(self) -> None:
        server = _server()
        server.request, server.turn = SETTLE, TURN
        bound = []
        server._bind.side_effect = lambda *args: bound.append(time.monotonic())

        def slide(turn: serve.Turn, url: str) -> tuple[list[tuple], str]:
            if not bound:
                time.sleep(0.15)  # past its beat: bound late
            return [("s", url, False)], "q"

        with patch.object(serve, "DWELL", 0.05), patch.object(serve, "LEAD", 0.02):
            self.turn(server, 3, slide)
        self.assertEqual(len(bound), 3)
        self.assertGreaterEqual(min(b - a for a, b in zip(bound, bound[1:])), 0.04)

    def test_a_held_turn_waits_out_a_pending_trailer_then_a_dwell(self) -> None:
        server = _server()
        server.request, server.turn = SETTLE, TURN._replace(hold=True)
        bound, landed = [], []

        def bind(*args) -> None:
            bound.append(time.monotonic())
            if len(bound) == 2:
                server.stopped = True
                server.handed.set()

        server._bind.side_effect = bind
        server._turning = lambda turn: not server.stopped
        server._slide = Mock(return_value=([("s", "b.jpg", False)], "q"))
        pending = iter((True, True, True))  # asked once, then twice while held

        def trailer(query: str) -> bool:
            if (going := next(pending, False)) is False and not landed:
                landed.append(time.monotonic())
            return going

        with (
            patch.object(serve, "DWELL", 0.05),
            patch.object(serve, "LEAD", 0.02),
            patch.object(serve, "HOLD_POLL", 0.01),
            patch.object(serve, "condition", side_effect=trailer),
            patch.object(serve, "topmost_window_id", return_value=10025),
            patch.object(serve, "infolabel", return_value="q"),
        ):
            server.handed.set()
            server._rotate()
        self.assertEqual(len(bound), 2)
        self.assertGreaterEqual(bound[0] - landed[0], 0.04)

    def test_an_unheld_turn_never_asks_about_a_trailer(self) -> None:
        server = _server()
        server.request, server.turn = SETTLE, TURN
        with (
            patch.object(serve, "DWELL", 0),
            patch.object(serve, "condition", return_value=True) as pending,
        ):
            self.turn(server, 2)
        pending.assert_not_called()
        self.assertEqual(server._bind.call_count, 2)

    def test_a_move_during_the_beats_read_on_top_binds_nothing(self) -> None:
        server = _server()
        _kept(server, 10025, SETTLE._replace(lists=ART))
        server.request, server.turn = server.last[WINDOW], TURN
        server._slide = Mock(return_value=([("s", "b.jpg", False)], "q"))
        turning = server._turning

        def stop_when_over(turn: serve.Turn) -> bool:
            if not (going := turning(turn)):
                server.stopped = True
                server.handed.set()
            return going

        def top() -> int:
            self.props["artwork_cursor_primary"] = "54/4/13/v"  # a move lands
            return 10025

        server._turning = stop_when_over
        server.handed.set()
        with patch.object(serve, "topmost_window_id", side_effect=top):
            server._rotate()
        server._slide.assert_called_once()
        server._bind.assert_not_called()

    def test_turning_ends_with_a_newer_ring_or_a_moved_cursor(self) -> None:
        server = _server()
        _kept(server, 10025, SETTLE._replace(lists=_lists(9010, 9300)))
        server.request = SETTLE._replace(lists=BAR, again=True)  # same arrival
        self.assertTrue(server._turning(TURN))
        self.props["artwork_cursor_primary"] = "54/4/13/v"
        self.assertFalse(server._turning(TURN))
        self.props["artwork_cursor_primary"] = CURSOR
        server.request = SETTLE._replace(lists=ART, value="54/4/13/v")  # it waits
        self.assertFalse(server._turning(TURN))
        _kept(server, 10025, server.request)  # served: the window's arrival now
        self.assertFalse(server._turning(TURN))

    def test_a_dialogs_other_arrival_leaves_its_turn_be(self) -> None:
        self.props["moved_item"] = "m1"
        server = _server()
        rails = RAIL._replace(lists=_lists(9100, 9300, 9020))
        _kept(server, 12003, ITEM, rails)
        turn = TURN._replace(request=rails, window_id=12003)
        server.request = ITEM._replace(lists=ITEM_WORD, again=True)  # its late word
        self.assertTrue(server._turning(turn))
        server.request = ITEM._replace(value="m2")  # a hop: the item's ring waits
        self.assertFalse(server._turning(turn))

    def test_a_turn_ends_when_its_slide_probe_moves_on(self) -> None:
        server = _server()
        server.request, server.turn = SETTLE, TURN

        def read(label: str) -> str:  # the view's params: the service stops after
            server.stopped = True
            server.handed.set()
            return "r"

        with patch.object(serve, "infolabel", side_effect=read):
            made = self.turn(server, 3)
        self.assertEqual(made, ["b.jpg"])  # the rail's slide, never bound
        server._bind.assert_not_called()
        self.assertIsNone(server.turn)

    def test_a_beat_whose_probe_read_a_dialog_answered_binds_nothing(self) -> None:
        server = _server()
        server.request, server.turn = SETTLE, TURN
        tops = iter([10025, 10106])  # on top for the beat, a menu at the probe's read
        with patch.object(
            serve, "topmost_window_id", side_effect=lambda: next(tops, 10025)
        ):
            made = self.turn(server, 2)
        self.assertEqual(made, ["b.jpg", "a.jpg"])  # the turn goes on
        self.assertEqual(server._bind.call_args.args[2], [("s", "a.jpg", False)])

    def test_slide_reads_its_probe_on_top_and_names_9300s_identity(self) -> None:
        source = "ListItem.Art(clearlogo)"
        query = (
            f"background_blur=true&clearlogo_source={source}&icon_darken_label=A & B"
        )
        labels = {"Control.GetLabel(6932)": query, source: "https://x/l.png?a=1&b=2"}
        with (
            patch.object(serve, "infolabel", side_effect=labels.get) as read,
            patch("resources.lib.art.multiart.slide_art") as art,
            patch("resources.lib.library.setter.set_items", side_effect=list),
        ):
            art.return_value = {"background": "b.png", "slide": "b.jpg"}
            items, made_with = serve.Server._slide(TURN, "b.jpg")
        self.assertEqual(made_with, query)
        self.assertEqual(read.call_args_list, list(map(call, labels)))
        params, url = art.call_args.args
        self.assertEqual(url, "b.jpg")
        self.assertEqual(
            params["clearlogo_url"], "https://x/l.png?a=1&b=2"
        )  # by source
        self.assertEqual(params["icon_darken_label"], "A & B")
        self.assertEqual(items[0]["properties"], {"identity": "54/3/12/v"})
        self.assertEqual(items[0]["art"], {"background": "b.png", "slide": "b.jpg"})

    def test_a_slide_that_wont_open_makes_none(self) -> None:
        with (
            patch.object(serve, "infolabel", return_value=PARAMS),
            patch("resources.lib.art.multiart.slide_art", return_value={"slide": "x"}),
        ):
            self.assertIsNone(serve.Server._slide(TURN, "x"))

    def test_slide_check_open_binds_a_slide_with_no_background(self) -> None:
        with (
            patch.object(serve, "infolabel", return_value="slide_check=open"),
            patch("resources.lib.art.multiart.slide_art", return_value={"slide": "x"}),
            patch("resources.lib.art.multiart.slide_opens") as opens,
            patch("resources.lib.library.setter.set_items", side_effect=list),
        ):
            opens.return_value = True
            (item,), _ = serve.Server._slide(TURN, "x")
            self.assertEqual(item["art"], {"slide": "x"})
            opens.return_value = False  # Python can't open it: the slide holds
            self.assertIsNone(serve.Server._slide(TURN, "x"))
        opens.assert_called_with("x")

    def test_slide_under_a_dialog_or_with_no_params_makes_none(self) -> None:
        with patch.object(serve, "infolabel", return_value=PARAMS) as read:
            with patch.object(serve, "topmost_window_id", return_value=10106):
                self.assertIsNone(serve.Server._slide(TURN, "b.jpg"))
            read.assert_not_called()
            for probe in ("", serve.NONE):
                read.return_value = probe
                self.assertIsNone(serve.Server._slide(TURN, "b.jpg"))

    def test_a_slide_whose_reads_a_new_dialog_answered_makes_none(self) -> None:
        tops = iter([10025, 10106])  # on top before the reads, a menu after
        with (
            patch.object(serve, "topmost_window_id", side_effect=lambda: next(tops)),
            patch.object(serve, "infolabel", return_value=PARAMS),
            patch("resources.lib.art.multiart.slide_art") as art,
        ):
            art.return_value = {"background": "b.png", "slide": "b.jpg"}
            self.assertIsNone(serve.Server._slide(TURN, "b.jpg"))


class RestTest(unittest.TestCase):
    """A rested artwork list has the rest of it made, then the window's other lists."""

    QUERY = "info=artwork&target={}&ahead=3&rest=2"

    def setUp(self) -> None:
        from resources.lib.plugin.areas.artwork import Recipe
        from resources.lib.plugin.handlers import PluginHandlers

        self.server, self.made, self.playing, self.size = _server(), [], False, 0
        self.failing = None
        self.labels = {
            "Container(3200).NumItems": "9",
            "Container(3200).CurrentItem": "4",
            "Container(3201).NumItems": "3",
            "Container(3201).CurrentItem": "1",
            "Container(3300).NumItems": "5",
        }
        self.server.recipes = {
            (10025, "3201"): (self.QUERY.format(3201), Recipe({}, {}, []), 0),
            (10000, "3300"): (self.QUERY.format(3300), Recipe({}, {}, []), 0),
            (10025, "3200"): (self.QUERY.format(3200), Recipe({}, {}, []), 0),
        }
        self.server.free.set()
        self.server.noted.wait = lambda timeout=None: False

        def prepare(handler: PluginHandlers, recipe, offsets, fetch) -> bool:
            self.made.append((handler.target, *offsets))
            return None if handler.superseded() else offsets != self.failing

        for target, name, new in (
            (serve, "infolabel", lambda label: self.labels.get(label, "")),
            (serve, "condition", lambda text: self.playing),
            (serve, "get_total_size", lambda path: self.size),
            (PluginHandlers, "_prepare_items", prepare),
        ):
            self.enterContext(patch.object(target, name, new))

    def rest(self) -> list:
        """One rest in window 10025; the items made, as (list, offset)."""
        self.made.clear()
        self.server._rest(10025, 2, lambda: False)
        return self.made

    def test_other_lists_landings_then_near_to_far(self) -> None:
        self.assertEqual(
            self.rest(),
            [(3201, 0), (3200, 1), (3200, -1), (3200, 2), (3200, -2), (3201, 1)],
        )

    def test_what_is_made_is_not_made_again(self) -> None:
        self.rest()
        self.assertEqual(self.rest(), [])
        self.labels["Container(3200).CurrentItem"] = "5"
        self.assertEqual(self.rest(), [(3200, 2)])
        first = "Container(3201).ListItemAbsolute(0).FolderPath"
        self.labels[first] = "videodb://tvshows/titles/2/1/"
        self.assertEqual(self.rest(), [(3201, 0), (3201, 1)])
        last = "Container(3201).ListItemAbsolute(2).FolderPath"  # sorted another way
        self.labels[last] = "videodb://tvshows/titles/2/9/"
        self.assertEqual(self.rest(), [(3201, 0), (3201, 1)])
        self.labels["Container(3201).ListItemAbsolute(0).Label"] = "Another cast"
        self.assertEqual(self.rest(), [(3201, 0), (3201, 1)])
        self.server.refill()  # Clear add-on cache deleted the images
        self.assertEqual(len(self.rest()), 6)

    def test_an_item_whose_fetch_failed_is_tried_at_the_next_rest(self) -> None:
        self.failing = (2,)
        self.assertEqual(len(self.rest()), 6)
        self.assertEqual(self.rest(), [(3200, 2)])

    def test_nothing_is_made_while_playing_or_over_its_room(self) -> None:
        self.playing = True
        self.assertEqual(self.rest(), [])
        self.playing, self.size = False, serve.REST_ROOM
        self.assertEqual(self.rest(), [])

    def test_a_ring_ends_it_and_the_rest_is_made_next_time(self) -> None:
        rings = iter((False, False, True))
        self.server.noted.wait = lambda timeout=None: next(rings, False)
        self.assertEqual(self.rest(), [(3201, 0), (3200, 1)])
        self.assertEqual(self.rest()[0], (3200, -1))

    def test_a_recipe_is_kept_at_a_rest_when_it_makes_other_images(self) -> None:
        from resources.lib.plugin.areas import artwork

        params = {"background_blur": "true", "clearlogo_crop": "true"}
        bare = artwork.Recipe(params, {"background": "fanart", "clearlogo": ""}, [])
        logo = bare._replace(keys={"background": "fanart", "clearlogo": "clearlogo"})
        place = 10025, "3200"
        other = bare._replace(params={})
        # New, the same again, a logo found, an item with none, another view.
        steps = (bare, True), (bare, False), (logo, True), (bare, False), (other, True)
        with patch.object(artwork, "write_recipes") as write:
            for made, changed in steps:
                self.server.unkept = False
                self.server._note_recipe(place, ("q", made, 0))
                self.assertEqual(self.server.unkept, changed)
                if made is bare and not changed:
                    kept = self.server.recipes[place][1].keys
            self.rest()
            self.rest()
        self.assertEqual(kept, logo.keys)
        write.assert_called_once_with(self.server.recipes)


class AheadTest(unittest.TestCase):
    """An artwork row naming ahead has its neighbours' images made while all is quiet."""

    QUERY = "info=artwork&target=3200&ahead=3"

    def setUp(self) -> None:
        self.props = {"artwork_cursor_primary": CURSOR}
        self.top = 10025
        for name, new in (
            ("getCurrentWindowId", lambda: 10025),
            ("topmost_window_id", lambda: self.top),
            ("home_property", lambda key: self.props.get(key, "")),
            (
                "infolabel",
                lambda label: {
                    "Container(3200).CurrentItem": self.at,
                    "Container(3200).NumItems": "50",
                    "Container(3200).ListItemAbsolute(0).FolderPath": self.first,
                }.get(label, ""),
            ),
        ):
            p = patch.object(serve, name, new)
            p.start()
            self.addCleanup(p.stop)
        self.server, self.at, self.first = _server(), "", "videodb://movies/titles/1"

    def look(self, position: int) -> tuple[int, ...]:
        """Note an arrival at a position; the offsets to make."""
        self.at = str(position)
        fields = serve.parse_plugin_argv(["", "", self.QUERY])
        self.server._look_ahead(SETTLE, 10025, self.QUERY, fields)
        return self.server.next.offsets

    def make(
        self,
        during: Callable[[], None] = lambda: None,
        cold: tuple[int, ...] = (),
        waiting: Callable[[], None] = lambda: None,
    ) -> list:
        """
        Run the thread for one arrival; each item's offset, and if it was cut.

        :param during: Run as each item is made.
        :param cold: Offsets whose art Kodi has no copy of.
        :param waiting: Run in each timed wait.
        """
        from resources.lib.plugin.areas.artwork import Recipe
        from resources.lib.plugin.handlers import PluginHandlers

        made, self.waits = [], []

        def prepare(
            handlers: PluginHandlers, recipe: Recipe, offsets: tuple[int, ...]
        ) -> bool | None:
            during()
            made.append((*offsets, cut := handlers.superseded()))
            return None if cut else offsets[0] not in cold

        def wait(timeout: float | None = None) -> bool:
            if timeout:
                self.waits.append(timeout)
                waiting()
                return self.server.noted.is_set()
            self.server.stopped = not self.server.noted.is_set()
            self.server.free.set()  # the serve that cut it is done
            return True

        self.server.noted.wait = wait
        with (
            patch.object(PluginHandlers, "_recipe", return_value=Recipe({}, {}, [])),
            patch.object(PluginHandlers, "_prepare_items", prepare),
        ):
            self.server._prepare()
        return made

    def test_the_way_focus_came_leads(self) -> None:
        self.assertEqual(self.look(4), (1, 2, -1))  # an entry
        self.assertEqual(self.look(3), (-1, -2, 1))
        self.assertEqual(self.look(3), (-1, -2, 1))  # served again: the way is kept
        self.assertEqual(self.look(10), (7, 1, -1))  # a grid's next row
        self.assertEqual(self.look(40), (1, 2, -1))  # a letter jumped to

    def test_a_bind_naming_ahead_is_noted(self) -> None:
        for params, noted in ((self.QUERY, True), (PARAMS, False)):
            server = _server(params)
            server.request = request = SETTLE._replace(lists=ART)
            with (
                patch.object(serve, "infolabel", side_effect=_reads(server)),
                patch.object(serve, "Window"),
            ):
                server._serve(request)
            self.assertEqual(server.noted.is_set(), noted)

    def test_neighbours_start_late_and_leave_gaps(self) -> None:
        self.look(4)
        self.assertEqual(self.make(), [(1, False), (2, False), (-1, False)])
        gaps = [serve.AHEAD_WAIT, serve.AHEAD_GAP, serve.AHEAD_GAP]
        self.assertEqual(self.waits, gaps)

    def test_a_newer_arrival_ends_the_wait(self) -> None:
        self.look(4)
        self.assertEqual(
            self.make(waiting=lambda: len(self.waits) == 1 and self.look(5)),
            [(1, False), (2, False), (-1, False)],
        )
        self.assertEqual(self.waits[:2], [serve.AHEAD_WAIT] * 2)

    def test_an_item_made_or_served_is_not_made_again(self) -> None:
        self.look(4)
        self.make()
        self.look(5)
        self.assertEqual(self.make(), [(2, False)])
        self.look(4)
        self.assertEqual(self.make(), [(-2, False)])
        self.look(4)
        self.assertEqual(self.make(), [])
        self.first = "videodb://movies/titles/9"
        self.look(4)
        self.assertEqual(len(self.make()), 3)

    def test_an_item_whose_art_kodi_lacks_is_tried_again(self) -> None:
        self.look(4)
        self.assertEqual(len(self.make(cold=(2,))), 3)
        self.look(4)
        self.assertEqual(self.make(), [(2, False)])

    def test_a_move_or_a_dialog_ends_it(self) -> None:
        def move() -> None:
            self.props["artwork_cursor_primary"] = "54/5/13/v2"

        def dialog() -> None:
            self.top = 12003

        for during in (dialog, move):
            self.look(4)
            self.assertEqual(self.make(during), [(1, True)])
            self.assertEqual(self.make(), [])
            self.top = 10025

    def test_a_serve_cuts_it_and_it_goes_on(self) -> None:
        self.look(4)
        cuts = iter((self.server.free.clear,))
        made = self.make(lambda: next(cuts, bool)())
        self.assertEqual(made, [(1, True), (1, False), (2, False), (-1, False)])

    def test_a_stop_of_playback_starts_a_rest_over(self) -> None:
        with patch.object(serve, "Timer") as timer:
            self.server.rest()  # no list yet
            for query, timed in ((self.QUERY, 0), (self.QUERY + "&rest=4", 1)):
                self.at = "4"
                fields = serve.parse_plugin_argv(["", "", query])
                self.server._look_ahead(SETTLE, 10025, query, fields)
                self.server.rest()
                self.assertEqual(timer.call_count, timed)
        timer.assert_called_with(serve.REST, self.server.noted.set)

    def test_made_neighbours_are_followed_by_the_rest(self) -> None:
        from resources.lib.plugin.areas import artwork
        from resources.lib.plugin.handlers import PluginHandlers

        self.at = "4"
        query = self.QUERY + "&rest=4"
        fields = serve.parse_plugin_argv(["", "", query])
        self.server._look_ahead(SETTLE, 10025, query, fields)
        self.server.free.set()
        waits, order = iter((True,)), Mock()
        self.server.noted.wait = lambda timeout=None: next(waits, False)
        recipe = artwork.Recipe({}, {}, [])
        self.server.recipes = {}
        with (
            patch.object(PluginHandlers, "_recipe", return_value=recipe),
            patch.object(self.server, "_neighbours", order.neighbours),
            patch.object(self.server, "_rest", order.rest),
        ):
            self.server._prepare()
        self.assertEqual([c[0] for c in order.mock_calls], ["neighbours", "rest"])
        self.assertEqual(order.rest.call_args.args[:2], (10025, 4))
        self.assertIn((10025, "3200"), self.server.recipes)

    def test_a_stop_ends_both_threads(self) -> None:
        # The worker's last pass clears free after the stop has set it.
        self.server.stop()
        self.server._pass()
        self.server._work()
        prepare = Thread(target=self.server._prepare, daemon=True)
        prepare.start()
        prepare.join(2)
        self.assertFalse(prepare.is_alive())

    def test_an_error_ends_one_arrivals(self) -> None:
        self.look(4)
        with patch.object(serve.log, "exception") as logged:
            self.make(Mock(side_effect=ValueError))
        logged.assert_called_once()
        self.look(5)
        self.assertEqual(self.make()[0], (1, False))


class MusicOsdTest(unittest.TestCase):
    """The music OSD's rails: a dialog over the visualisation, which stays a plugin."""

    RAIL = "3220/4/77/09:01:02Next"
    SETTLE = serve.Request(
        _lists(9100, 9300, 9020), "artwork_cursor_primary", RAIL, windows=(10120,)
    )

    def setUp(self) -> None:
        self.props = {"artwork_cursor_primary": self.RAIL}
        self.osd = {"top": 10120, "dialog": 10120, "open": True}
        home = Mock(getProperty=lambda key: self.props.get(key, ""))
        self.patches = [
            patch.object(serve, "getCurrentWindowId", return_value=12006),
            patch.object(serve, "getCurrentWindowDialogId", lambda: self.osd["dialog"]),
            patch.object(serve, "topmost_window_id", lambda: self.osd["top"]),
            patch.object(serve, "condition", lambda _: self.osd["open"]),
            patch.object(serve, "Window", return_value=home),
            patch.object(serve, "home_property", lambda k: self.props.get(k, "")),
            patch.object(serve, "POLL", 0),
        ]
        for p in self.patches:
            self.enterContext(p)

    def close(self, *args) -> list:
        """The OSD closes: its unload clears the cursor; the visualisation is on top."""
        self.osd.update(top=12006, dialog=9999, open=False)
        self.props["artwork_cursor_primary"] = ""
        return []

    def _run(self, server: serve.Server, request: serve.Request) -> None:
        server.request = request
        with patch.object(serve, "infolabel", side_effect=_reads(server)):
            server._serve(request)

    def test_a_rails_settle_binds_in_the_osd_with_its_echo(self) -> None:
        server = _server()
        rail = self.SETTLE._replace(echo="o1")
        self._run(server, rail)
        self.assertEqual(
            [c.args[:2] + c.args[3:6] for c in server._bind.call_args_list],
            [(10120, i, self.RAIL, "3220/4/77/", "o1") for i in (9100, 9300, 9020)],
        )
        self.assertEqual(server.last, {(10120, "artwork_cursor_primary"): rail})

    def test_the_osd_closing_after_a_bind_binds_nothing_more(self) -> None:
        server = _server()
        bind = server._bind.side_effect
        server._bind.side_effect = lambda *a, **k: bind(*a, **k) or self.close()
        self._run(server, self.SETTLE)
        self.assertEqual(
            [c.args[:2] for c in server._bind.call_args_list], [(10120, 9100)]
        )

    def test_the_osd_closing_during_a_handler_binds_nothing(self) -> None:
        server = _server()
        server._handle.side_effect = self.close
        self._run(server, self.SETTLE)
        server._bind.assert_not_called()
        self.assertEqual(server.finished, {})

    def test_a_ring_as_the_osd_closes_is_dropped(self) -> None:
        server = _server()
        self.close()
        self.assertEqual(server._window(self.SETTLE), 0)
        self._run(server, self.SETTLE)
        server._handle.assert_not_called()

    def test_its_slides_turn_in_the_osd_and_end_as_it_closes(self) -> None:
        server = _server()
        _kept(server, 10120, self.SETTLE)
        server.request = self.SETTLE
        turn = serve.Turn(self.SETTLE, 10120, 9300, (9400, 6932), self.RAIL, FAMILY)
        self.assertTrue(server._turning(turn))
        self.close()
        self.assertFalse(server._turning(turn))
        with patch.object(serve, "infolabel", return_value=PARAMS) as read:
            self.assertIsNone(serve.Server._slide(turn, "b.jpg"))
        read.assert_not_called()

    def test_back_from_info_over_a_rail_the_repeat_turns_its_slides(self) -> None:
        server = _server(ARTWORK)
        server._handle.return_value = _bound(FAMILY, self.RAIL)
        rail = self.SETTLE._replace(lists=ART, echo="o1")
        self._run(server, rail)
        server.turn = None  # the info dialog's ring ended the turn
        self._run(server, rail._replace())  # its close rings the OSD's cursor again
        server._handle.assert_called_once()
        self.assertEqual((server.turn.window_id, server.turn.request), (10120, rail))

    def test_a_dialog_serve_reads_the_osd_never_the_window_under_it(self) -> None:
        params = {"info": "artwork", "dialog": "true", "target": "3220"}
        with (
            patch_areas(topmost_window_id=MagicMock(return_value=10120)),
            patch_areas(condition=MagicMock(return_value=False)),
        ):
            self.assertEqual(handlers.PluginHandlers(params).window_id, 10120)
        with (
            patch_areas(topmost_window_id=MagicMock(return_value=12006)),
            patch_areas(condition=MagicMock(return_value=False)),  # closed
        ):
            self.assertEqual(handlers.PluginHandlers(params).window_id, 9999)


if __name__ == "__main__":
    unittest.main()
