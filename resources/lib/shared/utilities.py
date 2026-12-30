# author: realcopacetic

"""
Base utilities every part of the helper imports: add-on paths, Kodi window
and JSON-RPC wrappers, playlists, cache clearing, file names as Kodi cleans
them, and value parsing.
"""

import json
import os
import random
import re
import string
import sys
import time
import unicodedata
import urllib.parse as urllib
from contextlib import suppress
from contextvars import ContextVar
from functools import cache
from pathlib import Path
from threading import Lock
from typing import Any, Iterable

import xbmc
import xbmcvfs
from xbmcgui import (
    Dialog,
    ListItem,
    Window,
    getCurrentWindowDialogId,
    getCurrentWindowId,
)
from xbmcplugin import addSortMethod, setContent, setPluginCategory

from resources.lib.shared import logger as log
from resources.lib.shared.logger import ADDON, ADDON_ID
from resources.lib.shared.notices import CACHE_CLEARED, CACHE_VERSION

THUMB_DB = xbmcvfs.translatePath("special://thumbnails")
# Kodi draws an image under its Thumbnails folder as it is, with no cached copy of its
# own (TextureCache.cpp IsCachedImage), so the helper's images are kept there.
IMAGES = str(Path(THUMB_DB, ADDON_ID))
BLURS = str(Path(IMAGES, "blur"))
CROPS = str(Path(IMAGES, "crop"))
TEXTS = str(Path(IMAGES, "text"))
COMMONS = str(Path(IMAGES, "commons"))

ADDONDATA = xbmcvfs.translatePath(f"special://profile/addon_data/{ADDON_ID}/")
TEMPS = str(Path(ADDONDATA) / "temp")
# Kept with the images, which profiles that share media info also share.
LOOKUPS = str(Path(IMAGES, "_lookup.db"))
# The count of Clears (cache_version), kept outside the folders Clear empties.
CACHE_VERSION_FILE = Path(IMAGES, "cache_version.txt")
# Where older helpers kept the count and the lookup database, per profile.
OLD_LOOKUPS = tuple(
    Path(ADDONDATA, name)
    for name in ("cache_version.txt", "_lookup.db", "_lookup.db-wal", "_lookup.db-shm")
)
# Kodi's full-screen windows: video, game, the music visualisation and the picture
# slideshow. A screensaver isn't one: the window it wakes to stays drawn behind it.
FULL_SCREEN = (
    "Window.IsActive(fullscreenvideo) | Window.IsActive(fullscreengame) | "
    "Window.IsActive(visualisation) | Window.IsActive(slideshow)"
)
# A title's version part, dropped for matching: "(feat. …)", "[Remaster]", " - Live"
VERSION = re.compile(r"(?<=\S)\s*[(\[].*|\s+-\s.*")
# A song title's last (…), […] or " - …" naming a version, for song_version
_VERSION_WORD = (
    r"\b(?:mix|remix|edit|remaster(?:ed)?|version|live|acoustic|demo|take\s*\d+"
    r"|session|mono|stereo|instrumental|radio|extended|single|dub|unplugged"
    r"|feat\.|ft\.)(?!\w)"
)
_SONG_VERSION = re.compile(
    rf"""(.*\S) \s* (?:
        \( ([^()]* {_VERSION_WORD} [^()]*) \)
        | \[ ([^\[\]]* {_VERSION_WORD} [^\[\]]*) \]
        | \s-\s (.* {_VERSION_WORD} .*)
    )""",
    re.IGNORECASE | re.VERBOSE,
)

# DBType: details method; its id and result keys are f"{type}id", f"{type}details"
DETAILS = {
    "movie": "VideoLibrary.GetMovieDetails",
    "set": "VideoLibrary.GetMovieSetDetails",
    "tvshow": "VideoLibrary.GetTVShowDetails",
    "season": "VideoLibrary.GetSeasonDetails",
    "episode": "VideoLibrary.GetEpisodeDetails",
    "musicvideo": "VideoLibrary.GetMusicVideoDetails",
    "artist": "AudioLibrary.GetArtistDetails",
    "album": "AudioLibrary.GetAlbumDetails",
    "song": "AudioLibrary.GetSongDetails",
}

# Relative to the active skin: resolve with skin_path() when used, never at import.
SKINXML = "16x9"
TEMPLATES = "extras/templates"
FACTORY_PIECES = "extras/factory/build_pieces.json"
VARIABLES = f"{SKINXML}/script-copacetic-helper_variables.xml"
EXPRESSIONS = f"{SKINXML}/script-copacetic-helper_expressions.xml"
INCLUDES = f"{SKINXML}/script-copacetic-helper_includes.xml"

LOCALIZE_TOKEN = re.compile(r"\$LOCALIZE\[(\d+)\]")
URL_SAFE = frozenset(f"{string.ascii_letters}{string.digits}-._!()".encode())
"""The bytes Kodi's CURL::Encode leaves unescaped; it writes the rest as lowercase %xx."""


_JSON_RESPONSE_LIMIT = 5
# json_call's calls and seconds, summed over threads; plugin/main.py logs them for its
# one plugin call.
JSON_RPC = {"calls": 0, "seconds": 0.0}
# The plugin handle of the row a service thread is filling (service/rows.py).
PLUGIN_HANDLE = ContextVar("plugin_handle", default=None)


"""ADDON"""


def reset_dev_state() -> None:
    """
    Set the active skin's runtime_state aside for undo_reset and delete its resolver
    cache, so the next build starts from the defaults. The builder outputs stay: a
    build replaces each, and one that fails needs them.
    """
    with suppress(FileNotFoundError):
        os.replace(runtime_state_path(), before_reset_path())
    xbmcvfs.delete(resolver_cache_path())
    log.info("reset_dev_state → runtime_state set aside")


def undo_reset() -> None:
    """
    Swap the active skin's runtime_state with the one its last reset set aside, so a
    second undo brings the first one's back.
    """
    state, before = runtime_state_path(), before_reset_path()
    with suppress(FileNotFoundError):
        os.replace(state, f"{state}.swap")
    os.replace(before, state)
    with suppress(FileNotFoundError):
        os.replace(f"{state}.swap", before)
    log.info("undo_reset → runtime_state from before the last reset put back")


def runtime_state_path(folder: str | Path = ADDONDATA) -> str:
    """
    The active skin's runtime state: each skin keeps its own, so two skins with the
    same mapping names never share choices. Resolved per call (see skin_path()).

    :param folder: The add-on's data folder, another profile's to read its file.
    :return: Absolute path, ``runtime_state_<skin id>.json`` in it.
    """
    return _skin_file("runtime_state", folder)


def before_reset_path() -> str:
    """
    The active skin's runtime state from before its last reset; one is kept.

    :return: Absolute path, ``before_reset_<skin id>.json`` in the add-on's data.
    """
    return _skin_file("before_reset", ADDONDATA)


def resolver_cache_path(folder: str | Path = ADDONDATA) -> str:
    """
    The active skin's resolver cache, kept beside its runtime state.

    :param folder: The add-on's data folder, another profile's to read its file.
    :return: Absolute path, ``resolver_cache_<skin id>.json`` in it.
    """
    return _skin_file("resolver_cache", folder)


def build_pieces_path(folder: str | Path = ADDONDATA) -> str:
    """
    The active skin's last build, kept by template group so the next build reuses
    the groups whose inputs are unchanged.

    :param folder: The add-on's data folder, another profile's to read its file.
    :return: Absolute path, ``build_pieces_<skin id>.json`` in it.
    """
    return _skin_file("build_pieces", folder)


def _skin_file(name: str, folder: str | Path) -> str:
    """
    Path of the active skin's own copy of an add-on profile file.

    :param name: File stem, e.g. ``runtime_state``.
    :param folder: The add-on data folder it is in.
    :return: Absolute path, ``<name>_<skin id>.json``.
    """
    return str(Path(folder, f"{name}_{skin_id(skin_path())}.json"))


def notify_build_failed() -> None:
    """
    Show a failed build's toast, 8 s to outlast the start's splash (6 s, drawn over
    toasts).
    """
    Dialog().notification(
        ADDON.getLocalizedString(32000), ADDON.getLocalizedString(32215), time=8000
    )


"""KODI UTILS"""


def clear_label(label_id: int | str, window_id: int | None = None) -> None:
    """
    Clear a label control in a window, the current one by default.

    :param label_id: Control id of the label to clear.
    :param window_id: Window holding it, e.g. a dialog.
    """
    if (ctrl_id := to_int(label_id, 0)) <= 0:
        return

    window = Window(window_id or getCurrentWindowId())
    try:
        ctrl = window.getControl(ctrl_id)
        ctrl.reset()
        ctrl.addLabel("")
    except RuntimeError:
        log.debug(f"clear_label: Label id {label_id} not found.")


def clear_playlists() -> None:
    """
    Empties the music and video playlists. JSON-RPC posts each clear to Kodi's
    main thread, so it runs before a Playlist.Add or Player.Open sent after it.
    """
    for playlistid in (0, 1):
        json_call(
            "Playlist.Clear",
            params={"playlistid": playlistid},
            parent="clear_playlists",
        )


# Songs of a long music queue a list shows (shared/music_queue.py): each costs Kodi an
# artwork lookup, up to 35 ms over a network.
QUEUE_STRETCH = 100


def play_files(
    songs: list[dict], position: int = 0, shuffled: bool = False, **properties: str
) -> None:
    """
    Replaces both playlists with these songs by real path (CFile::Open refuses a
    songid's musicdb:// one while a filtered songs listing is cached) and plays from
    position. A songid tags its item, so a library update reaches it while it plays.

    :param songs: Song dicts with file, in play order, and songid for library songs.
    :param position: Index of the song to start from.
    :param shuffled: Shuffle the playlist before playing.
    :param properties: ListItem properties for every song (add_songs).
    """
    if condition("MusicPartyMode.Enabled"):
        # Off first: clearing the queue leaves it on, and it would refill the queue
        xbmc.executebuiltin("PlayerControl(PartyMode)", wait=True)
    # The service holds playlist_revision while this is set, so a queue list isn't
    # fetched from a playlist still filling.
    window_property("playlist_replacing", value="true")
    try:
        xbmc.PlayList(xbmc.PLAYLIST_VIDEO).clear()
        playlist = xbmc.PlayList(xbmc.PLAYLIST_MUSIC)
        # clear() keeps a previous shuffle's flag, so it is set explicitly below.
        playlist.clear()
        add_songs(playlist, songs, **properties)
        if shuffled:
            playlist.shuffle()
        else:
            playlist.unshuffle()
    finally:
        window_property("playlist_replacing")
    # A list of a long queue's stretch doesn't refetch on the play, as Kodi's own does.
    if len(songs) > QUEUE_STRETCH:
        window_property("playlist_revision", value=str(time.monotonic_ns()))
    xbmc.Player().play(playlist, startpos=position)


def add_songs(playlist: xbmc.PlayList, songs: list[dict], **properties: str) -> None:
    """
    Appends songs to a playlist by real path, each tagged with its songid if any
    and given properties, which the player's item keeps (MusicPlayer.Property).

    :param playlist: The playlist.
    :param songs: Song dicts with file, and label and songid for library songs.
    :param properties: ListItem properties for every song.
    """
    for song in songs:
        playlist.add(song["file"], song_item(song, **properties))


def song_item(song: dict, **properties: str) -> ListItem:
    """
    A song as a queue holds it, tagged with its songid if any.

    :param song: Song dict with file, and label and songid for a library song.
    :param properties: ListItem properties.
    :return: The item.
    """
    # The label is what a playlist container shows; JSON-RPC songs carry one.
    item = ListItem(song.get("label") or song["file"], offscreen=True)
    if "songid" in song:
        item.getMusicInfoTag().setDbId(song["songid"], "song")
    item.setProperties(properties)
    return item


def condition(condition: str) -> bool:
    """
    Evaluates a Kodi visibility condition.

    :param condition: String condition (e.g., "Skin.HasSetting(x)").
    :return: Boolean result.
    """
    _wait_reload()
    return xbmc.getCondVisibility(condition)


def container_position(container: str, label: str, value: str) -> int | None:
    """
    Live position of the container item whose infolabel matches a value.

    :param container: Container ID to probe.
    :param label: Item infolabel to compare, as DBID or Property(name).
    :param value: Value identifying the item.
    :return: Zero-based container index, or None when absent.
    """
    count = to_int(infolabel(f"Container({container}).NumItems"), 0)
    for index in range(count):
        found = infolabel(f"Container({container}).ListItemAbsolute({index}).{label}")
        if found == value:
            return index
    return None


def focused_control_id(window_id: int) -> int:
    """
    Return the id of the focused control in a window.

    :param window_id: Window to read.
    :return: Focused control id, or 0 if nothing is focused.
    """
    return Window(window_id).getFocusId()


# Kodi window ids (xbmc/guilib/WindowIDs.h); getCurrentWindowDialogId returns
# NO_DIALOG (WINDOW_INVALID) when no dialog is open.
NO_DIALOG = 9999
HOME_WINDOW = 10000
VIDEOS_WINDOW = 10025
YESNO_DIALOG = 10100
BUSY_DIALOG = 10138
BUSY_NOCANCEL_DIALOG = 10160
PVR_CHANNEL_MANAGER = 10604
# Kodi's info dialogs: video, song, music (album, artist) and add-on; song comes
# before music, as Kodi opens song info over an album's.
INFO_DIALOGS = (12003, 10135, 12001, 10146)


def topmost_window_id() -> int:
    """
    Id of the topmost modal dialog, else of the active window: the window that holds
    a control of an open dialog.

    :return: Window id.
    """
    dialog_id = getCurrentWindowDialogId()
    return dialog_id if dialog_id != NO_DIALOG else getCurrentWindowId()


# Kodi 22 reorders a condition's terms as it tests them, with no lock: threads reading
# labels on the same $VAR at once crash it. Its own drawing still can (xbmc #31258).
_reading = Lock()


# Kodi 22 crashes on a label or condition read as it loads a skin or draws its first
# frames: every interpreter's reads wait while this time on Home is ahead.
RELOAD_QUIET = "helper_reload_quiet"
RELOAD_LOADED = "helper_reload_loaded"
# The longest a load is waited for, then the time its first frames are given.
RELOAD_QUIET_SECS = 15.0
RELOAD_SETTLE_SECS = 2.0
_quiet_checked = 0.0


def reload_skin() -> None:
    """ReloadSkin; returns once it has loaded, reads held until its first frames end."""
    settle_skin("ReloadSkin()")


def settle_skin(reload: str = "") -> None:
    """
    Hold reads until a skin load has ended and its first frames are drawn; returns
    once it has loaded.

    :param reload: The builtin that starts the load; none for one Kodi is in.
    """
    window, until = home(), time.time() + RELOAD_QUIET_SECS
    window.clearProperty(RELOAD_LOADED)
    window.setProperty(RELOAD_QUIET, str(until))
    if reload:
        xbmc.executebuiltin(reload)
    # Queued behind the load: Kodi runs it once the skin has loaded.
    xbmc.executebuiltin(f"SetProperty({RELOAD_LOADED},true,home)")
    monitor = xbmc.Monitor()
    # Slept, not waitForAbort: that runs player callbacks here, whose reads would wait.
    while not window.getProperty(RELOAD_LOADED) and time.time() < until:
        if monitor.abortRequested():
            return
        time.sleep(0.05)
    window.setProperty(RELOAD_QUIET, str(time.time() + RELOAD_SETTLE_SECS))


def settle_switch() -> None:
    """
    Hold reads through a skin switch of Kodi's: the load, its keep-this-skin question,
    and the reload of Home a Yes starts, where Kodi 22 crashes on a label read.
    """
    settle_skin()
    window, monitor = home(), xbmc.Monitor()
    # Kodi's question closes itself 10 s after the last press; another's may not.
    until, asked = time.time() + 2 * RELOAD_QUIET_SECS, False
    while (
        getCurrentWindowDialogId() == YESNO_DIALOG
        and time.time() < until
        and not monitor.abortRequested()
    ):
        asked = True
        window.setProperty(RELOAD_QUIET, str(time.time() + RELOAD_SETTLE_SECS))
        time.sleep(0.2)
    if asked and not monitor.abortRequested():
        # A Yes loads Home again: wait that load out too.
        settle_skin()


def _wait_reload() -> None:
    """Wait out a reload (reload_skin) and its first frames; a look every 50 ms."""
    global _quiet_checked
    if time.monotonic() - _quiet_checked < 0.05:
        return
    # A time further off than a load is waited for is a moved clock's.
    while 0 < (left := to_float(home().getProperty(RELOAD_QUIET)) - time.time()):
        if left > RELOAD_QUIET_SECS:
            break
        time.sleep(min(left, 0.05))
    _quiet_checked = time.monotonic()


def infolabel(infolabel: str) -> str:
    """
    Retrieves the value of a Kodi InfoLabel expression, one thread at a time.

    :param infolabel: The InfoLabel string.
    :return: Evaluated string value.
    """
    _wait_reload()
    with _reading:
        return xbmc.getInfoLabel(infolabel)


def get_infolabels(target: str, keys: Iterable[str]) -> dict[str, str]:
    """
    Fetch multiple infolabels for the targeted listitem.

    :param target: Container/listitem prefix indicating where to read from.
    :param keys: Iterable of infolabel suffixes.
    :return: Dict mapping suffix → value.
    """
    return {key: infolabel(f"{target}.{key}") for key in keys}


@cache
def kodi_major() -> int:
    """
    Kodi's major version, read once from System.BuildVersion ("21.3 (21.3.0) Git:…").

    :return: The major version: 21 on Omega, 22 on Piers.
    """
    return int(infolabel("System.BuildVersion").partition(".")[0])


def expand_localize(text: str) -> str:
    """
    Replace each ``$LOCALIZE[id]`` token with its string, leaving the rest
    as is, so a localised sentence can still carry ``{placeholders}``.

    :param text: Text that may hold ``$LOCALIZE[id]`` tokens.
    :return: Text with every token expanded.
    """
    return LOCALIZE_TOKEN.sub(lambda m: xbmc.getLocalizedString(int(m[1])), text)


def paramify(value: str) -> str:
    """
    Quote a builtin parameter whole, as Kodi's StringUtils::Paramify does: SplitParams
    reads \\" as a quote, so each backslash and quote is escaped and D:\\Films\\ closes.

    :param value: The parameter, as the builtin should receive it.
    :return: The parameter, quoted and escaped.
    """
    return '"%s"' % value.replace("\\", "\\\\").replace('"', '\\"')


def skin_string(key: str, value: str | bool = False) -> None:
    """
    Sets or clears a Kodi skin string with optional logging.
    The value is quoted whole so SplitParams keeps commas (e.g. folder paths).

    :param key: Skin string key.
    :param value: Value to assign; False or empty clears the string.
    """
    if value:
        log.execute(f"Skin.SetString({key},{paramify(str(value))})")
    else:
        log.execute(f"Skin.SetString({key},)")


@cache
def home() -> Window:
    """Home, kept: Kodi destroys it only at shutdown; each Window(10000) made waits."""
    return Window(HOME_WINDOW)


def window_property(
    key: str, value: str | bool = False, window_id: int = HOME_WINDOW
) -> None:
    """
    Sets or clears a window property for a specific Kodi window with optional logging.
    If `value` is a value, it sets the prop. If it's False or empty, it clears it.

    :param key: Property name.
    :param value: Value to assign.
    :param window_id: ID of the Kodi window, defaults to 10000 for home
    """
    window = home() if window_id == HOME_WINDOW else Window(window_id)
    if value:
        window.setProperty(key, f"{value}")
        log.debug(f"Window property → Set, {window_id}, {key}, {value}")
    else:
        window.clearProperty(key)
        log.debug(f"Window property → Clear, {window_id}, {key}")


"""FILE / PATH UTILS"""


def create_dir(path: str) -> None:
    """
    Create a directory if absent; no-op if it already exists.
    xbmcvfs.mkdirs returns True when the path exists or was created.

    :param path: Directory path (local or VFS).
    """
    if not xbmcvfs.mkdirs(path):
        log.debug(f"create_dir: could not create {path}")


def _empty(folder: str) -> None:
    """
    Delete what a folder holds, one entry at a time, and keep the folder, so writers
    always find it; a missing folder is left as it is.

    :param folder: The folder to empty.
    """
    import shutil

    try:
        entries = list(os.scandir(folder))
    except FileNotFoundError:
        return
    for entry in entries:
        # Skipped: one the service evicted meanwhile, or one Kodi holds open (Windows).
        with suppress(OSError):
            if entry.is_dir(follow_symlinks=False):
                shutil.rmtree(entry.path, ignore_errors=True)
            else:
                os.unlink(entry.path)


def cache_version() -> int:
    """
    How many times Clear add-on cache has run: the helper's image file names carry it
    (none at 0), so an image made after a Clear has a path Kodi never failed to load.

    :return: The count; 0 with no file, or one a power cut left empty or garbled.
    """
    return _read_count(CACHE_VERSION_FILE)


def _read_count(path: Path) -> int:
    """
    A count of Clears kept in a file.

    :param path: The count's file.
    :return: The count; 0 with no file, or one a power cut left empty or garbled.
    """
    try:
        return int(path.read_text())
    except (FileNotFoundError, ValueError):
        return 0


def move_lookups() -> None:
    """
    Treat a count or lookup database that an older helper kept in this profile's add-on
    data as a Clear: empty the images, count one more, then delete the old files. A
    profile that shares the images and finds the count moved deletes only its own.
    """
    if not any(path.exists() for path in OLD_LOOKUPS):
        return
    if not CACHE_VERSION_FILE.exists():
        for folder in [BLURS, CROPS, TEXTS, COMMONS]:
            _empty(folder)
        # Higher than the old count: a new image never takes a path Kodi failed on.
        version = _read_count(OLD_LOOKUPS[0]) + 1
        replace_file(CACHE_VERSION_FILE, str(version).encode())
        log.info("Lookups moved beside the images; the images are made again.")
    for path in OLD_LOOKUPS:
        # One another process holds open (Windows) goes at the next start.
        with suppress(OSError):
            path.unlink(missing_ok=True)


def clear_cache(**kwargs: str) -> None:
    """
    Clears all temporary artwork processing data and every table in the lookup
    database, then compacts it, has the service serve its lists again (their images
    are gone) and posts a notification with the amount of space freed.
    """
    homes = ADDONDATA, IMAGES
    size_before = sum(map(get_total_size, homes))

    for folder in [BLURS, CROPS, TEXTS, COMMONS, TEMPS]:
        _empty(folder)
    # Image folders that older helpers kept in add-on data, which Kodi copies from;
    # Kodi's exists and rmdir take a folder only with a trailing separator.
    for name in ("blur", "crop", "text", "commons"):
        if xbmcvfs.exists(old := os.path.join(ADDONDATA, name, "")):
            xbmcvfs.rmdir(old, force=True)
    # After the delete, which would take a new-count image made meanwhile; before the
    # rows go, so an old-count row written later is dropped (write_lookup).
    version = cache_version() + 1
    replace_file(CACHE_VERSION_FILE, str(version).encode())

    import sqlite3

    from resources.lib.shared.sqlite import (
        ApiCacheHandler,
        ArtworkCacheHandler,
        StoryLinksHandler,
        TruncateCacheHandler,
        damaged,
    )

    handlers = (
        ArtworkCacheHandler(),
        ApiCacheHandler(),
        StoryLinksHandler(),
        TruncateCacheHandler(),
    )
    try:
        for handler in handlers:
            handler.clear_all()
        # Every table lives in the one LOOKUPS file, so one vacuum covers them.
        handlers[-1].vacuum()
    except sqlite3.DatabaseError as e:
        if not damaged(e):
            raise
        # An empty file has replaced it, unless another process holds it open
        # (Windows): then this raises too.
        handlers[-1].vacuum()
    # Once the old images are gone: a plugin path a skin puts it in is listed again.
    window_property(CACHE_VERSION, str(version))
    json_call(
        "JSONRPC.NotifyAll",
        params={"sender": ADDON_ID, "message": CACHE_CLEARED},
        parent="clear_cache",
    )

    readable_size = readable_bytes(size_before - sum(map(get_total_size, homes)))
    log.info(f"Artwork cache cleared by user. {readable_size} freed.")
    Dialog().notification(
        ADDON.getLocalizedString(32019), ADDON.getLocalizedString(32201) % readable_size
    )


def readable_bytes(size: int, precision: int = 1) -> str:
    """
    Formats a byte count for people, e.g. "1.2 MB".
    Credit Doug Latornell for bitshift method
    https://code.activestate.com/recipes/577081-humanized-representation-of-a-number-of-bytes/

    :param size: Number of bytes.
    :param precision: Decimal precision for human-readable output.
    :return: Formatted size string.
    """
    abbrevs = ((1 << 30, "GB"), (1 << 20, "MB"), (1 << 10, "KB"), (1, "bytes"))
    for factor, suffix in abbrevs:
        if size >= factor:
            break
    readable = (
        "%.*f %s" % (precision, size / factor, suffix) if size > 0 else "0.0 bytes"
    )
    return readable


def get_total_size(path: str | Path) -> int:
    """
    Calculates the total size of a file or all files in a folder (recursively).

    :param path: Path to a file or directory.
    :return: Total size in bytes.
    """
    path = Path(path)
    if path.is_file():
        return path.stat().st_size
    total = 0
    for folder, _, names in os.walk(path):
        for name in names:
            # One the service evicts, or a serve's temp copy, can go before its stat.
            with suppress(FileNotFoundError):
                total += os.stat(os.path.join(folder, name)).st_size
    return total


def replace_file(path: Path, data: bytes) -> None:
    """
    Write bytes through a temp file of this writer's own, then os.replace it in,
    so readers and other writers never see a torn file. A failure removes the temp.

    :param path: Destination file; its folder is made if missing.
    :param data: Bytes to write.
    """
    import tempfile

    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f"{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as file:
            file.write(data)
        # mkstemp creates 0600; a mount owned by another uid refuses chmod.
        with suppress(OSError):
            os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except BaseException:
        with suppress(OSError):
            os.unlink(tmp)
        raise


def plugin_path(role: str) -> str:
    """
    Path for a non-playable helper item. The plugin:// scheme makes Kodi's
    thumb loader skip local-art lookup and ffmpeg stream-detail extraction.

    :param role: Item role, e.g. "artwork" or "metadata".
    :return: plugin://<addon id>/<role>.
    """
    return f"plugin://{ADDON_ID}/{role}"


def skin_path(relative: str = "") -> str:
    """
    Path inside the active skin's folder, translated on every call: the
    service outlives a skin switch, so a path fixed at import keeps the old skin.

    :param relative: Path below the skin root, e.g. TEMPLATES.
    :return: Absolute path.
    """
    return str(Path(xbmcvfs.translatePath("special://skin/"), relative))


_SKIN_IDS = {}


def skin_id(folder: str) -> str:
    """
    Add-on id from ``folder``'s addon.xml (Kodi doesn't tie the folder name to it),
    cached per file version. A missing file (mid-install) is retried on every call;
    one Python's parser rejects (Kodi's is lenient) is logged once and gives "".

    :param folder: Skin root, as skin_path() returns it.
    :return: Add-on id, or "" when unreadable.
    """
    import xml.etree.ElementTree as ET

    path = Path(folder, "addon.xml")
    try:
        key = folder, path.stat().st_mtime_ns
        if key not in _SKIN_IDS:
            try:
                _SKIN_IDS[key] = ET.parse(path).getroot().get("id")
            except ET.ParseError as e:
                log.error(f"skin_id → can't parse {path}: {e}")
                _SKIN_IDS[key] = ""
    except FileNotFoundError:
        return ""
    return _SKIN_IDS[key]


def skin_version(folder: str) -> str:
    """
    Version Kodi has registered for the skin in ``folder``: empty while it's unloaded
    for an install (System.AddonVersion only finds enabled, registered add-ons).

    :param folder: Skin root, as skin_path() returns it.
    :return: Version string, or "".
    """
    return (id_ := skin_id(folder)) and infolabel(f"System.AddonVersion({id_})")


def skin_uses_builder() -> bool:
    """
    True when the active skin ships the builder folder structure under
    ``extras/templates/``. Any one canonical subfolder suffices. This is
    the helper's per-skin opt-in signal.

    :return: True if the active skin provides builder inputs.
    """
    from resources.lib.builders.builder_config import TEMPLATE_SUBFOLDERS

    templates = Path(skin_path(TEMPLATES))
    return any(validate_path(f"{templates / sub}/") for sub in TEMPLATE_SUBFOLDERS)


def skin_names(text: str) -> bool:
    """
    Whether the active skin's builder templates or XML hold a text: how a feature the
    skin opts in to by a path tells it does. Templates first, as they are fewer.

    :param text: What to look for, e.g. a path's param.
    :return: Whether any of its JSON or XML files does.
    """
    return any(
        text.encode() in file.read_bytes()
        for folder in (TEMPLATES, SKINXML)
        for file in Path(skin_path(folder)).rglob("*")
        if file.suffix in (".json", ".xml")
    )


def url_decode_path(path: str) -> str:
    """
    The path Kodi caches and opens an image by: a plain image:// wrapper unwraps to
    its file; a typed one (music@, video@) or a transform (a picture's thumb) is kept
    whole, in CURL::Encode's encoding; a bare path stands as it is.

    :param path: Image path, wrapped or bare, as Kodi holds it.
    :return: Decoded file path, or the wrapper as Kodi stores it.
    """
    # TextureDatabase.cpp UnwrapImageURL: only image:// is unwrapped, a bare path is
    # the key as it stands (a %20 in a web URL is part of it)
    if not path.startswith("image://"):
        return path
    body, transform, options = (
        path.removeprefix("image://").removesuffix("/").partition("/transform?")
    )
    kind, at, file = body.partition("@")
    if not (at and kind.isidentifier()):
        kind, file = "", body
    if kind or transform:
        raw = file.encode() if "/" in file else urllib.unquote_to_bytes(file)
        encoded = "".join(chr(b) if b in URL_SAFE else f"%{b:02x}" for b in raw)
        tail = transform and f"transform?{options}"
        return f"image://{kind and kind + '@'}{encoded}/{tail}"
    return urllib.unquote(body.rstrip("/"))


def validate_path(path: str | Path) -> bool:
    """
    Checks if a given path exists on the filesystem.

    :param path: File or folder path.
    :return: True if path exists.
    """
    return xbmcvfs.exists(str(path))


"""JSON"""


def _truncate_for_log(payload: Any) -> Any:
    """
    Walk a JSON-RPC result and cap any list longer than _JSON_RESPONSE_LIMIT
    to its first N items, replacing the tail with a summary marker.
    Returns a new structure; does not mutate the input.

    :param payload: Arbitrary JSON-serialisable structure.
    :return: Same shape with long lists truncated.
    """
    if isinstance(payload, dict):
        return {k: _truncate_for_log(v) for k, v in payload.items()}
    if isinstance(payload, list):
        if len(payload) > _JSON_RESPONSE_LIMIT:
            head = [_truncate_for_log(item) for item in payload[:_JSON_RESPONSE_LIMIT]]
            head.append(
                f"... <{len(payload) - _JSON_RESPONSE_LIMIT} more items omitted>"
            )
            return head
        return [_truncate_for_log(item) for item in payload]
    return payload


def log_json(label: str, payload: Any) -> None:
    """
    Debug-log payload, long lists cut short, when the JSON logging setting is on.

    :param label: Line prefix naming the payload.
    :param payload: JSON-serialisable structure.
    """
    if ADDON.getSettingBool("json_logging"):
        log.debug(f"{label} " + pretty_print(_truncate_for_log(payload)))


def json_call(
    method: str,
    properties: list[str] | None = None,
    sort: dict[str, Any] | None = None,
    query_filter: dict[str, Any] | None = None,
    limit: int | None = None,
    params: dict[str, Any] | None = None,
    item: dict[str, Any] | list[dict[str, Any]] | None = None,
    options: dict[str, Any] | None = None,
    parent: str | None = None,
) -> dict[str, Any]:
    """
    Send a single JSON-RPC request to Kodi with optional debug logging.

    :param method: JSON-RPC method name (e.g., "VideoLibrary.GetMovies").
    :param properties: List of requested fields.
    :param sort: Dictionary describing sort method.
    :param query_filter: Dictionary for filtering results.
    :param limit: End limit for results — sets "limits": {"start": 0, "end": limit}.
    :param params: Additional parameters to inject directly into "params".
    :param item: "item" object, or a list of them for Playlist.Add.
    :param options: Dictionary of additional JSON-RPC options.
    :param parent: Name of caller (used in log output).
    :return: Parsed response as a Python dictionary, an "error" one for no reply.
    """
    params = dict(params) if params else {}
    for key, value in (
        ("properties", properties),
        ("sort", sort),
        ("filter", query_filter),
        ("options", options),
        ("item", item),
    ):
        if value is not None:
            params[key] = value
    if limit is not None:
        params["limits"] = {"start": 0, "end": int(limit)}

    request = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    start = time.perf_counter()
    reply = xbmc.executeJSONRPC(json.dumps(request, ensure_ascii=False))
    elapsed = time.perf_counter() - start
    JSON_RPC["calls"] += 1
    JSON_RPC["seconds"] += elapsed
    if not reply:
        # Piers sends nothing when a string in the result isn't UTF-8 (nlohmann throws)
        log.warning(f"JSON call for function {parent}: {method} sent no reply")
        return {"error": {"code": -32603, "message": "No reply"}}
    result = json.loads(reply)
    if ADDON.getSettingBool("json_logging"):
        log.debug(f"JSON call for function {parent} " + pretty_print(request))
        log.debug(
            f"JSON result for function {parent} "
            + pretty_print(_truncate_for_log(result))
        )
    return result


def library_details(
    type: str, dbid: int, properties: list[str], parent: str
) -> dict | None:
    """
    One library item's details, by its DBType.

    :param type: A DETAILS key.
    :param dbid: Library id.
    :param properties: Properties to fetch.
    :param parent: Caller name for logging.
    :return: The details object, or None for an id Kodi no longer has.
    """
    return (
        json_call(
            DETAILS[type],
            properties=properties,
            params={f"{type}id": dbid},
            parent=parent,
        )
        .get("result", {})
        .get(f"{type}details")
    )


def album_songs(albumid: int, parent: str) -> list[int] | None:
    """
    Two of an album's songs at most, enough to tell a one-track single, in one
    library call however many songs it has.

    :param albumid: Library id of the album.
    :param parent: Caller name for logging.
    :return: Their library ids; None with the music database unreachable.
    """
    answer = json_call(
        "AudioLibrary.GetSongs",
        query_filter={"albumid": albumid},
        limit=2,
        parent=parent,
    )
    if "result" not in answer:
        return None
    return [song["songid"] for song in answer["result"].get("songs", [])]


def lone_song(albumid: int, parent: str) -> int | None:
    """
    The song of an album that holds only one (a one-track single).

    :param albumid: Library id of the album.
    :param parent: Caller name for logging.
    :return: The song's library id; None for any other album, or no answer.
    """
    songs = album_songs(albumid, parent) or []
    return songs[0] if len(songs) == 1 else None


def pretty_print(obj: object) -> str:
    """
    Converts a Python object into a formatted JSON string.

    :param obj: JSON-serializable object.
    :return: Pretty-printed JSON string.
    """
    return json.dumps(obj, sort_keys=True, indent=4, separators=(",", ": "))


"""PLUGINS"""


def plugin_handle() -> int:
    """The running plugin call's handle: PLUGIN_HANDLE's in the service, else argv's."""
    if (handle := PLUGIN_HANDLE.get()) is not None:
        return handle
    return int(sys.argv[1]) if len(sys.argv) > 1 else 0


def set_plugincontent(
    content: str | None = None,
    category: str | None = None,
    sort_method: int | None = None,
) -> None:
    """
    Set directory-level metadata (category/content) and optional sort method.
    This wraps xbmcplugin calls on the running call's plugin_handle().

    :param content: e.g. "videos", "movies", "tvshows", "episodes".
    :param category: Displayed category label in the UI.
    :param sort_method: xbmcplugin.SORT_METHOD_* constant to add sorting.
    """
    handle = plugin_handle()
    if category:
        setPluginCategory(handle, category)
    if content:
        setContent(handle, content)
    if sort_method is not None:
        addSortMethod(handle, sort_method)


"""STRINGS"""


def fold(text: str) -> str:
    """
    Text reduced for matching: no case, accents or punctuation.

    :param text: A name or title.
    :return: Matching key.
    """
    text = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in text if c.isalnum())


def named(names: list[str], more: int) -> str:
    """
    Names joined, and how many more: "Ed Banger Records, Because Music +2".

    :param names: The names written out, in order.
    :param more: How many more there are.
    :return: The text; "" with no name, never a bare "+N".
    """
    text = ", ".join(names)
    return f"{text} +{more}" if text and more else text


def clipped(text: str, room: int) -> str:
    """
    Text in room characters at most, a longer one cut to end with "…".

    :param text: The text.
    :param room: The characters it may take.
    :return: The text, cut; "" with room for no character beside the "…".
    """
    if len(text) <= room:
        return text
    return f"{text[: room - 1]}…" if room > 1 else ""


def expand_index(index_obj: dict[str, Any]) -> list[str]:
    """
    Expands a dict with start/end/step into a list of string indices.

    :param index_obj: Dictionary with "start", and optional "end" and "step".
    :return: List of stringified index values.
    """
    if not index_obj:
        return []

    try:
        keys = {k.lstrip("@"): v for k, v in index_obj.items()}
        start = int(keys["start"])
        end = int(keys.get("end", start))
        step = int(keys.get("step", 1))
        return [str(i) for i in range(start, end + (1 if step > 0 else -1), step)]
    except (KeyError, TypeError, ValueError):
        log.debug(
            f"expand_index: Failed to expand {index_obj} — needs an integer 'start'; "
            "'end' and 'step' are optional integers, 'step' not 0"
        )
        return []


def return_label(
    label: str | None,
    *,
    find: str = ".",
    replace: str = " ",
    **kwargs: object,
) -> str:
    """
    Replaces a specific character in a label with another character.

    :param label: Input string (defaults to ListItem.Label if None).
    :param find: Character to replace.
    :param replace: Replacement character.
    :return: Cleaned-up label.
    """
    if label is None:
        label = infolabel("ListItem.Label")

    find = urllib.unquote(find)
    replace = urllib.unquote(replace)
    return label.replace(find, replace)


# S01E02, S01E02E03 or 1x07, not inside a word or a %xx escape but after one;
# lookbehinds, not \b, as "_" is a word character.
_EPISODE_CODE = re.compile(
    r"(?:(?<![a-z0-9%])|(?<=%[0-9a-f]{2}))"
    r"(?:s(\d{1,2})[ ._-]?e(\d{1,3})(?:[ ._-]?e\d{1,3})*"
    r"|(\d{1,2})x(\d{2,3}))(?![0-9])",
    re.IGNORECASE,
)


def _clean_title(name: str) -> tuple[str, str]:
    """
    xbmc.getCleanMovieTitle, a byte that isn't UTF-8 made "?" both ways: Kodi returns
    one as a lone surrogate (Am%E9lie decoded) and fails on one it is given.

    :param name: A file's path or name.
    :return: (title, year).
    """
    title, year = xbmc.getCleanMovieTitle(
        name.encode("utf-8", "replace").decode(), False
    )
    return title.encode("utf-8", "replace").decode(), year


def _capitals(name: str) -> str:
    """
    A name written wholly in small letters with each word's first letter raised; one
    with any capital is left as written.

    :param name: A film's, show's or episode's cleaned name.
    :return: The name.
    """
    return string.capwords(name) if name.islower() else name


def clean_name(path: str) -> dict[str, str]:
    """
    A file's readable name by Kodi's own clean-up (the user's cleanstrings too): a
    film's title and year, or an episode's show, 1x07 code and title.

    :param path: The file's path.
    :return: title and year, or tvshowtitle, episode and title; empty values dropped.
    """
    stem = os.path.splitext(os.path.basename(path))[0]
    if not (match := _EPISODE_CODE.search(stem)):
        title, year = _clean_title(path)
        return {k: v for k, v in (("title", _capitals(title)), ("year", year)) if v}
    season, episode = map(int, filter(None, match.groups()))
    before, after = stem[: match.start()], stem[match.start() :]
    # A bare name as the "path" needs an extension, or its last word reads as one;
    # the title keeps the code in front, as Kodi cuts no tag at position 0.
    show = _clean_title(f"{before}.mkv")[0] if before else ""
    title = _clean_title(f"{after}.mkv")[0]
    show, title = show.strip(" .-"), _EPISODE_CODE.sub("", title, 1).strip(" .-")
    return {
        k: v
        for k, v in (
            ("tvshowtitle", _capitals(show)),
            ("episode", f"{season}x{episode:02d}"),
            ("title", _capitals(title)),
        )
        if v
    }


# Where Kodi's CURL::Parse ends a file's path, by protocol; web and DAV paths encoded
_OPTIONS = dict.fromkeys(
    ("rss", "rsss", "rar", "apk", "xbt", "zip", "addons", "image", "videodb"), r"\?"
)
_OPTIONS |= dict.fromkeys(("musicdb", "androidapp", "pvr"), r"\?")
_OPTIONS |= dict.fromkeys(
    ("http", "https", "dav", "davs", "shout", "plugin", "rtsp"), r"[?;#|]"
)
_OPTIONS |= dict.fromkeys(("ftp", "ftps"), r"[?;|]")
_ENCODED = frozenset({"http", "https", "dav", "davs"})
# What getCleanMovieTitle decodes again (it decodes the name it takes) or splits on
_REENCODE = str.maketrans({"%": "%25", "+": "%2B", "/": "%2F", "\\": "%5C"})


def _name(path: str) -> tuple[str, bool]:
    """
    A file's name as Kodi takes it from its path: options cut, split at / or \\.

    :param path: The file's path.
    :return: (name, whether Kodi keeps it URL-encoded).
    """
    protocol = path.partition("://")[0].lower()
    if options := _OPTIONS.get(protocol):
        path = re.split(options, path, maxsplit=1)[0]
    return re.split(r"[/\\]", path)[-1], protocol in _ENCODED


def _file_names(path: str) -> tuple[str, str, str]:
    """
    A file's name as Kodi reads it: raw, decoded, and as getCleanMovieTitle should
    get it.

    :param path: The file's path.
    :return: (raw, decoded, to clean).
    """
    raw, encoded = _name(path)
    decoded = urllib.unquote_plus(raw)
    return raw, decoded, decoded.translate(_REENCODE) if encoded else raw


def file_label(path: str) -> str:
    """
    A file's name as a caption, read from its path as Kodi reads it: its extension
    dropped, underscores read as spaces.

    :param path: The file's path.
    :return: The caption; empty for no path.
    """
    return os.path.splitext(_name(path)[0])[0].replace("_", " ").strip()


def file_clean_name(path: str, title: str | None = None) -> dict[str, str]:
    """
    clean_name for a file, read from its path as Kodi reads it; given a title, only
    for one Kodi titles by its name (the path; the name, raw or decoded).

    :param path: The file's path.
    :param title: VideoPlayer.Title; None to clean whatever the title.
    :return: clean_name's values; empty for a title of its own.
    """
    # Kodi's GetMovieName names the stack as a whole, as its label does.
    if path.startswith("stack://"):
        name, year = found = _clean_title(path)
        if title is not None and not (title and _clean_title(title) == found):
            return {}
        if _EPISODE_CODE.search(name):
            return clean_name(f"{name.translate(_REENCODE)}.mkv")
        # Kodi's name is cut at a year (Show.2005.S01E02): the episode is read from the
        # first part, without its title, which ends in the volume (Rose part1)
        first = path[8:].split(" , ", 1)[0].replace(",,", ",")
        if "episode" in (names := file_clean_name(first)):
            return {k: v for k, v in names.items() if k != "title"}
        return {k: v for k, v in (("title", _capitals(name)), ("year", year)) if v}
    raw, decoded, name = _file_names(path)
    forms = {path, raw, decoded, *(os.path.splitext(n)[0] for n in (raw, decoded))}
    if title is not None and not (title and title in forms):
        return {}
    return clean_name(name)


def joined_name(names: dict[str, str]) -> str:
    """
    clean_name's values as one line: an episode's code and title, or its show and code
    without a title; else a film's title.

    :param names: clean_name's values.
    :return: The line; empty for no values.
    """
    if "episode" in names:
        keys = ("episode", "title") if "title" in names else ("tvshowtitle", "episode")
    else:
        keys = ("title",)
    return " • ".join(names[key] for key in keys if key in names)


def song_version(title: str) -> tuple[str, str]:
    """
    A song title's name and its version, as "Pyramid Song" and "Live" from "Pyramid
    Song (Live)"; the whole title and "" when its end names no version.

    :param title: The song's title.
    :return: The name and the version.
    """
    if match := _SONG_VERSION.fullmatch(title):
        return match[1], match[match.lastindex]
    return title, ""


def split(
    string: str, *, separator: str = " / ", number: int = 0, **kwargs: object
) -> str:
    """
    Returns the Nth element from a split string using a given separator.

    :param string: The input string.
    :param separator: Separator to split on (default: " / ").
    :param number: Index of element to return.
    :return: Selected substring.
    """
    parts = string.split(separator)
    return parts[number] if 0 <= number < len(parts) else parts[0]


def session_salt() -> str:
    """
    A random token for this Kodi session, kept on the Home window.
    """
    if not (salt := infolabel("Window(home).Property(session_salt)")):
        window_property("session_salt", salt := str(random.getrandbits(32)))
    return salt


def split_random(
    string: str,
    *,
    rng: random.Random,
    separator: str = "/",
    aliases: Iterable[tuple[str, str]] = (),
    parts: bool = True,
    **kwargs: object,
) -> tuple[str, str]:
    """
    Randomly picks one value of a compound string, whole and cleaned: the clean
    pick takes an alias ("Hip-Hop" → "Hip Hop"), one " & " part, no full stops.

    :param string: Genre string (e.g., "Action / Hip-Hop & R&B").
    :param rng: Random source; a seeded one repeats its pick.
    :param separator: Delimiter used to split top-level genres (default: "/").
    :param aliases: (substring, replacement) pairs for the whole pick, in order.
    :param parts: Keep one " & " part; False keeps a name such as "Drum & Bass".
    :return: (whole pick, as in the library; cleaned pick).
    """
    whole = rng.choice(string.split(separator)).strip()
    primary = next((name for key, name in aliases if key in whole), whole)
    picked = rng.choice([s.strip() for s in primary.split(" & ")]) if parts else primary
    return whole, return_label(picked)


"""TYPE UTILS"""


def to_float(value: object, default: float = 0.0) -> float:
    """
    Safely convert a value to float.

    :param value: The value to convert.
    :param default: Value to return if conversion fails.
    :return: The converted float or the default value.
    """
    try:
        return float(value)
    except (TypeError, ValueError, AttributeError):
        return default


def to_int(value: object, default: int | None = 0) -> int:
    """
    Safely convert a value to an integer, returning a default on failure.

    :param value: The value to convert.
    :param default: Value to return if conversion fails.
    :return: The converted integer or the default value.
    """
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def clamp(value: int | float, low: int | float, high: int | float) -> int | float:
    """
    Clamp a numeric value to the inclusive range [low, high].

    :param value: Input number.
    :param low: Minimum allowed value.
    :param high: Maximum allowed value.
    :return: Value constrained within the range.
    """
    return low if value < low else high if value > high else value


def parse_bool(s: object, default: bool = False) -> bool:
    """
    Convert a value to bool using common truthy strings.

    :param s: Input value (str, bool, int, None, etc.).
    :param default: Fallback if input is None or not parseable.
    :return: Parsed boolean value.
    """
    if isinstance(s, bool):
        return s
    if s is None:
        return default
    return str(s).strip().lower() in {"1", "true", "yes", "on"}


def xsp_path(path: str, rules: list[dict], **xsp: Any) -> str:
    """
    A library URL filtered by a smart playlist, its JSON quoted so a name's "&" or
    "#" can't cut the URL.

    :param path: The videodb or musicdb node, with or without options.
    :param rules: Filter rules, ANDed.
    :param xsp: The playlist's other fields: type, and order or limit if wanted.
    :return: The URL.
    """
    query = json.dumps(xsp | {"rules": {"and": rules}}, ensure_ascii=False)
    return f"{path}{'&' if '?' in path else '?'}xsp={urllib.quote(query, safe='')}"
