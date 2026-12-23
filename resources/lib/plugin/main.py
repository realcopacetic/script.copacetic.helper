# author: realcopacetic

"""
The plugin entry behind plugin.py: parses the URL, runs the handler its info= names
or lists the add-on's own directory, and hands the items to Kodi.
"""

import sys
import time

import xbmcplugin

from resources.lib.art.names import ART_URLS
from resources.lib.plugin.listing import PluginListing
from resources.lib.plugin.registry import LOG_TAG, info_handler
from resources.lib.shared import guimeter
from resources.lib.shared import logger as log
from resources.lib.shared.parser import parse_plugin_argv
from resources.lib.shared.utilities import JSON_RPC, plugin_handle


def hand_back(handle: int, items: list[tuple]) -> None:
    """
    Flush (url, ListItem, isFolder) tuples to Kodi and close the directory.

    :param handle: The plugin call's handle.
    :param items: The tuples; none for an empty directory.
    """
    xbmcplugin.addDirectoryItems(handle, items)
    xbmcplugin.endOfDirectory(
        handle=handle, succeeded=True, updateListing=False, cacheToDisc=bool(items)
    )


class Main:
    """Entry point for plugins.

    Parses argv, dispatches via `info`, and writes directory items with xbmcplugin.
    """

    def __init__(self, t0: float | None = None) -> None:
        self._t0 = t0
        self.params = self._parse_argv()
        self.info = self.params.get("info")
        if self.info:
            self.run_handler()
        else:
            self.run_listing()

    def _parse_argv(self) -> dict[str, str]:
        """
        Parse the plugin argv. Art URLs stay as Kodi passed them: the form its
        texture cache keys them by, and the one their whole reads extend.
        """
        return parse_plugin_argv(sys.argv, raw=ART_URLS)

    def run_handler(self) -> None:
        """
        Dispatch a plugin handler (from ?info=...) and emit its items; one that raises
        is logged and emits none.
        """
        try:
            # Imports the info's area.
            fn = info_handler(self.params, query=sys.argv[2], lean=True)
        except Exception:
            return self._close_failed()
        if not fn:
            log.debug(f"Ignoring unknown info: {self.info}")
            # An empty listing, not Kodi's "Error getting".
            hand_back(plugin_handle(), [])
            return

        started = time.perf_counter()
        imports_ms = (started - self._t0) * 1000 if self._t0 else -1
        log.debug(
            f"{LOG_TAG} initialized ({imports_ms:.0f}ms imports) with params: {self.params}"
        )
        try:
            items = fn() or []
        except Exception:
            return self._close_failed()
        handled = time.perf_counter()
        hand_back(plugin_handle(), items)
        calls = JSON_RPC["calls"]
        log.debug(
            f"{LOG_TAG} {self.info} steps: {imports_ms:.0f}ms imports, "
            f"{(handled - started) * 1000:.0f}ms handler (JSON-RPC "
            f"{JSON_RPC['seconds'] * 1000:.0f}ms over {calls} "
            f"{'call' if calls == 1 else 'calls'}), "
            f"{(time.perf_counter() - handled) * 1000:.0f}ms hand-back, "
            f"{guimeter.take()}"
        )

    def run_listing(self) -> None:
        """Emit the add-on's own directory: the root, or a group's folders."""
        log.debug("PluginListing initialized")
        try:
            items = PluginListing().build(
                self.params.get("group"), self.params.get("content_type")
            )
        except Exception:
            return self._close_failed()
        hand_back(plugin_handle(), items)

    def _close_failed(self) -> None:
        """In an except block: log its error and close an empty directory."""
        what = self.info or "listing"
        log.exception(f"{LOG_TAG} {what} raised with params {self.params}")
        hand_back(plugin_handle(), [])
        # A tester with the add-on's debug logging on still gets Kodi's notice.
        if log.debug_logging():
            raise
