"""
Offline checks for the skin's trailer zoom ladder (service/trailer.py ladder_steps and
TrailerZoomController with trailer_zoom ladder), Home's properties faked: the smallest
coarse x fine product at or above the zoom, none at 1.0 or less, kept for full screen.
Run from the helper root: python tests/trailer_ladder_offline.py
"""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from build_offline import HELPER, install_stubs

STAGE = Path(tempfile.mkdtemp())
install_stubs(HELPER, STAGE, STAGE, verbose=False)
sys.path.insert(0, str(HELPER))

from resources.lib.service import trailer  # noqa: E402

PROPERTY = "Window(home).Property("


class StepsTest(unittest.TestCase):
    def test_rounds_up(self):
        for zoom, steps in (
            (1.001, (100, 101)),
            (1.04, (100, 104)),
            (1.081, (109, 100)),
            (1.09, (109, 100)),
            (1.091, (109, 101)),
            (1.398, (136, 103)),  # 2.39:1 in a 16:9 berth, with the overscan
        ):
            with self.subTest(zoom=zoom):
                self.assertEqual(trailer.ladder_steps(zoom), steps)

    def test_never_below_and_within_one_percent(self):
        for wanted in range(10001, 14689):
            zoom = wanted / 10000
            coarse, fine = trailer.ladder_steps(zoom)
            product = coarse * fine / 10000
            with self.subTest(zoom=zoom):
                self.assertGreaterEqual(product, zoom)
                self.assertLess(product / zoom, 1.01)

    def test_none_at_or_below_one(self):
        for zoom in (0.0, 0.8, 1.0):
            with self.subTest(zoom=zoom):
                self.assertEqual(trailer.ladder_steps(zoom), (100, 100))

    def test_past_the_top_takes_the_largest(self):
        self.assertEqual(trailer.ladder_steps(1.62), (136, 108))


class ControllerTest(unittest.TestCase):
    """Home's properties in self.props; the view modes set, in self.modes."""

    def zoom(self, content_ar: float = 2.39, fullscreen: bool = False, **props: str):
        self.props |= {"trailer_viewport": "16x9"} | props
        controller = trailer.TrailerZoomController()
        with mock.patch.object(controller, "_get_content_ar", lambda: content_ar):
            with mock.patch.object(controller, "_get_source_ar", lambda: content_ar):
                controller.apply_zoom_if_needed(fullscreen=fullscreen)

    def setUp(self):
        self.props, self.modes = {}, []
        for name, value in (
            ("infolabel", lambda label: self.props.get(label[len(PROPERTY) : -1], "")),
            ("window_property", lambda key, value="": self.props.update({key: value})),
            (
                "json_call",
                lambda method, params, parent: self.modes.append(params["viewmode"]),
            ),
        ):
            patcher = mock.patch.object(trailer, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_ladder_publishes_steps_and_a_normal_view(self):
        self.zoom(trailer_zoom="ladder")
        self.assertEqual(self.props["trailer_zoom_coarse"], "136")
        self.assertEqual(self.props["trailer_zoom_fine"], "103")
        self.assertEqual(self.modes, ["normal"])

    def test_an_off_step_is_cleared(self):
        self.zoom(content_ar=1.85, trailer_zoom="ladder")  # zoom 1.082
        self.assertEqual(self.props["trailer_zoom_coarse"], "109")
        self.assertEqual(self.props["trailer_zoom_fine"], "")

    def test_no_viewport_no_steps(self):
        self.zoom(trailer_zoom="ladder", trailer_viewport="")
        self.assertEqual(self.props["trailer_zoom_coarse"], "")
        self.assertEqual(self.props["trailer_zoom_fine"], "")

    def test_fullscreen_keeps_the_steps_for_the_return(self):
        self.zoom(trailer_zoom="ladder")
        self.zoom(fullscreen=True)
        self.assertEqual(self.props["trailer_zoom_coarse"], "136")
        self.assertEqual(self.modes, ["normal", "normal"])
        self.zoom()
        self.assertEqual(self.props["trailer_zoom_fine"], "103")

    def test_without_ladder_kodi_zooms(self):
        self.zoom()
        self.assertEqual(self.modes, [{"zoom": 1.398}])
        self.assertNotIn("trailer_zoom_coarse", self.props)


if __name__ == "__main__":
    unittest.main()
