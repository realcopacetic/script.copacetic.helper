# author: realcopacetic

"""
Plugin handlers by info= name: PluginHandlers' public methods, looked up for
plugin/main.py and service/serve.py, and the ongoing mark.
"""

from __future__ import annotations

from inspect import isfunction
from typing import TYPE_CHECKING, Callable

if TYPE_CHECKING:
    from resources.lib.apis.cache import Asker

LOG_TAG = "plugin"
_ONGOING_TAG = "__plugin_ongoing__"


def ongoing(fn: Callable) -> Callable:
    """
    Mark a handler that answers at once and runs on past its answer (the typewriter's
    line), so a served list's serve never waits for it.
    """
    setattr(fn, _ONGOING_TAG, True)
    return fn


def runs_on(info: str) -> bool:
    """
    Whether the handler an info names is ongoing.

    :param info: The handler's name, as a probe's info names it.
    :return: True for an ongoing handler.
    """
    # Imported here, as handlers imports this module.
    from resources.lib.plugin.handlers import PluginHandlers

    handler = getattr(PluginHandlers, info.strip().lower(), None)
    return getattr(handler, _ONGOING_TAG, False)


def info_handler(
    params: dict[str, str],
    superseded: Callable[[], bool] | None = None,
    again: Asker | None = None,
    query: str = "",
    cursors: dict[str, str] | None = None,
    window: int = 0,
) -> Callable | None:
    """
    The handler a request's `info` names, bound to a new PluginHandlers: the one
    dispatch for plugin calls and served lists (a new instance per serve).

    :param params: Parsed request params.
    :param superseded: A served list's test for a newer arrival; None for a plugin.
    :param again: A served list's re-serve, for an answer that lands later.
    :param query: The raw query params were parsed from, for a handler that rereads it.
    :param cursors: A served arrival's mark, its value by name; None for a plugin.
    :param window: The dialog a served ring named (window=), its dialog serve's; 0: none.
    :return: Bound handler, or None for an unknown info.
    """
    # Imported here, as handlers imports this module.
    from resources.lib.plugin.handlers import PluginHandlers

    info = (params.get("info") or "").strip().lower()
    if info.startswith("_") or not isfunction(getattr(PluginHandlers, info, None)):
        return None
    handlers = PluginHandlers(params, superseded, again, query, cursors, window)
    return getattr(handlers, info)
