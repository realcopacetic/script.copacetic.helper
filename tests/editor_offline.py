"""
Offline checks for the settings editor's runtime edges, with Kodi stubbed: a parent
entry added or switched to an item with default children in a seed_with_parent
mapping gets them once (a group widget's first tab), a reset restores them, and
removing a parent removes its children's children too (a menu item's widgets' tabs);
a browse result's empty visible, where the control maps it, clears a built-in entry's
own condition when the entry is pointed elsewhere, and a pick of its own target
(Quit for Quit()) keeps it, as the include builder writes the item;
a new rail page is flagged for the rail's Right only once its rows are up, and
cleared at a row, and a page with no row to focus is locked for it; a mouse click
acts as Select, and a click on a sliderex's slider keeps the value it moved to
before focus flips to the button; Back from a row closes a window whose skin hides
the list, and otherwise refreshes its controls for the list (a sliderex's button
loses its focused colours) when a row is selected, and Back or Previous Menu on an
edit row saves what was typed; a slider step isn't put back by the refresh it
triggers, a move not stored is; a move sends the ring the skin passed (ring) once,
in the editor's own window, a changed row too, and no
editor without it rings; the rows a refresh shows or hides are written in one burst
inside page_turning with the labels, cleared even if a label fails, and a refresh
that changes no row's visibility writes no flag, as evaluating one writes nothing;
a row, a radio's state, a management button, an edit's text and the description
aren't written again unchanged (a Select forgets a radio's state, whether focus was
on it or came with the press), an edit shows what it saved, and entry substitutions
are cached until the state changes; the editor looks up only the optional Reset and
Close the skin names (optional_buttons; both by default), skipping a missing one, and
only a button it found responds to a press; an editor's restores wait for its own
dialog to leave the top (a nested one's parent stays on), and one whose onInit never
ran doesn't wait; a hosted exit then waits for no modal dialog to be left (a busy
one over the host); a stop meanwhile skips only the host's exit and its rebuild; a
closed editor is released, which frees it without a garbage collection.
Run from the helper root: python tests/editor_offline.py
"""

import gc
import json
import sys
import tempfile
import unittest
import weakref
from functools import partial
from pathlib import Path
from unittest.mock import Mock, call, patch

from build_offline import HELPER, install_stubs

STAGE = Path(tempfile.mkdtemp())
install_stubs(HELPER, STAGE, STAGE, verbose=False)
(STAGE / "addon.xml").write_text('<addon id="skin.test" />')
MAPPINGS = STAGE / "extras" / "templates" / "mappings"
MAPPINGS.mkdir(parents=True)
(MAPPINGS / "mappings_test.json").write_text(
    json.dumps(
        {
            "menu": {
                "mode": "dynamic",
                "items": ["films", "music"],
                "metadata": {
                    "films": {
                        "action": 'ActivateWindow(Videos,"videodb://movies/titles/",'
                        "return)",
                        "window": "Videos",
                        "visible": "Library.HasContent(Movies)",
                    },
                    "music": {"action": "Quit()", "visible": "System.ShowExitButton"},
                },
            },
            "widgets": {
                "mode": "dynamic",
                "parent_mapping": "menu",
                "items": ["latest", "group"],
                "default_order": [],
                "metadata": {"latest": {"parent": "films"}},
            },
            "tabs": {
                "mode": "dynamic",
                "parent_mapping": "widgets",
                "seed_with_parent": True,
                "items": ["recent", "random", "spare"],
                "default_order": [],
                "metadata": {
                    "recent": {"parent": "group"},
                    "random": {"parent": "group"},
                },
            },
        }
    )
)
xbmcgui = sys.modules["xbmcgui"]
xbmcgui.WindowXMLDialog = type("WindowXMLDialog", (), {"onAction": lambda *_: None})
xbmcgui.Action = object
sys.modules["xbmc"].Monitor = object  # the served transport's, which its rings import
for name, value in {
    "ACTION_MOVE_LEFT": 1,
    "ACTION_MOVE_RIGHT": 2,
    "ACTION_MOVE_UP": 3,
    "ACTION_MOVE_DOWN": 4,
    "ACTION_SELECT_ITEM": 7,
    "ACTION_PREVIOUS_MENU": 10,
    "ACTION_NAV_BACK": 92,
    "ACTION_MOUSE_LEFT_CLICK": 100,
}.items():
    setattr(xbmcgui, name, value)
for name in ("Button", "Edit", "Label", "RadioButton", "Slider"):
    setattr(xbmcgui, f"Control{name}", type(f"Control{name}", (), {}))
sys.path.insert(0, str(HELPER))

from resources.lib.builders.modules import IncludesBuilder  # noqa: E402
from resources.lib.builders.runtime import RuntimeStateManager  # noqa: E402
from resources.lib.script import actions  # noqa: E402
from resources.lib.windows.controls import (  # noqa: E402
    BaseControlHandler,
    ButtonHandler,
    CycleHandler,
    EditHandler,
    LockedCalls,
    RadioButtonHandler,
    SliderExHandler,
    SliderHandler,
)
from resources.lib.windows import browse, dynamiceditor  # noqa: E402
from resources.lib.windows.dynamiceditor import DynamicEditor  # noqa: E402


def rows(manager: RuntimeStateManager, key: str, parent: str) -> list[str]:
    """Items of ``key``'s rows under ``parent``, in state order."""
    return [
        e["mapping_item"]
        for e in manager.runtime_state.get(key, [])
        if e.get("parent") == parent
    ]


class SeededChildren(unittest.TestCase):
    def setUp(self):
        self.manager = RuntimeStateManager.from_templates()
        self.manager.initialize_runtime_state()
        self.menu = self.manager.runtime_state["menu"][0]["runtime_id"]

    def tearDown(self):
        for key in ("menu", "widgets", "tabs"):
            self.manager.runtime_state.pop(key, None)
        self.manager._write_and_invalidate(self.manager.runtime_state)

    def add(self, key: str, item: str, parent: str | None = None) -> str:
        """Insert ``item`` into ``key`` under ``parent``; its runtime_id."""
        extra = {"parent": parent} if parent else None
        return self.manager.insert_mapping_item(key, item, extra_fields=extra)[
            "runtime_id"
        ]

    def switch(self, runtime_id: str, item: str) -> None:
        """Re-preset the widget ``runtime_id`` to ``item``, as the editor's picker."""
        state = self.manager.runtime_state["widgets"]
        index = next(i for i, e in enumerate(state) if e["runtime_id"] == runtime_id)
        preserve = {"runtime_id": runtime_id, "parent": self.menu}
        self.manager.rebuild_mapping_item("widgets", item, index, preserve)

    def test_default_children_in_order(self):
        self.assertEqual(
            self.manager.default_children("tabs", "group"), ["recent", "random"]
        )
        self.assertEqual(self.manager.default_children("tabs", "latest"), [])

    def test_a_new_group_gets_its_tabs(self):
        group = self.add("widgets", "group", self.menu)
        self.assertEqual(rows(self.manager, "tabs", group), ["recent", "random"])

    def test_another_widget_gets_none(self):
        self.add("widgets", "latest", self.menu)
        self.assertEqual(self.manager.runtime_state["tabs"], [])

    def test_a_switch_to_group_seeds_once(self):
        widget = self.add("widgets", "latest", self.menu)
        self.switch(widget, "group")
        self.switch(widget, "latest")
        self.switch(widget, "group")
        self.assertEqual(rows(self.manager, "tabs", widget), ["recent", "random"])

    def test_substitutions_are_cached_until_the_state_changes(self):
        first = self.manager.entry_substitutions("menu", 0)
        self.assertIs(self.manager.entry_substitutions("menu", 0), first)
        self.assertIsNot(
            self.manager.entry_substitutions("menu", 0, include_metadata=True), first
        )
        self.manager.reload_state()
        again = self.manager.entry_substitutions("menu", 0)
        self.assertIsNot(again, first)
        self.assertEqual(again, first)
        self.add("menu", "music")
        self.assertIsNot(self.manager.entry_substitutions("menu", 0), again)

    def test_a_menu_item_seeds_no_widgets(self):
        self.add("menu", "films")
        self.assertEqual(self.manager.runtime_state["widgets"], [])

    def test_a_removed_menu_item_takes_its_widgets_tabs(self):
        group = self.add("widgets", "group", self.menu)
        other = self.add("menu", "music")
        kept = self.add("widgets", "group", other)
        self.manager.delete_mapping_item("menu", 0)
        self.assertEqual(self.manager.delete_orphans("widgets"), 3)
        self.assertEqual(rows(self.manager, "tabs", group), [])
        self.assertEqual(rows(self.manager, "tabs", kept), ["recent", "random"])


class Repointed(unittest.TestCase):
    """A built-in entry pointed elsewhere, or at its own target, in menu mode."""

    setUp, tearDown = SeededChildren.setUp, SeededChildren.tearDown
    MAPPED = {"label": "label", "window": "window", "visible": "visible"}
    ITEM = {"@id": "{index}", "label": "{label?}", "visible": "{visible?}"}

    def pick(self, index: int, path: str, sibling_fields: dict = MAPPED) -> dict:
        """Apply the browser's menu result for ``path`` to entry ``index``."""
        handler = ButtonHandler(
            {"mapping": "menu", "field": "action"}, Mock(), self.manager
        )
        handler.parent = Mock(_source_index=index, dynamic_controls={})
        result = browse._build_result(path, "Picked", "menu")
        cfg = {"result_field": "action", "sibling_fields": sibling_fields}
        handler.apply_result(result, cfg)
        return self.manager.runtime_state["menu"][index]

    def built(self, index: int) -> dict:
        """Entry ``index``'s item as the include builder writes it."""
        tpl = {"index": {"@start": "1"}, "include": {"@name": "m", "item": [self.ITEM]}}
        builder = IncludesBuilder("menu", self.manager.mappings["menu"], self.manager)
        items = next(builder.process_elements("m", tpl))["m"]["include"]["item"]
        return items[index]

    def test_a_repointed_entry_drops_the_old_condition(self):
        self.assertEqual(self.built(0)["visible"], "Library.HasContent(Movies)")
        stored = self.pick(0, "ActivateWindow(Weather)")
        self.assertEqual(stored["visible"], "")
        self.assertNotIn("visible", self.built(0))

    def test_its_own_target_keeps_the_condition(self):
        self.pick(0, "ActivateWindow(TVGuide)")
        stored = self.pick(0, "videodb://movies/titles/")
        self.assertNotIn("visible", stored)
        self.assertEqual(stored["window"], "Videos")
        self.assertEqual(self.built(0)["visible"], "Library.HasContent(Movies)")

    def test_an_action_matches_as_kodi_reads_it(self):
        # Kodi reads Quit and Quit() alike (ExecString.cpp:159-189)
        stored = self.pick(1, "Quit")
        self.assertNotIn("visible", stored)
        self.assertEqual(self.built(1)["visible"], "System.ShowExitButton")

    def test_an_unmapped_visible_keeps_it(self):
        self.pick(0, "ActivateWindow(TVGuide)", {"label": "label"})
        self.assertEqual(self.built(0)["visible"], "Library.HasContent(Movies)")


def drawn(*content_ids: str) -> dict:
    """``_rows_shown`` for rows drawn with these entries' ids, in order."""
    return {i: {"properties": {"content_id": c}} for i, c in enumerate(content_ids)}


def editor(**attrs) -> DynamicEditor:
    """A DynamicEditor with no window: its property writes recorded in ``props``."""
    ed = DynamicEditor.__new__(DynamicEditor)
    ed.props = {}
    ed.setProperty = ed.props.__setitem__
    ed._page_changed = ed._page_locked = False
    ed.__dict__.update(attrs)
    return ed


class PageChanged(unittest.TestCase):
    def scrolled(self) -> tuple[DynamicEditor, list]:
        """Scroll the rail to its second row; the flag each refresh saw."""
        seen = []
        ed = editor(
            container_position=0,
            listitems={"a": {}, "b": {}},
            _rows_shown=drawn("a", "b"),
            _list_container=Mock(**{"getSelectedPosition.return_value": 1}),
            _update_mgmt_buttons=Mock(),
            _refresh_ui=lambda **_: seen.append(ed.props.get("page_changed")),
            _refresh_list_row=Mock(),
        )
        ed._on_list_scroll(100)
        return ed, seen

    def test_flagged_after_the_rows_are_up(self):
        ed, seen = self.scrolled()
        self.assertEqual(ed.current_listitem, "b")
        self.assertEqual(seen, [None])
        self.assertEqual(ed.props["page_changed"], "true")

    def test_cleared_while_the_rows_change(self):
        ed, seen = self.scrolled()
        ed.container_position = 0
        ed._on_list_scroll(100)
        self.assertEqual(seen, [None, ""])
        self.assertEqual(ed.props["page_changed"], "true")

    def test_a_key_queued_past_an_emptied_list_does_nothing(self):
        ed = editor(
            container_position=0,
            listitems={},
            _rows_shown=drawn("a", "b"),
            _list_container=Mock(**{"getSelectedPosition.return_value": 1}),
            _update_mgmt_buttons=Mock(),
            _refresh_ui=Mock(),
        )
        ed._on_list_scroll(100)
        self.assertEqual(ed.container_position, 0)
        ed._update_mgmt_buttons.assert_not_called()
        ed._refresh_ui.assert_not_called()


RING = "serve?lists=9370:6937&mark=moved_preview&wait=225"


class Ring(unittest.TestCase):
    def rings(self, ring: str | None, changed: bool, moved: bool) -> list:
        """The rings a redraw of a row sends, each with the editor's own window."""
        ed = editor(
            ring=ring,
            listitems={"a": {}},
            _rows_shown={},
            _list_container=Mock(),
            _apply_row_visuals=Mock(return_value=changed),
            _window_id="13001",
        )
        with patch.object(dynamiceditor, "ring") as rang:
            ed._refresh_list_row(0, moved=moved)
        return [(c.args[0], c.kwargs) for c in rang.call_args_list]

    def test_a_move_rings_once(self):
        sent = [(RING, {"window": "13001"})]
        self.assertEqual(self.rings(RING, changed=True, moved=True), sent)
        self.assertEqual(self.rings(RING, changed=False, moved=True), sent)

    def test_a_changed_row_rings(self):
        sent = [(RING, {"window": "13001"})]
        self.assertEqual(self.rings(RING, changed=True, moved=False), sent)

    def test_an_unchanged_row_stays_quiet(self):
        self.assertEqual(self.rings(RING, changed=False, moved=False), [])

    def test_an_editor_without_the_param_never_rings(self):
        self.assertEqual(self.rings(None, changed=True, moved=True), [])

    def test_a_move_rings_through_the_row(self):
        ed = editor(
            ring=RING,
            container_position=0,
            listitems={"a": {}, "b": {}},
            _rows_shown=drawn("a", "b"),
            _list_container=Mock(**{"getSelectedPosition.return_value": 1}),
            _update_mgmt_buttons=Mock(),
            _refresh_ui=Mock(),
            _refresh_list_row=Mock(),
        )
        ed._on_list_scroll(100)
        ed._refresh_ui.assert_called_once_with(update_row=False, focus_id=100)
        ed._refresh_list_row.assert_called_once_with(1, moved=True)


class Unchanged(unittest.TestCase):
    """A write waits for Kodi's frame slot: one that changes nothing isn't made."""

    def row(self, **entry) -> tuple[DynamicEditor, Mock]:
        """An editor whose row resolves ``entry``, and a list item to draw it on."""
        manager = Mock(
            format_metadata=lambda mk, idx, text, localize: text.upper(),
            resolved_entry=lambda mk, idx: entry,
        )
        return editor(runtime_manager=manager), Mock()

    def test_a_row_writes_only_what_changed(self):
        ed, li = self.row(layout="list", art="poster", count=3)
        item, shown = {"mapping": "m", "runtime_index": 0, "label": "a"}, {}
        self.assertTrue(ed._apply_row_visuals(li, item, "id", shown))
        li.setLabel.assert_called_once_with("A")
        li.setArt.assert_not_called()  # no icon template: the art is left alone
        self.assertEqual(
            [c.args for c in li.setProperty.call_args_list],
            [("content_id", "id"), ("layout", "list"), ("art", "poster")],
        )
        li.reset_mock()
        self.assertFalse(ed._apply_row_visuals(li, item, "id", shown))
        self.assertEqual(li.method_calls, [])
        ed.runtime_manager.resolved_entry = lambda mk, idx: {
            "layout": "reel",
            "art": "poster",
        }
        self.assertTrue(ed._apply_row_visuals(li, {**item, "icon": "i"}, "id", shown))
        li.setProperty.assert_called_once_with("layout", "reel")
        li.setArt.assert_called_once_with({"icon": "I"})
        li.setLabel.assert_not_called()

    def test_a_new_list_draws_every_row_afresh(self):
        container = Mock()
        ed = editor(
            ring=None,
            listitems={"a": {}, "b": {}},
            _rows_shown={0: {"label": "stale"}},
            _list_container=container,
            _apply_row_visuals=Mock(),
        )
        ed._refresh_list()
        self.assertEqual(
            [c.args[3] for c in ed._apply_row_visuals.call_args_list], [{}, {}]
        )
        self.assertEqual(container.addItem.call_count, 2)

    def test_management_buttons(self):
        buttons = {k: Mock() for k in ("btn_delete", "btn_up", "btn_down")}
        ed = editor(
            _has_governor=True,
            listitems={"a": {}, "b": {}, "c": {}},
            container_position=0,
            _mgmt_map={k: {"btn": b} for k, b in buttons.items()},
        )
        ed._update_mgmt_buttons()
        ed._update_mgmt_buttons()
        ed.container_position = 1
        ed._update_mgmt_buttons()
        self.assertEqual(
            {
                k: [c.args[0] for c in b.setEnabled.call_args_list]
                for k, b in buttons.items()
            },
            {"btn_delete": [True], "btn_up": [False, True], "btn_down": [True]},
        )

    def test_description(self):
        label = Mock()
        ed = editor(
            _description=None,
            _description_label=label,
            _handler_by_focus_id={},
            _mgmt_map={"btn_close": {"id": 415, "description": "Close"}},
            current_listitem=None,
            listitems={},
        )
        for focus in (415, 415, 100, 100):
            ed._set_description(focus)
        self.assertEqual(
            [c.args for c in label.setText.call_args_list], [("Close",), ("",)]
        )

    def radio(self, stored: list) -> RadioButtonHandler:
        """A radio over ``stored``'s one value, its first item on."""
        handler = RadioButtonHandler.__new__(RadioButtonHandler)
        handler.instance = Mock(**{"getId.return_value": 300})
        handler._selected, handler._enabled_by_id = None, {}
        handler._allowed_items = lambda: ["true", "false"]
        handler._coerce_to_allowed = lambda: stored[0]
        return handler

    def test_a_radio_writes_a_change_and_after_a_press(self):
        stored = ["true"]
        handler = self.radio(stored)
        handler.update_value()
        handler.update_value()
        stored[0] = "false"
        handler.update_value()
        # Kodi flips the drawn state on the press: a cancelled confirm sets it back
        handler.pressed()
        handler.update_value()
        handler.update_value()
        self.assertEqual(
            [c.args for c in handler.instance.setSelected.call_args_list],
            [(True,), (False,), (False,)],
        )

    def test_a_cycle_asks_before_one_value(self):
        for start, answer, asked, written in (
            ("line", True, 0, "both"),
            ("both", True, 1, "glow"),
            ("both", False, 1, "horizon"),
            ("horizon", True, 0, "line"),
        ):
            with self.subTest(start=start, answer=answer):
                handler = CycleHandler.__new__(CycleHandler)
                handler.control = {"ask": {"value": "glow"}}
                handler.parent, handler._set_setting_value = Mock(), Mock()
                handler._allowed_items = lambda: ["line", "both", "glow", "horizon"]
                handler._get_setting_value = lambda: start
                handler._overridden = lambda: False
                handler._yesno = Mock(return_value=answer)
                handler._on_interact(300, 7)
                self.assertEqual(handler._yesno.call_count, asked)
                handler._set_setting_value.assert_called_once_with(written)

    def pressed(self, a_id: int) -> tuple[Mock, RadioButtonHandler]:
        """
        An action from a control at 211 that leaves focus on a radio at 300 (a
        click): the 211 handler, and the radio.
        """
        before = Mock(focus_target_id=None)
        radio = self.radio(["true"])
        radio._selected = radio.shown = True
        radio.update_labels, radio.evaluate_visibility = Mock(), lambda: True
        ed = editor(
            host=None,
            host_focus=None,
            _prev_focus_id=211,
            _mgmt_ids=set(),
            _mgmt_map={},
            _handler_by_focus_id={211: before, 300: radio},
            handlers={"before": before, "radio": radio},
            current_listitem="a",
            listitems={"a": {}},
            _list_container=Mock(**{"getId.return_value": 100}),
            getFocusId=lambda: 300,
            _set_description=Mock(),
        )
        ed.onAction(Mock(**{"getId.return_value": a_id}))
        return before, radio

    def test_a_select_forgets_both_controls_drawn_state(self):
        before, radio = self.pressed(xbmcgui.ACTION_MOUSE_LEFT_CLICK)
        before.pressed.assert_called_once_with()
        self.assertIsNone(radio._selected)

    def test_a_move_keeps_it(self):
        before, radio = self.pressed(xbmcgui.ACTION_MOVE_DOWN)
        before.pressed.assert_not_called()
        self.assertTrue(radio._selected)

    def test_an_edit_shows_what_it_saved(self):
        for typed, cached, shown in (
            ("typed ", "stored", [("typed",)]),
            ("same ", "same", [("same",)]),  # unchanged, nothing saved, still trimmed
            ("same", "same", []),
        ):
            handler = EditHandler.__new__(EditHandler)
            handler.control, handler._cached_text = {}, cached
            handler.instance = Mock(**{"getText.return_value": typed})
            handler._set_setting_value, handler.parent = Mock(), Mock()
            handler._on_interact(300, xbmcgui.ACTION_MOVE_UP)
            self.assertEqual(
                [c.args for c in handler.instance.setText.call_args_list], shown
            )

    def test_an_edit_writes_what_it_doesnt_show(self):
        stored = ["films"]
        handler = EditHandler.__new__(EditHandler)
        handler.field, handler._cached_text = "label", ""
        handler.instance = Mock()
        handler._get_setting_value = lambda: stored[0]
        handler.runtime_manager = Mock(
            literal=lambda text: text,
            format_metadata=lambda mk, idx, text, localize: text,
        )
        handler.mapping_key, handler.parent = "m", Mock(_source_index=0)
        handler.update_value()
        handler.update_value()
        handler._cached_text = ""  # cleared and saved, so its fallback shows next
        handler.update_value()
        self.assertEqual(
            [c.args for c in handler.instance.setText.call_args_list],
            [("films",), ("films",)],
        )


class PageLocked(unittest.TestCase):
    def row(self, control_type: str, shown: bool, enabled: bool) -> BaseControlHandler:
        """A row as write_visibility and set_enabled leave it."""
        handler = BaseControlHandler.__new__(BaseControlHandler)
        handler.control = {"control_type": control_type}
        handler.instance = Mock(**{"getId.return_value": 300})
        handler.shown, handler._enabled_by_id = shown, {300: enabled}
        handler.update_value = handler.update_labels = Mock()
        handler.evaluate_visibility = lambda: shown
        return handler

    def refreshed(self, *handlers: BaseControlHandler) -> dict:
        """The window properties a refresh of a page of ``handlers`` writes."""
        ed = editor(
            current_listitem="a",
            listitems={"a": {}},
            handlers=dict(enumerate(handlers)),
            getFocusId=lambda: 100,
            _set_description=Mock(),
        )
        ed._refresh_ui(update_row=False)
        return ed.props

    def test_nothing_to_focus_locks_the_page(self):
        for row in (
            self.row("cycle", True, False),
            self.row("cycle", False, True),
            self.row("label", True, True),
        ):
            self.assertEqual(self.refreshed(row), {"page_locked": "true"})

    def test_one_focusable_row_leaves_it_open(self):
        rows = self.row("label", True, True), self.row("cycle", True, True)
        self.assertEqual(self.refreshed(*rows), {})


class PageTurning(unittest.TestCase):
    """The rows that show or hide are written in one burst, flagged for the skin."""

    def page(self, opened: str) -> tuple[DynamicEditor, Mock, list]:
        """
        A page of rows each shown in one category, opened at ``opened``: the editor,
        the writes in order, and the category it reads.
        """
        writes, category = Mock(), [opened]
        manager = Mock(
            mappings={},
            format_metadata=lambda mk, idx, text: text.replace("{cat}", category[0]),
        )
        ed = editor(
            current_listitem="a",
            listitems={"a": {"runtime_index": 0}},
            getFocusId=lambda: 100,
            _set_description=Mock(),
        )
        ed.setProperty = writes.setProperty
        ed.handlers = {}
        for name in ("home", "views", "home_too"):
            control = {
                "control_type": "button",
                "mapping": "m",
                "visible": f"equals({{cat}}, {name.split('_')[0]})",
            }
            handler = BaseControlHandler(control, getattr(writes, name), manager)
            handler.parent, handler.update_labels = ed, getattr(writes, f"{name}_label")
            handler.instance.getId.return_value = 300
            ed.handlers[name] = handler
        ed._refresh_ui(update_row=False)
        return ed, writes, category

    def test_a_page_change_is_one_burst(self):
        ed, writes, category = self.page("home")
        writes.reset_mock()
        category[0] = "views"
        ed._refresh_ui(update_row=False)
        made = [c for c in writes.mock_calls if not c[0].endswith("getId")]
        # Every label and row write lands between the property writes
        self.assertEqual(
            made,
            [
                call.setProperty("page_turning", "true"),
                call.home_label(100),
                call.views_label(100),
                call.home_too_label(100),
                call.home.setVisible(False),
                call.views.setVisible(True),
                call.home_too.setVisible(False),
                call.setProperty("page_turning", ""),
            ],
        )

    def test_a_failed_label_still_clears_the_flag(self):
        ed, writes, category = self.page("home")
        writes.reset_mock()
        ed.handlers["views"].update_labels = Mock(side_effect=KeyError("m"))
        category[0] = "views"
        with self.assertRaises(KeyError):
            ed._refresh_ui(update_row=False)
        self.assertEqual(
            [c for c in writes.mock_calls if c[0] == "setProperty"],
            [
                call.setProperty("page_turning", "true"),
                call.setProperty("page_turning", ""),
            ],
        )

    def test_a_page_with_no_row_changing_writes_no_flag(self):
        ed, writes, _ = self.page("views")
        writes.reset_mock()
        ed._refresh_ui(update_row=False)  # as view settings: only values and labels
        self.assertEqual(
            [c[0] for c in writes.mock_calls if not c[0].endswith("getId")],
            ["home_label", "views_label", "home_too_label"],
        )

    def test_evaluating_writes_nothing(self):
        ed, writes, category = self.page("home")
        writes.reset_mock()
        category[0] = "views"
        handler, count = ed.handlers["home"], LockedCalls.count
        self.assertFalse(handler.evaluate_visibility())
        self.assertTrue(handler.shown)
        self.assertEqual(LockedCalls.count, count)
        self.assertEqual(writes.mock_calls, [])


class Clicks(unittest.TestCase):
    def test_a_click_presses_a_button(self):
        close = Mock()
        ed = editor(
            host=None,
            _prev_focus_id=415,
            _mgmt_ids=set(),
            _mgmt_map={
                "btn_close": {
                    "id": 415,
                    "action": close,
                    "btn": Mock(),
                    "needs_selection": False,
                }
            },
            _handler_by_focus_id={},
            handlers={},
            current_listitem=None,
            listitems={},
            _list_container=Mock(**{"getId.return_value": 100}),
            getFocusId=lambda: 415,
            _set_description=Mock(),
        )
        ed.onAction(Mock(**{"getId.return_value": 100}))
        close.assert_called_once()

    def test_a_slider_click_keeps_its_value(self):
        slider = Mock(**{"getId.return_value": 211, "getInt.return_value": 1})
        button = Mock(**{"getId.return_value": 2110})
        handler = SliderExHandler.__new__(SliderExHandler)
        handler.instance, handler.button_instance, handler.button_id = (
            slider,
            button,
            2110,
        )
        handler.parent = Mock()
        handler._allowed_items = lambda: ["off", "on"]
        handler._set_setting_value = Mock()
        handler._on_interact(211, xbmcgui.ACTION_SELECT_ITEM)
        handler._set_setting_value.assert_called_once_with("on")
        self.assertEqual(handler.focus_target_id, 2110)


class Back(unittest.TestCase):
    def test_back_from_a_slider_unfocuses_its_button(self):
        handler = Mock(focus_target_id=None)
        ed = editor(
            host=None,
            host_focus=None,
            _prev_focus_id=211,
            _mgmt_ids=set(),
            _mgmt_map={},
            _handler_by_focus_id={211: handler},
            handlers={"slider": handler},
            current_listitem="a",
            listitems={"a": {}},
            _list_container=Mock(**{"getId.return_value": 100}),
            getFocusId=lambda: 211,
            _set_description=Mock(),
        )
        ed.onAction(Mock(**{"getId.return_value": xbmcgui.ACTION_NAV_BACK}))
        handler.update_value.assert_called_once_with()
        handler.update_labels.assert_called_once_with(100)
        ed._set_description.assert_called_with(100)
        self.assertEqual(ed._prev_focus_id, 100)

    def test_back_without_a_selection_leaves_the_handlers(self):
        handler = Mock(focus_target_id=None)
        ed = editor(
            host=None,
            host_focus=None,
            _prev_focus_id=211,
            _mgmt_ids=set(),
            _mgmt_map={},
            _handler_by_focus_id={211: handler},
            handlers={"slider": handler},
            current_listitem=None,
            listitems={"a": {}},
            _list_container=Mock(**{"getId.return_value": 100}),
            getFocusId=lambda: 211,
            _set_description=Mock(),
        )
        ed.onAction(Mock(**{"getId.return_value": xbmcgui.ACTION_NAV_BACK}))
        handler.update_value.assert_not_called()
        handler.update_labels.assert_not_called()
        self.assertEqual(ed._prev_focus_id, 100)

    def test_back_or_previous_menu_saves_typed_text(self):
        for a_id in (xbmcgui.ACTION_NAV_BACK, xbmcgui.ACTION_PREVIOUS_MENU):
            handler = EditHandler.__new__(EditHandler)
            handler.control, handler.is_dynamic_linked = {"control_type": "edit"}, False
            handler.shown, handler._enabled_by_id = True, {}
            handler.focus_target_id = None
            handler.instance = Mock(**{"getId.return_value": 300})
            handler.instance.getText.return_value = "typed "
            handler._cached_text = "stored"
            handler._set_setting_value = Mock()
            handler.update_value, handler.update_labels = Mock(), Mock()
            handler.evaluate_visibility = lambda: True
            ed = editor(
                host=None,
                host_focus=None,
                _prev_focus_id=300,
                _mgmt_ids=set(),
                _mgmt_map={},
                _handler_by_focus_id={300: handler},
                handlers={"edit": handler},
                current_listitem="a",
                listitems={"a": {}},
                container_position=0,
                _list_container=Mock(**{"getId.return_value": 100}),
                getFocusId=lambda: 300,
                _set_description=Mock(),
                _build_dicts=Mock(),
                _refresh_list_row=Mock(),
            )
            handler.parent = ed
            ed.onAction(Mock(**{"getId.return_value": a_id}))
            handler._set_setting_value.assert_called_once_with("typed")
            # Shown again as stored: a cleared row gets its metadata fallback back
            handler.update_value.assert_called_once_with()

    def test_back_from_a_row_closes_when_the_list_is_hidden(self):
        ed = editor(
            host=None,
            host_focus=None,
            _prev_focus_id=201,
            _mgmt_ids=set(),
            _mgmt_map={},
            _handler_by_focus_id={},
            handlers={},
            current_listitem="a",
            listitems={"a": {}},
            _list_container=Mock(
                **{"getId.return_value": 100, "isVisible.return_value": False}
            ),
            getFocusId=lambda: 201,
            _set_description=Mock(),
            _on_close=Mock(),
        )
        ed.onAction(Mock(**{"getId.return_value": xbmcgui.ACTION_NAV_BACK}))
        ed._on_close.assert_called_once_with()


class HeldSlider(unittest.TestCase):
    def test_a_step_is_not_put_back_but_an_unstored_move_is(self):
        stored = ["a"]
        slider = Mock(**{"getId.return_value": 211, "getInt.return_value": 1})
        handler = SliderHandler.__new__(SliderHandler)
        handler.instance, handler._enabled_by_id = slider, {}
        handler._stepping = False
        handler._allowed_items = lambda: ["a", "b", "c"]
        handler._active_link = lambda: {"linked_config": "steps"}
        handler._coerce_to_allowed = lambda: stored[0]
        handler._set_setting_value = lambda value: stored.__setitem__(0, value)
        handler.parent = Mock(_refresh_ui=handler.update_value)
        handler._on_interact(211, xbmcgui.ACTION_MOVE_RIGHT)
        self.assertEqual(stored, ["b"])
        slider.setInt.assert_not_called()
        # A wheel or drag Kodi applied without a stored step: the next refresh resets it
        slider.getInt.return_value = 2
        handler.update_value()
        slider.setInt.assert_called_once_with(1, 0, 1, 2)


class OptionalButtons(unittest.TestCase):
    def attach(
        self, governed: bool, *optional: str, missing: tuple = (415,)
    ) -> DynamicEditor:
        """An editor over a window without ``missing`` (Close), its buttons attached."""

        def get_control(cid: int) -> Mock:
            if cid in missing:
                raise RuntimeError(f"Non-Existent Control {cid}")
            return Mock(id=cid)

        ed = DynamicEditor("", "", "", "")
        if optional:
            ed.optional_buttons = set(optional)
        ed._has_governor = governed
        ed.getControl = Mock(side_effect=get_control)
        ed._attach_mgmt_buttons()
        return ed

    def looked_up(self, ed: DynamicEditor) -> list[int]:
        """Ids the editor asked Kodi for."""
        return [c.args[0] for c in ed.getControl.call_args_list]

    def pressed(self, ed: DynamicEditor) -> list[int]:
        """Ids whose action runs when Select is pressed on Reset, then Close."""
        ran = []
        for entry in ed._mgmt_map.values():
            entry["action"] = partial(ran.append, entry["id"])
        ed.__dict__.update(
            listitems={},
            _handler_by_focus_id={},
            _list_container=Mock(**{"getId.return_value": 100}),
            _set_description=Mock(),
        )
        for focus in (414, 415):
            ed.getFocusId = lambda: focus
            ed.onAction(Mock(**{"getId.return_value": xbmcgui.ACTION_SELECT_ITEM}))
        return ran

    def test_by_default_both_are_looked_up_and_a_missing_one_skipped(self):
        ed = self.attach(False)
        self.assertEqual(self.looked_up(ed), [414, 415])
        self.assertEqual(
            [k for k, e in ed._mgmt_map.items() if e["btn"]], ["btn_reset"]
        )

    def test_only_a_named_button_responds(self):
        self.assertEqual(self.pressed(self.attach(False, missing=())), [414, 415])
        self.assertEqual(self.pressed(self.attach(False, "reset", missing=())), [414])
        self.assertEqual(self.pressed(self.attach(False, "close", missing=())), [415])
        self.assertEqual(self.pressed(self.attach(False, "none", missing=())), [])

    def test_only_the_named_ones_are_looked_up(self):
        self.assertEqual(self.looked_up(self.attach(False, "reset")), [414])
        self.assertEqual(self.looked_up(self.attach(False, "none")), [])

    def test_a_governed_window_still_looks_up_its_mutation_buttons(self):
        ed = self.attach(True, "none")
        self.assertEqual(self.looked_up(ed), [410, 411, 412, 413])
        self.assertEqual(ed._mgmt_ids, {410, 411, 412, 413})

    def test_the_action_passes_the_named_ones(self):
        with patch.object(dynamiceditor, "DynamicEditor") as window:
            window.return_value.doModal.side_effect = RuntimeError("stop")
            for kwargs, expected in (
                ({}, {"reset", "close"}),
                ({"optional_buttons": "close"}, {"close"}),
                ({"optional_buttons": "reset, close"}, {"reset", "close"}),
            ):
                with self.assertRaises(RuntimeError):
                    actions.dynamic_settings_window(mapping="menu", **kwargs)
                self.assertEqual(window.return_value.optional_buttons, expected)


class PickParent(unittest.TestCase):
    """pick_parent asks for a parent entry, then lists that one's children."""

    def pick(self, choice):
        """The editor after its list's row ``choice``, -1 for Back, and the list."""
        ed = DynamicEditor.__new__(DynamicEditor)
        ed.mapping, ed.parent_filter = "widgets", None
        ed.runtime_manager = Mock(
            **{
                "mappings": {"widgets": {"parent_mapping": "menu"}},
                # Row 1 is an orphan, which live_rows leaves out.
                "live_rows.return_value": [
                    (0, {"runtime_id": "a"}),
                    (2, {"runtime_id": "c"}),
                ],
            }
        )
        ed.runtime_manager.format_metadata.side_effect = (
            lambda _, i, *a, **k: f"row {i}"
        )
        with patch.object(dynamiceditor.xbmcgui, "Dialog", create=True) as dialog:
            dialog.return_value.select.return_value = choice
            picked = ed.pick_parent("Which?")
        dialog.return_value.select.assert_called_once_with("Which?", ["row 0", "row 2"])
        return picked, ed.parent_filter

    def test_the_picked_row_becomes_the_parent(self):
        self.assertEqual(self.pick(1), ("c", "c"))

    def test_back_picks_none(self):
        self.assertEqual(self.pick(-1), (None, None))

    def test_the_action_asks_only_when_told_and_opens_nothing_on_back(self):
        for value, asked in (("true", True), ("false", False)):
            with patch.object(dynamiceditor, "DynamicEditor") as window:
                editor = window.return_value
                editor.pick_parent.return_value = None
                editor.doModal.side_effect = RuntimeError("opened")
                kwargs = {
                    "mapping": "widgets",
                    "pick_parent": value,
                    "heading": "Which?",
                }
                if asked:
                    actions.dynamic_settings_window(**kwargs)
                    editor.pick_parent.assert_called_once_with("Which?")
                    editor.release.assert_called_once()
                else:
                    with self.assertRaisesRegex(RuntimeError, "opened"):
                        actions.dynamic_settings_window(**kwargs)
                    editor.pick_parent.assert_not_called()


class CloseWait(unittest.TestCase):
    """The restores wait for the editor's own dialog to leave the top."""

    def run_editor(
        self,
        tops,
        previous="",
        host=None,
        abort=False,
        target="",
        window_id="13002",
        host_active=True,
        below=("parent",),
        nested="",
    ):
        """
        Events after doModal: each top dialog read, property written and builtin.
        The host reads as active until doModal, with host_active, and never after.
        below is what's still open under it by then, nested the name of one over it.
        """
        events = []
        read_now = {
            "active_editor_name": previous,
            "host_exit_target": target,
            "open_editors": "parent" if previous else "",
        }
        tops = iter(tops)

        def top():
            events.append(("top", value := next(tops)))
            return value

        def write(key, value=""):
            if key != "open_editors":
                events.append((key, value))
            read_now[key] = value

        def read(label):
            return next((v for k, v in read_now.items() if k in label), "")

        def do_modal():
            events.clear()
            token = read_now["open_editors"].split()[-1]
            under = below if previous else ()
            read_now["open_editors"] = " ".join([*under, token])
            if nested:
                read_now["active_editor_name"] = nested
                read_now["open_editors"] += " nested"

        monitor = Mock(
            **{"waitForAbort.return_value": abort, "abortRequested.return_value": False}
        )
        with (
            patch.object(dynamiceditor, "DynamicEditor") as window,
            patch.object(actions.xbmc, "Monitor", create=True, return_value=monitor),
            patch.object(actions.xbmcgui, "getCurrentWindowDialogId", top, create=True),
            patch.object(actions, "infolabel", read),
            patch.object(actions, "window_property", write),
            patch.object(
                actions,
                "condition",
                lambda text: host_active and not window.return_value.doModal.called,
            ),
            patch.object(actions, "log") as log,
        ):
            log.execute.side_effect = lambda text: events.append(("execute", text))
            editor = window.return_value
            editor._window_id = window_id
            editor._runtime_state_snapshot = editor.runtime_manager.runtime_state
            editor.doModal.side_effect = do_modal
            actions.dynamic_settings_window(mapping="menu", name="child", host=host)
        self.monitor, self.open = monitor, read_now["open_editors"]
        return events, editor, log

    def test_a_hosted_exit_waits_for_a_busy_dialog_over_the_host_to_go(self):
        events, _, _ = self.run_editor(
            [13002, 10138, 10138, 9999], host="skinsettings", target="home"
        )
        self.assertEqual(
            events,
            [
                ("top", 13002),
                ("top", 10138),
                ("top", 10138),
                ("top", 9999),
                ("host_exit_target", ""),
                ("editor_label", ""),
                ("execute", "ReplaceWindow(home)"),
                ("current_mapping", ""),
                ("editor_label", ""),
                ("active_editor_name", ""),
            ],
        )

    def test_an_editor_whose_host_has_closed_is_not_opened(self):
        events, editor, _ = self.run_editor([], host="skinsettings", host_active=False)
        editor.doModal.assert_not_called()
        self.assertEqual(events, [])

    def test_an_editor_with_no_host_opens_whatever_is_active(self):
        _, editor, _ = self.run_editor([9999], host_active=False)
        editor.doModal.assert_called_once()

    def test_an_editor_whose_oninit_never_ran_does_not_wait(self):
        window_id = DynamicEditor("", "", "", "")._window_id
        events, _, _ = self.run_editor([9999], window_id=window_id)
        self.assertEqual(events[0], ("top", 9999))
        self.assertEqual(events[1], ("current_mapping", ""))
        self.monitor.waitForAbort.assert_not_called()

    def test_a_closed_editor_is_released(self):
        _, editor, _ = self.run_editor([9999])
        editor.release.assert_called_once()

    def test_a_released_editor_is_freed_at_once(self):
        gc.disable()
        self.addCleanup(gc.enable)
        editor = DynamicEditor("", "", "", "")
        freed = weakref.ref(editor)
        editor.release()
        del editor
        self.assertIsNone(freed())

    def test_a_nested_editor_restores_once_its_parent_is_on_top(self):
        events, _, _ = self.run_editor([13002, 13002, 13001], previous="parent")
        self.assertEqual(
            events,
            [
                ("top", 13002),
                ("top", 13002),
                ("top", 13001),
                ("current_mapping", ""),
                ("editor_label", ""),
                ("active_editor_name", "parent"),
            ],
        )

    def test_a_stop_skips_the_host_exit_and_the_rebuild_but_not_the_restores(self):
        events, editor, log = self.run_editor([13002], host="skinsettings", abort=True)
        self.assertEqual(events[0], ("top", 13002))
        self.assertNotIn(("host_exit_target", ""), events)
        self.assertEqual(events[-1], ("active_editor_name", ""))
        log.execute.assert_not_called()
        editor.runtime_manager.reload_state.assert_not_called()

    def test_an_editor_closed_under_another_leaves_it_the_gate(self):
        for name in ("menusettings", "child"):
            with self.subTest(over=name):
                events, _, _ = self.run_editor(
                    [13002], host="skinsettings", abort=True, nested=name
                )
                self.assertEqual(events, [("top", 13002)])
                self.assertEqual(self.open, "nested")

    def test_the_one_over_it_then_ends_the_gate_and_checks_for_a_rebuild(self):
        events, editor, _ = self.run_editor([9999], previous="parent", below=())
        self.assertEqual(
            events,
            [
                ("top", 9999),
                ("current_mapping", ""),
                ("editor_label", ""),
                ("active_editor_name", ""),
            ],
        )
        self.assertEqual(self.open, "")
        editor.runtime_manager.reload_state.assert_called_once()

    def test_a_quit_with_both_open_checks_for_no_rebuild(self):
        events, editor, _ = self.run_editor(
            [13002], previous="parent", below=(), abort=True
        )
        self.assertEqual(events[-1], ("active_editor_name", ""))
        editor.runtime_manager.reload_state.assert_not_called()

    def test_a_stop_without_a_host_still_checks_for_a_rebuild(self):
        events, editor, _ = self.run_editor([13002], abort=True)
        self.assertEqual(events[-1], ("active_editor_name", ""))
        editor.runtime_manager.reload_state.assert_called_once()


if __name__ == "__main__":
    unittest.main()
