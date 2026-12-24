"""
Offline checks for the Home laid out from the library (library/survey.py and
script/tailor.py), Kodi stubbed: the survey counts shares over the newest titles and
takes totals from Kodi's limits; a title with no poster, fanart or plot, or named like
a file, is a gap; a recipe's first matching menu order wins, an item or row whose
condition fails is left out, a variant's fields go over the row's; the card's message
names what was found, each menu item's rows and the gaps; facts fill a condition but
leave a path's own braces alone.
Run from the helper root: python tests/tailor_offline.py
"""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from build_offline import HELPER, install_stubs

STAGE = Path(tempfile.mkdtemp())
install_stubs(HELPER, STAGE, STAGE, verbose=False)
sys.path.insert(0, str(HELPER))

from resources.lib.library import survey  # noqa: E402
from resources.lib.script import tailor  # noqa: E402

RECIPE = {
    "menu_mapping": "mainmenu",
    "rows_mapping": "widgets",
    "menus": [
        {"when": "greaterthan({tvshows}, {movies})", "order": ["tvshows", "movies"]},
        {"order": ["movies", "tvshows", "settings"]},
    ],
    "items": {"tvshows": "greaterthan({tvshows}, 0)"},
    "rows": [
        {
            "item": "latest",
            "parent": "movies",
            "says": "Latest",
            "fields": {"layout": "panorama"},
            "variants": [
                {"when": "lessthan({movies_fanart}, 80)", "fields": {"layout": "strip"}}
            ],
        },
        {"item": "sets", "parent": "movies", "when": "greaterthan({sets}, 2)"},
        {"item": "next_up", "parent": "tvshows", "says": "Next up"},
    ],
    "card": {
        "intro": "From:",
        "counted": [
            {"when": "greaterthan({movies}, 0)", "says": "{movies} movies"},
            {"when": "greaterthan({tvshows}, 0)", "says": "{tvshows} TV shows"},
        ],
        "join": ", ",
        "gaps": "{gaps} short",
    },
}
LABELS = {"movies": {"label": "Movies"}, "tvshows": {"label": "TV shows"}}


class Manager:
    """Entries as given, the way a reset would seed them."""

    def seeded_entries(self, mapping_key: str, rows: list[dict]) -> list[dict]:
        return rows


def facts(**given: int) -> dict[str, int]:
    return {
        "movies": 40,
        "tvshows": 0,
        "movies_fanart": 90,
        "sets": 0,
        "gaps": 0,
    } | given


class Plan(unittest.TestCase):
    def test_fill_leaves_other_braces(self):
        text = 'videodb://movies/?xsp={"rules":{movies}}'
        self.assertEqual(
            tailor.fill(text, {"movies": 3}), 'videodb://movies/?xsp={"rules":3}'
        )

    def test_item_and_row_conditions(self):
        entries, said = tailor.plan(RECIPE, facts(), Manager())
        self.assertEqual(
            [e["mapping_item"] for e in entries["mainmenu"]], ["movies", "settings"]
        )
        self.assertEqual(
            entries["widgets"],
            [{"mapping_item": "latest", "layout": "panorama", "parent": "movies"}],
        )
        self.assertEqual(said, {"movies": ["Latest"], "settings": []})

    def test_first_matching_menu_and_variant(self):
        entries, _ = tailor.plan(
            RECIPE, facts(tvshows=50, movies_fanart=40, sets=3), Manager()
        )
        self.assertEqual(
            [e["mapping_item"] for e in entries["mainmenu"]], ["tvshows", "movies"]
        )
        self.assertEqual(
            [(e["mapping_item"], e.get("layout")) for e in entries["widgets"]],
            [("latest", "strip"), ("sets", None), ("next_up", None)],
        )

    def test_summary(self):
        found = facts(tvshows=2, gaps=5)
        _, said = tailor.plan(RECIPE, found, Manager())
        self.assertEqual(
            tailor.summary(RECIPE, found, said, LABELS),
            "From: 40 movies, 2 TV shows[CR][B]Movies[/B]  Latest[CR]"
            "[B]TV shows[/B]  Next up[CR][CR]5 short",
        )
        _, said = tailor.plan(RECIPE, facts(), Manager())
        self.assertEqual(
            tailor.summary(RECIPE, facts(), said, LABELS),
            "From: 40 movies[CR][B]Movies[/B]  Latest",
        )


def library(method: str, **kwargs) -> dict:
    """Kodi's answer for one survey call: four films of 900, two sets, no shows."""
    art = {"poster": "p", "fanart": "f"}
    films = [
        {"movieid": 1, "title": "One", "art": art, "plot": "x", "genre": ["Drama"]},
        {"movieid": 2, "title": "Two", "art": {"poster": "p"}, "plot": "x"},
        {"movieid": 3, "title": "Three", "art": art, "plot": "", "set": "S"},
        {"movieid": 4, "title": "A.Film.2019.1080p.x264", "art": art, "plot": "x"},
        {"movieid": 5, "title": "Five", "art": art, "plot": "x", "set": "S"},
    ]
    result = {"limits": {"total": 0}}
    if method == "VideoLibrary.GetMovies" and "properties" in kwargs:
        result = {"movies": films, "limits": {"total": 900}}
    elif method == "VideoLibrary.GetMovies":
        result = {"limits": {"total": 7 if kwargs["query_filter"] else 900}}
    elif method == "VideoLibrary.GetMovieSets":
        result = {"sets": [{"art": {"poster": "p"}}, {"art": {}}], "limits": {}}
    return {"result": result}


class Survey(unittest.TestCase):
    def test_counts_shares_and_gaps(self):
        with patch.object(survey, "json_call", side_effect=library) as asked:
            found, gaps = survey.survey(
                {"old": {"method": "VideoLibrary.GetMovies", "filter": {"a": 1}}}
            )
        self.assertEqual(gaps, {"movies": [2, 3, 4], "tvshows": []})
        expected = {
            "movies": 900,
            "movies_poster": 100,
            "movies_fanart": 80,
            "movies_unmatched": 1,
            "movies_started": 7,
            "sets": 1,
            "sets_poster": 50,
            "tvshows": 0,
            "tvshows_fanart": 0,
            "old": 7,
            "gaps": 3,
            "library": 900,
        }
        self.assertEqual({key: found[key] for key in expected}, expected)
        reads = [c for c in asked.call_args_list if "properties" in c.kwargs]
        self.assertTrue(all(c.kwargs["limit"] == survey.SAMPLE for c in reads))


if __name__ == "__main__":
    unittest.main()
