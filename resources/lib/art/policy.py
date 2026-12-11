# author: realcopacetic

"""
Artwork policy: database field names, which art types each process reads, and
ColorConfig, the tuning numbers for colour analysis and contrast. Shared by art/.
"""

from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping

ART_FIELDS_PALETTE = (
    "palette_primary",
    "palette_secondary",
    "palette_logo",
    "palette_logo_secondary",
    "palette_darken",
    "palette_logo_darken",
)

ART_DB_SCHEMA = (
    ("cache_key", "TEXT NOT NULL"),
    ("source_url", "TEXT NOT NULL"),
    ("process", "TEXT NOT NULL"),
    ("processed_path", "TEXT"),
    ("cached_file_hash", "TEXT"),
    ("width", "INTEGER"),
    ("height", "INTEGER"),
    ("opaque", "INTEGER"),
    ("blur_radius", "INTEGER"),
    ("edge_trim", "REAL"),
    ("darken_frame", "TEXT"),
    ("darken_rects", "TEXT"),
    ("darken_label", "TEXT"),
    ("darken_label_font", "TEXT"),
    ("darken_label_pitch", "INTEGER"),
    ("measure", "TEXT"),
    ("ratio", "REAL"),
    ("element_colors", "TEXT"),
    ("element_color", "TEXT"),
)
ART_DB_UNIQUE = ("cache_key",)

ART_DB_INDEXES = (("idx_source_url", ("source_url",)),)

ART_DB_FIELDS = tuple(name for name, _ in ART_DB_SCHEMA)

ART_FIELDS_INPUT = {
    "crop": (),
    "blur": ("blur_radius", "edge_trim", "darken_frame"),
    "darken": (
        "darken_rects",
        "darken_label",
        "darken_label_font",
        "darken_label_pitch",
        "darken_frame",
        "blur_radius",
        "edge_trim",
    ),
    # Keyed per art and label, so a rewrite evicts only its own.
    "band": ("darken_label",),
}

ART_FIELDS_RESULT = {
    "crop": ("processed_path", "width", "height"),
    "blur": ("processed_path", "blur_radius"),
    "darken": ("measure",),
    "shape": ("width", "height", "opaque"),
}

ART_LISTITEM_KEYS = (
    "processed_path",
    "width",
    "height",
    "opaque",
    "blur_radius",
    "darken",
    "element_color",
    "band",
    *ART_FIELDS_PALETTE,
)

ART_SOURCE_KEYS = {
    "fanart": ("fanart", "tvshow.fanart", "artist.fanart", "thumb"),
    "clearlogo": ("clearlogo", "clearlogo-alt", "clearlogo-billboard"),
}

# Jobs run in this order, so a serve a newer ring stops has made the blur first.
ART_PROCESS_MAP = {
    "background": ("blur", "darken"),
    "clearlogo": ("crop", "darken"),
    "icon": ("blur", "darken", "shape"),
}


def cache_box(width: int, height: int) -> tuple[int, int]:
    """
    The box Kodi's texture cache fits an image in at default advanced settings
    (Picture.cpp CacheTexture): 720 high, 1080 for 16:9 within 1 %, 16:9 wide.

    :param width: The image's width.
    :param height: The image's height.
    :return: The box's width and height.
    """
    tall = 1080 if abs(width / height / (16 / 9) - 1) <= 0.01 else 720
    return tall * 16 // 9, tall


def blur_size(frame: str, box: tuple[int, int], radius: int) -> tuple[int, int]:
    """
    The size a framed blur is made at: the frame scaled down to cover the plain
    blur's box, keeping the radius at that size at least 1.5 px, as a finer blur
    scaled back up to the frame looks softer.

    :param frame: The darken frame, "w,h" in skin px.
    :param box: The plain blur's box (w, h).
    :param radius: The blur radius, in frame px.
    :return: (w, h); the frame itself when the box or a radius ≤ 1.5 needs it.
    """
    width, height = map(int, frame.split(","))
    scale = min(1, max(box[0] / width, box[1] / height, 1.5 / radius))
    return round(width * scale), round(height * scale)


def filter_db_payload(row: Mapping[str, Any]) -> dict[str, Any]:
    """
    Filter a record down to DB-safe fields only.

    :param row: Full record dict.
    :return: Dict restricted to ART_DB_FIELDS with None removed.
    """
    return {k: row.get(k) for k in ART_DB_FIELDS if row.get(k) is not None}


def filter_listitem_payload(row: Mapping[str, Any]) -> dict[str, Any]:
    """
    Filter a record down to ListItem-export fields only.

    :param row: Full record dict.
    :return: Dict restricted to export keys/prefixes with None removed.
    """
    return {k: v for k, v in row.items() if k in ART_LISTITEM_KEYS and v is not None}


def flatten_art_attributes(
    records: Iterable[tuple[str, dict[str, Any]]],
) -> dict[str, Any]:
    """
    Flatten canonical records into ListItem.Art-style keys.
    processed_path -> "{prefix}"
    others -> "{prefix}_{key}"
    """
    return {
        (prefix if key == "processed_path" else f"{prefix}_{key}"): value
        for prefix, record in records
        for key, value in filter_listitem_payload(record).items()
    }


def resolve_art_type(art: dict, art_type: str) -> dict[str, str]:
    """
    Choose the best artwork path for a target art_type using ART_SOURCE_KEYS priority,
    with special episode-friendly fanart heuristic.

    :param art: Kodi-style dict of available art {key: path}
    :param art_type: role to resolve (e.g., "fanart", "clearlogo")
    :return: Mapping {published_key: path} or {}.
    """
    keys = ART_SOURCE_KEYS.get(art_type, (art_type,))

    # For episodes: prefer the thumb when the fanart only mirrors tvshow.fanart.
    if art_type == "fanart":
        thumb = art.get("thumb")
        fanart = art.get("fanart")
        tv_fanart = art.get("tvshow.fanart")
        if thumb and (not fanart or (tv_fanart and fanart == tv_fanart)):
            return {"fanart": thumb}

    path = next((art[k] for k in keys if art.get(k)), art.get(art_type, "")) or ""
    return {art_type: path} if path else {}


@dataclass(frozen=True)
class ColorConfig:
    """Tunable parameters for colour analysis, contrast, and readability."""

    # The skin's coordinate frame when none is given.
    bg_frame: tuple[int, int] = (1920, 1080)
    # Downsample bounds before cropping and before blurring.
    crop_target_size: tuple[int, int] = (1600, 620)
    blur_target_size: tuple[int, int] = (480, 270)

    # Gaussian blur radius, px.
    blur_radius: int = 50
    # Transparent art is composited on this (the skin's squidink).
    matte: str = "ff121217"
    # Pillow's JPEG quality, 1-95.
    jpeg_quality: int = 95
    jpeg_optimize: bool = True
    jpeg_progressive: bool = False
    jpeg_subsampling: str = "4:4:4"
    png_optimize: bool = False
    # 0 is fastest, 9 smallest.
    png_compress_level: int = 3

    palette_size: int = 8
    # Square sizes art is downsampled to for the palette and for luminance sampling.
    sample_size: int = 64
    avg_downsample: int = 32
    # Fraction of the brightest pixels the background luminance is taken from.
    bg_sampling_topk: float = 0.10

    alpha_opaque_min: int = 65
    skip_whites: bool = True
    skip_blacks: bool = True
    # Per-channel RGB thresholds for skip_whites and skip_blacks.
    near_white: int = 245
    near_black: int = 10
    # A skipped swatch still counts if it covers more than this share.
    dominance_allow_threshold: float = 0.70

    # Weights for accent scoring: frequency, saturation, distance.
    accent_weight: dict[str, float] = field(
        default_factory=lambda: {"freq": 0.5, "sat": 0.3, "dist": 0.2}
    )
    # Flattens dominance (0.5 is a square root).
    accent_freq_exponent: float = 0.5
    # Minimum pixel share for an accent.
    accent_freq_floor: float = 0.06
    # Minimum RGB distance (0-441) from the dominant colour.
    accent_min_dist: int = 28
    # Below this standard deviation the picture is uniform: no accent.
    accent_stdev_floor: float = 3.0
    # No accent when the dominant colour covers more than this share.
    accent_dom_share_cutoff: float = 0.85

    # Contrast ratio target for darken, element and palette.
    ratio: float = 3.0
    element_overlay_color: str = "fff0efef"
    # Pull limits widen by this for 8-bit rounding and the grey model.
    band_tolerance: float = 0.05
    # The band fades out over this, in frame px; the skin can override it.
    band_feather: int = 120
    # The change's right fade starts this far inside the label.
    band_inset: int = 0
    # Relative luminance of the palette's colours.
    palette_luminance: float = 0.45
    # A base below this chroma is neutral: no palette.
    palette_chroma: float = 0.15
    # The secondary is lighter and softer (its luminance, and share of saturation).
    palette_secondary_luminance: float = 0.6
    palette_secondary_saturation: float = 0.5
    # Swatches this close in hue (turns of the colour wheel: about 22°) are one family.
    family_hue: float = 0.06
    # The logo's colour is a family at least this far in hue from the art's (30°),
    # and at least this share of the logo's opaque pixels.
    logo_hue_apart: float = 1 / 12
    logo_family_floor: float = 0.05
