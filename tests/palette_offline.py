"""
Offline checks for the palette and the darken that carries it (art/compose.py,
ImageEditor._compose), on synthetic measurements: a logo with colour gets a lighter,
softer secondary of its own hue, a white one none; the darken is the art's alone
either way; without palette_ratio the palette darkens at the ratio, as before; with it
palette_darken is the accent's floor, the larger of the darken and the accent's need at
its own ratio (the logo's when it has colour, else the art's primary; neutral art with
a white logo leaves it the darken), uncapped by darken_max as before. The logo's
colour is its biggest colour family apart in hue from the art's colours (a synthetic
8-swatch palette of Spider-Man: Brand New Day's logo: navy on its red and gold keyart,
red on blue or neutral art), else its biggest; a speck never wins.
Run from the helper root: python tests/palette_offline.py
"""

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

from build_offline import HELPER, install_stubs

STAGE = Path(tempfile.mkdtemp())
install_stubs(HELPER, STAGE, STAGE, verbose=False)
sys.path.insert(0, str(HELPER))

from resources.lib.art import compose, policy  # noqa: E402
from resources.lib.art.color import from_hex, luminance, to_hex  # noqa: E402
from resources.lib.art.editor import ImageEditor  # noqa: E402
from resources.lib.art.opts import ArtOpts  # noqa: E402

CFG = policy.ColorConfig()
GHOSTED = CFG.element_overlay_color
ZONES = [{"art": [0.04, 0.6], "blur": [0.05, 0.22]}]  # the blur reads 0.05-0.22
RED, BLUE, GREY = "ffc81e1e", "ff1e50c8", "ff808080"
PARAMS = {
    "background_url": "fanart.jpg",
    "background_darken": "true",
    "background_darken_surface": "blur",
    "background_ratio": "5",
    "background_palette": "true",
}


def serve(art: str, logo: str | None, **params: str) -> dict:
    """
    Compose one background (accent ``art``) under a logo of colour ``logo``.

    :param art: The art's accent and dominant colour, hex.
    :param logo: The clearlogo's dominant colour, hex, or None for no logo.
    :return: The background's composed record.
    """
    measure = {"zones": ZONES, "accent": art, "dominant": art, "band": []}
    records = {"background": {"measure": json.dumps(measure)}}
    if logo:
        records["clearlogo"] = {"measure": json.dumps({"dominant": logo})}
    args = PARAMS | {f"background_{k}": v for k, v in params.items()}
    art_opts = {t: ArtOpts.from_params(args, t) for t in records}
    editor = ImageEditor.__new__(ImageEditor)
    editor.cfg = CFG
    editor._compose(records, art_opts, {})
    return records["background"]


def need(color: str, ratio: float) -> int:
    """The % black the blur needs for ``color`` at ``ratio``."""
    return compose.darken(ZONES, [(color, ratio)], "blur")


class Palette(unittest.TestCase):
    """The logo's secondary, and the accent's floor beside the page's darken."""

    def test_logo_secondary(self) -> None:
        got = serve(BLUE, RED)
        primary, secondary = compose.tones(from_hex(RED), CFG)
        self.assertEqual(got["palette_logo"], primary)
        self.assertEqual(got["palette_logo_secondary"], secondary)
        self.assertGreater(luminance(from_hex(secondary)), luminance(from_hex(primary)))
        self.assertNotIn("palette_logo_secondary", serve(BLUE, GHOSTED))

    def test_without_palette_ratio(self) -> None:
        got = serve(BLUE, RED)
        self.assertEqual(got["darken"], need(GHOSTED, 5))
        self.assertEqual(got["palette_logo_darken"], need(got["palette_logo"], 5))

    def test_logo_leads(self) -> None:
        got = serve(BLUE, RED, palette_ratio="3")
        logo = need(got["palette_logo"], 3)
        self.assertEqual(got["palette_logo_darken"], logo)
        self.assertGreater(logo, need(GHOSTED, 5))  # the accent at 3:1 needs more here
        self.assertEqual(got["darken"], need(GHOSTED, 5))
        self.assertEqual(got["palette_darken"], logo)

    def test_art_leads(self) -> None:
        got = serve(BLUE, GHOSTED, palette_ratio="3")
        art = need(got["palette_primary"], 3)
        self.assertGreater(art, need(GHOSTED, 5))
        self.assertEqual(got["darken"], need(GHOSTED, 5))
        self.assertEqual(got["palette_darken"], art)

    def test_neutral(self) -> None:
        got = serve(GREY, None, palette_ratio="3")
        self.assertEqual(got["palette_primary"], GHOSTED)
        self.assertEqual(got["palette_darken"], need(GHOSTED, 5))
        logo = serve(GREY, RED, palette_ratio="3")  # neutral art: the logo still leads
        self.assertEqual(logo["palette_darken"], logo["palette_logo_darken"])

    def test_strong(self) -> None:
        art = {"zones": ZONES, "accent": BLUE, "dominant": GREY}
        strong = lambda **m: compose.palette(  # noqa: E731
            art | m, None, "blur", 3, 0, CFG
        ).get("palette_strong")
        self.assertAlmostEqual(
            luminance(from_hex(strong())), CFG.strong_luminance, places=2
        )
        r, g, b = from_hex(strong())
        self.assertGreater(b, max(r, g))
        # neutral art: its biggest colour family, unless that is a speck
        self.assertIsNone(strong(accent=GREY))
        self.assertIsNone(strong(accent=GREY, families=[[RED, 0.04]]))
        r, g, b = from_hex(strong(accent=GREY, families=[[RED, 0.05]]))
        self.assertGreater(r, max(g, b))

    def test_floor(self) -> None:
        got = serve(BLUE, RED, palette_ratio="3", darken_max="10")
        self.assertEqual(got["darken"], 10)
        self.assertGreater(got["palette_darken"], 10)  # never below it
        low = serve(
            BLUE, RED, palette_ratio="1"
        )  # an accent needing less than the page
        self.assertEqual(low["palette_darken"], need(GHOSTED, 5))

    def test_opt_in(self) -> None:
        self.assertIsNone(ArtOpts.from_params(PARAMS, "background").palette_ratio)
        args = PARAMS | {"background_palette_ratio": "3"}
        self.assertEqual(ArtOpts.from_params(args, "background").palette_ratio, 3.0)


# Spider-Man: Brand New Day's logo as 8 swatches (count per 1000 opaque pixels): a
# shaded red split four ways, a flat navy edging, black, white and a grey.
SHADED_RED, NAVY = (232, 0, 1), (19, 38, 98)
LOGO_PALETTE = (
    [SHADED_RED, (170, 12, 20), (110, 6, 12), (250, 70, 60), NAVY]
    + [(6, 6, 8), (250, 250, 250), (120, 120, 124)],
    [(155, 0), (130, 1), (90, 2), (75, 3), (172, 4), (200, 5), (100, 6), (78, 7)],
)
# The keyart's red suit and warm gold, a blue art, and a neutral one.
KEYART, BLUE_ART, GREY_ART = (
    ((200, 30, 30), (190, 140, 60)),
    ((30, 60, 200),) * 2,
    ((128, 128, 128),) * 2,
)


def logo_measure() -> dict:
    """The logo's measurement as the analyser keeps it, from LOGO_PALETTE."""
    from resources.lib.art.analyzer import ColorAnalyzer

    analyzer = ColorAnalyzer(CFG)
    dominant = analyzer.extract_dominant_color(LOGO_PALETTE)
    return {"dominant": to_hex(dominant), "families": analyzer.families(LOGO_PALETTE)}


@unittest.skipUnless(importlib.util.find_spec("PIL"), "the analyser needs Pillow")
class LogoColor(unittest.TestCase):
    """The logo's colour family apart from the art's colours (tracker row 44, C)."""

    def test_families(self) -> None:
        measure = logo_measure()
        # the old pick: the biggest single swatch, the navy edging
        self.assertEqual(measure["dominant"], to_hex(NAVY))
        # the reds join across hue 0 into one family of 45%; no grey, black or white
        self.assertEqual(
            measure["families"], [[to_hex(SHADED_RED), 0.45], [to_hex(NAVY), 0.172]]
        )

    def test_apart_from_the_art(self) -> None:
        measure = logo_measure()
        pick = lambda art: compose.logo_color(measure, art, CFG)  # noqa: E731
        self.assertEqual(pick(KEYART), NAVY)  # red and gold art: blue, on purpose
        self.assertEqual(pick(BLUE_ART), SHADED_RED)  # blue art: the reds
        self.assertEqual(pick(GREY_ART), SHADED_RED)  # neutral art: the biggest
        # none far enough: the biggest family
        self.assertEqual(pick(((200, 30, 30), (30, 60, 200))), SHADED_RED)

    def test_a_speck_never_wins(self) -> None:
        measure = {
            "dominant": to_hex(SHADED_RED),
            "families": [[to_hex(SHADED_RED), 0.9], [to_hex((20, 160, 40)), 0.03]],
        }
        self.assertEqual(compose.logo_color(measure, KEYART, CFG), SHADED_RED)

    def test_a_speck_alone_colours_nothing(self) -> None:
        # a white, grey or black logo whose only colour is under the floor: no logo
        # colour, as with the dominant alone before families
        for dominant, speck in (
            ("fff5f5f5", (200, 30, 30)),  # white, a red dot of 3%
            ("ff808080", (30, 80, 200)),  # grey, a blue edge of 4%
        ):
            with self.subTest(dominant=dominant):
                measure = {"dominant": dominant, "families": [[to_hex(speck), 0.04]]}
                self.assertEqual(
                    compose.logo_color(measure, KEYART, CFG), from_hex(dominant)
                )
                art = {"zones": ZONES, "accent": RED, "dominant": RED}
                got = compose.palette(art, measure, "blur", 3, 0, CFG)
                self.assertNotIn("palette_logo", got)
        # an emblem of the floor or more still colours it
        emblem = {"dominant": "fff5f5f5", "families": [[to_hex(NAVY), 0.05]]}
        self.assertEqual(compose.logo_color(emblem, KEYART, CFG), NAVY)

    def test_kept_without_families(self) -> None:
        # a measurement kept with no families reads as its dominant
        self.assertEqual(
            compose.logo_color({"dominant": to_hex(NAVY)}, BLUE_ART, CFG), NAVY
        )
        grey = {"dominant": "ff808080", "families": []}  # a white or grey logo
        self.assertEqual(compose.logo_color(grey, KEYART, CFG), (128, 128, 128))
        self.assertNotIn(
            "palette_logo",
            compose.palette(
                {"zones": ZONES, "accent": RED, "dominant": RED},
                grey,
                "blur",
                3,
                0,
                CFG,
            ),
        )

    def test_composed(self) -> None:
        # through the editor's compose pass: the stars take the navy's tones
        measure = {"zones": ZONES, "band": []} | {
            key: to_hex(rgb) for key, rgb in zip(("accent", "dominant"), KEYART)
        }
        records = {
            "background": {"measure": json.dumps(measure)},
            "clearlogo": {"measure": json.dumps(logo_measure())},
        }
        art_opts = {t: ArtOpts.from_params(PARAMS, t) for t in records}
        editor = ImageEditor.__new__(ImageEditor)
        editor.cfg = CFG
        editor._compose(records, art_opts, {})
        self.assertEqual(
            records["background"]["palette_logo"],
            compose.tones(NAVY, CFG)[0],
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
