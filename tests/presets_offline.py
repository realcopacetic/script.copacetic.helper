"""
Offline checks for preset configs (builders/runtime.py, builders/resolver.py), with
Kodi stubbed: an unset preset field follows the level; a value unlike the level's is
stored as an override, and one equal to it removes the override; writing the level,
also through set_runtime_field, removes every override; a field written with the
level in one write stays; the resolver gives a config's preset fields and label; the
level's control shows the label while an override is stored; an editor given controls
loads those in place of its mapping's own, and one given item lists only its rows and
resets only its controls' fields there, a preset's value kept; a press on the
level from Custom goes back to the level, the next one on. Another mapping's config
rule reading a part (``{@settings:general.typing}``) follows the level and overrides.
Run from the helper root: python tests/presets_offline.py
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from build_offline import HELPER, install_stubs

STAGE = Path(tempfile.mkdtemp())
install_stubs(HELPER, STAGE, STAGE, verbose=False)
(STAGE / "addon.xml").write_text('<addon id="skin.test" />')
TEMPLATES = STAGE / "extras" / "templates"
FOLLOWS = {"dependent_fields": ["level"], "default_key": "level"}
for folder, name, data in (
    (
        "mappings",
        "mappings_test.json",
        {
            "settings": {
                "mode": "dynamic",
                "items": ["general", "player"],
                "config_fields": {
                    "general": {"level": "level", "typing": "typing", "delay": "delay"},
                    "player": {"other": "other"},
                },
            },
            "rails": {
                "mode": "dynamic",
                "items": ["rail"],
                "config_fields": {"rail": {"transition": "transition"}},
            },
        },
    ),
    (
        "configs",
        "configs_rails.json",
        {
            "mapping": "rails",
            "configs": {
                "transition": {
                    "items": ["reel", "zoom"],
                    "rules": [
                        {
                            "condition": "equals({@settings:general.typing}, false)",
                            "value": ["reel"],
                        }
                    ],
                }
            },
        },
    ),
    (
        "configs",
        "configs_test.json",
        {
            "mapping": "settings",
            "configs": {
                "level": {
                    "items": {"full": "Full", "light": "Light"},
                    "defaults": {"*": "full"},
                    "preset_fields": ["typing", "delay"],
                    "custom_label": "Custom",
                },
                "typing": {
                    "items": ["true", "false"],
                    "defaults": {"light": "false", "*": "true"},
                    **FOLLOWS,
                },
                "delay": {
                    "items": ["short", "long"],
                    "defaults": {"light": "long", "*": "short"},
                    **FOLLOWS,
                },
                "other": {"items": ["a", "b"]},
            },
        },
    ),
    (
        "controls",
        "controls_test.json",
        {
            "mapping": "settings",
            "controls": {
                "row": {"control_type": "listitem", "label": "{level}"},
                "other": {"field": "other", "id": 201, "control_type": "cycle"},
            },
        },
    ),
    (
        "controls",
        "controls_part.json",
        {
            "mapping": "part",
            "controls": {
                "part_row": {"control_type": "listitem", "label": "Part"},
                "level": {"field": "level", "id": 200, "control_type": "cycle"},
                "typing": {"field": "typing", "id": 201, "control_type": "cycle"},
            },
        },
    ),
):
    (TEMPLATES / folder).mkdir(parents=True, exist_ok=True)
    (TEMPLATES / folder / name).write_text(json.dumps(data))
xbmcgui = sys.modules["xbmcgui"]
xbmcgui.WindowXMLDialog = type("WindowXMLDialog", (), {})
sys.modules["xbmc"].Monitor = object
for name in ("Button", "Edit", "Label", "RadioButton", "Slider"):
    setattr(xbmcgui, f"Control{name}", type(f"Control{name}", (), {}))
sys.path.insert(0, str(HELPER))

from resources.lib.builders.runtime import RuntimeStateManager  # noqa: E402
from resources.lib.windows.controls import CycleHandler  # noqa: E402
from resources.lib.windows.dynamiceditor import DynamicEditor  # noqa: E402


class Presets(unittest.TestCase):
    def setUp(self):
        self.manager = RuntimeStateManager.from_templates()
        self.manager.state_path.unlink(missing_ok=True)
        self.manager.initialize_runtime_state()

    def write(self, **fields: str) -> None:
        self.manager.update_runtime_settings("settings", 0, fields)

    def stored(self) -> dict:
        """The row as written to disk, without its identity fields."""
        row = json.loads(self.manager.state_path.read_text())["settings"][0]
        return {k: v for k, v in row.items() if k not in ("runtime_id", "mapping_item")}

    def resolved(self) -> dict:
        row = self.manager.resolved_entry("settings", 0)
        return {k: row[k] for k in ("level", "typing", "delay")}

    def test_an_unset_field_follows_the_level(self):
        self.write(level="light")
        self.assertEqual(
            self.resolved(), {"level": "light", "typing": "false", "delay": "long"}
        )

    def test_a_value_unlike_the_levels_is_an_override(self):
        self.write(level="light")
        self.write(typing="true")
        self.assertEqual(self.stored(), {"level": "light", "typing": "true"})

    def test_the_levels_own_value_removes_the_override(self):
        self.write(level="light")
        self.write(typing="true")
        self.write(typing="false")
        self.assertEqual(self.stored(), {"level": "light"})

    def test_writing_the_level_removes_every_override(self):
        self.write(typing="false", delay="long")
        self.write(level="full")
        self.assertEqual(self.stored(), {"level": "full"})

    def test_a_field_written_with_the_level_stays(self):
        self.write(level="light", delay="short")
        self.assertEqual(self.stored(), {"level": "light", "delay": "short"})

    def test_the_resolver_gives_the_preset(self):
        self.assertEqual(
            self.manager.configs.preset("settings", "level"),
            (["typing", "delay"], "Custom"),
        )
        self.assertEqual(self.manager.configs.preset("settings", "typing"), ([], ""))


class Reach(unittest.TestCase):
    """A rail's transition config drops reel while settings' typing is off."""

    def setUp(self):
        self.manager = RuntimeStateManager.from_templates()
        self.manager.state_path.unlink(missing_ok=True)
        self.manager.initialize_runtime_state()

    def transition(self) -> str:
        return self.manager.resolved_entry("rails", 0)["transition"]

    def test_the_rule_follows_the_level_and_an_override(self):
        self.assertEqual(self.transition(), "reel")
        self.manager.update_runtime_settings("rails", 0, {"transition": "reel"})
        self.manager.update_runtime_settings("settings", 0, {"level": "light"})
        self.assertEqual(self.transition(), "zoom")  # the stored reel is excluded
        self.manager.update_runtime_settings("settings", 0, {"typing": "true"})
        self.assertEqual(self.transition(), "reel")


class PartEditor(unittest.TestCase):
    def setUp(self):
        Presets.setUp(self)
        self.ed = DynamicEditor.__new__(DynamicEditor)
        self.ed.__dict__.update(
            mapping="settings",
            controls=["part"],
            controls_from=[],
            item="general",
            override=None,
            parent_filter=None,
            runtime_manager=self.manager,
            dynamic_controls={},
        )
        self.ed._scan_controls()
        self.ed._build_dicts()
        self.ed.current_listitem = next(iter(self.ed.listitems))

    write, stored = Presets.write, Presets.stored

    def test_it_loads_the_given_controls_only(self):
        self.assertEqual(set(self.ed.dynamic_controls), {"level", "typing"})
        self.assertEqual(set(self.ed._runtime_tpls), {"part_row"})

    def test_it_lists_the_items_rows_only(self):
        rows = [row["mapping_item"] for row in self.ed.listitems.values()]
        self.assertEqual(rows, ["general"])

    def test_reset_clears_only_its_controls_fields(self):
        self.write(level="light", typing="true")
        self.manager.update_runtime_settings("settings", 1, {"other": "b"})
        xbmcgui.Dialog = lambda: type("D", (), {"yesno": lambda *_: True})()
        self.ed._refresh_list = self.ed._finalize_selection = lambda *_, **__: None
        self.ed._list_container, self.ed.container_position = Mock(), 0
        self.ed._on_reset()
        self.assertEqual(self.stored(), {"level": "light"})
        other = json.loads(self.manager.state_path.read_text())["settings"][1]
        self.assertEqual(other["other"], "b")

    def test_the_level_shows_the_custom_label_while_overridden(self):
        handler = CycleHandler(
            {**self.ed.dynamic_controls["level"], "label": "Effects"},
            None,
            runtime_manager=self.manager,
        )
        handler.parent = self.ed
        self.write(level="light")
        self.assertEqual(handler._raw_labels(), ("Effects", "Light"))
        self.write(typing="true")
        self.manager.reload_state()
        self.assertEqual(handler._raw_labels(), ("Effects", "Custom"))

    def test_a_press_from_custom_goes_back_to_the_level(self):
        handler = CycleHandler(
            self.ed.dynamic_controls["level"], None, runtime_manager=self.manager
        )
        handler.parent = self.ed
        self.ed._refresh_ui = lambda *_, **__: None
        self.write(level="light", typing="true")
        handler._on_interact(200, 7)
        self.assertEqual(self.stored(), {"level": "light"})
        handler._on_interact(200, 7)
        self.assertEqual(self.stored(), {"level": "full"})


if __name__ == "__main__":
    unittest.main()
