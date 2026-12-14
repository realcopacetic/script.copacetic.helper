"""
Offline checks for waveform_background (script/actions.py) with a skin's shader:
on keeps Shadertoy's own settings and the user's visualiser, then runs the shader
(its presets file marked read, or preset 0 plays); off gives both back; a repeated on
keeps nothing; no Shadertoy falls back to Waveform, and on again asks nothing. Run
from the helper root:
python tests/waveform_offline.py
"""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from build_offline import HELPER, install_stubs

STAGE = Path(tempfile.mkdtemp())
install_stubs(HELPER, STAGE, STAGE, verbose=False)
sys.path.insert(0, str(HELPER))

from resources.lib.script import actions  # noqa: E402

SHADER = "special://skin/extras/shaders/waveform.glsl"
OURS = "/k/skin/extras/shaders/waveform.glsl"
PRESETS = os.sep.join(("/k/addons/visualization.shadertoy", "resources/presets.json"))
USERS = {
    "ownshader": False,
    "shader": "/mine.glsl",
    "texture0-sound": False,
    "lastpresetfile": "",
    "presetfile": "",
}


class FakeAddon:
    """An add-on's settings, read and written by type."""

    def __init__(self, store):
        self.store = store

    def getSettingBool(self, key):
        return self.store[key]

    getSettingString = getSettingBool

    def getSettingInt(self, key):
        return 0

    getSettingNumber = getSettingInt

    def getAddonInfo(self, key):
        return "/k/addons/visualization.shadertoy"

    def setSettingBool(self, key, value):
        assert isinstance(value, bool), key
        self.store[key] = value

    def setSettingString(self, key, value):
        assert isinstance(value, str), key
        self.store[key] = value


class ShaderTest(unittest.TestCase):
    def run_action(
        self, enabled, visualiser, strings, store, have=(actions.SHADERTOY,)
    ):
        """Run the action; return the visualisers it set and Waveform's look writes."""
        sets, looks = [], []

        def json_call(method, params=None, parent=None):
            if method == "Settings.SetSettingValue":
                sets.append(params["value"])
            return {"result": {"value": visualiser}}

        def skin_string(key, value=False):
            strings[key] = value or ""

        with mock.patch.multiple(
            actions,
            json_call=json_call,
            skin_string=skin_string,
            infolabel=lambda label: strings.get(label[12:-1], ""),
            condition=lambda expr: True,
            _ensure_addon=lambda addon_id: addon_id in have,
            _waveform_look=looks.append,
        ), mock.patch.object(
            actions.xbmcaddon, "Addon", lambda addon_id: FakeAddon(store)
        ), mock.patch.object(
            actions.xbmcvfs, "translatePath", lambda p: p.replace("special://", "/k/")
        ), mock.patch.object(
            actions.xbmcvfs, "exists", lambda p: False
        ):
            actions.waveform_background(enabled=enabled, shader=SHADER)
        return sets, looks

    def test_on_then_off(self):
        strings, store = {}, dict(USERS)
        sets, _ = self.run_action("true", "visualization.goom", strings, store)
        self.assertEqual(sets, [actions.SHADERTOY])
        self.assertEqual(strings["waveform_restore"], "visualization.goom")
        self.assertEqual(
            store,
            USERS
            | {
                "ownshader": True,
                "shader": OURS,
                "texture0-sound": True,
                "lastpresetfile": PRESETS,
            },
        )
        self.assertEqual(json.loads(strings["shadertoy_look"])["shader"], "/mine.glsl")
        sets, _ = self.run_action("false", actions.SHADERTOY, strings, store)
        self.assertEqual(sets, ["visualization.goom"])
        self.assertEqual(store, USERS)
        self.assertEqual(strings["shadertoy_look"], "")

    def test_repeated_on_keeps_nothing(self):
        strings = {"waveform_restore": "visualization.goom", "shadertoy_look": "{}"}
        store = dict(USERS, shader=OURS)
        sets, _ = self.run_action("true", actions.SHADERTOY, strings, store)
        self.assertEqual(sets, [])
        self.assertEqual(strings["waveform_restore"], "visualization.goom")

    def test_no_shadertoy_falls_back_to_waveform(self):
        strings, store = {}, {}
        sets, looks = self.run_action(
            "true", "", strings, store, have=(actions.WAVEFORM,)
        )
        self.assertEqual(sets, [actions.WAVEFORM])
        self.assertEqual(looks, [actions.WAVEFORM_LOOK])

    def test_repeated_on_after_fallback_asks_nothing(self):
        strings = {"waveform_restore": "visualization.goom", "waveform_look": "1"}
        sets, looks = self.run_action("true", actions.WAVEFORM, strings, {}, have=())
        self.assertEqual((sets, looks), ([], []))
        self.assertEqual(strings["waveform_restore"], "visualization.goom")

    def test_off_leaves_another_visualiser(self):
        sets, _ = self.run_action(
            "false", "visualization.spectrum", {"waveform_restore": "x"}, {}
        )
        self.assertEqual(sets, [])


if __name__ == "__main__":
    unittest.main()
