# author: realcopacetic

"""
Plugin handlers by info= name: PluginHandlers' public methods, looked up for
plugin/main.py, service/rows.py and service/serve.py, the area each info lives in (a
plugin call imports only that area), and the ongoing mark.
"""

from __future__ import annotations

from importlib import import_module
from types import FunctionType
from typing import TYPE_CHECKING, Callable

if TYPE_CHECKING:
    from resources.lib.apis.cache import Asker

LOG_TAG = "plugin"
_ONGOING_TAG = "__plugin_ongoing__"

# Each plugin/areas/ module: its class, the areas its methods call into, its handlers.
# A plugin call imports only its info's; tests/listing_offline.py checks the table.
AREAS = {
    "artwork": (
        "ArtworkHandlers",
        ("metadata",),
        ("artwork", "favourite", "multiart_family", "multiart_tiles"),
    ),
    "credits": (
        "CreditHandlers",
        (),
        (
            "actor_credits",
            "artist_credits",
            "cast",
            "creator_credits",
            "director_credits",
            "genre_credits",
            "similar_titles",
            "story_titles",
            "studio_credits",
            "writer_credits",
        ),
    ),
    "labels": (
        "LabelHandlers",
        (),
        (
            "clean_name",
            "clean_names",
            "epg_time_left",
            "folder_trail",
            "reposition",
            "text",
            "typewriter",
        ),
    ),
    "metadata": (
        "MetadataHandlers",
        (),
        ("art_artist", "art_details", "art_rail", "art_search", "metadata"),
    ),
    "music": (
        "MusicHandlers",
        ("widgets",),
        (
            "discography",
            "genre_music",
            "lyrics",
            "lyrics_plain",
            "popularity_label",
            "queue",
            "search_songs",
            "similar_music",
            "soundtracks",
            "top_songs",
        ),
    ),
    "progress": ("ProgressHandlers", (), ("progressbar",)),
    "widgets": (
        "WidgetHandlers",
        (),
        (
            "broadcasts",
            "daily_mix",
            "daily_mixes",
            "in_progress",
            "next_up",
            "random_albums",
            "random_genre",
            "random_movies",
            "random_tvshows",
            "rediscover",
            "search_best",
            "seasons",
            "shuffled",
            "speed_dial",
            "tonight",
            "watch_mix",
            "watch_mixes",
        ),
    ),
}
ROUTES = {info: area for area, (*_, infos) in AREAS.items() for info in infos}


def area_handlers(area: str) -> type:
    """
    PluginHandlers cut to one area and the areas it calls into, over BaseHandlers.

    :param area: An AREAS key.
    :return: The class, importing only those areas.
    """
    names = (area, *AREAS[area][1])
    mixins = [
        getattr(import_module(f"resources.lib.plugin.areas.{name}"), AREAS[name][0])
        for name in names
    ]
    base = import_module("resources.lib.plugin.areas.base").BaseHandlers
    return type("PluginHandlers", (*mixins, base), {})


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
    lean: bool = False,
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
    :param lean: A plugin call: import only the info's area (area_handlers).
    :return: Bound handler, or None for an unknown info.
    """
    info = (params.get("info") or "").strip().lower()
    if lean:
        if info not in ROUTES:
            return None
        cls = area_handlers(ROUTES[info])
    else:
        # Imported here, as handlers imports this module.
        from resources.lib.plugin.handlers import PluginHandlers as cls
    if info.startswith("_") or not isinstance(getattr(cls, info, None), FunctionType):
        return None
    handlers = cls(params, superseded, again, query, cursors, window)
    return getattr(handlers, info)
