"""
Offline checks for the content browser's folders (resources/lib/windows/browse.py):
Video and Music playlists (a skin folder the skin lacks never listed, skin playlists
by their media's types, hide_playlists' paths left out);
menu mode's Media sources (Videos, Music, Pictures, each source's folders opening in
that media's window, ".." back to the media), a widget's Pictures opt-in (now its
own window's target), and Custom path: an action or a typed path with a type of its own kept, a menu's
typeless folder (local, Windows or a URL) asking which window opens it, and every menu
pick carrying an empty visible (a widget's none); and Favourites,
read from favourites.xml as Kodi loads it, each saved with the whole action Kodi runs;
and db_paths: a library node that only groups saved as the database list it reads;
and item_type: mixed when the rows hold more than one type;
and TV and Radio (pvr): PVR windows gated on a PVR client, rows with target and sort;
and a protocol or playlist extension tested in any case, the path kept as it is;
and shortcuts: the skin's own Common rows first, labels resolved, saved as commands;
Common's Profiles logs off, shown only with a second profile;
and browse_folders: a picked folder added to a folders= value, multipath sources split;
and the icon picker: a folder's loose and packed pictures listed together.
Run from the helper root: python tests/browse_offline.py
"""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from build_offline import HELPER, install_stubs

STAGE = Path(tempfile.mkdtemp())
install_stubs(HELPER, STAGE, STAGE, verbose=False)
vars(sys.modules["xbmc"]).update(getLocalizedString=str)  # a string is its id
ACTIONS = "MOVE_DOWN MOVE_LEFT MOVE_RIGHT MOVE_UP NAV_BACK PREVIOUS_MENU SELECT_ITEM"
vars(sys.modules["xbmcgui"]).update(  # what windows/controls.py imports
    {f"ACTION_{name}": 0 for name in ACTIONS.split()}
)
sys.path.insert(0, str(HELPER))

from resources.lib.library import favourites  # noqa: E402
from resources.lib.windows import browse, onclick_actions  # noqa: E402
from resources.lib.windows.controls import ButtonHandler  # noqa: E402

SOURCES = {
    "video": [{"label": "Films", "file": "smb://nas/films/"}],
    "music": [{"label": "Music", "file": "nfs://nas/music/"}],
    "pictures": [{"label": "Paintings", "file": "/storage/Pictures/"}],
}
FOLDERS = {  # what Files.GetDirectory lists in each source: one subfolder
    source["file"]: [
        {
            "label": "Sub",
            "file": source["file"] + "Sub/",
            "filetype": "directory",
        }
    ]
    for rows in SOURCES.values()
    for source in rows
}


# favourites.xml as Kodi writes it (Persist copies the system file's favourites in):
# each action as the UI or a hand edit made it, XML-escaped
SYSTEM_XML = """<favourites>
    <favourite name="Weather" thumb="special://skin/weather.png">ActivateWindow(Weather)</favourite>
</favourites>"""
PROFILE_XML = r"""<?xml version="1.0" encoding="UTF-8"?>
<favourites>
    <favourite name="Weather" thumb="special://skin/weather.png">ActivateWindow(Weather)</favourite>
    <favourite name="Film">PlayMedia(&quot;D:\\Films\\Heat, \&quot;1995\&quot;.mkv&quot;)</favourite>
    <favourite name="Folder">ActivateWindow(10025,&quot;smb://nas/Films, old/&quot;,return)</favourite>
    <favourite name="Skin window">ActivateWindow(1105)</favourite>
    <favourite name="YouTube">RunAddon(&quot;plugin.video.youtube&quot;)</favourite>
    <favourite name="Sun">ShowPicture(&quot;/storage/Pictures/Art &amp; Co/sun.jpg&quot;)</favourite>
    <favourite name="Plugin">RunPlugin(&quot;plugin://plugin.video.foo/?mode=list&amp;id=1&quot;)</favourite>
    <favourite name="Script">RunScript(script.foo,mode=menu,&quot;a, b&quot;)</favourite>
    <favourite name="Netflix">StartAndroidActivity(&quot;com.netflix.ninja&quot;,android.intent.action.VIEW,,&quot;https://www.netflix.com/title/1&quot;)</favourite>
    <favourite thumb="music.png">ActivateWindow(Music)</favourite>
</favourites>"""
SYSTEM, PROFILE = browse._FAVOURITES_XML
FILES = {SYSTEM: SYSTEM_XML.encode(), PROFILE: PROFILE_XML.encode()}  # Kodi's VFS


class File:
    """xbmcvfs.File over FILES: readBytes gives a bytearray, empty for a missing file."""

    def __init__(self, path):
        self.data = FILES.get(path, b"")

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def readBytes(self):
        return bytearray(self.data)


sys.modules["xbmcvfs"].File = File


# What Favourites.GetFavourites gives for those files (FavouritesOperations.cpp:
# a target unquoted, none for unknown, a window by name; the nameless one never loads)
RPC = {
    "favourites": [
        {
            "title": "Weather",
            "thumbnail": "special://skin/weather.png",
            "type": "window",
            "windowparameter": "",
        },
        {
            "title": "Film",
            "thumbnail": "",
            "type": "media",
            "path": 'D:\\Films\\Heat, "1995".mkv',
        },
        {
            "title": "Folder",
            "thumbnail": "",
            "type": "window",
            "windowparameter": "smb://nas/Films, old/",
        },
        {
            "title": "Skin window",
            "thumbnail": "",
            "type": "window",
            "window": "",
            "windowparameter": "",
        },
        {"title": "YouTube", "thumbnail": "", "type": "unknown"},
        {"title": "Sun", "thumbnail": "", "type": "unknown"},
        {"title": "Plugin", "thumbnail": "", "type": "unknown"},
        {"title": "Script", "thumbnail": "", "type": "script", "path": "script.foo"},
        {
            "title": "Netflix",
            "thumbnail": "",
            "type": "androidapp",
            "path": "com.netflix.ninja",
        },
    ]
}


def fake_json(method, params=None, **kwargs):
    """Files.GetSources answers from SOURCES, Favourites.GetFavourites RPC."""
    if method == "Favourites.GetFavourites":
        if "error" in RPC:
            return {"error": RPC["error"], "id": 1, "jsonrpc": "2.0"}
        return {"result": RPC}
    return {"result": {"sources": SOURCES.get(params["media"], [])}}


class Browser(unittest.TestCase):
    def run_browser(self, cfg, picks, typed=None):
        """
        Run browse_content with the select dialog answering picks in turn.
        :return: (result, the select dialog's calls as (heading, rows)).
        """
        with (
            patch.object(browse, "_L", str),
            patch.object(browse, "json_call", side_effect=fake_json),
            patch.object(
                browse, "_get_directory", lambda path, _: FOLDERS.get(path, [])
            ),
            patch.object(browse, "Dialog") as dialog,
            patch.object(browse.xbmc, "Keyboard", create=True) as keyboard,
        ):
            dialog.return_value.select.side_effect = picks
            keyboard.return_value.isConfirmed.return_value = typed is not None
            keyboard.return_value.getText.return_value = typed or ""
            result = browse.browse_content(cfg)
        calls = dialog.return_value.select.call_args_list
        return result, [(call.args[0], call.args[1]) for call in calls]


class MediaSources(Browser):
    MENU = {"mode": "menu", "heading": "Choose"}
    MEDIA = 4  # Media sources in menu mode's top list, Pictures in a widget's

    def top_rows(self, cfg):
        """The top-level rows for a config."""
        return self.run_browser(cfg, [-1])[1][0][1]

    def test_menu_lists_media_sources_after_the_libraries_and_playlists(self):
        rows = self.top_rows(self.MENU)
        self.assertEqual(
            rows[:5], ["14236  >", "20012  >", "14237  >", "20011  >", "20094  >"]
        )
        self.assertNotIn("1  >", rows)

    def test_widget_keeps_pictures_as_its_opt_in(self):
        self.assertNotIn("20094  >", self.top_rows({"pictures": True}))
        self.assertEqual(self.top_rows({"pictures": True})[self.MEDIA], "1  >")
        self.assertNotIn("1  >", self.top_rows({}))

    def test_each_media_opens_its_folder_in_its_window(self):
        expected = {
            1: ("video", "Videos", "DefaultVideo.png", "smb://nas/films/Sub/"),
            2: ("music", "Music", "DefaultMusicAlbums.png", "nfs://nas/music/Sub/"),
            3: ("pictures", "Pictures", "DefaultPicture.png", "/storage/Pictures/Sub/"),
        }
        for media, (kind, window, icon, path) in expected.items():
            # Media sources, the media, its source, its (empty) subfolder
            result, _ = self.run_browser(self.MENU, [self.MEDIA, media, 1, 2])
            self.assertEqual(
                (result["type"], result["window"], result["icon"], result["action"]),
                (kind, window, icon, f'ActivateWindow({window},"{path}",return)'),
            )
            self.assertEqual(result["label"], "Sub")

    def test_back_from_a_source_returns_to_the_media(self):
        # Media sources, Pictures, ".." in its sources, then cancel the media, then
        # cancel the browser
        _, calls = self.run_browser(self.MENU, [self.MEDIA, 3, 0, -1, -1])
        headings_rows = [rows for _, rows in calls]
        self.assertEqual(headings_rows[1], ["..", "3  >", "2  >", "1  >"])
        self.assertEqual(headings_rows[3], headings_rows[1])  # back at the media

    def test_widget_pictures_picks_a_folder_for_the_pictures_window(self):
        result, _ = self.run_browser({"pictures": True}, [self.MEDIA, 1, 1])
        self.assertEqual(
            (result["path"], result["target"]), ("/storage/Pictures/", "pictures")
        )


class Folders(unittest.TestCase):
    """browse_folders: the value it writes, for the folders= param."""

    def run_folders(self, current, picks, source="nfs://nas/media/", typed=""):
        """Run it over one source holding "kids movies/", the dialogs answering picks."""
        rows = [{"label": "Kids", "file": f"{source}kids movies/"}]
        rows[0]["filetype"] = "directory"
        sources = {"result": {"sources": [{"label": "Media", "file": source}]}}
        with (
            patch.object(browse, "_L", str),
            patch.object(browse, "json_call", return_value=sources),
            patch.object(
                browse, "_get_directory", lambda path, _: rows if path == source else []
            ),
            patch.object(browse, "Dialog") as dialog,
            patch.object(onclick_actions, "Dialog", dialog),
        ):
            dialog.return_value.select.side_effect = picks
            dialog.return_value.input.return_value = typed
            result = onclick_actions.browse_folders(
                {"current": current, "heading": "Folders"}
            )
        self.assertEqual(dialog.return_value.select.call_count, len(picks))
        return result

    def test_browse_adds_the_folder_from_the_servers_name(self):
        # Browse, the source, its subfolder
        self.assertEqual(self.run_folders("", [1, 1, 2]), "nas/media/kids movies/")
        self.assertEqual(self.run_folders(None, [1, 1, 1]), "nas/media/")
        self.assertEqual(
            self.run_folders("/kids tv/; ", [1, 1, 2]),
            "/kids tv/;nas/media/kids movies/",
        )

    def test_a_folder_already_there_is_not_added_twice(self):
        value = "nas/media/kids movies/"
        self.assertEqual(self.run_folders(value, [1, 1, 2]), value)

    def test_none_cancel_and_back(self):
        self.assertEqual(self.run_folders("/kids/", [0]), "")
        self.assertIsNone(self.run_folders("/kids/", [-1]))
        # Browse, ".." in the sources, back at the three rows, cancel
        self.assertIsNone(self.run_folders("/kids/", [1, 0, -1]))

    def test_edit_writes_the_typed_value_and_nothing_when_cancelled(self):
        self.assertEqual(self.run_folders("/kids/", [2], typed="/tv/"), "/tv/")
        self.assertIsNone(self.run_folders("/kids/", [2]))

    def test_a_multipath_source_gives_each_of_its_folders(self):
        source = (
            "multipath://nfs%3a%2f%2fnas%2ffilms%2f/smb%3a%2f%2fu%3ap%40pc%2fkids%2f/"
        )
        self.assertEqual(self.run_folders("", [1, 1, 1], source), "nas/films/;pc/kids/")

    def test_path_parts(self):
        for path, part in {
            "/storage/kids/": "/storage/kids/",
            "smb://nas/": "nas/",
            "D:\\Kids\\": "D:_Kids_",
            "davs://nas/kids%20tv/": "nas/kids_20tv/",
            "nfs://nas/a;b & c, d|e=f/": "nas/a_b & c, d_e_f/",
        }.items():
            self.assertEqual(browse._path_part(path), part)


class Pictures(unittest.TestCase):
    """_pictures: what the icon picker lists for a skin media folder."""

    def test_a_loose_picture_leaves_the_packed_ones_listed(self):
        loose, packed = ["Both.png", "Waveform.apng"], ["both.png", "signout.png"]
        listed = {f"{onclick_actions.SKIN_MEDIA}icons/": loose}
        with (
            patch.object(onclick_actions, "xbmc") as xbmc,
            patch.object(onclick_actions, "xbmcvfs") as vfs,
        ):
            xbmc.getSupportedMedia.return_value = ".png|.apng"
            vfs.translatePath.return_value = "/skin/media/Textures.xbt"
            vfs.listdir.side_effect = lambda path: ([], listed.get(path, packed))
            self.assertEqual(
                onclick_actions._pictures(f"{onclick_actions.SKIN_MEDIA}icons/"),
                ["icons/Both.png", "icons/signout.png", "icons/Waveform.apng"],
            )


class CustomPath(Browser):
    MENU = {"mode": "menu"}
    CUSTOM = 6  # Custom path in menu mode's top list

    def test_custom_path_sits_where_expected(self):
        self.assertEqual(
            self.run_browser(self.MENU, [-1])[1][0][1][self.CUSTOM], "32804"
        )

    def test_an_action_stays_a_command(self):
        typed = 'ActivateWindow(Pictures,"smb://nas/art/",return)'
        result, calls = self.run_browser(self.MENU, [self.CUSTOM], typed)
        self.assertEqual((result["type"], result["action"]), ("command", typed))
        self.assertEqual(len(calls), 1)  # no window asked

    def test_a_menu_pick_carries_an_empty_visible(self):
        for typed in ("ActivateWindow(Weather)", "videodb://movies/titles/"):
            result, _ = self.run_browser(self.MENU, [self.CUSTOM], typed)
            self.assertEqual(result["visible"], "")
        result, _ = self.run_browser({}, [5], "videodb://movies/titles/")
        self.assertNotIn("visible", result)

    def test_a_typed_library_path_keeps_its_own_window(self):
        result, calls = self.run_browser(
            self.MENU, [self.CUSTOM], "videodb://movies/genres/"
        )
        self.assertEqual((result["type"], result["window"]), ("movies", "Videos"))
        self.assertEqual(len(calls), 1)

    def test_a_typeless_folder_asks_which_window(self):
        for typed in ("smb://nas/art/", "/storage/Pictures/art/"):
            result, calls = self.run_browser(self.MENU, [self.CUSTOM, 3], typed)
            self.assertEqual(calls[1], (typed, ["..", "3", "2", "1"]))
            self.assertEqual(
                (result["type"], result["window"], result["action"]),
                ("pictures", "Pictures", f'ActivateWindow(Pictures,"{typed}",return)'),
            )

    def test_a_windows_folder_escapes_its_backslashes(self):
        # Kodi's SplitParams reads \" as a quote: the closing one must stay a quote
        result, _ = self.run_browser(self.MENU, [self.CUSTOM, 3], 'D:\\Art "Old"\\')
        self.assertEqual(result["path"], 'D:\\Art "Old"\\')
        self.assertEqual(
            (result["action"], result["update"]),
            (
                'ActivateWindow(Pictures,"D:\\\\Art \\"Old\\"\\\\",return)',
                'Container.Update("D:\\\\Art \\"Old\\"\\\\")',
            ),
        )

    def test_cancelling_the_window_goes_back_to_the_top(self):
        result, calls = self.run_browser(self.MENU, [self.CUSTOM, 0, -1], "smb://x/")
        self.assertIsNone(result)
        self.assertEqual(len(calls), 3)

    def test_widget_takes_the_typed_path_as_it_is(self):
        result, calls = self.run_browser({}, [5], "smb://nas/art/")
        self.assertEqual(result["path"], "smb://nas/art/")
        self.assertEqual(len(calls), 1)


class LiveTV(Browser):
    """
    TV and Radio, behind the skin's pvr opt-in: a menu entry per PVR window that hides
    without a PVR client and in its own window; a widget row per list, sorted, with its
    PVR window as the target; a typed pvr:// path takes its window too.
    """

    MENU = {"mode": "menu", "pvr": True}
    WIDGET = {"pvr": True}
    TV, RADIO = 5, 6  # after Media sources in menu mode, after Music playlists else

    def test_tv_and_radio_show_only_when_the_skin_opts_in(self):
        rows = self.run_browser(self.MENU, [-1])[1][0][1]
        self.assertEqual(rows[self.TV : self.RADIO + 1], ["19020  >", "19021  >"])
        self.assertEqual(self.run_browser(self.WIDGET, [-1])[1][0][1][4], "19020  >")
        for cfg in ({"mode": "menu"}, {}):
            self.assertNotIn("19020  >", self.run_browser(cfg, [-1])[1][0][1])

    def test_each_kind_lists_its_five_windows_guide_first(self):
        for kind, top, first in (("TV", self.TV, 10700), ("Radio", self.RADIO, 10705)):
            _, calls = self.run_browser(self.MENU, [top, -1, -1])
            self.assertEqual(
                calls[1][1],
                ["..", *(str(first + offset) for offset in (2, 0, 1, 3, 4))],
            )

    def test_a_window_entry_hides_without_a_client_and_in_its_window(self):
        result, _ = self.run_browser(self.MENU, [self.RADIO, 3])
        self.assertEqual(
            (result["action"], result["icon"], result["label"], result["visible"]),
            (
                "ActivateWindow(RadioRecordings)",
                "DefaultPVRRecordings.png",
                "10706",
                "System.HasPVRAddon + !Window.IsActive(RadioRecordings)",
            ),
        )
        self.assertEqual((result["window"], result["update"]), ("", ""))

    def test_a_typed_pvr_window_is_gated_too(self):
        result, _ = self.run_browser(self.MENU, [8], "activatewindow(tvguide)")
        self.assertEqual(
            result["visible"], "System.HasPVRAddon + !Window.IsActive(tvguide)"
        )
        result, _ = self.run_browser(self.MENU, [8], "ActivateWindow(TVGuideX)")
        self.assertEqual(result["visible"], "")

    def test_each_row_carries_its_target_and_sort(self):
        expected = [
            ("pvr://tv/", "tvchannels", "userpreference", "ascending"),
            ("pvr://recordings/tv/active/?view=flat", "tvrecordings", "date", "descending"),
            ("pvr://channels/tv/*?view=lastplayed", "tvchannels", "lastplayed", "descending"),
            ("pvr://channels/tv/*", "tvchannels", "userpreference", "ascending"),
            ("pvr://timers/tv/timers/?view=hidedisabled", "tvtimers", "date", "ascending"),
            ("pvr://search/tv/savedsearches/", "tvsearch", "date", "descending"),
        ]  # fmt: skip
        for row, want in enumerate(expected, 1):
            result, _ = self.run_browser(self.WIDGET, [4, row])
            got = (result["path"], result["target"], result["sortby"])
            self.assertEqual(got + (result["sortorder"],), want)
            self.assertNotIn("visible", result)

    def test_radio_rows_swap_the_kind(self):
        result, calls = self.run_browser(self.WIDGET, [5, 2])
        self.assertEqual(
            calls[1][1][1:], ["19021", "10706", "32855", "10705", "10708", "32857"]
        )
        self.assertEqual(
            (result["path"], result["target"]),
            ("pvr://recordings/radio/active/?view=flat", "radiorecordings"),
        )

    def test_leaving_a_pvr_row_drops_its_sort(self):
        cfg = self.WIDGET | {"current": "pvr://recordings/tv/active/?view=flat"}
        result, _ = self.run_browser(cfg, [7], "smb://nas/films/")
        self.assertEqual((result["sortby"], result["sortorder"]), (None, None))
        result, _ = self.run_browser(cfg, [4, 3])
        self.assertEqual(result["sortby"], "lastplayed")
        typed, _ = self.run_browser(cfg, [7], "PVR://recordings/tv/active/")
        self.assertNotIn("sortby", typed)  # a typed PVR path keeps the row's sort
        cfg = self.WIDGET | {"current": "videodb://movies/titles/"}
        self.assertNotIn("sortby", self.run_browser(cfg, [7], "smb://nas/films/")[0])
        menu = self.MENU | {"current": "pvr://channels/tv/*"}
        self.assertNotIn("sortby", self.run_browser(menu, [8], "videodb://movies/")[0])

    def test_a_new_add_on_row_keeps_the_add_on_s_order(self):
        addon = "plugin://plugin.video.foo/?info=popular"
        # Adding a row passes the focused row's path, so an add-on's counts too.
        for stored in (None, "videodb://movies/titles/", "pvr://channels/tv/*", addon):
            result, _ = self.run_browser(self.WIDGET | {"current": stored}, [7], addon)
            self.assertEqual(
                (result["sortby"], result["sortorder"]), ("userpreference", "ascending")
            )
        cfg = self.WIDGET | {"current": addon}
        result, _ = self.run_browser(cfg, [7], "videodb://movies/titles/")
        self.assertEqual((result["sortby"], result["sortorder"]), (None, None))
        self.assertNotIn("sortby", self.run_browser(self.MENU, [8, 1], addon)[0])

    def test_back_from_the_rows_returns_to_the_top(self):
        result, calls = self.run_browser(self.WIDGET, [4, 0, -1])
        self.assertIsNone(result)
        self.assertEqual(len(calls), 3)

    def test_a_typed_pvr_path_takes_its_window(self):
        typed = {
            "pvr://timers/radio/rules/": "radiotimerrules",
            "PVR://Recordings/TV/active/": "tvrecordings",
            "pvr://search/tv/savedsearches/": "tvsearch",
            "pvr://channels/radio/": "radiochannels",
        }
        for path, target in typed.items():
            result, _ = self.run_browser({}, [5], path)
            self.assertEqual(result["target"], target)
            self.assertNotIn("sortby", result)
        result, calls = self.run_browser(self.MENU, [8], "pvr://recordings/tv/active/")
        self.assertEqual(len(calls), 1)  # no window asked
        self.assertEqual(
            (result["window"], result["icon"], result["visible"]),
            ("TVRecordings", "DefaultPVRRecordings.png", "System.HasPVRAddon"),
        )

    def test_the_editor_passes_the_option_on(self):
        handler = ButtonHandler.__new__(ButtonHandler)
        handler.mapping_key = "mainmenu"
        handler.runtime_manager = Mock(mappings={"mainmenu": {}})
        handler._allowed_items = list
        handler._active_link = dict
        handler._get_setting_value = str
        with patch.object(ButtonHandler, "source_index", 0):
            cfg = handler._build_cfg({"type": "browse_content", "pvr": True})
        self.assertIs(cfg["pvr"], True)


class Playlists(Browser):
    """
    Video and Music playlists: a playlist folder the skin lacks is never listed, a
    skin playlist is offered under its media's types, hide_playlists hides paths.
    """

    VIDEO, MUSIC, MY, SKIN = 1, 3, 1, 2  # top-list rows, then the My / Skin rows
    SKIN_OWN = "special://skin/playlists/"
    EXTRAS = "special://skin/extras/"
    FOLDER, TEMPLATES = EXTRAS + "playlists/", EXTRAS + "templates/"
    EMPTY = FOLDER + "empty.xsp"
    TREE = {  # Files.GetDirectory gives special:// paths; it lists an .xsp as a folder
        "special://videoplaylists/": [
            {"label": "Mine", "file": "special://videoplaylists/mine.xsp"}
        ],
        EXTRAS: [
            {"label": "playlists", "file": FOLDER},
            {"label": "templates", "file": TEMPLATES},
        ],
        FOLDER: [
            {"label": "Empty", "file": EMPTY},
            {"label": "New movies", "file": FOLDER + "new_movies.xsp"},
            {"label": "New songs", "file": FOLDER + "new_songs.xsp"},
            {"label": "Party", "file": FOLDER + "party.xsp"},
            {"label": "Radio", "file": FOLDER + "radio.m3u"},
            {"label": "Broken", "file": FOLDER + "broken.xsp"},
        ],
        TEMPLATES: [],
    }
    XSP_TYPES = {  # each .xsp's <smartplaylist type>; broken.xsp can't be read
        "special://videoplaylists/mine.xsp": "songs",
        EMPTY: "musicvideos",
        FOLDER + "new_movies.xsp": "movies",
        FOLDER + "new_songs.xsp": "songs",
        FOLDER + "party.xsp": "mixed",
    }

    def walk(self, picks, cfg=None, tree=None):
        """
        Run the widget browser over a tree (TREE by default): Kodi's VFS has only
        its folders, and Files.GetDirectory fails on any other path.
        :return: (result, the select dialog's calls, folders asked, folders listed).
        """
        tree = tree or self.TREE
        asked, fetched = [], []

        def exists(path):
            asked.append(path)
            return path in tree

        def fetch(path, limit=None):
            fetched.append(path)
            rows = tree.get(path)
            return rows and [dict(row, filetype="directory") for row in rows]

        with (
            patch.object(browse, "_fetch_raw", fetch),
            patch.object(browse, "DialogProgress"),
            patch.object(browse.xbmcvfs, "exists", exists, create=True),
            patch.object(
                browse,
                "_read_xsp_type",
                lambda path: self.XSP_TYPES.get(path, "unknown"),
            ),
        ):
            result, calls = self.run_browser(cfg or {}, picks)
        return result, calls, asked, fetched

    def rows(self, media, cfg=None, tree=None):
        """The rows Skin playlists lists for a media."""
        return self.walk([media, self.SKIN, -1, -1], cfg, tree)[1][2][1]

    def test_a_missing_skin_folder_is_never_listed(self):
        for media in (self.VIDEO, self.MUSIC):
            _, _, asked, fetched = self.walk([media, self.SKIN, -1, -1])
            self.assertEqual(asked, [self.SKIN_OWN, self.EXTRAS])
            self.assertEqual(fetched, [self.EXTRAS, self.FOLDER, self.TEMPLATES])

    def test_a_skins_own_playlists_folder_still_lists(self):
        tree = {self.SKIN_OWN: [{"label": "Top", "file": self.SKIN_OWN + "top.m3u"}]}
        self.assertEqual(self.rows(self.VIDEO, tree=tree), ["..", "Top"])

    def test_each_media_lists_the_skin_playlists_of_its_types(self):
        video, music = self.rows(self.VIDEO), self.rows(self.MUSIC)
        self.assertEqual(video, ["..", "Empty", "New movies", "Party", "Radio"])
        self.assertEqual(music, ["..", "New songs", "Party", "Radio"])

    def test_hide_playlists_hides_those_paths(self):
        cfg = {"hide_playlists": [self.EMPTY, self.FOLDER + "party.xsp"]}
        self.assertEqual(self.rows(self.MUSIC, cfg), ["..", "New songs", "Radio"])

    def test_my_playlists_keep_every_type(self):
        _, calls, _, _ = self.walk([self.VIDEO, self.MY, -1, -1])
        self.assertEqual(calls[2][1], ["..", "Mine"])

    def test_a_skin_playlist_is_picked_by_its_path(self):
        result, _, _, _ = self.walk([self.VIDEO, self.SKIN, 2])
        self.assertEqual(
            (result["path"], result["label"], result["target"]),
            (self.FOLDER + "new_movies.xsp", "New movies", "videos"),
        )


class XspTypes(unittest.TestCase):
    """An .xsp's type as Kodi loads it (CSmartPlaylist::readName, Reset)."""

    XSP = {  # file name: (its XML, the type Kodi loads, the media that lists it)
        "music.xsp": ('<smartplaylist type="music"/>', "songs", {"music"}),
        "video.xsp": ('<smartplaylist type="video"/>', "musicvideos", {"video"}),
        "untyped.xsp": (
            "<smartplaylist><name>A</name></smartplaylist>",
            "songs",
            {"music"},
        ),
        "capital.xsp": ('<SmartPlaylist type="movies"/>', "movies", {"video"}),
        "mixed.xsp": ('<smartplaylist type="mixed"/>', "mixed", {"video", "music"}),
        "blank.xsp": ('<smartplaylist type=""/>', "", set()),  # given, so not songs
        "other.xsp": ('<playlist type="movies"/>', "unknown", set()),
    }

    def test_each_file_reads_and_lists_as_kodi_loads_it(self):
        class Xsp:
            """xbmcvfs.File over XSP, read whole as text."""

            def __init__(self, path):
                self.data = self.xsp[path.rsplit("/", 1)[-1]][0]

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def read(self):
                return self.data

        Xsp.xsp = self.XSP
        with (
            patch.object(browse.xbmcvfs, "File", Xsp),
            patch.object(browse.xbmcvfs, "translatePath", str),
        ):
            for name, (_, kind, media) in self.XSP.items():
                path = "special://skin/extras/playlists/" + name
                self.assertEqual(browse._read_xsp_type(path), kind, name)
                listed = {m for m in ("video", "music") if browse._suits_media(path, m)}
                self.assertEqual(listed, media, name)


class PathCase(unittest.TestCase):
    """
    A protocol or extension tests in any case, as Kodi reads it (CURL::SetProtocol,
    URIUtils::HasExtension); the path itself is passed on unchanged.
    """

    FOLDER = "special://videoplaylists/"
    XSP, M3U = FOLDER + "Kids.XSP", FOLDER + "Radio.M3U"
    SAVED = FOLDER + "Queue.m3u8"  # as Kodi saves a queue

    def test_endpoints_in_any_case(self):
        for path in (
            "VideoDB://movies/titles/",
            "MUSICDB://albums/",
            self.XSP,
            self.M3U,
            self.SAVED,
        ):
            self.assertTrue(browse._is_endpoint(path), path)

    def test_a_protocol_types_in_any_case_but_a_node_name_does_not(self):
        # CDirectoryNodeOverview::GetChildType matches a node name by exact case
        for path, kind in (
            ("VideoDB://movies/titles/", "movies"),
            ("MUSICDB://albums/", "music"),
            ("Library://video/tvshows/", "tvshows"),
            ("videodb://Movies/titles/", "unknown"),
            ("/storage/Movies/", "unknown"),
        ):
            self.assertEqual(browse._derive_type(path), kind, path)

    def test_an_upper_case_xsp_is_read_by_its_own_path(self):
        read = []
        with patch.object(
            browse, "_read_xsp_type", lambda path: read.append(path) or "movies"
        ):
            self.assertEqual(browse._derive_type(self.XSP), "movies")
            self.assertTrue(browse._suits_media(self.XSP, "video"))
            self.assertFalse(browse._suits_media(self.XSP, "music"))
        self.assertEqual(read, [self.XSP] * 3)

    def test_upper_case_playlists_are_collected(self):
        rows = [
            {"file": self.XSP, "filetype": "directory"},
            {"file": self.M3U, "filetype": "file"},
            {"file": self.SAVED, "filetype": "file"},
        ]
        with patch.object(
            browse, "_fetch_raw", lambda path: rows if path == self.FOLDER else []
        ):
            self.assertEqual(browse._walk_playlists(self.FOLDER), rows)

    def test_a_node_folder_is_not_walked_in_any_case(self):
        rows = [{"file": self.FOLDER + "Kids.XML/", "filetype": "directory"}]
        walked = []

        def fetch(path):
            walked.append(path)
            return rows if path == self.FOLDER else []

        with patch.object(browse, "_fetch_raw", fetch):
            self.assertEqual(browse._walk_playlists(self.FOLDER), [])
        self.assertEqual(walked, [self.FOLDER])

    def test_a_game_or_script_is_a_command_in_any_case(self):
        for path in ("GAME://snes/mario.sfc", "Script://script.foo"):
            self.assertTrue(browse._is_action_string(path), path)
        self.assertEqual(
            browse._build_result("Script://script.foo", "Foo", "menu")["action"],
            'RunScript("script.foo")',
        )


class Favourites(Browser):
    MENU = {"mode": "menu"}
    FAVOURITES = 9  # Favourites in menu mode's top list

    def test_favourites_sit_where_expected(self):
        self.assertEqual(
            self.run_browser(self.MENU, [-1])[1][0][1][self.FAVOURITES], "1036  >"
        )

    def test_favourites_list_as_kodi_loads_them(self):
        # System file first, a repeated action once, a nameless favourite left out
        _, calls = self.run_browser(self.MENU, [self.FAVOURITES, -1, -1])
        self.assertEqual(
            calls[1][1],
            [".."]
            + ["Weather", "Film", "Folder", "Skin window", "YouTube", "Sun", "Plugin"]
            + ["Script", "Netflix"],
        )

    def test_each_favourite_is_saved_with_its_whole_action(self):
        # The action Kodi runs, as written: add-ons, pictures, plugins, a window by
        # its id, a script's arguments and an app's intent all kept
        expected = [
            ("ActivateWindow(Weather)", "special://skin/weather.png"),
            ('PlayMedia("D:\\\\Films\\\\Heat, \\"1995\\".mkv")', None),
            ('ActivateWindow(10025,"smb://nas/Films, old/",return)', None),
            ("ActivateWindow(1105)", None),
            ('RunAddon("plugin.video.youtube")', None),
            ('ShowPicture("/storage/Pictures/Art & Co/sun.jpg")', None),
            ('RunPlugin("plugin://plugin.video.foo/?mode=list&id=1")', None),
            ('RunScript(script.foo,mode=menu,"a, b")', None),
            (
                'StartAndroidActivity("com.netflix.ninja",android.intent.action.VIEW,,'
                '"https://www.netflix.com/title/1")',
                None,
            ),
        ]
        for pick, (action, thumb) in enumerate(expected, start=1):
            result, calls = self.run_browser(self.MENU, [self.FAVOURITES, pick])
            self.assertEqual(
                (result["type"], result["action"], result["window"]),
                ("command", action, ""),
            )
            self.assertEqual(result["label"], calls[1][1][pick])
            self.assertEqual(result["icon"], thumb or "DefaultFavourites.png")

    def test_a_hand_edited_file_reads_as_kodi_reads_it(self):
        # A bare & (a pasted plugin URL, &nbsp;) escaped, a byte that isn't UTF-8
        # replaced: Kodi lists these rather than dropping the file
        hand = (
            b'<favourites><favourite name="Caf\xe9 &nbsp;news">'
            b"RunPlugin(plugin://plugin.video.bar/?a=1&b=2&amp;c=3)</favourite>"
            b"</favourites>"
        )
        # JSON-RPC passes the byte through; Python gets it surrogate-escaped
        row = {"title": "Caf\udce9 &nbsp;news", "thumbnail": "", "type": "unknown"}
        with (
            patch.dict(FILES, {SYSTEM: hand}),
            patch.dict(RPC, {"favourites": [row, *RPC["favourites"]]}),
        ):
            result, calls = self.run_browser(self.MENU, [self.FAVOURITES, 1])
        self.assertEqual(calls[1][1][1], "Caf� &nbsp;news")
        self.assertEqual(
            result["action"], "RunPlugin(plugin://plugin.video.bar/?a=1&b=2&c=3)"
        )

    def test_a_favourite_kodi_hides_behind_the_master_lock_stays_hidden(self):
        # Two favourites named Film, one on a locked source: GetFavourites lists
        # only the other, matched on its path
        locked = PROFILE_XML.replace(
            "<favourites>",
            '<favourites>\n<favourite name="Film">PlayMedia("smb://nas/Locked/'
            'Heat.mkv")</favourite>',
        )
        with patch.dict(FILES, {PROFILE: locked.encode()}):
            result, calls = self.run_browser(self.MENU, [self.FAVOURITES, 2])
        self.assertEqual(calls[1][1][1:4], ["Weather", "Film", "Folder"])
        self.assertEqual(
            result["action"], 'PlayMedia("D:\\\\Films\\\\Heat, \\"1995\\".mkv")'
        )
        rows = [row for row in RPC["favourites"] if row["title"] != "Film"]
        with patch.dict(RPC, {"favourites": rows}):
            _, calls = self.run_browser(self.MENU, [self.FAVOURITES, -1, -1])
        self.assertNotIn("Film", calls[1][1])

    def test_alike_favourites_kodi_lists_fewer_of_all_stay_hidden(self):
        # A locked picture and an add-on, both "Art" with no thumb: JSON-RPC gives
        # neither a path, and lists one row, so which one Kodi hid can't be told
        hand = b"""<favourites>
            <favourite name="Art">ShowPicture("smb://nas/Locked/a.jpg")</favourite>
            <favourite name="Art">RunAddon("plugin.image.art")</favourite>
            <favourite name="Sun">ShowPicture("/storage/sun.jpg")</favourite>
        </favourites>"""
        rows = [
            {"title": title, "thumbnail": "", "type": "unknown"}
            for title in ("Art", "Sun")
        ]
        with (
            patch.dict(FILES, {SYSTEM: hand, PROFILE: b""}),
            patch.dict(RPC, {"favourites": rows}),
        ):
            _, calls = self.run_browser(self.MENU, [self.FAVOURITES, -1, -1])
            self.assertEqual(calls[1][1], ["..", "Sun"])
            # Both listed when Kodi lists both
            with patch.dict(RPC, {"favourites": [rows[0], *rows]}):
                _, calls = self.run_browser(self.MENU, [self.FAVOURITES, -1, -1])
            self.assertEqual(calls[1][1], ["..", "Art", "Art", "Sun"])

    def test_one_kodi_cant_parse_hides_no_other(self):
        # ReloadSkin() has no parameters: Kodi never lists it (CFavouritesURL::Parse),
        # so the RunAddon alike, which it lists, stays
        hand = b"""<favourites>
            <favourite name="Art">ReloadSkin()</favourite>
            <favourite name="Art">RunAddon("plugin.image.art")</favourite>
        </favourites>"""
        rows = [{"title": "Art", "thumbnail": "", "type": "unknown"}]
        with (
            patch.dict(FILES, {SYSTEM: hand, PROFILE: b""}),
            patch.dict(RPC, {"favourites": rows}),
        ):
            result, calls = self.run_browser(self.MENU, [self.FAVOURITES, 1])
        self.assertEqual(calls[1][1], ["..", "Art"])
        self.assertEqual(result["action"], 'RunAddon("plugin.image.art")')

    def test_a_tab_or_line_break_in_a_name_or_thumb_is_kept(self):
        # tinyxml2 keeps them (and reads CR LF, LF CR and CR as one LF), as
        # JSON-RPC then gives them
        hand = (
            b'<favourites><favourite name="Old\tfilms" thumb="a\r\nb\n\rc\rd.png">'
            b"ActivateWindow(Videos)</favourite></favourites>"
        )
        row = {"title": "Old\tfilms", "thumbnail": "a\nb\nc\nd.png", "type": "window"}
        with (
            patch.dict(FILES, {SYSTEM: hand, PROFILE: b""}),
            patch.dict(RPC, {"favourites": [row | {"windowparameter": ""}]}),
        ):
            result, calls = self.run_browser(self.MENU, [self.FAVOURITES, 1])
        self.assertEqual(calls[1][1], ["..", "Old\tfilms"])
        self.assertEqual(result["icon"], "a\nb\nc\nd.png")

    def test_comments_and_cdata_are_left_as_they_are(self):
        # Quotes and a tab inside a CDATA action or a comment aren't a tag's values
        hand = (
            b"<favourites><!-- <favourite name='Old\tone'> -->"
            b'<favourite name="Tag"><![CDATA[RunScript(script.x,"<a b=\'1\t2\'>")]]>'
            b"</favourite></favourites>"
        )
        row = {"title": "Tag", "thumbnail": "", "type": "script", "path": "script.x"}
        with (
            patch.dict(FILES, {SYSTEM: hand, PROFILE: b""}),
            patch.dict(RPC, {"favourites": [row]}),
        ):
            result, calls = self.run_browser(self.MENU, [self.FAVOURITES, 1])
        self.assertEqual(calls[1][1], ["..", "Tag"])
        self.assertEqual(result["action"], "RunScript(script.x,\"<a b='1\t2'>\")")

    def test_when_kodi_sends_no_list_the_files_are_offered(self):
        # Piers sends no reply when one name isn't UTF-8 (json_call's error): the
        # file's favourites are offered, a locked one too, with a warning
        error = {"code": -32603, "message": "No reply"}
        with (
            patch.dict(RPC, {"error": error}),
            patch.object(browse.log, "warning") as warning,
        ):
            _, calls = self.run_browser(self.MENU, [self.FAVOURITES, -1, -1])
        self.assertEqual(calls[1][1][1:4], ["Weather", "Film", "Folder"])
        warning.assert_called_once()

    def test_a_missing_or_broken_file_is_skipped(self):
        with patch.dict(FILES, {SYSTEM: b"<favourites><favourite name="}):
            del FILES[PROFILE]
            _, calls = self.run_browser(self.MENU, [self.FAVOURITES, -1])
            # No favourites: a notification, then the top list again
            self.assertEqual(len(calls), 2)
        with patch.dict(FILES, {SYSTEM: b"<favourites><favourite name="}):
            _, calls = self.run_browser(self.MENU, [self.FAVOURITES, -1, -1])
            self.assertEqual(calls[1][1][1:3], ["Weather", "Film"])

    def test_kodis_parameter_rules_keep_a_favourite_listed(self):
        # Each matches its GetFavourites row only when split as Kodi splits it
        hand = rb"""<favourites>
            <favourite name="Movies">ActivateWindow(Videos,D:\Movies\,return)</favourite>
            <favourite name="NAS">ActivateWindow(10025,\\NAS\Films\,return)</favourite>
            <favourite name="Query">PlayMedia(plugin://plugin.video.x/?q={&quot;k&quot;:&quot;v&quot;})</favourite>
            <favourite name="Spaced">ActivateWindow(Videos,&quot;  smb://nas/x/  &quot;,return)</favourite>
        </favourites>"""
        rows = [
            {"title": "Movies", "type": "window", "windowparameter": "D:\\Movies\\"},
            {"title": "NAS", "type": "window", "windowparameter": "\\NAS\\Films\\"},
            {
                "title": "Query",
                "type": "media",
                "path": 'plugin://plugin.video.x/?q={"k":"v"}',
            },
            {
                "title": "Spaced",
                "type": "window",
                "windowparameter": "  smb://nas/x/  ",
            },
        ]
        rows = [row | {"thumbnail": ""} for row in rows]
        with (
            patch.dict(FILES, {SYSTEM: hand, PROFILE: b""}),
            patch.dict(RPC, {"favourites": rows}),
        ):
            result, calls = self.run_browser(self.MENU, [self.FAVOURITES, 1])
        self.assertEqual(calls[1][1], ["..", "Movies", "NAS", "Query", "Spaced"])
        self.assertEqual(result["action"], "ActivateWindow(Videos,D:\\Movies\\,return)")


def node(content="", group="", extra="", kind="filter", visible=""):
    """A library node file as system/library writes one."""
    gate = f' visible="{visible}"' if visible else ""
    group = f"<group>{group}</group>" if group else ""
    content = f"<content>{content}</content>" if content else ""
    return (
        f'<?xml version="1.0" encoding="UTF-8"?>\n<node order="20" type="{kind}"{gate}>'
        f"<label>135</label>{content}{group}{extra}</node>"
    ).encode()


# Kodi's own nodes (Omega system/library, fetched 3 Dec 2026)
SYSTEM_NODES = {
    "video/movies/genres.xml": node("movies", "genres"),
    "video/movies/titles.xml": node(
        "movies", extra='<order direction="ascending">sorttitle</order>'
    ),
    "video/movies/sets.xml": node(
        "movies", "sets", visible="Library.HasContent(MovieSets)"
    ),
    "video/musicvideos/artists.xml": node("musicvideos", "artists"),
    "video/tvshows/genres.xml": node("tvshows", "genres"),
    "music/genres.xml": node("artists", "genres", visible="Library.HasContent(Music)"),
    "music/years.xml": node("albums", "years", visible="Library.HasContent(Music)"),
    "music/albums.xml": node("albums", visible="Library.HasContent(Music)"),
    "music/singles.xml": node(
        kind="folder",
        extra="<path>musicdb://singles/</path>",
        visible="Library.HasContent(Singles)",
    ),
}
KIDS_DATABASE = "/kodi/userdata/profiles/kids/Database"  # a profile with its own


class LibraryNodes(Browser):
    """db_paths: a rule-less filter node that groups is saved as the list it reads."""

    def setUp(self):
        self.dirs = set()  # folders that exist
        self.shared = False  # the profile uses the master's library
        files = {
            f"special://xbmc/system/library/{name}": data
            for name, data in SYSTEM_NODES.items()
        }
        for patcher in (
            patch.dict(FILES, files),
            patch.object(browse.xbmcvfs, "exists", lambda path: path in self.dirs),
            patch.object(browse.xbmcvfs, "translatePath", self.translate),
        ):
            self.enterContext(patcher)

    def translate(self, path):
        """The kids profile's Database folder, or the master's when it shares it."""
        shared = self.shared and path == "special://database/"
        return "/kodi/userdata/Database/" if shared else KIDS_DATABASE + "/"

    def override(self, profile, name, data):
        """A node in a profile's own library folder, which then exists."""
        self.dirs.add(f"special://{profile}/library/{name.split('/')[0]}/")
        FILES[f"special://{profile}/library/{name}"] = data

    def test_a_grouping_node_becomes_its_database_list(self):
        expected = {
            "library://video/movies/genres.xml/": "videodb://movies/genres/",
            "library://video/tvshows/genres.xml/": "videodb://tvshows/genres/",
            "library://video/musicvideos/artists.xml/": "videodb://musicvideos/artists/",
            "library://music/genres.xml/": "musicdb://genres/",
            "library://music/years.xml/": "musicdb://years/",
        }
        for path, db_path in expected.items():
            self.assertEqual(browse._db_path(path), db_path, path)
        self.assertEqual(
            browse._db_path("Library://video/movies/genres.xml/"),
            "videodb://movies/genres/",
        )

    def test_every_other_path_is_kept(self):
        for path in (
            "library://video/movies/titles.xml/",  # its own order
            "library://music/albums.xml/",  # no group: a list of items
            "library://music/singles.xml/",  # a folder node
            "library://video/movies/",  # a folder of nodes
            "library://video/movies/missing.xml/",  # no such node
            "special://videoplaylists/Kids.xsp",
            "videodb://movies/genres/12/",
            "plugin://plugin.video.foo/genres.xml/",
        ):
            self.assertEqual(browse._db_path(path), path, path)

    def test_a_rule_order_limit_or_other_gate_keeps_the_node(self):
        path = "library://video/movies/genres.xml/"
        for extra, visible in (
            (
                '<rule field="genre" operator="is"><value>Comedy</value></rule>',
                "",
            ),
            ('<order direction="descending">label</order>', ""),
            ("<limit>10</limit>", ""),
            ("", "Skin.HasSetting(kids)"),  # not only an empty-library gate
            ("", "Library.HasContent(Music)"),  # another library's
            ("", "Library.HasContent(MovieSets)"),  # sets, on a list of genres
        ):
            with self.subTest(extra=extra, visible=visible):
                self.override(
                    "profile",
                    "video/movies/genres.xml",
                    node("movies", "genres", extra, visible=visible),
                )
                self.assertEqual(browse._db_path(path), path)
        for group in ('<group mixed="true">genres</group>', "<group>writers</group>"):
            self.override(
                "profile", "video/movies/genres.xml", node("movies", extra=group)
            )
            self.assertEqual(browse._db_path(path), path, group)
        # A grouping tvshows can't list (DirectoryNodeTvShowsOverview)
        path = "library://video/tvshows/genres.xml/"
        self.override(
            "profile", "video/tvshows/genres.xml", node("tvshows", "directors")
        )
        self.assertEqual(browse._db_path(path), path)

    def test_its_own_librarys_gate_is_dropped(self):
        # False only when the list is empty anyway; Kodi reads the name in any case
        for content, visible in (
            ("movies", "Library.HasContent(Movies)"),
            ("movies", "library.hascontent(movies)"),
            ("tvshows", "Library.HasContent(TVShows)"),
            ("musicvideos", "Library.HasContent(MusicVideos)"),
        ):
            self.override(
                "profile",
                f"video/{content}/genres.xml",
                node(content, "genres", visible=visible),
            )
            self.assertEqual(
                browse._db_path(f"library://video/{content}/genres.xml/"),
                f"videodb://{content}/genres/",
                visible,
            )
        # Kodi's music genres, gated by Music
        self.assertEqual(
            browse._db_path("library://music/genres.xml/"), "musicdb://genres/"
        )
        # MovieSets is false while every set holds one movie (HasSets: HAVING c>1),
        # but the list of sets shows those with single-movie sets on: Kodi's node kept
        path = "library://video/movies/sets.xml/"
        self.assertEqual(browse._db_path(path), path)
        self.override(
            "profile",
            "video/movies/sets.xml",
            node("movies", "sets", visible="Library.HasContent(Movies)"),
        )
        self.assertEqual(browse._db_path(path), "videodb://movies/sets/")

    def test_the_profiles_folder_wins_whole(self):
        # Its node is read instead of Kodi's; a node it lacks is missing, as Kodi
        # reads only one folder per host
        self.override("profile", "video/movies/genres.xml", node("movies", "studios"))
        self.assertEqual(
            browse._db_path("library://video/movies/genres.xml/"),
            "videodb://movies/studios/",
        )
        self.assertEqual(
            browse._db_path("library://video/tvshows/genres.xml/"),
            "library://video/tvshows/genres.xml/",
        )
        # The music host still reads Kodi's
        self.assertEqual(
            browse._db_path("library://music/genres.xml/"), "musicdb://genres/"
        )

    def test_a_profile_sharing_the_masters_library_reads_its_nodes(self):
        self.override(
            "masterprofile", "video/movies/genres.xml", node("movies", "tags")
        )
        self.override("profile", "video/movies/genres.xml", node("movies", "years"))
        path = "library://video/movies/genres.xml/"
        self.assertEqual(browse._db_path(path), "videodb://movies/years/")
        self.shared = True
        self.assertEqual(browse._db_path(path), "videodb://movies/tags/")

    def pick_genres(self, cfg):
        """Video library, Movies, Genres, Use this path."""
        folders = {
            "library://video/": [
                {
                    "label": "Movies",
                    "file": "library://video/movies/",
                    "filetype": "directory",
                }
            ],
            "library://video/movies/": [
                {
                    "label": "Genres",
                    "file": "library://video/movies/genres.xml/",
                    "filetype": "directory",
                }
            ],
            "library://video/movies/genres.xml/": [
                {
                    "label": "Action",
                    "file": "videodb://movies/genres/1/",
                    "filetype": "directory",
                }
            ],
        }
        with patch.dict(FOLDERS, folders):
            return self.run_browser(cfg, [0, 1, 2, 1])[0]

    def test_the_dialog_saves_it_only_when_asked(self):
        result = self.pick_genres({"db_paths": True})
        self.assertEqual(
            (result["path"], result["label"], result["target"], result["icon"]),
            ("videodb://movies/genres/", "Genres", "videos", "DefaultMovies.png"),
        )
        result = self.pick_genres({})
        self.assertEqual(result["path"], "library://video/movies/genres.xml/")

    def test_the_editor_passes_the_option_on(self):
        handler = ButtonHandler.__new__(ButtonHandler)
        handler.mapping_key = "widgets"
        handler.runtime_manager = Mock(mappings={"widgets": {}})
        handler._allowed_items = list
        handler._active_link = dict
        handler._get_setting_value = str
        onclick = {"type": "browse_content", "depth": 1, "db_paths": True}
        with patch.object(ButtonHandler, "source_index", 0):
            self.assertIs(handler._build_cfg(onclick)["db_paths"], True)


class SkinShortcuts(Browser):
    """shortcuts: the skin's own Common rows, first, labels resolved, saved as commands."""

    COMMON = 7  # Common in menu mode's top list
    SEARCH = {
        "label": "$LOCALIZE[137]",
        "action": "ActivateWindow(1180)",
        "icon": "icons/MagnifyingGlass.png",
    }
    MENU = {"mode": "menu", "shortcuts": [SEARCH]}

    def run_common(self, cfg, pick):
        """Open Common, pick a row (-1 backs out); :return: (result, its rows)."""
        result, calls = self.run_browser(cfg, [self.COMMON, pick, -1])
        return result, calls[1][1]

    def test_the_skins_rows_come_first_with_their_labels_resolved(self):
        rows = self.run_common(self.MENU, -1)[1]
        self.assertEqual(rows[:3], ["..", "137", "3"])

    def test_a_pick_is_a_command_with_the_skins_icon(self):
        result = self.run_common(self.MENU, 1)[0]
        self.assertEqual(
            (result["type"], result["action"], result["label"], result["icon"]),
            ("command", "ActivateWindow(1180)", "137", "icons/MagnifyingGlass.png"),
        )
        self.assertEqual((result["window"], result["visible"]), ("", ""))

    def test_profiles_logs_off_shown_only_with_a_second_profile(self):
        rows = self.run_common({"mode": "menu"}, -1)[1]
        result = self.run_common({"mode": "menu"}, rows.index("13200"))[0]
        self.assertEqual(
            (result["action"], result["visible"]),
            ("System.LogOff", "Integer.IsGreater(System.ProfileCount,1)"),
        )

    def test_without_the_option_common_is_kodis_own(self):
        rows = self.run_common({"mode": "menu"}, -1)[1]
        self.assertEqual(rows[:2], ["..", "3"])

    def test_the_editor_passes_the_option_on(self):
        handler = ButtonHandler.__new__(ButtonHandler)
        handler.mapping_key = "mainmenu"
        handler.runtime_manager = Mock(mappings={"mainmenu": {}})
        handler._allowed_items = list
        handler._active_link = dict
        handler._get_setting_value = str
        onclick = {"type": "browse_content", **self.MENU}
        with patch.object(ButtonHandler, "source_index", 0):
            self.assertEqual(handler._build_cfg(onclick)["shortcuts"], [self.SEARCH])


class ItemType(unittest.TestCase):
    """item_type: the rows' one type, mixed for more than one, untyped rows aside."""

    def item_type(self, *types):
        rows = [{"file": "x", "filetype": "file", "type": t} for t in types]
        with patch.object(browse, "_fetch_raw", lambda path, limit: rows):
            return browse._item_type("videodb://inprogress/")

    def test_one_type_names_it(self):
        self.assertEqual(self.item_type("unknown", "movie", "movie"), "movies")

    def test_more_than_one_type_is_mixed(self):
        self.assertEqual(self.item_type("movie", "unknown", "episode"), "mixed")

    def test_no_typed_row_is_unknown(self):
        self.assertEqual(self.item_type("unknown"), "unknown")
        self.assertEqual(self.item_type(), "unknown")


class KodiParams(unittest.TestCase):
    """library/favourites.py's port of Omega's SplitParams and DeParamify."""

    def test_reviewers_cases_split_as_omega_does(self):
        # Expected: Omega's ExecString.cpp:62-179 compiled and run on each case
        cases = {
            "ActivateWindow(Videos,D:\\Movies\\,return)": [
                "Videos",
                "D:\\Movies\\",
                "return",
            ],
            "ActivateWindow(10025,\\\\NAS\\Films\\,return)": [
                "10025",
                "\\NAS\\Films\\",
                "return",
            ],
            'PlayMedia(plugin://plugin.video.x/?q={"k":"v"})': [
                'plugin://plugin.video.x/?q={"k":"v"}'
            ],
            'ActivateWindow(Videos,"  smb://nas/x/  ",return)': [
                "Videos",
                "  smb://nas/x/  ",
                "return",
            ],
            'PlayMedia("x",playlist_type_hint="1")': ["x", "playlist_type_hint="],
            "SetFocus(50, 0 , absolute )": ["50", "0", "absolute"],
            "X(f(a,b),c)": ["f(a,b)", "c"],
            "ReloadSkin()": [],
        }
        for action, params in cases.items():
            self.assertEqual(favourites.split_exec(action)[1], params, action)

    def test_a_name_value_param_follows_each_kodi(self):
        # Omega's erase(pos) cuts the value, Piers' erase(pos, 1) keeps it
        action = 'PlayMedia("x",playlist_type_hint="1")'
        for major, params in (
            (21, ["x", "playlist_type_hint="]),
            (22, ["x", "playlist_type_hint=1"]),
        ):
            with patch.object(favourites, "kodi_major", lambda: major):
                self.assertEqual(favourites.split_exec(action)[1], params, major)

    def test_a_target_is_deparamified_as_kodi_reads_it(self):
        self.assertEqual(favourites.deparamify('"a \\"b\\" \\\\c"'), 'a "b" \\c')
        self.assertEqual(favourites.deparamify('x"y"'), 'x"y"')
        self.assertEqual(
            favourites.favourite_target(
                'favourites://ActivateWindow(Videos,"  smb://nas/x/  ",return)/'
            ),
            "  smb://nas/x/  ",
        )


class FavouriteFiles(unittest.TestCase):
    """library/favourites.py's file lookup, and json_call when Kodi sends no reply."""

    def filters(self, file, major):
        """The rules each library is asked with, Kodi answering no rows."""
        calls = []

        def rpc(method, **kwargs):
            calls.append(kwargs["query_filter"]["and"])
            return {"result": {}}

        with (
            patch.object(favourites, "json_call", rpc),
            patch.object(favourites, "kodi_major", lambda: major),
        ):
            self.assertEqual(favourites._file_key(file), "")
        return calls

    def test_an_archive_member_is_whole_on_omega_split_on_piers(self):
        # Piers' CVideoDatabase::SplitPath keeps only a stack whole (b6b055f1)
        file = "rar://smb%3a%2f%2fnas%2fa.rar/a.mkv"
        whole = [{"field": "filename", "operator": "is", "value": file}]
        split = [
            {"field": "path", "operator": "is", "value": file[:-5]},
            {"field": "filename", "operator": "is", "value": "a.mkv"},
        ]
        self.assertEqual(self.filters(file, 21), [whole, whole, whole, split])
        self.assertEqual(self.filters(file, 22), [split] * 4)
        stack = "stack://smb://nas/a1.mkv , smb://nas/a2.mkv"
        self.assertEqual(self.filters(stack, 22)[0][0]["value"], stack)

    def test_no_reply_is_an_error_with_a_warning(self):
        from resources.lib.shared import utilities

        with (
            patch.object(utilities.xbmc, "executeJSONRPC", return_value=""),
            patch.object(utilities.log, "warning") as warning,
        ):
            response = utilities.json_call("Favourites.GetFavourites", parent="t")
        self.assertIn("error", response)
        warning.assert_called_once()


if __name__ == "__main__":
    unittest.main(verbosity=2)
