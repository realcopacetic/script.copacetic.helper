"""
Offline checks for skip segments (resources/lib/service/segments.py): chapter starts
from Player.Chapters, TheIntroDB's times snapped to chapter marks (another cut only
on marks), the tick pattern, named chapters taking over on entry, and what is
published as the playhead moves; whose ids TheIntroDB is asked by (a library item's,
an add-on film's own), on a thread whose answer lands on a later tick. Infolabels are a dict; nothing reaches the network.
Run from the helper root: python tests/segments_offline.py
"""

import sys
import tempfile
import unittest
from pathlib import Path
from threading import Event
from unittest.mock import patch

from build_offline import HELPER, install_stubs

STAGE = Path(tempfile.mkdtemp())
install_stubs(HELPER, STAGE, STAGE, verbose=False)
sys.modules["xbmc"].Monitor = None  # imported by apis/cache; never called here
sys.path.insert(0, str(HELPER))

from resources.lib.service import segments  # noqa: E402

LENGTH = 3480.0  # a 58 minute episode


def chapters(*starts: float, first_at_zero: bool = True) -> dict[str, str]:
    """Player.Chapters and ChapterCount as Kodi builds them from chapter starts."""
    marks = [s * 100 / LENGTH for s in starts]
    pairs, last = [], 0.0
    for mark in marks:
        pairs += [f"{last:.5f}", f"{mark:.5f}"]
        last = mark
    count = len(starts) + first_at_zero if starts else 0
    return {"Player.Chapters": ",".join(pairs), "Player.ChapterCount": f"{count:02}"}


class SegmentsTest(unittest.TestCase):
    def setUp(self):
        self.labels, self.props = {"Player.Chapter": "01"}, {}
        for target, name, value in (
            (segments, "infolabel", lambda key: self.labels.get(key, "")),
            (segments, "window_property", self.prop),
        ):
            patcher = patch.object(segments, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def prop(self, key, value=""):
        if value:
            self.props[key] = value
        else:
            self.props.pop(key, None)

    def play(self, found=None, *starts, now=0.0, **labels):
        self.props.clear()  # the service clears them before each video
        self.labels |= chapters(*starts) | labels
        self.segments = segments.Segments(found or {}, LENGTH)
        self.segments.tick(now)
        return self.props

    def test_duplicate_and_zero_marks_keep_their_numbers(self):
        self.labels |= chapters(300, 300, 600) | {"Player.ChapterCount": "05"}
        self.assertEqual(segments.chapter_starts(LENGTH), [0.0, 0.0, 300, 300, 600])

    def test_chapter_starts(self):
        self.labels |= chapters(40, 70.5, 3300)
        starts = segments.chapter_starts(LENGTH)
        self.assertEqual(len(starts), 4)
        self.assertEqual(starts[0], 0.0)
        self.assertAlmostEqual(starts[2], 70.5, places=1)
        self.labels |= chapters(40, 3300, first_at_zero=False)
        self.assertEqual(len(segments.chapter_starts(LENGTH)), 2)
        self.labels |= {"Player.Chapters": "", "Player.ChapterCount": "00"}
        self.assertEqual(segments.chapter_starts(LENGTH), [])

    def test_theintrodb_snaps_to_marks(self):
        found = {
            "intro": [[61000, 92000]],
            "credits": [[3301500, None]],
            "duration": 3480000,
        }
        props = self.play(found, 60, 90, 3300)
        self.assertEqual(
            props,
            {
                "player_skip_kind": "intro",
                "player_skip_start": "61",  # Kodi rounds Player.Time(secs)
                "player_skip_end": "90",
                "player_skip_seek": props["player_skip_seek"],
                "player_credits": "3301",
            },
        )
        self.assertAlmostEqual(float(props["player_skip_seek"]), 90, places=1)

    def test_theintrodb_off_marks(self):
        props = self.play({"recap": [[0, 45000]], "intro": [[300000, 330000]]})
        self.assertEqual(props["player_skip_kind"], "recap")
        self.segments.tick(46)
        self.assertEqual(self.props["player_skip_kind"], "intro")
        self.assertEqual(self.props["player_skip_seek"], "330.000")
        self.segments.tick(331)
        self.assertNotIn("player_skip_kind", self.props)

    def test_leaving_a_span_rearms_its_button(self):
        self.play({"intro": [[300000, 330000]]}, now=301)
        self.props["player_skip_dismissed"] = "301"  # the skin, on a key in the intro
        self.segments.tick(320)
        self.assertEqual(self.props["player_skip_dismissed"], "301")  # still in it
        self.segments.tick(330.5)  # skipped to its end
        self.assertNotIn("player_skip_dismissed", self.props)
        self.segments.tick(310)  # a seek back into it
        self.props["player_skip_dismissed"] = "301"  # dismissed again
        self.segments.tick(311)
        self.segments.tick(10)  # a seek back to the start
        self.assertNotIn("player_skip_dismissed", self.props)
        self.props["player_skip_dismissed"] = "301"
        self.segments.tick(11)  # before it, not yet entered: nothing to re-arm
        self.assertEqual(self.props["player_skip_dismissed"], "301")

    def test_a_seek_back_within_an_intro_at_0_rearms_it(self):
        self.play({"intro": [[0, 60000]]}, now=1)
        self.props["player_skip_dismissed"] = "1"
        self.segments.tick(2.6)
        self.segments.tick(2.4)  # under a second back: jitter, not a seek
        self.segments.tick(20)
        self.assertEqual(self.props["player_skip_dismissed"], "1")
        self.segments.tick(0)  # a seek, or a chapter back, to the start: still in it
        self.assertNotIn("player_skip_dismissed", self.props)

    def test_credits_before_a_preview_run_to_the_end(self):
        found = {"credits": [[3300000, 3420000]], "preview": [[3420000, None]]}
        self.assertEqual(self.play(found), {"player_credits": "3301"})

    def test_another_cut_needs_marks(self):
        other = {"intro": [[61000, 92000]], "duration": 3000000}
        self.assertEqual(self.play(other), {})
        self.assertEqual(self.play(other, 60, 90)["player_skip_end"], "90")

    def test_a_films_longer_tail_is_the_same_cut(self):  # Mario: 2:52 after credits
        tail = {"intro": [[61000, 92000]], "duration": 3383000}  # file 2.9 % longer
        self.assertEqual(self.play(tail), {})  # an episode: a longer recap or ident
        self.segments = segments.Segments(tail, LENGTH, segments.TAIL)
        self.segments.tick(0)
        self.assertEqual(self.props.get("player_skip_end"), "92")
        short = {"intro": [[61000, 92000]], "duration": 3577000}  # file 2.7 % shorter
        self.segments = segments.Segments(short, LENGTH, segments.TAIL)
        self.props.clear()
        self.segments.tick(0)
        self.assertEqual(self.props, {})
        segments.Segments(tail, 0.0, segments.TAIL).tick(0)  # length not known yet

    def test_pattern(self):
        props = self.play({}, 300, 360, 3300)
        self.assertEqual(props["player_skip_kind"], "intro")
        self.assertEqual(props["player_credits"], "3301")
        for starts in ((300, 360, 1500, 3300), (300, 900, 3300), (300, 3300, 3400)):
            self.assertEqual(self.play({}, *starts), {})  # even, wide or doubled
        self.assertEqual(self.play({}, 3300), {"player_credits": "3301"})

    def test_named_chapter_takes_over(self):
        found = {"intro": [[100000, 130000]]}
        self.play(found, 95, 125, 1700, 3300)
        self.assertEqual(self.props["player_skip_start"], "101")
        self.labels |= {"Player.Chapter": "02", "Player.ChapterName": "Opening"}
        self.segments.tick(96)
        self.assertEqual(self.props["player_skip_start"], "96")
        self.labels |= {"Player.Chapter": "05", "Player.ChapterName": "Ending"}
        self.segments.tick(3301)
        self.assertEqual(self.props, {"player_credits": "3301"})
        self.labels |= {"Player.Chapter": "03", "Player.ChapterName": "Prologue"}
        self.segments.tick(200)  # a cold open names nothing
        self.assertEqual(self.props, {"player_credits": "3301"})

    def test_named_credits_keep_an_earlier_credits_start(self):
        self.play({"credits": [[1300000, None]]}, 1380)
        self.labels |= {"Player.Chapter": "02", "Player.ChapterName": "Preview"}
        self.segments.tick(1380)  # Play next's card, opened at 1301, stays open
        self.assertEqual(self.props["player_credits"], "1301")

    def test_named_chapter_keeps_an_earlier_start(self):
        self.play({"intro": [[100000, 130000]]}, 120, 150, 3300)
        self.labels |= {"Player.Chapter": "02", "Player.ChapterName": "Intro"}
        self.segments.tick(121)  # a button dismissed at 100 stays dismissed
        self.assertEqual(self.props["player_skip_start"], "101")
        self.assertEqual(self.props["player_skip_end"], "150")

    def test_a_films_credits_around_its_scenes(self):  # mid- and post-credits
        found = {
            "credits": [[6000000, 6300000], [6420000, 6900000], [6960000, None]],
            "duration": 7200000,
        }
        self.segments = segments.Segments(found, 7200)
        self.segments.tick(0)
        self.assertEqual(self.props["player_skip_seek"], "6300.000")
        self.assertEqual(self.props["player_credits"], "6961")  # nothing for a film
        self.segments.tick(6301)
        self.assertEqual(self.props["player_skip_start"], "6421")
        self.assertEqual(self.props["player_skip_end"], "6900")

    def test_short_and_chapterless(self):
        self.assertEqual(self.play({}), {})
        self.assertEqual(self.segments.starts, [])


class Lookup(unittest.TestCase):
    def setUp(self):
        for target, name, value in (
            (segments, "condition", lambda text: True),
            (segments.theintrodb, "enabled", lambda: True),
            (segments.theintrodb, "segments", self.ask),
            (segments, "library_details", lambda *a: {"uniqueid": {"tmdb": "9"}}),
        ):
            patcher = patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.asked, self.answering = [], Event()

    def ask(self, ids, duration_ms, season, episode):
        self.asked.append(ids)
        self.answering.wait(5)
        return {"intro": [[60000, 90000]]}

    def lookup(self, *args, **kwargs):
        """The video's segments, once their lookup's thread has ended."""
        self.answering.set()
        found = segments.lookup(lambda: False, *args, **kwargs)
        if found.fetch:
            found.fetch.join(5)
        return found

    def test_an_add_on_film_is_asked_by_its_own_ids(self):
        self.lookup(LENGTH, "movie", 0, ids={"tmdb": "603"})
        self.assertEqual(self.asked, [{"tmdb": "603"}])

    def test_a_library_film_by_the_library_s(self):
        self.lookup(LENGTH, "movie", 7, ids={"tmdb": "603"})
        self.assertEqual(self.asked, [{"tmdb": "9"}])

    def test_a_library_film_with_no_id(self):
        with patch.object(segments, "library_details", lambda *a: {"movieid": 7}):
            self.lookup(LENGTH, "movie", 7)
        self.assertEqual(self.asked, [{}])

    def test_no_ids_asks_nothing(self):
        self.lookup(LENGTH, "movie", 0, ids={})
        self.lookup(LENGTH, "movie", 0)
        self.assertEqual(self.asked, [])

    def test_the_answer_lands_on_a_later_tick(self):
        props = {}
        with (
            patch.object(segments, "infolabel", lambda key: ""),
            patch.object(
                segments,
                "window_property",
                lambda k, value="": props.update({k: value}),
            ),
        ):
            args = LENGTH, "movie", 0, None, None, {"tmdb": "603"}
            playing = segments.lookup(lambda: False, *args)
            again = segments.lookup(lambda: False, *args)
            playing.tick(1)  # TheIntroDB hasn't answered: nothing waits, nothing shows
            self.assertEqual(props, {})
            self.answering.set()
            playing.fetch.join(5)
            playing.tick(2)
        self.assertEqual(props["player_skip_kind"], "intro")
        self.assertIsNone(playing.fetch)
        self.assertEqual(len(self.asked), 1)  # the same video again joins its lookup
        self.assertIsNotNone(again.fetch)

    def test_kodi_exiting_asks_nothing(self):
        found = segments.lookup(lambda: True, LENGTH, "movie", 0, ids={"tmdb": "603"})
        self.assertFalse(found.fetch.is_alive())
        self.assertEqual(self.asked, [])


if __name__ == "__main__":
    unittest.main()
