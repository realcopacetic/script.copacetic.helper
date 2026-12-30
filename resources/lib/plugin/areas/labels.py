# author: realcopacetic

"""
On-screen label serves: clean names, a folder's trail, the TV guide's time left,
repositioned controls, measured text and the typewriter. Mixed into PluginHandlers.
"""

from __future__ import annotations

import math
import re
from datetime import datetime, timedelta, timezone
from functools import partial
from threading import Thread
from typing import Callable
from urllib.parse import unquote_plus

from xbmcgui import Window

from resources.lib.library.library import DirectoryItem
from resources.lib.library.setter import set_items
from resources.lib.shared.geometry import PlacementOpts
from resources.lib.shared.progress import hours_minutes
from resources.lib.shared.placement import fit_height, reposition_control
from resources.lib.plugin.registry import ongoing
from resources.lib.shared import logger as log
from resources.lib.shared.parser import parse_plugin_argv
from resources.lib.shared.paths import folder, walkable, without_user
from resources.lib.shared.text import gui_scale, skin_font
from resources.lib.shared.typewriter import claim_line, reset_line, type_line
from resources.lib.shared.utilities import (
    file_clean_name,
    file_label,
    get_infolabels,
    infolabel,
    joined_name,
    json_call,
    parse_bool,
    plugin_path,
    to_float,
    to_int,
    window_property,
)

_SEPARATORS = re.compile(r"[/\\]")
_MULTIPATH = "multipath://"
# Paths a clean_names read takes at once, and what parts them.
_READ, _BREAK = 100, "\t"


class LabelHandlers:
    """
    info=clean_name, folder_trail, epg_time_left, reposition, text and typewriter.
    """

    @log.duration
    def clean_name(self) -> list[DirectoryItem] | None:
        """
        A file's readable name by Kodi's clean-up: a film's title and year, or an
        episode's show, 1x07 code and title, as clean_* properties; near's items' too,
        so a skin has a title as focus lands on one.

        :return: One item echoing the label param, so a skin can match it to its item.
        """
        # A ".." can have no path, but the files near it have theirs.
        if not (self.params.get("near") or self._require("path")):
            return
        # Kodi passes params raw: decoding again splits a name at an encoded "?" or "#".
        raw = parse_plugin_argv(["", "", self.query], raw={"label", "path"})
        names = file_clean_name(raw.get("path", ""))
        return set_items(
            [
                {
                    "file": plugin_path("clean_name"),
                    "label": raw.get("label", ""),
                    "properties": {f"clean_{k}": v for k, v in names.items()}
                    | {"clean_name": joined_name(names)}
                    | self._near_names(),
                }
            ]
        )

    def _near_names(self) -> dict[str, str]:
        """
        The clean names of the files at near's offsets from the focused item, numbered in
        its order as near_name_N, each with its near_path_N; a library item has neither.
        """
        properties = {}
        for n, offset in enumerate(
            filter(None, self.params.get("near", "").split(",")), 1
        ):
            item = get_infolabels(f"ListItem({offset})", ("DBID", "FileNameAndPath"))
            path = item["FileNameAndPath"]
            # Kodi can't take back a path that isn't UTF-8 (read with lone surrogates).
            if item["DBID"] or path != path.encode(errors="ignore").decode():
                continue
            if name := joined_name(file_clean_name(path)):
                properties |= {f"near_path_{n}": path, f"near_name_{n}": name}
        return properties

    @log.duration
    def clean_names(self) -> list[DirectoryItem] | None:
        """
        Every item of the list cursor_of names, in its order, by its title, clean name
        or label, with its path. Last, one for a ".." row, which Kodi counts as 0.

        :return: The items; None once the listing has changed under the read.
        """
        if not self._require("cursor_of"):
            return
        source = f"Container({self.params['cursor_of']})"
        total = to_int(infolabel(f"{source}.NumAllItems"))
        parent = total - to_int(infolabel(f"{source}.NumItems"))
        # Many in one read, as each waits for Kodi's frame.
        texts = []
        for start in range(0, total, _READ):
            reads = range(start, min(start + _READ, total))
            texts += infolabel(
                "".join(
                    f"$INFO[{source}.ListItemAbsolute({n}).{key}]{_BREAK}"
                    for n in reads
                    for key in ("FileNameAndPath", "Title", "Label")
                )
            ).split(_BREAK)[: 3 * len(reads)]
        if len(texts) != 3 * total:
            return
        items = [
            {
                "file": plugin_path("clean_names"),
                "label": title or joined_name(file_clean_name(path)) or label,
                # Kodi can't take back a path that isn't UTF-8 (read as surrogates).
                "properties": {"path": path.encode(errors="ignore").decode()},
            }
            for path, title, label in zip(texts[::3], texts[1::3], texts[2::3])
        ]
        above = items[:parent] or [{"file": plugin_path("clean_names"), "label": ""}]
        return set_items(items[parent:] + above)

    @log.duration
    def folder_trail(self) -> list[DirectoryItem] | None:
        """
        The folders above a folder, for a bar under its listing: the source holding it,
        then each folder between, joined by separator. Keyed on the path alone.

        :return: One item labelled with the trail and echoing the path.
        """
        if not self._require("media", "path"):
            return
        # Raw, so the echo matches Container.FolderPath (a multipath's is URL-encoded).
        path = parse_plugin_argv(["", "", self.query], raw={"path"})["path"]
        sources = json_call(
            "Files.GetSources",
            params={"media": self.params["media"]},
            parent="folder_trail",
        )
        trail = trail_of(path, sources.get("result", {}).get("sources") or [])
        return set_items(
            [
                {
                    "file": plugin_path("folder_trail"),
                    "label": self.params.get("separator", " › ").join(trail),
                    "properties": {"path": path},
                }
            ]
        )

    @log.duration
    def epg_time_left(self) -> list[DirectoryItem] | None:
        """
        A TV guide programme's time left to its end, as time_left: Kodi has it only for
        the playing one. Works from the URL alone, so a move mid-call changes nothing.

        :return: One item labelled with the programme's path, or None after its end.
        """
        if not self._require("programme", "runtime"):
            return
        # A guide item's path ends in its UTC start, so no regional time needs parsing.
        programme = self.params["programme"]
        start = datetime.fromisoformat(
            programme.rpartition("/")[2].removesuffix(".epg")
        )
        end = start.replace(tzinfo=timezone.utc) + timedelta(
            seconds=to_int(self.params["runtime"])
        )
        left = math.ceil((end - datetime.now(timezone.utc)).total_seconds() / 60)
        # A timeshifted channel's playback can run past the programme's end.
        if left < 1:
            return
        return set_items(
            [
                {
                    "file": plugin_path("epg_time_left"),
                    "label": programme,
                    "properties": {
                        "time_left": hours_minutes(left),
                        "visit": self.params.get("visit", ""),
                    },
                }
            ]
        )

    @log.duration
    def reposition(self) -> list[DirectoryItem] | None:
        """
        Set geometry on a control from optional x/y/w/h params. ``fit=W,H`` with
        ``src=w,h`` derives h as the aspect-keep height of src in the fit box.

        :return: One item echoing src_w/src_h once the controls are set.
        """
        if not self._require("target_id"):
            return

        target_ids = [to_int(v, None) for v in self.params["target_id"].split(",")]
        h = to_int(self.params.get("h"), None)
        src_w, _, src_h = self.params.get("src", "").partition(",")
        if fit := self.params.get("fit"):
            if (h := fit_height(fit, to_int(src_w, 0), to_int(src_h, 0))) is None:
                log.warning("reposition → fit requires src=w,h")
                return
        for target_id in target_ids:
            reposition_control(
                target_id,
                x=to_int(self.params.get("x"), None),
                y=to_int(self.params.get("y"), None),
                w=to_int(self.params.get("w"), None),
                h=h,
            )
        return set_items(
            [
                {
                    "file": plugin_path("reposition"),
                    "properties": {"src_w": src_w, "src_h": src_h},
                }
            ]
        )

    @log.duration
    def text(self) -> list | None:
        """
        Rasterise a string to a cached white PNG mask and return its path; with
        target_id, first set that control's height to the text's, in the serve's
        window as it started (a modal on top since doesn't take the resize).

        :return: Single ListItem carrying Art(text), none if empty, None if aborted.
        """
        from resources.lib.art.text import TextRenderer

        if self.dialog and not self._info_on_top():
            return
        guard = self._guard()
        if not guard.alive():
            return

        box_width = to_int(self.params.get("text_width"), 1280)
        # A Font.xml name follows Kodi's loaded fontset; a font file is used as is.
        font = self.params.get("text_font", "")
        if not font.lower().endswith((".ttf", ".otf")) and (spec := skin_font(font)):
            font = spec[0]
        headings = self.params.get("text_headings")
        result = TextRenderer().render(
            text=self.params.get("text", ""),
            font_path=font,
            font_size=to_int(self.params.get("text_size"), 42),
            box_width=box_width,
            max_height=to_int(self.params.get("text_height"), 720),
            line_height=to_float(self.params.get("text_line_height"), 1.3),
            letter_spacing=to_float(self.params.get("text_letter_spacing"), 0.0),
            scale=gui_scale(),
            heading=skin_font(headings) if headings else None,
        )
        if not guard.alive():
            return
        if not result:
            return []

        path, height = result
        if target_id := to_int(self.params.get("target_id"), None):
            # Keep the window object: it holds the control's native reference.
            window = Window(guard.window_id)
            try:
                window.getControl(target_id).setHeight(height)
            except RuntimeError:
                log.debug(f"text: control {target_id} gone from {guard.window_id}")
                return
        return set_items(
            [
                {
                    "file": plugin_path("text"),
                    "art": {"text": path},
                    "properties": {"text_height": str(height)},
                }
            ]
        )

    @ongoing
    @log.duration
    def typewriter(self) -> list[DirectoryItem] | None:
        """
        Type the current item's label, guarded against focus changes; served, on a thread
        of its own. A reset=true call supersedes any run and hides the control. With no
        label, a file param captions by its name (an add-on's screenshots).
        """
        if not self._require("target_id"):
            return []

        target_id = to_int(self.params.get("target_id"), None)
        if parse_bool(self.params.get("reset")):
            reset_line(target_id)
            window_property("typewriter_container")
            window_property("typewriter_pos")
            return []
        if not (label := self.label or file_label(self.params.get("file", ""))):
            log.warning("typewriter → label or file required")
            return []

        if self._visit_superseded():
            return None

        guard = self._guard()
        if not guard.alive():
            return None

        window_property(
            "typewriter_container",
            value=str(self.identity_id) if self.identity_id is not None else "",
        )
        window_property("typewriter_pos", value=guard.expected_identity)
        run = partial(
            type_line,
            self.window_id,
            target_id,
            label,
            PlacementOpts.from_params(self.params),
            max_lines=to_int(self.params.get("max_lines"), None),
            start_delay=to_float(self.params.get("start_delay"), 0),
            alive=guard.alive,
            whole=parse_bool(self.params.get("whole")),
            max_time=to_float(self.params.get("max_time"), 0),
            fit_font=self.params.get("fit_font"),
        )
        if self.superseded:
            # Take the lease now, so the service's next look finds this line's own.
            run = partial(run, token=claim_line(target_id))
            Thread(target=self._type, args=(run, label), daemon=True).start()
        else:
            run()
        return []

    def _type(self, run: Callable[[], None], label: str) -> None:
        """
        A served line, on its own thread: the lease and its arrival's end stop it.

        :param run: The animation, bound to its label, placement and guard.
        :param label: The text typed, for the log.
        """
        try:
            run()
        except Exception:
            # In its own thread nothing above would log the error.
            log.exception(f"{self.__class__.__name__} → typewriter '{label}'")


def trail_of(path: str, sources: list[dict]) -> list[str]:
    """
    The folders above a folder: the innermost source holding it, then each folder
    between; outside every source, its parent's name. None at a source's top, nor
    for a path that isn't folder names (a plugin's, UPnP's, an archive's).

    :param path: The folder's path, as Container.FolderPath shows it.
    :param sources: Files.GetSources' sources, each with its label and file.
    :return: The names, outermost first, decoded as Kodi decodes a folder's label.
    """
    shown = folder(without_user(_members(path)[0]))
    if not walkable(shown):
        return []
    held = [
        (root, source["label"])
        for source in sources
        for root in map(folder, map(without_user, _members(source["file"])))
        if shown.startswith(root)
    ]
    if held:
        root, label = max(held, key=lambda pair: len(pair[0]))
        names = _SEPARATORS.split(shown[len(root) :])
        return [label, *map(unquote_plus, names)][:-2]
    names = _SEPARATORS.split(shown.rstrip("/\\"))[-2:-1]
    return [unquote_plus(name) for name in names if name]


def _members(path: str) -> list[str]:
    """
    A multipath's folders, decoded as Kodi's CURL::Decode does (+ is a space); any
    other path alone. A merged subfolder's first folder stands for it.
    """
    if path.startswith(_MULTIPATH):
        return list(map(unquote_plus, path[len(_MULTIPATH) :].rstrip("/").split("/")))
    return [path]
