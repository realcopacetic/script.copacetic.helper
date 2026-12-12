"""
Offline checks for set_runtime_field (script/actions.py, builders/runtime.py), with
Kodi stubbed: an empty value turns a true/false field over from its default, then
back; a given value is stored as it is; only the named item's first row changes; the
field's skin mirror is posted and the action waits until Kodi reads it, up to a
second; a field without a mirror waits for nothing; a saved state is written over in
place, its other rows and fields kept; a skin setting's mirror owner is the first
entry carrying the field, none when nothing mirrors it.
Run from the helper root: python tests/runtime_field_offline.py
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from build_offline import HELPER, install_stubs

STAGE = Path(tempfile.mkdtemp())
install_stubs(HELPER, STAGE, STAGE, verbose=False)
(STAGE / "addon.xml").write_text('<addon id="skin.test" />')
TEMPLATES = STAGE / "extras" / "templates"
for folder, name, data in (
    (
        "mappings",
        "mappings_test.json",
        {
            "settings": {
                "mode": "dynamic",
                "items": ["general", "player"],
                "skin_mirrors": {"flag": "flag", "pick": "pick_mirror"},
                "config_fields": {
                    "general": {"other": "flag"},
                    "player": {"flag": "flag", "pick": "pick", "plain": "flag"},
                },
            }
        },
    ),
    (
        "configs",
        "configs_test.json",
        {
            "mapping": "settings",
            "configs": {
                "flag": {
                    "items": {"true": "On", "false": "Off"},
                    "defaults": {"*": "false"},
                },
                "pick": {"items": {"a": "A", "b": "B"}, "defaults": {"*": "a"}},
            },
        },
    ),
):
    (TEMPLATES / folder).mkdir(parents=True)
    (TEMPLATES / folder / name).write_text(json.dumps(data))
xbmc = sys.modules["xbmc"]
xbmc.Monitor = type("Monitor", (), {"waitForAbort": lambda self, secs: False})
sys.path.insert(0, str(HELPER))

from resources.lib.builders import runtime  # noqa: E402
from resources.lib.builders.runtime import RuntimeStateManager  # noqa: E402
from resources.lib.script import actions  # noqa: E402


class SetRuntimeField(unittest.TestCase):
    def setUp(self):
        self.manager = RuntimeStateManager.from_templates()
        self.manager.state_path.unlink(missing_ok=True)
        self.skin = {}  # skin bools as Kodi reads them now
        self.posted = []  # Skin.SetBool and Skin.Reset, not made yet
        self.reads = 0
        self.lag = 0  # the action's reads before Kodi makes what was posted
        for target, name, value in (
            (runtime, "executebuiltin", self.posted.append),
            (runtime, "condition", self.kodi),
            (runtime, "infolabel", self.infolabel),
            (actions, "condition", self.read),
            (actions, "infolabel", self.infolabel),
        ):
            patcher = patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.manager.initialize_runtime_state()
        self.posted.clear()

    def kodi(self, text: str) -> bool:
        """Skin.HasSetting as Kodi reads it now."""
        return self.skin.get(text[16:-1], False)

    def read(self, text: str) -> bool:
        """The action's Skin.HasSetting: Kodi makes the posted writes after self.lag."""
        self.reads += 1
        if self.reads > self.lag:
            for builtin in self.posted:
                name = builtin[builtin.index("(") + 1 : -1]
                self.skin[name] = builtin.startswith("Skin.SetBool")
        return self.kodi(text)

    def infolabel(self, label: str) -> str:
        """Skin.String, empty: nothing here sets one."""
        return ""

    def stored(self, item: str) -> dict:
        """The row of ``item`` as written to disk."""
        state = json.loads(self.manager.state_path.read_text())
        return next(e for e in state["settings"] if e["mapping_item"] == item)

    def test_empty_turns_it_over_from_its_default_then_back(self):
        actions.set_runtime_field(mapping="settings", item="player", field="flag")
        self.assertEqual(self.stored("player")["flag"], "true")
        actions.set_runtime_field(mapping="settings", item="player", field="flag")
        self.assertEqual(self.stored("player")["flag"], "false")

    def test_a_value_is_stored_as_it_is(self):
        actions.set_runtime_field(
            mapping="settings", item="player", field="pick", value="b"
        )
        self.assertEqual(self.stored("player")["pick"], "b")

    def test_only_the_named_items_row_changes(self):
        actions.set_runtime_field(mapping="settings", item="player", field="flag")
        self.assertEqual(self.stored("general").keys(), {"runtime_id", "mapping_item"})

    def test_the_mirror_is_posted_and_read_back_before_it_returns(self):
        self.lag = 3
        actions.set_runtime_field(mapping="settings", item="player", field="flag")
        self.assertEqual(self.posted, ["Skin.SetBool(flag)"])
        # Three reads before Kodi makes it, then the one that sees it.
        self.assertEqual(self.reads, 4)

    def test_a_mirror_kodi_never_makes_waits_a_second(self):
        self.lag = 1000
        actions.set_runtime_field(mapping="settings", item="player", field="flag")
        # Every 20 ms for a second.
        self.assertEqual(self.reads, 50)

    def test_a_field_without_a_mirror_waits_for_nothing(self):
        actions.set_runtime_field(mapping="settings", item="player", field="plain")
        self.assertEqual(self.stored("player")["plain"], "true")
        self.assertEqual((self.posted, self.reads), ([], 0))

    def test_a_saved_state_is_written_over_in_place(self):
        saved = {
            "settings": [
                {"runtime_id": "g", "mapping_item": "general", "other": "true"},
                {"runtime_id": "p", "mapping_item": "player", "pick": "b"},
            ],
            "elsewhere": [{"runtime_id": "x", "mapping_item": "kept"}],
        }
        self.manager.state_path.write_text(json.dumps(saved))
        actions.set_runtime_field(
            mapping="settings", item="player", field="flag", value="true"
        )
        state = json.loads(self.manager.state_path.read_text())
        saved["settings"][1]["flag"] = "true"
        self.assertEqual(state, saved)

    def test_a_mirror_owner_is_the_first_entry_carrying_the_field(self):
        self.assertEqual(
            self.manager.mirror_owner("pick_mirror"), ("settings", "player", "pick")
        )

    def test_nothing_mirrors_an_unknown_setting(self):
        self.assertIsNone(self.manager.mirror_owner("other"))


if __name__ == "__main__":
    unittest.main()
