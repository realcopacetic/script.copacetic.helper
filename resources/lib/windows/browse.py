# author: realcopacetic

import os
import re
import xml.etree.ElementTree as ETree
from collections import Counter
from functools import cache

import xbmc
import xbmcvfs
from xbmcgui import Dialog, DialogProgress

from resources.lib.plugin.favourites import deparamify, split_exec
from resources.lib.shared import logger as log
from resources.lib.shared.utilities import ADDON, json_call

# ---------------------------------------------------------------------------
# Localisation
# ---------------------------------------------------------------------------


def _L(string_id: int) -> str:
    """
    Resolve an addon localised string by ID.

    :param string_id: Addon string ID (32xxx range).
    :return: Localised string.
    """
    return ADDON.getLocalizedString(string_id)


# The getters below are cached on first use so Kodi's language system is
# fully initialised before any getLocalizedString() calls.


@cache
def _get_strings() -> dict[str, str]:
    """
    Build and cache the localised strings dict.

    :return: Dict of string keys to localised values.
    """
    return {
        "video_library": xbmc.getLocalizedString(14236),  # Video library
        "music_library": xbmc.getLocalizedString(14237),  # Music library
        "pictures": xbmc.getLocalizedString(1),  # Pictures
        "media_sources": xbmc.getLocalizedString(20094),  # Media sources
        "none": xbmc.getLocalizedString(231),  # None
        "video_playlists": xbmc.getLocalizedString(20012),  # Video playlists
        "music_playlists": xbmc.getLocalizedString(20011),  # Music playlists
        "addons": xbmc.getLocalizedString(24001),  # Add-ons
        "custom_path": _L(32804),  # Custom path…
        "video_addons": xbmc.getLocalizedString(1037),  # Video add-ons
        "music_addons": xbmc.getLocalizedString(1038),  # Music add-ons
        "program_addons": xbmc.getLocalizedString(1043),  # Program add-ons
        "picture_addons": xbmc.getLocalizedString(1039),  # Picture add-ons
        "game_addons": xbmc.getLocalizedString(35049),  # Game add-ons
        "back": "..",
        "use_this_path": _L(32809),  # Use this path
        "my_playlists": _L(32810),  # My playlists
        "skin_playlists": _L(32811),  # Skin playlists
        "finding_playlists": _L(32812),  # Finding playlists…
        "no_playlists_found": _L(32813),  # No playlists found
        "no_favourites_found": _L(32814),  # No favourites found
        "no_sources_found": _L(32806),  # No sources found
        "cannot_list": _L(32807),  # Can't open this folder
        "getting_directory": _L(32815),  # Getting directory listing…
        "enter_path": _L(32816),  # Enter content path
        "select_content": _L(32817),  # Select content
        "common": _L(32818),  # Common
        "settings": xbmc.getLocalizedString(5),  # Settings
        "favourites": xbmc.getLocalizedString(1036),  # Favourites
        "kodi_commands": _L(32819),  # Kodi commands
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
        (s["music_library"], "library://music/"),
        (s["pictures"], None),
        (s["media_sources"], None),
        (s["video_playlists"], None),
        (s["music_playlists"], None),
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
        (xbmc.getLocalizedString(3), "video"),  # Videos
        (xbmc.getLocalizedString(2), "music"),  # Music
        (xbmc.getLocalizedString(1), "pictures"),  # Pictures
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


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

# Playlist source paths per media type.
# "my"   — user playlists (flat, single directory)
# "skin" — skinner-provided playlists (walked recursively); a skin may have either
#          folder, and one it lacks is skipped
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

# Smart playlist types each media lists (CSmartPlaylist::IsVideoType, IsMusicType)
_PLAYLIST_TYPES = {
    "video": {"movies", "tvshows", "episodes", "musicvideos", "mixed"},
    "music": {"artists", "albums", "songs", "mixed"},
}

# Old smart playlist types Kodi still loads, as their types (CSmartPlaylist::readName)
_OLD_XSP_TYPES = {"music": "songs", "video": "musicvideos"}

# ---------------------------------------------------------------------------
# Menu-mode static shortcut sources
# ---------------------------------------------------------------------------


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
        ),  # Videos
        (
            xbmc.getLocalizedString(342),
            "ActivateWindow(Videos,videodb://movies/titles/,return)",
            "DefaultMovies.png",
        ),  # Movies
        (
            xbmc.getLocalizedString(20343),
            "ActivateWindow(Videos,videodb://tvshows/titles/,return)",
            "DefaultTVShows.png",
        ),  # TV Shows
        (
            xbmc.getLocalizedString(2),
            "ActivateWindow(Music,musicdb://,return)",
            "DefaultMusicAlbums.png",
        ),  # Music
        (
            xbmc.getLocalizedString(20389),
            "ActivateWindow(Videos,videodb://musicvideos/titles/,return)",
            "DefaultMusicVideos.png",
        ),  # Music Videos
        (
            xbmc.getLocalizedString(589),
            "PlayerControl(PartyMode)",
            "DefaultAudio.png",
        ),  # Party Mode
        (
            xbmc.getLocalizedString(589) + " (" + xbmc.getLocalizedString(20389) + ")",
            "PlayerControl(PartyMode(video))",
            "DefaultMusicVideos.png",
        ),  # Party Mode (Music Videos)
        (
            xbmc.getLocalizedString(1),
            "ActivateWindow(Pictures)",
            "DefaultPicture.png",
        ),  # Pictures
        (
            xbmc.getLocalizedString(8),
            "ActivateWindow(Weather)",
            "DefaultAddonWeather.png",
        ),  # Weather
        (
            xbmc.getLocalizedString(350),
            "ActivateWindow(Programs)",
            "DefaultProgram.png",
        ),  # Programs
        (xbmc.getLocalizedString(341), "PlayDVD", "DefaultDVDFull.png"),  # Play disc
        (
            xbmc.getLocalizedString(13391),
            "EjectTray()",
            "DefaultDVDFull.png",
        ),  # Eject Tray
        (
            xbmc.getLocalizedString(5),
            "ActivateWindow(Settings)",
            "DefaultAddon.png",
        ),  # Settings
        (
            xbmc.getLocalizedString(7),
            "ActivateWindow(FileManager)",
            "DefaultFolder.png",
        ),  # File manager
        (
            xbmc.getLocalizedString(13200),
            "ActivateWindow(LoginScreen)",
            "DefaultUser.png",
        ),  # Profiles
        (
            xbmc.getLocalizedString(10007),
            "ActivateWindow(SystemInformation)",
            "DefaultAddon.png",
        ),  # System information
        (
            xbmc.getLocalizedString(14111),
            "ActivateWindow(EventLog)",
            "DefaultAddon.png",
        ),  # Events
        (
            xbmc.getLocalizedString(10134),
            "ActivateWindow(FavouritesBrowser)",
            "DefaultFavourites.png",
        ),  # Favourites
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
        ),  # Player
        (
            xbmc.getLocalizedString(14211),
            "ActivateWindow(Settings,media)",
            "DefaultAddon.png",
        ),  # Media
        (
            xbmc.getLocalizedString(14204),
            "ActivateWindow(Settings,pvr)",
            "DefaultAddon.png",
        ),  # PVR & Live TV
        (
            xbmc.getLocalizedString(14206),
            "ActivateWindow(Settings,interface)",
            "DefaultAddon.png",
        ),  # Interface
        (
            xbmc.getLocalizedString(14036),
            "ActivateWindow(Settings,services)",
            "DefaultAddon.png",
        ),  # Services
        (
            xbmc.getLocalizedString(13000),
            "ActivateWindow(Settings,system)",
            "DefaultAddon.png",
        ),  # System
        (
            xbmc.getLocalizedString(10035),
            "ActivateWindow(SkinSettings)",
            "DefaultAddon.png",
        ),  # Skin Settings
    ]


@cache
def _get_kodi_commands() -> list[tuple[str, str, str]]:
    """
    Build and cache the menu-mode Kodi commands.

    :return: List of (label, action, icon) tuples.
    """
    return [
        (xbmc.getLocalizedString(13013), "Reboot", "DefaultShortcut.png"),  # Reboot
        (
            xbmc.getLocalizedString(13005),
            "Shutdown",
            "DefaultShortcut.png",
        ),  # Shut down
        (
            xbmc.getLocalizedString(13016),
            "Powerdown",
            "DefaultShortcut.png",
        ),  # Power off
        (xbmc.getLocalizedString(13009), "Quit", "DefaultShortcut.png"),  # Quit
        (
            xbmc.getLocalizedString(13010),
            "Hibernate",
            "DefaultShortcut.png",
        ),  # Hibernate
        (xbmc.getLocalizedString(13011), "Suspend", "DefaultShortcut.png"),  # Suspend
        (
            xbmc.getLocalizedString(20150),
            "AlarmClock(shutdowntimer,Shutdown())",
            "DefaultShortcut.png",
        ),  # Custom shutdown timer
        (
            xbmc.getLocalizedString(20151),
            "CancelAlarm(shutdowntimer)",
            "DefaultShortcut.png",
        ),  # Cancel shutdown timer
        (
            xbmc.getLocalizedString(360),
            "ActivateScreensaver",
            "DefaultShortcut.png",
        ),  # Screensaver
        (xbmc.getLocalizedString(13014), "Minimize", "DefaultShortcut.png"),  # Minimise
        (
            xbmc.getLocalizedString(20045),
            "MasterMode",
            "DefaultShortcut.png",
        ),  # Master mode
        (
            xbmc.getLocalizedString(653) + " (" + xbmc.getLocalizedString(3) + ")",
            "UpdateLibrary(video)",
            "DefaultMovies.png",
        ),  # Update library (Videos)
        (
            xbmc.getLocalizedString(653) + " (" + xbmc.getLocalizedString(2) + ")",
            "UpdateLibrary(music)",
            "DefaultMusicAlbums.png",
        ),  # Update library (Music)
        (
            xbmc.getLocalizedString(334) + " (" + xbmc.getLocalizedString(3) + ")",
            "CleanLibrary(video)",
            "DefaultMovies.png",
        ),  # Clean library... (Videos)
        (
            xbmc.getLocalizedString(334) + " (" + xbmc.getLocalizedString(2) + ")",
            "CleanLibrary(music)",
            "DefaultMusicAlbums.png",
        ),  # Clean library... (Music)
    ]


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Returned by _browse_level when the user presses "..".
# Distinct from None (hard cancel / dialog dismissed).
_BACK_SENTINEL = object()

# videodb:// and musicdb:// are direct content endpoints — never fetched.
_ENDPOINT_PREFIXES = ("videodb://", "musicdb://")

# Files Kodi lists as folders but plays as playlists or feeds: PlayListFactory's
# IsPlaylist extensions, smart playlists and RSS. Archives stay browsable.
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

# A real path (vs an action string): a URL scheme, a local path or a Windows drive.
_PATH_RE = re.compile(r"[a-z][a-z0-9+.-]*://|/|[a-z]:[\\/]", re.IGNORECASE)

# A standalone game in addons://sources/game, a file: Kodi plays it, nothing lists it.
_GAME_SCHEME = "game://"

# A script add-on in an add-on source, a file too: Kodi runs it (CExecString::Parse).
_SCRIPT_SCHEME = "script://"

# Kodi's favourites files, read in this order (CFavouritesService::ReInit)
_FAVOURITES_XML = (
    "special://xbmc/system/favourites.xml",
    "special://profile/favourites.xml",
)
# Favourites.GetFavourites' type for a builtin and the parameter it gives as the
# path or windowparameter (FavouritesOperations.cpp); any other builtin is unknown
_FAVOURITE_TYPE = {
    "activatewindow": ("window", 1),
    "playmedia": ("media", 0),
    "runscript": ("script", 0),
    "startandroidactivity": ("androidapp", 0),
}

# An & that starts no XML entity, which CXBMCTinyXML2::ParseHelper escapes
_BARE_AMP = re.compile(r"&(?!(?:amp|lt|gt|quot|apos|#x[a-fA-F0-9]{1,4}|#[0-9]{1,5});)")
# A comment, a CDATA section or (group 1) a start tag; a quoted attribute value in
# a start tag; and the whitespace an XML parser makes a space there, which tinyxml2
# keeps, a line break (CR LF, LF CR, CR or LF) as one LF (StrPair::GetStr)
_MARKUP = re.compile(
    r"""<!--.*?-->|<!\[CDATA\[.*?\]\]>"""
    r"""|(<[^\s<>/!?][^<>"']*(?:(?:"[^"]*"|'[^']*')[^<>"']*)*>)""",
    re.DOTALL,
)
_ATTR_VALUE = re.compile(r""""[^"]*"|'[^']*'""")
_ATTR_BREAK = re.compile(r"\r\n?|\n\r?|\t")

# Paths where "Use this path" is suppressed in widget mode.
_NO_USE_PATH = {
    "library://video/",
    "library://music/",
}

# Items suppressed from library listings — handled by dedicated top-level entries.
_SUPPRESS_ITEMS = {
    "library://video/playlists.xml/",
    "library://music/playlists.xml/",
    "library://video/addons.xml/",
    "library://music/addons.xml/",
    "library://video/files.xml/",
    "library://music/files.xml/",
}

# Menu mode offers these nodes as targets, opened at the folder they point to.
# Kodi's window adds its New playlist items there; JSON-RPC listings don't have them.
_PLAYLIST_NODES = {
    "library://video/playlists.xml/": "special://videoplaylists/",
    "library://music/playlists.xml/": "special://musicplaylists/",
}

# Those folders as targets take the icons their nodes name, not their media type's.
_PLAYLIST_ICON = {
    "special://videoplaylists/": "DefaultVideoPlaylists.png",
    "special://musicplaylists/": "DefaultMusicPlaylists.png",
}

# library:// node paths (by suffix) whose contents are always flat media items.
_FLAT_XML_SUFFIXES = {
    "titles.xml/",
    "recentlyaddedmovies.xml/",
    "recentlyaddedepisodes.xml/",
    "recentlyaddedmusicvideos.xml/",
    "inprogressmovies.xml/",
    "inprogressepisodes.xml/",
}

# Ordered prefix → content type mapping for _derive_type().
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

# Content type → the Kodi window that lists it; any other type is Videos'
_TYPE_WINDOW = dict.fromkeys(("music", "albums", "artists", "songs"), "Music") | {
    "programs": "Programs",
    "pictures": "Pictures",
    "games": "Games",
}

# Items _item_type reads, so a few untyped rows at the top don't hide the type.
_TYPE_PROBE_LIMIT = 10

# Content type → Kodi default icon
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

# Add-on source type → Kodi default icon, for a plugin picked under that source
_ADDON_ICON = {
    "video": "DefaultAddonVideo.png",
    "music": "DefaultAddonMusic.png",
    "programs": "DefaultAddonProgram.png",
    "pictures": "DefaultAddonPicture.png",
    "games": "DefaultAddonGame.png",
}

# item type → library path template for constructing db paths from individual items.
_LIBRARY_PATH_MAP = {
    "movie": "videodb://movies/titles/{id}/",
    "tvshow": "videodb://tvshows/titles/{id}/",
    "musicvideo": "videodb://musicvideos/titles/{id}/",
    "artist": "musicdb://artists/{id}/",
    "album": "musicdb://albums/{id}/",
    "song": "musicdb://songs/{id}/",
}

# A filter node's <content> → the database folder its grouped list sits in
# (CSmartPlaylistDirectory::GetDirectory) and the groups that folder lists (its
# overview node's children)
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

# A node's visible condition that only hides a list that would be empty: the
# Library.HasContent of its own content. Not MovieSets: false while every set holds
# one movie (HasSets), which a list of sets still shows with single-movie sets on
_LIBRARY_GATE = re.compile(r"Library\.HasContent\((\w+)\)", re.IGNORECASE)
_CONTENT_GATE = dict.fromkeys(("artists", "albums", "songs"), "music") | {
    "movies": "movies",
    "tvshows": "tvshows",
    "musicvideos": "musicvideos",
}

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _is_endpoint(path: str) -> bool:
    """
    Return True if path is a content endpoint, returned directly without fetching or
    drilling into: videodb:// / musicdb:// database paths and *.xsp / *.m3u playlists.
    """
    return (
        any(path.startswith(p) for p in _ENDPOINT_PREFIXES)
        or path.endswith(".xsp")
        or path.endswith(".m3u")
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
    if not (path.startswith("library://") and path.rstrip("/").endswith(".xml")):
        return path
    host, _, node = path.removeprefix("library://").rstrip("/").partition("/")
    with xbmcvfs.File(_library_folder(host) + node) as file:
        data = bytes(file.readBytes())
    try:
        root = ETree.fromstring(data)
    except ETree.ParseError:  # a missing node reads empty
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
    return not _PATH_RE.match(path) or path.startswith((_GAME_SCHEME, _SCRIPT_SCHEME))


def _paramify(value: str) -> str:
    """
    Quote a builtin parameter whole, as Kodi's StringUtils::Paramify does: SplitParams
    reads \\" as a quote, so each backslash and quote is escaped and D:\\Films\\ closes.
    """
    return '"%s"' % value.replace("\\", "\\\\").replace('"', '\\"')


def _fetch_raw(path: str, limit: int | None = None) -> list[dict] | None:
    """
    Fetch a directory listing (its first limit items) without a progress dialog.
    None when Kodi answers with an error (unreachable, not shared), [] when empty.
    """
    params = {"directory": path}
    if not path.startswith("special://"):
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
    Recursively collect .xsp and .m3u items from *path*.
    """
    items = []
    for item in _fetch_raw(path) or []:
        f = item["file"]
        if f.endswith((".xsp", ".m3u")):
            items.append(item)
        elif item["filetype"] == "directory" and not f.endswith((".xml/", ".xml")):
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
            kind = root.get("type", "songs")  # CSmartPlaylist::Reset's default
            return _OLD_XSP_TYPES.get(kind, kind)
    except Exception:
        log.exception(
            f"browse → could not read smart playlist type of {path}", log.DEBUG
        )
    return "unknown"


def _derive_type(path: str) -> str:
    """Derive the content type string for a path."""
    if path.endswith(".xsp"):
        return _read_xsp_type(path)
    for prefix, content_type in _PATH_TYPE_PREFIXES:
        if path.startswith(prefix):
            return content_type
    return "unknown"


def _item_type(path: str, depth: int = 0) -> str:
    """
    Plural type of the items path lists (``albums``), else ``unknown``.
    depth reads it that many folders down, each time in the first folder.

    :param path: Content path.
    :param depth: Folder levels to descend before reading the type.
    :return: Plural item type.
    """
    items = _fetch_raw(path, limit=_TYPE_PROBE_LIMIT) or []
    if depth:
        folder = next((i["file"] for i in items if i["filetype"] == "directory"), None)
        return _item_type(folder, depth - 1) if folder else "unknown"
    return next(
        (f"{t}s" for i in items if (t := i.get("type", "unknown")) != "unknown"),
        "unknown",
    )


def _build_result(
    path: str, label: str, mode: str, origin: tuple[str, dict] | None = None
) -> dict[str, str]:
    """
    Build the final return dict for a selected path.
    Widget mode returns ``{path, label, icon, target}``; menu mode adds
    ``{type, window, action, update}``, and a command has no target.

    :param path: Selected path or action string.
    :param label: Display label for the result.
    :param mode: "widget" or "menu".
    :param origin: (type, icon map) of what it was picked under or opened in, if any.
    :return: Result dict.
    """

    # Action strings (commands, builtins) bypass path-based derivation; a standalone
    # game (game://<add-on id>) plays and a script (script://<add-on id>) runs
    if mode == "menu" and _is_action_string(path):
        if path.startswith(_GAME_SCHEME):
            icon, action = _TYPE_ICON["games"], 'PlayMedia("%s")' % path
        elif path.startswith(_SCRIPT_SCHEME):
            script = path.removeprefix(_SCRIPT_SCHEME)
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
        }

    content_type, icons = _derive_type(path), _TYPE_ICON
    # A path with no type of its own (a plugin, a folder) takes its origin's: an add-on
    # source's (the window Kodi lists it in, its add-on icon) or a media source's
    if content_type == "unknown" and origin:
        content_type, icons = origin
    icon = _PLAYLIST_ICON.get(path) or icons.get(content_type, "DefaultFolder.png")
    window = _TYPE_WINDOW.get(content_type, "Videos")
    result = {
        "path": path,
        "label": label,
        "icon": icon,
        "target": window.lower(),
    }

    if mode == "menu":
        quoted = _paramify(path)
        result.update(
            {
                "type": content_type,
                "window": window,
                "action": "ActivateWindow(%s,%s,return)" % (window, quoted),
                "update": "Container.Update(%s)" % quoted,
            }
        )

    return result


# ---------------------------------------------------------------------------
# Static list browsers (menu mode only)
# ---------------------------------------------------------------------------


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
        return None  # cancel or ".." — back to top level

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
        # Through Kodi's VFS, as CFile reads it (path substitution too); a missing
        # file reads empty
        with xbmcvfs.File(path) as file:
            data = bytes(file.readBytes())
        if not data:
            continue
        # Kodi takes the bytes as UTF-8 unchecked and escapes a bare & first
        text = _BARE_AMP.sub("&amp;", data.decode("utf-8", errors="replace"))
        # tinyxml2 keeps a tab or line break in a name or thumb, which ElementTree
        # would read as a space: as a character reference it stays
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
    kind, index = _FAVOURITE_TYPE.get(function, ("unknown", None))  # unknown: no path
    in_range = index is not None and index < len(params)
    return label, thumb, kind, deparamify(params[index]) if in_range else ""


def _as_read(text: str) -> str:
    """
    A JSON-RPC string as _read_favourites reads the file: Kodi passes a byte that
    isn't UTF-8 through, and Python receives it surrogate-escaped (python.string.outtm).

    :param text: A string from Kodi's JSON-RPC.
    :return: The string with each such byte replaced, as the file decode does.
    """
    return text.encode("utf-8", "surrogateescape").decode("utf-8", "replace")


def _listed_favourites() -> list[tuple[str, str, str]]:
    """
    The file's favourites that Favourites.GetFavourites lists too: Kodi leaves
    out one whose media source is locked while the master lock is on, and one
    whose builtin has no parameters (CFavouritesURL::Parse).

    :return: (action, label, thumb) tuples, in Kodi's order.
    """
    # Never listed, so never counted against a parsed one alike
    favourites = [fav for fav in _read_favourites() if split_exec(fav[0])[1]]
    response = json_call(
        "Favourites.GetFavourites",
        properties=["path", "thumbnail", "windowparameter"],
        parent="browse_favourites",
    )
    if "result" not in response:  # nothing to check against: none, so none locked
        log.warning(f"browse → Favourites.GetFavourites failed: {response}")
    listed = Counter(
        (
            _as_read(row["title"]),
            _as_read(row.get("thumbnail", "")),
            row["type"],
            _as_read(row.get("path") or row.get("windowparameter", "")),
        )
        for row in response.get("result", {}).get("favourites") or []
    )
    keys = [_favourite_key(*favourite) for favourite in favourites]
    # More in the file than Kodi lists under one key (two path-less favourites alike,
    # one locked): which one Kodi hid can't be told, so all of them stay hidden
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
        return None  # cancel or ".." — back to top level

    action, label, thumb = favourites[idx - 1]
    return action, label, thumb or "DefaultFavourites.png"


# ---------------------------------------------------------------------------
# Browser
# ---------------------------------------------------------------------------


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
                and item["file"].startswith((_GAME_SCHEME, _SCRIPT_SCHEME))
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
            # For menu mode, prefer library paths over raw file paths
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
        return result  # (path, label) or None — propagate as-is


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
    """Return True if a playlist suits media: an .m3u, or an .xsp of its types."""
    return not path.endswith(".xsp") or _read_xsp_type(path) in _PLAYLIST_TYPES[media]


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
            return None  # cancel or ".." — back to top-level picker

        skin = idx == 2
        paths = sources["skin"] if skin else sources["my"]

        progress = DialogProgress()
        progress.create(heading, s["finding_playlists"])
        playlist_items = [
            item
            for path in paths
            # Kodi logs an error for a folder it can't list; a skin lacks one or both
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
        return result  # (path, label) or None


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
            return None, None  # cancel or ".." — back to top-level picker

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
            return None  # cancel or ".." — back to top-level picker

        source = sources[idx - 1]
        result = _browse_level(source["file"], source["label"], folders=True)

        if result is _BACK_SENTINEL:
            continue
        return result  # (path, label) or None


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
    if mode == "widget" or _is_action_string(path) or _derive_type(path) != "unknown":
        return (path, ""), None
    media = _choose_media(path, more=False)
    return ((path, ""), (media, _TYPE_ICON)) if media else (None, None)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def browse_content(cfg) -> dict[str, str] | str | None:
    """
    Entry point for content path browsing. Called from onclick_actions.
    Widget mode returns ``{path, label, icon, target}``; menu mode adds
    ``{type, window, action, update}``; ``item_type`` when ``sibling_fields`` maps it.

    :param cfg: Onclick config (heading, mode, clearable, pictures, depth, db_paths).
    :return: Result dict, ``""`` for None (``clearable``), or None if cancelled.
    """
    s = _get_strings()
    heading = cfg.get("heading", s["select_content"])
    mode = cfg.get("mode", "widget")
    menu = mode == "menu"
    hidden_playlists = cfg.get("hide_playlists", [])
    clear = [(s["none"], None)] if cfg.get("clearable") else []
    # Pictures is a widget's opt-in; Media sources (every media) is the menu's
    hidden = {
        s["pictures"]: menu or not cfg.get("pictures", False),
        s["media_sources"]: not menu,
    }
    top = [src for src in _get_top_level() if not hidden.get(src[0])]
    sources = clear + top + (_get_menu_extra() if menu else [])
    labels = [
        label + ("" if label in (s["none"], s["custom_path"]) else "  >")
        for label, _ in sources
    ]

    while True:
        # None sits at the top; the cursor starts below it
        idx = Dialog().select(heading, labels, preselect=len(clear))

        if idx == -1:
            return None
        if clear and idx == 0:
            return ""

        label, path = sources[idx]
        origin = None

        if label == s["video_playlists"]:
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
            result = _browse_static_list(_get_common_shortcuts(), heading)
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
            # Preserve the specific icon from the static list
            built["icon"] = icon
            return built

        path, label = result
        if cfg.get("db_paths"):
            path = _db_path(path)
        built = _build_result(path, label, mode, origin)
        if "item_type" in cfg.get("sibling_fields", {}):
            built["item_type"] = _item_type(path, cfg.get("depth", 0))
        return built
