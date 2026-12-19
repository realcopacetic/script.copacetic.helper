# author: realcopacetic

"""
Kodi favourites read as Kodi reads them (exec strings ported from Omega and Piers)
and the library item each one opens. Used by the artwork handler and the browse window.
"""

import re
import time
from urllib.parse import quote

from resources.lib.plugin.registry import LOG_TAG
from resources.lib.shared import logger as log
from resources.lib.shared.utilities import home, json_call, kodi_major, window_property

# Library folders a favourite opens; an all-seasons or all-albums node is the parent.
_SHOW_NODE = (
    r"videodb://(?:inprogresstvshows|tvshows/(?:titles|(?!titles/)[a-z]+/[^/]+))"
    r"/(\d+)/"
)
_ARTIST_NODE = r"musicdb://(?:artists|(?:genres|roles|sources)/\d+)/"
_DB_FOLDERS = (
    (re.compile(_SHOW_NODE + r"(?:-1/)?$"), "tvshow"),
    (re.compile(r"videodb://movies/sets/(\d+)/$"), "set"),
    (re.compile(_ARTIST_NODE + r"(\d+)/(?:-1/)?$"), "artist"),
    (
        re.compile(
            rf"(?:{_ARTIST_NODE}-?\d+|musicdb://(?:albums|compilations"
            r"|recentlyaddedalbums|recentlyplayedalbums|(?:original)?years/\d+))"
            r"/(\d+)/$"
        ),
        "album",
    ),
)
_SEASON = re.compile(_SHOW_NODE + r"(\d+)/$")
# The video library stores a stack whole as the file name; Omega an archive member too.
_WHOLE_NAME = ("stack://",)
_OMEGA_WHOLE_NAME = ("stack://", "rar://", "zip://")
_FILE_LIBRARIES = (
    ("VideoLibrary.GetMovies", "movie"),
    ("VideoLibrary.GetEpisodes", "episode"),
    ("VideoLibrary.GetMusicVideos", "musicvideo"),
    ("AudioLibrary.GetSongs", "song"),
)
_FILE_TYPES = {dbtype for _, dbtype in _FILE_LIBRARIES}
# Which parameter holds the target, as CFavouritesURL::Parse reads it.
_TARGET_PARAM = {"playmedia": 0, "activatewindow": 1}


def _unquote(param: str) -> str:
    """
    Trim a parameter's wrapping quotes as SplitParams does, or its name="value"
    style's: Piers keeps name=value (erase(pos, 1)), Omega cuts to name= (erase(pos)).

    :param param: A parameter as split, its quote characters kept.
    :return: The parameter.
    """
    if len(param) > 1 and param[0] == '"' and param[-1] == '"':
        return param[1:-1]
    if len(param) > 3 and param[-1] == '"':
        quote = param.find('"')
        if 1 < quote < len(param) - 1 and param[quote - 1] == "=":
            return param[:quote] + (param[quote + 1 : -1] if kodi_major() > 21 else "")
    return param


def _split_params(text: str) -> list[str]:
    """
    Kodi's SplitParams (Omega ExecString.cpp:62-157, Piers Util.cpp:1090), line for
    line: commas split outside quotes and brackets, \\ escapes only " and \\, quote
    characters stay but a wrapping pair, spaces trim only outside quotes.

    :param text: The text between the function's brackets.
    :return: The parameters.
    """
    in_quotes, last_escaped, in_function, white_space_pos = False, False, 0, 0
    parameter, parameters = "", []
    for pos, ch in enumerate(text):
        escaped = pos > 0 and text[pos - 1] == "\\" and not last_escaped
        last_escaped = escaped
        if in_quotes:
            if ch == '"' and not escaped:
                in_quotes = False
        else:
            if ch == '"' and not escaped:
                in_quotes = True
            if in_function and ch == ")":
                in_function -= 1
            if ch == "(":
                in_function += 1
            if not in_function and ch == ",":
                if white_space_pos:
                    parameter = parameter[:white_space_pos]
                parameters.append(_unquote(parameter))
                parameter, white_space_pos = "", 0
                continue
        if ch in '"\\' and escaped:
            parameter = parameter[:-1] + ch
            continue
        if ch == " " and not in_quotes:
            if not parameter:
                continue
            if not white_space_pos:
                white_space_pos = len(parameter)
        else:
            white_space_pos = 0
        parameter += ch
    if white_space_pos:
        parameter = parameter[:white_space_pos]
    parameter = _unquote(parameter)
    return [*parameters, parameter] if parameter or parameters else parameters


def deparamify(param: str) -> str:
    """
    Kodi's StringUtils::DeParamify: a parameter still wrapped in quotes loses them
    and its \\" and \\\\ escapes, as CFavouritesURL::Parse reads a favourite's target.

    :param param: A parameter as SplitParams gives it.
    :return: The parameter.
    """
    if len(param) > 1 and param[0] == '"' and param[-1] == '"':
        return param[1:-1].replace('\\"', '"').replace("\\\\", "\\")
    return param


def split_exec(exec_string: str) -> tuple[str, list[str]]:
    """
    An exec string's builtin and parameters, as Kodi's SplitExecFunction reads
    them (ExecString.cpp:159-179), the builtin lower case as CExecString keeps it.

    :param exec_string: The whole action, e.g. a favourite's.
    :return: (builtin, its parameters).
    """
    start, end = exec_string.find("("), exec_string.rfind(")")
    if start < 0 or end < 0:
        return exec_string.strip().lower(), []
    # Omega's substr takes the rest when the ) comes first
    params = exec_string[start + 1 : end] if end > start else exec_string[start + 1 :]
    return exec_string[:start].strip().lower(), _split_params(params)


def favourite_target(path: str) -> str:
    """
    The media path a favourite runs: PlayMedia's first parameter or
    ActivateWindow's second, as CFavouritesURL::Parse reads them.

    :param path: The favourite's ListItem.FileNameAndPath, URL-decoded.
    :return: The target, or "" for any other action.
    """
    function, params = split_exec(path.removeprefix("favourites://").rstrip("/"))
    index = _TARGET_PARAM.get(function)
    if index is None or index >= len(params):
        return ""
    return deparamify(params[index])


def listed_path(path: str) -> str:
    """
    A favourite's path as Kodi lists it (ListItem.FileNameAndPath): the exec
    string encoded as CURL::Encode does, which keeps only alphanumerics and -_.!().

    :param path: The favourite's ListItem.FileNameAndPath, URL-decoded.
    :return: The listed path, hex in upper case (String.IsEqual ignores case).
    """
    exec_string = path.removeprefix("favourites://").removesuffix("/")
    return f"favourites://{quote(exec_string, safe='!()').replace('~', '%7E')}/"


def _rows(method: str, key: str, **kwargs) -> list[dict] | None:
    """
    A JSON-RPC list call's rows.

    :param method: JSON-RPC method.
    :param key: The result's list field.
    :param kwargs: json_call arguments.
    :return: The rows, or None when the call errored.
    """
    response = json_call(method, parent="favourite", **kwargs)
    return None if "error" in response else response["result"].get(key, [])


def _season_key(tvshowid: int, season: int) -> str | None:
    """
    A show's season by its number.

    :param tvshowid: Library show id.
    :param season: Season number.
    :return: "season:<seasonid>", "" when the show has no such season, None on error.
    """
    seasons = _rows(
        "VideoLibrary.GetSeasons",
        "seasons",
        properties=["season"],
        params={"tvshowid": tvshowid},
    )
    if seasons is None:
        return None
    return next(
        (f"season:{r['seasonid']}" for r in seasons if r["season"] == season), ""
    )


def _file_key(file: str) -> str | None:
    """
    A file's library item, found in the library databases by its folder and
    name (the path and filename rules), so no share is touched. The rules
    match with LIKE, so a row counts only when its file is this one.

    :param file: Media file path.
    :return: "<dbtype>:<dbid>", "" when no library holds it, None on error.
    """
    cut = max(file.rfind("/"), file.rfind("\\")) + 1
    split = [
        {"field": "path", "operator": "is", "value": file[:cut]},
        {"field": "filename", "operator": "is", "value": file[cut:]},
    ]
    whole = [{"field": "filename", "operator": "is", "value": file}]
    whole_name = _WHOLE_NAME if kodi_major() > 21 else _OMEGA_WHOLE_NAME
    for method, dbtype in _FILE_LIBRARIES:
        # The video library keeps such a file whole, music splits it
        video_whole = file.startswith(whole_name) and dbtype != "song"
        rules = whole if video_whole else split
        rows = _rows(
            method, f"{dbtype}s", properties=["file"], query_filter={"and": rules}
        )
        if rows is None:
            return None
        if found := next((r for r in rows if r["file"] == file), None):
            return f"{dbtype}:{found[f'{dbtype}id']}"
    return ""


def _target_key(target: str) -> str | None:
    """
    The library item a favourite's target names, from its db path or its file.

    :param target: The favourite's target path.
    :return: "<dbtype>:<dbid>", "" when it names none, None on a lookup error.
    """
    db_path = target.startswith(("videodb://", "musicdb://"))
    path = target.partition("?")[0] if db_path else target
    for pattern, dbtype in _DB_FOLDERS:
        if match := pattern.match(path):
            return f"{dbtype}:{match[1]}"
    if match := _SEASON.match(path):
        return _season_key(int(match[1]), int(match[2]))
    if not path or db_path or path.startswith("plugin://"):
        return ""
    return _file_key(path)


def forget(path: str, dbtype: str) -> None:
    """
    A favourite whose item the library has lost: a file's answer is dropped to
    look it up again; a folder's, read from its path, is kept as none.

    :param path: The favourite's ListItem.FileNameAndPath, URL-decoded.
    :param dbtype: The lost item's library type.
    """
    window_property(f"favourite:{path}", "" if dbtype in _FILE_TYPES else "none")


def library_key(path: str) -> str:
    """
    A favourite's library item, kept in a Home property for the session
    (favourites rarely change); a lookup that errored is not kept.

    :param path: The favourite's ListItem.FileNameAndPath, URL-decoded.
    :return: "<dbtype>:<dbid>", or "" when it names none.
    """
    start = time.perf_counter()
    prop = f"favourite:{path}"
    if cached := home().getProperty(prop):
        key = "" if cached == "none" else cached
    else:
        if (key := _target_key(favourite_target(path))) is not None:
            window_property(prop, key or "none")
    ms = (time.perf_counter() - start) * 1000
    log.debug(
        f"{LOG_TAG} → favourite: {path} → "
        f"{key or ('lookup failed' if key is None else 'no library item')}"
        f"{' (cached)' if cached else ''} in {ms:.0f}ms"
    )
    return key or ""
