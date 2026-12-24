"""
Offline checks for the background slideshow's rests (resources/lib/art/slideshow.py),
Kodi's conditions read from the active windows: a due slide waits under each of Kodi's
full-screen windows (video, game, visualisation, picture slideshow) and the skin's
hold; new darken params redarken the shown slide under a visualisation, whose blur
shows, but wait under the other full-screen windows, which show no slide; the shown
slide rests as a window opens on it or full screen closes, unless one is asked for at
once; the splash saves the slide's own blur only when the skin's params ask and the
slide was blurred; a slide that comes ready during a profile switch isn't shown; a new
source with nothing in it clears the slide; an age tier hides what it can't place.
Run from the helper root: python tests/slideshow_offline.py
"""

import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, call, patch

from build_offline import HELPER, install_stubs

STAGE = Path(tempfile.mkdtemp())
install_stubs(HELPER, STAGE, STAGE, verbose=False)
sys.path.insert(0, str(HELPER))

from resources.lib.art import ratings, slideshow  # noqa: E402

WINDOWS = ("fullscreenvideo", "fullscreengame", "visualisation", "slideshow")
PARAMS = "Window(home).Property(slideshow_artwork_params)"


def evaluate(text: str, active: set, hold: bool) -> bool:
    """Read a condition of window tests, a hold test, !, +, | and [ ] as Kodi does."""
    text = re.sub(
        r"Window\.IsActive\((\w+)\)", lambda m: str(m[1] in active), text
    ).replace("!String.IsEmpty(Window(home).Property(slideshow_hold))", str(hold))
    text = text.replace("!", " not ").replace("+", " and ").replace("|", " or ")
    return eval(text.replace("[", "(").replace("]", ")"))


class Rests(unittest.TestCase):
    def setUp(self):
        self.active, self.hold = set(), False
        self.labels = {PARAMS: "darken=1"}
        with patch.object(slideshow, "ImageEditor"):
            self.show = slideshow.Slideshow()
        self.show._config, self.show.profile = Mock(return_value="global"), "global"
        self.show._advance, self.show._redarken = Mock(), Mock()
        for name, value in (
            ("condition", lambda text: evaluate(text, self.active, self.hold)),
            ("infolabel", lambda label: self.labels.get(label, "")),
        ):
            patcher = patch.object(slideshow, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_a_due_slide_shows_on_the_skin(self):
        self.show.tick()
        self.show._advance.assert_called_once_with("darken=1")

    def test_a_due_slide_waits_under_each_full_screen_window_and_a_hold(self):
        for window in WINDOWS:
            with self.subTest(window):
                self.active = {window}
                self.show.tick()
        self.active, self.hold = set(), True
        self.show.tick()
        self.show._advance.assert_not_called()

    def test_new_params_redarken_only_under_the_visualisation(self):
        self.show.next_slide_at = float("inf")  # not due
        self.show.shown, self.show.query = "fanart.jpg", "darken=0"
        for window in WINDOWS:
            with self.subTest(window):
                self.active = {window}
                self.show._redarken.reset_mock()
                self.show.tick()
                if window == "visualisation":
                    self.show._redarken.assert_called_once_with("darken=1")
                else:
                    self.show._redarken.assert_not_called()

    def _shown(self, query: str, due: float) -> None:
        """Have a slide on show, by ``query``, its next at ``due``."""
        self.show.shown, self.show.query = "fanart.jpg", query
        self.show.next_slide_at = due

    def test_a_window_opening_on_a_due_slide_lets_the_shown_one_rest(self):
        self._shown("darken=0", 100.0)
        with patch.object(slideshow.time, "monotonic", side_effect=[100.0, 104.9, 105]):
            self.show.tick()
            self.show._redarken.assert_called_once_with("darken=1")
            self.show.query = "darken=1"
            self.show.tick()
            self.show._advance.assert_not_called()
            self.show.tick()
        self.show._advance.assert_called_once_with("darken=1")

    def test_a_slide_overdue_under_full_screen_rests_once_it_closes(self):
        self._shown("darken=1", 100.0)
        self.active = {"visualisation"}
        with patch.object(
            slideshow.time, "monotonic", side_effect=[100, 200, 204, 205]
        ):
            self.show.tick()
            self.active = set()
            self.show.tick()
            self.show.tick()
            self.show._advance.assert_not_called()
            self.show.tick()
        self.show._advance.assert_called_once_with("darken=1")

    def test_a_long_interval_is_not_cut_short_by_a_rest(self):
        self._shown("darken=0", 160.0)
        with patch.object(slideshow.time, "monotonic", return_value=100.0):
            self.show.tick()
        self.assertEqual(self.show.next_slide_at, 160.0)

    def test_a_slide_asked_for_at_once_does_not_wait(self):
        self._shown("darken=0", 0.0)
        self.show.tick()
        self.show._advance.assert_called_once_with("darken=1")
        self._shown("darken=0", 100.0)
        self.show._config.return_value = "movies"
        with patch.object(slideshow.time, "monotonic", return_value=50.0):
            self.show.tick()
        self.assertEqual(self.show._advance.call_count, 2)


class Switching(unittest.TestCase):
    def test_a_slide_ready_mid_switch_is_not_shown(self):
        for switching, shown in (("true", 0), ("", 1)):
            with self.subTest(switching=switching):
                with patch.object(slideshow, "ImageEditor"):
                    show = slideshow.Slideshow()
                show._process, show._publish = Mock(return_value="slide"), Mock()
                show._config = Mock(return_value="global")
                show._interval, show.profile = Mock(return_value=10), "global"
                show._fanart_url = Mock(return_value="a.jpg")
                show.art, show.splash_due = [{"fanart": "a.jpg"}], False
                window = Mock(**{"getProperty.return_value": switching})
                with patch.object(slideshow, "home", return_value=window):
                    show._advance("")
                self.assertEqual(show._publish.call_count, shown)


class EmptySource(unittest.TestCase):
    def test_a_new_source_with_nothing_clears_the_slide(self):
        self.addCleanup(slideshow.clear_slides)
        slideshow.window_property("slideshow_fanart", value="old.jpg")
        with patch.object(slideshow, "ImageEditor"):
            show = slideshow.Slideshow()
        show.shown = "old.jpg"
        # Its path not picked yet.
        show._config = Mock(return_value=("custom", "", "", False))
        show._advance("")
        window = slideshow.home()
        self.assertEqual(window.getProperty("slideshow_fanart"), "")
        self.assertEqual(window.getProperty("slideshow_empty"), "true")
        self.assertIsNone(show.shown)


class Splash(unittest.TestCase):
    SLIDE = {"fanart": "fanart.jpg", "blur": "blurs/slide.png"}

    def test_the_slide_blur_only_when_the_skin_asks(self):
        own = "background_blur=true&splash_slide_blur=true"
        self.assertEqual(
            slideshow.Slideshow._splash_blur(self.SLIDE, own), "blurs/slide.png"
        )
        self.assertIsNone(
            slideshow.Slideshow._splash_blur(self.SLIDE, "background_blur=true")
        )

    def test_a_plain_slide_gets_the_default_blur(self):
        plain = {"fanart": "fanart.jpg", "blur": "fanart.jpg"}
        query = "background_plain=true&splash_slide_blur=true"
        self.assertIsNone(slideshow.Slideshow._splash_blur(plain, query))

    def test_save_splash_saves_a_given_blur_without_blurring(self):
        from resources.lib.art import splash

        processor = Mock()
        with (
            patch.object(splash, "place", return_value=None) as place,
            patch.object(splash.xbmc, "getInfoLabel", return_value="Kids"),
        ):
            self.assertTrue(
                splash.save_splash(processor, "fanart.jpg", "blurs/slide.png")
            )
        processor.assert_not_called()
        self.assertEqual(
            place.call_args_list,
            [
                call("blurs/slide.png", splash.SPLASH_BLUR),
                call("blurs/slide.png", f"{splash.PROFILE_SPLASHES}Kids.jpg"),
            ],
        )

    def test_save_splash_skips_a_profile_file_for_an_unsafe_name(self):
        from resources.lib.art import splash

        with (
            patch.object(splash, "place", return_value=True) as place,
            patch.object(splash, "refresh") as refresh,
            patch.object(splash.xbmc, "getInfoLabel", return_value="A/B"),
        ):
            self.assertTrue(splash.save_splash(Mock(), "fanart.jpg", "slide.png"))
        place.assert_called_once_with("slide.png", splash.SPLASH_BLUR)
        refresh.assert_called_once_with([splash.SPLASH_BLUR])


class Tiers(unittest.TestCase):
    """
    An age tier lets through only certificates it knows, however they're written; the
    strictest of several counts; unclear ones wait for the unrated switch; a tier the
    mapping lacks shows nothing; a new tier takes the slide and the splash away.
    """

    MAPPING = {
        "rating_systems": {
            "items": {"BBFC": ["U", "PG", "15", "18"], "FSK": ["6", "16"]},
            "tiers": {
                "children": ["U", "0"],
                "family": ["PG", "6"],
                "teens": ["15", "16", "PG-13"],
                "adults": ["18", "R", "NC-17"],
            },
        }
    }

    def ratings(self, tier, unrated=False, mapping=None):
        content = self.MAPPING if mapping is None else mapping
        with patch.object(ratings, "read_json", return_value=content):
            return ratings.Ratings(tier, unrated)

    def test_certificates_as_written(self):
        family = self.ratings("family")
        for text in ("PG", "Rated PG", "UK:PG", "uk:u", "FSK 6", "FSK-6", "DE:FSK 0"):
            self.assertTrue(family.allow(text), text)
        for text in ("16", "UK:15", "PG-13", "Rated R", "18+", "NC-17", "PG / 16"):
            self.assertFalse(family.allow(text), text)

    def test_unclear_ones_wait_for_the_switch(self):
        for text in ("", "NR", "Not Rated", "Banned", "PG / Btl", "PG for peril"):
            self.assertFalse(self.ratings("family").allow(text), text)
            self.assertTrue(self.ratings("family", unrated=True).allow(text), text)
        self.assertFalse(self.ratings("family", unrated=True).allow("Rated R for gore"))

    def test_the_last_tier_filters_nothing_and_an_unknown_one_everything(self):
        self.assertTrue(self.ratings("adults").everything)
        for broken in (self.ratings("tots", True), self.ratings("family", True, {})):
            self.assertFalse(broken.everything)
            self.assertFalse(broken.allow("U") or broken.allow(""))

    def test_a_rated_batch_holds_only_the_tier(self):
        with patch.object(slideshow, "ImageEditor"):
            show = slideshow.Slideshow()
        show.ratings = self.ratings("family")
        films = [{"movieid": 1, "mpaa": "PG"}, {"movieid": 2, "mpaa": "18"}]
        details = {"label": "One", "art": {"fanart": "1.jpg"}, "mpaa": "PG"}
        replies = [
            {"result": {"movies": films}},
            {"result": {"moviedetails": details}},
            {"result": {"moviedetails": details | {"mpaa": "18"}}},  # rated since
        ]
        with patch.object(slideshow, "json_call", side_effect=replies) as asked:
            show._fetch_library(["movies", "artists"])
            show._fetch_library(["movies", "artists"])
        self.assertEqual(show.art, [{"title": "One", "fanart": "1.jpg"}])
        self.assertEqual(asked.call_args.kwargs["params"]["movieid"], 1)

    def test_a_new_tier_takes_the_slide_and_splash_away(self):
        self.addCleanup(slideshow.clear_slides)
        for turn in (Mock(), Mock(side_effect=OSError)):  # nothing fits, or it fails
            slideshow.window_property("slideshow_blur", value="old.jpg")
            with patch.object(slideshow, "ImageEditor"):
                show = slideshow.Slideshow()
            show.profile, show.shown = ("global", "", "adults", False), "old.jpg"
            show._config = Mock(return_value=("global", "", "family", False))
            show._turn = turn
            with patch.object(slideshow, "drop_splash") as drop:
                try:
                    show._advance("")
                except OSError:
                    pass
            drop.assert_called_once_with()
            self.assertTrue(show.splash_due)
            self.assertEqual(slideshow.home().getProperty("slideshow_blur"), "")


if __name__ == "__main__":
    unittest.main()
