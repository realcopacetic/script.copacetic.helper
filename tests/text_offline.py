"""
Offline checks for the text image (art/text.py TextRenderer, shared/text.py
gui_scale): the scale from the GUI height, a 1x image drawn 2x and shrunk, a 2x image
drawn 1:1, both reporting the same height in skin pixels, cached apart and from cache.
Needs Pillow and the skin's fonts.
Run from the helper root: python tests/text_offline.py [../skin.copacetic2]
"""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from build_offline import HELPER, install_stubs

SKIN = Path(sys.argv.pop(1) if len(sys.argv) > 1 else HELPER.parent / "skin.copacetic2")
FONT = str(SKIN.resolve() / "fonts" / "Onest-SemiBold.ttf")
STAGE = Path(tempfile.mkdtemp())
install_stubs(HELPER, STAGE, STAGE, verbose=False)


xbmcvfs = sys.modules["xbmcvfs"]
translate = xbmcvfs.translatePath
xbmcvfs.translatePath = lambda path: path if path.startswith("/") else translate(path)
xbmcvfs.mkdirs = lambda path: os.makedirs(path, exist_ok=True) or True
sys.path.insert(0, str(HELPER))

from PIL import Image, ImageFont  # noqa: E402

from resources.lib.art.text import TextRenderer  # noqa: E402
from resources.lib.shared import text, typewriter  # noqa: E402

PLOT = (
    "When a young boy vanishes, a small town uncovers a mystery involving secret "
    "experiments, terrifying supernatural forces and one strange little girl."
)


class GuiScaleTest(unittest.TestCase):
    def scale(self, height: str) -> int:
        with mock.patch.object(text, "infolabel", lambda label: height):
            return text.gui_scale()

    def test_rounds_up_from_the_skin_height(self):
        self.assertEqual([self.scale(h) for h in ("720", "1080")], [1, 1])
        self.assertEqual([self.scale(h) for h in ("1440", "2160")], [2, 2])

    def test_no_height_is_1x(self):
        self.assertEqual(self.scale(""), 1)


@unittest.skipUnless(os.path.exists(FONT), f"no skin font at {FONT}: give the skin")
class RenderTest(unittest.TestCase):
    def render(self, scale: int) -> tuple[str, int]:
        return TextRenderer().render(
            text=PLOT,
            font_path=FONT,
            font_size=46,
            box_width=1280,
            max_height=580,
            line_height=1.1,
            letter_spacing=-1.5,
            scale=scale,
        )

    def test_2x_image_is_twice_the_box_at_the_same_skin_height(self):
        path_1x, height_1x = self.render(1)
        path_2x, height_2x = self.render(2)
        self.assertNotEqual(path_1x, path_2x)
        with Image.open(path_1x) as im_1x, Image.open(path_2x) as im_2x:
            self.assertEqual(im_1x.width, 1280)
            self.assertEqual(im_2x.width, 2560)
            self.assertEqual(height_1x, im_1x.height)
            self.assertEqual(height_2x, -(-im_2x.height // 2))
        self.assertLessEqual(abs(height_1x - height_2x), 1)

    def test_cache_hit_reports_skin_pixels(self):
        self.assertEqual(self.render(2), self.render(2))


@unittest.skipUnless(os.path.exists(FONT), f"no skin font at {FONT}: give the skin")
class TypewriterFitTest(unittest.TestCase):
    """typewriter._fit: a label cut to its lines, the box narrowed to the widest."""

    def fit(self, label: str, width: int = 480) -> tuple[str, int]:
        data = Path(FONT).read_bytes()
        face = ImageFont.truetype(FONT, text.units_per_em(data), layout_engine=0)
        metric = text.KodiMetric(face, 30, 1.0, 1.0)
        with mock.patch.object(typewriter, "skin_metric", lambda name: metric):
            return typewriter._fit(label, "description_l", width, 1)

    def test_a_short_label_keeps_its_text_in_a_narrower_box(self):
        label, width = self.fit("The Odyssey \u2022\u00a02026")
        self.assertEqual(label, "The Odyssey \u2022\u00a02026")
        self.assertLess(width, 480)

    def test_a_long_label_ends_in_an_ellipsis_within_the_box(self):
        label, width = self.fit(PLOT)
        self.assertTrue(label.endswith(text.DEFAULT_ELLIPSIS))
        self.assertLessEqual(width, 480)

    def test_a_tagged_label_stays_whole_in_the_whole_box(self):
        label, width = self.fit(f"[B]{PLOT}[/B]")
        self.assertEqual((label, width), (f"[B]{PLOT}[/B]", 480))

    def test_a_label_with_no_words_stays_as_it_is(self):
        self.assertEqual(self.fit(" "), (" ", 480))


if __name__ == "__main__":
    unittest.main(verbosity=2)
