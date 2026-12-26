"""
Offline checks for the on-screen keys' delete (script/actions.py search_backspace)
and the edit's set_search_query with Kodi's builtins run on a fake Home, split by
library/favourites.py's port of Omega's SplitParams: the query rewritten from the key
log, quotes and backslashes kept; the edit's text encoded, its last text written
whatever order runs end in; hold's property written
back to back with the query, only while it equals it and hold_while holds; and
search_speak: speech replaces query and log, a typed key isn't taken for it. Run from
the helper root: python tests/search_keys_offline.py
"""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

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

from resources.lib.library.favourites import _split_params  # noqa: E402
from resources.lib.script import actions  # noqa: E402


class KeysTest(unittest.TestCase):
    """Home's properties in self.props; each builtin run, with its wait, in self.calls."""

    def setUp(self):
        self.props, self.calls, self.on_write = {}, [], None
        window = mock.Mock(
            getProperty=lambda key: self.props.get(key, ""),
            setProperty=self.props.__setitem__,
        )
        for target, name, value in (
            (actions, "home", lambda: window),
            (actions.xbmc, "executebuiltin", self.execute),
        ):
            patcher = mock.patch.object(target, name, value, create=True)
            patcher.start()
            self.addCleanup(patcher.stop)

    def execute(self, action, wait=False):
        """Run SetProperty(key,value,home) as Kodi would split it."""
        self.calls.append((action, wait))
        function, _, rest = action.partition("(")
        key, value, window = _split_params(rest[:-1])
        self.assertEqual((function, window), ("SetProperty", "home"))
        self.props[key] = value
        if wait and self.on_write:  # a click after the pair (almost always, in Kodi)
            self.on_write, hook = None, self.on_write
            hook()

    def backspace(self, log, **kwargs):
        """The keys' log as typed, then the delete script."""
        self.props["search_log"] = log
        actions.search_backspace(**kwargs)
        return self.props["search_query"]

    def edit(self, text, **kwargs):
        """The edit's text, then its ontextchange script (keyboard mode)."""
        with mock.patch.object(actions, "infolabel", lambda label: text):
            actions.set_search_query("4200", **kwargs)
        return self.props["search_query"]

    def test_delete(self):
        self.assertEqual(self.backspace("abc←"), "ab")
        self.assertEqual(self.backspace("a←"), "")
        self.assertEqual(self.backspace("ab ←c"), "abc")

    def test_trailing_space_kept(self):
        self.assertEqual(self.backspace("ab c←"), "ab ")

    def test_quote_and_backslash_kept(self):
        # unescaped, the quote closed the value early and the backslash ate the closing one
        self.assertEqual(self.backspace('a"b←b'), 'a"b')
        self.assertEqual(self.backspace("a\\b←"), "a\\")
        self.assertEqual(self.backspace('x\\"←"'), 'x\\"')

    def test_key_meanwhile_ends_on_the_log(self):
        def key():  # a key pressed between the script's writes
            self.props["search_log"] += "d"

        self.on_write = key
        self.assertEqual(self.backspace("abc←"), "abd")
        self.assertEqual([wait for _, wait in self.calls], [True, True])

    def test_hold_follows_the_query(self):
        self.props.update(search_query="abc", held="abc")
        self.assertEqual(self.backspace("abc←", hold="held"), "ab")
        self.assertEqual(self.props["held"], "ab")
        # unwaited, back to back ahead of the query's waited write: almost always one frame
        self.assertEqual(
            self.calls,
            [
                ('SetProperty(held,"ab",home)', False),
                ('SetProperty(search_query,"ab",home)', True),
            ],
        )

    def test_hold_escaped(self):
        self.props.update(search_query='a"\\c', held='a"\\c')
        self.backspace('a"\\c←', hold="held")
        self.assertEqual(self.props["held"], 'a"\\')

    def test_hold_left_when_it_differs(self):
        self.props.update(search_query="abc", held="")
        self.assertEqual(self.backspace("abc←", hold="held"), "ab")
        self.assertEqual(self.props["held"], "")
        self.assertEqual(len(self.calls), 1)

    def test_hold_write_logged(self):
        query = 'SetProperty(search_query,"ab",home)'
        for held, logged in (
            ("abc", f'Search query: SetProperty(held,"ab",home), {query}'),
            ("", f"Search query: {query}"),  # left alone: not logged
        ):
            with (
                self.subTest(held=held),
                mock.patch.object(actions.log, "log") as log,
            ):
                self.props.update(search_query="abc", held=held)
                self.backspace("abc←", hold="held")
                lines = [c.args[0] for c in log.call_args_list]
                self.assertEqual([x for x in lines if x.startswith("Search")], [logged])

    def test_hold_while(self):
        for holds, held in ((True, "ab"), (False, "abc")):
            with self.subTest(holds=holds):
                asked = []
                self.props.update(search_query="abc", held="abc")
                with mock.patch.object(
                    actions, "condition", lambda text: asked.append(text) or holds
                ):
                    self.backspace(
                        "abc←", hold="held", hold_while="Control.IsVisible(9)"
                    )
                self.assertEqual(self.props["held"], held)
                self.assertEqual(asked, ["Control.IsVisible(9)"])

    def test_hold_while_not_asked_when_it_differs(self):
        self.props.update(search_query="abc", held="")
        with mock.patch.object(actions, "condition", mock.Mock()) as asked:
            self.backspace("abc←", hold="held", hold_while="Control.IsVisible(9)")
        asked.assert_not_called()

    def test_hold_through_a_key_meanwhile(self):
        def key(cleared):  # a letter key between the writes: its XML, then the log
            self.props["search_query"] += "d"
            self.props["held"] = "" if cleared else self.props["search_query"]
            self.props["search_log"] += "d"

        for cleared, held in ((False, "abd"), (True, "")):
            with self.subTest(cleared=cleared):
                self.calls.clear()
                self.props.update(search_query="abc", held="abc")
                self.on_write = lambda: key(cleared)
                self.assertEqual(self.backspace("abc←", hold="held"), "abd")
                self.assertEqual(self.props["held"], held)

    def test_edit_encoded(self):
        self.assertEqual(
            self.edit('a & "b"', min_length="1"), "a%20%26%20%5C%22b%5C%22"
        )
        self.assertEqual(
            self.calls,
            [('SetProperty(search_query,"a%20%26%20%5C%22b%5C%22",home)', True)],
        )
        self.assertEqual(self.edit("ab"), "")  # below the default min_length, 3

    def test_edit_ends_on_its_text(self):
        # M635: an older run read "abc" at its start, a newer one wrote "abcd" first;
        # the older's write lands last, then it reads the edit again and rewrites it
        self.props["search_query"] = "abcd"
        reads = iter(("abc", "abcd", "abcd"))
        with (
            mock.patch.object(actions, "infolabel", lambda label: next(reads)),
            mock.patch.object(actions, "condition", lambda text: True),
        ):
            actions.set_search_query("4200")
        self.assertEqual(self.props["search_query"], "abcd")
        self.assertEqual(
            self.calls,
            [
                ('SetProperty(search_query,"abc",home)', True),
                ('SetProperty(search_query,"abcd",home)', True),
            ],
        )
        self.assertIsNone(next(reads, None))  # read once more after each write

    def test_edit_covered_after_the_write_stops(self):
        # Python reads the topmost modal's controls first: Back or a dialog landing
        # after the write reads "" there, which only a visible edit's read writes
        for visible, query in ((False, "abc"), (True, "")):
            with self.subTest(visible=visible):
                self.calls.clear()
                reads, asked = iter(("abc", "", "")), []
                with (
                    mock.patch.object(actions, "infolabel", lambda label: next(reads)),
                    mock.patch.object(
                        actions, "condition", lambda text: asked.append(text) or visible
                    ),
                ):
                    actions.set_search_query("4200", min_length="1")
                self.assertEqual(self.props["search_query"], query)
                self.assertEqual(len(self.calls), 1 + visible)
                self.assertEqual(asked[0], "Control.IsVisible(4200)")

    def test_edit_hold(self):
        # held: unwaited, back to back ahead of the query's waited write
        for holds, held, waits in (
            (True, "abcd", [False, True]),
            (False, "abc", [True]),
        ):
            with self.subTest(holds=holds):
                self.calls.clear()
                self.props.update(search_query="abc", held="abc")
                with mock.patch.object(actions, "condition", lambda text: holds):
                    query = self.edit(
                        "abcd", hold="held", hold_while="Control.IsVisible(9)"
                    )
                self.assertEqual((query, self.props["held"]), ("abcd", held))
                self.assertEqual([wait for _, wait in self.calls], waits)

    def test_edit_hold_left_when_it_differs(self):
        self.props.update(search_query="abc", held="")
        self.edit("abcd", hold="held")
        self.assertEqual(self.props["held"], "")

    def speak(self, heard, **kwargs):
        """Kodi's keyboard returning heard (empty when Back closed it)."""
        with (
            mock.patch.object(actions.xbmc, "Keyboard", create=True) as keyboard,
            mock.patch.object(actions, "_listen"),
        ):
            keyboard.return_value.getText.return_value = heard
            actions.search_speak(**kwargs)

    def test_speak_replaces_the_query_and_the_log(self):
        self.props.update(search_query="he", search_log="hea←")
        self.speak("Mr. Fast & Furious: 50% Spider-Man's.")
        self.assertEqual(
            self.props["search_query"], "mr. fast furious: 50 spider-man's"
        )
        self.assertEqual(
            self.backspace(self.props["search_log"] + "←"),
            "mr. fast furious: 50 spider-man'",
        )

    def test_speak_closed_leaves_the_query(self):
        self.props.update(search_query="he", search_log="he")
        self.speak("")
        self.assertEqual((self.props["search_query"], self.calls), ("he", []))

    def listen(self, *texts):
        """The builtins _listen runs as the keyboard's edit reads each text in turn."""
        ran, reads = [], iter(texts)
        with (
            mock.patch.object(actions.xbmc, "Monitor") as monitor,
            mock.patch.object(actions.xbmc, "executebuiltin", ran.append),
            mock.patch.object(actions, "condition", lambda text: True),
            mock.patch.object(actions, "infolabel", lambda label: next(reads)),
        ):
            monitor.return_value.waitForAbort.return_value = False
            actions._listen()
        self.assertIsNone(next(reads, None))
        return ran

    def test_listen_accepts_speech_not_a_typed_key(self):
        voice, enter = "Action(VoiceRecognizer)", "Action(Enter)"
        self.assertEqual(self.listen("", "the matrix"), [voice, enter])
        self.assertEqual(self.listen("", "t"), [voice])


if __name__ == "__main__":
    unittest.main()
