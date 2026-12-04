# author: realcopacetic

"""
Plugin handlers by info= name: the metaclass that tags PluginHandlers' public
methods, and the lookup plugin/main.py and service/serve.py use.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Callable

if TYPE_CHECKING:
    from resources.lib.apis.cache import Asker

LOG_TAG = "plugin"
_INFO_TAG = "__plugin_info__"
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


class PluginInfoRegistry(type):
    """
    Metaclass that auto-tags all public methods as plugin info handlers,
    unless prefixed with '_'.
    """

    def __new__(mcls: type, name: str, bases: tuple[type, ...], namespace) -> type:
        for k, v in namespace.items():
            if callable(v) and not k.startswith("_"):
                setattr(v, _INFO_TAG, k)
        return super().__new__(mcls, name, bases, namespace)


def collect_info_handlers(inst: object) -> dict[str, Callable]:
    """
    Collect bound info handlers from a PluginHandlers instance.

    :param inst: PluginHandlers instance.
    :return: Mapping of info name to bound method.
    """
    return {
        tag: getattr(inst, attr)
        for attr, fn in type(inst).__dict__.items()
        if callable(fn) and (tag := getattr(fn, _INFO_TAG, None))
    }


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
    handlers = PluginHandlers(params, superseded, again, query, cursors, window)
    return collect_info_handlers(handlers).get(info)
