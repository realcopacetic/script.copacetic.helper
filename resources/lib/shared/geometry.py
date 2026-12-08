# author: realcopacetic

"""
Rect maths for placing a control: a rect from coords or an anchor control, inset,
then aligned inside it or placed beside it. Called by shared (progress, typewriter)
and plugin/areas (labels, progress).
"""

from __future__ import annotations

from typing import Mapping, NamedTuple, Optional

from resources.lib.shared import logger as log
from resources.lib.shared.utilities import to_int


def parse_inset(s: str | None) -> tuple[int, int, int, int]:
    """
    Parse "inset" strings into a 4-tuple.

    :param s: "all" | "x,y" | "l,t,r,b" (CSV); empty/None → (0,0,0,0).
    :return: (left, top, right, bottom).
    """
    if not s:
        return 0, 0, 0, 0
    parts = [to_int(p.strip(), 0) for p in str(s).split(",")]
    if len(parts) == 1:
        l = t = r = b = parts[0]
    elif len(parts) == 2:
        l = r = parts[0]
        t = b = parts[1]
    elif len(parts) >= 4:
        l, t, r, b = parts[:4]
    else:
        log.debug(f"parse_inset: unexpected {len(parts)}-value inset '{s}'; using 0")
        l = t = r = b = 0
    return l, t, r, b


def apply_inset(
    rect: tuple[int, int, int, int], inset: tuple[int, int, int, int]
) -> tuple[int, int, int, int]:
    """
    Apply a 4-tuple inset to a rect.

    :param rect: (x, y, w, h) input rect.
    :param inset: (l, t, r, b) shrink values.
    :return: Inset (x, y, w, h).
    """
    posx, posy, width, height = rect
    l, t, r, b = inset
    posx += l
    posy += t
    width = max(0, width - l - r)
    height = max(0, height - t - b)
    return posx, posy, width, height


def resolve_rect(
    *,
    window,
    coords: str | None,
    anchor_id: int | None,
    caller_name: str | None = None,
) -> tuple[int, int, int, int] | None:
    """
    Resolve base rect: coords → anchor; None (after a warning) when neither yields one.

    :param window: Kodi window object for control lookup.
    :param coords: CSV "x,y,w,h" absolute override (highest priority).
    :param anchor_id: Control to derive (x,y,w,h) from if coords not provided.
    :param caller_name: Used for logs.
    :return: (x, y, w, h) rect, or None.
    """

    name = caller_name or "resolve_rect"

    if coords:
        try:
            parts = tuple(map(int, coords.split(",")))
            if len(parts) == 4:
                return parts
            log.debug(
                f"{name} → coords '{coords}' has {len(parts)} elements, expected 4"
            )
        except Exception:
            log.exception(f"{name} → invalid coords '{coords}'", log.DEBUG)

    if anchor_id:
        try:
            a = window.getControl(int(anchor_id))
            rect = (a.getX(), a.getY(), a.getWidth(), a.getHeight())
            log.debug(f"{name} → {anchor_id=}, raw={rect}")
            return rect
        except Exception:
            log.exception(f"{name} → failed to read anchor {anchor_id}", log.WARNING)
            return None

    log.warning(f"{name} → anchor_id or coords required")
    return None


def align_x(posx: int, width: int, w: int, align: str = "center", pad: int = 0) -> int:
    """
    Align width 'w' inside a horizontal track.
    For left/right, pad is inward spacing from the edge.
    For center, pad is a directional nudge (positive = rightward).

    :param posx: Track x.
    :param width: Track width.
    :param w: Item width.
    :param align: left|center|right.
    :param pad: Edge inset (left/right) or center nudge (center).
    :return: Aligned x.
    """
    a = (align or "center").lower()
    if a == "left":
        return posx + pad
    if a == "right":
        return posx + max(0, width - w - pad)
    return int(posx + (width - w) / 2) + pad


def align_y(posy: int, height: int, h: int, align: str = "center", pad: int = 0) -> int:
    """
    Align height 'h' inside a vertical track.
    For top/bottom, pad is inward spacing from the edge.
    For center, pad is a directional nudge (positive = downward).

    :param posy: Track y.
    :param height: Track height.
    :param h: Item height.
    :param align: top|center|bottom.
    :param pad: Edge inset (top/bottom) or center nudge (center).
    :return: Aligned y.
    """
    a = (align or "center").lower()
    if a == "top":
        return posy + pad
    if a == "bottom":
        return posy + max(0, height - h - pad)
    return int(posy + (height - h) / 2) + pad


class PlacementOpts(NamedTuple):
    """
    Generic geometry/placement options.

    :param coords: Absolute CSV "x,y,w,h" override.
    :param anchor_id: Control to derive rect from when coords empty.
    :param track_w: Optional content width within the resolved rect.
    :param track_h: Optional content height within the resolved rect.
    :param valign: Inside-rect vertical align: top|center|bottom.
    :param halign: Inside-rect horizontal align: left|center|right.
    :param vpad: Thin-axis nudge (Y for horizontal tracks).
    :param hpad: Thin-axis nudge (X for vertical tracks).
    :param inset: CSV inset "all" | "x,y" | "l,t,r,b".
    :param outside: Optional outside placement: below|above|left|right.
    """

    coords: str = ""
    anchor_id: Optional[int] = None
    track_w: Optional[int] = None
    track_h: Optional[int] = None
    valign: str = "center"
    halign: str = "center"
    vpad: int = 0
    hpad: int = 0
    inset: str = ""
    # One of below, above, left or right.
    outside: Optional[str] = None

    @classmethod
    def from_params(cls, params: Mapping[str, str]) -> PlacementOpts:
        """
        Build PlacementOpts from plugin params.

        :param params: Mapping of plugin path params.
        :return: PlacementOpts instance.
        """
        return cls(
            coords=params.get("coords", ""),
            anchor_id=to_int(params.get("anchor_id"), None),
            track_w=to_int(params.get("track_w"), None),
            track_h=to_int(params.get("track_h"), None),
            valign=(params.get("valign") or "center"),
            halign=(params.get("halign") or "center"),
            vpad=to_int(params.get("vpad"), 0),
            hpad=to_int(params.get("hpad"), 0),
            inset=params.get("inset", ""),
            outside=(params.get("outside") or None),
        )


def compute_rect(
    *,
    window,
    caller_name: str,
    opts: PlacementOpts,
    content_w: int | None = None,
    content_h: int | None = None,
) -> tuple[int, int, int, int] | None:
    """
    Inside placement (default): align target within the inset rect, clamped to bounds.
    Outside placement (below|above|left|right): position adjacent to the raw anchor,
    with no inset.

    :param window: Kodi window object.
    :param caller_name: For logs.
    :param opts: Placement options container.
    :param content_w: Optional intrinsic content width.
    :param content_h: Optional intrinsic content height.
    :return: Final (x, y, w, h) rect.
    """

    rect = resolve_rect(
        coords=opts.coords,
        window=window,
        anchor_id=opts.anchor_id,
        caller_name=caller_name,
    )
    if rect is None:
        return None
    posx, posy, width, height = rect

    # The anchor's bounds before the inset, for outside placement.
    anchor_x, anchor_y, anchor_w, anchor_h = posx, posy, width, height

    posx, posy, width, height = apply_inset(
        (posx, posy, width, height), parse_inset(opts.inset)
    )

    target_w = opts.track_w or content_w or width
    target_h = opts.track_h or content_h or height

    mode = (opts.outside or "").lower()
    if mode and opts.anchor_id:
        if opts.inset:
            log.debug(
                f"{caller_name} → 'inset' is ignored when 'outside' placement is active"
            )

        if mode == "below":
            out_x = align_x(
                anchor_x, anchor_w, target_w, align=opts.halign, pad=opts.hpad
            )
            out_y = anchor_y + anchor_h + opts.vpad
            return out_x, out_y, target_w, target_h

        if mode == "above":
            out_x = align_x(
                anchor_x, anchor_w, target_w, align=opts.halign, pad=opts.hpad
            )
            out_y = anchor_y - opts.vpad - target_h
            return out_x, out_y, target_w, target_h

        if mode == "right":
            out_x = anchor_x + anchor_w + opts.hpad
            out_y = align_y(
                anchor_y, anchor_h, target_h, align=opts.valign, pad=opts.vpad
            )
            return out_x, out_y, target_w, target_h

        if mode == "left":
            out_x = anchor_x - opts.hpad - target_w
            out_y = align_y(
                anchor_y, anchor_h, target_h, align=opts.valign, pad=opts.vpad
            )
            return out_x, out_y, target_w, target_h

    if target_w <= width:
        posx = align_x(posx, width, target_w, align=opts.halign, pad=opts.hpad)
        width = target_w
    else:
        log.debug(
            f"{caller_name} → track_w ({target_w}) exceeds rect width ({width}); "
            "clamped"
        )

    if target_h <= height:
        posy = align_y(posy, height, target_h, align=opts.valign, pad=opts.vpad)
        height = target_h
    else:
        log.debug(
            f"{caller_name} → track_h ({target_h}) exceeds rect height ({height}); "
            "clamped"
        )

    log.debug(f"{caller_name} → final=({posx},{posy},{width},{height})")
    return posx, posy, width, height
