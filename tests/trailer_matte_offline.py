"""
Offline checks for a YouTube trailer's measured bars (service/matte.py) on real
still frames kept in fixtures/trailer_stills, and the zoom that reads them
(service/trailer.py TrailerZoomController._get_content_ar), Home's properties faked.
Needs Pillow. Run from the helper root: python tests/trailer_matte_offline.py
"""

import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

from build_offline import HELPER, install_stubs

STAGE = Path(tempfile.mkdtemp())
install_stubs(HELPER, STAGE, STAGE, verbose=False)
sys.path.insert(0, str(HELPER))
sys.modules["xbmcvfs"].mkdirs = lambda path: Path(path).mkdir(exist_ok=True) or 1

from resources.lib.service import matte, trailer  # noqa: E402
from resources.lib.shared.sqlite import ApiCacheHandler  # noqa: E402

STILLS = HELPER / "tests" / "fixtures" / "trailer_stills"
PROPERTY = "Window(home).Property("
JOKER = "plugin://plugin.video.youtube/play/?video_id=fiqqAI0e4Nc"


def stills(vid: str) -> list[bytes]:
    """A video's three kept stills, mq1 to mq3."""
    return [(STILLS / f"{vid}_mq{n}.jpg").read_bytes() for n in (1, 2, 3)]


def plain(width: int = 320, height: int = 180, rows: int = 0) -> bytes:
    """A grey still, black for rows at the top and bottom."""
    image = Image.new("L", (width, height), 128)
    image.paste(0, (0, 0, width, rows))
    image.paste(0, (0, height - rows, width, height))
    body = io.BytesIO()
    image.save(body, "JPEG")
    return body.getvalue()


class Faked(unittest.TestCase):
    """Home's properties in self.props, read by infolabel, set by window_property."""

    def setUp(self):
        self.props = {}
        for module in (matte, trailer):
            for name, value in (
                (
                    "infolabel",
                    lambda label: self.props.get(label[len(PROPERTY) : -1], ""),
                ),
                (
                    "window_property",
                    lambda key, value="": self.props.update({key: value}),
                ),
            ):
                patcher = mock.patch.object(module, name, value)
                patcher.start()
                self.addCleanup(patcher.stop)


class VideoIdTest(unittest.TestCase):
    def test_both_play_urls(self):
        for url in (
            JOKER,
            "plugin://plugin.video.youtube/?action=play_video&videoid=fiqqAI0e4Nc",
        ):
            with self.subTest(url=url):
                self.assertEqual(matte.video_id(url), "fiqqAI0e4Nc")

    def test_not_youtube(self):
        for url in (
            "/films/heat-trailer.mp4",
            "plugin://plugin.video.vimeo/play/?video_id=fiqqAI0e4Nc",
            "plugin://plugin.video.youtube/play/?video_id=short",
            "plugin://plugin.video.youtube/play/?playlist_id=PL0123456789",
        ):
            with self.subTest(url=url):
                self.assertEqual(matte.video_id(url), "")


class ShapeTest(unittest.TestCase):
    def shape(self, bodies: list[bytes]) -> float:
        return matte.matte_shape([matte.still_bars(body) for body in bodies])

    def test_real_stills(self):
        for vid, rows, shape in (
            # Joker: Folie à Deux: 17 rows each side in all three.
            ("fiqqAI0e4Nc", [17, 17, 17], 2.192),
            # Scope; mq2 a dark shot (53 top, 23 bottom), mq1 dark at both sides.
            ("mNd1gb19A-c", [23, 23, 23], 2.388),
            # 3 rows; mq3 a title card black above it only.
            ("E_sjoa8aHpc", [3, 3, 0], 1.839),
            # MaXXXine: titles in the top bar of mq1 and mq2 (8 rows), 23 elsewhere.
            ("qGxKjwAnn5I", [8, 8, 23], 2.388),
        ):
            with self.subTest(vid=vid):
                measured = [matte.still_bars(body) for body in stills(vid)]
                self.assertEqual([min(s.top, s.bottom) for s in measured], rows)
                self.assertEqual(matte.matte_shape(measured), shape)

    def test_no_bars_is_16x9(self):
        self.assertEqual(self.shape([plain()] * 3), 1.778)

    def test_two_must_agree(self):
        self.assertEqual(self.shape([plain(rows=17), plain(rows=30), plain()]), 0.0)
        # Within 2 rows they agree, at the thinner bars.
        self.assertEqual(self.shape([plain(rows=19), plain(rows=17), plain()]), 2.192)

    def test_black_and_impossible_stills_count_for_nothing(self):
        black = plain(rows=90)
        self.assertIsNone(matte.still_bars(black))
        title = plain(rows=60)  # a 5.3 strip of light on black
        self.assertEqual(self.shape([black, title, title, plain(rows=17)]), 0.0)


class MeasureTest(Faked):
    def setUp(self):
        super().setUp()
        db = str(Path(tempfile.mkdtemp(), "_lookup.db"))
        self.cache = ApiCacheHandler(db_path=db)
        self.fetched = []
        urls = (matte.STILL.format("fiqqAI0e4Nc", n) for n in (1, 2, 3))
        self.bodies = dict(zip(urls, stills("fiqqAI0e4Nc")))

        def fetch(url):
            self.fetched.append(url)
            return self.bodies.get(url)

        for name, value in (
            ("ApiCacheHandler", lambda: ApiCacheHandler(db_path=db)),
            ("_fetch", fetch),
        ):
            patcher = mock.patch.object(matte, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_measured_once_then_kept(self):
        self.props["trailer_request"] = JOKER
        matte.measure(JOKER)
        self.assertEqual(len(self.fetched), 3)
        self.assertEqual(self.props["trailer_matte_ar"], f"2.192|{JOKER}")
        self.props.clear()
        self.props["trailer_request"] = JOKER
        matte.measure(JOKER)
        self.assertEqual(len(self.fetched), 3)  # no download the second time
        self.assertEqual(self.props["trailer_matte_ar"], f"2.192|{JOKER}")

    def test_a_still_missing_is_not_kept(self):
        self.bodies.pop(matte.STILL.format("fiqqAI0e4Nc", 3))
        self.props["trailer_request"] = JOKER
        matte.measure(JOKER)
        # The two that came agree, so this play uses them; the next measures again.
        self.assertEqual(self.props["trailer_matte_ar"], f"2.192|{JOKER}")
        self.assertIsNone(self.cache.get("youtube:matte2:fiqqAI0e4Nc"))

    def test_an_unreadable_still_is_not_arrived(self):
        self.bodies[matte.STILL.format("fiqqAI0e4Nc", 3)] = b"<html>portal</html>"
        self.props["trailer_request"] = JOKER
        matte.measure(JOKER)
        self.assertEqual(self.props["trailer_matte_ar"], f"2.192|{JOKER}")
        self.assertIsNone(self.cache.get("youtube:matte2:fiqqAI0e4Nc"))

    def test_a_newer_request_gets_no_property(self):
        self.props["trailer_request"] = "/films/heat-trailer.mp4"
        matte.measure(JOKER)
        self.assertNotIn("trailer_matte_ar", self.props)
        self.assertEqual(self.cache.get("youtube:matte2:fiqqAI0e4Nc"), (2.192, True))

    def test_not_youtube_fetches_nothing(self):
        matte.measure("/films/heat-trailer.mp4")
        self.assertEqual(self.fetched, [])


class ContentArTest(Faked):
    """_get_content_ar's order; trailer DAR 1.78 (painted bars), source file 1.85."""

    def content_ar(self, dar: float = 1.78, **props: str) -> float:
        self.props |= {"trailer_request": JOKER, "trailer_source_ar": "1.85"} | props
        zoom = trailer.TrailerZoomController()
        with mock.patch.object(zoom, "_get_trailer_dar", lambda: dar):
            return zoom._get_content_ar()

    def test_measured_matte_beats_the_source(self):
        self.assertEqual(self.content_ar(trailer_matte_ar=f"2.192|{JOKER}"), 2.192)

    def test_measured_16x9_zooms_by_the_overscan_only(self):
        ar = self.content_ar(trailer_matte_ar=f"1.778|{JOKER}")
        zoom = trailer.TrailerZoomController()._compute_zoom(ar, 16 / 9)
        self.assertEqual(zoom, trailer.TrailerZoomController.OVERSCAN)

    def test_another_requests_matte_is_ignored(self):
        self.assertEqual(self.content_ar(trailer_matte_ar="2.192|/other.mp4"), 1.85)

    def test_the_trailers_own_shape_wins(self):
        self.assertEqual(
            self.content_ar(dar=2.4, trailer_matte_ar=f"2.192|{JOKER}"), 2.4
        )

    def test_another_requests_choice_is_ignored(self):
        self.assertEqual(self.content_ar(trailer_content_ar="2.4|/other.mp4"), 1.85)

    def test_chosen_once(self):
        self.assertEqual(self.content_ar(), 1.85)
        # A measure that lands after the zoom is set changes nothing for this play.
        self.assertEqual(self.content_ar(trailer_matte_ar=f"2.192|{JOKER}"), 1.85)


if __name__ == "__main__":
    unittest.main()
