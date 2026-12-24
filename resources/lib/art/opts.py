# author: realcopacetic

"""
Artwork options from plugin params: which art URLs are read whole and what each art
type runs (crop, blur, darken, palette). Used by the artwork handler, serves and art/.
"""

from dataclasses import dataclass
from typing import Callable, Mapping

from resources.lib.art import policy
from resources.lib.art.names import ART_TYPES, ART_URLS  # noqa: F401 re-exported
from resources.lib.shared.utilities import parse_bool, to_float, to_int


def art_reads(params: Mapping[str, str]) -> dict[str, str]:
    """
    The label each art URL is read from, so it arrives whole: an infolabel
    (``{art}_source``) or a skin variable by its name (``{art}_var``).

    :param params: Plugin parameters.
    :return: ``{art}_url`` → label for ``xbmc.getInfoLabel``.
    """
    reads = {}
    for art in ART_TYPES:
        if source := params.get(f"{art}_source"):
            reads[f"{art}_url"] = source
        elif name := params.get(f"{art}_var"):
            reads[f"{art}_url"] = f"$VAR[{name}]"
    return reads


def read_art_urls(
    params: Mapping[str, str], read: Callable[[str], str], on_top: bool
) -> dict[str, str]:
    """
    Each art URL read whole, where it is the plugin URL's value or that value cut at an
    "&" or "|": Kodi built it in the window, Python reads in the topmost dialog's. A cut
    URL (param absent) vouches only on top (``on_top``); an empty one is no image.

    :param params: Plugin parameters, art URLs as Kodi passed them.
    :param read: Label reader (``xbmc.getInfoLabel``).
    :param on_top: Whether the serve's window is the topmost.
    :return: ``{art}_url`` → the URL read, for each read that stands.
    """
    urls = {}
    for param, label in art_reads(params).items():
        if (value := params.get(param)) is None:
            if on_top:
                urls[param] = read(label)
        elif value and (url := read(label)).startswith(value):
            if url[len(value) :][:1] in "&|":
                # Whole, or cut at the parser's or Kodi's separator.
                urls[param] = url
    return urls


@dataclass(frozen=True, slots=True)
class DarkenOpts:
    """
    Darken configuration for a given artwork type: where elements sit (prepare)
    and what the darken must carry (compose).

    :param enabled: Return the darken for this art.
    :param rects: Rect string for sampling in frame coordinates.
    :param frame: Frame size "w,h" as a raw string.
    :param label: Label text, shrinking the first rect to the label as drawn.
    :param label_font: Kodi font name (Font.xml) the label is drawn in.
    :param label_pitch: Line pitch in frame px; negative: text hangs from the bottom.
    :param sources: Per rect, element colour (hex or "clearlogo")[:ratio]; last repeats.
    :param surface: The image the skin darkens: "art" or "blur".
    :param max: Cap on the darken, % black; None is no cap.
    """

    enabled: bool
    rects: str | None
    frame: str | None
    label: str | None
    label_font: str | None
    label_pitch: int | None
    sources: tuple[str, ...]
    surface: str
    max: int | None

    def match_fields(self) -> dict[str, object]:
        """
        Return the prepare fields that vary the cache key; compose fields stay out.
        Used by ArtOpts.match_fields; values of None are excluded.
        """
        return {
            k: v
            for k, v in {
                "darken_rects": self.rects,
                "darken_frame": self.frame,
                "darken_label": self.label,
                "darken_label_font": self.label_font,
                "darken_label_pitch": self.label_pitch,
            }.items()
            if v is not None
        }

    @classmethod
    def from_params(cls, params: Mapping[str, str], prefix: str) -> "DarkenOpts":
        """
        Build darken options from a parameter mapping and a name prefix.

        :param params: Mapping of plugin parameters.
        :param prefix: Prefix such as "background" or "icon".
        :return: Parsed DarkenOpts instance.
        """
        return cls(
            enabled=parse_bool(params.get(f"{prefix}_darken")),
            rects=params.get(f"{prefix}_darken_rects"),
            frame=params.get(f"{prefix}_darken_frame"),
            label=params.get(f"{prefix}_darken_label", "").strip() or None,
            label_font=params.get(f"{prefix}_darken_label_font"),
            label_pitch=to_int(params.get(f"{prefix}_darken_label_pitch"), None),
            sources=tuple(
                (
                    params.get(f"{prefix}_darken_source")
                    or policy.ColorConfig.element_overlay_color
                ).split(",")
            ),
            surface=params.get(f"{prefix}_darken_surface", "art"),
            max=to_int(params.get(f"{prefix}_darken_max"), None),
        )


@dataclass(frozen=True, slots=True)
class ArtOpts:
    """
    Artwork process options for a single art_type.

    :param url: Source URL for the artwork.
    :param crop: Enable crop.
    :param blur: Enable blur.
    :param blur_radius: Blur radius override.
    :param blur_live: Return the source URL as the art; the skin's Kodi blurs it.
    :param darken: Darken options for this art_type.
    :param edge_trim: Border to discard before blurring, percent per side.
    :param ratio: Contrast target for compose.
    :param element_colors: Candidate colours (hex) of an element drawn on the art.
    :param band_feather: The band's fade outside its rects, frame px.
    :param band_inset: The change's fade starts this far inside the label, frame px.
    :param palette: Return the palette for this art.
    :param palette_ratio: The accent's contrast target; set, palette_darken carries it.
    :param plain: With no process making the art, return its source URL as the art.
    :param shape: Return the art's size and whether its corners are opaque.
    """

    url: str | None
    crop: bool
    blur: bool
    blur_radius: int | None
    blur_live: bool
    darken: DarkenOpts | None
    edge_trim: float
    ratio: float
    element_colors: tuple[str, ...]
    band_feather: int
    band_inset: int
    palette: bool
    palette_ratio: float | None
    plain: bool
    shape: bool

    def enabled(self, process: str) -> bool:
        """
        Return True if the given process is enabled for this artwork. The darken
        process measures for compose; a clearlogo's (no darken opts) is enabled, and
        art_jobs keeps it only where it is read.

        :param process: Process name (crop, blur, darken, shape).
        :return: True if enabled.
        """
        return (
            self.darken is None
            or self.darken.enabled
            or bool(self.element_colors)
            or self.palette
            if process == "darken"
            else bool(getattr(self, process, False))
        )

    def match_fields(self) -> dict[str, object]:
        """
        Cache-key fields for every process; each spec picks its own. The blur's
        radius and trim are 0 without a blur, so the measurement row tells them apart.
        """
        return {
            "blur_radius": self.blur_radius if self.blur else 0,
            "edge_trim": self.edge_trim if self.blur else 0.0,
            "ratio": self.ratio,
            "element_colors": ",".join(self.element_colors) or None,
            **(self.darken.match_fields() if self.darken else {}),
        }

    @classmethod
    def from_params(cls, params: Mapping[str, str], art_type: str) -> "ArtOpts":
        """
        Build art options from plugin params.

        :param params: Mapping of plugin parameters.
        :param art_type: Artwork type prefix (e.g. "background", "icon", "clearlogo").
        :return: Parsed ArtOpts instance.
        """
        return cls(
            url=params.get(f"{art_type}_url") or None,
            crop=parse_bool(params.get(f"{art_type}_crop")),
            blur=parse_bool(params.get(f"{art_type}_blur")),
            blur_radius=to_int(params.get(f"{art_type}_blur_radius"), None),
            blur_live=parse_bool(params.get(f"{art_type}_blur_live")),
            darken=(
                DarkenOpts.from_params(params, art_type)
                if art_type in ("background", "icon")
                else None
            ),
            edge_trim=to_float(params.get(f"{art_type}_edge_trim"), 0.0),
            ratio=to_float(params.get(f"{art_type}_ratio"), policy.ColorConfig.ratio),
            element_colors=tuple(
                filter(None, params.get(f"{art_type}_element_colors", "").split(","))
            ),
            band_feather=to_int(
                params.get(f"{art_type}_band_feather"), policy.ColorConfig.band_feather
            ),
            band_inset=to_int(
                params.get(f"{art_type}_band_inset"), policy.ColorConfig.band_inset
            ),
            palette=parse_bool(params.get(f"{art_type}_palette")),
            palette_ratio=to_float(params.get(f"{art_type}_palette_ratio"), None),
            plain=parse_bool(params.get(f"{art_type}_plain")),
            shape=parse_bool(params.get(f"{art_type}_shape")),
        )


def art_jobs(
    params: Mapping[str, str],
) -> tuple[dict[str, ArtOpts], dict[str, list[str]]]:
    """
    Each art type's options, and the processes it runs: every type with a URL, each
    process its options enable; a logo is measured only for a darken naming it or a
    palette.

    :param params: Plugin parameters, art URLs read whole.
    :return: The options by art type, and the jobs for ImageEditor.image_processor.
    """
    art_opts = {
        art_type: ArtOpts.from_params(params, art_type) for art_type in ART_TYPES
    }
    logo_read = any(
        opts.palette
        or opts.darken
        and any(source.startswith("clearlogo") for source in opts.darken.sources)
        for opts in art_opts.values()
    )
    jobs = {
        art_type: run
        for art_type, processes in policy.ART_PROCESS_MAP.items()
        if (opts := art_opts.get(art_type))
        and opts.url
        and (
            run := [
                p
                for p in processes
                if opts.enabled(p) and (opts.darken or p != "darken" or logo_read)
            ]
        )
    }
    return art_opts, jobs
