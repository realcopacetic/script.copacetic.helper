# author: realcopacetic

"""
Colour analysis of a picture: dominant and accent colours, colour families, the
palette's extremes and whether it has alpha. Used by processor.py.
"""

from operator import itemgetter

from PIL import Image, ImageStat

from resources.lib.art.color import RGB, luminance, rgb_to_hls, to_hex
from resources.lib.art.compose import chroma
from resources.lib.art.policy import ColorConfig
from resources.lib.shared import logger as log

Palette = tuple[list[RGB], list[tuple[int, int]]]


def has_alpha(image: Image.Image) -> bool:
    """
    Whether the image has transparency: an alpha band, or a transparency entry
    (a PNG's tRNS chunk, a GIF's transparent index) that Pillow makes alpha.

    :param image: Input PIL image (any mode).
    :return: True for an alpha band or any transparency entry.
    """
    return "A" in image.getbands() or "transparency" in image.info


class ColorAnalyzer:
    """
    Extracts an image's dominant and accent colours and its palette's extremes.
    """

    def __init__(self, cfg: ColorConfig):
        """
        Store config.

        :param cfg: Shared colour configuration.
        """
        self.cfg = cfg

    def colors(self, image: Image.Image) -> dict[str, str]:
        """
        Dominant and accent colours, and colour families, of the image's opaque pixels.

        :param image: Input PIL image (alpha kept).
        :return: {"dominant": hex, "accent": hex, "families": families()}.
        """
        im_small = self._sample_image(image)
        rgb_small = self._opaque_rgb(im_small)
        palette = None if rgb_small is None else self._quantize_palette(rgb_small)
        dominant = self.extract_dominant_color(palette)
        accent = self.extract_accent_color(im_small, palette, dominant_rgb=dominant)
        return {
            "dominant": to_hex(dominant),
            "accent": to_hex(accent),
            "families": self.families(palette),
        }

    def families(self, palette: Palette | None) -> list[list]:
        """
        The palette's colour families, biggest first: swatches with colour (no greys,
        near-blacks or near-whites) joined while their hues lie within family_hue.

        :param palette: _quantize_palette result; None if no opaque pixels.
        :return: [hex of the family's biggest swatch, share of opaque pixels] pairs.
        """
        if palette is None:
            return []
        swatches, counts = palette
        total, gap = sum(c for c, _ in counts), self.cfg.family_hue
        coloured = sorted(
            (rgb_to_hls(rgb)[0], c, rgb)
            for c, i in counts
            if chroma(rgb := swatches[i]) >= self.cfg.palette_chroma
        )
        groups = []
        for swatch in coloured:
            if groups and swatch[0] - groups[-1][-1][0] <= gap:
                groups[-1].append(swatch)
            else:
                groups.append([swatch])
        # The wheel closes: reds either side of hue 0 are one family.
        if len(groups) > 1 and groups[0][0][0] + 1 - groups[-1][-1][0] <= gap:
            groups[0] += groups.pop()
        families = [
            (sum(c for _, c, _ in group), max(group, key=itemgetter(1))[2])
            for group in groups
        ]
        return [
            [to_hex(rgb), round(count / total, 3)]
            for count, rgb in sorted(families, reverse=True)
        ]

    def extremes(self, image: Image.Image) -> list[str]:
        """
        Darkest and lightest colour of the image's adaptive palette.

        :param image: RGB image.
        :return: [darkest hex, lightest hex], by luminance.
        """
        swatches, counts = self._quantize_palette(self._sample_image(image))
        used = sorted((swatches[i] for _, i in counts), key=luminance)
        return [to_hex(used[0]), to_hex(used[-1])]

    @log.duration
    def extract_dominant_color(self, palette: Palette | None) -> RGB:
        """
        Dominant colour of the sample's adaptive palette; near-white/black
        swatches count only when truly dominant.

        :param palette: _quantize_palette result; None if no opaque pixels.
        :return: Dominant colour as (r, g, b).
        """
        if palette is None:
            return (0, 0, 0)
        swatches, counts = palette
        cfg = self.cfg
        total = sum(c for c, _ in counts) or 1

        def skipped(rgb: RGB) -> bool:
            """Near white or near black in every channel, as cfg skips them."""
            return (cfg.skip_whites and min(rgb) > cfg.near_white) or (
                cfg.skip_blacks and max(rgb) < cfg.near_black
            )

        filtered = [
            (c, idx)
            for c, idx in counts
            if not skipped(swatches[idx]) or c / total >= cfg.dominance_allow_threshold
        ]
        _, idx = max(filtered or counts, key=lambda t: t[0])
        return swatches[idx]

    @log.duration
    def extract_accent_color(
        self,
        im_small: Image.Image,
        palette: Palette | None,
        dominant_rgb: RGB,
    ) -> RGB:
        """
        Pick a secondary hue distinct from the dominant color.

        :param im_small: Downsampled image from _sample_image.
        :param palette: _quantize_palette result; None if no opaque pixels.
        :param dominant_rgb: The primary (dominant) RGB color.
        :return: Accent RGB tuple, or dominant_rgb when none stands out.
        """
        stat = ImageStat.Stat(im_small.convert("RGB"))
        if max((v**0.5 for v in stat.var)) < self.cfg.accent_stdev_floor:
            return dominant_rgb

        if palette is None:
            return dominant_rgb
        swatches, counts = palette
        count_map = {swatches[idx]: c for c, idx in counts if idx < len(swatches)}
        if not count_map:
            return dominant_rgb

        total = float(sum(count_map.values()) or 1)
        nearest = min(count_map, key=lambda c: self._rgb_dist(c, dominant_rgb))
        if count_map[nearest] / total >= self.cfg.accent_dom_share_cutoff:
            return dominant_rgb

        w = self.cfg.accent_weight
        min_dist = self.cfg.accent_min_dist
        freq_floor = float(self.cfg.accent_freq_floor)

        def score(rgb: RGB) -> float:
            f = count_map.get(rgb, 0) / total
            if f < freq_floor:
                return -1.0
            f = f**self.cfg.accent_freq_exponent
            s = self._saturation(rgb)
            d = self._rgb_dist(rgb, dominant_rgb) / 255.0
            return w["freq"] * f + w["sat"] * s + w["dist"] * d

        candidates = [
            c for c in count_map if self._rgb_dist(c, dominant_rgb) > min_dist
        ]
        return max(candidates or [dominant_rgb], key=score)

    def _sample_image(self, im: Image.Image) -> Image.Image:
        """
        Downsample image for fast palette and accent analysis.

        :param im: Input PIL image (any mode).
        :return: Downsampled image in RGB/RGBA mode.
        """
        if im.mode not in ("RGB", "RGBA"):
            im = im.convert("RGBA" if "A" in im.getbands() else "RGB")
        return im.resize((self.cfg.sample_size, self.cfg.sample_size), Image.BOX)

    def _opaque_rgb(self, im_small: Image.Image) -> Image.Image | None:
        """
        Filter to opaque pixels to avoid transparency skewing colour stats.

        :param im_small: Small RGB/RGBA image used for analysis.
        :return: RGB image of opaque pixels, or None if no opaque pixels.
        """
        if im_small.mode == "RGBA":
            rgb = im_small.convert("RGB")
            a = im_small.getchannel("A")
            thresh = self.cfg.alpha_opaque_min
            pixels = rgb.getdata()
            alphas = a.getdata()
            opaque = [p for p, av in zip(pixels, alphas) if av >= thresh]
            if not opaque:
                return None
            out = Image.new("RGB", (len(opaque), 1))
            out.putdata(opaque)
            return out
        return im_small.convert("RGB")

    def _quantize_palette(self, rgb_small: Image.Image) -> Palette:
        """
        Quantize to an adaptive palette and return swatches and counts.

        :param rgb_small: Small RGB image to quantize.
        :return: (swatches, counts) where counts are (count, palette_index).
        """
        pal = rgb_small.convert(
            "P", palette=Image.ADAPTIVE, colors=self.cfg.palette_size
        )
        palette = pal.getpalette()[: self.cfg.palette_size * 3]
        swatches = [tuple(palette[i : i + 3]) for i in range(0, len(palette), 3)]
        counts = pal.getcolors() or []
        return swatches, counts

    def _saturation(self, rgb: RGB) -> float:
        """
        Compute HLS saturation for an RGB colour.

        :param rgb: RGB tuple in 0-255 space.
        :return: Saturation component in 0-1.
        """
        return rgb_to_hls(rgb)[2]

    @staticmethod
    def _rgb_dist(a: RGB, b: RGB) -> float:
        """
        Compute Euclidean distance between two RGB colours.

        :param a: First RGB tuple in 0-255 space.
        :param b: Second RGB tuple in 0-255 space.
        :return: Euclidean distance in RGB space.
        """
        return sum((x - y) ** 2 for x, y in zip(a, b)) ** 0.5
