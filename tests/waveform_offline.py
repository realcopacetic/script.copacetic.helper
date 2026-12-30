"""
Offline checks for waveform_background (script/actions.py) with a skin's shader:
on keeps Shadertoy's own settings and the user's visualiser, then plays a copy of it
as the only preset of a presets file of ours; off gives both back, Kodi saving each;
a repeated on keeps nothing; no Shadertoy, or one too old, falls back to Waveform, and
on again asks nothing. Run from the helper root:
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
from resources.lib.shared import shader  # noqa: E402

SHADER = "special://skin/extras/shaders/waveform.glsl"
PRESETS = str(shader.PRESETS)
USERS = {"ownshader": True, "presetfile": "/mine.json"}


class FakeAddon:
    """An add-on's settings, read and written by type."""

    def __init__(self, store, version):
        self.store, self.version = store, version

    def getAddonInfo(self, key):
        return self.version

    def getSettingBool(self, key):
        return self.store[key]

    getSettingString = getSettingBool

    def getSettingInt(self, key):
        return 0

    getSettingNumber = getSettingInt

    def setSettingBool(self, key, value):
        assert isinstance(value, bool), key
        self.store[key] = value

    def setSettingString(self, key, value):
        assert isinstance(value, str), key
        self.store[key] = value


class WriteShaderTest(unittest.TestCase):
    def test_copy_keeps_the_songs_defines(self):
        folder, props = Path(tempfile.mkdtemp()), {}
        glow, line = folder / "glow.glsl", folder / "line.glsl"
        glow.write_text("#define ACCENT vec3(1.0)\n#define ACCENTS 2\nmain\n")
        line.write_text("main\n")
        copy, presets = folder / "kept" / "copy.glsl", folder / "presets.json"
        tint = {"ACCENT": "vec3(0.1, 0.2, 0.3)", "COVER_SMALL": "1.0"}
        tinted = "#define ACCENT vec3(0.1, 0.2, 0.3)\n#define ACCENTS 2\nmain\n"
        with mock.patch.multiple(
            shader,
            SHADER=copy,
            PRESETS=presets,
            xbmcvfs=mock.Mock(translatePath=str),
            window_property=props.__setitem__,
            infolabel=lambda label: props.get("shader_defines", ""),
        ):
            write = shader.write_shader
            self.assertTrue(write(str(glow)))
            self.assertEqual(copy.read_bytes(), glow.read_bytes())
            self.assertEqual(
                json.loads(presets.read_text()),
                {"presets": [["glow", str(copy), "audio", "", "", ""]]},
            )
            self.assertTrue(write(str(glow), tint))
            self.assertEqual(copy.read_text(), tinted)
            self.assertFalse(write(str(glow), tint))
            # A round trip through another style keeps the song's colour.
            self.assertTrue(write(str(line)))
            self.assertTrue(write(str(glow)))
            self.assertEqual(copy.read_text(), tinted)

    def test_included_files_fill_their_lines(self):
        folder = Path(tempfile.mkdtemp())
        style, copy = folder / "style.glsl", folder / "copy.glsl"
        style.write_text('// Style\n#include "shared.glsl"\nmain\n')
        (folder / "shared.glsl").write_text("#define DARKEN 0.6\niChannel1 \\1\n")
        presets = folder / "presets.json"
        with mock.patch.multiple(
            shader,
            SHADER=copy,
            PRESETS=presets,
            PICTURE=folder / "picture.png",
            xbmcvfs=mock.Mock(translatePath=str),
            window_property=mock.Mock(),
        ):
            self.assertTrue(shader.write_shader(str(style), {"DARKEN": "0.2"}))
            filled = "// Style\n#define DARKEN 0.2\niChannel1 \\1\n\nmain\n"
            self.assertEqual(copy.read_text(), filled)
            preset = json.loads(presets.read_text())["presets"][0]
            self.assertEqual(preset[3], str(folder / "picture.png"))
            (folder / "shared.glsl").unlink()
            with self.assertRaises(OSError):
                shader.write_shader(str(style), {})
            # A folder in the name: read if there, else as unreadable as any other.
            style.write_text('#include "parts/shared.glsl"\n')
            with self.assertRaises(OSError):
                shader.write_shader(str(style), {})
            (folder / "parts").mkdir()
            (folder / "parts" / "shared.glsl").write_text("part")
            self.assertTrue(shader.write_shader(str(style), {}))
            self.assertEqual(copy.read_text(), "part\n")

    def test_a_shader_that_draws_the_songs_picture(self):
        folder = Path(tempfile.mkdtemp())
        ink, line, blur = (folder / name for name in ("ink.glsl", "line.glsl", "b.png"))
        ink.write_text("iChannel1\n")
        line.write_text("main\n")
        blur.write_bytes(b"blur")
        picture, presets = folder / "picture.png", folder / "presets.json"
        with mock.patch.multiple(
            shader,
            SHADER=folder / "copy.glsl",
            PRESETS=presets,
            PICTURE=picture,
            xbmcvfs=mock.Mock(translatePath=str),
            window_property=mock.Mock(),
            infolabel=lambda label: "",
        ):
            write = shader.write_shader
            channel = lambda: json.loads(presets.read_text())["presets"][0][3]
            # A style that draws none leaves the picture alone.
            self.assertTrue(write(str(line), {}, str(blur)))
            self.assertFalse(picture.exists())
            self.assertEqual(channel(), "")
            # Chosen before any song: black, as a missing file stops every preset.
            self.assertTrue(write(str(ink)))
            self.assertEqual(picture.read_bytes(), shader.NO_PICTURE)
            self.assertEqual(channel(), str(picture))
            self.assertTrue(write(str(ink), {}, str(blur)))
            self.assertEqual(picture.read_bytes(), b"blur")
            self.assertFalse(write(str(ink), {}, str(blur)))
            self.assertFalse(write(str(ink)))
            # A song with no art.
            self.assertTrue(write(str(ink), {}, ""))
            self.assertEqual(picture.read_bytes(), shader.NO_PICTURE)


class ShaderTest(unittest.TestCase):
    unread, version = None, "22.1.2"

    def run_action(
        self, enabled, visualiser, strings, store, have=(actions.SHADERTOY,)
    ):
        """Run the action; return the visualisers it set and Waveform's look writes."""
        sets, looks = [], []
        self.write = mock.Mock(side_effect=self.unread)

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
            write_shader=self.write,
        ), mock.patch.object(actions.log, "execute") as execute, mock.patch.object(
            actions.xbmcaddon, "Addon", lambda addon_id: FakeAddon(store, self.version)
        ):
            actions.waveform_background(enabled=enabled, shader=SHADER)
        saves = [mock.call("Skin.Reset(set_kodi_setting)")] * len(sets)
        self.assertEqual(execute.mock_calls, saves)
        return sets, looks

    def test_on_then_off(self):
        strings, store = {}, dict(USERS)
        sets, _ = self.run_action("true", "visualization.goom", strings, store)
        self.assertEqual(sets, [actions.SHADERTOY])
        self.assertEqual(strings["waveform_restore"], "visualization.goom")
        self.assertEqual(store, {"ownshader": False, "presetfile": PRESETS})
        self.write.assert_called_once_with(SHADER)
        self.assertEqual(json.loads(strings["shadertoy_look"]), USERS)
        sets, _ = self.run_action("false", actions.SHADERTOY, strings, store)
        self.assertEqual(sets, ["visualization.goom"])
        self.assertEqual(store, USERS)
        self.assertEqual(strings["shadertoy_look"], "")

    def test_repeated_on_keeps_nothing(self):
        strings = {"waveform_restore": "visualization.goom", "shadertoy_look": "{}"}
        store = {"ownshader": False, "presetfile": PRESETS}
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

    def test_an_unread_shader_falls_back_to_waveform(self):
        self.unread = FileNotFoundError
        sets, _ = self.run_action(
            "true", "", {}, {}, have=(actions.SHADERTOY, actions.WAVEFORM)
        )
        self.assertEqual(sets, [actions.WAVEFORM])

    def test_an_old_shadertoy_falls_back_to_waveform(self):
        both = (actions.SHADERTOY, actions.WAVEFORM)
        for self.version, visualiser in (
            ("21.0.2", actions.WAVEFORM),
            ("22.1.1", actions.WAVEFORM),
            ("22.1.1.2", actions.WAVEFORM),
            ("22.1.2", actions.SHADERTOY),
            ("22.1.2.1", actions.SHADERTOY),
            ("22.1.10", actions.SHADERTOY),
            ("23.0.0", actions.SHADERTOY),
        ):
            with self.subTest(self.version):
                strings, store = {}, dict(USERS)
                sets, _ = self.run_action("true", "x", strings, store, have=both)
                self.assertEqual(sets, [visualiser])
                self.assertEqual(strings["waveform_restore"], "x")
                if visualiser == actions.WAVEFORM:
                    self.assertEqual(store, USERS)
                    self.assertNotIn("shadertoy_look", strings)

    def test_an_old_shadertoy_already_running_ours_stays(self):
        self.version = "22.1.1"
        strings = {"waveform_restore": "visualization.goom", "shadertoy_look": "{}"}
        store = {"ownshader": False, "presetfile": PRESETS}
        sets, looks = self.run_action("true", actions.SHADERTOY, strings, store)
        self.assertEqual((sets, looks), ([], []))
        self.assertEqual(strings["waveform_restore"], "visualization.goom")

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
