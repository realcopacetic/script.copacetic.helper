# author: realcopacetic

"""
Compose maths: the second pass over prepared art, run once per serve from each
art's measurement and never cached. No PIL, so a cached serve never imports it.
"""

import math
from typing import Any

from resources.lib.art import policy
from resources.lib.art.color import (
    RGB,
    contrast,
    from_hex,
    hls_to_rgb,
    luminance,
    rgb_to_hls,
    to_hex,
)

# fadediffuse multiplies encoded colour: keeping k of it keeps about k^2.2 light.
GAMMA = 2.2


def solve_darken(lt: float, zone: list[float], ratio: float) -> int:
    """
    Least % black over a zone for an element of luminance lt to read at ratio;
    0 when no floor can carry it, or the zone already does, darker or brighter.

    :param lt: Element luminance, 0-1.
    :param zone: [lo, hi], luminance of the zone's darkest and brightest 10 %.
    :param ratio: Contrast target.
    :return: % black, 0-100, rounded up so the ratio holds.
    """
    lo, hi = zone
    floor = (lt + 0.05) / ratio - 0.05
    if floor < 0 or hi <= floor or lo >= (lt + 0.05) * ratio - 0.05:
        return 0
    return math.ceil(100 * (1 - (floor / hi) ** (1 / GAMMA)))


def darken(zones: list[dict], sources: list[tuple[str, float]], surface: str) -> int:
    """
    The largest of each rect's least darken: one value carries every zone.

    :param zones: The measurement's zones, in rect order.
    :param sources: (element colour hex, contrast target) per rect; the last repeats.
    :param surface: "art" or "blur"; an art with no blur measures the art.
    :return: % black, 0-100.
    """
    pad = sources[-1:] * (len(zones) - len(sources))
    return max(
        solve_darken(luminance(from_hex(color)), zone.get(surface, zone["art"]), ratio)
        for zone, (color, ratio) in zip(zones, sources + pad)
    )


def element(
    zones: list[dict], colors: tuple[str, ...], ratio: float
) -> tuple[int, str]:
    """
    Step for an element on art, and its colour (the candidate whose worst ratio
    over both ends of every zone is best): 1 nothing, 2 the blur band, 3 a pull.

    :param zones: The measurement's zones, in rect order.
    :param colors: Candidate element colours, hex.
    :param ratio: Contrast target.
    :return: (step, colour); step 3's colour is decided from the histogram later.
    """
    lums = {c: luminance(from_hex(c)) for c in colors}

    def best(surface: str) -> tuple[str, float]:
        worst = {
            c: min(contrast(lt, end) for zone in zones for end in zone[surface])
            for c, lt in lums.items()
        }
        color = max(worst, key=worst.get)
        return color, worst[color]

    color, worst = best("art")
    busy = any(contrast(*zone["art"]) >= ratio for zone in zones)
    if (worst >= ratio and not busy) or "blur" not in zones[0]:
        return 1, color
    color, worst = best("blur")
    return (2 if worst >= ratio else 3), color


def tint(color: str, band: list[str]) -> str:
    """
    The band palette's end a candidate pulls toward: whichever contrasts more
    with it (the darkest under light text, the lightest under dark).

    :param color: Candidate element colour, hex.
    :param band: The band palette's [darkest, lightest], hex.
    :return: Tint, hex.
    """
    lt = luminance(from_hex(color))
    return max(band, key=lambda c: contrast(lt, luminance(from_hex(c))))


def chroma(rgb: RGB) -> float:
    """
    HLS chroma: saturation scaled by distance from black and white.

    :param rgb: (r, g, b) in 0-255.
    :return: Chroma, 0-1.
    """
    _, l, s = rgb_to_hls(rgb)
    return s * (1 - abs(2 * l - 1))


def at_luminance(rgb: RGB, target: float, saturation: float = 1.0) -> str:
    """
    The colour's hue at a relative luminance, by bisection on HLS lightness
    (luminance rises with it).

    :param rgb: (r, g, b) in 0-255.
    :param target: Relative luminance, 0-1.
    :param saturation: Share of the colour's saturation kept.
    :return: Hex colour.
    """
    h, _, s = rgb_to_hls(rgb)
    lo, hi = 0.0, 1.0
    for _ in range(16):
        mid = (lo + hi) / 2
        lo, hi = (
            (mid, hi)
            if luminance(hls_to_rgb((h, mid, s * saturation))) < target
            else (lo, mid)
        )
    return to_hex(hls_to_rgb((h, (lo + hi) / 2, s * saturation)))


def tones(rgb: RGB, cfg: policy.ColorConfig) -> tuple[str, str]:
    """
    The colour's hue at the palette's luminance, and its lighter, softer secondary.

    :param rgb: (r, g, b) in 0-255.
    :param cfg: Colour configuration (palette luminance and secondary).
    :return: (primary, secondary), hex.
    """
    return at_luminance(rgb, cfg.palette_luminance), at_luminance(
        rgb, cfg.palette_secondary_luminance, cfg.palette_secondary_saturation
    )


def hue_gap(a: float, b: float) -> float:
    """Distance between two hues round the colour wheel, in turns (0-0.5)."""
    gap = abs(a - b) % 1
    return min(gap, 1 - gap)


def logo_color(
    logo: dict[str, Any], art: tuple[RGB, ...], cfg: policy.ColorConfig
) -> RGB:
    """
    The logo's colour beside an art: of its colour families of logo_family_floor or
    more, the biggest whose hue is logo_hue_apart from each of the art's colours, else
    the biggest; with none, its dominant.

    :param logo: The clearlogo's measurement: dominant, and families biggest first.
    :param art: The art's colours; neutral ones don't count.
    :param cfg: Colour configuration (palette chroma, family floor, hue apart).
    :return: (r, g, b).
    """
    floor = cfg.logo_family_floor
    # No family of the floor (a speck, or none kept): the logo's dominant alone.
    families = [f for f in logo.get("families", []) if f[1] >= floor] or [
        [logo["dominant"], 1.0]
    ]
    hues = [rgb_to_hls(rgb)[0] for rgb in art if chroma(rgb) >= cfg.palette_chroma]

    def apart(family: list) -> bool:
        hue = rgb_to_hls(from_hex(family[0]))[0]
        return all(hue_gap(hue, other) >= cfg.logo_hue_apart for other in hues)

    return from_hex(next(filter(apart, families), families[0])[0])


def strong_color(
    base: RGB, families: list[list], cfg: policy.ColorConfig
) -> str | None:
    """
    The base's hue, vivid, for light drawn behind a blur, which washes colour out: a
    neutral base gives way to the biggest colour family of logo_family_floor or more.

    :param base: The art's accent or dominant colour, 0-255.
    :param families: The measurement's colour families, biggest first.
    :param cfg: Colour configuration (palette chroma, family floor, strong tone).
    :return: Hex colour, or None for art with no colour.
    """
    if chroma(base) < cfg.palette_chroma:
        if not families or families[0][1] < cfg.logo_family_floor:
            return None
        base = from_hex(families[0][0])
    vivid = hls_to_rgb((rgb_to_hls(base)[0], 0.5, cfg.strong_saturation))
    return at_luminance(vivid, cfg.strong_luminance)


def palette(
    measure: dict[str, Any],
    logo: dict[str, Any] | None,
    surface: str,
    ratio: float,
    general: int,
    cfg: policy.ColorConfig,
) -> dict[str, Any]:
    """
    Colours at a fixed luminance in the art's hue (accent when it has colour,
    else dominant) and the logo's (logo_color), each with the % black its floor needs.

    :param measure: The art's measurement: colours and zones.
    :param logo: The clearlogo's measurement, or None.
    :param surface: The surface the skin darkens, "art" or "blur".
    :param ratio: Contrast target.
    :param general: The art's general darken, for a neutral base.
    :param cfg: Colour configuration (palette luminance and chroma).
    :return: palette_* fields; a neutral base gives the element colour, no secondary,
        and palette_strong only from a colour family.
    """
    zones = measure["zones"]
    accent, dominant = from_hex(measure["accent"]), from_hex(measure["dominant"])
    base = accent if chroma(accent) >= cfg.palette_chroma else dominant
    if chroma(base) < cfg.palette_chroma:
        out = {
            "palette_primary": cfg.element_overlay_color,
            "palette_darken": general,
        }
    else:
        primary, secondary = tones(base, cfg)
        out = {
            "palette_primary": primary,
            "palette_secondary": secondary,
            "palette_darken": darken(zones, [(primary, ratio)], surface),
        }
    if strong := strong_color(base, measure.get("families", []), cfg):
        out["palette_strong"] = strong
    rgb = logo and logo_color(logo, (accent, dominant), cfg)
    if rgb and chroma(rgb) >= cfg.palette_chroma:
        primary, secondary = tones(rgb, cfg)
        out["palette_logo"] = primary
        out["palette_logo_secondary"] = secondary
        out["palette_logo_darken"] = darken(zones, [(primary, ratio)], surface)
    return out
