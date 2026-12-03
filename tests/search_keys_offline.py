"""
Offline checks for the on-screen keys' delete (script/actions.py search_backspace)
with Kodi's builtins run on a fake Home, split by plugin/favourites.py's port of
Omega's SplitParams: the query rewritten from the key log, quotes and backslashes
kept. Run from the helper root:
python tests/search_keys_offline.py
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

from resources.lib.plugin.favourites import _split_params  # noqa: E402
from resources.lib.script import actions  # noqa: E402


class KeysTest(unittest.TestCase):
    """Home's properties in self.props; each builtin run, with its wait, in self.calls."""

    def setUp(self):
        self.props, self.calls, self.on_write = {}, [], None
        window = mock.Mock(getProperty=lambda key: self.props.get(key, ""))
        for target, name, value in (
            (actions, "home", lambda: window),
            (actions.log, "execute", self.execute),
        ):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def execute(self, action, wait=False):
        """Run SetProperty(key,value,home) as Kodi would split it."""
        self.calls.append((action, wait))
        function, _, rest = action.partition("(")
        key, value, window = _split_params(rest[:-1])
        self.assertEqual((function, window), ("SetProperty", "home"))
        self.props[key] = value
        if self.on_write:
            self.on_write, hook = None, self.on_write
            hook()

    def backspace(self, log, **kwargs):
        """The keys' log as typed, then the delete script."""
        self.props["search_log"] = log
        actions.search_backspace(**kwargs)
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


if __name__ == "__main__":
    unittest.main()
