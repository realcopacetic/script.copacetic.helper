# author: realcopacetic

"""
Entry-point arguments: plugin URLs and RunScript arguments parsed into params.
Called by plugin/main.py, script/main.py, context.py, service/rows.py,
service/serve.py and plugin/areas (labels, metadata).
"""

import re
import urllib.parse as urllib
from typing import Container, Iterable, Iterator

_PLUGIN_KV = re.compile(
    r"([A-Za-z0-9_.%-]+)=(.*?)(?=&+[A-Za-z0-9_.%-]+=|&*$)", re.DOTALL
)
"""Extract k=v; a value runs to the next &KEY= or the end, keeping other raw '&'.
A run of '&' before a key or at the end separates (an empty $VAR leaves '&&' or '&'),
so a value's own trailing '&' is dropped: label "Rock &" → "Rock ", label=& → ""."""


def parse_params(argv: list[str], mode: str = "plugin") -> dict[str, str]:
    """
    Unified argv parser for Kodi plugin + script entry points.
    Plugin URLs may contain raw '&' inside values; RunScript splits on commas
    so multi-token values must be stitched back together.

    :param argv: Raw sys.argv from Kodi entry point.
    :param mode: "plugin" for plugin:// URLs, "script" for RunScript tokens.
    :return: Dict of parsed key-value parameter pairs.
    """
    return parse_plugin_argv(argv) if mode == "plugin" else parse_script_argv(argv)


def parse_plugin_argv(argv: list[str], raw: Container[str] = ()) -> dict[str, str]:
    """
    Parse plugin argv. Accepts '?k=v&k=v' or 'k=v&k=v' in argv[2].
    Preserves raw '&' inside values by splitting only at '&KEY=' ('&&KEY=') or a
    trailing '&'.

    :param argv: sys.argv list; querystring is expected in argv[2].
    :param raw: Keys whose values stay as Kodi passed them, not URL-decoded.
    :return: Dict of parsed key-value parameter pairs.
    """
    q = ""
    if len(argv) >= 3 and argv[2]:
        q = argv[2][1:] if argv[2].startswith("?") else argv[2]
    if not q:
        return {}
    q = q.replace("&amp;", "&")
    return {k: v if k in raw else urllib.unquote(v) for k, v in _PLUGIN_KV.findall(q)}


def parse_script_argv(argv: list[str]) -> dict[str, str]:
    """
    Kodi passes argv[1:] as tokens split on commas. If a value contains commas,
    Kodi has already split it into multiple tokens; tokens without '=' are value
    fragments. We stitch them back onto the previous key's value.

    :param argv: sys.argv list; tokens are expected from argv[1:] onward.
    :return: Dict of parsed key-value parameter pairs.
    """
    return {k: urllib.unquote(v) for k, v in _iter_script_pairs(argv[1:])}


def _iter_script_pairs(tokens: Iterable[str]) -> Iterator[tuple[str, str]]:
    """
    Yield (key, value) pairs from RunScript tokens, stitching comma fragments.
    ['action=foo', 'name=Greatest Hits', ' Vol. 2']  →  ('name', 'Greatest Hits, Vol. 2')

    :param tokens: Iterable of raw RunScript tokens (typically argv[1:]).
    :yields: (key, value) pairs with comma-split fragments re-joined.
    """
    cur_key = None
    cur_val = ""
    for tok in tokens:
        if not tok:
            continue
        if "=" in tok:
            if cur_key is not None:
                yield cur_key, cur_val
            cur_key, cur_val = tok.split("=", 1)
        else:
            if cur_key is not None:
                cur_val = f"{cur_val},{tok}"
    if cur_key is not None:
        yield cur_key, cur_val
