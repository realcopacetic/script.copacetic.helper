# author: realcopacetic

"""
Handlers behind the dynamic editor's skin controls (buttons, cycles, edits,
radio buttons, sliders): they read and write runtime settings and redraw their
controls. Built by control_factory.py.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from xbmcgui import (
    ACTION_MOVE_DOWN,
    ACTION_MOVE_LEFT,
    ACTION_MOVE_RIGHT,
    ACTION_MOVE_UP,
    ACTION_NAV_BACK,
    ACTION_PREVIOUS_MENU,
    ACTION_SELECT_ITEM,
)

from resources.lib.builders.logic import RuleEngine
from resources.lib.builders.runtime import allowed_value
from resources.lib.library.favourites import split_exec
from resources.lib.shared import logger as log
from resources.lib.shared.utilities import infolabel
from resources.lib.windows import onclick_actions

if TYPE_CHECKING:
    from resources.lib.builders.runtime import RuntimeStateManager


class LockedCalls:
    """
    GUI writes that take Kodi's GUI lock, each waiting for the main thread's
    once-a-frame window for Python (Application.cpp:1849-1862), and the editor's
    served ring (its Home property): counted for the editor's timing log.
    """

    count = 0

    @classmethod
    def write(cls, setter: Callable, *args: object, **kwargs: object) -> None:
        """
        Make one locked write and count it.

        :param setter: Bound xbmcgui setter.
        :param args: Its positional arguments.
        :param kwargs: Its keyword arguments.
        """
        cls.count += 1
        setter(*args, **kwargs)


class BaseControlHandler:
    """
    Base handler class for dynamic Kodi skin controls.
    Manages visibility, config references, and dynamic linking.
    """

    # Value controls set this to run an onclick ('confirm' before their write, any other
    # after); buttons run theirs in _on_interact.
    _onclick_capable = False
    _needs_link = False
    _updates_labels = True
    ACCEPTED_ACTIONS = (ACTION_SELECT_ITEM,)

    def __init__(
        self, control: dict, instance: object, runtime_manager: RuntimeStateManager
    ) -> None:
        """
        Initialise the handler with its control definition, GUI instance,
        and runtime state manager reference.

        :param control: Dictionary defining control from JSON.
        :param instance: Kodi GUI control instance. Type depends on control type.
        :param runtime_manager: Runtime state manager for reading/writing values.
        """
        self.control = control
        self.instance = instance
        self.runtime_manager = runtime_manager
        self.rule_engine = RuleEngine()

        self.mapping_key = control["mapping"]
        self.description = control.get("description")
        self.field = control.get("field")
        mapping_def = runtime_manager.mappings.get(self.mapping_key, {})
        self.placeholders = mapping_def.get("placeholders", {})
        self._link_data_cache = None
        self._link_cache_key = None
        self.is_dynamic_linked = mapping_def.get("mode") == "dynamic" and bool(
            self.field
        )
        self.focus_target_id = None
        # Set by DynamicEditor.onInit.
        self.parent = None
        # Each GUI write waits for the once-a-frame slot, so the last values written are
        # kept to skip repeats; the editor reads shown.
        self.shown = None
        self._enabled_by_id = {}
        self._labels_by_id = {}

    @property
    def config_field_template(self) -> str | None:
        """Template governing this control's field for the focused entry."""
        if not self.is_dynamic_linked:
            return None
        try:
            item = self.runtime_manager.get_runtime_setting(
                self.mapping_key, self.source_index, "mapping_item"
            )
        except (IndexError, KeyError):
            item = None
        return self.runtime_manager.field_template(self.mapping_key, item, self.field)

    @property
    def current_listitem(self) -> str | None:
        """Selected listitem id, read from the parent editor."""
        return self.parent.current_listitem

    @property
    def source_index(self) -> int:
        """Source index of the selected entry, read from the parent editor."""
        return self.parent._source_index

    @property
    def focus_ids(self) -> set[int]:
        """
        Control IDs that this handler responds to.

        :return: Set of Kodi control IDs.
        """
        return {self.instance.getId()}

    @property
    def focusable(self) -> bool:
        """Whether focus can land here: shown, not a label, with an enabled id."""
        return (
            self.control["control_type"] != "label"
            and bool(self.shown)
            and any(self._enabled_by_id.get(i, True) for i in self.focus_ids)
        )

    def _active_link(self) -> dict:
        """
        Binding for the focused listitem, cached per (selection, state
        version) so it self-invalidates on focus change or state write.

        :return: Matching binding dictionary, or empty dict.
        """
        key = (self.current_listitem, self.runtime_manager.state_version)
        if self._link_cache_key == key and self._link_data_cache is not None:
            return self._link_data_cache
        self._link_cache_key = key

        if self.is_dynamic_linked and self.config_field_template:
            sub_map = self.runtime_manager.entry_substitutions(
                self.mapping_key, self.source_index
            )
            if sub_map:
                try:
                    cfg_key = self.config_field_template.format(**sub_map)
                    cfg_data = self.runtime_manager.configs.resolve(
                        self.mapping_key, self.config_field_template, sub_map
                    )
                except KeyError as e:
                    log.debug(f"Failed to resolve dynamic link: {e}")
                else:
                    self._link_data_cache = {
                        "linked_config": cfg_key,
                        "config": cfg_data,
                    }
                    return self._link_data_cache

        self._link_data_cache = {}
        return self._link_data_cache

    def _coerce_to_allowed(self) -> str | None:
        """
        Snap the stored value to the cfg default (or first allowed item if
        no default) when the current value isn't in the allowed list.

        :return: The valid value after coercion, or None if no items.
        """
        allowed = self._allowed_items()
        if not allowed:
            return None
        current = self._get_setting_value()
        link = self._active_link()
        if allowed_value(current, {**link.get("config", {}), "items": allowed}):
            return current
        default_val = (
            link["config"].get("default", allowed[0])
            if link.get("linked_config")
            else allowed[0]
        )
        self._set_setting_value(default_val)
        return default_val

    def _allowed_items(self) -> list[str]:
        """
        Return the list of values this control may choose from.

        :return: List of approved string values.
        """
        link = self._active_link()
        cfg = link.get("linked_config")
        return (
            link["config"].get("items", [])
            if cfg
            else (
                []
                if self.field and not self.config_field_template
                else self.runtime_manager.mappings.get(self.control["mapping"], {}).get(
                    "items", []
                )
            )
        )

    def _get_setting_value(self) -> str | None:
        """
        Return the current value for this control at the given list index.
        Checks the linked config first, then the entry field directly.

        :return: The current setting or mapping_item value, or None.
        """
        if self.source_index is None or self.source_index < 0:
            return None

        link = self._active_link()
        if link.get("linked_config"):
            default = link["config"].get("default", "")
            try:
                return self.runtime_manager.get_runtime_setting(
                    self.mapping_key, self.source_index, self.field
                )
            except (IndexError, KeyError):
                return default

        try:
            return self.runtime_manager.get_runtime_setting(
                self.mapping_key, self.source_index, self.field or "mapping_item"
            )
        except (IndexError, KeyError):
            # Every entry is seeded, so a miss is a bad index: no default_order guess.
            return None

    def _set_setting_value(self, value: str) -> None:
        """
        Set a new value for this control at the given list index.

        :param value: The new value to store.
        """
        if self._get_setting_value() == value:
            return
        # A linked config always has a field, so one write serves both.
        self.runtime_manager.update_runtime_setting(
            self.mapping_key,
            self.source_index,
            self.field or "mapping_item",
            value,
        )

    def _preset_key(self) -> str | None:
        """
        Mapping_item used for metadata lookup; falls back to current value
        when field has no runtime entry.

        :return: Mapping_item string or current value.
        """
        current = self._get_setting_value()
        if not self.field:
            return current
        try:
            return self.runtime_manager.get_runtime_setting(
                self.mapping_key, self.source_index, "mapping_item"
            )
        except (IndexError, KeyError):
            return current

    def _overridden(self) -> bool:
        """Whether the entry stores an override of a field this control presets."""
        if not (template := self.config_field_template):
            return False
        preset_fields = self.runtime_manager.configs.preset(self.mapping_key, template)[
            0
        ]
        stored = self.runtime_manager.runtime_state[self.mapping_key][self.source_index]
        return any(f in stored for f in preset_fields)

    def _raw_labels(self) -> tuple[str, str]:
        """
        Resolve raw label and label2 strings before token substitution.

        :return: ``(raw_label, raw_label2)`` tuple.
        """
        link = self._active_link()
        current = self._get_setting_value()
        raw_label = link.get("label") or self.control.get("label", "")

        if self.control.get("label2") is not None:
            return raw_label, self.control["label2"]
        if "label2" in link:
            return raw_label, link["label2"]

        if not self.field and not self.control.get("role"):
            return raw_label, ""
        if self._overridden():
            return (
                raw_label,
                self.runtime_manager.configs.preset(
                    self.mapping_key, self.config_field_template
                )[1],
            )

        cfg_labels = link.get("config", {}).get("labels", {})
        separator = link.get("config", {}).get("separator")
        if separator and current and separator in current:
            labels = (
                cfg_labels.get(value, value) for value in current.split(separator)
            )
            return raw_label, ", ".join(labels)
        meta = (
            self.runtime_manager.mappings[self.mapping_key]
            .get("metadata", {})
            .get(self._preset_key(), {})
        )
        # Only a config's items resolve {tokens}: a folder named {2020} shows as is.
        value = (
            current
            if link.get("linked_config") or not current
            else self.runtime_manager.literal(current)
        )
        raw_label2 = (
            cfg_labels.get(current)
            or (value if self.field else None)
            or meta.get(self.field or "label")
            or current
            or ""
        )
        return raw_label, raw_label2

    def set_instance_labels(
        self,
        instance: object | None = None,
        label_color: str | None = None,
        label2_color: str | None = None,
    ) -> None:
        """
        Update the label and label2 on a control instance, skipping an unchanged pair.

        :param instance: Target control instance; defaults to ``self.instance``.
        :param label_color: Optional colour wrap for label (palette name or hex).
        :param label2_color: Optional colour wrap for label2 (palette name or hex).
        """
        if instance is None:
            instance = self.instance

        raw_label, raw_label2 = self._raw_labels()
        label = self.runtime_manager.format_metadata(
            self.mapping_key, self.source_index, raw_label, localize=True
        )
        label2 = self.runtime_manager.format_metadata(
            self.mapping_key, self.source_index, raw_label2, localize=True
        )
        if label_color:
            label = f"[COLOR {label_color}]{label}[/COLOR]"
        if label2_color:
            label2 = f"[COLOR {label2_color}]{label2}[/COLOR]"

        labels = (label or " ", label2 or " ")
        if self._labels_by_id.get(instance.getId()) != labels:
            self._labels_by_id[instance.getId()] = labels
            LockedCalls.write(instance.setLabel, label=labels[0], label2=labels[1])

    def set_enabled(self, enabled: bool, instance: object | None = None) -> None:
        """
        Enable or disable a control instance, skipping a write that changes nothing.

        :param enabled: Target enabled state.
        :param instance: Target control instance; defaults to ``self.instance``.
        """
        if instance is None:
            instance = self.instance
        if self._enabled_by_id.get(instance.getId()) != enabled:
            self._enabled_by_id[instance.getId()] = enabled
            LockedCalls.write(instance.setEnabled, enabled)

    def update_value(self) -> None:
        """Hook: sync the control instance to the selected entry's value."""

    def pressed(self) -> None:
        """Hook: a Select reached this control, which Kodi may have redrawn itself."""

    def update_labels(self, focused_control_id: int) -> None:
        """
        Write the control's labels for the selected entry where they changed.

        :param focused_control_id: GUI control ID that has current focus.
        """
        if self._updates_labels:
            self.set_instance_labels()

    def evaluate_visibility(self) -> bool:
        """
        Whether the control's visible condition holds for the selected entry; writes
        nothing, so the editor can make every row's change in one burst.

        :return: True when the control should show.
        """
        link = self._active_link()
        raw_condition = link.get("visible") or self.control.get("visible", "")
        visible_condition = self.runtime_manager.format_metadata(
            self.mapping_key, self.source_index, raw_condition
        )
        return (
            self.rule_engine.evaluate(visible_condition, runtime=True)
            if visible_condition
            else True
        )

    def write_visibility(self, visible: bool) -> None:
        """
        Show or hide the control: the editor calls it only for a change.

        :param visible: Visibility from ``evaluate_visibility``.
        """
        self.shown = visible
        LockedCalls.write(self.instance.setVisible, visible)

    def handle_interaction(self, focused_control_id: int, a_id: int) -> None:
        """
        Guarded dispatch: runs ``_on_interact`` when this control is the
        action's target, the action is accepted, and any required link resolves.

        :param focused_control_id: ID of the control the action applied to.
        :param a_id: Kodi action ID.
        """
        if (
            focused_control_id not in self.focus_ids
            or a_id not in self.ACCEPTED_ACTIONS
            or not self._link_ok()
        ):
            return
        onclick = self.control.get("onclick")
        if onclick and self._onclick_capable and a_id == ACTION_SELECT_ITEM:
            return self._interact_with_onclick(focused_control_id, a_id, onclick)
        self._on_interact(focused_control_id, a_id)

    def _interact_with_onclick(
        self, focused_control_id: int, a_id: int, onclick: dict
    ) -> None:
        """
        Run a value control's onclick around its intrinsic write.
        'confirm' precedes the write and can cancel it; other types run after.

        :param focused_control_id: ID of the focused control.
        :param a_id: Kodi action ID.
        :param onclick: Raw onclick definition from the control JSON.
        """
        if str(onclick.get("type", "")).lower() != "confirm":
            self._on_interact(focused_control_id, a_id)
            return self._run_action_list([onclick])

        raw = onclick.get("condition", "")
        if raw and not self.rule_engine.evaluate(
            self.runtime_manager.format_metadata(
                self.mapping_key, self.source_index, raw
            ),
            runtime=True,
        ):
            return self._on_interact(focused_control_id, a_id)

        if self._yesno(onclick):
            self._on_interact(focused_control_id, a_id)
            self._run_action_list(onclick.get("yes", []))
        else:
            self._run_action_list(onclick.get("no", []))
        # Kodi flips a radiobutton before Python runs: redraw if a confirm is cancelled.
        self.parent._refresh_ui()

    def _yesno(self, question: dict) -> bool:
        """
        Ask a yes/no question written in the control's JSON.

        :param question: Its ``heading`` and ``message``.
        :return: True for yes.
        """
        from xbmcgui import Dialog

        texts = (
            self.runtime_manager.format_metadata(
                self.mapping_key,
                self.source_index,
                question.get(key, ""),
                localize=True,
            )
            for key in ("heading", "message")
        )
        return Dialog().yesno(*texts)

    def _run_action_list(self, actions: list | None) -> None:
        """
        Run onclick entries through the standard dispatch, for effect only.
        Dialog results are discarded — these are side effects, not writes.

        :param actions: List of onclick dicts (full onclick vocabulary).
        """
        ran_runtime_script = False
        for entry in actions or []:
            if not isinstance(entry, dict):
                continue
            action_type = str(entry.get("type", "custom")).lower()
            ran_runtime_script = ran_runtime_script or action_type == "runtime_script"
            cfg = {
                **entry,
                "heading": entry.get("heading", ""),
                "action": self.runtime_manager.format_metadata(
                    self.mapping_key, self.source_index, entry.get("action", "")
                ),
            }
            ButtonHandler.ACTIONS.get(action_type, onclick_actions.custom)(cfg)
        if ran_runtime_script:
            self.parent._resync_session()

    def _link_ok(self) -> bool:
        """
        Whether the active link satisfies this control's requirements.

        :return: True when interaction may proceed.
        """
        if self._needs_link:
            return bool(self._active_link())
        return not self.config_field_template or bool(self._active_link())

    def _on_interact(self, focused_control_id: int, a_id: int) -> None:
        """Hook: perform the control's action. Overridden per control type."""

    def refresh_after_mapping_item_change(self) -> None:
        """
        Snap the field to a valid value if filtering invalidated the current one,
        then sync the control to it; the editor writes labels and visibility after.
        """
        if self.field:
            self._coerce_to_allowed()
        self.update_value()

    def request_focus_change(self, target_id: int) -> None:
        """
        Request that the editor change focus to a different control.

        :param target_id: Kodi control ID to receive focus.
        """
        self.focus_target_id = target_id


class ButtonHandler(BaseControlHandler):
    """
    Routes control onclick configs to the matching onclick_actions function.
    """

    ACTIONS = {
        "select": onclick_actions.select,
        "multiselect": onclick_actions.multiselect,
        "browse": onclick_actions.browse,
        "browse_single": onclick_actions.browse_single,
        "browse_multiple": onclick_actions.browse_multiple,
        "browse_content": onclick_actions.browse_content,
        "browse_folders": onclick_actions.browse_folders,
        "browse_image": onclick_actions.browse_image,
        "colorpicker": onclick_actions.colorpicker,
        "input": onclick_actions.input,
        "numeric": onclick_actions.numeric,
        "custom": onclick_actions.custom,
        "runtime_script": onclick_actions.runtime_script,
    }

    def _build_cfg(self, onclick: dict) -> dict:
        """
        Build the flat config dict for onclick_actions, merging core
        and optional keys with resolved items and display labels.

        :param onclick: Raw onclick definition from the control JSON.
        :return: Merged config dict ready for an onclick_actions function.
        """
        optional = (
            "browseType",
            "shares",
            "mask",
            "useThumbs",
            "treatAsFolder",
            "default",
            "clearable",
            "enableMultiple",
            "autoclose",
            "preselect",
            "useDetails",
            "mode",
            "pictures",
            "pvr",
            "depth",
            "db_paths",
            "sibling_fields",
            "result_field",
            "folder",
            "kwargs",
            "empty",
            "hide_playlists",
            "shortcuts",
        )

        items = onclick.get("items") or self._allowed_items()
        if multiple := onclick.get("type", "").lower() == "multiselect":
            items = [item for item in items if item != onclick.get("empty")]
        link = self._active_link()
        cfg_labels = link.get("config", {}).get("labels", {})

        raw_labels = [
            cfg_labels.get(item)
            or self.runtime_manager.mappings[self.mapping_key]
            .get("metadata", {})
            .get(item, {})
            .get("label")
            or item.replace("_", " ").title()
            for item in items
        ]
        display_items = [
            infolabel(lbl) if isinstance(lbl, str) and "$" in lbl else lbl
            for lbl in raw_labels
        ]
        current_value = self._get_setting_value()
        separator = link.get("config", {}).get("separator", "|")
        if multiple:
            chosen = (current_value or "").split(separator)
            preselect = [i for i, item in enumerate(items) if item in chosen]
        else:
            try:
                preselect = items.index(current_value)
            except ValueError:
                preselect = 0

        return {
            "current": current_value,
            "heading": onclick.get("heading", ""),
            "action": self.runtime_manager.format_metadata(
                self.mapping_key, self.source_index, onclick.get("action", "")
            ),
            "items": items,
            "display_items": display_items,
            "preselect": preselect,
            "separator": separator,
            **{k: onclick[k] for k in optional if k in onclick},
        }

    def run_preflight_dialog(self) -> tuple[object, dict] | None:
        """
        Run this handler's onclick dialog without applying the result.

        :return: Tuple of ``(result, cfg)`` or None if no onclick defined.
        """
        onclick = self.control.get("onclick")
        if not onclick:
            return None

        cfg = self._build_cfg(onclick)
        action_type = onclick.get("type", "custom").lower()
        action_type = {
            "browsesingle": "browse_single",
            "browsemultiple": "browse_multiple",
            "browseimage": "browse_image",
        }.get(action_type, action_type)

        result = self.ACTIONS.get(action_type, onclick_actions.custom)(cfg)
        return result, cfg

    def apply_result(self, result: object, cfg: dict) -> object | None:
        """
        Write a dialog result to runtime state — siblings and main value.
        Separated from handle_interaction so ``_on_add`` can apply
        pre-flight results to a newly inserted entry.

        :param result: Raw dialog return value.
        :param cfg: Config dict from ``_build_cfg``.
        :return: The resolved value that was written, or None.
        """
        if isinstance(result, dict) and "path" in result:
            picked = result.get(cfg.get("result_field", "path"), result["path"])
            meta = (
                self.runtime_manager.mappings[self.mapping_key]
                .get("metadata", {})
                .get(self._preset_key(), {})
            )
            own = meta.get(self.field)
            # Re-picking the entry's own target keeps what its metadata gives
            # where the pick has nothing (a built-in's visible condition).
            repick = own is not None and split_exec(own) == split_exec(picked)
            sibling_updates, unset = {}, []
            for result_key, control_name in cfg.get("sibling_fields", {}).items():
                if result_key not in result:
                    continue
                sibling_cfg = self.parent.dynamic_controls.get(control_name, {})
                runtime_field = sibling_cfg.get("field", control_name)
                if result[result_key] is None or (
                    repick and not result[result_key] and meta.get(runtime_field)
                ):
                    unset.append(runtime_field)
                else:
                    sibling_updates[runtime_field] = result[result_key]

            if sibling_updates or unset:
                self.runtime_manager.update_runtime_settings(
                    self.mapping_key, self.source_index, sibling_updates, tuple(unset)
                )

            result = picked

        if result is not None:
            self._set_setting_value(result)

        return result

    def _on_interact(self, focused_control_id: int, a_id: int) -> None:
        """
        Dispatches the onclick action when the button is activated.

        :param focused_control_id: ID of the focused control.
        :param a_id: Kodi action ID.
        """
        preflight = self.run_preflight_dialog()
        if preflight is None:
            return

        # Script actions change runtime state in-process: resync, don't apply a value.
        onclick_type = str((self.control.get("onclick") or {}).get("type", ""))
        if onclick_type.lower() == "runtime_script":
            self.parent._resync_session()
            return

        result, cfg = preflight
        if isinstance(result, int):
            if result < 0:
                return
            items = cfg["items"]
            if 0 <= result < len(items):
                result = items[result]
        elif isinstance(result, list) and onclick_type.lower() == "multiselect":
            chosen = (cfg["items"][i] for i in result)
            result = cfg["separator"].join(chosen) or cfg.get("empty", "")

        if result is not None:
            if self.control.get("role") == "item_picker":
                try:
                    current = self.runtime_manager.get_runtime_setting(
                        self.mapping_key, self.source_index, "mapping_item"
                    )
                    if current == result:
                        return
                except (IndexError, KeyError):
                    pass

            self.apply_result(result, cfg)
            if self.control.get("role") == "item_picker":
                self.parent._seed_metadata()
                self.parent._build_dicts()
                self.parent._refresh_handlers_after_mapping_change()
            else:
                self.parent._build_dicts()
                self.parent._refresh_ui()


class CycleHandler(BaseControlHandler):
    """
    A button that cycles through allowed values on select, its label2 the current one.
    Each press moves to the next, wrapping round at the end; one named by the
    control's ``ask`` is offered in a yes/no dialog first, and a no passes over it.
    """

    _onclick_capable = True
    _needs_link = True

    def _on_interact(self, focused_control_id: int, a_id: int) -> None:
        """
        Advances to the next allowed value on select.

        :param focused_control_id: ID of currently focused control.
        :param a_id: Kodi action ID.
        """
        values = self._allowed_items()
        if not values:
            return

        current = self._get_setting_value()
        if self._overridden():
            # From Custom, the first press goes back to the preset itself.
            self.runtime_manager.update_runtime_setting(
                self.mapping_key, self.source_index, self.field, current
            )
            return self.parent._refresh_ui()
        try:
            idx = values.index(current)
        except ValueError:
            idx = -1

        following = values[idx + 1 :] + values[: idx + 1]
        ask = self.control.get("ask", {})
        if following[0] == ask.get("value") and not self._yesno(ask):
            following.pop(0)
        self._set_setting_value(following[0])
        self.parent._refresh_ui()

    def update_value(self) -> None:
        """Snap to an allowed value, then update enabled state."""
        super().update_value()
        self._coerce_to_allowed()
        self.set_enabled(len(self._allowed_items()) > 1)


class EditHandler(BaseControlHandler):
    """
    Handles inline edit controls. The label field is used as hint text and keyboard
    heading via setLabel(). Saves on keyboard close or when the user navigates away.
    """

    ACCEPTED_ACTIONS = (
        ACTION_SELECT_ITEM,
        ACTION_MOVE_UP,
        ACTION_MOVE_DOWN,
        ACTION_MOVE_LEFT,
        ACTION_MOVE_RIGHT,
        ACTION_NAV_BACK,
        ACTION_PREVIOUS_MENU,
    )

    def __init__(
        self, control: dict, instance: object, runtime_manager: RuntimeStateManager
    ) -> None:
        """
        Initialise the edit handler with a cached-text guard for save dedup.

        :param control: Control definition.
        :param instance: Kodi edit control instance.
        :param runtime_manager: Runtime state manager.
        """
        super().__init__(control, instance, runtime_manager)
        self._cached_text = ""

    def _on_interact(self, focused_control_id: int, a_id: int) -> None:
        """
        Reads the edit control's text after the keyboard closes and persists it.

        :param focused_control_id: ID of the focused control.
        :param a_id: Kodi action ID.
        """
        # Compare before filtering, so leaving an unchanged field doesn't rewrite it.
        text = self.instance.getText()
        value = text.strip()
        if value != self._cached_text:
            if self.control.get("plain_text"):
                value = "".join(c for c in value if c.isalnum() or c == " ").strip()
            self._cached_text = value
            self._set_setting_value(value)
            self.parent._build_dicts()
            self.parent._refresh_list_row(self.parent.container_position)
        if value != text:
            self.instance.setText(value)

    def update_value(self) -> None:
        """Reflect the effective value: stored, else the metadata fallback."""
        super().update_value()
        current = self._get_setting_value()
        if current:
            raw = self.runtime_manager.literal(current)
        else:
            raw = f"{{{self.field}}}" if self.field else ""
        display = (
            self.runtime_manager.format_metadata(
                self.mapping_key, self.source_index, raw, localize=True
            )
            if raw
            else ""
        )
        # An unresolved fallback comes back as its own token, so show nothing.
        if not current and display == raw:
            display = ""
        if display != self._cached_text:
            self._cached_text = display
            self.instance.setText(display)


class RadioButtonHandler(BaseControlHandler):
    """
    Handles interactions and updates for radiobutton controls.
    """

    _onclick_capable = True
    _needs_link = True

    def __init__(
        self, control: dict, instance: object, runtime_manager: RuntimeStateManager
    ) -> None:
        """
        Initialise the radio handler with no drawn state known yet.

        :param control: Control definition.
        :param instance: Kodi radiobutton control instance.
        :param runtime_manager: Runtime state manager.
        """
        super().__init__(control, instance, runtime_manager)
        self._selected = None

    def pressed(self) -> None:
        """
        Forget the drawn state: Kodi flips it on the press before Python runs, so the
        refresh after sets it again from what is stored (a cancelled confirm).
        """
        self._selected = None

    def _on_interact(self, focused_control_id: int, a_id: int) -> None:
        """
        Toggles the boolean setting if user selects the radiobutton.

        :param focused_control_id: ID of currently focused control.
        :param a_id: Kodi action ID.
        """
        values = self._allowed_items()
        if len(values) < 2:
            return

        new_value = values[0] if self.instance.isSelected() else values[1]
        self._set_setting_value(new_value)
        self.parent._refresh_ui()

    def update_value(self) -> None:
        """Updates the selected state and enabled status of the radio control."""
        super().update_value()
        allowed = self._allowed_items()
        current = self._coerce_to_allowed()
        # The first item is "on", as in _on_interact; one item shows its own value.
        on_value = allowed[0] if len(allowed) > 1 else "true"
        if (selected := current == on_value) != self._selected:
            self._selected = selected
            LockedCalls.write(self.instance.setSelected, selected)
        self.set_enabled(len(allowed) > 1)


class SliderHandler(BaseControlHandler):
    """
    Handles slider controls mapped to a multi-option config.
    """

    _updates_labels = False
    ACCEPTED_ACTIONS = (ACTION_MOVE_LEFT, ACTION_MOVE_RIGHT)
    _needs_link = True

    def __init__(
        self, control: dict, instance: object, runtime_manager: RuntimeStateManager
    ) -> None:
        """
        Initialise the slider handler with a default-disabled enable flag.

        :param control: Control definition.
        :param instance: Kodi slider control instance.
        :param runtime_manager: Runtime state manager.
        """
        super().__init__(control, instance, runtime_manager)
        self._enabled = False
        self._stepping = False

    def _on_interact(self, focused_control_id: int, a_id: int) -> None:
        """
        Updates the stored value when the user interacts with the slider.

        :param focused_control_id: ID of currently focused control.
        :param a_id: Kodi action ID.
        """
        values = self._allowed_items()
        idx = self.instance.getInt()
        if 0 <= idx < len(values):
            self._set_setting_value(values[idx])
            # Kodi has moved the slider already: a second set undoes a held key's step.
            self._stepping = True
            try:
                self.parent._refresh_ui()
            finally:
                self._stepping = False

    def update_value(self) -> None:
        """Snap to an allowed value, then update slider index and enabled state."""
        super().update_value()

        if not self._active_link().get("linked_config"):
            return

        current = self._coerce_to_allowed()
        values = self._allowed_items()
        idx = values.index(current) if current in values else 0
        if not self._stepping:
            self.instance.setInt(idx, 0, 1, max(len(values) - 1, 0))
        enabled = len(values) > 1
        self.set_enabled(enabled)
        self._enabled = enabled


class SliderExHandler(SliderHandler):
    """
    Composite slider + button control.  Select left/right on the slider,
    or press select to flip focus between slider and its label-button.
    """

    ACCEPTED_ACTIONS = (ACTION_SELECT_ITEM, ACTION_MOVE_LEFT, ACTION_MOVE_RIGHT)

    def __init__(
        self,
        control: dict,
        slider_instance: object,
        button_instance: object,
        runtime_manager: RuntimeStateManager,
    ) -> None:
        """
        Wire up the slider and its companion label-button.

        :param control: Control definition.
        :param slider_instance: Main slider control instance.
        :param button_instance: Associated label button control.
        :param runtime_manager: Runtime state manager.
        """
        super().__init__(control, slider_instance, runtime_manager)
        self.button_instance = button_instance
        self.button_id = button_instance.getId()

    @property
    def focus_ids(self) -> set[int]:
        """
        Control IDs for both the slider and its companion button.

        :return: Set containing slider and button control IDs.
        """
        return {self.instance.getId(), self.button_id}

    def _on_interact(self, focused_control_id: int, a_id: int) -> None:
        """
        Handles focus toggle or delegates to slider handler based on action.

        :param focused_control_id: ID of currently focused control.
        :param a_id: Kodi action ID.
        """
        if a_id == ACTION_SELECT_ITEM:
            if focused_control_id == self.button_id:
                self.request_focus_change(self.instance.getId())
            else:
                # A mouse click (read as Select) has already moved the slider: keep it.
                super()._on_interact(focused_control_id, a_id)
                self.request_focus_change(self.button_instance.getId())
            return
        if focused_control_id == self.instance.getId():
            super()._on_interact(focused_control_id, a_id)

    def update_value(self) -> None:
        """Passes slider update from parent class then enables/disables button accordingly."""
        super().update_value()
        self.set_enabled(self._enabled, self.button_instance)

    def update_labels(self, focused_control_id: int) -> None:
        """
        Update the button's label/label2, in the focused colours while the slider
        has focus.

        :param focused_control_id: GUI control ID that has current focus.
        """
        slider_focused = focused_control_id == self.instance.getId()
        colors = self.parent._colors
        self.set_instance_labels(
            instance=self.button_instance,
            label_color=colors.get("focused") if slider_focused else None,
            label2_color=(
                colors.get("focused") if slider_focused else colors.get("unfocused")
            ),
        )
