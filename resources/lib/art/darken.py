# author: realcopacetic

"""
Darken measurement and the per-pixel band: luminance, the fade ramp, and the pull and
lift tables an element's step 3 bakes into its blur. Used by processor.py.
"""

from functools import reduce
from math import ceil, sqrt
from operator import mul
from typing import Any, Callable

from PIL import Image, ImageChops, ImageFilter

from resources.lib.art.color import W, encode, from_hex, linear, luminance
from resources.lib.art.opts import ArtOpts, DarkenOpts
from resources.lib.shared.text import KodiMetric, load_font, skin_font, wrap_text

Rect = tuple[int, int, int, int]
Box = tuple[int, int, int, int]

LIN = [round(255 * linear(v / 255)) for v in range(256)]
# Maps alpha to a paste mask: any alpha shows.
SHOWN = [0] + [255] * 255
# The ramp's sampling step, in px.
RAMP_STEP = 4
# The band's superellipse: between an ellipse (2) and a rectangle (large).
POWER = 2.5
# Smoothstep of 1 - r, indexed by r squared in 1024 steps.
EASE = bytes(
    round(255 * t * t * (3 - 2 * t)) for t in (1 - sqrt(i / 1023) for i in range(1024))
)


def luminance_image(image: Image.Image) -> Image.Image:
    """
    8-bit linear luminance of an RGB image: a point table, then a weighted convert.

    :param image: RGB image.
    :return: "L" image of linear luminance, 0-255.
    """
    return image.point(LIN * 3).convert("L", (*W, 0))


def overshoot(box: Box) -> float:
    """
    How far past the middle of each side the superellipse through the box's corners
    reaches, the same on all four sides: where the band's solid core ends.

    :param box: Box (x0, y0, x1, y1).
    :return: Distance, px.
    """
    hw, hh = (box[2] - box[0]) / 2, (box[3] - box[1]) / 2
    lo, hi = 0.0, hw + hh
    # Bisection works because the corner's term falls as the distance grows.
    for _ in range(24):
        e = (lo + hi) / 2
        if (hw / (hw + e)) ** POWER + (hh / (hh + e)) ** POWER > 1:
            lo = e
        else:
            hi = e
    return hi


def ramp(size: tuple[int, int], box: Box, margin: int, inset: int = 0) -> Image.Image:
    """
    Smoothstep mask: full inside the superellipse through the box's corners, falling to
    0 on one reaching `margin` px further each side, along rays from the box's centre;
    `inset` runs the inner curve's right half through corners that far inside the box,
    so that fade is gentler.

    :param size: Mask size (w, h).
    :param box: Box (x0, y0, x1, y1) at full strength.
    :param margin: Fade length past the inner curve at the middle of each side, px.
    :param inset: How far inside the box's right corners the right-hand fade starts, px.
    :return: Mode "L" mask.
    """
    w, h = size
    x0, y0, x1, y1 = box
    # Pixel i spans i - 0.5 to i + 0.5.
    cx, cy = (x0 + x1 - 1) / 2, (y0 + y1 - 1) / 2
    e = overshoot(box)
    a, b = (x1 - x0) / 2 + e, (y1 - y0) / 2 + e
    root = 1 / POWER
    # The right half runs through the inset corners, where the solid paste ends, so the
    # fade starts there; no inset keeps a exactly, which the formula meets only roughly.
    corner = (1 - ((y1 - y0) / 2 / b) ** POWER) ** root
    right = max(1.0, ((x1 - x0) / 2 - inset) / corner) if inset else a
    # Sampled every RAMP_STEP px, as the fade is smooth.
    cols, rows = (ceil(v / RAMP_STEP) for v in size)

    # Where each sample lands at full size.
    def centres(v: int, k: int) -> list[float]:
        return [(i + 0.5) * v / k - 0.5 for i in range(k)]

    ys = [abs(y - cy) for y in centres(h, rows)]
    downs = [((d / b) ** POWER, (d / (b + margin)) ** POWER) for d in ys]

    def column(x: float) -> bytearray:
        dx = abs(x - cx)
        inner = (dx / (a if x < cx else right)) ** POWER
        outer = (dx / (a + margin)) ** POWER
        out = bytearray()
        for di, do in downs:
            if (r := (inner + di) ** root) <= 1:
                out.append(255)
                continue
            s = (outer + do) ** root
            # Where the sample lies on its ray: 0 on the inner curve, 1 on the outer.
            u = s * (r - 1) / (r - s)
            out.append(EASE[min(1023, int(1023 * u * u))])
        return out

    small = Image.frombytes("L", (rows, cols), b"".join(map(column, centres(w, cols))))
    mask = small.transpose(Image.TRANSPOSE).resize(size, Image.BILINEAR)
    # Solid up to the fade's start, however it was sampled.
    mask.paste(255, (x0, y0, max(x0 + 1, x1 - inset), y1))
    return mask


def pull_table(text: str, tint: str, ratio: float, margin: float) -> list[int]:
    """
    Per linear luminance 0-255, the pull toward tint (0-255) that makes a grey of
    that luminance read under text at ratio; 255 when even the tint can't carry it.

    :param text: Element colour, hex.
    :param tint: Colour pulled toward, hex.
    :param ratio: Contrast target.
    :param margin: Tolerance on the limits for 8-bit rounding and the grey model.
    :return: 256 pull values.
    """
    lt = luminance(from_hex(text))
    lo = ((lt + 0.05) / ratio - 0.05) * (1 - margin)
    hi = (ratio * (lt + 0.05) - 0.05) * (1 + margin)
    te = [c / 255 for c in from_hex(tint)]

    def reads(lum: float) -> bool:
        return lum <= lo or lum >= hi

    def mix(ge: float, a: float) -> float:
        return sum(w * linear(ge * (1 - a) + t * a) for w, t in zip(W, te))

    table = []
    for v in range(256):
        ge, a0, a1 = encode(v / 255), 0.0, 1.0
        if reads(v / 255):
            a1 = 0.0
        # Bisection works because luminance is monotonic in the pull.
        elif reads(mix(ge, 1.0)):
            for _ in range(8):
                mid = (a0 + a1) / 2
                a0, a1 = (a0, mid) if reads(mix(ge, mid)) else (mid, a1)
        table.append(round(a1 * 255))
    return table


def lift_table(text: str, ratio: float, margin: float) -> list[int]:
    """
    Per linear luminance 0-255, the amount to add to R, G and B that makes a grey of
    that luminance read under dark text at ratio. Adding keeps each pixel's hue and
    chroma, so a lifted colour stays itself, only lighter.

    :param text: Element colour, hex.
    :param ratio: Contrast target.
    :param margin: Tolerance on the limit for 8-bit rounding and the grey model.
    :return: 256 amounts, 0-255.
    """
    hi = (ratio * (luminance(from_hex(text)) + 0.05) - 0.05) * (1 + margin)
    floor = encode(min(hi, 1.0))
    return [max(0, ceil(255 * (floor - encode(v / 255)))) for v in range(256)]


def band_tables(
    text: str, tint: str, ratio: float, margin: float
) -> tuple[bool, list[int], list[float]]:
    """
    How a band carries text: lift under text darker than its tint, else pull toward
    the tint; with each table's change to a grey, in levels, to compare candidates.

    :param text: Element colour, hex.
    :param tint: The band palette end the candidate faces, hex.
    :param ratio: Contrast target.
    :param margin: Tolerance on the limits.
    :return: (lifts, table to apply, change per luminance).
    """
    lt = luminance(from_hex(tint))
    if lt > luminance(from_hex(text)):
        table = lift_table(text, ratio, margin)
        return True, table, table
    table = pull_table(text, tint, ratio, margin)
    t = 255 * encode(lt)
    change = [
        a * max(0.0, 255 * encode(v / 255) - t) / 255 for v, a in enumerate(table)
    ]
    return False, table, change


class ColorDarken:
    """
    Measure artwork for compose (each rect's extremes on the art and on its blur)
    and build the per-pixel band, step 3 of an element on art.
    """

    def __init__(self, color_analyzer: object) -> None:
        """
        Initialise with shared ColorAnalyzer utilities.

        :param color_analyzer: Analyzer instance providing colour helpers.
        """
        self.color = color_analyzer

    def measure(
        self, raw: Image.Image, blur: Image.Image | None, opts: DarkenOpts
    ) -> dict[str, Any]:
        """
        Darkest and brightest 10 % of each rect on the raw art and on the blur, and
        the band palette: the blur from the rects' top down.

        :param raw: Art flattened on the matte, cover-scaled to the blur's width.
        :param blur: The blur, RGB, or None when the art isn't blurred.
        :param opts: Darken options carrying rects, frame and label.
        :return: {"zones": [{"art": [lo, hi], "blur": [lo, hi]}], "band"}.
        """
        rects = self._clamp_rects_to_labels(opts)
        zones = [
            {"art": self._extremes(raw, box)}
            for box in self.boxes(raw.size, rects, opts.frame)
        ]
        measure = {"zones": zones}
        if blur:
            blur = self._at_frame(blur, opts.frame)
            boxes = self.boxes(blur.size, rects, opts.frame)
            for zone, box in zip(zones, boxes):
                zone["blur"] = self._extremes(blur, box)
            top = min(box[1] for box in boxes)
            measure["band"] = self.color.extremes(
                blur.crop((0, top, blur.width, blur.height))
            )
        return measure

    def band(
        self,
        blur: Image.Image,
        opts: ArtOpts,
        tints: dict[str, str],
        check: Callable[[], None],
    ) -> tuple[str | None, Image.Image]:
        """
        The band behind the element, at the frame's size: the blur (step 2) or its
        changed copy (step 3, with tints) over the label-clamped rects, its alpha
        falling to 0 over the feather; clear elsewhere.

        :param blur: The band's blur, RGB.
        :param opts: ArtOpts carrying rects, frame, label, ratio, feather and inset.
        :param tints: Tint (hex) per candidate element colour (hex); empty at step 2.
        :param check: Raises to stop a band no longer wanted; called between stages.
        :return: (chosen element colour, None without tints; the RGBA band).
        """
        frame = opts.darken.frame
        blur = self._at_frame(blur, frame)
        k, _, _ = self._cover(blur.size, frame)
        # At least 1, as ramp divides by it.
        m = max(1, round(opts.band_feather / k))
        bands = self.boxes(blur.size, self._clamp_rects_to_labels(opts.darken), frame)
        # The core past the box, the fade and one clear sample: ramp's edge rows are 0.
        pads = [ceil(overshoot(b)) + m + RAMP_STEP for b in bands]
        x0, y0 = (max(0, min(b[i] - p for b, p in zip(bands, pads))) for i in (0, 1))
        x1 = min(blur.width, max(b[2] + p for b, p in zip(bands, pads)))
        y1 = min(blur.height, max(b[3] + p for b, p in zip(bands, pads)))
        # The band and its fade: all the band touches.
        area = blur.crop((x0, y0, x1, y1))

        def local(boxes: list[Box]) -> list[Box]:
            return [(a - x0, b - y0, c - x0, d - y0) for a, b, c, d in boxes]

        text = None
        # The change's fade starts inside the label's end, so it is gentler there.
        if tints:
            inset = round(opts.band_inset / k)
            text, area = self._change(
                area, local(bands), m, inset, opts.ratio, tints, check
            )
        alpha = reduce(
            ImageChops.lighter, (ramp(area.size, b, m) for b in local(bands))
        )
        area.putalpha(alpha)
        # Black wherever the band is clear, which keeps the PNG small.
        out = Image.new("RGBA", blur.size)
        out.paste(area, (x0, y0), alpha.point(SHOWN))
        return text, out

    def _change(
        self,
        area: Image.Image,
        boxes: list[Box],
        margin: int,
        inset: int,
        ratio: float,
        tints: dict[str, str],
        check: Callable[[], None],
    ) -> tuple[str, Image.Image]:
        """
        The candidate whose band changes the boxes least, from their luminance
        histogram, and its copy of the area: clashing pixels lifted (dark text) or
        pulled toward its tint (light text), fading out over the margin.

        :param area: The blur under the band, RGB.
        :param boxes: The label-clamped rects, in the area's pixels.
        :param margin: Fade length outside the boxes, px.
        :param inset: How far inside the first box (the label's) the right fade starts.
        :param ratio: Contrast target.
        :param tints: Tint (hex) per candidate element colour (hex).
        :param check: Raises to stop a band no longer wanted; called between stages.
        :return: (chosen element colour, changed copy of the area).
        """
        hist = [
            sum(n)
            for n in zip(*(luminance_image(area.crop(b)).histogram() for b in boxes))
        ]
        tables = {
            c: band_tables(c, t, ratio, self.color.cfg.band_tolerance)
            for c, t in tints.items()
        }
        text = min(tables, key=lambda c: sum(map(mul, hist, tables[c][2])))
        check()
        lifts, table, _ = tables[text]
        label, *others = boxes
        fade = reduce(
            ImageChops.lighter,
            (ramp(area.size, box, margin) for box in others),
            ramp(area.size, label, margin, inset),
        )

        def need(image: Image.Image) -> Image.Image:
            return (
                luminance_image(image)
                .reduce(2)
                .point(table)
                .filter(ImageFilter.MaxFilter(3))
                .resize(area.size, Image.BILINEAR)
                .filter(ImageFilter.GaussianBlur(2))
            )

        # Repeated, as a channel that clips at white lifts less than a grey.
        if lifts:
            lifted = area
            for _ in range(4):
                check()
                if not (amount := need(lifted)).getbbox():
                    break
                lifted = ImageChops.add(lifted, Image.merge("RGB", [amount] * 3))
            return text, Image.composite(lifted, area, fade)
        tint = Image.new("RGB", area.size, "#" + tints[text][2:])
        return text, Image.composite(tint, area, ImageChops.multiply(need(area), fade))

    def _frame(self, frame: str | None) -> tuple[int, int]:
        """
        The size of the space the skin gives the art, which the rects are measured in.

        :param frame: Frame size "w,h"; None is the default frame.
        :return: (w, h) in frame px.
        """
        return tuple(map(int, frame.split(","))) if frame else self.color.cfg.bg_frame

    def _at_frame(self, blur: Image.Image, frame: str | None) -> Image.Image:
        """
        A framed blur, made small, at its frame's size, as the band and its rects work
        in frame px; a blur with no frame stays as it is.

        :param blur: The blur, RGB.
        :param frame: Frame size "w,h", or None.
        :return: The blur the band and the measurement read.
        """
        return blur.resize(self._frame(frame), Image.BILINEAR) if frame else blur

    def _cover(
        self, size: tuple[int, int], frame: str | None
    ) -> tuple[float, float, float]:
        """
        How Kodi's scale aspect ratio draws an image over the frame: frame px per
        image px, and the image's overhang each side, in frame px.

        :param size: Image size (w, h).
        :param frame: Frame size "w,h"; None is the default frame.
        :return: (k, ox, oy).
        """
        fw, fh = self._frame(frame)
        iw, ih = size
        k = max(fw / iw, fh / ih)
        return k, (iw * k - fw) / 2, (ih * k - fh) / 2

    def rects(self, opts: DarkenOpts) -> list[Rect]:
        """
        The rects as the skin passes them; no rects is the whole frame.

        :param opts: Darken options carrying rects and frame.
        :return: (x, y, w, h) rects in frame coordinates.
        """
        return self.parse_overlay_rects(opts.rects) or [
            (0, 0, *self._frame(opts.frame))
        ]

    def boxes(
        self, size: tuple[int, int], rects: list[Rect], frame: str | None
    ) -> list[Box]:
        """
        Map frame rects onto an image drawn to cover the frame, centred (Kodi's
        scale aspect ratio).

        :param size: Image size (w, h).
        :param rects: Rects in frame coordinates.
        :param frame: Frame size "w,h"; None is the default frame.
        :return: (x0, y0, x1, y1) boxes in image pixels, each at least 1 px.
        """
        k, ox, oy = self._cover(size, frame)
        iw, ih = size
        boxes = []
        for x, y, w, h in rects:
            x0 = min(iw - 1, max(0, round((x + ox) / k)))
            y0 = min(ih - 1, max(0, round((y + oy) / k)))
            x1 = max(x0 + 1, min(iw, round((x + w + ox) / k)))
            y1 = max(y0 + 1, min(ih, round((y + h + oy) / k)))
            boxes.append((x0, y0, x1, y1))
        return boxes

    def _extremes(self, image: Image.Image, box: Box) -> list[float]:
        """
        Mean linear luminance of the darkest and brightest 10 % of a box, sampled
        at 32x32.

        :param image: RGB image.
        :param box: Box in image pixels.
        :return: [lo, hi], each 0-1.
        """
        cfg = self.color.cfg
        n = cfg.avg_downsample
        px = sorted(
            luminance_image(image.crop(box).resize((n, n), Image.BOX)).getdata()
        )
        k = max(1, round(len(px) * cfg.bg_sampling_topk))
        return [round(sum(px[:k]) / k / 255, 4), round(sum(px[-k:]) / k / 255, 4)]

    def _clamp_rects_to_labels(self, opts: DarkenOpts) -> list[Rect]:
        """
        Shrink the first rect to the label in the label font, measured at GUI scale 1
        (frame px are skin px). Other rects, or all with no label or no readable font,
        pass through.

        :param opts: Darken options carrying rects, label, font and pitch.
        :return: Clamped rects, one per rect.
        """
        rects = self.rects(opts)
        if not (opts.label_font and opts.label):
            return rects

        if (spec := skin_font(opts.label_font)) is None or (
            face := load_font(spec[0])
        ) is None:
            return rects
        metric = KodiMetric(face, spec[1], 1.0, 1.0)
        first = self.clamp_rect_to_label(rects[0], opts.label, metric, opts.label_pitch)
        return [first, *rects[1:]]

    @staticmethod
    def parse_overlay_rects(param: str) -> list[Rect]:
        """
        Parse overlay rect definitions from a Kodi-style string.

        :param param: Raw rect string.
        :return: Parsed rect tuples.
        """
        value = (param or "").strip()
        if not value:
            return []

        value = value.replace(" ", "")
        parts = [p.strip("()") for p in value.split("),(")] if "(" in value else [value]
        out = []
        for rect_str in parts:
            nums = rect_str.strip("()").split(",")
            if len(nums) != 4:
                continue

            try:
                x, y, w, h = map(int, nums)
            except ValueError:
                continue

            if w > 0 and h > 0:
                out.append((x, y, w, h))

        return out

    @staticmethod
    def clamp_rect_to_label(
        rect: Rect, label: str, metric: KodiMetric, pitch: int | None
    ) -> Rect:
        """
        Shrink a label's text box to the label as Kodi wraps it at the box's width:
        the widest line, left edge kept; with a pitch, whole lines of it from the
        side its sign names (negative: the text hangs from the bottom).

        :param rect: The label's text box (x, y, w, h) in frame coordinates.
        :param label: The label's text.
        :param metric: The label font's KodiMetric.
        :param pitch: Line pitch in frame px, signed; None keeps the box's height.
        :return: The shrunk rect.
        """
        x, y, w, h = rect
        lines = wrap_text(metric, label, w)
        if pitch:
            lines = lines[: max(1, h // abs(pitch))]
            lh = len(lines) * abs(pitch)
            y, h = y + (h - lh) * (pitch < 0), lh
        return x, y, min(w, ceil(max(map(metric.getlength, lines)))), h

    @staticmethod
    def frame_image(image: Image.Image, frame_w: int, frame_h: int) -> Image.Image:
        """
        Normalize image into a frame size using cover-scaling and centering.

        :param image: Source image.
        :param frame_w: Frame width in pixels.
        :param frame_h: Frame height in pixels.
        :return: The framed image; the image itself when already that size.
        """
        if image.size == (frame_w, frame_h):
            return image

        src_w, src_h = image.size
        # The frame's shape centred on the source, cut in one resize from an exact
        # box, as a whole-pixel crop lands off centre.
        left = (src_w - min(src_w, src_h * frame_w / frame_h)) / 2
        top = (src_h - min(src_h, src_w * frame_h / frame_w)) / 2
        box = left, top, src_w - left, src_h - top
        return image.resize((frame_w, frame_h), Image.BOX, box=box)
