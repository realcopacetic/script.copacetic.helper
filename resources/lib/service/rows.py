# author: realcopacetic

"""
Rows filled by the running service: a plugin call passes its handle and query over a
local socket (plugin/ask.py) and the handler runs here, where everything is imported.
"""

import secrets
import socket
import time
from contextlib import suppress
from threading import Thread

from resources.lib.art.names import ART_URLS
from resources.lib.plugin.ask import (
    FILLED,
    READY,
    REFUSED,
    ROWS_PROPERTY,
    SCRIPT,
    STARTING_PROPERTY,
)
from resources.lib.plugin.main import hand_back
from resources.lib.plugin.registry import AREAS, LOG_TAG, info_handler
from resources.lib.shared import guimeter
from resources.lib.shared import logger as log
from resources.lib.shared.parser import parse_params, parse_plugin_argv
from resources.lib.shared.utilities import PLUGIN_HANDLE, window_property

# The lists of library items. The other areas draw into windows or follow the focus.
ROWS = {info for area in ("credits", "music", "widgets") for info in AREAS[area][2]}
LOCAL = "127.0.0.1"
ASK_SECS = 5


class RowServer:
    """
    Fills plugin rows from the service, each ask on a thread of its own, so a slow or
    stuck one holds up no other. Any ask it can't take, the call answers itself.
    """

    def __init__(self) -> None:
        self.stopped, self.key = False, secrets.token_hex(8)
        self.door = socket.create_server((LOCAL, 0))
        self.port = self.door.getsockname()[1]
        Thread(target=self._listen, daemon=True).start()
        window_property(ROWS_PROPERTY, value=f"{self.port}:{self.key}")
        window_property(STARTING_PROPERTY)

    def stop(self) -> None:
        """
        Take no more asks. The monitor clears Home's property, or on Kodi's abort the
        next start does: until then a call finds nobody there.
        """
        self.stopped = True
        # Wakes the accept.
        with suppress(OSError):
            socket.create_connection((LOCAL, self.port), timeout=1).close()

    def _listen(self) -> None:
        """Take each ask as it comes, until stop."""
        with self.door:
            while True:
                try:
                    ask, _ = self.door.accept()
                except OSError:
                    # Such as a device that closes an app's sockets while it sleeps.
                    log.exception(f"{self.__class__.__name__} → No more rows filled")
                    return
                if self.stopped:
                    ask.close()
                    return
                Thread(target=self._take, args=(ask,), daemon=True).start()

    def _take(self, ask: socket.socket) -> None:
        """
        One ask: fill its row and say so; refused, or on an error, the call runs the
        handler itself and shows what goes wrong.

        :param ask: The call's connection.
        """
        with ask, suppress(OSError):
            ask.settimeout(ASK_SECS)
            ask.sendall(READY)
            with ask.makefile("rb") as lines:
                text = lines.read().decode()
            # A call that gave up waiting for READY sends nothing.
            if not text:
                return
            key, handle, query = text.split("\n", 2)
            done = key == self.key and self._fill(int(handle), query)
            ask.sendall(FILLED if done else REFUSED)

    @staticmethod
    def _seed(argv: str) -> bool:
        """Run a start's roll_seed call here, sparing it a Python of its own."""
        from resources.lib.script.actions import roll_seed

        params = parse_params(argv.split("\x1f"), mode="script")
        params.pop("action", None)
        roll_seed(**params)
        return True

    @staticmethod
    def _fill(handle: int, query: str) -> bool:
        """
        Run a plugin call's handler and give Kodi its items.

        :param handle: The call's plugin handle.
        :param query: Its query, as Kodi passed it.
        :return: False for an info not in ROWS, or a handler that failed.
        """
        if query.startswith(SCRIPT):
            return RowServer._seed(query.removeprefix(SCRIPT))
        params = parse_plugin_argv(["", "", query], raw=ART_URLS)
        info = (params.get("info") or "").strip().lower()
        if info not in ROWS:
            return False
        started = time.perf_counter()
        PLUGIN_HANDLE.set(handle)
        try:
            items = info_handler(params, query=query)() or []
        except Exception:
            log.exception(f"RowServer → {info} failed, left to its plugin call")
            return False
        hand_back(handle, items)
        log.debug(
            f"{LOG_TAG} {info} filled by the service in "
            f"{(time.perf_counter() - started) * 1000:.0f}ms, {guimeter.take()}"
        )
        return True
