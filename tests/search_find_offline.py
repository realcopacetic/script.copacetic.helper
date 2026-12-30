"""
Offline checks for Search's best matches and likely next letters (shared/find.py) and
the search_next action, with the library's titles stubbed: the order of the tiers,
accents and punctuation ignored, a space offered with its next letter, the list
dropped by forget, films just added first when asked, and the focus moved only while the
skin's condition holds. Run from
the helper root: python tests/search_find_offline.py
"""

import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from build_offline import HELPER, install_stubs

STAGE = Path(tempfile.mkdtemp())
install_stubs(HELPER, STAGE, STAGE, verbose=False)
sys.path.insert(0, str(HELPER))

from resources.lib.script import actions  # noqa: E402
from resources.lib.shared import find  # noqa: E402

FILMS = [
    ("Up", 900),
    ("Up in the Air", 300),
    ("Knocked Up", 400),
    ("The Usual Suspects", 950),
    ("Supergirl", 100),
    ("Amélie", 700),
    ("WALL·E", 800),
    ("Spider-Man", 600),
    ("Toy Story", 850),
    ("Toy Story 3", 500),
    ("Zoolander", 450),
    ("Zombieland", 900),
    ("Брат 2", 200),
    ("기생충", 250),
]
SHOWS = [("The Office", 0), ("Upstairs Downstairs", 50)]
TODAY = f"{datetime.now():%Y-%m-%d %H:%M:%S}"
ADDED = {"Up in the Air": TODAY, "Supergirl": TODAY, "Upstairs Downstairs": TODAY}


def library(method, **kwargs):
    """VideoLibrary.GetMovies or GetTVShows over the lists above."""
    kind, rows = ("movie", FILMS) if method.endswith("GetMovies") else ("tvshow", SHOWS)
    return {
        "result": {
            f"{kind}s": [
                {
                    f"{kind}id": i,
                    "title": title,
                    "votes": str(votes),
                    "year": 2000,
                    "dateadded": ADDED.get(title, "2001-01-01 10:00:00"),
                }
                for i, (title, votes) in enumerate(rows, 1)
            ]
        }
    }


class FindTest(unittest.TestCase):
    def setUp(self):
        find.forget()
        self.calls = self.enterContext(
            mock.patch.object(find, "json_call", side_effect=library)
        )

    def best(self, query, limit=10, new_days=0):
        return [title.title for title in find.best(query, limit, new_days)]

    def test_tiers(self):
        """The title itself, then starts (most voted first), a later word, any."""
        self.assertEqual(
            self.best("up"),
            ["Up", "Up in the Air", "Upstairs Downstairs", "Knocked Up", "Supergirl"],
        )
        self.assertEqual(self.best("u")[0], "The Usual Suspects")
        self.assertEqual(self.best("up", 2), ["Up", "Up in the Air"])
        self.assertEqual(self.best(""), [])

    def test_new_days(self):
        """A film just added leads its tier, never a better one; a show doesn't."""
        self.assertEqual(
            self.best("up", new_days=30),
            ["Up", "Up in the Air", "Upstairs Downstairs", "Knocked Up", "Supergirl"],
        )
        self.assertEqual(
            self.best("u", 4),
            ["The Usual Suspects", "Up", "Up in the Air", "Upstairs Downstairs"],
        )
        self.assertEqual(
            self.best("u", 3, 30), ["Up in the Air", "The Usual Suspects", "Up"]
        )

    def test_folded(self):
        """Accents, punctuation and a leading article needn't be typed."""
        self.assertEqual(self.best("amelie"), ["Amélie"])
        self.assertEqual(self.best("wall e"), ["WALL·E"])
        self.assertEqual(self.best("spiderman"), ["Spider-Man"])
        self.assertEqual(self.best("office"), ["The Office"])
        self.assertEqual(self.best("брат"), ["Брат 2"])
        self.assertEqual(find.next_keys("기", 5), ["생"])

    def test_next_keys(self):
        """Likeliest first; after a whole word, a space with the next letter."""
        self.assertEqual(find.next_keys("u", 2), ["p", "s"])
        self.assertEqual(find.next_keys("toy", 5), [" s"])
        self.assertEqual(find.next_keys("toy ", 5), ["s"])
        self.assertEqual(find.next_keys("off", 5), ["i"])
        self.assertEqual(find.next_keys("zz", 5), [])
        # a second press of the same key comes first
        self.assertEqual(find.next_keys("zo", 5), ["o", "m"])
        self.assertEqual(find.next_keys("", 5), [])

    def test_kept(self):
        """Two queries serve every key, until forget."""
        self.best("u"), find.next_keys("u", 5)
        self.assertEqual(self.calls.call_count, 2)
        find.forget()
        self.best("u")
        self.assertEqual(self.calls.call_count, 4)

    def next(self, query, holds=True, **kwargs):
        """search_next on a fake Home: its properties, and the builtins it ran."""
        props, ran = {"search_query": query}, []
        window = mock.Mock(
            getProperty=lambda key: props.get(key, ""),
            setProperty=props.__setitem__,
            clearProperty=lambda key: props.pop(key, None),
        )
        with (
            mock.patch.object(actions, "home", lambda: window),
            mock.patch.object(actions, "window_property", self.write(window)),
            mock.patch.object(actions, "condition", lambda test: holds),
            mock.patch.object(actions.xbmc, "executebuiltin", ran.append, create=True),
        ):
            actions.search_next(prefix="next", slots="3", **kwargs)
        del props["search_query"]
        return props, ran

    @staticmethod
    def write(window):
        def window_property(key, value=False):
            window.setProperty(key, value) if value else window.clearProperty(key)

        return window_property

    def test_action(self):
        props, ran = self.next("toy", focus="216", fallback="215")
        self.assertEqual(props, {"next.1": " s", "next.1.label": "s"})
        self.assertEqual(ran, ["SetFocus(216,0,absolute)"])
        props, ran = self.next("zz", focus="216", fallback="215")
        self.assertEqual((props, ran), ({}, ["SetFocus(215)"]))
        self.assertEqual(self.next("u", holds=False, focus="216", **{"if": "x"})[1], [])
        self.assertEqual(self.next("u")[1], [])


if __name__ == "__main__":
    unittest.main()
