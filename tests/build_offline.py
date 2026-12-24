"""
Run the helper's builder pipeline outside Kodi against a skin directory.

Kodi modules are replaced by the small stubs below; any other Kodi name
imports, so every helper module loads, but fails loudly once called. Outputs
never touch the skin.
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import types
import xml.etree.ElementTree as ET
from pathlib import Path

HELPER = Path(__file__).resolve().parents[1]
LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR")


def fail(message: str) -> None:
    """Print ``message`` to stderr and exit 2: the harness itself failed."""
    print(message, file=sys.stderr)
    sys.exit(2)


class Unstubbed:
    """A Kodi name no stub gives: importable and subclassable, failing once called."""

    def __init__(self, *args, **kwargs):
        raise NotImplementedError(f"{type(self).__qualname__} is not stubbed")


def _module(name: str, **attrs) -> None:
    """Register a stub module under ``name``; any other name gives an ``Unstubbed``."""
    module = types.ModuleType(name)
    module.__dict__.update(attrs)

    def missing(attr: str) -> type:
        if attr.startswith("__"):
            raise AttributeError(attr)
        stub = type(attr, (Unstubbed,), {"__qualname__": f"{name}.{attr}"})
        setattr(module, attr, stub)
        return stub

    module.__getattr__ = missing
    sys.modules[name] = module


def install_stubs(
    helper: Path, stage: Path, out: Path, verbose: bool
) -> dict[str, int]:
    """
    Stub ``xbmc*`` modules: special:// paths map to ``stage`` and ``out``,
    logs go to stdout, settings come from the add-on's settings.xml defaults
    and strings from its en_gb strings.po.

    :param helper: Helper add-on root.
    :param stage: Scratch skin root holding templates and generated XML.
    :param out: Directory receiving add-on profile files.
    :param verbose: Print DEBUG lines too.
    :return: Counter dict of log lines per level name.
    """
    addon = ET.parse(helper / "addon.xml").getroot()
    addon_id = addon.get("id")
    settings = {
        s.get("id"): s.findtext("default", "")
        for s in ET.parse(helper / "resources" / "settings.xml").iter("setting")
    }
    po = helper / "resources/language/resource.language.en_gb/strings.po"
    entries = re.findall(r'msgctxt "#(\d+)"\nmsgid "(.*)"', po.read_text("utf-8"))
    escapes = {"n": "\n", "t": "\t"}  # and \" \\ as themselves, as Kodi reads them
    strings = {
        int(i): re.sub(r'\\(["\\nt])', lambda m: escapes.get(m[1], m[1]), text)
        for i, text in entries
    }
    roots = {
        f"special://profile/addon_data/{addon_id}/": out,
        "special://profile/": out / "profile",
        "special://masterprofile/": out / "masterprofile",
        "special://database/": out / "profile" / "Database",
        "special://thumbnails": out / "profile" / "Thumbnails",
        "special://skin/": stage,
    }
    # Kodi makes the Thumbnails folder at start; the lookup database sits under it.
    roots["special://thumbnails"].mkdir(parents=True, exist_ok=True)
    counts = dict.fromkeys(LEVELS, 0)
    properties = {}

    def translate_path(path: str) -> str:
        prefix = next(p for p in roots if path.startswith(p))
        return str(roots[prefix] / path.removeprefix(prefix).lstrip("/"))

    def rmdir(path: str, force: bool = False) -> bool:
        # Omega: force deletes a folder only with a trailing slash, else unlinks it.
        try:
            if not force:
                os.rmdir(path)
            elif path.endswith("/"):
                shutil.rmtree(path)
            else:
                os.unlink(path)
        except OSError:
            return False
        return True

    def log(message: str, level: int = 0) -> None:
        counts[LEVELS[level]] += 1
        if level or verbose:
            print(f"{LEVELS[level]:7} {message}")

    class Addon:
        def getAddonInfo(self, key: str) -> str:
            info = {"id": addon_id, "path": str(helper), "name": addon_id}
            return (info | {"version": addon.get("version")})[key]

        def getSettingBool(self, key: str) -> bool:
            return settings[key] == "true"

        def getLocalizedString(self, string_id: int) -> str:
            return strings[string_id]

    class Window:
        def __init__(self, window_id: int = 10000):
            self._props = properties.setdefault(window_id, {})

        def getProperty(self, key: str) -> str:
            return self._props.get(key, "")

        def setProperty(self, key: str, value: str) -> None:
            self._props[key] = value

        def clearProperty(self, key: str) -> None:
            self._props.pop(key, None)

    _module(
        "xbmc",
        LOGDEBUG=0,
        LOGINFO=1,
        LOGWARNING=2,
        LOGERROR=3,
        PLAYLIST_MUSIC=0,
        PLAYLIST_VIDEO=1,
        PlayList=lambda kind: None,
        log=log,
        getCondVisibility=lambda condition: False,
        executeJSONRPC=lambda request: '{"result": {}}',
        # Omega, the target (utilities.kodi_major); every other label is empty.
        getInfoLabel=lambda label: {"System.BuildVersion": "21.3 (21.3.0)"}.get(
            label, ""
        ),
        getLocalizedString=lambda string_id: f"#{string_id}",  # windows/browse.py
        getRegion=lambda key: {"dateshort": "%-d/%-m/%Y", "time": "%H:%M:%S"}.get(
            key, ""  # Kodi's for an unknown key
        ),
        executebuiltin=lambda action, wait=False: log(f"builtin: {action}"),
    )
    _module("xbmcaddon", Addon=Addon)
    _module(
        "xbmcgui",
        Dialog=lambda: None,
        ListItem=type("ListItem", (), {}),
        Window=Window,
        getCurrentWindowDialogId=lambda: 9999,
        getCurrentWindowId=lambda: 10000,
    )
    _module(
        "xbmcvfs",
        delete=lambda path: Path(path).unlink(missing_ok=True),
        # Omega: a trailing slash asks CDirectory::Exists, else CFile::Exists.
        exists=lambda path: getattr(
            Path(path), "is_dir" if path.endswith("/") else "is_file"
        )(),
        rmdir=rmdir,
        translatePath=translate_path,
    )
    _module(
        "xbmcplugin",
        addSortMethod=None,
        setContent=None,
        setPluginCategory=None,
    )
    return counts


def build(
    skin: Path,
    out: Path,
    state: Path | None,
    helper: Path,
    verbose: bool,
    pieces: Path | None = None,
) -> dict[str, int]:
    """
    Build every output for ``skin`` into ``out``: ``16x9/*.xml`` plus
    ``runtime_state.json`` and ``resolver_cache.json`` (the skin's own, by these names).

    :param skin: Skin root; its ``extras/templates`` may be missing (C1).
    :param out: Output directory; previous outputs in it are replaced.
    :param state: Runtime state to start from; None seeds defaults.
    :param helper: Helper add-on root to import the builders from.
    :param verbose: Print DEBUG log lines.
    :param pieces: File to save the build's template groups to, for a release zip.
    :return: Counter dict of log lines per level name.
    """
    skin, out = skin.resolve(), out.resolve()
    if out.is_relative_to(skin):
        fail(f"refusing to write inside the skin: {out}")
    out.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(out / "16x9", ignore_errors=True)
    names = "runtime_state.json", "resolver_cache.json"
    for name in names:
        (out / name).unlink(missing_ok=True)

    with tempfile.TemporaryDirectory() as tmp:
        stage, profile = Path(tmp, "skin"), Path(tmp, "profile")
        templates = Path("extras") / "templates"
        if (skin / templates).is_dir():  # C1 has none yet
            shutil.copytree(skin / templates, stage / templates)
        (stage / "16x9").mkdir(parents=True)
        shutil.copy(skin / "addon.xml", stage)  # cache_stamp reads the skin's id
        profile.mkdir()
        counts = install_stubs(helper, stage, profile, verbose)
        sys.path.insert(0, str(helper))
        from resources.lib.builders.build_elements import BuildElements
        from resources.lib.shared import utilities as u

        # The skin's own pair; older helpers (--helper-base) share one for every skin.
        files = (
            (u.runtime_state_path(), u.resolver_cache_path())
            if hasattr(u, "runtime_state_path")
            else (u.RUNTIME_STATE, u.RESOLVER_CACHE)
        )
        if state:
            shutil.copyfile(state, files[0])
        BuildElements().run()
        shutil.copytree(stage / "16x9", out / "16x9")
        for path, name in zip(files, names):
            shutil.copyfile(path, out / name)
        if pieces:
            shutil.copyfile(u.build_pieces_path(), pieces)
    return counts


def build_isolated(
    skin: Path, out: Path, helper: Path = HELPER, state: Path | None = None
) -> str:
    """
    Run this script in a fresh interpreter, since the helper resolves its
    profile paths at import time; exit 2 if the build fails or logs an error.

    :param skin: Skin root to build.
    :param out: Output directory.
    :param helper: Helper root providing the builders.
    :param state: Optional runtime state to start from.
    :return: The build's closing summary line.
    """
    cmd = [sys.executable, __file__, skin, out, "--helper", helper]
    cmd += ["--state", state] if state else []
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode:
        fail(f"build failed for {skin}:\n{result.stdout}{result.stderr}")
    return result.stdout.rstrip().rpartition("\n")[2]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    parser.add_argument("skin", type=Path, help="skin root directory")
    parser.add_argument("out", type=Path, help="output directory")
    parser.add_argument("--state", type=Path, help="runtime_state.json to start from")
    parser.add_argument("--pieces", type=Path, help="save the build's template groups")
    parser.add_argument("--helper", type=Path, default=HELPER, help="helper root")
    parser.add_argument("-v", "--verbose", action="store_true", help="show DEBUG")
    args = parser.parse_args()
    counts = build(
        args.skin, args.out, args.state, args.helper, args.verbose, args.pieces
    )
    print(", ".join(f"{n} {level.lower()}" for level, n in counts.items()))
    sys.exit(bool(counts["ERROR"]))


if __name__ == "__main__":
    main()
