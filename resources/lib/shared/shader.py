# author: realcopacetic

"""
The skin's Shadertoy shader as Shadertoy plays it: a copy in our own folder, so its
#defines can carry the song's colour, the song's picture for one that draws it, and the
presets file that names both. Used by waveform_background and artwork serves.
"""

import base64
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
PICTURE = Path(ADDONDATA, "shadertoy.png")
# One black pixel: Shadertoy plays none of a presets file that names a missing picture.
NO_PICTURE = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAAAAAA6fptVAAAACklEQVR4nGNgAAAA"
    "AgABSK+kcQAAAABJRU5ErkJggg=="
)


def write_shader(
    source: str, defines: dict[str, str] | None = None, picture: str | None = None
) -> bool:
    """
    Copy a skin's shader to SHADER, its #include "file" lines filled in and some of its
    #defines given new values (one it doesn't have is left out), as the only preset of
    PRESETS; one that reads iChannel1 gets PICTURE there.

    :param source: The skin's shader file, special:// paths included.
    :param defines: #define name → value, kept for the next style; None for the kept.
    :param picture: The PNG PICTURE copies, empty for black; None for the kept.
    :return: Whether the shader or its picture changed.
    """
    if defines is None:
        kept = infolabel("Window(home).Property(shader_defines)")
        defines = json.loads(kept or "{}")
    else:
        window_property("shader_defines", json.dumps(defines))
    path = Path(xbmcvfs.translatePath(source))
    text = re.sub(
        r'(?m)^#include "(.+)"$',
        lambda line: path.with_name(line[1]).read_text(encoding="utf-8"),
        path.read_text(encoding="utf-8"),
    )
    for name, value in defines.items():
        text = re.sub(rf"(?m)^#define {name} .*$", f"#define {name} {value}", text)
    pictured = "iChannel1" in text
    changed = False
    if pictured and (picture is not None or not PICTURE.is_file()):
        data = Path(xbmcvfs.translatePath(picture)).read_bytes() if picture else b""
        changed = _replace(PICTURE, data or NO_PICTURE)
    channels = ["audio", str(PICTURE) if pictured else "", "", ""]
    preset = [Path(source).stem, str(SHADER), *channels]
    _replace(PRESETS, json.dumps({"presets": [preset]}).encode())
    return _replace(SHADER, text.encode()) or changed


def _replace(path: Path, data: bytes) -> bool:
    """Write a file unless it holds the bytes already; whether it was written."""
    if path.is_file() and path.read_bytes() == data:
        return False
    replace_file(path, data)
    return True
