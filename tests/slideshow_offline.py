"""
Offline checks for the background slideshow's rests (resources/lib/art/slideshow.py),
Kodi's conditions read from the active windows: a due slide waits under each of Kodi's
full-screen windows (video, game, visualisation, picture slideshow) and the skin's
hold; new darken params redarken the shown slide under a visualisation, whose blur
shows, but wait under the other full-screen windows, which show no slide; the shown
slide rests as a window opens on it or full screen closes, unless one is asked for at
once; a due slide also waits out the last second's keys and the skin's covered
condition; the splash saves the slide's own blur only when the skin's params ask and the
slide was blurred; an artist's logo is left out only when the skin's params ask; a slide
that comes ready during a profile switch isn't shown; a new source with nothing in it
clears the slide; an age limit hides what is rated older or not at all.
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

from resources.lib.art import slideshow  # noqa: E402
from resources.lib.service import kept  # noqa: E402

WINDOWS = ("fullscreenvideo", "fullscreengame", "visualisation", "slideshow")
PARAMS = "Window(home).Property(slideshow_artwork_params)"


def evaluate(text: str, active: set, hold: bool, idle: bool = True) -> bool:
    """Read a condition of window, hold and idle tests, !, +, | and [ ] as Kodi does."""
    text = re.sub(
        r"Window\.IsActive\((\w+)\)", lambda m: str(m[1] in active), text
    ).replace("!String.IsEmpty(Window(home).Property(slideshow_hold))", str(hold))
    text = text.replace("System.IdleTime(1)", str(idle))
    text = text.replace("!", " not ").replace("+", " and ").replace("|", " or ")
    return eval(text.replace("[", "(").replace("]", ")"))


class Rests(unittest.TestCase):
    def setUp(self):
        self.active, self.hold, self.idle = set(), False, True
        self.labels = {PARAMS: "darken=1"}
        with patch.object(slideshow, "ImageEditor"):
            self.show = slideshow.Slideshow()
        self.show.profile = ("global", "", None, False)
        self.show._config = Mock(return_value=self.show.profile)
        self.show._advance, self.show._redarken = Mock(), Mock()
        for name, value in (
            ("condition", self._evaluate),
            ("infolabel", lambda label: self.labels.get(label, "")),
        ):
            self.enterContext(patch.object(slideshow, name, value))

    def _evaluate(self, text: str) -> bool:
        """Read a condition by this test's windows, hold and idle time."""
        return evaluate(text, self.active, self.hold, self.idle)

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

    def test_a_ring_beside_the_polls_tick_redarkens_once(self):
        self._shown("darken=0", float("inf"))
        self.show._redarken = Mock(
            side_effect=lambda query: setattr(self.show, "query", query)
        )
        self.show.tick()  # the ring's
        self.show.tick()  # the poll's
        self.show._redarken.assert_called_once_with("darken=1")
        self.show._advance.assert_not_called()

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

    def test_a_slide_waits_for_a_pause_in_the_keys_and_while_covered(self):
        self._shown("darken=1", 100.0)
        self.labels["Window(home).Property(slideshow_covered)"] = (
            "Window.IsActive(rows)"
        )
        with patch.object(slideshow.time, "monotonic", side_effect=range(100, 300, 10)):
            self.idle = False
            self.show.tick()
            self.idle, self.active = True, {"rows"}
            self.show.tick()
            self.show._advance.assert_not_called()
            self.active = set()
            self.show.tick()
            self.show._advance.assert_not_called()  # the shown one rests first
            self.show.tick()
        self.show._advance.assert_called_once_with("darken=1")

    def test_a_slide_asked_for_at_once_does_not_wait_for_a_pause(self):
        self._shown("darken=1", 0.0)
        self.idle = False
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
        self.show._config.return_value = ("movies", "", None, False)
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
        show._config = Mock(return_value=("custom", "", None, False))
        show._advance("")
        window = slideshow.home()
        self.assertEqual(window.getProperty("slideshow_fanart"), "")
        self.assertEqual(window.getProperty("slideshow_empty"), "true")
        self.assertIsNone(show.shown)

    def test_a_kept_slide_waits_a_minute_for_a_late_source(self):
        self.addCleanup(slideshow.clear_slides)
        kept_slide = {
            "profile": ["custom", "smb://nas/", None, False],
            "query": "",
            "item": {"fanart": "old.jpg"},
            "fanart": "old.jpg",
        }
        window = slideshow.home()
        window.setProperty("slideshow_fanart", "old.jpg")
        clock = Mock(return_value=100.0)
        with (
            patch.object(slideshow, "ImageEditor"),
            patch.object(slideshow.time, "monotonic", clock),
            patch.object(slideshow.Slideshow, "_interval", return_value=5),
            patch.object(slideshow.Slideshow, "_fetch_custom"),
            patch.object(
                slideshow.Slideshow,
                "_config",
                return_value=("custom", "smb://nas/", None, False),
            ),
            patch.object(slideshow.xbmcvfs, "delete", create=True) as delete,
        ):
            show = slideshow.Slideshow(kept_slide)
            self.assertIn("old.jpg", show.seen)  # not the next one again
            for now, fanart in ((105, "old.jpg"), (164, "old.jpg"), (165, "")):
                with self.subTest(now):
                    clock.return_value = now
                    show._advance("")
                    self.assertEqual(window.getProperty("slideshow_fanart"), fanart)
        delete.assert_called_once_with(slideshow.KEPT)

    def test_a_long_interval_waits_no_longer_beside_a_kept_slide(self):
        with (
            patch.object(slideshow, "ImageEditor"),
            patch.object(slideshow.time, "monotonic", return_value=100.0),
            patch.object(slideshow.Slideshow, "_interval", return_value=300),
            patch.object(
                slideshow.Slideshow, "_config", return_value=("global", "", None, False)
            ),
            patch.object(slideshow.Slideshow, "_fetch_batch"),
        ):
            show = slideshow.Slideshow(
                {
                    "profile": ["global", "", None, False],
                    "query": "",
                    "item": {"fanart": "a"},
                    "fanart": "a",
                }
            )
            self.assertEqual(show.next_slide_at, 130.0)
            show._advance("")
        self.assertEqual(show.next_slide_at, 130.0)


class MusicLogos(unittest.TestCase):
    def _logo(self, item: dict, query: str) -> str | None:
        """The clearlogo an item's slide is published with."""
        with patch.object(slideshow, "ImageEditor"):
            show = slideshow.Slideshow()
        show.image_processor = lambda jobs, art_opts: {
            "background": "blur.png",
            "clearlogo": "logo.png" if "clearlogo" in jobs else None,
        }
        return show._process(item, "fanart.jpg", query)["clearlogo"]

    def test_only_music_loses_its_logo_and_only_when_the_skin_asks(self):
        off = "background_blur=true&music_clearlogo=false"
        for type, query, logo in (
            ("artist", off, None),
            ("album", off, None),
            ("movie", off, "logo.png"),
            ("tvshow", off, "logo.png"),
            ("artist", "background_blur=true", "logo.png"),
        ):
            with self.subTest(type=type, query=query):
                item = {"type": type, "clearlogo": "logo.jpg"}
                self.assertEqual(self._logo(item, query), logo)

    def test_library_and_path_items_carry_their_type(self):
        art = {"fanart": "fanart.jpg", "clearlogo": "logo.jpg"}
        with patch.object(slideshow, "ImageEditor"):
            show = slideshow.Slideshow()
        show.profile = ("global", "", None, False)
        answers = (
            {"artists": [{"label": "Stars", "art": art}]},
            {"files": [{"label": "Stars", "file": "a", "type": "artist", "art": art}]},
        )
        for fetch, source, answer in zip(
            (show._fetch_library, show._fetch_custom),
            (["artists"], "musicdb://artists/"),
            answers,
        ):
            with (
                self.subTest(source),
                patch.object(slideshow, "json_call", return_value={"result": answer}),
            ):
                show.art = []
                fetch(source)
                self.assertEqual(show.art[0]["type"], "artist")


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


class Kept(unittest.TestCase):
    """A slide kept at the end of one session shows at the start of the next."""

    def setUp(self):
        with patch.object(slideshow, "ImageEditor"):
            self.show = slideshow.Slideshow()
        self.show.profile = ("global", "", None, False)
        self.home = Mock()
        self.blur = STAGE / "blur.jpg"
        self.blur.touch()
        installs = tuple(str(STAGE / name) for name in ("skin.xml", "helper.xml"))
        for path in installs:
            Path(path).touch()
        for target, name, value in (
            (kept, "INSTALLS", installs),
            (kept, "KEPT", str(STAGE / "slide.json")),
            (slideshow, "KEPT", str(STAGE / "slide.json")),
            (slideshow, "BUILDER_CONFIG", {}),
            (kept, "Window", lambda window_id: self.home),
            (kept.xbmcvfs, "translatePath", str),
            (kept.xbmc, "getSkinDir", lambda: "skin"),
        ):
            self.enterContext(patch.object(target, name, value, create=True))
        (STAGE / "slide.json").unlink(missing_ok=True)
        slide = {"fanart": "f", "blur": str(self.blur), "title": "Film"}
        self.show._keep({"fanart": "f"}, "f", "darken=1", slide)

    def test_it_shows_with_its_blur_and_title(self):
        self.assertEqual(kept.show_kept()["query"], "darken=1")
        self.home.setProperty.assert_any_call("slideshow_blur", str(self.blur))
        self.home.setProperty.assert_any_call("slideshow_title_a", "Film")

    def test_an_install_a_lost_blur_or_a_damaged_file_shows_nothing(self):
        file = STAGE / "slide.json"
        text = file.read_text()
        for name, spoil in (
            ("damaged", lambda: file.write_text("[5]")),
            ("install", lambda: (STAGE / "skin.xml").write_text("new")),
            ("blur", lambda: self.blur.unlink()),
        ):
            with self.subTest(name):
                file.write_text(text)
                spoil()
                self.assertIsNone(kept.show_kept())
                shown = [c.args[0] for c in self.home.setProperty.call_args_list]
                self.assertEqual(shown, [])


class AgeLimit(unittest.TestCase):
    """What an age limit lets through, and what a new one takes away."""

    def _show(self, limit: int | None, unrated: bool = False) -> slideshow.Slideshow:
        with patch.object(slideshow, "ImageEditor"):
            show = slideshow.Slideshow()
        show.profile = ("global", "", limit, unrated)
        return show

    def test_the_oldest_age_a_rating_names_counts(self):
        for mpaa, limit, allowed in (
            ("Rated PG", 8, True),
            ("PG-13", 8, False),
            ("UK:15", 16, True),
            ("Rated R for gore", 16, False),
            ("DE:12 / UK:18", 16, False),
            ("Not Rated", 16, False),
            ("", 16, False),
            ("18", None, True),
        ):
            with self.subTest(mpaa=mpaa, limit=limit):
                self.assertEqual(self._show(limit)._allows(mpaa), allowed)
        self.assertTrue(self._show(8, unrated=True)._allows("Not Rated"))
        self.assertFalse(self._show(8, unrated=True)._allows("18"))

    def test_the_library_is_asked_for_its_own_ratings_within_the_limit(self):
        rated = {"movies": [{"mpaa": "PG"}, {"mpaa": "18"}, {"mpaa": ""}]}
        batch = {"movies": [{"label": "One", "art": {"fanart": "1.jpg"}}]}
        show, replies = self._show(8), [{"result": rated}, {"result": batch}, {}]
        with patch.object(slideshow, "json_call", side_effect=replies) as asked:
            show._fetch_library(["movies", "tvshows", "artists"])
        self.assertEqual([art["title"] for art in show.art], ["One"])
        rule = {"field": "mpaarating", "operator": "is", "value": "PG"}
        self.assertEqual(asked.call_args_list[1].kwargs["query_filter"], {"or": [rule]})
        self.assertEqual(asked.call_count, 3)  # no shows answered, no artists asked
        self.assertNotIn("tvshows", show.ratings)

    def test_a_path_lists_only_what_the_limit_allows(self):
        files = [
            {"label": mpaa, "file": "a", "type": "movie", "mpaa": mpaa, "art": art}
            for mpaa, art in (("U", {"fanart": "1"}), ("18", {"fanart": "2"}))
        ]
        show, reply = self._show(8), {"result": {"files": files}}
        with patch.object(slideshow, "json_call", return_value=reply):
            show._fetch_custom("special://profile/playlists/video/films.xsp")
        self.assertEqual([art["title"] for art in show.art], ["U"])

    def test_the_switch_asks_for_titles_with_no_rating_by_a_rule_of_their_own(self):
        rated = {"movies": [{"mpaa": "PG"}, {"mpaa": ""}]}
        show = self._show(8, unrated=True)
        with patch.object(
            slideshow, "json_call", side_effect=[{"result": rated}, {}]
        ) as asked:
            show._fetch_library(["movies"])
        rules = asked.call_args.kwargs["query_filter"]["or"]
        self.assertEqual({rule["value"] for rule in rules}, {"PG", ""})

    def test_a_new_limit_drops_the_saved_pictures_even_while_held(self):
        show = self._show(None)
        show._paused = Mock(return_value=True)
        with (
            patch.object(slideshow, "drop_splash") as drop,
            patch.object(slideshow.xbmcvfs, "delete", create=True) as delete,
        ):
            for source, limit, drops in (
                ("global", None, 0),
                ("movies", None, 0),
                ("movies", 8, 1),
                ("movies", 8, 1),
            ):
                with self.subTest(source=source, limit=limit):
                    show.unkept = show.kept_for = "old"
                    show._config = Mock(return_value=(source, "", limit, False))
                    show.tick()
                    self.assertEqual(
                        (drop.call_count, delete.call_count), (drops, drops)
                    )
        self.assertTrue(show.splash_due)

    def test_a_source_the_limit_empties_is_not_asked_every_interval(self):
        self.addCleanup(slideshow.clear_slides)
        for limit, wait in ((None, 5), (8, 60)):
            show = self._show(limit)
            show.profile = ("custom", "smb://nas/", limit, False)
            show._config = Mock(return_value=show.profile)
            with (
                self.subTest(limit=limit),
                patch.object(show, "_fetch_batch"),
                patch.object(show, "_interval", return_value=5),
                patch.object(slideshow.time, "monotonic", return_value=100.0),
            ):
                show._advance("")
                self.assertEqual(show.next_slide_at, 100.0 + wait)


if __name__ == "__main__":
    unittest.main()
