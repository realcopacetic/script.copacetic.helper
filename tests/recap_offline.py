"""
Offline checks for the recap (shared/recap.py): only watched episodes are told,
newest first; an episode left part-way is named, never told; the time away in its
largest unit; which episode a show goes on with and the line that stands in for
its plot; the library is asked for played episodes alone; and the text clamp's
headings rule (shared/text.py fit_paragraphs). Run from the helper root:
python tests/recap_offline.py
"""

import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from build_offline import HELPER, install_stubs

STAGE = Path(tempfile.mkdtemp())
install_stubs(HELPER, STAGE, STAGE, verbose=False)
sys.path.insert(0, str(HELPER))

from resources.lib.shared import recap  # noqa: E402
from resources.lib.shared.text import fit_paragraphs  # noqa: E402

TODAY = date(2026, 12, 24)
WORDS = {
    "recap_days": "{} days ago",
    "recap_weeks": "{} weeks ago",
    "recap_months": "{} months ago",
    "recap_years": "{} years ago",
    "recap_resume": "{minutes} min into {episode}",
}


def episode(number: int, played: str, count: int = 1, position: int = 0) -> dict:
    return {
        "season": 2,
        "episode": number,
        "title": f"Title {number}",
        "plot": f"Plot {number}.",
        "playcount": count,
        "lastplayed": played,
        "resume": {"position": position, "total": 2700},
    }


class RecapTest(unittest.TestCase):
    def test_watched_newest_first(self) -> None:
        found = recap.recap(
            [episode(3, "2026-11-05 21:00:00"), episode(2, "2026-11-04 21:00:00")],
            TODAY,
        )
        props = recap.properties(found, WORDS)
        self.assertEqual(
            props["recap"], "2x03 Title 3[CR]Plot 3.[CR][CR]2x02 Title 2[CR]Plot 2."
        )
        self.assertEqual(props["recap_ago"], "7 weeks ago")
        self.assertEqual(props["recap_last"], "2x03 Title 3")
        self.assertEqual(props["recap_stopped"], "")

    def test_part_way_is_named_not_told(self) -> None:
        found = recap.recap(
            [
                episode(4, "2026-11-06 21:00:00", count=0, position=1085),
                episode(3, "2026-11-05 21:00:00"),
            ],
            TODAY,
        )
        props = recap.properties(found, WORDS)
        self.assertNotIn("Plot 4", props["recap"])
        self.assertEqual(props["recap_stopped"], "18 min into 2x04 Title 4")
        self.assertEqual(props["recap_last"], "2x03 Title 3")

    def test_nothing_watched_tells_nothing(self) -> None:
        part = [episode(1, "2026-11-06 21:00:00", count=0, position=600)]
        self.assertEqual(recap.recap(part, TODAY).told, [])
        self.assertIsNone(recap.recap([], TODAY))
        self.assertIsNone(recap.recap([episode(1, "")], TODAY))

    def test_follows(self) -> None:
        watched = [episode(3, "2026-11-05 21:00:00") | {"episodeid": 30}]
        found = recap.recap(watched, TODAY)
        self.assertTrue(recap.follows(found, 40, 2, 4))
        self.assertTrue(recap.follows(found, 50, 3, 1))
        self.assertFalse(recap.follows(found, 60, 2, 5))
        part = episode(4, "2026-11-06 21:00:00", count=0, position=600)
        found = recap.recap([part | {"episodeid": 40}, *watched], TODAY)
        self.assertTrue(recap.follows(found, 40, 2, 4))
        self.assertFalse(recap.follows(found, 50, 2, 5))

    def test_previously(self) -> None:
        found = recap.recap([episode(3, "2026-11-05 21:00:00")], TODAY)
        words = WORDS | {
            "recap_previously": "{title} • Previously, in {episode}: {plot}"
        }
        self.assertEqual(
            recap.previously(found, words, "Title 4"),
            ("Title 4 • Previously, in 2x03 Title 3: Plot 3.", "7 weeks ago"),
        )

    def test_count(self) -> None:
        episodes = [episode(n, f"2026-11-{n:02} 21:00:00") for n in (5, 4, 3, 2, 1)]
        self.assertEqual(len(recap.recap(episodes, TODAY).told), recap.EPISODES)
        self.assertEqual(len(recap.recap(episodes, TODAY, 1).told), 1)

    def test_last_without_a_plot(self) -> None:
        bare = episode(3, "2026-11-05 21:00:00") | {"plot": "", "episodeid": 30}
        found = recap.recap([bare, episode(2, "2026-11-04 21:00:00")], TODAY)
        self.assertEqual(recap.properties(found, WORDS)["recap_last"], "2x03 Title 3")
        self.assertTrue(recap.follows(found, 40, 2, 4))

    def test_played_together_goes_by_number(self) -> None:
        when = "2026-11-05 21:00:00"
        rows = [episode(3, when), episode(4, when), episode(2, when)]
        with mock.patch.object(recap, "fetch_raw", lambda *a, **k: rows):
            self.assertEqual([ep["episode"] for ep in recap.played(7, 1)], [4, 3, 2])

    def test_ago(self) -> None:
        words = {k.removeprefix("recap_"): v for k, v in WORDS.items()}
        for days, text in (
            (3, "3 days ago"),
            (13, "13 days ago"),
            (14, "2 weeks ago"),
            (59, "8 weeks ago"),
            (60, "2 months ago"),
            (729, "24 months ago"),
            (730, "2 years ago"),
        ):
            self.assertEqual(recap.ago(days, words), text)

    def test_asks_for_played_alone(self) -> None:
        calls = []

        def fetch(*args, **kwargs) -> list:
            calls.append((args, kwargs))
            return []

        with mock.patch.object(recap, "fetch_raw", fetch):
            recap.played(7, 3)
        args, kwargs = calls[0]
        self.assertEqual(args[2], [{"or": [recap.WATCHED, recap.PART_WAY]}])
        self.assertEqual(kwargs["params"], {"tvshowid": 7})
        self.assertEqual(kwargs["limit"], 3 + recap.SPARE)


class Mono:
    """A font whose every letter is 10 wide."""

    @staticmethod
    def getlength(text: str) -> float:
        return 10.0 * len(text)


class HeadingsTest(unittest.TestCase):
    TEXT = "One\nFirst plot here.\n\nTwo\nSecond plot that is far too long to fit."

    def test_heading_never_ends_the_text(self) -> None:
        kept = fit_paragraphs(Mono(), self.TEXT, 200, 4, headings=True)
        self.assertEqual(kept, ["One", "First plot here."])

    def test_off_by_default(self) -> None:
        kept = fit_paragraphs(Mono(), self.TEXT, 200, 4)
        self.assertEqual(kept, ["One", "First plot here.", "", "Two"])

    def test_whole_blocks_stay(self) -> None:
        kept = fit_paragraphs(Mono(), "One\nPlot.\n\nTwo\nPlot.", 200, 5, headings=True)
        self.assertEqual(kept, ["One", "Plot.", "", "Two", "Plot."])


if __name__ == "__main__":
    unittest.main()
