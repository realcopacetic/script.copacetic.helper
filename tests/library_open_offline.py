"""
Offline checks for library_open (script/actions.py): the path it opens, read back as
Kodi reads it (options split on a raw "&", each "+" a space and %xx a byte), matches
the title's name with "&", "+" or "%" in it; Container.Update when the window shows,
else ActivateWindow; the focus param last, after the wait; nothing for an id Kodi
no longer has. Run from the helper root:
python tests/library_open_offline.py
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import unquote_plus

from build_offline import HELPER, install_stubs

STAGE = Path(tempfile.mkdtemp())
install_stubs(HELPER, STAGE, STAGE, verbose=False)
vars(sys.modules["xbmc"]).update(  # imported names; a test that calls one patches it
    Monitor=None,
    getCacheThumbName=None,
    getLocalizedString=None,
    AudioStreamDetail=None,
    SubtitleStreamDetail=None,
    VideoStreamDetail=None,
)
sys.modules["xbmcplugin"].SORT_METHOD_LASTPLAYED = 0
sys.path.insert(0, str(HELPER))

from resources.lib.script import actions  # noqa: E402


def kodi_xsp(builtin: str) -> dict:
    """
    The xsp of the path an ActivateWindow or Container.Update opens, as Kodi reads
    it: split on "&" (UrlOptions.cpp), then "+" a space and %xx a byte (URL.cpp).
    """
    path = builtin[builtin.index("(") + 1 : -1].split(",")[-1]
    options = dict(
        map(unquote_plus, option.partition("=")[::2])
        for option in path.partition("?")[2].split("&")
    )
    return json.loads(options["xsp"])


class LibraryOpenTest(unittest.TestCase):
    """The library answers with self.title; the builtins run land in self.run."""

    def open(self, dbtype, title="Fast & Furious", visible=False, **kwargs):
        self.run = []
        details = {"title": title} if title else None
        for name, value in (
            ("library_details", lambda *args: details),
            ("condition", lambda expression: visible),
        ):
            patcher = mock.patch.object(actions, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = mock.patch.object(
            actions.log, "execute", lambda builtin, wait=False: self.run.append(builtin)
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        actions.library_open(dbtype, "7", **kwargs)
        return self.run

    def test_names_kodi_would_cut_match_whole(self):
        for title in ("Fast & Furious", "Romeo + Juliet", "100%25 Wolf", 'A "B", C'):
            with self.subTest(title=title):
                (builtin,) = self.open("movie", title=title)
                rule = kodi_xsp(builtin)["rules"]["and"][0]
                self.assertEqual(rule["value"], [title])

    def test_album_matches_by_album_in_the_music_window(self):
        (builtin,) = self.open("album")
        self.assertTrue(builtin.startswith("ActivateWindow(Music,musicdb://albums/?"))
        self.assertEqual(kodi_xsp(builtin)["rules"]["and"][0]["field"], "album")

    def test_open_window_is_updated_in_place(self):
        (builtin,) = self.open("tvshow", visible=True)
        self.assertTrue(builtin.startswith("Container.Update(videodb://tvshows/"))

    def test_focus_comes_last(self):
        run = self.open("musicvideo", focus="6001")
        self.assertEqual(run[-1], "SetFocus(6001)")
        self.assertEqual(kodi_xsp(run[0])["type"], "musicvideos")

    def test_gone_title_opens_nothing(self):
        self.assertEqual(self.open("movie", title="", focus="6001"), [])


if __name__ == "__main__":
    unittest.main()
