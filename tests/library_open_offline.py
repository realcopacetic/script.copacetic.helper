"""
Offline checks for library_open (script/actions.py): the path it opens, read back as
Kodi reads it (options split on a raw "&", each "+" a space and %xx a byte), matches
the title's name with "&", "+" or "%" in it, and its year when known (an album's
artists instead); onfound's builtins, then Dialog.Close, then Container.Update when
the window shows (with replace if asked), else ActivateWindow, waited on; the focus
param last; only onmissing for an id Kodi no longer has; nothing while another run
is under way. Run from the helper root:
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
from resources.lib.shared.parser import parse_params  # noqa: E402

CLOSE = ("Dialog.Close(all,true)", False)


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
    """
    The library answers with the title, year and artists open() is given, the
    properties asked for kept in self.properties; each builtin run lands in self.run
    as (builtin, wait).
    """

    def open(
        self,
        dbtype,
        title="Fast & Furious",
        year=2001,
        visible=False,
        dialogs=(12003, 12003),
        active=True,
        artist=(),
        **kwargs,
    ):
        self.run = []
        details = {"title": title, "year": year, "artist": artist} if title else None

        def library_details(dbtype, dbid, properties, parent):
            self.properties = properties
            return details

        for name, value in (
            ("library_details", library_details),
            (
                "condition",
                lambda expression: (
                    active if expression.startswith("Window.IsActive") else visible
                ),
            ),
        ):
            patcher = mock.patch.object(actions, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        topmost = iter(dialogs)
        patcher = mock.patch.object(
            actions.xbmcgui, "getCurrentWindowDialogId", lambda: next(topmost)
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        patcher = mock.patch.object(
            actions.log,
            "execute",
            lambda builtin, wait=False: self.run.append((builtin, wait)),
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        actions.library_open(dbtype, "7", **kwargs)
        return self.run

    def navigation(self, run):
        """The builtin after the dialogs close, which must be waited on."""
        self.assertEqual(run[0], CLOSE)
        self.assertTrue(run[1][1], "the navigation is waited on")
        return run[1][0]

    def test_names_kodi_would_cut_match_whole(self):
        for title in ("Fast & Furious", "Romeo + Juliet", "100%25 Wolf", 'A "B", C'):
            with self.subTest(title=title):
                builtin = self.navigation(self.open("movie", title=title))
                rule = kodi_xsp(builtin)["rules"]["and"][0]
                self.assertEqual(rule["value"], [title])

    def test_year_narrows_same_names(self):
        for dbtype in ("movie", "tvshow", "musicvideo"):
            with self.subTest(dbtype=dbtype):
                builtin = self.navigation(self.open(dbtype, year=1996))
                year = kodi_xsp(builtin)["rules"]["and"][1]
                self.assertEqual(
                    year, {"field": "year", "operator": "is", "value": ["1996"]}
                )

    def test_album_artists_narrow_same_names(self):
        builtin = self.navigation(self.open("album", artist=["Queen", "David Bowie"]))
        self.assertEqual(
            kodi_xsp(builtin)["rules"]["and"][1:],
            [
                {"field": "albumartist", "operator": "is", "value": ["Queen"]},
                {"field": "albumartist", "operator": "is", "value": ["David Bowie"]},
            ],
        )
        self.assertEqual(self.properties, ["title", "artist"])

    def test_untagged_album_matches_by_name_only(self):
        builtin = self.navigation(self.open("album", artist=[""]))
        self.assertEqual(len(kodi_xsp(builtin)["rules"]["and"]), 1)

    def test_dialog_closed_during_lookup_cancels(self):
        self.assertEqual(self.open("movie", dialogs=(12003, 9999), onfound="A"), [])

    def test_dialog_fading_out_during_lookup_cancels(self):
        self.assertEqual(self.open("movie", active=False, onfound="A"), [])
        self.assertFalse(actions.home().getProperty(actions._LIBRARY_OPENING))

    def test_unknown_year_matches_by_name_only(self):
        builtin = self.navigation(self.open("tvshow", year=0))
        self.assertEqual(len(kodi_xsp(builtin)["rules"]["and"]), 1)

    def test_album_matches_by_album_in_the_music_window(self):
        builtin = self.navigation(self.open("album"))
        self.assertTrue(builtin.startswith("ActivateWindow(Music,musicdb://albums/?"))
        self.assertEqual(kodi_xsp(builtin)["rules"]["and"][0]["field"], "album")

    def test_open_window_is_updated_in_place(self):
        builtin = self.navigation(self.open("tvshow", visible=True))
        self.assertTrue(builtin.startswith("Container.Update(videodb://tvshows/"))

    def test_onfound_runs_before_the_dialogs_close_and_focus_last(self):
        # Split at its commas, which parse_params must rejoin (Kodi keeps it whole).
        argv = [
            "script.copacetic.helper",
            "onfound=SetProperty(A",
            "true)|SetProperty(B",
            "true",
            "home)",
        ]
        onfound = parse_params(argv, mode="script")["onfound"]
        run = self.open("musicvideo", focus="6001", onfound=onfound)
        self.assertEqual(
            run[:2],
            [("SetProperty(A,true)", False), ("SetProperty(B,true,home)", False)],
        )
        self.assertEqual(kodi_xsp(self.navigation(run[2:]))["type"], "musicvideos")
        self.assertEqual(run[-1], ("SetFocus(6001)", False))

    def test_gone_title_leaves_the_dialog_alone(self):
        run = self.open("movie", title="", focus="6001", onfound="SetProperty(A,true)")
        self.assertEqual(run, [])
        self.assertEqual(actions.home().getProperty(actions._LIBRARY_OPENING), "")

    def test_gone_title_runs_onmissing(self):
        run = self.open("movie", title="", onmissing="ClearProperty(A)|SetFocus(3)")
        self.assertEqual(run, [("ClearProperty(A)", False), ("SetFocus(3)", False)])

    def test_cancelled_open_skips_onmissing(self):
        run = self.open("movie", title="", dialogs=(12003, 9999), onmissing="X")
        self.assertEqual(run, [])

    def test_replace_resets_the_open_window_history(self):
        builtin = self.navigation(self.open("movie", visible=True, replace="true"))
        self.assertTrue(builtin.endswith(",replace)"))
        builtin = self.navigation(self.open("movie", visible=True))
        self.assertFalse(builtin.endswith(",replace)"))

    def test_second_press_during_a_run_does_nothing(self):
        actions.home().setProperty(actions._LIBRARY_OPENING, "true")
        self.addCleanup(actions.home().clearProperty, actions._LIBRARY_OPENING)
        self.assertEqual(self.open("movie", onfound="SetProperty(A,true)"), [])

    def test_run_clears_its_guard(self):
        self.open("album")
        self.assertEqual(actions.home().getProperty(actions._LIBRARY_OPENING), "")


if __name__ == "__main__":
    unittest.main()
