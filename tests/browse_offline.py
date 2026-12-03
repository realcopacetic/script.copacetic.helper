"""
Offline checks for the content browser's folders (resources/lib/windows/browse.py):
menu mode's Media sources (Videos, Music, Pictures, each source's folders opening in
that media's window, ".." back to the media), a widget's Pictures opt-in (now its
own window's target), and Custom path: an action or a typed path with a type of its own kept, a menu's
typeless folder (local, Windows or a URL) asking which window opens it; and Favourites,
each saved with its favourite's builtin, its path quoted.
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


# Favourites.GetFavourites' rows: each type's path unquoted, as CFavouritesURL keeps it
FAVOURITES = [
    {"type": "media", "title": "Film", "path": 'D:\\Films\\Heat, "1995".mkv'},
    {
        "type": "window",
        "title": "Folder",
        "window": "videos",
        "windowparameter": "smb://nas/Films, old/",
    },
    {"type": "window", "title": "Weather", "window": "weather"},
    {"type": "script", "title": "Script", "path": "script.foo"},
    {"type": "androidapp", "title": "Netflix", "path": "com.netflix.ninja"},
]


def fake_json(method, params=None, **kwargs):
    """Files.GetSources answers from SOURCES, Favourites.GetFavourites FAVOURITES."""
    if method == "Favourites.GetFavourites":
        return {"result": {"favourites": FAVOURITES}}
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


class Favourites(Browser):
    MENU = {"mode": "menu"}
    FAVOURITES = 9  # Favourites in menu mode's top list

    def test_favourites_sit_where_expected(self):
        self.assertEqual(
            self.run_browser(self.MENU, [-1])[1][0][1][self.FAVOURITES], "1036  >"
        )

    def test_each_favourite_is_saved_with_its_builtin(self):
        # Paths quoted whole and escaped, so commas, quotes and D:\…\ survive
        expected = [
            'PlayMedia("D:\\\\Films\\\\Heat, \\"1995\\".mkv")',
            'ActivateWindow(videos,"smb://nas/Films, old/",return)',
            "ActivateWindow(weather)",
            'RunScript("script.foo")',
            'StartAndroidActivity("com.netflix.ninja")',
        ]
        for pick, action in enumerate(expected, start=1):
            result, _ = self.run_browser(self.MENU, [self.FAVOURITES, pick])
            self.assertEqual(
                (result["type"], result["action"], result["window"]),
                ("command", action, ""),
            )
            self.assertEqual(result["label"], FAVOURITES[pick - 1]["title"])
            self.assertEqual(result["icon"], "DefaultFavourites.png")


if __name__ == "__main__":
    unittest.main(verbosity=2)
