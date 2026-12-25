# author: realcopacetic

"""
Content-path picker for menu items and widgets: Kodi's libraries, sources, TV and
Radio, add-ons, playlists, favourites and commands, walked in select dialogs. Called by
onclick_actions.browse_content.
"""

import os
import re
import xml.etree.ElementTree as ETree
from collections import Counter
from functools import cache
from urllib.parse import unquote

import xbmc
import xbmcvfs
from xbmcgui import Dialog, DialogProgress

from resources.lib.library.favourites import deparamify, split_exec
from resources.lib.shared import logger as log
from resources.lib.shared.utilities import (
    ADDON,
    condition,
    expand_localize,
    json_call,
    paramify,
)


def _L(string_id: int) -> str:
    """
    Resolve an addon localised string by ID.

    :param string_id: Addon string ID (32xxx range).
    :return: Localised string.
    """
    return ADDON.getLocalizedString(string_id)


# Cached on first use, not at import, so Kodi's language system is ready first.


@cache
def _get_strings() -> dict[str, str]:
    """
    Build and cache the localised strings dict.

    :return: Dict of string keys to localised values.
    """
    return {
        "video_library": xbmc.getLocalizedString(14236),
        "music_library": xbmc.getLocalizedString(14237),
        "pictures": xbmc.getLocalizedString(1),
        "media_sources": xbmc.getLocalizedString(20094),
        "none": xbmc.getLocalizedString(231),
        "video_playlists": xbmc.getLocalizedString(20012),
        "music_playlists": xbmc.getLocalizedString(20011),
        "addons": xbmc.getLocalizedString(24001),
        "custom_path": _L(32804),
        "video_addons": xbmc.getLocalizedString(1037),
        "music_addons": xbmc.getLocalizedString(1038),
        "program_addons": xbmc.getLocalizedString(1043),
        "picture_addons": xbmc.getLocalizedString(1039),
        "game_addons": xbmc.getLocalizedString(35049),
        "back": "..",
        "use_this_path": _L(32809),
        "my_playlists": _L(32810),
        "skin_playlists": _L(32811),
        "finding_playlists": _L(32812),
        "no_playlists_found": _L(32813),
        "no_favourites_found": _L(32814),
        "no_sources_found": _L(32806),
        "cannot_list": _L(32807),
        "getting_directory": _L(32815),
        "enter_path": _L(32816),
        "select_content": _L(32817),
        "common": _L(32818),
        "settings": xbmc.getLocalizedString(5),
        "favourites": xbmc.getLocalizedString(1036),
        "kodi_commands": _L(32819),
        "tv": xbmc.getLocalizedString(19020),
        "radio": xbmc.getLocalizedString(19021),
    }


@cache
def _get_top_level() -> list[tuple[str, str | None]]:
    """
    Build and cache the top-level source list.

    :return: List of (label, path) tuples.
    """
    s = _get_strings()
    return [
        (s["video_library"], "library://video/"),
        (s["video_playlists"], None),
        (s["music_library"], "library://music/"),
        (s["music_playlists"], None),
        (s["pictures"], None),
        (s["media_sources"], None),
        (s["tv"], None),
        (s["radio"], None),
        (s["addons"], None),
        (s["custom_path"], None),
    ]


@cache
def _get_menu_extra() -> list[tuple[str, str | None]]:
    """
    Build and cache the menu-mode extra source list.

    :return: List of (label, path) tuples.
    """
    s = _get_strings()
    return [
        (s["common"], None),
        (s["settings"], None),
        (s["favourites"], None),
        (s["kodi_commands"], None),
    ]


@cache
def _get_source_media() -> list[tuple[str, str]]:
    """
    Build and cache the media whose sources a menu item can open a folder of.

    :return: List of (label, media) tuples; media is Files.GetSources' name.
    """
    return [
        (xbmc.getLocalizedString(3), "video"),
        (xbmc.getLocalizedString(2), "music"),
        (xbmc.getLocalizedString(1), "pictures"),
    ]


@cache
def _get_addon_sources() -> list[tuple[str, str]]:
    """
    Build and cache the addon source list.

    :return: List of (label, path) tuples.
    """
    s = _get_strings()
    return [
        (s["video_addons"], "addons://sources/video"),
        (s["music_addons"], "addons://sources/audio"),
        (s["program_addons"], "addons://sources/executable"),
        (s["picture_addons"], "addons://sources/image"),
        (s["game_addons"], "addons://sources/game"),
    ]


# 'my' is flat, 'skin' is walked recursively; either folder may be missing.
_PLAYLIST_SOURCES = {
    "video": {
        "my": ["special://videoplaylists/"],
        "skin": ["special://skin/playlists/", "special://skin/extras/"],
    },
    "music": {
        "my": ["special://musicplaylists/"],
        "skin": ["special://skin/playlists/", "special://skin/extras/"],
    },
}

# Smart playlist types each media lists (CSmartPlaylist::IsVideoType, IsMusicType).
_PLAYLIST_TYPES = {
    "video": {"movies", "tvshows", "episodes", "musicvideos", "mixed"},
    "music": {"artists", "albums", "songs", "mixed"},
}

# Kodi reads these old smart playlist types as the new ones (CSmartPlaylist::readName).
_OLD_XSP_TYPES = {"music": "songs", "video": "musicvideos"}


@cache
def _get_common_shortcuts() -> list[tuple[str, str, str]]:
    """
    Build and cache the menu-mode Common shortcuts.

    :return: List of (label, action, icon) tuples.
    """
    return [
        (
            xbmc.getLocalizedString(3),
            "ActivateWindow(Videos)",
            "DefaultVideo.png",
        ),
        (
            xbmc.getLocalizedString(342),
            "ActivateWindow(Videos,videodb://movies/titles/,return)",
            "DefaultMovies.png",
        ),
        (
            xbmc.getLocalizedString(20343),
            "ActivateWindow(Videos,videodb://tvshows/titles/,return)",
            "DefaultTVShows.png",
        ),
        (
            xbmc.getLocalizedString(2),
            "ActivateWindow(Music,musicdb://,return)",
            "DefaultMusicAlbums.png",
        ),
        (
            xbmc.getLocalizedString(20389),
            "ActivateWindow(Videos,videodb://musicvideos/titles/,return)",
            "DefaultMusicVideos.png",
        ),
        (
            xbmc.getLocalizedString(589),
            "PlayerControl(PartyMode)",
            "DefaultAudio.png",
        ),
        (
            xbmc.getLocalizedString(589) + " (" + xbmc.getLocalizedString(20389) + ")",
            "PlayerControl(PartyMode(video))",
            "DefaultMusicVideos.png",
        ),
        (
            xbmc.getLocalizedString(1),
            "ActivateWindow(Pictures)",
            "DefaultPicture.png",
        ),
        (
            xbmc.getLocalizedString(8),
            "ActivateWindow(Weather)",
            "DefaultAddonWeather.png",
        ),
        (
            xbmc.getLocalizedString(350),
            "ActivateWindow(Programs)",
            "DefaultProgram.png",
        ),
        (xbmc.getLocalizedString(341), "PlayDVD", "DefaultDVDFull.png"),
        (
            xbmc.getLocalizedString(13391),
            "EjectTray()",
            "DefaultDVDFull.png",
        ),
        (
            xbmc.getLocalizedString(5),
            "ActivateWindow(Settings)",
            "DefaultAddon.png",
        ),
        (
            xbmc.getLocalizedString(7),
            "ActivateWindow(FileManager)",
            "DefaultFolder.png",
        ),
        (
            xbmc.getLocalizedString(13200),
            # Kodi's login screen picking the profile that is loaded stops the
            # services and has no way back (CProfileManager::LoadProfile).
            "System.LogOff",
            "DefaultUser.png",
        ),
        (
            xbmc.getLocalizedString(10007),
            "ActivateWindow(SystemInformation)",
            "DefaultAddon.png",
        ),
        (
            xbmc.getLocalizedString(14111),
            "ActivateWindow(EventLog)",
            "DefaultAddon.png",
        ),
        (
            xbmc.getLocalizedString(10134),
            "ActivateWindow(FavouritesBrowser)",
            "DefaultFavourites.png",
        ),
    ]


def _skin_shortcuts(entries: list[dict]) -> list[tuple[str, str, str]]:
    """
    Turn a skin's own Common shortcuts, the ``shortcuts`` option, into list rows.

    :param entries: {label, action, icon} dicts; a label may be ``$LOCALIZE[...]``.
    :return: List of (label, action, icon) tuples.
    """
    return [
        (expand_localize(entry["label"]), entry["action"], entry["icon"])
        for entry in entries
    ]


@cache
def _get_pvr_shortcuts(kind: str) -> list[tuple[str, str, str]]:
    """
    Build and cache the menu-mode windows of a PVR kind.

    :param kind: ``TV`` or ``Radio``.
    :return: List of (label, action, icon) tuples.
    """
    first = _PVR_KINDS[kind][1]
    return [
        (
            xbmc.getLocalizedString(first + offset),
            f"ActivateWindow({kind}{name})",
            f"DefaultPVR{name}.png",
        )
        for name, offset in _PVR_WINDOWS.items()
    ]


@cache
def _get_pvr_rows(kind: str) -> list[tuple[str, str, str, str]]:
    """
    Build and cache the widget-mode rows of a PVR kind, each with the sort it reads in.

    :param kind: ``TV`` or ``Radio``.
    :return: List of (label, path, sortby, sortorder) tuples.
    """
    top, first, played, searches = _PVR_KINDS[kind]
    k = kind.lower()
    return [
        (xbmc.getLocalizedString(top), f"pvr://{k}/", "userpreference", "ascending"),
        (
            xbmc.getLocalizedString(first + _PVR_WINDOWS["Recordings"]),
            f"pvr://recordings/{k}/active/?view=flat",
            "date",
            "descending",
        ),
        (
            _L(played),
            f"pvr://channels/{k}/*?view=lastplayed",
            "lastplayed",
            "descending",
        ),
        (
            xbmc.getLocalizedString(first),
            f"pvr://channels/{k}/*",
            "userpreference",
            "ascending",
        ),
        (
            xbmc.getLocalizedString(first + _PVR_WINDOWS["Timers"]),
            f"pvr://timers/{k}/timers/?view=hidedisabled",
            "date",
            "ascending",
        ),
        (
            _L(searches),
            f"pvr://search/{k}/savedsearches/",
            "date",
            "descending",
        ),
    ]


@cache
def _get_settings_shortcuts() -> list[tuple[str, str, str]]:
    """
    Build and cache the menu-mode Settings shortcuts.

    :return: List of (label, action, icon) tuples.
    """
    return [
        (
            xbmc.getLocalizedString(14200),
            "ActivateWindow(Settings,player)",
            "DefaultAddon.png",
        ),
        (
            xbmc.getLocalizedString(14211),
            "ActivateWindow(Settings,media)",
            "DefaultAddon.png",
        ),
        (
            xbmc.getLocalizedString(14204),
            "ActivateWindow(Settings,pvr)",
            "DefaultAddon.png",
        ),
        (
            xbmc.getLocalizedString(14206),
            "ActivateWindow(Settings,interface)",
            "DefaultAddon.png",
        ),
        (
            xbmc.getLocalizedString(14036),
            "ActivateWindow(Settings,services)",
            "DefaultAddon.png",
        ),
        (
            xbmc.getLocalizedString(13000),
            "ActivateWindow(Settings,system)",
            "DefaultAddon.png",
        ),
        (
            xbmc.getLocalizedString(10035),
            "ActivateWindow(SkinSettings)",
            "DefaultAddon.png",
        ),
    ]


@cache
def _get_kodi_commands() -> list[tuple[str, str, str]]:
    """
    Build and cache the menu-mode Kodi commands.

    :return: List of (label, action, icon) tuples.
    """
    return [
        (xbmc.getLocalizedString(13013), "Reboot", "DefaultShortcut.png"),
        (
            xbmc.getLocalizedString(13005),
            "Shutdown",
            "DefaultShortcut.png",
        ),
        (
            xbmc.getLocalizedString(13016),
            "Powerdown",
            "DefaultShortcut.png",
        ),
        (xbmc.getLocalizedString(13009), "Quit", "DefaultShortcut.png"),
        (
            xbmc.getLocalizedString(13010),
            "Hibernate",
            "DefaultShortcut.png",
        ),
        (xbmc.getLocalizedString(13011), "Suspend", "DefaultShortcut.png"),
        (
            xbmc.getLocalizedString(20150),
            "AlarmClock(shutdowntimer,Shutdown())",
            "DefaultShortcut.png",
        ),
        (
            xbmc.getLocalizedString(20151),
            "CancelAlarm(shutdowntimer)",
            "DefaultShortcut.png",
        ),
        (
            xbmc.getLocalizedString(360),
            "ActivateScreensaver",
            "DefaultShortcut.png",
        ),
        (xbmc.getLocalizedString(13014), "Minimize", "DefaultShortcut.png"),
        (
            xbmc.getLocalizedString(20045),
            "MasterMode",
            "DefaultShortcut.png",
        ),
        (
            xbmc.getLocalizedString(653) + " (" + xbmc.getLocalizedString(3) + ")",
            "UpdateLibrary(video)",
            "DefaultMovies.png",
        ),
        (
            xbmc.getLocalizedString(653) + " (" + xbmc.getLocalizedString(2) + ")",
            "UpdateLibrary(music)",
            "DefaultMusicAlbums.png",
        ),
        (
            xbmc.getLocalizedString(334) + " (" + xbmc.getLocalizedString(3) + ")",
            "CleanLibrary(video)",
            "DefaultMovies.png",
        ),
        (
            xbmc.getLocalizedString(334) + " (" + xbmc.getLocalizedString(2) + ")",
            "CleanLibrary(music)",
            "DefaultMusicAlbums.png",
        ),
    ]


# _browse_level returns this for "..", and None for a cancel.
_BACK_SENTINEL = object()

# Database paths are content endpoints and are never listed.
_ENDPOINT_PREFIXES = ("videodb://", "musicdb://")

# Files Kodi lists as folders but plays (PlayListFactory IsPlaylist, .xsp, RSS).
_FOLDER_PLAYLISTS = (
    ".m3u",
    ".m3u8",
    ".b4s",
    ".pls",
    ".strm",
    ".wpl",
    ".asx",
    ".ram",
    ".url",
    ".pxml",
    ".xspf",
    ".xsp",
    ".rss",
)

# A real path rather than an action: a URL scheme, a local path or a Windows drive.
_PATH_RE = re.compile(r"[a-z][a-z0-9+.-]*://|/|[a-z]:[\\/]", re.IGNORECASE)

# A standalone game in addons://sources/game is a file Kodi plays; nothing lists it.
_GAME_SCHEME = "game://"

# A script add-on in an add-on source is a file too: Kodi runs it (CExecString::Parse).
_SCRIPT_SCHEME = "script://"

# A PVR kind's label, its "… channels" string, then its recently played and saved
# searches rows'; Kodi numbers its five window names from the second, as offset below.
_PVR_KINDS = {
    "TV": (19020, 10700, 32854, 32856),
    "Radio": (19021, 10705, 32855, 32857),
}
_PVR_WINDOWS = {"Guide": 2, "Channels": 0, "Recordings": 1, "Timers": 3, "Search": 4}

# A pvr:// list's section and kind (CPVRGUIDirectory::GetDirectory); a bare kind lists
# category tiles, each of which carries its own window.
_PVR_PATH = re.compile(
    r"pvr://(?:(channels|guide|recordings|search|timers)/)?(tv|radio)/(rules/)?",
    re.IGNORECASE,
)
# An action opening a PVR window, by its name in CWindowTranslator's table.
_PVR_ACTION = re.compile(
    r"(?:Activate|Replace)Window\(\s*((?:tv|radio)"
    r"(?:channels|guide|recordings|search|timerrules|timers))\s*[,)]",
    re.IGNORECASE,
)

# Kodi's favourites files, read in this order (CFavouritesService::ReInit).
_FAVOURITES_XML = (
    "special://xbmc/system/favourites.xml",
    "special://profile/favourites.xml",
)
# GetFavourites' type and path parameter per builtin (FavouritesOperations.cpp).
_FAVOURITE_TYPE = {
    "activatewindow": ("window", 1),
    "playmedia": ("media", 0),
    "runscript": ("script", 0),
    "startandroidactivity": ("androidapp", 0),
}

# An & that starts no XML entity, which CXBMCTinyXML2::ParseHelper escapes.
_BARE_AMP = re.compile(r"&(?!(?:amp|lt|gt|quot|apos|#x[a-fA-F0-9]{1,4}|#[0-9]{1,5});)")
# Comments, CDATA and start tags (group 1), quoted values in them, and the whitespace
# tinyxml2 keeps there, a line break as one LF (StrPair::GetStr).
_MARKUP = re.compile(
    r"""<!--.*?-->|<!\[CDATA\[.*?\]\]>"""
    r"""|(<[^\s<>/!?][^<>"']*(?:(?:"[^"]*"|'[^']*')[^<>"']*)*>)""",
    re.DOTALL,
)
_ATTR_VALUE = re.compile(r""""[^"]*"|'[^']*'""")
_ATTR_BREAK = re.compile(r"\r\n?|\n\r?|\t")

# Widget mode offers no "Use this path" in these.
_NO_USE_PATH = {
    "library://video/",
    "library://music/",
}

# Hidden from library listings, as the top level has their own entries.
_SUPPRESS_ITEMS = {
    "library://video/playlists.xml/",
    "library://music/playlists.xml/",
    "library://video/addons.xml/",
    "library://music/addons.xml/",
    "library://video/files.xml/",
    "library://music/files.xml/",
}

# Kodi's window adds New playlist items in these folders; JSON-RPC lists lack them.
_PLAYLIST_NODES = {
    "library://video/playlists.xml/": "special://videoplaylists/",
    "library://music/playlists.xml/": "special://musicplaylists/",
}

# Those folders take the icons their nodes name, not their media type's.
_PLAYLIST_ICON = {
    "special://videoplaylists/": "DefaultVideoPlaylists.png",
    "special://musicplaylists/": "DefaultMusicPlaylists.png",
}

_FLAT_XML_SUFFIXES = {
    "titles.xml/",
    "recentlyaddedmovies.xml/",
    "recentlyaddedepisodes.xml/",
    "recentlyaddedmusicvideos.xml/",
    "inprogressmovies.xml/",
    "inprogressepisodes.xml/",
}

# First matching prefix wins, so _derive_type needs this order.
_PATH_TYPE_PREFIXES = [
    ("videodb://movies/", "movies"),
    ("videodb://tvshows/", "tvshows"),
    ("videodb://musicvideos/", "musicvideos"),
    ("videodb://recentlyadded", "mixed"),
    ("videodb://inprogress", "mixed"),
    ("library://video/movies/", "movies"),
    ("library://video/tvshows/", "tvshows"),
    ("library://video/musicvideos/", "musicvideos"),
    ("library://video/recentlyadded/", "mixed"),
    ("library://video/inprogress/", "mixed"),
    ("library://video/", "video"),
    ("musicdb://", "music"),
    ("library://music/", "music"),
    ("special://videoplaylists/", "video"),
    ("special://musicplaylists/", "music"),
    ("addons://sources/video", "video"),
    ("addons://sources/audio", "music"),
    ("addons://sources/executable", "programs"),
    ("addons://sources/image", "pictures"),
    ("addons://sources/game", "games"),
]

_TYPE_WINDOW = dict.fromkeys(("music", "albums", "artists", "songs"), "Music") | {
    "programs": "Programs",
    "pictures": "Pictures",
    "games": "Games",
}

# Items _item_type reads, so a few untyped rows at the top don't hide the type.
_TYPE_PROBE_LIMIT = 10

_TYPE_ICON = {
    "movies": "DefaultMovies.png",
    "tvshows": "DefaultTVShows.png",
    "musicvideos": "DefaultMusicVideos.png",
    "mixed": "DefaultVideo.png",
    "video": "DefaultVideo.png",
    "music": "DefaultMusicAlbums.png",
    "albums": "DefaultMusicAlbums.png",
    "artists": "DefaultArtist.png",
    "songs": "DefaultMusicSongs.png",
    "programs": "DefaultProgram.png",
    "pictures": "DefaultPicture.png",
    "games": "DefaultAddonGame.png",
}

_ADDON_ICON = {
    "video": "DefaultAddonVideo.png",
    "music": "DefaultAddonMusic.png",
    "programs": "DefaultAddonProgram.png",
    "pictures": "DefaultAddonPicture.png",
    "games": "DefaultAddonGame.png",
}

_LIBRARY_PATH_MAP = {
    "movie": "videodb://movies/titles/{id}/",
    "tvshow": "videodb://tvshows/titles/{id}/",
    "musicvideo": "videodb://musicvideos/titles/{id}/",
    "artist": "musicdb://artists/{id}/",
    "album": "musicdb://albums/{id}/",
    "song": "musicdb://songs/{id}/",
}

# A filter node's <content> → the database folder of its groups and the groups listed
# there (CSmartPlaylistDirectory::GetDirectory).
_MUSIC_GROUPS = ("musicdb://", "genres years originalyears roles sources".split())
_FILTER_GROUPS = {
    "movies": (
        "videodb://movies/",
        "genres years actors directors studios sets countries tags videoversions".split(),
    ),
    "tvshows": ("videodb://tvshows/", "genres years actors studios tags".split()),
    "musicvideos": (
        "videodb://musicvideos/",
        "genres years artists albums directors studios tags".split(),
    ),
    "artists": _MUSIC_GROUPS,
    "albums": _MUSIC_GROUPS,
    "songs": _MUSIC_GROUPS,
}

# A visible condition that only hides an empty list; not MovieSets, as HasSets is false
# while every set holds one movie.
_LIBRARY_GATE = re.compile(r"Library\.HasContent\((\w+)\)", re.IGNORECASE)
_CONTENT_GATE = dict.fromkeys(("artists", "albums", "songs"), "music") | {
    "movies": "movies",
    "tvshows": "tvshows",
    "musicvideos": "musicvideos",
}


def _is_endpoint(path: str) -> bool:
    """
    Return True if path is a content endpoint, returned directly without fetching or
    drilling into: videodb:// / musicdb:// database paths and *.xsp / *.m3u(8) playlists.
    """
    # Kodi reads a protocol and an extension in any case (CURL::SetProtocol and
    # URIUtils::HasExtension lower-case them).
    lowered = path.lower()
    return (
        any(lowered.startswith(p) for p in _ENDPOINT_PREFIXES)
        or lowered.endswith(".xsp")
        or lowered.endswith((".m3u", ".m3u8"))
    )


def _is_folder(item: dict) -> bool:
    """Return True if a listed item is a folder to browse into (a playlist isn't)."""
    return item["filetype"] == "directory" and not _is_endpoint(item["file"])


def _is_plain_folder(item: dict) -> bool:
    """Return True if a listed item is a directory, not a playlist listed as one."""
    return item["filetype"] == "directory" and not item["file"].lower().endswith(
        _FOLDER_PLAYLISTS
    )


def _is_known_flat(path: str) -> bool:
    """
    Return True if path is a known flat content node (titles, recently added,
    etc.). These are returned as endpoints without fetching.
    """
    return any(path.endswith(suffix) for suffix in _FLAT_XML_SUFFIXES)


def _is_flat_content(items) -> bool:
    """
    Return True if fetched items represent flat content rather than navigation
    nodes. Fallback for paths not covered by _is_known_flat.
    """
    return bool(items) and any(
        item.get("type", "unknown") != "unknown" for item in items
    )


def _build_library_path(item_type: str, item_id: int) -> str | None:
    """
    Construct a videodb/musicdb path for an individual library item.

    :param item_type: Kodi item type (movie, tvshow, etc.).
    :param item_id: Database ID.
    :return: Library path string or None if type is unknown.
    """
    template = _LIBRARY_PATH_MAP.get(item_type)
    if not template:
        return None
    return template.format(id=item_id)


def _library_folder(host: str) -> str:
    """
    The folder Kodi reads a library:// host's nodes from (CLibraryDirectory::GetNode):
    the profile's own if it has one for host, else Kodi's. A profile that shares the
    master's library shares its nodes too (CProfileManager::GetLibraryFolder).

    :param host: ``video`` or ``music``.
    :return: The folder, a special:// path ending in ``/``.
    """
    database = os.path.normpath(xbmcvfs.translatePath("special://database/"))
    own = os.path.normpath(xbmcvfs.translatePath("special://profile/Database/"))
    profile = "profile" if database == own else "masterprofile"
    folder = f"special://{profile}/library/{host}/"
    return (
        folder if xbmcvfs.exists(folder) else f"special://xbmc/system/library/{host}/"
    )


def _db_path(path: str) -> str:
    """
    The videodb:// or musicdb:// list a library:// filter node lists when it only
    groups (no rule, order or limit), which a scan number can follow; the node sorts
    it by label. Any other path comes back as it is.

    :param path: The picked path.
    :return: Its database list, or path.
    """
    lowered = _lower_scheme(path)
    if not (
        lowered.startswith("library://")
        and lowered.rstrip("/").lower().endswith(".xml")
    ):
        return path
    host, _, node = lowered.removeprefix("library://").rstrip("/").partition("/")
    with xbmcvfs.File(_library_folder(host) + node) as file:
        data = bytes(file.readBytes())
    try:
        root = ETree.fromstring(data)
    except ETree.ParseError:
        # xbmcvfs reads a missing node as empty, which fails to parse.
        return path
    content = root.findtext("content")
    base, groups = _FILTER_GROUPS.get(content, ("", []))
    group = root.find("group")
    if (
        root.tag != "node"
        or root.get("type") != "filter"
        or any(root.find(tag) is not None for tag in ("rule", "order", "limit"))
        or group is None
        or group.get("mixed", "").lower() == "true"
        or group.text not in groups
    ):
        return path
    if visible := root.get("visible", ""):
        gate = _LIBRARY_GATE.fullmatch(visible)
        if not gate or gate[1].lower() != _CONTENT_GATE[content]:
            return path
    return f"{base}{group.text}/"


def _is_action_string(path: str) -> bool:
    """
    Return True if path is an action/command string rather than a real path:
    no URL scheme or local root, or a standalone game or script, which Kodi runs.

    :param path: String to test.
    :return: True if this looks like a Kodi action, not a browsable path.
    """
    return not _PATH_RE.match(path) or _lower_scheme(path).startswith(
        (_GAME_SCHEME, _SCRIPT_SCHEME)
    )


def _pvr_window(path: str) -> tuple[str, str] | None:
    """
    Kodi's window for a pvr:// path as (kind, name), ``("TV", "Recordings")``; a
    category list opens in Channels. None for any other path.
    """
    if not (match := _PVR_PATH.match(path)):
        return None
    section, kind, rules = match.groups()
    name = "TimerRules" if rules else (section or "channels").capitalize()
    return ("TV" if kind.lower() == "tv" else "Radio"), name


def _command_gate(action: str) -> str:
    """
    A menu command's visible condition: one opening a PVR window shows only with a
    PVR client and outside that window, a log off with a second profile; else empty.
    """
    if match := _PVR_ACTION.match(action):
        return f"System.HasPVRAddon + !Window.IsActive({match[1]})"
    if action.lower() == "system.logoff":
        return "Integer.IsGreater(System.ProfileCount,1)"
    return ""


def _fetch_raw(path: str, limit: int | None = None) -> list[dict] | None:
    """
    Fetch a directory listing (its first limit items) without a progress dialog.
    None when Kodi answers with an error (unreachable, not shared), [] when empty.
    """
    params = {"directory": path}
    if not _lower_scheme(path).startswith("special://"):
        params["media"] = "files"
    result = json_call(
        "Files.GetDirectory",
        properties=["thumbnail"],
        limit=limit,
        params=params,
        parent="browse_content",
    )
    if "result" not in result:
        return None
    return result["result"].get("files", [])


def _get_directory(path: str, heading: str):
    """Fetch a directory listing via JSON-RPC, showing a progress dialog."""
    progress = DialogProgress()
    progress.create(heading, _get_strings()["getting_directory"])
    files = _fetch_raw(path)
    progress.close()
    return files


def _walk_playlists(path: str):
    """
    Recursively collect .xsp, .m3u and .m3u8 items from *path*.
    """
    items = []
    for item in _fetch_raw(path) or []:
        f = item["file"]
        if f.lower().endswith((".xsp", ".m3u", ".m3u8")):
            items.append(item)
        elif item["filetype"] == "directory" and not f.lower().endswith(
            (".xml/", ".xml")
        ):
            items.extend(_walk_playlists(f))
    return items


def _read_xsp_type(path: str) -> str:
    """
    Read an .xsp file's type as Kodi loads it: root tag in any case, no type
    ``songs``, an old type renamed. Returns "unknown" on any failure.
    """
    try:
        translated = xbmcvfs.translatePath(path)
        with xbmcvfs.File(translated) as f:
            data = f.read()
        root = ETree.fromstring(data)
        if root.tag.lower() == "smartplaylist":
            # CSmartPlaylist::Reset's default.
            kind = root.get("type", "songs")
            return _OLD_XSP_TYPES.get(kind, kind)
    except Exception:
        log.exception(
            f"browse → could not read smart playlist type of {path}", log.DEBUG
        )
    return "unknown"


def _lower_scheme(path: str) -> str:
    """
    Lower-case a path's protocol only, as Kodi does: it matches database node names
    by exact case (CDirectoryNodeOverview::GetChildType).

    :param path: A path or action string.
    :return: path with its protocol lower-cased.
    """
    scheme, sep, rest = path.partition("://")
    return scheme.lower() + sep + rest if sep else path


def _derive_type(path: str) -> str:
    """Derive the content type string for a path."""
    if path.lower().endswith(".xsp"):
        return _read_xsp_type(path)
    lowered = _lower_scheme(path)
    for prefix, content_type in _PATH_TYPE_PREFIXES:
        if lowered.startswith(prefix):
            return content_type
    return "unknown"


def _item_type(path: str, depth: int = 0) -> str:
    """
    Plural type of the items path lists (``albums``), ``mixed`` for more than one,
    else ``unknown``. depth reads it that many folders down, in the first folder.

    :param path: Content path.
    :param depth: Folder levels to descend before reading the type.
    :return: Plural item type.
    """
    items = _fetch_raw(path, limit=_TYPE_PROBE_LIMIT) or []
    if depth:
        folder = next((i["file"] for i in items if i["filetype"] == "directory"), None)
        return _item_type(folder, depth - 1) if folder else "unknown"
    types = {i.get("type", "unknown") for i in items} - {"unknown"}
    if len(types) > 1:
        return "mixed"
    return f"{types.pop()}s" if types else "unknown"


def _build_result(
    path: str, label: str, mode: str, origin: tuple[str, dict] | None = None
) -> dict[str, str]:
    """
    Build the final return dict for a selected path.
    Widget mode returns ``{path, label, icon, target}``; menu mode adds
    ``{type, window, action, update, visible}``, and a command has no target.

    :param path: Selected path or action string.
    :param label: Display label for the result.
    :param mode: "widget" or "menu".
    :param origin: (type, icon map) of what it was picked under or opened in, if any.
    :return: Result dict.
    """

    if mode == "menu" and _is_action_string(path):
        lowered = _lower_scheme(path)
        if lowered.startswith(_GAME_SCHEME):
            icon, action = _TYPE_ICON["games"], 'PlayMedia("%s")' % path
        elif lowered.startswith(_SCRIPT_SCHEME):
            script = path[len(_SCRIPT_SCHEME) :]
            icon, action = _ADDON_ICON["programs"], 'RunScript("%s")' % script
        else:
            icon, action = "DefaultShortcut.png", path
        return {
            "path": path,
            "label": label,
            "icon": icon,
            "type": "command",
            "window": "",
            "action": action,
            "update": "",
            # Stored over a built-in entry, it drops the condition its old target set
            "visible": _command_gate(path),
        }

    content_type, icons = _derive_type(path), _TYPE_ICON
    # A path with no type (a plugin, a folder) takes its add-on or media source's.
    if content_type == "unknown" and origin:
        content_type, icons = origin
    icon = _PLAYLIST_ICON.get(_lower_scheme(path)) or icons.get(
        content_type, "DefaultFolder.png"
    )
    window = _TYPE_WINDOW.get(content_type, "Videos")
    if pvr_window := _pvr_window(path):
        kind, name = pvr_window
        window, icon = kind + name, f"DefaultPVR{name}.png"
    result = {
        "path": path,
        "label": label,
        "icon": icon,
        "target": window.lower(),
    }

    if mode == "menu":
        quoted = paramify(path)
        result.update(
            {
                "type": content_type,
                "window": window,
                "action": "ActivateWindow(%s,%s,return)" % (window, quoted),
                "update": "Container.Update(%s)" % quoted,
                "visible": "System.HasPVRAddon" if pvr_window else "",
            }
        )

    return result


def _browse_static_list(
    shortcuts: list[tuple[str, str, str]], heading: str
) -> tuple[str, str, str] | None:
    """
    Show a flat select dialog of static shortcut entries.

    :param shortcuts: List of (label, action, icon) tuples.
    :param heading: Dialog heading.
    :return: (action, label, icon) tuple, or None if cancelled.
    """
    s = _get_strings()
    labels = [s["back"]] + [label for label, _, _ in shortcuts]
    idx = Dialog().select(heading, labels)

    if idx < 1:
        return None

    label, action, icon = shortcuts[idx - 1]
    return action, label, icon


def _keep_breaks(markup: re.Match) -> str:
    """
    A start tag with each tab and line break in its attribute values written as a
    character reference, as tinyxml2 reads them; a comment or CDATA as it is.

    :param markup: A _MARKUP match.
    :return: The markup, escaped.
    """
    if not markup[1]:
        return markup[0]
    return _ATTR_VALUE.sub(
        lambda value: _ATTR_BREAK.sub(
            lambda m: "&#9;" if m[0] == "\t" else "&#10;", value[0]
        ),
        markup[1],
    )


def _read_favourites() -> list[tuple[str, str, str | None]]:
    """
    Kodi's favourites as CFavouritesService loads them: each named <favourite> in
    the system file then the profile's, its text the whole action Kodi runs, a
    repeated action listed once.

    :return: (action, label, thumb) tuples.
    """
    favourites = {}
    for path in _FAVOURITES_XML:
        # Read through Kodi's VFS as CFile does; a missing file reads empty.
        with xbmcvfs.File(path) as file:
            data = bytes(file.readBytes())
        if not data:
            continue
        # Kodi takes the bytes as UTF-8 unchecked and escapes a bare & first
        text = _BARE_AMP.sub("&amp;", data.decode("utf-8", errors="replace"))
        # tinyxml2 keeps a tab or line break in a name or thumb, which ElementTree reads
        # as a space unless it is a character reference.
        text = _MARKUP.sub(_keep_breaks, text)
        try:
            root = ETree.fromstring(text)
        except ETree.ParseError as error:
            log.debug(f"browse → could not read {path}: {error}")
            continue
        for fav in root.findall("favourite"):
            action = (fav.text or "").strip()
            if action and "name" in fav.attrib:
                favourites.setdefault(
                    action, (action, fav.get("name"), fav.get("thumb", ""))
                )
    return list(favourites.values())


def _favourite_key(action: str, label: str, thumb: str) -> tuple[str, str, str, str]:
    """
    What Favourites.GetFavourites tells of a favourite: its title, thumb, type
    and target (FavouritesOperations.cpp), read from its whole action.

    :param action: The favourite's whole action.
    :param label: Its name.
    :param thumb: Its thumb, "" for none.
    :return: (title, thumbnail, type, path or windowparameter).
    """
    function, params = split_exec(action)
    kind, index = _FAVOURITE_TYPE.get(function, ("unknown", None))
    in_range = index is not None and index < len(params)
    return label, thumb, kind, deparamify(params[index]) if in_range else ""


def _as_read(text: str) -> str:
    """
    A JSON-RPC string as _read_favourites reads the file: Omega passes a byte that
    isn't UTF-8 through, surrogate-escaped (python.string.outtm); Piers sends no reply.

    :param text: A string from Kodi's JSON-RPC.
    :return: The string with each such byte replaced, as the file decode does.
    """
    return text.encode("utf-8", "surrogateescape").decode("utf-8", "replace")


def _listed_favourites() -> list[tuple[str, str, str]]:
    """
    The file's favourites that Favourites.GetFavourites lists too (Kodi drops locked
    sources' and parameterless ones, CFavouritesURL::Parse). With no list, all of
    them, or none while locked outside master mode, as Kodi filters those lists.

    :return: (action, label, thumb) tuples, in Kodi's order.
    """
    # Kodi never lists a favourite whose builtin has no parameters, so drop those first.
    favourites = [fav for fav in _read_favourites() if split_exec(fav[0])[1]]
    response = json_call(
        "Favourites.GetFavourites",
        properties=["path", "thumbnail", "windowparameter"],
        parent="browse_favourites",
    )
    if "result" not in response:
        log.warning(f"browse → Favourites.GetFavourites failed: {response}")
        return [] if condition("System.HasLocks + !System.IsMaster") else favourites
    listed = Counter(
        (
            _as_read(row["title"]),
            _as_read(row.get("thumbnail", "")),
            row["type"],
            _as_read(row.get("path") or row.get("windowparameter", "")),
        )
        for row in response["result"].get("favourites") or []
    )
    keys = [_favourite_key(*favourite) for favourite in favourites]
    # Kodi hid one of several alike, and which can't be told: all of them stay hidden.
    in_file = Counter(keys)
    return [fav for fav, key in zip(favourites, keys) if in_file[key] <= listed[key]]


def _browse_favourites(heading: str) -> tuple[str, str, str] | None:
    """
    Show user's Kodi favourites as selectable shortcuts, each saved with the
    action Kodi runs for it.

    :param heading: Dialog heading.
    :return: (action, label, icon) tuple, or None if cancelled.
    """
    s = _get_strings()
    favourites = _listed_favourites()
    if not favourites:
        Dialog().notification(heading, s["no_favourites_found"], time=2000)
        return None

    labels = [s["back"]] + [label for _, label, _ in favourites]
    idx = Dialog().select(heading, labels)

    if idx < 1:
        return None

    action, label, thumb = favourites[idx - 1]
    return action, label, thumb or "DefaultFavourites.png"


def _browse_level(path: str, heading: str, mode: str = "widget", folders: bool = False):
    """
    Returned label uses heading for endpoints/flat/empty/use-path,
    item label for files, and propagates from sub-levels for directories.

    :param path: Directory path to browse.
    :param heading: Dialog heading and fallback label.
    :param mode: "widget" (default) or "menu".
    :param folders: List folders only, so a file can't be picked.
    :return: ``(path, label)``, ``_BACK_SENTINEL`` (back), or None.
    """
    s = _get_strings()

    while True:
        if _is_endpoint(path):
            return path, heading

        if _is_known_flat(path):
            return path, heading

        items = _get_directory(path, heading)

        # A picture source that can't be listed is never saved as the path
        if items is None and folders:
            Dialog().notification(heading, s["cannot_list"], time=2000)
            return _BACK_SENTINEL

        if not items:
            return path, heading

        # UPnP picture folders type their items; folders mode still lists them
        if not folders and _is_flat_content(items):
            return path, heading

        if mode == "menu":
            for item in items:
                if target := _PLAYLIST_NODES.get(item["file"]):
                    item.update(file=target, filetype="file")

        items = [
            item
            for item in items
            if item["file"] not in _SUPPRESS_ITEMS
            and (not folders or _is_plain_folder(item))
            # A widget can't list a standalone game or script: only a menu item runs it
            and not (
                mode == "widget"
                and _lower_scheme(item["file"]).startswith(
                    (_GAME_SCHEME, _SCRIPT_SCHEME)
                )
            )
        ]

        suppress_use_path = mode == "widget" and path in _NO_USE_PATH
        labels = [s["back"]]
        if not suppress_use_path:
            labels.append(s["use_this_path"])
        offset = len(labels)

        for item in items:
            label = item["label"]
            if _is_folder(item):
                label += "  >"
            labels.append(label)

        idx = Dialog().select(heading, labels)

        if idx == -1:
            return None

        if idx == 0:
            return _BACK_SENTINEL

        if not suppress_use_path and idx == 1:
            return path, heading

        selected = items[idx - offset]

        if selected["filetype"] != "directory":
            if mode == "menu" and selected.get("id") and selected.get("type"):
                db_path = _build_library_path(selected["type"], selected["id"])
                if db_path:
                    return db_path, selected["label"]
            return selected["file"], selected["label"]

        next_path = selected["file"]

        if next_path == path:
            return next_path, selected["label"]

        result = _browse_level(next_path, selected["label"], mode, folders)
        if result is _BACK_SENTINEL:
            continue
        return result


def _browse_playlist_list(playlist_items, heading: str):
    """
    Show a flat select dialog listing *playlist_items*.

    Returns (path, label), _BACK_SENTINEL, or None.
    """
    s = _get_strings()
    labels = [s["back"]] + [item["label"] for item in playlist_items]
    idx = Dialog().select(heading, labels)

    if idx == -1:
        return None
    if idx == 0:
        return _BACK_SENTINEL

    item = playlist_items[idx - 1]
    return item["file"], item["label"]


def _suits_media(path: str, media: str) -> bool:
    """Return True if a playlist suits media: an .m3u(8), or an .xsp of its types."""
    return (
        not path.lower().endswith(".xsp")
        or _read_xsp_type(path) in _PLAYLIST_TYPES[media]
    )


def _browse_playlists(
    media: str, heading: str, hidden: list[str]
) -> tuple[str, str] | None:
    """
    Show a 'My Playlists / Skin Playlists' sub-picker, then a flat playlist list.
    Skin playlists list only those of the media's types.

    :param media: ``video`` or ``music``.
    :param heading: Dialog heading.
    :param hidden: Playlist paths never offered (``hide_playlists``).
    :return: ``(path, label)``, or None.
    """
    s = _get_strings()
    sources = _PLAYLIST_SOURCES[media]

    while True:
        labels = [
            s["back"],
            s["my_playlists"] + "  >",
            s["skin_playlists"] + "  >",
        ]
        idx = Dialog().select(heading, labels)

        if idx < 1:
            return None

        skin = idx == 2
        paths = sources["skin"] if skin else sources["my"]

        progress = DialogProgress()
        progress.create(heading, s["finding_playlists"])
        playlist_items = [
            item
            for path in paths
            # Kodi logs an error for a folder it can't list, and a skin may lack either.
            if xbmcvfs.exists(path)
            for item in _walk_playlists(path)
            if item["file"] not in hidden
            and (not skin or _suits_media(item["file"], media))
        ]
        progress.close()

        if not playlist_items:
            Dialog().notification(heading, s["no_playlists_found"], time=2000)
            continue

        result = _browse_playlist_list(playlist_items, heading)

        if result is _BACK_SENTINEL:
            continue
        return result


def _browse_addons(
    heading: str, mode: str = "widget"
) -> tuple[tuple[str, str] | None, tuple[str, dict] | None]:
    """
    Show the add-on type picker, then browse the chosen source.

    :param heading: Dialog heading.
    :param mode: "widget" (default) or "menu".
    :return: ``((path, label) or None, (source's type, add-on icons) or None)``.
    """
    s = _get_strings()
    addon_sources = _get_addon_sources()

    while True:
        labels = [s["back"]] + [label + "  >" for label, _ in addon_sources]
        idx = Dialog().select(heading, labels)

        if idx < 1:
            return None, None

        label, path = addon_sources[idx - 1]
        result = _browse_level(path, label, mode)

        if result is _BACK_SENTINEL:
            continue
        return result, (_derive_type(path), _ADDON_ICON)


def _browse_sources(media: str, heading: str) -> tuple[str, str] | None:
    """
    Show the profile's sources of one media, then browse the chosen one's folders.
    JSON-RPC lists only ``sources://video/`` itself (``RemoteAccessAllowed``).

    :param media: ``video``, ``music`` or ``pictures``.
    :param heading: Dialog heading.
    :return: ``(path, label)``, or None.
    """
    s = _get_strings()
    result = json_call(
        "Files.GetSources", params={"media": media}, parent="browse_content"
    )
    sources = result.get("result", {}).get("sources") or []
    if not sources:
        Dialog().notification(heading, s["no_sources_found"], time=2000)
        return None

    labels = [s["back"]] + [source["label"] + "  >" for source in sources]

    while True:
        idx = Dialog().select(heading, labels)

        if idx < 1:
            return None

        source = sources[idx - 1]
        result = _browse_level(source["file"], source["label"], folders=True)

        if result is _BACK_SENTINEL:
            continue
        return result


def _path_part(path: str) -> str:
    """
    A folder's path as a library path rule can hold it: from the server's name, as
    JSON-RPC drops an SMB login the library keeps. ``_`` is SQL's any-character
    wildcard, for the characters a ``;`` list, a URL, a quoted param or LIKE misreads.

    :param path: Folder path, as Kodi lists it.
    :return: The part to match.
    """
    if "://" in path:
        host, _, folder = path.partition("://")[2].partition("/")
        path = f"{host.rpartition('@')[2]}/{folder}"
    return re.sub(r'[\\%;"|=]', "_", path)


def browse_folder_parts(heading: str) -> list[str]:
    """
    Pick a folder in the profile's video sources. A source or folder made of several
    (``multipath://``) gives each one, as the library stores them.

    :param heading: Dialog heading.
    :return: The parts of the paths to match, [] when nothing was picked.
    """
    if not (result := _browse_sources("video", heading)):
        return []
    path = result[0]
    if path.startswith("multipath://"):
        joined = path.removeprefix("multipath://").rstrip("/")
        paths = [unquote(part) for part in joined.split("/")]
    else:
        paths = [path]
    return [_path_part(part) for part in paths]


def _choose_media(heading: str, more: bool) -> str | None:
    """
    Ask for Videos, Music or Pictures; ``more`` marks them as leading on.

    :param heading: Dialog heading.
    :param more: Add the ``  >`` of a row that opens another list.
    :return: ``video``, ``music`` or ``pictures``, or None on cancel or "..".
    """
    s = _get_strings()
    media = _get_source_media()
    arrow = "  >" if more else ""
    idx = Dialog().select(heading, [s["back"]] + [label + arrow for label, _ in media])
    return media[idx - 1][1] if idx > 0 else None


def _browse_media_sources(
    heading: str,
) -> tuple[tuple[str, str] | None, tuple[str, dict] | None]:
    """
    Pick Videos, Music or Pictures, then a folder in one of its sources (menu mode).
    ".." or cancel in a source's list goes back to the media.

    :param heading: Dialog heading.
    :return: ``((path, label) or None, (media, type icons) or None)``.
    """
    while media := _choose_media(heading, more=True):
        if result := _browse_sources(media, heading):
            return result, (media, _TYPE_ICON)
    return None, None


def _browse_pvr_rows(
    kind: str, heading: str
) -> tuple[tuple[str, str] | None, dict[str, str]]:
    """
    Pick one of a PVR kind's rows (widget mode).

    :param kind: ``TV`` or ``Radio``.
    :param heading: Dialog heading.
    :return: ``((path, label) or None, {sortby, sortorder} or {})``.
    """
    rows = _get_pvr_rows(kind)
    labels = [_get_strings()["back"]] + [label for label, _, _, _ in rows]
    idx = Dialog().select(heading, labels)
    if idx < 1:
        return None, {}
    label, path, sortby, sortorder = rows[idx - 1]
    return (path, label), {"sortby": sortby, "sortorder": sortorder}


def _custom_path(
    mode: str,
) -> tuple[tuple[str, str] | None, tuple[str, dict] | None]:
    """
    Ask for a raw path (no label). In menu mode a path with no type of its own (a
    folder, a plugin) asks which window opens it, headed by the path.

    :param mode: "widget" or "menu".
    :return: ``((path, "") or None, (media, type icons) or None)``.
    """
    s = _get_strings()
    kb = xbmc.Keyboard("", s["enter_path"])
    kb.doModal()
    path = kb.getText().strip() if kb.isConfirmed() else ""
    if not path:
        return None, None
    if (
        mode == "widget"
        or _is_action_string(path)
        or _derive_type(path) != "unknown"
        or _pvr_window(path)
    ):
        return (path, ""), None
    media = _choose_media(path, more=False)
    return ((path, ""), (media, _TYPE_ICON)) if media else (None, None)


def browse_content(cfg) -> dict[str, str | None] | str | None:
    """
    Entry point for content path browsing, called from onclick_actions. Widget mode
    returns ``{path, label, icon, target}``, a PVR or add-on row its sort; menu mode adds
    ``{type, window, action, update, visible}``; ``item_type`` when mapped.

    :param cfg: Its onclick options (resources/docs/builders/06-controls.md).
    :return: Result dict, ``""`` for None (``clearable``), or None if cancelled.
    """
    s = _get_strings()
    heading = cfg.get("heading", s["select_content"])
    mode = cfg.get("mode", "widget")
    menu = mode == "menu"
    hidden_playlists = cfg.get("hide_playlists", [])
    clear = [(s["none"], None)] if cfg.get("clearable") else []
    pvr = {s["tv"]: "TV", s["radio"]: "Radio"} if cfg.get("pvr") else {}
    # Pictures is a widget's opt-in; Media sources (every media) is the menu's
    hidden = {
        s["pictures"]: menu or not cfg.get("pictures", False),
        s["media_sources"]: not menu,
        s["tv"]: not pvr,
        s["radio"]: not pvr,
    }
    top = [src for src in _get_top_level() if not hidden.get(src[0])]
    sources = clear + top + (_get_menu_extra() if menu else [])
    labels = [
        label + ("" if label in (s["none"], s["custom_path"]) else "  >")
        for label, _ in sources
    ]

    while True:
        idx = Dialog().select(heading, labels, preselect=len(clear))

        if idx == -1:
            return None
        if clear and idx == 0:
            return ""

        label, path = sources[idx]
        origin, sort = None, {}

        if label in pvr and menu:
            result = _browse_static_list(_get_pvr_shortcuts(pvr[label]), heading)
        elif label in pvr:
            result, sort = _browse_pvr_rows(pvr[label], heading)
        elif label == s["video_playlists"]:
            result = _browse_playlists("video", heading, hidden_playlists)
        elif label == s["music_playlists"]:
            result = _browse_playlists("music", heading, hidden_playlists)
        elif label == s["pictures"]:
            result = _browse_sources("pictures", heading)
            origin = ("pictures", _TYPE_ICON)
        elif label == s["media_sources"]:
            result, origin = _browse_media_sources(heading)
        elif label == s["addons"]:
            result, origin = _browse_addons(heading, mode)
        elif label == s["custom_path"]:
            result, origin = _custom_path(mode)
        elif label == s["common"]:
            shortcuts = _skin_shortcuts(cfg.get("shortcuts", []))
            result = _browse_static_list(shortcuts + _get_common_shortcuts(), heading)
        elif label == s["settings"]:
            result = _browse_static_list(_get_settings_shortcuts(), heading)
        elif label == s["kodi_commands"]:
            result = _browse_static_list(_get_kodi_commands(), heading)
        elif label == s["favourites"]:
            result = _browse_favourites(heading)
        else:
            result = _browse_level(path, label, mode)
            if result is _BACK_SENTINEL:
                result = None

        if result is None:
            continue

        # Static lists and favourites return (action, label, icon) tuples
        if isinstance(result, tuple) and len(result) == 3:
            action, label, icon = result
            built = _build_result(action, label, mode)
            built["icon"] = icon
            return built

        path, label = result
        stored, picked = (cfg.get("current") or "").lower(), path.lower()
        if not (menu or sort):
            if picked.startswith("plugin://"):
                # Kodi would re-sort what the add-on ordered (Popular, Trending).
                sort = {"sortby": "userpreference", "sortorder": "ascending"}
            elif stored.startswith("plugin://") or (
                pvr and stored.startswith("pvr://") and not picked.startswith("pvr://")
            ):
                # The stored sort came with an add-on or PVR row: back to the default.
                sort = {"sortby": None, "sortorder": None}
        if cfg.get("db_paths"):
            path = _db_path(path)
        built = _build_result(path, label, mode, origin) | sort
        if "item_type" in cfg.get("sibling_fields", {}):
            built["item_type"] = _item_type(path, cfg.get("depth", 0))
        return built
