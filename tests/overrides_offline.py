"""
Offline checks for own rows (builders/runtime.py, windows/dynamiceditor.py,
script/actions.py), with Kodi stubbed: a place's row starts from its item's stored
settings, sits after the item's other rows so a start writes nothing, and is found
again in any case, a playlist by either spelling of its folder; its skin strings hold
the place and are cleared only after the rebuild; Reset keeps own rows; an editor lists either the items' rows or the own ones; a row opened and
left as it was is dropped without a rebuild.
Run from the helper root: python tests/overrides_offline.py
"""

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from build_offline import HELPER, install_stubs

STAGE = Path(tempfile.mkdtemp())
install_stubs(HELPER, STAGE, STAGE, verbose=False)
(STAGE / "addon.xml").write_text('<addon id="skin.test" />')
TEMPLATES = STAGE / "extras" / "templates"
for folder, data in (
    (
        "mappings",
        {
            "views": {
                "mode": "dynamic",
                "items": ["movies", "seasons"],
                "metadata": {
                    "movies": {"label": "Movies"},
                    "seasons": {"label": "Seasons"},
                },
                "config_fields": {"global": {"layout": "layout"}},
            }
        },
    ),
    (
        "configs",
        {
            "mapping": "views",
            "configs": {
                "layout": {
                    "items": {"list": "List", "grid": "Grid"},
                    "defaults": {"*": "list"},
                }
            },
        },
    ),
    (
        "controls",
        {
            "mapping": "views",
            "controls": {
                "row": {"control_type": "listitem", "label": "{label}"},
                "layout": {"field": "layout", "id": 200, "control_type": "cycle"},
            },
        },
    ),
):
    (TEMPLATES / folder).mkdir(parents=True)
    (TEMPLATES / folder / f"{folder}_test.json").write_text(json.dumps(data))
xbmcgui = sys.modules["xbmcgui"]
xbmcgui.WindowXMLDialog = type("WindowXMLDialog", (), {})
sys.path.insert(0, str(HELPER))

from resources.lib.builders import runtime  # noqa: E402
from resources.lib.builders.runtime import RuntimeStateManager  # noqa: E402
from resources.lib.script import actions  # noqa: E402
from resources.lib.windows import dynamiceditor  # noqa: E402
from resources.lib.windows.dynamiceditor import DynamicEditor  # noqa: E402

PLACE = ("views", "movies", "Container.FolderPath", "special://Kids, [1].xsp", "Kids")


class Overrides(unittest.TestCase):
    def setUp(self):
        self.skin = {}
        for target, name, value in (
            (runtime, "infolabel", lambda text: self.skin.get(text[12:-1], "")),
            (runtime, "skin_string", self.skin_string),
        ):
            patcher = patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.manager = RuntimeStateManager.from_templates()
        self.manager.state_path.unlink(missing_ok=True)
        self.manager.initialize_runtime_state()

    def skin_string(self, key: str, value: str | bool = False) -> None:
        """Skin.SetString, made at once."""
        self.skin.pop(key, None)
        if value:
            self.skin[key] = value

    def items(self) -> list[tuple[str, bool]]:
        """Each stored row's item, and whether it is an own row."""
        rows = json.loads(self.manager.state_path.read_text())["views"]
        return [(row["mapping_item"], "override" in row) for row in rows]

    def editor(self, override: str | None) -> DynamicEditor:
        """An editor over the views, its rows built."""
        ed = DynamicEditor("", "", "", "")
        ed.mapping, ed.override = "views", override
        ed._scan_controls()
        ed._build_dicts()
        return ed

    def test_a_new_row_starts_from_the_items_settings(self):
        self.manager.update_runtime_setting("views", 0, "layout", "grid")
        row, added = self.manager.add_override(*PLACE)
        self.assertTrue(added)
        self.assertEqual((row["layout"], row["label"]), ("grid", "Kids • Movies"))
        self.assertEqual(self.skin, {row["override"]: PLACE[3]})

    def test_it_follows_the_items_rows_so_a_start_writes_nothing(self):
        self.manager.add_override(*PLACE)
        self.manager.add_override(*PLACE[:3], "other", "Other")
        expected = [("movies", False), ("movies", True), ("movies", True)]
        self.assertEqual(self.items(), [*expected, ("seasons", False)])
        self.assertFalse(self.manager.initialize_runtime_state())

    def test_a_place_is_found_again_in_any_case_and_per_item(self):
        row, _ = self.manager.add_override(*PLACE)
        again = self.manager.add_override(*PLACE[:3], PLACE[3].upper(), "Kids")
        self.assertEqual(again, (row, False))
        self.assertTrue(self.manager.add_override("views", "seasons", *PLACE[2:])[1])

    def test_a_lost_skin_string_is_written_at_the_next_start(self):
        row, _ = self.manager.add_override(*PLACE)
        self.skin.clear()
        self.manager.initialize_runtime_state()
        self.assertEqual(self.skin, {row["override"]: PLACE[3]})

    def test_a_removed_rows_strings_go_when_asked(self):
        kept, _ = self.manager.add_override(*PLACE[:3], "other", "Other")
        self.manager.add_override(*PLACE)
        before = copy.deepcopy(self.manager.runtime_state)
        self.manager.delete_mapping_item("views", 2)
        self.assertEqual(len(self.skin), 2)
        self.manager.clear_override_strings(before)
        self.assertEqual(self.skin, {kept["override"]: "other"})

    def test_a_playlist_is_one_place_by_either_spelling(self):
        paths = (
            "special://videoplaylists/Kids.xsp",
            "special://profile/playlists/video/Kids.xsp",
        )
        row, _ = self.manager.add_override(*PLACE[:3], paths[0], "Kids")
        again = self.manager.add_override(*PLACE[:3], paths[1], "Kids")
        self.assertEqual(again, (row, False))
        self.assertEqual(
            self.skin, {row["override"]: paths[1], row["override_alias"]: paths[0]}
        )

    def test_reset_keeps_own_rows_after_their_item(self):
        self.manager.update_runtime_setting("views", 0, "layout", "grid")
        self.manager.add_override(*PLACE)
        self.manager.reset_runtime_state_for("views")
        self.assertEqual(
            self.items(), [("movies", False), ("movies", True), ("seasons", False)]
        )
        layouts = [self.manager.resolved_entry("views", i)["layout"] for i in (0, 1)]
        self.assertEqual(layouts, ["list", "grid"])

    def test_an_editor_lists_the_items_or_the_own_rows(self):
        names = [self.manager.add_override(*PLACE)[0]["override"]]
        names.append(
            self.manager.add_override(*PLACE[:3], "other", "Other")[0]["override"]
        )
        for override, expected in (
            (None, [None, None]),
            ("all", names),
            (names[1], names[1:]),
        ):
            rows = self.editor(override).listitems.values()
            self.assertEqual([row.get("override") for row in rows], expected)

    def removed(self, answer: int, rows: int) -> list[tuple[str, bool]]:
        """The rows left once Remove is answered with the first of ``rows`` selected."""
        for n in range(rows):
            self.manager.add_override(*PLACE[:3], f"place{n}", f"Place {n}")
        ed = self.editor("all")
        ed.current_listitem = next(iter(ed.listitems))
        ed.container_position = 0
        ed._list_container, ed._has_governor = Mock(), False
        ed._rows_shown = {0: {"label": "Place"}}
        ed._refresh_list, ed._finalize_selection, ed.close = Mock(), Mock(), Mock()
        dialog = Mock(
            **{"yesno.return_value": answer, "yesnocustom.return_value": answer}
        )
        with patch.object(dynamiceditor.xbmcgui, "Dialog", lambda: dialog):
            ed._on_remove_override()
        self.closed = ed.close.called
        return [own for _, own in self.items() if own]

    def test_remove_takes_the_only_row_and_closes(self):
        self.assertEqual(self.removed(1, 1), [])
        self.assertTrue(self.closed)

    def test_remove_takes_one_of_several_and_stays(self):
        self.assertEqual(self.removed(1, 3), [True, True])
        self.assertFalse(self.closed)

    def test_remove_all_takes_every_one(self):
        self.assertEqual(self.removed(2, 3), [])
        self.assertTrue(self.closed)

    def test_no_or_back_keeps_them(self):
        self.assertEqual(self.removed(0, 2), [True, True])

    def opened(self, change: bool, remove: bool = False, **kwargs: str) -> bool:
        """Whether the action rebuilds after a session that changes a setting or not."""
        test = self

        class Window(DynamicEditor):
            def doModal(self) -> None:
                test.listed = self.override
                if change:
                    index, _ = self.runtime_manager.override_rows("views")[0]
                    self.runtime_manager.update_runtime_setting(
                        "views", index, "layout", "grid"
                    )
                    if remove:
                        self.runtime_manager.delete_mapping_item("views", index)

        labels = {"Container.FolderPath": PLACE[3], "Container.FolderName": "Kids"}
        with (
            patch.object(dynamiceditor, "DynamicEditor", Window),
            patch.object(actions, "infolabel", lambda text: labels.get(text, "")),
            patch.object(actions, "window_property"),
            patch.object(actions, "_wait_top_dialog", return_value=False),
            patch.object(actions, "_rebuild", return_value=False) as rebuild,
            patch.object(actions.xbmcgui, "Dialog") as self.dialog,
        ):
            actions.dynamic_settings_window(mapping="views", **kwargs)
        return rebuild.called

    def test_a_row_left_as_it_was_is_dropped_without_a_rebuild(self):
        place = {"item": "movies", "override": "Container.FolderPath"}
        self.assertFalse(self.opened(False, **place))
        self.assertEqual(self.items(), [("movies", False), ("seasons", False)])
        self.assertEqual(self.skin, {})

    def test_a_new_row_changed_then_removed_leaves_no_string(self):
        place = {"item": "movies", "override": "Container.FolderPath"}
        self.assertFalse(self.opened(True, remove=True, **place))
        self.assertEqual(self.skin, {})

    def test_a_changed_row_stays_under_the_places_name(self):
        place = {"item": "movies", "override": "Container.FolderPath"}
        self.assertTrue(
            self.opened(True, override_label="Container.FolderName", **place)
        )
        self.manager.reload_state()
        ((_, row),) = self.manager.override_rows("views")
        self.assertEqual((row["label"], row["layout"]), ("Kids • Movies", "grid"))
        self.assertEqual(self.listed, row["override"])

    def test_nothing_opens_without_a_place_or_with_none_to_list(self):
        self.listed = None
        self.opened(False, item="movies", override="Container.ShowTitle")
        self.dialog.return_value.ok.assert_not_called()
        self.opened(False, override="all")
        self.dialog.return_value.ok.assert_called_once()
        self.assertIsNone(self.listed)


if __name__ == "__main__":
    unittest.main()
