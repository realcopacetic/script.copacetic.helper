# author: realcopacetic

"""
Artwork serves: an item's art, cover sizes and held art, multiart tiles and
families, and a favourite's library item. Mixed into PluginHandlers.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Callable, Iterable, NamedTuple

from resources.lib.library.json_map import JSON_PROPERTIES, json_to_canonical
from resources.lib.library.library import DirectoryItem, enrich_with_tvshow
from resources.lib.library.music import details_item
from resources.lib.library.setter import apply_videoinfotag, set_items
from resources.lib.shared.placement import fit_height, reposition_control
from resources.lib.shared import logger as log
from resources.lib.shared.speed_dial import MUSIC_TYPES
from resources.lib.shared.text import markdown_label
from resources.lib.shared.utilities import (
    ADDONDATA,
    clear_label,
    condition,
    focused_control_id,
    get_infolabels,
    infolabel,
    library_details,
    parse_bool,
    plugin_path,
    replace_file,
    to_int,
    topmost_window_id,
    url_decode_path,
    window_property,
)
from resources.lib.plugin.areas.base import _info_open


class _ArtSnapshot(NamedTuple):
    """
    An artwork serve's item as read before its images: what it stamps and seeds by.
    """

    position: int | None
    played: str
    dbid: str
    cursor_key: str
    served_cursor: str | None
    cursor_snapshot: str
    visit: str
    scope: str

    @property
    def cursor(self) -> str:
        """The home property holding the skin's artwork cursor."""
        return f"artwork_cursor_{self.cursor_key}"

    def cursor_held(self) -> bool:
        """Whether the skin's cursor still reads as it did at the snapshot."""
        return (
            infolabel(f"Window(home).Property({self.cursor})") == self.cursor_snapshot
        )


class ArtworkIdentity(NamedTuple):
    """
    Scoped item identity for the artwork currency handshake.
    Wire format is scope/pos/dbid/visit; the scope segment is omitted
    entirely when empty, all other fields serialise even when empty.
    """

    scope: str = ""
    pos: int | None = None
    dbid: str = ""
    visit: str = ""

    @classmethod
    def parse(cls, value: str) -> ArtworkIdentity:
        """
        Parse a wire-format identity; a value without "/" yields an empty identity.
        The leading segment is the scope.

        :param value: Serialised identity string.
        :return: Parsed identity (fields empty where absent).
        """
        if "/" not in value:
            return cls()
        scope, _, rest = value.partition("/")
        pos, _, rest = rest.partition("/")
        dbid, _, visit = rest.partition("/")
        return cls(scope=scope, pos=to_int(pos, None), dbid=dbid, visit=visit)

    def place(self) -> str:
        """The scope/pos wire form, the scope left out when empty: a neighbour's."""
        pos = "" if self.pos is None else str(self.pos)
        return f"{self.scope}/{pos}" if self.scope else pos

    def neighbour(self, offset: int, total: int) -> ArtworkIdentity:
        """
        Identity at pos+offset; wraps 1-based positions when total > 1.
        dbid and visit do not travel to neighbours.

        :param offset: Position delta (e.g. -1 / +1).
        :param total: Container item count; <= 1 disables wrapping.
        :return: Neighbouring identity with same scope.
        """
        if self.pos is None:
            return ArtworkIdentity(scope=self.scope)
        pos = self.pos + offset
        if total > 1:
            pos = (pos - 1) % total + 1
        return ArtworkIdentity(scope=self.scope, pos=pos)

    def __str__(self) -> str:
        return f"{self.place()}/{self.dbid}/{self.visit}"


# The art keys an item's own images are matched to, to read a neighbour's by the same.
NEIGHBOUR_KEYS = (
    "poster",
    "fanart",
    "clearlogo",
    "landscape",
    "thumb",
    "tvshow.fanart",
    "tvshow.poster",
    "tvshow.clearlogo",
    "season.poster",
    "artist.fanart",
    "albumartist.fanart",
)


# The lists' recipes kept between sessions, and how many.
RECIPES = Path(ADDONDATA, "art_recipes.json")
RECIPES_KEPT = 64
# The labels a band label is reworded by for another item (neighbour_label).
LABEL_FIELDS = ("Label", "Year")


class Recipe(NamedTuple):
    """How an artwork list's served item was made: its params, art keys and labels."""

    params: dict[str, str]
    keys: dict[str, str]
    own: list[str]

    def shape(self) -> int:
        """A hash of what it makes of any item: its options less the item's own."""
        from resources.lib.art.names import ART_TYPES
        from resources.lib.art.opts import art_jobs

        blank = {f"{art}_url": "-" for art in ART_TYPES} | {"icon_darken_label": ""}
        return hash(repr(art_jobs(self.params | blank)))


def read_recipes() -> dict[tuple[int, str | None], tuple[str, Recipe, int]]:
    """
    The recipes kept from earlier sessions (write_recipes), so a list not yet visited
    in this one is made as it was last.

    :return: By window and target: the list's query, recipe and named window.
    """
    try:
        kept = json.loads(RECIPES.read_text(encoding="utf-8"))
        return {
            (window_id, target): (query, Recipe(*recipe), window)
            for window_id, target, query, recipe, window in kept
        }
    except (OSError, ValueError, TypeError):
        return {}


def write_recipes(recipes: dict[tuple[int, str | None], tuple]) -> None:
    """
    Keep the newest recipes for the next session.

    :param recipes: The recipes as read_recipes returns them, the newest last.
    """
    kept = [[*place, *value] for place, value in [*recipes.items()][-RECIPES_KEPT:]]
    replace_file(RECIPES, json.dumps(kept).encode())


def neighbour_label(label: str, own: Iterable[str], theirs: Iterable[str]) -> str:
    """
    A band label as the neighbour's would read: the item's values in it (its title, its
    year) swapped for the neighbour's.

    :param label: The item's band label.
    :param own: The item's values, in order.
    :param theirs: The neighbour's, in that order.
    :return: The label; empty when other words are left or only one has a value, as
        the skin words that one its own way.
    """
    if [*map(bool, own)] != [*map(bool, theirs)]:
        return ""
    for slot, value in enumerate(own):
        if value:
            label = label.replace(value, f"{{{slot}}}", 1)
    if any(c.isalnum() for c in re.sub(r"{\d}", "", label)):
        return ""
    for slot, value in enumerate(theirs):
        label = label.replace(f"{{{slot}}}", value)
    return label


class ArtworkHandlers:
    """
    info=artwork, multiart_tiles, multiart_family and favourite.
    """

    @property
    def _prop_suffix(self) -> str:
        """
        The artwork serve's window property suffix: _<prop_key>, or none without one.
        """
        return f"_{key}" if (key := self.params.get("prop_key")) else ""

    def _bridge_props(self) -> list[tuple[str, str]]:
        """
        The artwork serve's art fields and the window properties they are written to.
        """
        suffix = self._prop_suffix
        return [
            ("background", f"background_blur{suffix}"),
            ("background_darken", f"background_darken{suffix}"),
            ("icon_darken", f"icon_darken{suffix}"),
        ]

    def _cover_size(
        self, art: dict[str, str], played: str, alive: Callable[[], bool]
    ) -> None:
        """
        Publish the playing song's cover size from a player icon_shape serve:
        cover_small (under 500 on its short side, or none), then its song, cover_file,
        each _prop_suffix ended. Nothing once the song has moved on (a late serve).

        :param art: The serve's art; empty for a song with no art.
        :param played: Player.Filenameandpath when the serve started.
        :param alive: The serve's guard.
        """
        if not (self.player and parse_bool(self.params.get("icon_shape"))):
            return
        if not alive() or infolabel("Player.Filenameandpath") != played:
            return
        suffix = self._prop_suffix
        size = min(to_int(art.get("icon_width"), 0), to_int(art.get("icon_height"), 0))
        window_property(f"cover_small{suffix}", size < 500)
        window_property(f"cover_file{suffix}", played)
        if shader := self.params.get("shader"):
            self._tint_shader(shader, art, size < 500)

    def _tint_shader(self, shader: str, art: dict[str, str], small: bool) -> None:
        """
        Give the skin's shader the song's colour, cover size and darken (its ACCENT,
        COVER_SMALL and DARKEN) and the art shader_picture names, and have a visualiser
        on screen reload it if they changed.

        :param shader: The skin's shader file.
        :param art: The serve's art; one with no strong colour keeps the shader's own.
        :param small: Whether the skin draws the small cover.
        """
        from resources.lib.art.color import from_hex
        from resources.lib.shared.shader import write_shader

        defines = {"COVER_SMALL": f"{small:.1f}"}
        if color := art.get("icon_palette_strong"):
            levels = ", ".join(f"{c / 255:.3f}" for c in from_hex(color))
            defines["ACCENT"] = f"vec3({levels})"
        if parse_bool(self.params.get("background_darken")):
            darken = to_int(art.get("background_darken"), 0)
            defines["DARKEN"] = f"{darken / 100:.2f}"
        picture = art.get(self.params.get("shader_picture", ""), "")
        # A shader that can't be read or kept costs the colour, not the art.
        try:
            changed = write_shader(shader, defines, picture)
        except OSError:
            return log.exception(f"{self.__class__.__name__} → artwork: shader")
        # To the window itself: a dialog over it would swallow the action.
        if changed and condition("Window.IsVisible(visualisation)"):
            log.execute("Action(nextpreset,visualisation)")

    @property
    def _scope_prop(self) -> str:
        """
        The window property naming the scope the bridge properties were written for.
        """
        return f"artwork_scope{self._prop_suffix}"

    def _artwork_held(self, lost_to: str = "") -> list[DirectoryItem] | None:
        """
        An aborted plugin serve re-serves what its list (prop_key, an id) shows, under
        an identity no cursor matches; with no id, an empty list, or a dialog over the
        serve's window (window_id), the last blur and darkens this list wrote.

        :param lost_to: The identity the guard read when the item moved on, if it did.
        :return: The held item for Kodi; None served, as a stopped stage binds nothing.
        """
        if self.superseded:
            return None
        key = self.params.get("prop_key", "")
        shown = f"Container({key}).ListItem"
        props = self._bridge_props()
        on_top = topmost_window_id() == self.window_id
        # Kodi reads a non-numeric id as 0, the focused container of the window on top.
        if key.isdigit() and on_top and infolabel(f"{shown}.Art(background)"):
            # Holds scope/pos/dbid/visit, or held/scope/key after an earlier hold.
            current = infolabel(f"{shown}.Property(current)")
            scope = current.removeprefix("held/").partition("/")[0]
            labels = {field: f"{shown}.Art({field})" for field, _ in props}
        else:
            scope = infolabel(f"Window(home).Property({self._scope_prop})")
            labels = {field: f"Window(home).Property({prop})" for field, prop in props}
        # The next visit stamp carries this count, so the URL held here never repeats.
        holds = to_int(infolabel("Window(home).Property(artwork_holds)"), 0)
        window_property("artwork_holds", holds + 1)
        # Use the guard's own read, not a fresh one: the cursor may already be back.
        if lost_to and on_top and not self._visit_superseded():
            self._name_unstamped_hold()
        return set_items(
            [
                {
                    "file": plugin_path("artwork"),
                    "art": {field: infolabel(label) for field, label in labels.items()},
                    "properties": dict.fromkeys(
                        ("current", "identity"), f"held/{scope}/{key}"
                    ),
                }
            ]
        )

    def _name_unstamped_hold(self) -> None:
        """
        A hold on a move that stamped no visit (the jumpbar, a list with no cursor):
        name the held position (artwork_held_<cursor_key or hold_key>) and count it
        (artwork_holds_unstamped). The URL carries the count only on that position.
        """
        position = self.expected_identity
        # The cursor's container must be in this window, or the guard read elsewhere.
        if key := self.params.get("hold_key"):
            scope = self.target
        elif key := self.params.get("cursor_key"):
            cursor = f"Window(home).Property(artwork_cursor_{key})"
            scope = ArtworkIdentity.parse(infolabel(cursor)).scope
        else:
            return
        if not (scope and position) or self.identity_labels:
            return
        if not infolabel(f"Container({scope}).CurrentItem"):
            return
        # Name first, so no URL read in between pairs a new count with the old position.
        window_property(f"artwork_held_{key}", position)
        unstamped = to_int(
            infolabel("Window(home).Property(artwork_holds_unstamped)"), 0
        )
        window_property("artwork_holds_unstamped", unstamped + 1)

    @log.duration
    def _multiart_dict(self, item: str, multiart_type: str | None) -> dict[str, str]:
        """
        The multiart family of an item, led by multiart_first and extended by TMDb's
        cached art of the same type when the URL asks (get_extra_multiart).

        :param item: Infolabel prefix of the item.
        :param multiart_type: Base art type; None for no family.
        :return: The family as "multiart", "multiart1" … keys.
        """
        from resources.lib.art.multiart import build_multiart_dict

        # The metadata serve fills the cache, so the seed never waits on the network.
        extra = multiart_type and parse_bool(self.params.get("get_extra_multiart"))
        tmdb_item = (
            self._get_tmdb_item(
                append_artwork=True, cache_only=True, target=item, aside=self.again
            )[0]
            if extra
            else None
        )
        # From the serve's own item: a skin icon or thumb:// pseudo-path can't be drawn.
        art = self.params.get("multiart_first")
        first = (
            infolabel(f"{self.target_item}.Art({art})") if art and multiart_type else ""
        )
        return build_multiart_dict(
            target=item,
            multiart_type=multiart_type,
            max_items=self.params.get("multiart_max"),
            tmdb_art=(tmdb_item or {}).get("art", {}),
            first="" if first.startswith(("Default", "thumb://")) else first,
        )

    @log.duration
    def artwork(self) -> list[DirectoryItem] | None:
        """
        Process/calculate artwork and attach to listitem, sizing any clearlogo_fit_ids
        to the cropped logo; an aborted plugin serve (focus or visit moved on) holds the
        last blur and darkens instead.

        :return: Directory items for Kodi, none with no art; None for a stopped serve.
        """
        if self._visit_superseded() or self.dialog and not self._info_on_top():
            return self._artwork_held()
        window_id = self.window_id
        focus = focused_control_id(window_id)

        from resources.lib.art.editor import ImageEditor
        from resources.lib.art.multiart import seed_multiart
        from resources.lib.art.opts import art_jobs

        guard = self._guard(through_info=True)
        if not guard.alive():
            return self._artwork_held(guard.lost_to)

        extra = self._clean_label()
        snap = self._art_snapshot(window_id)
        multiart_type = self.params.get("multiart")
        alive = guard.alive
        family = {}
        # Before the image jobs: a seeded family's first slide is the blur's backdrop.
        if source := self.params.get("multiart_target"):
            multiart_item = f"Container({source}).ListItem"
            # A target reading another item (not landed, under a modal) is left alone.
            key = self.params.get("multiart_target_key")
            alive = lambda: guard.alive() and (
                key is None or self._item_key(multiart_item) == key
            )
            if not alive():
                return self._artwork_held(guard.lost_to)
            multiart_dict = self._multiart_dict(multiart_item, multiart_type)
            if len(multiart_dict) > 1:
                family = {"background_url": multiart_dict["multiart"]}
        params, on_top = self._art_params(family, window_id)
        # A dialog opened during the reads answered them: stop; the service re-reads.
        if self.superseded and on_top and topmost_window_id() != window_id:
            return None
        # A details file or cache that can't be read costs the details, not the art.
        try:
            extra |= self._picture_details(params.get("background_url", ""))
        except Exception:
            log.exception(f"{self.__class__.__name__} → artwork: art_details")
        art_opts, jobs = art_jobs(params)
        # Only a call with no art at all; one whose art has no job still lands bare.
        if not any(opts.url for opts in art_opts.values()):
            return self._no_art(snap.played, alive, extra)

        image_processor = ImageEditor().image_processor
        art = image_processor(
            jobs=jobs,
            art_opts=art_opts,
            source=self.target_item,
            alive=alive,
            aside=self.again,
        )
        if art is None or not alive():
            return self._artwork_held(guard.lost_to)
        # A plain background is no blur: a dialog rail keeps the dialog's, others clear.
        plain = art_opts["background"].plain and "background" not in art
        art |= {
            art_type: opts.url
            for art_type, opts in art_opts.items()
            if opts.plain and opts.url and art_type not in art
        }

        # An info dialog's rails share this window's ids: nothing is written under one.
        covered = lambda: not (self.dialog or self.player) and _info_open()
        blind = covered()
        if not source:
            multiart_dict = self._multiart_dict(
                self.target_item, None if blind else multiart_type
            )
        if len(multiart_dict) > 1:
            art |= multiart_dict
        log.debug(f"{self.__class__.__name__} → artwork returned: {', '.join(art)}")
        if not alive():
            return self._artwork_held(guard.lost_to)
        folder = infolabel(f"{self.identity_container}.FolderPath")
        # An ended visit's serve (A, B, then A again) leaves the live register alone.
        hands_off = blind or self._visit_superseded()
        art = seed_multiart(
            fadelabel_id=None if hands_off else self.params.get("multiart_fadelabel"),
            multiart_dict=multiart_dict,
            art=art,
            seed_scope=f"{snap.scope}@{folder}",
            seed_item=f"{snap.position}/{snap.dbid}/{snap.visit}",
            alive=lambda: alive() and not self._visit_superseded(),
            window_id=window_id,
            dialog=self.dialog,
        )
        if art is None:
            return self._artwork_held(guard.lost_to)
        self._cover_size(art, snap.played, alive)
        if not self._fit_clearlogo(art, window_id, focus, alive):
            # The service serves it again at the arrival's next ring (focus back).
            extra |= {"unsized": "true"}

        if (
            not covered()
            and not (plain and self.dialog)
            and (not snap.cursor_key or snap.cursor_held())
            and alive()
        ):
            for field, prop in self._bridge_props():
                window_property(prop, "" if plain else art.get(field, ""))
            window_property(self._scope_prop, snap.scope)

        return self._served_art(art, snap, extra, alive)

    def _recipe(self) -> Recipe | None:
        """
        How this serve's item is made, to make its list's other items the same way:
        the params with its art read whole, and the art key each was read under.

        :return: The recipe; None under a dialog or with no art.
        """
        from resources.lib.art.names import ART_TYPES

        params, on_top = self._art_params({}, self.window_id)
        urls = {
            art: url_decode_path(url)
            for art in ART_TYPES
            if (url := params.get(f"{art}_url"))
        }
        if not (on_top and urls):
            return None
        item = f"{self.target_container}.ListItem(0)"
        reads = {key: infolabel(f"{item}.Art({key})") for key in NEIGHBOUR_KEYS}
        keys = {
            art: next(
                (k for k, read in reads.items() if url_decode_path(read) == url), ""
            )
            for art, url in urls.items()
        }
        return Recipe(params, keys, [*get_infolabels(item, LABEL_FIELDS).values()])

    @log.duration
    def _prepare_neighbours(self, offsets: Iterable[int]) -> Recipe | None:
        """
        The served item's neighbours' images, made ahead (_prepare_items).

        :param offsets: The neighbours, as offsets from the focused item, in order.
        :return: The recipe they were made by, for the list's other items.
        """
        if recipe := self._recipe():
            self._prepare_items(recipe, offsets)
        return recipe

    def _prepare_items(
        self, recipe: Recipe, offsets: Iterable[int], fetch: bool = False
    ) -> bool | None:
        """
        The images an artwork serve makes, made ahead for other items of its list, so
        each arrives as a cache hit; stops once superseded. Art an item has not under
        the recipe's key, or Kodi has no copy of yet, is left to the item's own serve.

        :param recipe: How the list's served item was made (_recipe).
        :param offsets: The items, as offsets from the list's own, in order.
        :param fetch: Have Kodi cache the art it has no copy of first.
        :return: Whether no fetch failed; None once superseded or kept waiting.
        """
        from resources.lib.art.cache import fetch_ahead, kodi_cached_file
        from resources.lib.art.editor import ImageEditor
        from resources.lib.art.opts import art_jobs

        params, keys, own = recipe
        whole = True
        listitem = lambda offset: f"{self.target_container}.ListItem({offset})"
        for offset in offsets:
            theirs = {
                key: infolabel(f"{listitem(offset)}.Art({key})")
                for key in {*keys.values()} - {""}
            }
            label = neighbour_label(
                params.get("icon_darken_label", ""),
                own,
                [*get_infolabels(listitem(offset), LABEL_FIELDS).values()],
            )
            if self.superseded():
                return None
            art_opts, jobs = art_jobs(
                params
                | {f"{art}_url": theirs.get(key, "") for art, key in keys.items()}
                | {"icon_darken_label": label}
            )
            copies = {}
            for url in {url_decode_path(art_opts[art].url) for art in jobs}:
                copies[url] = kodi_cached_file(url)
                if fetch and not copies[url]:
                    if self.superseded():
                        return None
                    # A server asleep or gone ends the run.
                    copies[url] = fetch_ahead(url)
                    if copies[url] is None:
                        return None
                    whole = whole and copies[url]
            jobs = {
                art: [p for p in run if label or art != "icon" or p != "darken"]
                for art, run in jobs.items()
                if copies[url_decode_path(art_opts[art].url)]
            }
            ImageEditor().image_processor(
                jobs=jobs, art_opts=art_opts, alive=lambda: not self.superseded()
            )
        return None if self.superseded() else whole

    def _fetch_still(self, offset: int) -> bool | None:
        """
        Have Kodi cache an episode's still, which its info screen waits for, where the
        list's own images leave it out.

        :param offset: The item, as an offset from the list's own.
        :return: False when it should be tried again; None once superseded.
        """
        from resources.lib.art.cache import fetch_ahead, kodi_cached_file

        item = f"{self.target_container}.ListItem({offset})"
        if infolabel(f"{item}.DBType") != "episode":
            return True
        still = url_decode_path(infolabel(f"{item}.Art(thumb)"))
        # Not a Default icon, nor a frame Kodi would decode the video for.
        if not still or still.startswith(("Default", "image://")):
            return True
        if self.superseded():
            return None
        return bool(kodi_cached_file(still) or fetch_ahead(still))

    def _clean_label(self) -> dict[str, str]:
        """
        clean_label's text, marked up; read here, not passed in the URL, as a "|" in
        the text would end Kodi's options.
        """
        return (
            {
                "clean_label": markdown_label(
                    infolabel(label), self.params.get("clean_label_color")
                )
            }
            if (label := self.params.get("clean_label"))
            else {}
        )

    def _art_snapshot(self, window_id: int) -> _ArtSnapshot:
        """
        The serve's item as it reads now: position, ids, the skin's cursor and visit,
        and the scope stamped with them.
        """
        # The window's item and the playing song have no position; a modal would answer.
        current_position = (
            None
            if self.item or self.player or topmost_window_id() != window_id
            else to_int(infolabel(f"{self.identity_container}.CurrentItem"), None)
        )
        # Songs outside the library share an empty DBID, so their file tells them apart.
        played = infolabel("Player.Filenameandpath") if self.player else ""
        dbid = (
            played + infolabel("MusicPlayer.DBID")
            if self.player
            else infolabel(f"{self.identity_item}.DBID")
        )
        cursor_key = self.params.get("cursor_key", "")
        cursor_prop = f"artwork_cursor_{cursor_key}"
        served_cursor = self.cursors.get(cursor_prop)
        cursor_snapshot = (
            served_cursor or infolabel(f"Window(home).Property({cursor_prop})")
            if cursor_key
            else ""
        )
        visit = self.params.get("visit", "")
        if self.superseded:
            visit = (
                ArtworkIdentity.parse(served_cursor).visit
                if served_cursor is not None
                else infolabel("Window(home).Property(artwork_visit)")
            )
        # Scope before seeding: the seeder must know if the register is same-container.
        if self.item or self.player:
            stamp_scope = self.params["target"]
        elif self.target is not None:
            stamp_scope = str(self.target)
        else:
            stamp_scope = ArtworkIdentity.parse(cursor_snapshot).scope or str(
                focused_control_id(window_id)
            )
        return _ArtSnapshot(
            current_position,
            played,
            dbid,
            cursor_key,
            served_cursor,
            cursor_snapshot,
            visit,
            stamp_scope,
        )

    def _art_params(self, family: dict, window_id: int) -> tuple[dict, bool]:
        """
        The params with each art URL read whole by its label, and whether window_id
        was on top for the reads.
        """
        from resources.lib.art.opts import read_art_urls

        on_top = topmost_window_id() == window_id
        # A "|" ends a plugin URL's options, so each art URL is read by its label.
        params = self.params | read_art_urls(self.params, infolabel, on_top) | family
        if on_top and params.get("icon_source") and "icon_darken_label" not in params:
            params = params | {
                "icon_darken_label": infolabel(
                    "Player.Title" if self.player else f"{self.target_item}.Label"
                )
            }
        return params, on_top

    def _no_art(
        self, played: str, alive: Callable[[], bool], extra: dict[str, str]
    ) -> list[DirectoryItem]:
        """
        A call with no art URL: the last song's or dialog item's art cleared, and a
        dialog's item landed bare.
        """
        log.debug(f"{self.__class__.__name__} → artwork: no art URL")
        # A song (a stream) or dialog item with no art must not keep the last one's.
        if (self.player or self.item) and alive():
            clear_label(self.params.get("multiart_fadelabel", ""))
            for _, prop in self._bridge_props():
                window_property(prop)
            self._cover_size({}, played, alive)
        # A dialog item with no art still lands, so the page isn't held back.
        return (
            set_items([{"file": plugin_path("artwork"), "properties": extra}])
            if self.item
            else []
        )

    @log.duration
    def _fit_clearlogo(
        self, art: dict, window_id: int, focus: int, alive: Callable[[], bool]
    ) -> bool:
        """
        Size clearlogo_fit_ids to the cropped logo, only for the serve's own item and
        window while topmost, and focus still where the serve began.

        :return: False when only focus, moved off meanwhile, left the logo unsized.
        """
        if not (
            (fit := self.params.get("clearlogo_fit"))
            and alive()
            and not self._visit_superseded()
            and topmost_window_id() == window_id
            and self.params.get("clearlogo_fit_key") in (None, self._item_key())
            and (
                h := fit_height(
                    fit,
                    to_int(art.get("clearlogo_width"), 0),
                    to_int(art.get("clearlogo_height"), 0),
                )
            )
        ):
            return True
        if not (self.item or self.focus_ids or focused_control_id(window_id) == focus):
            return False
        for control_id in filter(
            None, self.params.get("clearlogo_fit_ids", "").split(",")
        ):
            reposition_control(int(control_id), h=h)
        return True

    @log.duration
    def _served_art(
        self,
        art: dict,
        snap: _ArtSnapshot,
        extra: dict[str, str],
        alive: Callable[[], bool],
    ) -> list[DirectoryItem]:
        """
        The served item: the art, with its identity and neighbours for a rail, after
        stamping the skin's cursor when no writer moved it mid-run.
        """
        total = to_int(infolabel(f"{self.identity_container}.NumItems"), 0)

        identity = ArtworkIdentity(
            scope=snap.scope, pos=snap.position, dbid=snap.dbid, visit=snap.visit
        )
        prev_item = identity.neighbour(-1, total)
        next_item = identity.neighbour(1, total)

        # No cursor write yet this run: a passed guard proves currency; a writer wins.
        stamped = (
            str(identity)
            if snap.cursor_key
            and "visit" in self.params
            and snap.position is not None
            and snap.cursor_snapshot != str(identity)
            else ""
        )
        if stamped and alive() and snap.cursor_held():
            window_property(snap.cursor, stamped)
        partial = f"{identity.place()}/{identity.dbid}"
        if self.superseded:
            current = (
                snap.served_cursor or partial
                if snap.position is None
                else str(identity)
            )
        else:
            current = stamped or snap.cursor_snapshot or partial

        return set_items(
            [
                {
                    "file": plugin_path("artwork"),
                    "art": art,
                    "properties": (
                        {
                            "previous": prev_item.place(),
                            "current": current,
                            "identity": current,
                            "next": next_item.place(),
                            "current_pos": str(snap.position),
                            "previous_pos": str(prev_item.pos),
                            "next_pos": str(next_item.pos),
                        }
                        if not (self.item or self.player)
                        # The playing song has no position, so current tells
                        # songs apart for the slide serve (9400).
                        else (
                            {"current": partial, "identity": partial}
                            if self.player
                            else {}
                        )
                    )
                    | extra,
                }
            ]
        )

    @log.duration
    def multiart_tiles(self) -> list[DirectoryItem] | None:
        """
        Seed one register per artwork tile of the info dialog's item so the tiles
        take turns on one beat, each starting on its main image unless an earlier
        tile holds it; an image repeats only in a tile with no other image free.

        :return: One item echoing the visit once the registers are seeded.
        """
        from resources.lib.art.multiart import (
            build_multiart_dict,
            order_multiart,
            seed_registers,
            share_out,
            take_turns,
        )

        if not self._require("tiles") or not self._info_on_top():
            return

        visit = self.params.get("visit", "")
        stamp = "Window(home).Property(infoscreen_gallery_visit)"
        alive = lambda: infolabel(stamp) == visit
        families = {
            to_int(register): order_multiart(art.values())
            for register, art_type in (
                tile.split(":") for tile in self.params["tiles"].split(",")
            )
            if (
                art := build_multiart_dict(
                    target="ListItem",
                    multiart_type=art_type,
                    max_items=self.params.get("multiart_max"),
                    tmdb_art={},
                )
            )
        }
        sequences = take_turns(share_out(families))
        if not seed_registers(self._info_window, sequences, alive=alive):
            return
        return set_items(
            [{"file": plugin_path("multiart_tiles"), "properties": {"visit": visit}}]
        )

    @log.duration
    def multiart_family(self) -> list[DirectoryItem] | None:
        """
        One item per image in a multiart family of the info dialog's item, for a
        viewer to step through: it opens on the image the register shows, if any.

        :return: The family as Art(multiart), wrapped round to the shown image.
        """
        from resources.lib.art.multiart import build_multiart_dict

        if not self._require("art") or not self._info_on_top():
            return

        urls = list(
            build_multiart_dict(
                target="ListItem",
                multiart_type=self.params["art"],
                max_items=self.params.get("multiart_max"),
                tmdb_art={},
            ).values()
        )
        register = self.params.get("register")
        shown = infolabel(f"Control.GetLabel({register})") if register else ""
        start = urls.index(shown) if shown in urls else 0
        # One path per slot, so a reload keeps the list on the slot it was on.
        return set_items(
            {"file": plugin_path(f"multiart_family/{i}"), "art": {"multiart": url}}
            for i, url in enumerate(urls[start:] + urls[:start])
        )

    @log.duration
    def favourite(self) -> list[DirectoryItem] | None:
        """
        A favourite's library item, whole, for the metadata, progress bar and
        artwork serves to read; it echoes favourite.index and favourite.path (the
        favourite's FileNameAndPath, as Kodi lists it) so the skin knows it.

        :return: The item; none when it names no library item; None if aborted.
        """
        from resources.lib.library.favourites import forget, library_key, listed_path

        if not self._require("path"):
            return
        guard = self._guard()
        path = self.params["path"]
        if not guard.alive():
            return
        if not (key := library_key(path)):
            return []
        dbtype, dbid = key.split(":")
        echo = {
            "favourite.index": self.params.get("index", ""),
            "favourite.path": listed_path(path),
        }
        if dbtype in MUSIC_TYPES:
            extra = () if dbtype == "song" else ("description",)
            if not (found := details_item(dbtype, int(dbid), "favourite", extra)):
                forget(path, dbtype)
                return []
            _, li, _ = found
            li.setProperties(echo)
            items = [(plugin_path("favourite"), li, False)]
        else:
            properties = JSON_PROPERTIES["movieset" if dbtype == "set" else dbtype]
            if not (row := library_details(dbtype, int(dbid), properties, "favourite")):
                forget(path, dbtype)
                return []
            if dbtype in ("episode", "season"):
                enrich_with_tvshow([row], "favourite")
            item = json_to_canonical(row, dbtype)
            # A plugin path, so no thumb loader runs on the file.
            item["file"] = plugin_path("favourite")
            item["properties"] |= echo
            items = set_items([item], media_type=dbtype, tag_applier=apply_videoinfotag)
        return items if guard.alive() else None
