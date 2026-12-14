"""
Offline checks for waveform_background (script/actions.py) with a skin's shader:
on keeps Shadertoy's own settings and the user's visualiser, then runs the shader;
off gives both back. Run from the helper root:
python tests/waveform_offline.py
"""

import json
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


class FakeAddon:
    """Shadertoy's settings, read and written by type."""

    def __init__(self, store):
        self.store = store

    def getSettingBool(self, key):
        return self.store[key]

    getSettingString = getSettingBool

    def setSettingBool(self, key, value):
        assert isinstance(value, bool), key
        self.store[key] = value

    def setSettingString(self, key, value):
        assert isinstance(value, str), key
        self.store[key] = value


class ShaderTest(unittest.TestCase):
    def run_action(self, enabled, visualiser, strings, store):
        calls = []

        def json_call(method, params=None, parent=None):
            calls.append((method, params))
            return {"result": {"value": visualiser}}

        def skin_string(key, value=False):
            strings[key] = value or ""

        with mock.patch.multiple(
            actions,
            json_call=json_call,
            skin_string=skin_string,
            infolabel=lambda label: strings.get(label[12:-1], ""),
            condition=lambda expr: True,
            _ensure_addon=lambda addon_id: addon_id == actions.SHADERTOY,
        ), mock.patch.object(
            actions.xbmcaddon, "Addon", lambda addon_id: FakeAddon(store)
        ), mock.patch.object(
            actions.xbmcvfs,
            "translatePath",
            lambda path: path.replace("special://", "/k/"),
        ):
            actions.waveform_background(
                enabled=enabled, shader=SHADER if enabled == "true" else ""
            )
        return [
            params for method, params in calls if method == "Settings.SetSettingValue"
        ]

    def test_on_then_off(self):
        strings = {}
        store = {"ownshader": False, "shader": "/mine.glsl", "texture0-sound": False}
        sets = self.run_action("true", "visualization.goom", strings, store)
        self.assertEqual(sets[-1]["value"], actions.SHADERTOY)
        self.assertEqual(strings["waveform_restore"], "visualization.goom")
        self.assertEqual(
            store,
            {
                "ownshader": True,
                "shader": "/k/skin/extras/shaders/waveform.glsl",
                "texture0-sound": True,
            },
        )
        self.assertEqual(json.loads(strings["shadertoy_look"])["shader"], "/mine.glsl")
        sets = self.run_action("false", actions.SHADERTOY, strings, store)
        self.assertEqual(sets[-1]["value"], "visualization.goom")
        self.assertEqual(
            store, {"ownshader": False, "shader": "/mine.glsl", "texture0-sound": False}
        )
        self.assertEqual(strings["shadertoy_look"], "")

    def test_off_leaves_another_visualiser(self):
        strings = {"waveform_restore": "visualization.goom"}
        store = {}
        sets = self.run_action("false", "visualization.spectrum", strings, store)
        self.assertEqual(sets, [])


if __name__ == "__main__":
    unittest.main()
