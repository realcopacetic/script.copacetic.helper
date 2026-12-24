# author: realcopacetic

"""
Runs an artwork serve: prepares each art (crop, blur, measure) through the cache,
then composes its darken, element steps and palette. Used by the artwork area,
service/player.py, service/games.py, multiart, slideshow and splash.
"""

from __future__ import annotations

import dataclasses
import json
import math
import struct
import time
from contextlib import suppress
from functools import cached_property
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, Iterable, Mapping

import xbmcvfs

from resources.lib.art import compose, policy
from resources.lib.art.cache import ArtworkCacheManager, CacheContext
from resources.lib.art.opts import ArtOpts
from resources.lib.shared import logger as log
from resources.lib.shared.sqlite import ArtworkCacheHandler
from resources.lib.shared.utilities import (
    BLURS,
    CROPS,
    create_dir,
    infolabel,
    to_float,
)

if TYPE_CHECKING:
    from PIL import Image

    from resources.lib.apis.cache import Asker
    from resources.lib.art.processor import ImageProcessor

# The suffix is the format a process writes, whatever the source's.
PROCESS_SPEC = {
    "crop": {
        "folder": CROPS,
        "suffix": ".png",
        "require": policy.ART_FIELDS_RESULT["crop"],
    },
    "blur": {
        "folder": BLURS,
        "suffix": ".png",
        "match": policy.ART_FIELDS_INPUT["blur"],
        "require": policy.ART_FIELDS_RESULT["blur"],
    },
    # The measurement row compose reads; named before the two passes.
    "darken": {
        "folder": None,
        "match": policy.ART_FIELDS_INPUT["darken"],
        "require": policy.ART_FIELDS_RESULT["darken"],
        # Part of the row's key: raise it when the measure changes.
        "version": 1,
    },
    "shape": {"folder": None, "require": policy.ART_FIELDS_RESULT["shape"]},
    # The blur (step 2) or its tinted copy (step 3) with alpha, by compose.
    "band": {
        "folder": BLURS,
        "suffix": ".png",
        "match": (
            *policy.ART_FIELDS_INPUT["darken"],
            "ratio",
            "element_colors",
        ),
        "require": ("processed_path", "element_color"),
        # Part of the band's cache token: raise it when its output changes.
        "version": 5,
    },
}
# The EXIF tag Kodi turns a picture upright by, to draw and cache it.
ORIENTATION = 0x0112
# The formats whose orientation tag Kodi's decoder reads.
ORIENTED = ("JPEG", "MPO", "WEBP")
# Orientation to its Image.Transpose value, the table in Pillow's exif_transpose;
# numbers, so PIL isn't imported here.
UPRIGHT = {
    2: 0,
    3: 3,
    4: 1,
    5: 5,
    6: 4,
    7: 6,
    8: 2,
}
FULL_SIZE = {"crop", "shape"}


class _Stopped(Exception):
    """The caller's item moved on mid-serve: the remaining processes are dropped."""


class ImageEditor:
    """
    Coordinate artwork processing and caching: prepare each art (crop, blur,
    measure), then compose its darken, element steps and palette.
    """

    def __init__(self) -> None:
        """Initialize caches, processors and lookup dependencies."""
        self.sqlite = ArtworkCacheHandler()
        self.cache_manager = ArtworkCacheManager(self.sqlite)
        self.temp_folder = self.cache_manager.temp_folder
        self.cfg = policy.ColorConfig()

    @cached_property
    def processor(self) -> ImageProcessor:
        """PIL-backed processor, built on first cache miss only."""
        t0 = time.perf_counter()
        from resources.lib.art.processor import ImageProcessor

        log.debug(
            f"{self.__class__.__name__} → PIL import "
            f"{(time.perf_counter() - t0) * 1000:.0f}ms"
        )
        return ImageProcessor(self.cfg)

    def image_processor(
        self,
        jobs: Mapping[str, Iterable[str]],
        art_opts: Mapping[str, ArtOpts],
        source: str | None = None,
        alive: Callable[[], bool] = lambda: True,
        aside: Asker | None = None,
    ) -> dict[str, Any] | None:
        """
        Prepare each art (cache-first, per process), then compose across them;
        returns flattened ListItem.Art-style key/value pairs.

        :param jobs: Mapping of art_type to ordered process names.
        :param art_opts: Mapping of art_type to parsed ArtOpts.
        :param source: Kodi infolabel source prefix for Art() lookups.
        :param alive: Asked before each uncached process; False drops the rest.
        :param aside: A served call's re-serve: a web source Kodi lacks stops the run.
        :return: Flattened ListItem.Art keys and metadata values; None if stopped.
        """
        art_types = tuple(jobs)
        images = {}
        try:
            shared = {
                "images": images,
                "drafts": self._drafts(jobs, art_opts),
                "results": {k: {} for k in art_types},
                # Each art's fresh blur, so darken and band needn't reread its file.
                "blurs": {},
                "contexts": {},
                "alive": alive,
                "aside": aside,
            }
            if aside:
                # Every source first, so each web one Kodi lacks is fetched at once; the
                # jobs run up to the first of those, then the serve stops.
                contexts = {
                    art_type: self.cache_manager.prepare(opts.url, aside)
                    for art_type in art_types
                    if (opts := art_opts.get(art_type)) and opts.url
                }
                shared["contexts"] = {t: c for t, c in contexts.items() if c}
            records = {
                art_type: merged
                for art_type, processes in jobs.items()
                if (opts := art_opts.get(art_type)) is not None
                and (
                    merged := self._handle_jobs(
                        art_type=art_type,
                        processes=tuple(processes),
                        source=source,
                        opts=opts,
                        shared=shared,
                    )
                )
            }
            self._compose(records, art_opts, shared)
            for art_type, record in records.items():
                if art_opts[art_type].blur_live and "processed_path" in record:
                    record["processed_path"] = shared["contexts"][art_type].decoded_url
            return policy.flatten_art_attributes(records.items())
        except _Stopped:
            return None
        except Exception:
            log.exception(f"{self.__class__.__name__} → Error during image processing")
            return {}
        finally:
            # Freed now, not at exit, as the service process lives on.
            for image in images.values():
                image.close()

    def _drafts(
        self, jobs: Mapping[str, Iterable[str]], art_opts: Mapping[str, ArtOpts]
    ) -> dict[str, int]:
        """
        The square each source's decode may be scaled down to and still cover what
        its jobs resize it to, trimmed and either way up; 0 where one needs it whole.

        :param jobs: Mapping of art_type to ordered process names.
        :param art_opts: Mapping of art_type to parsed ArtOpts.
        :return: Source URL → side in pixels, 0 for full size.
        """
        drafts = {}
        for art_type, processes in jobs.items():
            if not ((opts := art_opts.get(art_type)) and opts.url):
                continue
            frame = opts.darken and opts.darken.frame
            box = self.cfg.blur_target_size
            radius = opts.blur_radius or self.cfg.blur_radius
            box = policy.blur_size(frame, box, radius) if frame else box
            side = math.ceil(max(box) / (1 - opts.edge_trim / 50))
            whole = any(p in FULL_SIZE and opts.enabled(p) for p in processes)
            # Another art type's draft of the same source, if any.
            wanted = drafts.get(opts.url, side)
            drafts[opts.url] = 0 if whole or not wanted else max(side, wanted)
        return drafts

    @log.duration
    def _handle_jobs(
        self,
        *,
        art_type: str,
        processes: Iterable[str],
        source: str | None,
        opts: ArtOpts,
        shared: dict[str, Any],
    ) -> dict[str, Any] | None:
        """
        Resolve URL, cache-check required fields, then run processes in order.
        Returns the merged attributes for this art_type.

        :param art_type: Artwork type key.
        :param processes: Ordered process names for this art_type.
        :param source: Kodi infolabel source prefix.
        :param opts: Parsed ArtOpts for this art_type.
        :param shared: Shared context across jobs in this call.
        :return: Merged per-art_type attributes, or None on failure.
        """
        url = opts.url
        art = (
            {art_type: url}
            if url
            else self._fetch_art_url(art_type, source) if source else None
        )
        if not art:
            log.debug(
                f"{self.__class__.__name__} → _handle_jobs({art_type}) → "
                f"no art resolved for {source=}, {url=}",
            )
            return None

        resolved_url = next(iter(art.values()))

        # One context, and so one hash, per source per serve.
        base_ctx = next(
            (c for c in shared["contexts"].values() if c.source_url == resolved_url),
            None,
        ) or self.cache_manager.prepare(resolved_url, shared["aside"])
        # Kodi fetches the web source aside; the serve is asked again once it lands.
        if base_ctx is None:
            raise _Stopped
        shared["contexts"][art_type] = base_ctx
        attrs = shared["results"][art_type] = {
            "cached_file_hash": base_ctx.cached_file_hash
        }
        for process in processes:
            if not opts.enabled(process):
                continue

            spec = PROCESS_SPEC[process]
            require = spec.get("require")
            folder = spec.get("folder")
            expected = self._expected_from_spec(spec, opts=opts)
            ctx = self.cache_manager.with_process_variant(
                base_ctx,
                process=process,
                expected=expected,
                folder=folder,
                suffix=spec.get("suffix"),
            )
            if cached := self.cache_manager.read_lookup(
                ctx, require=tuple(require or ())
            ):
                log.debug(
                    f"{self.__class__.__name__} → Cache hit → {art_type=} → {process=} → {ctx.cache_key=}"
                )
                # A row's key fields are inputs: only its results merge.
                attrs |= {
                    k: v
                    for k, v in cached.items()
                    if k not in (expected or ()) or k in require
                }
                continue

            # Done processes stay cached; the rest wait for the item's next serve.
            if not shared["alive"]():
                raise _Stopped
            processed = self._run_processor(
                art_type=art_type,
                process=process,
                art=art,
                ctx=ctx,
                opts=opts,
                shared=shared,
                folder=folder,
            )
            if processed is None:
                return self._background_fallback(
                    art_type=art_type,
                    processes=processes,
                    source=source,
                    opts=opts,
                    shared=shared,
                )

            attrs |= processed
            log.debug(
                f"{self.__class__.__name__} → Payload returned → {art_type=} → {processed}",
            )
            row = {
                "cache_key": ctx.cache_key,
                # Decoded, however the URL was passed in.
                "source_url": base_ctx.decoded_url,
                "process": process,
                "cached_file_hash": base_ctx.cached_file_hash,
                **(expected or {}),
                **processed,
            }
            self.cache_manager.write_lookup(policy.filter_db_payload(row), ctx.version)

        return attrs

    @log.duration
    def _compose(
        self,
        records: Mapping[str, dict[str, Any]],
        art_opts: Mapping[str, ArtOpts],
        shared: dict[str, Any],
    ) -> None:
        """
        Second pass, once every art is prepared: each art's darken, element step
        and palette from its measurement, into its record. Never cached.

        :param records: Prepared attributes per art_type, updated in place.
        :param art_opts: Parsed ArtOpts per art_type.
        :param shared: The serve's shared context (source contexts, blurs, alive).
        """
        measures = {
            art_type: json.loads(attrs["measure"])
            for art_type, attrs in records.items()
            if "measure" in attrs
        }
        clearlogo = measures.get("clearlogo")
        logo = clearlogo and clearlogo["dominant"]
        overlay = self.cfg.element_overlay_color
        for art_type, attrs in records.items():
            opts = art_opts[art_type]
            if not (opts.darken and (measure := measures.get(art_type))):
                continue
            zones, surface, cap = measure["zones"], opts.darken.surface, opts.darken.max
            sources = []
            # Each source is "colour:ratio": that rect's own target.
            for source in opts.darken.sources:
                color, _, ratio = source.partition(":")
                # With no logo, the rect takes the default colour and target.
                if color == "clearlogo":
                    color, ratio = (logo, ratio) if logo else (overlay, "")
                sources.append((color, to_float(ratio, opts.ratio)))
            pct = compose.darken(zones, sources, surface)
            pct = pct if cap is None else min(pct, cap)
            if opts.darken.enabled:
                attrs["darken"] = pct
            if opts.palette:
                out = compose.palette(
                    measure,
                    clearlogo,
                    surface,
                    opts.palette_ratio or opts.ratio,
                    pct,
                    self.cfg,
                )
                # The accent's floor: the logo's hue, else the art's.
                if opts.palette_ratio:
                    out["palette_darken"] = max(
                        pct,
                        out.get(
                            "palette_logo_darken",
                            out["palette_darken"],
                        ),
                    )
                attrs |= out
            if opts.element_colors:
                step, color = compose.element(zones, opts.element_colors, opts.ratio)
                # Step 3 changes the blur toward each candidate's tint.
                if step > 1:
                    tints = (
                        {
                            c: compose.tint(c, measure["band"])
                            for c in opts.element_colors
                        }
                        if step == 3
                        else {}
                    )
                    color, attrs["band"] = self._band(
                        attrs, opts, art_type, shared, tints, color
                    )
                attrs["element_color"] = color

    @log.duration
    def _band(
        self,
        attrs: Mapping[str, Any],
        opts: ArtOpts,
        art_type: str,
        shared: dict[str, Any],
        tints: dict[str, str],
        color: str,
    ) -> tuple[str, str]:
        """
        Steps 2 and 3: the band as a PNG of its own (Kodi won't reread a rewritten
        path), cached by the blur's key plus ratio, candidates, feather and inset.

        :param attrs: The art's prepared attributes (the blur's processed_path).
        :param opts: Parsed ArtOpts for this art_type.
        :param art_type: Artwork type key.
        :param shared: The serve's shared context (source contexts, blurs, alive).
        :param tints: Tint (hex) per candidate (hex) at step 3; empty at step 2.
        :param color: The step's element colour, kept when there are no tints.
        :return: (element colour, path of the band).
        """
        spec = PROCESS_SPEC["band"]
        base_ctx = shared["contexts"][art_type]
        # Fade and version are in the token, so a new band is a new file Kodi loads.
        expected = {
            **self._expected_from_spec(spec, opts=opts),
            "feather": opts.band_feather,
            "inset": opts.band_inset,
        }
        ctx = self.cache_manager.with_process_variant(
            base_ctx,
            process="band",
            expected=expected,
            folder=spec["folder"],
            suffix=spec["suffix"],
        )
        if cached := self.cache_manager.read_lookup(ctx, require=spec["require"]):
            return (
                cached["element_color"],
                cached["processed_path"],
            )

        # The band is the serve's slowest step: none for an item scrolled past.
        if not shared["alive"]():
            raise _Stopped
        # Imported here, as only a cache miss needs PIL.
        from resources.lib.art.io import write_image

        blur = shared["blurs"].get(art_type) or self._image_open(
            attrs["processed_path"]
        )
        text, image = self.processor.darken_engine.band(
            blur.convert("RGB"), opts, tints
        )
        color = text or color
        path = str(Path(spec["folder"]) / ctx.dest_thumb)
        create_dir(spec["folder"])
        write_image(path, image, "PNG", self.cfg)
        self.cache_manager.write_lookup(
            policy.filter_db_payload(
                {
                    "cache_key": ctx.cache_key,
                    "source_url": base_ctx.decoded_url,
                    "process": "band",
                    "cached_file_hash": base_ctx.cached_file_hash,
                    **expected,
                    "processed_path": path,
                    "element_color": color,
                }
            ),
            ctx.version,
        )
        return color, path

    def _background_fallback(
        self,
        *,
        art_type: str,
        processes: Iterable[str],
        source: str | None,
        opts: ArtOpts,
        shared: dict[str, Any],
    ) -> dict[str, Any] | None:
        """
        A background whose image can't be opened (a dead remote thumb) runs once more
        on the item's fanart ladder, so the backstage still gets a blur. A process
        that fails on an opened image would fail again, so it doesn't.

        :param art_type: Artwork type key; only "background" falls back.
        :param processes: Ordered process names for this art_type.
        :param source: Kodi infolabel source prefix.
        :param opts: Parsed ArtOpts whose url failed.
        :param shared: Shared context across jobs; its images hold opened sources.
        :return: Merged attributes from the fallback art, or None.
        """
        failed = shared["contexts"][art_type].source_url
        if art_type != "background" or not source or failed in shared["images"]:
            return None
        url = self._fetch_art_url("fanart", source).get("fanart")
        if not url or url == opts.url:
            return None
        log.debug(f"{self.__class__.__name__} → background fallback → {url}")
        return self._handle_jobs(
            art_type=art_type,
            processes=processes,
            source=source,
            opts=dataclasses.replace(opts, url=url),
            shared=shared,
        )

    def _expected_from_spec(
        self, spec: dict[str, Any], *, opts: ArtOpts
    ) -> dict[str, object] | None:
        """
        The spec's match fields, picked from ArtOpts.match_fields(), and its
        version; None values are left out of the key.

        :param spec: Process spec dict (may contain 'match' and 'version').
        :param opts: Parsed ArtOpts for the current art_type.
        :return: Expected cache-field values, or None if no matches apply.
        """
        fields = opts.match_fields() | {"version": spec.get("version")}
        return {
            key: value
            for key in (*spec.get("match", ()), "version")
            if (value := fields.get(key)) is not None
        } or None

    def _run_processor(
        self,
        *,
        art_type: str,
        process: str,
        art: dict[str, str],
        ctx: CacheContext,
        opts: ArtOpts,
        shared: dict[str, Any],
        folder: str | None,
    ) -> dict[str, Any] | None:
        """
        Execute a single processor step and optionally write a processed file.
        Returns only the delta fields produced by this step.

        :param art_type: Artwork type key.
        :param process: Process name to execute.
        :param art: Mapping of {resolved_key: url} for the selected artwork.
        :param ctx: CacheContext for resolving paths and hashes.
        :param opts: Parsed ArtOpts for this art_type.
        :param shared: Shared context across jobs in this call.
        :param folder: Output folder name if this process writes files.
        :return: Delta dict of produced fields, or None on failure.
        """
        from resources.lib.art.io import write_image

        processed_path = None
        process_method = getattr(self.processor, process)
        url = next(iter(art.values()))

        # Only the call that opens the source resolves and deletes it.
        source_path = ""
        if (image := shared["images"].get(url)) is None:
            source_path = self.cache_manager.source_path(ctx, shared["aside"])
            if not source_path:
                return None

        try:
            if image is None:
                draft = shared["drafts"].get(url, 0)
                if (image := self._image_open(source_path, draft)) is None:
                    return None
                shared["images"][url] = image

            result = process_method(
                image,
                opts=opts,
                attrs=shared["results"][art_type],
                blur=shared["blurs"].get(art_type),
            )
            if result is None:
                return None
            if process == "blur" and "image" in result:
                shared["blurs"][art_type] = result["image"]

            if folder and "image" in result:
                processed_path = str(Path(folder) / ctx.dest_thumb)
                create_dir(folder)
                write_image(
                    processed_path,
                    result["image"],
                    result.get("format", "PNG"),
                    self.cfg,
                )

                log.debug(
                    f"{self.__class__.__name__} → File processed: "
                    f"{url} → {processed_path}",
                )
        finally:
            # A temp copy left behind only leaks: each copy has its own name.
            if Path(source_path).is_relative_to(self.temp_folder):
                outcome = "deleted" if xbmcvfs.delete(source_path) else "cleanup failed"
                log.debug(
                    f"{self.__class__.__name__} → Temp file {outcome} → {source_path}"
                )

        meta = result.get("metadata") or {}
        return {
            **(
                {"processed_path": processed_path} if processed_path is not None else {}
            ),
            **{k: v for k, v in meta.items() if v is not None},
        }

    def _fetch_art_url(self, art_type: str, source: str) -> dict[str, str]:
        """
        Read artwork paths from Kodi infolabels and select the best candidate.

        :param art_type: Target artwork type to resolve.
        :param source: Kodi info label source prefix (e.g. "Container.ListItem").
        :return: Mapping {chosen_key: path} if found, else {}.
        """
        candidates = {
            key: path
            for key in policy.ART_SOURCE_KEYS.get(art_type, (art_type,))
            if (path := infolabel(f"{source}.Art({key})"))
        }
        log.debug(
            f"{self.__class__.__name__} → _fetch_art_url({art_type}, {source}) → {candidates=}",
        )
        return policy.resolve_art_type(candidates, art_type)

    def _image_open(self, url: str, draft: int = 0) -> Image.Image | None:
        """
        Open an image from Kodi VFS via Pillow, turned upright as Kodi draws it; a
        JPEG decodes scaled down while both sides stay at least draft.

        :param url: Kodi VFS or translated path to the image resource.
        :param draft: Side in pixels the decode must keep; 0 for full size.
        :return: PIL Image or None if missing/unsupported/unreadable.
        """
        if url.lower().endswith(".svg"):
            log.debug(f"{self.__class__.__name__} → Skipping unsupported SVG → {url}")
            return None

        from PIL import Image

        try:
            image = Image.open(xbmcvfs.translatePath(url))
            # Before the first load; formats other than JPEG ignore it.
            if draft:
                image.draft("RGB", (draft, draft))
            turn = None
            # A bad EXIF header leaves the picture as stored.
            with suppress(SyntaxError, struct.error):
                if image.format in ORIENTED:
                    turn = UPRIGHT.get(image.getexif().get(ORIENTATION))
            return image if turn is None else image.transpose(turn)

        except OSError as error:
            log.error(
                f"{self.__class__.__name__} → Unable to open image {url} → {error}",
            )
            return None
