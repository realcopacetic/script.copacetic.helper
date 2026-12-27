# author: realcopacetic

"""
The skin's Shadertoy shader as Shadertoy plays it: a copy in our own folder, so its
#defines can carry the song's colour, and the presets file that names it. Used by
waveform_background and artwork serves.
"""

import json
import re
from pathlib import Path

import xbmcvfs

from resources.lib.shared.utilities import (
    ADDONDATA,
    infolabel,
    replace_file,
    window_property,
)

SHADER = Path(ADDONDATA, "shadertoy.glsl")
PRESETS = Path(ADDONDATA, "shadertoy.json")


def write_shader(source: str, defines: dict[str, str] | None = None) -> bool:
    """
    Copy a skin's shader to SHADER with the values of some of its #defines replaced
    (one it doesn't have is left out), as the only preset of PRESETS.

    :param source: The skin's shader file, special:// paths included.
    :param defines: #define name → value, kept for the next style; None for the kept.
    :return: Whether the copy changed.
    """
    if defines is None:
        kept = infolabel("Window(home).Property(shader_defines)")
        defines = json.loads(kept or "{}")
    else:
        window_property("shader_defines", json.dumps(defines))
    text = Path(xbmcvfs.translatePath(source)).read_text(encoding="utf-8")
    for name, value in defines.items():
        text = re.sub(rf"(?m)^#define {name} .*$", f"#define {name} {value}", text)
    preset = [Path(source).stem, str(SHADER), "audio", "", "", ""]
    _replace(PRESETS, json.dumps({"presets": [preset]}))
    return _replace(SHADER, text)


def _replace(path: Path, text: str) -> bool:
    """Write a file unless it holds the text already; whether it was written."""
    data = text.encode()
    if path.is_file() and path.read_bytes() == data:
        return False
    replace_file(path, data)
    return True
