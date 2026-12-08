# author: realcopacetic

"""
Artwork policy: database field names, which art types each process reads, and
ColorConfig, the tuning numbers for colour analysis and contrast. Shared by art/.
"""

from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping

ART_FIELD_CACHE_KEY = "cache_key"
ART_FIELD_SOURCE_URL = "source_url"
ART_FIELD_PROCESS = "process"
ART_FIELD_HASH = "cached_file_hash"
ART_FIELD_PROCESSED = "processed_path"
ART_FIELD_WIDTH = "width"
ART_FIELD_HEIGHT = "height"
ART_FIELD_OPAQUE = "opaque"
ART_FIELD_BLUR_RADIUS = "blur_radius"
ART_FIELD_EDGE_TRIM = "edge_trim"
ART_FIELD_DARKEN = "darken"
ART_FIELD_DARKEN_FRAME = "darken_frame"
ART_FIELD_DARKEN_RECTS = "darken_rects"
ART_FIELD_DARKEN_LABEL = "darken_label"
ART_FIELD_DARKEN_LABEL_FONT = "darken_label_font"
ART_FIELD_DARKEN_LABEL_PITCH = "darken_label_pitch"
ART_FIELD_MEASURE = "measure"
ART_FIELD_RATIO = "ratio"
ART_FIELD_ELEMENT_COLORS = "element_colors"
ART_FIELD_ELEMENT_COLOR = "element_color"
ART_FIELD_BAND = "band"
ART_FIELD_PALETTE_PRIMARY = "palette_primary"
ART_FIELD_PALETTE_SECONDARY = "palette_secondary"
ART_FIELD_PALETTE_LOGO = "palette_logo"
ART_FIELD_PALETTE_LOGO_SECONDARY = "palette_logo_secondary"
ART_FIELD_PALETTE_DARKEN = "palette_darken"
ART_FIELD_PALETTE_LOGO_DARKEN = "palette_logo_darken"

ART_FIELDS_PALETTE = (
    ART_FIELD_PALETTE_PRIMARY,
    ART_FIELD_PALETTE_SECONDARY,
    ART_FIELD_PALETTE_LOGO,
    ART_FIELD_PALETTE_LOGO_SECONDARY,
    ART_FIELD_PALETTE_DARKEN,
    ART_FIELD_PALETTE_LOGO_DARKEN,
)

ART_DB_SCHEMA = (
    (ART_FIELD_CACHE_KEY, "TEXT NOT NULL"),
    (ART_FIELD_SOURCE_URL, "TEXT NOT NULL"),
    (ART_FIELD_PROCESS, "TEXT NOT NULL"),
    (ART_FIELD_PROCESSED, "TEXT"),
    (ART_FIELD_HASH, "TEXT"),
    (ART_FIELD_WIDTH, "INTEGER"),
    (ART_FIELD_HEIGHT, "INTEGER"),
    (ART_FIELD_OPAQUE, "INTEGER"),
    (ART_FIELD_BLUR_RADIUS, "INTEGER"),
    (ART_FIELD_EDGE_TRIM, "REAL"),
    (ART_FIELD_DARKEN_FRAME, "TEXT"),
    (ART_FIELD_DARKEN_RECTS, "TEXT"),
    (ART_FIELD_DARKEN_LABEL, "TEXT"),
    (ART_FIELD_DARKEN_LABEL_FONT, "TEXT"),
    (ART_FIELD_DARKEN_LABEL_PITCH, "INTEGER"),
    (ART_FIELD_MEASURE, "TEXT"),
    (ART_FIELD_RATIO, "REAL"),
    (ART_FIELD_ELEMENT_COLORS, "TEXT"),
    (ART_FIELD_ELEMENT_COLOR, "TEXT"),
)
ART_DB_UNIQUE = (ART_FIELD_CACHE_KEY,)

ART_DB_INDEXES = (("idx_source_url", (ART_FIELD_SOURCE_URL,)),)

ART_DB_FIELDS = tuple(name for name, _ in ART_DB_SCHEMA)

ART_FIELDS_INPUT = {
    "crop": (),
    "blur": (ART_FIELD_BLUR_RADIUS,),
    "darken": (
        ART_FIELD_DARKEN_RECTS,
        ART_FIELD_DARKEN_LABEL,
        ART_FIELD_DARKEN_LABEL_FONT,
        ART_FIELD_DARKEN_LABEL_PITCH,
        ART_FIELD_DARKEN_FRAME,
        ART_FIELD_BLUR_RADIUS,
        ART_FIELD_EDGE_TRIM,
    ),
    # Keyed per art and label, so a rewrite evicts only its own.
    "band": (ART_FIELD_DARKEN_LABEL,),
}

ART_FIELDS_RESULT = {
    "crop": (ART_FIELD_PROCESSED, ART_FIELD_WIDTH, ART_FIELD_HEIGHT),
    "blur": (ART_FIELD_PROCESSED, ART_FIELD_BLUR_RADIUS),
    "darken": (ART_FIELD_MEASURE,),
    "shape": (ART_FIELD_WIDTH, ART_FIELD_HEIGHT, ART_FIELD_OPAQUE),
}

ART_LISTITEM_KEYS = (
    ART_FIELD_PROCESSED,
    ART_FIELD_WIDTH,
    ART_FIELD_HEIGHT,
    ART_FIELD_OPAQUE,
    ART_FIELD_BLUR_RADIUS,
    ART_FIELD_DARKEN,
    ART_FIELD_ELEMENT_COLOR,
    ART_FIELD_BAND,
    *ART_FIELDS_PALETTE,
)

ART_SOURCE_KEYS = {
    "fanart": ("fanart", "tvshow.fanart", "artist.fanart", "thumb"),
    "clearlogo": ("clearlogo", "clearlogo-alt", "clearlogo-billboard"),
}

ART_PROCESS_MAP = {
    "clearlogo": ("crop", "darken"),
    "background": ("blur", "darken"),
    "icon": ("blur", "darken", "shape"),
}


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
        (prefix if key == ART_FIELD_PROCESSED else f"{prefix}_{key}"): value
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
    jpeg_quality: int = 90
    jpeg_optimize: bool = False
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
