# author: realcopacetic

"""
Saves a PIL image to a local path as JPEG or PNG with ColorConfig's settings. Used by
editor.py, text.py and service/games.py.
"""

from io import BytesIO
from pathlib import Path

from PIL import Image

from resources.lib.art.policy import ColorConfig
from resources.lib.shared.utilities import replace_file


def write_image(path: str, image: Image.Image, fmt: str, cfg: ColorConfig) -> None:
    """
    Write a PIL image to a local path using configured JPEG/PNG settings, replacing
    the file whole: Kodi draws it straight from disk and never sees it half written.

    :param path: Destination path; its folder is made if missing.
    :param image: PIL image to save.
    :param fmt: "JPEG" or "PNG".
    :param cfg: Colour/encode configuration.
    """
    data = BytesIO()
    if fmt == "JPEG":
        image.save(
            data,
            "JPEG",
            quality=cfg.jpeg_quality,
            optimize=cfg.jpeg_optimize,
            progressive=cfg.jpeg_progressive,
            subsampling=cfg.jpeg_subsampling,
        )
    else:
        image.save(
            data,
            "PNG",
            optimize=cfg.png_optimize,
            compress_level=cfg.png_compress_level,
        )
    replace_file(Path(path), data.getvalue())
