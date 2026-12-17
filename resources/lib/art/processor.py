# author: realcopacetic

"""
PIL transforms for one art: crop, blur and the darken measurement compose reads.
Built by editor.py, which runs it on a cache miss.
"""

import json
from typing import Any

from PIL import Image, ImageFilter

from resources.lib.art.analyzer import ColorAnalyzer, has_alpha
from resources.lib.art.darken import ColorDarken
from resources.lib.art.opts import ArtOpts
from resources.lib.art.policy import ColorConfig, blur_size, cache_box
from resources.lib.shared import logger as log


class ImageProcessor:
    """
    Performs artwork transforms (crop/blur) and measures art for compose.
    """

    def __init__(self, cfg: ColorConfig) -> None:
        """Initialize the processor with a color analyzer."""
        self.cfg = cfg
        self.color_analyzer = ColorAnalyzer(self.cfg)
        self.darken_engine = ColorDarken(self.color_analyzer)

    @staticmethod
    def _ensure_mode(image: Image.Image, target: str) -> Image.Image:
        """
        Normalize image mode once.
        """
        return image if image.mode == target else image.convert(target)

    def _flatten(self, image: Image.Image) -> Image.Image:
        """
        Composite transparent art on the matte the skin shows behind it; other
        art only changes mode.

        :param image: Input PIL Image.
        :return: RGB image.
        """
        if not has_alpha(image):
            return self._ensure_mode(image, "RGB")
        rgba = image.convert("RGBA")
        matte = Image.new("RGBA", rgba.size, "#" + self.cfg.matte[2:])
        return Image.alpha_composite(matte, rgba).convert("RGB")

    @staticmethod
    def _cover(image: Image.Image, size: tuple[int, int]) -> Image.Image:
        """
        Downsample to cover a box, aspect kept, never upscaling.

        :param image: Input PIL Image.
        :param size: Box (w, h) the result must cover.
        :return: Resized image, or the input when it already fits.
        """
        scale = max(size[0] / image.width, size[1] / image.height)
        if scale >= 1:
            return image
        return image.resize(
            (round(image.width * scale), round(image.height * scale)), Image.BOX
        )

    @log.duration
    def crop(self, image: Image.Image, **_: Any) -> dict[str, Any] | None:
        """
        Crop/resize clearlogos to alpha bounds, export PNG with its dimensions.

        :param image: Input PIL Image.
        :return: Dict with {"image", "format", "metadata"} or None on failure.
        """

        try:
            image = self._ensure_mode(image, "RGBA")
            thumb_size = self.cfg.crop_target_size
            if image.width > thumb_size[0] or image.height > thumb_size[1]:
                # thumbnail() works in place, and measure shares the image.
                image = image.copy()
                image.thumbnail(thumb_size, Image.BILINEAR)

            box = image.getchannel("A").getbbox()
            if not box:
                return None

            cropped = image.crop(box)
            # Kodi draws it as it is: no larger than Kodi's own cached copy would be.
            cropped.thumbnail(cache_box(*cropped.size))
            return {
                "image": cropped,
                "format": "PNG",
                "metadata": {
                    "width": cropped.width,
                    "height": cropped.height,
                },
            }
        except Exception:
            log.exception(f"{self.__class__.__name__} → Unable to crop image")
            return None

    @log.duration
    def shape(self, image: Image.Image, **_: Any) -> dict[str, Any] | None:
        """
        Measure art for a skin choosing its frame: its size, and whether all four
        corners are fully opaque (a rounded or cut-out icon's are not).

        :param image: Input PIL Image.
        :return: Dict with "metadata" or None on failure.
        """
        try:
            right, bottom = image.width - 1, image.height - 1
            corners = (0, 0), (right, 0), (0, bottom), (right, bottom)
            alpha = self._ensure_mode(image, "RGBA").getchannel("A")
            return {
                "metadata": {
                    "width": image.width,
                    "height": image.height,
                    "opaque": int(min(map(alpha.getpixel, corners)) == 255),
                }
            }
        except Exception:
            log.exception(f"{self.__class__.__name__} → Unable to measure image")
            return None

    @log.duration
    def blur(
        self, image: Image.Image, opts: ArtOpts, **_: Any
    ) -> dict[str, Any] | None:
        """
        Resize (framed art at a small copy of its frame, scaled back after, so the blur
        matches the art as drawn), flatten transparent art on the matte, apply Gaussian
        blur; art smaller than the cover box blurs in proportion, as Kodi zooms it more.

        :param image: Input PIL Image.
        :param opts: Parsed ArtOpts for this art_type.
        :return: Dict with {"image", "format"} or None on failure.
        """
        radius = opts.blur_radius if opts.blur_radius else self.cfg.blur_radius
        sigma = radius
        try:
            # Resized as RGBA, so no key colour bleeds in at its edges.
            if has_alpha(image):
                image = self._ensure_mode(image, "RGBA")
            if opts.edge_trim:
                dx = round(image.width * opts.edge_trim / 100)
                dy = round(image.height * opts.edge_trim / 100)
                image = image.crop((dx, dy, image.width - dx, image.height - dy))
            frame = None
            if opts.darken and opts.darken.frame:
                frame = tuple(map(int, opts.darken.frame.split(",")))
                small = blur_size(opts.darken.frame, self.cfg.blur_target_size, radius)
                image = ColorDarken.frame_image(image, *small)
                sigma *= small[0] / frame[0]
            else:
                image = self._cover(image, self.cfg.blur_target_size)
                width, height = self.cfg.blur_target_size
                sigma *= min(image.width / width, image.height / height)
            blurred = self._flatten(image).filter(
                ImageFilter.GaussianBlur(radius=sigma)
            )
            # Back to the frame, as the band and its rects work in frame px.
            if frame and blurred.size != frame:
                blurred = blurred.resize(frame, Image.BILINEAR)
            # PNG: a JPEG's blocks show once Kodi stretches the small blur full screen.
            return {
                "image": blurred,
                "format": "PNG",
                "metadata": {"blur_radius": radius},
            }
        except Exception:
            log.exception(f"{self.__class__.__name__} → Unable to blur image")
            return None

    @log.duration
    def darken(
        self,
        image: Image.Image,
        opts: ArtOpts,
        attrs: dict[str, Any],
        blur: Image.Image | None = None,
        **_: Any,
    ) -> dict[str, Any] | None:
        """
        Measure the art for compose: colours from the area the rects cover (a
        clearlogo's whole image); with darken opts, each rect's extremes on the art
        and on its blur, and the band palette.

        :param image: Input PIL image.
        :param opts: Parsed ArtOpts for this art_type.
        :param attrs: This art's attributes so far (the blur's processed_path).
        :param blur: The blur made this serve, else it's read from processed_path.
        :return: Dict with "metadata" or None on failure.
        """
        try:
            # Resized as RGBA, so no key colour bleeds in at its edges.
            if has_alpha(image):
                image = self._ensure_mode(image, "RGBA")
            cover = self._cover(image, self.cfg.blur_target_size)
            seen = cover
            # Colours from where the rects sit: the part the skin shows.
            if opts.darken:
                x0, y0, x1, y1 = zip(
                    *self.darken_engine.boxes(
                        cover.size,
                        self.darken_engine.rects(opts.darken),
                        opts.darken.frame,
                    )
                )
                seen = cover.crop((min(x0), min(y0), max(x1), max(y1)))
            measure = self.color_analyzer.colors(seen)
            if opts.darken:
                path = attrs.get("processed_path") if opts.blur else None
                if path and blur is None:
                    blur = Image.open(path)
                measure |= self.darken_engine.measure(
                    self._flatten(cover),
                    blur.convert("RGB") if path else None,
                    opts.darken,
                )
            return {
                "metadata": {
                    "measure": json.dumps(measure, separators=(",", ":")),
                }
            }
        except Exception:
            log.exception(f"{self.__class__.__name__} → Unable to darken image")
            return None
