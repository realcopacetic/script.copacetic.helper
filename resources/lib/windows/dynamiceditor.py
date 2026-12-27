# author: realcopacetic

"""
The dynamic editor dialog: a list of runtime-setting entries, the skin's
controls that edit them, and add, delete, move and reset. Opened by the
dynamic_settings_window script action.
"""

import copy
import time
from functools import partial

import xbmcgui
from xbmcgui import (
    ACTION_MOUSE_LEFT_CLICK,
    ACTION_MOVE_DOWN,
    ACTION_MOVE_UP,
    ACTION_NAV_BACK,
    ACTION_PREVIOUS_MENU,
    ACTION_SELECT_ITEM,
)

from resources.lib.builders.runtime import CUSTOM_ITEM, RuntimeStateManager
from resources.lib.service.serve import ring
from resources.lib.shared import logger as log
from resources.lib.shared.utilities import (
    ADDON,
    expand_localize,
    infolabel,
    window_property,
)
from resources.lib.windows.control_factory import create_handler
from resources.lib.windows.controls import ButtonHandler, LockedCalls


class DynamicEditor(xbmcgui.WindowXMLDialog):
    """
    A dynamic skin settings editor window that adapts controls based on focus and runtime state.
    """

    def __init__(
        self, xmlFilename: str, skinPath: str, defaultSkin: str, defaultRes: str
    ) -> None:
        """
        Initialize the editor and prepare handlers for dynamic/static controls.

        :param xmlFilename: Name of the active XML window file.
        :param skinPath: Path to the current skin directory.
        :param defaultSkin: Name of the default skin.
        :param defaultRes: Default resolution.
        """
        super().__init__()
        self.parent_filter = None
        self.mapping = None
        self.host = None
        self.host_focus = None
        self.first_focus = None
        self.focus_item = None
        self.item = None
        self.override = None
        self.controls = []
        self.controls_from = []
        self.ring = None
        self.optional_buttons = {"reset", "close"}

        self.runtime_manager = RuntimeStateManager.from_templates()
        # Here, not in onInit, so the post-doModal check works if onInit aborts.
        self._runtime_state_snapshot = copy.deepcopy(self.runtime_manager.runtime_state)
        # Until onInit: matches no dialog, so the close wait ends if onInit never ran.
        self._window_id = ""

        self.handlers = {}
        self.dynamic_controls = {}
        self.container_position = -1
        self.current_listitem = None
        self._rows_shown = {}
        self._description = None
        self._prev_focus_id = -1
        self._page_changed = False
        self._page_locked = False
        self._mgmt_ids = set()
        self._mgmt_map = {
            "btn_add": {
                "id": 410,
                "description": ADDON.getLocalizedString(32827),
                "action": self._on_add,
                "mutation": True,
                "needs_selection": False,
                "btn": None,
            },
            "btn_up": {
                "id": 411,
                "description": ADDON.getLocalizedString(32828),
                "action": lambda: self._on_move(-1),
                "mutation": True,
                "needs_selection": True,
                "btn": None,
            },
            "btn_down": {
                "id": 412,
                "description": ADDON.getLocalizedString(32829),
                "action": lambda: self._on_move(1),
                "mutation": True,
                "needs_selection": True,
                "btn": None,
            },
            "btn_delete": {
                "id": 413,
                "description": ADDON.getLocalizedString(32830),
                "action": self._on_delete,
                "mutation": True,
                "needs_selection": True,
                "btn": None,
            },
            "btn_reset": {
                "id": 414,
                "description": ADDON.getLocalizedString(32831),
                "action": self._on_reset,
                "mutation": False,
                "needs_selection": False,
                "btn": None,
            },
            "btn_close": {
                "id": 415,
                "description": ADDON.getLocalizedString(32832),
                "action": self._on_close,
                "mutation": False,
                "needs_selection": False,
                "btn": None,
            },
        }

    @property
    def _source_index(self) -> int:
        """
        Map the current display position to the source index in runtime state.
        When parent_filter is active, these may differ.

        :return: Index into the full runtime state list.
        """
        if self.current_listitem and self.current_listitem in self.listitems:
            return self.listitems[self.current_listitem]["runtime_index"]
        # Under parent_filter a display index isn't a source index: no fallback.
        return -1

    def pick_parent(self, heading: str) -> str | None:
        """
        Ask, before the window opens, which entry of the mapping's ``parent_mapping``
        to list the children of, and set ``parent_filter`` to it.

        :param heading: Dialog heading; may hold ``$LOCALIZE[id]``.
        :return: The entry's runtime_id, or None if cancelled.
        """
        manager = self.runtime_manager
        parents = manager.mappings[self.mapping]["parent_mapping"]
        rows = manager.live_rows(parents)
        labels = [
            manager.format_metadata(parents, i, "{label}", localize=True)
            for i, _ in rows
        ]
        choice = xbmcgui.Dialog().select(expand_localize(heading), labels)
        if choice >= 0:
            self.parent_filter = rows[choice][1]["runtime_id"]
        return self.parent_filter

    def onInit(self) -> None:
        """
        Called by Kodi on window init. Sets up controls and renders the
        initial list.
        """
        window_property("editor_label", value=infolabel("System.CurrentWindow"))
        # Read while this is the top dialog: a picker it opens later would be instead.
        self._window_id = str(xbmcgui.getCurrentWindowDialogId())
        # A press the host took before this window had the keys.
        if self.host and infolabel("Window(home).Property(host_exit_target)"):
            self.close()
            return
        if self.override:
            self.setProperty("override", "true")
            self._mgmt_map["btn_reset"].update(
                action=self._on_remove_override,
                description=ADDON.getLocalizedString(32860),
            )
        self._description_label = self.getControl(6)
        self._list_container = self.getControl(100)

        # Hidden labels 420 and 421 hold the palette; getControl() can't read them.
        color_map = {"focused": (420, "FFFFFFFF"), "unfocused": (421, "80FFFFFF")}
        self._colors = {
            role: infolabel(f"Control.GetLabel({cid})").strip() or default
            for role, (cid, default) in color_map.items()
        }

        self._scan_controls()
        self._build_dicts()
        if self.listitems:
            self.container_position = 0
            self.current_listitem = next(iter(self.listitems))
            if self.focus_item:
                for pos, (rid, entry) in enumerate(self.listitems.items()):
                    if entry.get("mapping_item") == self.focus_item:
                        self.container_position = pos
                        self.current_listitem = rid
                        break
        self._refresh_list()
        if self.listitems:
            self._list_container.selectItem(self.container_position)

        # Only a governed window (one with a picker or add action) manages its entry
        # list and needs the add, delete and move buttons.
        self._has_governor = any(
            ctrl.get("role") in ("item_picker", "add_action")
            for ctrl in self.dynamic_controls.values()
        )
        self._attach_mgmt_buttons()

        for control_id, control in self.dynamic_controls.items():
            cid = control.get("id")
            if cid is None:
                log.debug(f"Skipping dynamic control {control_id}: missing 'id'")
                continue

            handler = create_handler(
                control,
                self.getControl,
                self.runtime_manager,
            )
            if handler:
                handler.parent = self
                self.handlers[control_id] = handler

        self._handler_by_focus_id = {}
        for h in self.handlers.values():
            for fid in h.focus_ids:
                self._handler_by_focus_id[fid] = h

        if not self.listitems and self._has_governor:
            self._on_add()
        # Still empty with nothing to focus: no key could reach the window to close it.
        if not self.listitems and (self._has_governor or not self.host_focus):
            self.close()
            return

        if self.listitems:
            # Queued behind the list's items; SetFocus() can overtake them, and Kodi
            # won't focus an empty list.
            if focus := self.first_focus or self.host_focus:
                self.setFocusId(int(focus))
                # onAction runs after Kodi moves focus, so seed the focus it leaves.
                self._prev_focus_id = int(focus)
            else:
                self.setFocusId(self._list_container.getId())
            self._update_mgmt_buttons()
            self._refresh_ui(update_row=False)

    def _attach_mgmt_buttons(self) -> None:
        """
        Look up the management buttons: Add, Move and Delete in a governed window,
        and the optional Reset and Close the skin says it has (``optional_buttons``).
        Only a button found here (its ``btn`` set) responds to a press.
        """
        self._mgmt_ids = set()
        for key, entry in self._mgmt_map.items():
            if entry["mutation"]:
                if not self._has_governor:
                    continue
                entry["btn"] = self.getControl(entry["id"])
                self._mgmt_ids.add(entry["id"])
            else:
                # Kodi logs a missing control as an EXCEPTION before raising
                # (PythonSwig.cpp.template), so look up only the ones the skin names.
                if key.removeprefix("btn_") not in self.optional_buttons:
                    continue
                try:
                    entry["btn"] = self.getControl(entry["id"])
                except RuntimeError:
                    continue

    def _scan_controls(self) -> None:
        """
        One-time scan of resolved controls for this window: ``controls`` in place of
        the mapping's own, plus ``controls_from``. Rebrands borrowed controls to the
        session mapping, keeping their own on ``source_mapping``.
        """
        self._runtime_tpls = {}

        sources = (self.controls or [self.mapping]) + list(self.controls_from)
        filtered = self.runtime_manager.controls.for_mappings(sources)
        for cid, ctrl in filtered.items():
            ctrl = {
                **ctrl,
                "mapping": self.mapping,
                "source_mapping": ctrl.get("mapping"),
            }
            if ctrl.get("control_type") == "listitem":
                self._runtime_tpls[cid] = ctrl
            else:
                self.dynamic_controls[cid] = ctrl

    def _build_dicts(self) -> None:
        """
        Rebuild listitem entries from runtime state, optionally filtered by parent
        and to one mapping item (``item``). Own rows are listed only under
        ``override``: one by its name, or all of them.
        """
        # Blank stored values before **tpl: they reach the row only through {tokens}.
        self.listitems = {
            entry["runtime_id"]: {
                **entry,
                "description": "",
                "icon": "",
                **tpl,
                "runtime_index": source_idx,
            }
            for tpl in self._runtime_tpls.values()
            for source_idx, entry in self.runtime_manager.live_rows(tpl["mapping"])
            if not self.parent_filter or entry.get("parent") == self.parent_filter
            if not self.item or entry["mapping_item"] == self.item
            if entry.get("override") == self.override
            or (self.override == "all" and "override" in entry)
        }

    def _apply_row_visuals(
        self, li: xbmcgui.ListItem, item: dict, runtime_id: str, shown: dict
    ) -> bool:
        """
        Resolve a row's label and icon via ``format_metadata``, so each supports a
        metadata, config, or override value identically, and its properties; write
        only what differs from what the row shows.

        :param li: List item to populate.
        :param item: Merged listitem definition (template + entry).
        :param runtime_id: Stable id stored as the row's content_id.
        :param shown: What the row shows, updated in place.
        :return: Whether anything was written.
        """
        mk, idx = item["mapping"], item["runtime_index"]
        fmt = partial(self.runtime_manager.format_metadata, mk, idx, localize=True)
        label = fmt(item.get("label", "")) or ""
        icon = fmt(raw_icon) if (raw_icon := item.get("icon")) else shown.get("icon")
        properties = {"content_id": runtime_id} | {
            key: value
            for key, value in self.runtime_manager.resolved_entry(mk, idx).items()
            if isinstance(value, str)
        }
        shown_properties = shown.setdefault("properties", {})
        writes = [
            (li.setProperty, key, value)
            for key, value in properties.items()
            if shown_properties.get(key) != value
        ]
        if label != shown.get("label"):
            writes.append((li.setLabel, label))
        if icon != shown.get("icon"):
            writes.append((li.setArt, {"icon": icon}))
        for setter, *args in writes:
            LockedCalls.write(setter, *args)
        shown.update(label=label, icon=icon)
        shown_properties.update(properties)
        return bool(writes)

    def _refresh_list(self) -> None:
        """
        Rebuild the left-hand list from `self.listitems`, then ring the region the
        skin opted in to (``ring``), which follows the selected row.
        """
        self._list_container.reset()
        self._rows_shown = {}
        for idx, (runtime_id, item) in enumerate(self.listitems.items()):
            li = xbmcgui.ListItem()
            shown = self._rows_shown[idx] = {}
            self._apply_row_visuals(li, item, runtime_id, shown)
            self._list_container.addItem(li)
        self._ring()

    def _refresh_list_row(self, idx: int, moved: bool = False) -> None:
        """
        Redraw row `idx` where its label, icon or properties changed, then ring
        (``ring``) once if the selection moved to it or it changed.

        :param idx: Row index in the list control.
        :param moved: True when the selection has just moved to this row.
        """
        keys = list(self.listitems.keys())
        if idx < 0 or idx >= len(keys):
            return
        runtime_id = keys[idx]
        li = self._list_container.getListItem(idx)
        shown = self._rows_shown.setdefault(idx, {})
        changed = self._apply_row_visuals(
            li, self.listitems[runtime_id], runtime_id, shown
        )
        if moved or changed:
            self._ring()

    def _ring(self) -> None:
        """Send the served ring the skin passed (``ring``), if any, in this window."""
        if self.ring:
            LockedCalls.write(ring, self.ring, window=self._window_id)

    def _refresh_ui(self, update_row: bool = True, focus_id: int | None = None) -> None:
        """
        Update all dynamic handlers and bottom description for current slot.

        :param update_row: Flag determining whether the current row's label should be updated.
        :param focus_id: Control with focus when known (onAction's, a queued SetFocus).
        """
        if self.current_listitem not in self.listitems:
            return

        focus_id = focus_id or self.getFocusId()
        for h in self.handlers.values():
            h.update_value()
        self._draw_handlers(focus_id)
        # With nothing to focus on the page, editor.xml keeps the rail's Right in place.
        locked = not any(h.focusable for h in self.handlers.values())
        if locked != self._page_locked:
            self._page_locked = locked
            LockedCalls.write(self.setProperty, "page_locked", "true" if locked else "")
        if update_row:
            self._refresh_list_row(self.container_position)

        self._set_description(focus_id)

    def _draw_handlers(self, focus_id: int) -> None:
        """
        Write every handler's labels; when rows show or hide, the labels and then those
        rows back to back inside ``page_turning``, so a skin can hide a page caught
        half changed.

        :param focus_id: Control with focus, for the labels' focused colours.
        """
        flips = [
            (h, visible)
            for h in self.handlers.values()
            if (visible := h.evaluate_visibility()) != h.shown
        ]
        if not flips:
            for h in self.handlers.values():
                h.update_labels(focus_id)
            return
        # Each write waits for Python's once-a-frame slot (Application.cpp:1849-1862),
        # so the time shows whether the burst straddled a frame.
        start = time.perf_counter()
        LockedCalls.write(self.setProperty, "page_turning", "true")
        try:
            # Labels change inside page_turning, or a hiding row shows the next one's.
            for h in self.handlers.values():
                h.update_labels(focus_id)
            for h, visible in flips:
                h.write_visibility(visible)
        finally:
            LockedCalls.write(self.setProperty, "page_turning", "")
        log.debug(
            f"{self.__class__.__name__} → page turn: {len(flips)} rows in "
            f"{(time.perf_counter() - start) * 1000:.1f} ms"
        )

    def _set_description(self, focus_id: int) -> None:
        """
        Resolve and set the bottom description for the current focus:
        handler description, else mgmt-button description, else the
        selected listitem's description.

        :param focus_id: GUI control ID that currently has focus.
        """
        handler = (
            self._handler_by_focus_id.get(focus_id)
            if self.current_listitem in self.listitems
            else None
        )
        if handler and handler.description:
            desc = self.runtime_manager.format_metadata(
                handler.mapping_key,
                self._source_index,
                handler.description,
                localize=True,
            )
        else:
            desc = next(
                (
                    entry["description"]
                    for entry in self._mgmt_map.values()
                    if entry["id"] == focus_id
                ),
                "",
            )
        if not desc and self.current_listitem in self.listitems:
            item = self.listitems[self.current_listitem]
            desc = self.runtime_manager.format_metadata(
                item["mapping"],
                self._source_index,
                item.get("description", ""),
                localize=True,
            )
        desc = desc or ""
        if desc != self._description:
            self._description = desc
            self._description_label.setText(desc)

    def _update_mgmt_buttons(self) -> None:
        """Enable/disable mutation buttons based on list position and size."""
        m = self._mgmt_map
        if not self._has_governor:
            return

        has_items = bool(self.listitems)
        n = len(self.listitems)
        for key, enabled in (
            ("btn_delete", n > 1),
            ("btn_up", has_items and self.container_position > 0),
            ("btn_down", has_items and self.container_position < n - 1),
        ):
            if m[key].get("enabled") != enabled:
                m[key]["enabled"] = enabled
                LockedCalls.write(m[key]["btn"].setEnabled, enabled)

    def _refresh_handlers_after_mapping_change(self) -> None:
        """
        Re-evaluate all handler values and visibility after a preset change,
        resetting any field values that are no longer valid.
        """
        for h in self.handlers.values():
            h.refresh_after_mapping_item_change()
        self._draw_handlers(self.getFocusId())
        self._refresh_list_row(self.container_position)

    def onAction(self, action: xbmcgui.Action) -> None:
        """
        Called by Kodi when the user performs an action; logs at debug how long the
        action took and how many locked writes it made, each up to a frame's wait.

        :param action: xbmcgui.Action object.
        """
        start = time.perf_counter()
        LockedCalls.count = 0
        self._on_action(action)
        log.debug(
            f"{self.__class__.__name__} → action {action.getId()}: "
            f"{(time.perf_counter() - start) * 1000:.1f} ms, "
            f"{LockedCalls.count} locked writes"
        )

    def _on_action(self, action: xbmcgui.Action) -> None:
        """
        Route an action to the list, a control handler or a management button.

        :param action: xbmcgui.Action object.
        """
        # A mouse click acts as Select, since the window has no onClick.
        a_id = action.getId()
        if a_id == ACTION_MOUSE_LEFT_CLICK:
            a_id = ACTION_SELECT_ITEM
        current_focus = self.getFocusId()
        prev_focus = self._prev_focus_id
        if self._page_changed and current_focus in self._handler_by_focus_id:
            self._set_page_changed(False)

        # Only host_focus records an exit target: close and let the exit router move.
        if (
            self.host
            and str(current_focus) == str(self.host_focus)
            and infolabel("Window(home).Property(host_exit_target)")
        ):
            return self._on_close()

        if (
            a_id in (ACTION_MOVE_UP, ACTION_MOVE_DOWN)
            and current_focus in self._mgmt_ids
        ):
            old = self.container_position
            new = (
                max(0, old - 1)
                if a_id == ACTION_MOVE_UP
                else min(self._list_container.size() - 1, old + 1)
            )
            self._list_container.selectItem(new)
            self._on_list_scroll(current_focus)
            return

        if current_focus == self._list_container.getId():
            if prev_focus != current_focus:
                self._refresh_ui(update_row=False, focus_id=current_focus)
            self._on_list_scroll(current_focus)
        else:
            # Kodi redraws a pressed control itself, even one a mouse click focused.
            if a_id == ACTION_SELECT_ITEM:
                for focus_id in {prev_focus, current_focus}:
                    if pressed := self._handler_by_focus_id.get(focus_id):
                        pressed.pressed()

            has_valid_selection = self.current_listitem in self.listitems

            if has_valid_selection:
                requested_focus = None
                focused_handler = self._handler_by_focus_id.get(prev_focus)
                if focused_handler:
                    focused_handler.handle_interaction(prev_focus, a_id)
                    if focused_handler.focus_target_id is not None:
                        requested_focus = focused_handler.focus_target_id
                        focused_handler.focus_target_id = None

                if requested_focus:
                    log.execute(f"Control.SetFocus({requested_focus})")
                    current_focus = requested_focus

                if a_id not in (ACTION_NAV_BACK, ACTION_PREVIOUS_MENU):
                    self._draw_handlers(current_focus)

            self._set_description(current_focus)

            # Add works on an empty list; up, down and delete need a selection.
            if a_id == ACTION_SELECT_ITEM:
                entry = next(
                    (
                        e
                        for e in self._mgmt_map.values()
                        if e["id"] == current_focus and e["btn"] is not None
                    ),
                    None,
                )
                if entry and (not entry["needs_selection"] or has_valid_selection):
                    return entry["action"]()

        if a_id in (ACTION_NAV_BACK, ACTION_PREVIOUS_MENU):
            if self.host_focus and str(current_focus) == str(self.host_focus):
                return self._on_close()
            list_id = self._list_container.getId()
            # With the list hidden (a single-list window), Back leaves from a row.
            if current_focus != list_id and self._list_container.isVisible():
                log.execute(f"Control.SetFocus({list_id})")
                # SetFocus is queued; getFocusId() still gives the row: name the list.
                self._refresh_ui(update_row=False, focus_id=list_id)
                self._prev_focus_id = list_id
                return
            if self.host_focus:
                log.execute(f"Control.SetFocus({self.host_focus})")
                self._prev_focus_id = int(self.host_focus)
                return

            return self._on_close()

        self._prev_focus_id = current_focus
        super().onAction(action)

    def _on_list_scroll(self, focus_id: int) -> None:
        """
        Handle user scrolling in the left list: the row's entry is the one drawn on it,
        and none is left after the window closes on an emptied list with a key queued.

        :param focus_id: Control that has focus, so the refresh needn't ask Kodi.
        """
        idx = self._list_container.getSelectedPosition()
        if idx < 0 or idx == self.container_position:
            return
        content_id = self._rows_shown[idx]["properties"]["content_id"]
        if content_id not in self.listitems:
            return

        self.container_position = idx
        self._update_mgmt_buttons()
        # Rows change one at a time: unflagged, a Right finding no row turns the page.
        self._set_page_changed(False)
        self.current_listitem = content_id
        self._refresh_ui(update_row=False, focus_id=focus_id)
        self._refresh_list_row(idx, moved=True)
        self._set_page_changed(True)

    def _set_page_changed(self, changed: bool) -> None:
        """
        Flag a new page for the rail's Right, which then enters the column at its
        first row, scrolled up (editor.xml); the property is written only on a change.

        :param changed: True once a new page's rows are up, False otherwise.
        """
        if changed != self._page_changed:
            self._page_changed = changed
            LockedCalls.write(
                self.setProperty, "page_changed", "true" if changed else ""
            )

    def _begin_mutation(self) -> None:
        """
        Re-sync listitems with on-disk state before any index math. Nested
        editors can mutate other mappings mid-session (delete_orphans), so
        cached runtime_index values may be stale after a bare reload.
        """
        prev_keys = list(self.listitems)
        self.runtime_manager.reload_state()
        self._build_dicts()
        if list(self.listitems) != prev_keys:
            self._refresh_list()
        if self.current_listitem and self.current_listitem in self.listitems:
            self.container_position = list(self.listitems).index(self.current_listitem)
            self._list_container.selectItem(self.container_position)
        else:
            self.current_listitem = None
            self.container_position = min(
                self.container_position, len(self.listitems) - 1
            )

    def _resync_session(self) -> None:
        """
        Adopt on-disk state after an in-process mutation: reload, rebuild, redraw.
        The list always refreshes, as deterministic ids let values change under
        identical keys. Selection survives if its entry still exists, else re-anchors.
        """
        self._begin_mutation()
        self._refresh_list()
        if self.current_listitem is None and self.listitems:
            self.container_position = 0
            self.current_listitem = next(iter(self.listitems))
        self._finalize_selection(mapping_changed=True, list_rebuilt=True)

    def _on_add(self) -> None:
        """
        Insert a new entry. Runs the governing handler's dialog (item_picker
        or add_action) before inserting, so nothing is written on cancel.
        """
        self._begin_mutation()

        if self.current_listitem:
            mk = self.listitems[self.current_listitem]["mapping"]
        else:
            mk = next(
                (ctrl["mapping"] for ctrl in self.dynamic_controls.values()),
                None,
            )
            if not mk:
                return

        governors = [
            h
            for h in self.handlers.values()
            if h.control.get("role") in ("item_picker", "add_action")
        ]
        governing = next(
            (h for h in governors if h.control.get("source_mapping") == self.mapping),
            None,
        ) or next(iter(governors), None)
        if governing is None:
            # Abort rather than insert a preset the mapping may not define.
            log.warning("_on_add: no governing handler attached; aborting")
            return

        chosen = CUSTOM_ITEM
        browse_result = None
        then_data = None

        dialog_result = governing.run_preflight_dialog()
        if dialog_result is None:
            return
        result, cfg = dialog_result

        if governing.control.get("role") == "item_picker":
            if not isinstance(result, int) or result < 0:
                return
            chosen = cfg["items"][result]

            # A picker item may chain a handler's onclick; a cancel inserts nothing.
            then_map = governing.control.get("onclick", {}).get("then", {})
            then_name = then_map.get(chosen)
            then_handler = self.handlers.get(then_name) if then_name else None
            if isinstance(then_handler, ButtonHandler):
                then_dialog = then_handler.run_preflight_dialog()
                if then_dialog is None:
                    return
                then_result, then_cfg = then_dialog
                if then_result is None:
                    return
                then_data = (then_handler, then_result, then_cfg)
        else:
            if result is None:
                return
            browse_result = result

        source_insert = self.runtime_manager.insert_position_for(
            mk,
            self.parent_filter,
            self._source_index if self.current_listitem else None,
        )

        extra = {"parent": self.parent_filter} if self.parent_filter else None
        new_entry = self.runtime_manager.insert_mapping_item(
            mk, chosen, source_insert, extra_fields=extra
        )

        new_id = new_entry["runtime_id"]

        # Select it before applying: handlers find their entry by the selection.
        self.current_listitem = new_id
        self._build_dicts()

        if browse_result is not None:
            governing.apply_result(browse_result, cfg)

        if then_data is not None:
            handler, result, handler_cfg = then_data
            handler.apply_result(result, handler_cfg)

        self._build_dicts()

        display_keys = list(self.listitems.keys())
        self.container_position = (
            display_keys.index(new_id) if new_id in display_keys else 0
        )

        self._refresh_list()
        self._finalize_selection(mapping_changed=True, list_rebuilt=True)

    def _on_delete(self) -> None:
        """
        Delete the selected entry, prune orphaned children across other
        mappings, then re-anchor selection.
        """
        self._begin_mutation()
        if not self.current_listitem:
            return

        mk = self.listitems[self.current_listitem]["mapping"]
        self.runtime_manager.delete_mapping_item(mk, self._source_index)

        for other_key in self.runtime_manager.runtime_state:
            if other_key != mk:
                self.runtime_manager.delete_orphans(other_key)

        self._build_dicts()

        if not self.listitems:
            self.current_listitem = None
            self._on_close()
            return

        if self.container_position >= len(self.listitems):
            self.container_position = len(self.listitems) - 1

        self._refresh_list()
        self.current_listitem = list(self.listitems)[self.container_position]
        self._finalize_selection(list_rebuilt=True)

    def _on_move(self, delta: int) -> None:
        """
        Move the current entry forward or backward by swapping with its neighbour.

        :param delta: Direction and distance to move (-1 = up, +1 = down).
        """
        if not self.current_listitem or self.current_listitem not in self.listitems:
            return

        self._begin_mutation()
        if not self.current_listitem:
            return

        display_keys = list(self.listitems.keys())
        old_display = self.container_position
        new_display = old_display + delta
        if new_display < 0 or new_display >= len(display_keys):
            return

        old_source = self._source_index
        new_source = self.listitems[display_keys[new_display]]["runtime_index"]

        mk = self.listitems[self.current_listitem]["mapping"]
        self.runtime_manager.swap_mapping_items(mk, old_source, new_source)
        self._build_dicts()
        self._refresh_list_row(old_display)
        self._refresh_list_row(new_display)

        self.container_position = new_display
        self.current_listitem = list(self.listitems.keys())[new_display]
        self._update_mgmt_buttons()
        self._list_container.selectItem(new_display)

    def _on_reset(self) -> None:
        """
        Reset entries to defaults after user confirmation: under ``controls`` or
        ``item`` only the shown rows' fields, under parent_filter that parent's
        entries, otherwise the whole mapping.
        """
        confirmed = xbmcgui.Dialog().yesno(
            ADDON.getLocalizedString(32833), ADDON.getLocalizedString(32834)
        )
        if not confirmed:
            return

        self._begin_mutation()

        if self.current_listitem and self.current_listitem in self.listitems:
            mk = self.listitems[self.current_listitem]["mapping"]
        else:
            mk = next(
                (ctrl["mapping"] for ctrl in self.dynamic_controls.values()),
                None,
            )
            if not mk:
                return

        if self.controls or self.item:
            # A window over part of an entry resets only the fields it shows, and a
            # preset keeps its value: only its overrides go.
            for item in self.listitems.values():
                fields = tuple(
                    f
                    for ctrl in self.dynamic_controls.values()
                    if (f := ctrl.get("field"))
                    and not self.runtime_manager.configs.preset(
                        mk,
                        self.runtime_manager.field_template(
                            mk, item["mapping_item"], f
                        ),
                    )[0]
                )
                self.runtime_manager.update_runtime_settings(
                    mk, item["runtime_index"], {}, unset=fields
                )
        elif self.parent_filter:
            parent_item = self.runtime_manager.mapping_item_for_runtime_id(
                self.parent_filter
            )
            # Delete from the end, as each removal shifts later indices left.
            for item in sorted(
                self.listitems.values(),
                key=lambda i: i["runtime_index"],
                reverse=True,
            ):
                self.runtime_manager.delete_mapping_item(mk, item["runtime_index"])
            for mi in self.runtime_manager.default_children(mk, parent_item):
                self.runtime_manager.insert_mapping_item(
                    mk, mi, extra_fields={"parent": self.parent_filter}
                )
        else:
            self.runtime_manager.reset_runtime_state_for(mk)

        self._build_dicts()
        if not self.listitems:
            self.current_listitem = None
            self._on_close()
            return

        self._refresh_list()
        self.container_position = 0
        self.current_listitem = next(iter(self.listitems))
        self._finalize_selection(mapping_changed=True, list_rebuilt=True)

    def _on_remove_override(self) -> None:
        """
        Remove the selected own row after confirmation, or every one listed when there
        are several and that is chosen; the window closes once none is left.
        """
        if self.current_listitem not in self.listitems:
            return
        label = self._rows_shown[self.container_position]["label"]
        text = (
            ADDON.getLocalizedString(32861),
            ADDON.getLocalizedString(32862).format(label=label),
        )
        if len(self.listitems) == 1:
            if xbmcgui.Dialog().yesno(*text):
                self._on_delete()
            return
        # 1 is Yes, 2 the third button.
        choice = xbmcgui.Dialog().yesnocustom(
            *text, customlabel=ADDON.getLocalizedString(32863)
        )
        if choice == 1:
            self._on_delete()
        elif choice == 2:
            self._begin_mutation()
            # Delete from the end, as each removal shifts later indices left.
            for item in reversed(self.listitems.values()):
                self.runtime_manager.delete_mapping_item(
                    item["mapping"], item["runtime_index"]
                )
            self.listitems = {}
            self.current_listitem = None
            self._on_close()

    def _on_close(self) -> None:
        """
        Close the modal.
        Rebuild logic runs in dynamic_settings_window after doModal() returns.
        """
        self.close()

    def release(self) -> None:
        """
        Drops what the window holds, which refers back to it: Kodi 22 can't free such a
        loop, and works on a closed window every frame until it goes.
        """
        vars(self).clear()

    def _finalize_selection(
        self, mapping_changed: bool = False, list_rebuilt: bool = False
    ) -> None:
        """
        Common tail after any structural change: reselect → optional
        mapping_item_changed → UI refresh. Caller must handle the state write,
        ``_build_dicts``, position/current_listitem, and list rebuild.

        :param mapping_changed: True if the entry's preset changed.
        :param list_rebuilt: True if the caller already called ``_refresh_list``.
        """
        if self.listitems:
            self._list_container.selectItem(self.container_position)

        if mapping_changed:
            # The picker calls this too, so it renders as a unit; the repeat is cheap.
            self._refresh_handlers_after_mapping_change()

        self._update_mgmt_buttons()
        self._refresh_ui(update_row=not list_rebuilt)

    def _seed_metadata(self) -> None:
        """
        Rebuild the current runtime entry for its newly-picked preset.
        Preserves runtime_id and parent; everything else regenerates
        from metadata + config_field defaults (same path as insert).
        """
        item = self.listitems.get(self.current_listitem)
        if not item:
            return
        mk = item["mapping"]
        idx = self._source_index
        existing = self.runtime_manager.runtime_state.get(mk, [])
        if not 0 <= idx < len(existing):
            return
        new_preset = existing[idx]["mapping_item"]
        preserve = {
            "runtime_id": existing[idx]["runtime_id"],
            **(
                {"parent": existing[idx]["parent"]} if "parent" in existing[idx] else {}
            ),
        }
        rebuilt = self.runtime_manager.rebuild_mapping_item(
            mk, new_preset, idx, preserve=preserve
        )
        if rebuilt is None:
            log.debug(f"_seed_metadata: rebuild failed for {mk}[{idx}]={new_preset}")
