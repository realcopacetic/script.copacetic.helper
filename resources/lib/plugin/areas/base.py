# author: realcopacetic

"""
The handlers' shared core: request params, the focus guard and the info
dialog reads every area leans on. Mixed into PluginHandlers (plugin/handlers.py).
"""

from __future__ import annotations

import re
from functools import cached_property
from typing import TYPE_CHECKING, Any, Callable

from xbmc import Monitor
from xbmcgui import getCurrentWindowDialogId, getCurrentWindowId

from resources.lib.library.library import folder_rules
from resources.lib.plugin.registry import LOG_TAG
from resources.lib.shared import logger as log
from resources.lib.shared.utilities import (
    BUSY_DIALOG,
    INFO_DIALOGS,
    NO_DIALOG,
    condition,
    focused_control_id,
    infolabel,
    parse_bool,
    to_int,
    topmost_window_id,
)

if TYPE_CHECKING:
    from resources.lib.apis.cache import Asker


# Read by labels, not the URL: a path or title holding "&key=" or "|" would cut it.
PLAYING_SONG = (
    "MusicPlayer.DBID",
    "MusicPlayer.PlaylistPosition",
    "MusicPlayer.Duration",
)
_VIDEO_METHODS = {
    "movie": "Movie",
    "tvshow": "TVShow",
    "season": "Season",
    "episode": "Episode",
    "musicvideo": "MusicVideo",
    "set": "MovieSet",
}
_MUSIC_NAMES = {"album": "album", "artist": "artist", "song": "title"}
# Search's longest rail, the count a search lists when no limit= is given.
SEARCH_LIMIT = 30
_JSON_ESCAPE = re.compile(r"\\(?:u([0-9a-fA-F]{4})|(.))")
_INFO_OPEN = " | ".join(f"Window.IsVisible({wid})" for wid in INFO_DIALOGS)
# Also the music OSD (10120), PVR guide info (10600) and recording info (10601).
_SERVE_DIALOGS = (*INFO_DIALOGS, 10120, 10600, 10601)
# The slideshow is a modal dialog; a run guarded by SLIDESHOW_PICTURE goes on under it.
_SLIDESHOW = 12007
# The slide index never holds "|" or "&", so a plugin URL carries it intact.
SLIDESHOW_PICTURE = ("Slideshow.SlideIndex",)
_TRAILER_PENDING = "String.IsEqual(Window(home).Property(trailer_state),pending)"


def _info_open() -> bool:
    """
    Whether an info dialog is open, from its registration to the end of its close:
    Python's container reads can answer for its rails, which share the windows' ids.
    """
    # A condition waits for Kodi's next frame, so none is asked with no modal up.
    return getCurrentWindowDialogId() != NO_DIALOG and condition(_INFO_OPEN)


class _FocusGuard:
    """
    Lazy focus/identity guard for plugin operations.
    Evaluates container focus and item identity on demand.
    """

    __slots__ = (
        "caller_name",
        "expected_identity",
        "identity_getter",
        "focus_ids",
        "window_id",
        "dialog",
        "player",
        "through_info",
        "picture",
        "superseded",
        "lost_to",
    )

    def __init__(
        self,
        caller_name: str,
        expected_identity: str | None,
        identity_getter: Callable[[], str],
        window_id: int,
        dialog: bool,
        focus_ids: tuple[str, ...] = (),
        player: bool = False,
        through_info: bool = False,
        picture: bool = False,
        superseded: Callable[[], bool] | None = None,
    ):
        """
        Create a guard that checks container focus and item identity.

        :param caller_name: Name of the calling handler, used for logging.
        :param expected_identity: Focused item's snapshot identity; None to skip.
        :param identity_getter: Callable returning current item identity.
        :param window_id: Window whose focus is read, which holds the serve's controls.
        :param dialog: Whether window_id is a dialog, so its closing aborts the run.
        :param focus_ids: Control ids of which one must hold focus; empty to skip.
        :param player: Whether the item is the playing song, which no focus follows.
        :param through_info: Whether the run passes under an info dialog too.
        :param picture: Whether the identity is the slideshow's picture.
        :param superseded: A served list's test for a newer arrival, checked first.
        """
        self.caller_name = caller_name
        self.expected_identity = expected_identity
        self.identity_getter = identity_getter
        self.window_id = window_id
        self.dialog = dialog
        self.focus_ids = focus_ids
        self.player = player
        self.through_info = through_info
        self.picture = picture
        self.superseded = superseded
        self.lost_to = ""

    def alive(self) -> bool:
        """
        Validate current focus and item identity.

        :return: True if guard conditions still hold, otherwise False.
        """
        if self.superseded and self.superseded():
            log.debug(f"{LOG_TAG} → {self.caller_name}: ABORTED → superseded")
            return False

        # The visualisation takes no focus: window and song decide; a stop clears it.
        if self.player:
            if getCurrentWindowId() != self.window_id or (
                self.expected_identity
                and self.identity_getter() != self.expected_identity
            ):
                log.debug(f"{LOG_TAG} → {self.caller_name}: ABORTED → song or window")
                return False
            return True

        # A closed info dialog still reports the rail it closed on as focused.
        if (
            self.dialog
            and topmost_window_id() != self.window_id
            and not condition(f"Window.IsActive({self.window_id})")
        ):
            log.debug(
                f"{LOG_TAG} → {self.caller_name}: ABORTED → "
                f"dialog {self.window_id} closed"
            )
            return False

        # A modal on top answers the reads below; info dialogs share the rail ids.
        modal = getCurrentWindowDialogId()
        if modal != NO_DIALOG and self.window_id == getCurrentWindowId():
            if self.picture and modal == _SLIDESHOW:
                return self._same_item()
            if self.through_info or not _info_open():
                return True
            log.debug(f"{LOG_TAG} → {self.caller_name}: ABORTED → under an info dialog")
            return False

        if not (focus_id := focused_control_id(self.window_id)):
            return True
        current = str(focus_id)

        if (
            self.focus_ids
            and current not in self.focus_ids
            and not any(condition(f"Control.HasFocus({fid})") for fid in self.focus_ids)
        ):
            log.debug(
                f"{LOG_TAG} → {self.caller_name}: ABORTED → focus left "
                f"({', '.join(self.focus_ids)}) to {current}"
            )
            return False

        return self._same_item()

    def _same_item(self) -> bool:
        """
        Identity check: the live identity, when it reads, is still the snapshot.

        :return: False once the item has moved on (lost_to is then set).
        """
        if not self.expected_identity:
            return True

        current_identity = self.identity_getter()
        if current_identity and current_identity != self.expected_identity:
            self.lost_to = current_identity
            log.debug(
                f"{LOG_TAG} → {self.caller_name}: ABORTED → "
                f"'{self.expected_identity}' lost focus to '{current_identity}'"
            )
            return False

        return True


class BaseHandlers:
    """
    Request state and the focus guard, shared by every area's handlers.
    """

    sort_lastplayed = {"order": "descending", "method": "lastplayed"}
    filter_unwatched = {"field": "playcount", "operator": "lessthan", "value": "1"}
    filter_no_specials = {"field": "season", "operator": "greaterthan", "value": "0"}
    filter_inprogress = {"field": "inprogress", "operator": "true", "value": ""}

    def __init__(
        self,
        params: dict[str, str],
        superseded: Callable[[], bool] | None = None,
        again: Asker | None = None,
        query: str = "",
        cursors: dict[str, str] | None = None,
        window: int = 0,
    ) -> None:
        self.params = params
        self.superseded = superseded
        self.again = again
        self.query = query
        self.cursors = cursors or {}
        self.window = window

        self.label = params.get("label", "")
        self.dbtype = params.get("type", "").lower()
        self.dbid = params.get("id", "")
        self.target = to_int(params.get("target"), None)
        self.expected_identity = params.get("focus_guard")
        self.focus_ids = tuple(filter(None, params.get("focus_ids", "").split(",")))
        self.identity_labels = tuple(
            filter(None, params.get("identity_labels", "").split(","))
        )
        self.target_container = (
            f"Container({self.target})" if self.target is not None else "Container"
        )
        # A bare ListItem reads the window's own item; Container's the focused list.
        self.item = params.get("target") == "item"
        self.player = params.get("target") == "player"
        self.target_item = (
            "ListItem"
            if self.item
            else "Player" if self.player else f"{self.target_container}.ListItem"
        )
        self.dialog = self.item or parse_bool(params.get("dialog"))
        self.identity_id = to_int(params.get("identity_container"), self.target)
        self.identity_container = (
            f"Container({self.identity_id})"
            if self.identity_id is not None
            else "Container"
        )
        self.identity_item = (
            "ListItem" if self.item else f"{self.identity_container}.ListItem"
        )
        self.limit = to_int(params.get("limit"), None)

        self.exclude_key = params.get("exclude_key", "title")
        self.exclude_value = params.get("exclude_value", "")
        self.filter_exclude = {
            "field": self.exclude_key,
            "operator": "isnot",
            "value": self.exclude_value,
        }

    @cached_property
    def filter_folders(self) -> list[dict[str, Any]]:
        """
        folders= (path fragments split on ";") as one path rule: items under any, or
        with folders_mode=hide, under none. Empty without folders, so nothing changes.
        """
        return folder_rules(
            self.params.get("folders", ""), self.params.get("folders_mode", "")
        )

    @cached_property
    def search_query(self) -> str:
        """
        query= as typed: the JSON escapes set_search_query writes ("Rh\\u00f4ne") undone.
        """
        query = _JSON_ESCAPE.sub(
            lambda m: chr(int(m[1], 16)) if m[1] else m[2], self.params.get("query", "")
        )
        return query.encode("utf-16", "surrogatepass").decode("utf-16", "surrogatepass")

    @cached_property
    def randomise(self) -> str:
        """
        The order seed: randomise= (empty for a fresh order), else Copacetic's live
        one, so a path saved without it follows the rails' seed.
        """
        seed = self.params.get("randomise")
        return infolabel("Window(home).Property(random_seed)") if seed is None else seed

    def _guard(self, through_info: bool = False) -> _FocusGuard:
        """
        Focus/identity guard for the running handler, logged under its info name.

        :param through_info: Whether the run passes under an info dialog too.
        """
        labels = PLAYING_SONG if self.player else self.identity_labels
        if labels:
            # A "|" ends a plugin URL's options, so the live identity is cut there too.
            getter = lambda: ",".join(infolabel(p) for p in labels).partition("|")[0]
        else:
            getter = lambda: infolabel(f"{self.identity_container}.CurrentItem")
        # With no guard in the URL (an earlier "|" cuts it), use the live identity.
        key = "song" if self.player else "focus_guard"
        if (expected := self.params.get(key)) is None and labels:
            expected = getter()
        return _FocusGuard(
            self.params.get("info", ""),
            expected,
            getter,
            self.window_id,
            self.dialog,
            self.focus_ids,
            self.player,
            through_info,
            labels == SLIDESHOW_PICTURE,
            self.superseded,
        )

    @cached_property
    def window_id(self) -> int:
        """
        Window whose controls this serve draws into, read once: its info dialog
        (_info_window) for a dialog serve (dialog=true, target=item); else the active
        window.
        """
        return self._info_window if self.dialog else getCurrentWindowId()

    @cached_property
    def _info_window(self) -> int:
        """
        The dialog a dialog serve belongs to, read once: served, the one its ring named;
        else the topmost of _SERVE_DIALOGS, else the one a menu, Select or busy dialog
        covers, else 9999 (it has closed).
        """
        if self.window:
            return self.window
        if (top := topmost_window_id()) in _SERVE_DIALOGS:
            return top
        active = (wid for wid in _SERVE_DIALOGS if condition(f"Window.IsActive({wid})"))
        # Never another window: a late serve would read its same-id controls.
        return next(active, NO_DIALOG)

    def _info_on_top(self) -> bool:
        """
        Wait up to a second, and up to five more behind the busy dialog, for the
        serve's info dialog to be topmost: under a menu, ListItem reads miss it.

        :return: False if it never was, it closed, Kodi exits, or busy with no guard.
        """
        monitor, left, busy_left, swap = Monitor(), 10, 50, False
        while (top := topmost_window_id()) != self._info_window:
            # Information swaps the item behind the busy dialog; a trailer doesn't.
            if top == BUSY_DIALOG:
                busy_left -= 1
                swap |= not condition(_TRAILER_PENDING)
            else:
                left -= 1
            if (
                min(left, busy_left) < 0
                or not condition(f"Window.IsVisible({self._info_window})")
                or monitor.waitForAbort(0.1)
            ):
                return False
        # The item may have swapped behind the busy dialog, unseen by a "|"-cut guard.
        return (
            not swap or self.expected_identity is not None or not self.identity_labels
        )

    def _item_key(self, item: str | None = None) -> str:
        """
        An item's library identity, dbtype:dbid.

        :param item: Infolabel prefix of the item; the art source's if None.
        :return: The identity, "dbtype:dbid".
        """
        item = item or self.target_item
        return f"{infolabel(f'{item}.DBType')}:{infolabel(f'{item}.DBID')}"

    def _visit_superseded(self) -> bool:
        """
        A URL whose visit stamp is no longer live is a replay or a superseded serve:
        the live visit's URL fires on its own, so this run must do nothing.

        :return: True when the URL carries a visit, even an empty one, not the live one.
        """
        if self.superseded:
            return self.superseded()
        visit = self.params.get("visit")
        stamp = "Window(home).Property(artwork_visit)"
        return visit is not None and visit != infolabel(stamp)

    def _get_tmdb_item(
        self,
        *,
        append_artwork: bool,
        cache_only: bool = False,
        target: str | None = None,
        aside: Asker | None = None,
        show: bool = False,
        follow: Asker | None = None,
        masked: bool = False,
    ) -> tuple[dict[str, Any] | None, bool]:
        """Resolve TMDb canonical item for the current listitem.

        :param append_artwork: Whether to include TMDb artwork fields.
        :param cache_only: Read the TMDb cache only; never fetch.
        :param target: Infolabel prefix of the item; the serve's target item if None.
        :param aside: Read the cache, fetching on a thread that calls this on news.
        :param show: A season's or episode's show entry, in place of its own.
        :param follow: Missing or stale: told when another serve's fetch of it ends.
        :param masked: aside masks its wait (tmdb_pending): settled by no news.
        :return: The canonical item or None, and whether it was asked aside or followed.
        """
        from resources.lib.apis.tmdb.client import tmdb_token
        from resources.lib.apis.tmdb.context import resolve_tmdb_context
        from resources.lib.apis.tmdb.transform import tmdb_lookup

        if not tmdb_token():
            return None, False

        ctx = resolve_tmdb_context(self.params, target=target or self.target_item)
        tmdb_id = to_int(ctx.get("tmdb_id"), 0)
        kind = "tvshow" if show else ctx.get("kind") or self.dbtype
        item, asked = tmdb_lookup(
            kind=kind,
            tmdb_id=tmdb_id,
            season_number=None if show else ctx.get("season_number"),
            language=self.params.get("language"),
            append_artwork=append_artwork,
            cache_only=cache_only,
            aside=aside,
            follow=follow,
            masked=masked,
        )
        if not item:
            log.debug(
                f"{self.__class__.__name__} → tmdb: no data for "
                f"type={kind!r}, tmdb_id={tmdb_id}"
            )
        return item or None, asked

    def _require(self, *names: str) -> bool:
        """
        Warn and return False when any named URL param is absent.

        :param names: Required param names.
        :return: True when all present.
        """
        if missing := [n for n in names if not self.params.get(n)]:
            log.warning(f"{self.params.get('info')} → {', '.join(missing)} required")
            return False
        return True
