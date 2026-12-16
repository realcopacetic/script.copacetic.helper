# author: realcopacetic

"""
The debug action import_timing: times each module a plugin call imports, as a fresh
plugin interpreter loads it, and logs the twenty slowest, for one info=, to set devices
side by side.
"""

import importlib
import sys
import time
from collections.abc import Callable
from importlib import _bootstrap
from pathlib import Path
from types import ModuleType

from resources.lib.shared import logger as log

PLUGIN = Path(__file__).resolve().parents[3] / "plugin.py"
TOP = 20


def time_plugin_imports(info: str) -> None:
    """
    Import what plugin.py and the lookup of one info's handler import, each module timed
    with (cumulative) and without (self) what it imports; log the slowest by self time.
    """
    before = dict(sys.modules)
    loaded = list(before)
    # Every module from the helper's first on came with this RunScript's own imports;
    # Kodi's, loaded before the script ran, stay loaded, as in a plugin call.
    for name in loaded[loaded.index("resources") :]:
        del sys.modules[name]

    rows = {}
    roots = [["plugin.py", 0.0], [f"{info} lookup", 0.0]]
    stack = [roots[0]]
    find_and_load = _bootstrap._find_and_load_unlocked

    def timed(name: str, import_: Callable) -> ModuleType:
        entry, parent = [name, 0.0], stack[-1]
        stack.append(entry)
        start = time.perf_counter()
        try:
            return find_and_load(name, import_)
        finally:
            spent = time.perf_counter() - start
            stack.pop()
            parent[1] += spent
            # An optional import that failed still cost its search.
            label = name if name in sys.modules else f"{name} (not found)"
            rows[label] = (spent - entry[1], spent, parent[0])

    code = compile(PLUGIN.read_bytes(), str(PLUGIN), "exec")
    # The import system calls this for every module not yet in sys.modules, the span
    # python -X importtime reports.
    _bootstrap._find_and_load_unlocked = timed
    try:
        exec(code, {"__name__": "plugin"})
        stack[:] = [roots[1]]
        # What registry.info_handler imports for a plugin call (lean).
        registry = importlib.import_module("resources.lib.plugin.registry")
        registry.area_handlers(registry.ROUTES[info.strip().lower()])
    finally:
        _bootstrap._find_and_load_unlocked = find_and_load
        # Back to the modules this interpreter ran, so it ends on its own copies.
        for name in sys.modules.keys() - before.keys():
            del sys.modules[name]
        sys.modules.update(before)

    total = sum(spent for _, spent in roots)
    lines = [
        f"Import timing, info={info}: {len(rows)} modules in {total * 1000:.0f}ms "
        f"(Python {sys.version.split()[0]}); the {TOP} slowest by self time "
        "(self, cumulative, module, imported by):"
    ]
    slowest = sorted(rows.items(), key=lambda row: row[1][0], reverse=True)[:TOP]
    for name, (own, spent, parent) in slowest:
        lines.append(f"{own * 1000:8.1f}ms {spent * 1000:8.1f}ms  {name}  < {parent}")
    log.info("\n".join(lines))
