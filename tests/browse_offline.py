"""
Offline checks for the content browser's folders (resources/lib/windows/browse.py):
Video and Music playlists (a skin folder the skin lacks never listed, skin playlists
by their media's types, hide_playlists' paths left out);
menu mode's Media sources (Videos, Music, Pictures, each source's folders opening in
that media's window, ".." back to the media), a widget's Pictures opt-in (now its
own window's target), and Custom path: an action or a typed path with a type of its own kept, a menu's
typeless folder (local, Windows or a URL) asking which window opens it; and Favourites,
read from favourites.xml as Kodi loads it, each saved with the whole action Kodi runs.
Run from the helper root: python tests/browse_offline.py
"""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from build_offline import HELPER, install_stubs

STAGE = Path(tempfile.mkdtemp())
install_stubs(HELPER, STAGE, STAGE, verbose=False)
vars(sys.modules["xbmc"]).update(getLocalizedString=str)  # a string is its id
sys.path.insert(0, str(HELPER))

from resources.lib.plugin import favourites  # noqa: E402
from resources.lib.windows import browse  # noqa: E402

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

    def top_rows(self, cfg):
        """The top-level rows for a config."""
        return self.run_browser(cfg, [-1])[1][0][1]

    def test_menu_lists_media_sources_after_the_libraries(self):
        rows = self.top_rows(self.MENU)
        self.assertEqual(rows[:3], ["14236  >", "14237  >", "20094  >"])
        self.assertNotIn("1  >", rows)

    def test_widget_keeps_pictures_as_its_opt_in(self):
        self.assertNotIn("20094  >", self.top_rows({"pictures": True}))
        self.assertEqual(self.top_rows({"pictures": True})[2], "1  >")
        self.assertNotIn("1  >", self.top_rows({}))

    def test_each_media_opens_its_folder_in_its_window(self):
        expected = {
            1: ("video", "Videos", "DefaultVideo.png", "smb://nas/films/Sub/"),
            2: ("music", "Music", "DefaultMusicAlbums.png", "nfs://nas/music/Sub/"),
            3: ("pictures", "Pictures", "DefaultPicture.png", "/storage/Pictures/Sub/"),
        }
        for media, (kind, window, icon, path) in expected.items():
            # Media sources, the media, its source, its (empty) subfolder
            result, _ = self.run_browser(self.MENU, [2, media, 1, 2])
            self.assertEqual(
                (result["type"], result["window"], result["icon"], result["action"]),
                (kind, window, icon, f'ActivateWindow({window},"{path}",return)'),
            )
            self.assertEqual(result["label"], "Sub")

    def test_back_from_a_source_returns_to_the_media(self):
        # Media sources, Pictures, ".." in its sources, then cancel the media, then
        # cancel the browser
        _, calls = self.run_browser(self.MENU, [2, 3, 0, -1, -1])
        headings_rows = [rows for _, rows in calls]
        self.assertEqual(headings_rows[1], ["..", "3  >", "2  >", "1  >"])
        self.assertEqual(headings_rows[3], headings_rows[1])  # back at the media

    def test_widget_pictures_picks_a_folder_for_the_pictures_window(self):
        result, _ = self.run_browser({"pictures": True}, [2, 1, 1])
        self.assertEqual(
            (result["path"], result["target"]), ("/storage/Pictures/", "pictures")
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


class Playlists(Browser):
    """
    Video and Music playlists: a playlist folder the skin lacks is never listed, a
    skin playlist is offered under its media's types, hide_playlists hides paths.
    """

    VIDEO, MUSIC, MY, SKIN = 2, 3, 1, 2  # top-list rows, then the My / Skin rows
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


class KodiParams(unittest.TestCase):
    """plugin/favourites.py's port of Omega's SplitParams and DeParamify."""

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

    def test_a_target_is_deparamified_as_kodi_reads_it(self):
        self.assertEqual(favourites.deparamify('"a \\"b\\" \\\\c"'), 'a "b" \\c')
        self.assertEqual(favourites.deparamify('x"y"'), 'x"y"')
        self.assertEqual(
            favourites.favourite_target(
                'favourites://ActivateWindow(Videos,"  smb://nas/x/  ",return)/'
            ),
            "  smb://nas/x/  ",
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
