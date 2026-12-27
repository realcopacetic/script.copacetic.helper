# author: realcopacetic

"""
The global background slideshow: picks art from the skin's chosen source and
publishes one set of window properties per slide on an interval. Run by
service/monitor.py.
"""

import random
import time
from urllib.parse import parse_qsl, quote

import xbmcvfs

from resources.lib.art import policy
from resources.lib.art.editor import ImageEditor
from resources.lib.art.opts import ArtOpts
from resources.lib.art.splash import save_splash
from resources.lib.service.kept import KEPT, PROPS, build_marks
from resources.lib.builders.builder_config import BUILDER_CONFIG
from resources.lib.shared.json import write_json
from resources.lib.shared import logger as log
from resources.lib.shared.profiles import SWITCHING
from resources.lib.shared.speed_dial import MUSIC_TYPES
from resources.lib.shared.utilities import (
    FULL_SCREEN,
    condition,
    home,
    infolabel,
    json_call,
    parse_bool,
    skin_path,
    to_int,
    url_decode_path,
    window_property,
)

# The full-screen windows that show no slide: the visualisation shows its blur.
UNSEEN = f"[{FULL_SCREEN}] + !Window.IsActive(visualisation)"


def clear_slides() -> None:
    """Clear all published slideshow props."""
    for key in PROPS:
        window_property(key)


class Slideshow:
    """
    Global background slideshow. Publishes one prop set per slide (fanart, blur,
    cropped clearlogo, title; logo and title again in alternating slots) on a
    fixed interval; all transition presentation is owned by the skin.
    """

    BATCH_SIZE = 20
    # A listing's limit comes before the art test, so sample from more.
    CUSTOM_WINDOW = 200
    DEFAULT_INTERVAL = 5
    # These paths, or an .xsp, have art per item.
    LIBRARY_PATHS = ("videodb://", "musicdb://", "library://")
    # Seconds a slide stays once a window opens on it or a full-screen window closes.
    REST = 5
    # Seconds: a slower failed slide (a dead share) waits the full interval.
    RETRY_WITHIN = 1
    # Seconds a kept slide stays for a source with nothing yet, as a server waking up.
    LATE = 60
    # Seconds until the slide after it at most, or between looks at such a source.
    KEPT_WAIT = 30

    LIBRARY_MAP = {"movies": "movies", "tvshows": "tvshows", "music": "artists"}
    TYPE_MAP = {
        "global": ("movies", "tvshows", "music"),
        "videos": ("movies", "tvshows"),
        "artists": ("music",),
    }
    # Kodi's own picture extensions, less the archive and feed types.
    PICTURE_EXTENSIONS = (
        ".png",
        ".jpg",
        ".jpeg",
        ".bmp",
        ".gif",
        ".ico",
        ".tif",
        ".tiff",
        ".tga",
        ".pcx",
        ".webp",
        ".jp2",
        ".apng",
        ".avif",
    )

    def __init__(self, kept: dict | None = None) -> None:
        """Initialise processing pipeline and scheduling state."""
        self.image_processor = ImageEditor().image_processor
        self.art = []
        self.seen = set()
        self.profile = None
        self.next_slide_at = 0.0
        # A slide came due while paused.
        self.held = False
        self.slot = infolabel("Window(home).Property(slideshow_slot)") or "b"
        self.shown = None
        # The params its darken was measured by.
        self.query = ""
        # The session's first slide becomes the next splash.
        self.splash_due = True
        # Slides are kept only once no build is due, whose dots go up before any slide.
        self.settled = False
        self.unkept, self.kept_for = None, None
        self.kept_until = None
        if kept and tuple(kept["profile"]) == (profile := self._config()):
            self.profile, self.query = profile, kept["query"]
            self.shown = kept["item"], kept["fanart"]
            self.seen.add(kept["item"]["fanart"])
            wait = min(self._interval(), self.KEPT_WAIT)
            self.next_slide_at = time.monotonic() + wait
            self.kept_until = self.next_slide_at + self.LATE

    def tick(self) -> None:
        """
        Publish the next slide on interval lapse or profile change, but let the shown
        one rest first as a window opens on it or a pause ends; when only the
        skin's params change, republish its darken, also under a paused visualisation.
        """
        if self.settled and self.unkept:
            unkept, self.unkept = self.unkept, None
            self._keep(*unkept)
        now = time.monotonic()
        # 0.0 is the service asking for a slide at once.
        forced = not self.next_slide_at or self._config() != self.profile
        due = forced or now >= self.next_slide_at
        query = infolabel("Window(home).Property(slideshow_artwork_params)")
        moved = bool(self.shown) and query != self.query
        paused = due and self._paused(forced)
        self.held |= paused
        rest = self.shown and not forced and (moved or self.held)
        if due and not paused and not rest:
            self.held = False
            self._advance(query)
            return
        # Home's exit params land under a paused visualisation too, as its floor
        # shows; nothing shows under the other full-screen windows, so that waits.
        if moved and not condition(UNSEEN):
            self._redarken(query)
        if rest and not paused:
            self.held = False
            self.next_slide_at = max(self.next_slide_at, now + self.REST)

    @staticmethod
    def _paused(forced: bool) -> bool:
        """
        True while a full-screen window or the skin (``slideshow_hold``) freezes it; unless
        ``forced``, also within a second of a key, as Kodi reads the slide on its main
        thread, and while the skin's ``slideshow_covered`` condition holds.
        """
        # One question, as each holds up Kodi's frame and a due slide asks every tick.
        waits = [FULL_SCREEN, "!String.IsEmpty(Window(home).Property(slideshow_hold))"]
        if not forced:
            covered = infolabel("Window(home).Property(slideshow_covered)")
            waits += filter(None, ("!System.IdleTime(1)", covered and f"[{covered}]"))
        return condition(" | ".join(waits))

    def _advance(self, query: str) -> None:
        """
        Refill on exhaustion or profile change (a new profile with nothing clears the
        props), publish one random slide, schedule the next from after the fetch. A
        slide failing within RETRY_WITHIN tries another next tick; a slower one waits.

        :param query: The skin's slideshow_artwork_params.
        """
        profile = self._config()
        changed = profile != self.profile
        if changed or not self.art:
            self.profile = profile
            self._fetch_batch()
        interval = self._interval()
        # Taken after the fetch, so a slow source eats no interval.
        start = time.monotonic()
        self.next_slide_at = start + interval
        if not self.art:
            if changed or self.kept_until and start >= self.kept_until:
                clear_slides()
                self.shown = self.kept_until = self.kept_for = None
                xbmcvfs.delete(KEPT)
            elif self.kept_until:
                self.next_slide_at = start + min(interval, self.KEPT_WAIT)
            # Tells the splash it needn't wait.
            window_property("slideshow_empty", value="true")
            return
        item = self.art.pop(random.randrange(len(self.art)))
        self.seen.add(item["fanart"])
        fanart = self._fanart_url(item)
        with log.muted():
            slide = self._process(item, fanart, query)
            if home().getProperty(SWITCHING):
                return
            if slide:
                self._publish(slide)
                self.shown, self.query = (item, fanart), query
                self.kept_until = None
                # Another window's darkening would show on Home at the next start.
                if condition("Window.IsActive(home)"):
                    self.unkept = item, fanart, query, slide
                if self.splash_due:
                    self.splash_due = not save_splash(
                        self.image_processor, fanart, self._splash_blur(slide, query)
                    )
            elif (end := time.monotonic()) - start >= self.RETRY_WITHIN:
                self.next_slide_at = end + interval
            elif self.art:
                self.next_slide_at = start

    def _keep(self, item: dict, fanart: str, query: str, slide: dict) -> None:
        """
        Keep a slide for the next start to show before anything is imported: the first
        of a session, and again once a build, an install or a new source rules it out.
        """
        outputs = [
            skin_path(config["write_path"]) for config in BUILDER_CONFIG.values()
        ]
        try:
            marks = build_marks(outputs)
        except OSError:
            return
        if (marks, self.profile) == self.kept_for:
            return
        record = {
            "outputs": outputs,
            "build": marks,
            "profile": self.profile,
            "item": item,
            "fanart": fanart,
            "query": query,
            "slide": slide,
        }
        write_json(xbmcvfs.translatePath(KEPT), record)
        self.kept_for = marks, self.profile

    def _config(self) -> tuple[str, str]:
        """
        Resolve the active profile (source type, custom path).

        :return: Tuple of (type, path) for the current time of day.
        """
        sfx = self._active_suffix()
        stype = infolabel(f"Skin.String(slideshow{sfx}_source)").lower() or "global"
        path = infolabel(f"Skin.String(slideshow{sfx}_path)")
        return stype, path

    def _active_suffix(self) -> str:
        """
        Choose between the two slideshow profiles by start hour.
        Profile 2 only participates when its toggle is enabled.

        :return: "" for profile 1, "2" for profile 2.
        """
        # Read as a label ("True" or empty) as a condition waits for Kodi's next frame.
        if not infolabel("Skin.HasSetting(slideshow2)"):
            return ""
        hour = time.localtime().tm_hour
        start = self._timer_hour("slideshow_start", 6)
        alt = self._timer_hour("slideshow2_start", 20)
        in_alt = (alt > start and (hour >= alt or hour < start)) or (
            alt <= start and alt <= hour < start
        )
        return "2" if in_alt else ""

    @staticmethod
    def _timer_hour(setting: str, fallback: int) -> int:
        """
        Parse the hour from an "HH:00" timer skin string.

        :param setting: Skin string name.
        :param fallback: Hour to use when the setting is unset.
        :return: Hour 0-23.
        """
        value = infolabel(f"Skin.String({setting})")
        return to_int(value.split(":")[0], fallback) if value else fallback

    def _interval(self) -> int:
        """
        Read the user-selected slide interval.

        :return: Interval in seconds.
        """
        return to_int(
            infolabel("Skin.String(slideshow_interval)"),
            self.DEFAULT_INTERVAL,
        )

    def _fetch_batch(self) -> None:
        """
        Refill self.art from the active profile's source, preferring items
        not yet shown this cycle. Seen resets when a cycle completes.
        """
        stype, path = self.profile
        self.art = []
        if stype == "custom":
            if path:
                self._fetch_custom(path)
        else:
            self._fetch_library(self._art_types(stype))
        if self.art:
            fresh = [item for item in self.art if item["fanart"] not in self.seen]
            if not fresh:
                self.seen.clear()
                fresh = self.art
            self.art = fresh
        if len(self.art) > self.BATCH_SIZE:
            self.art = random.sample(self.art, self.BATCH_SIZE)
        log.debug(f"{self.__class__.__name__} → Fetched {len(self.art)} items")

    def _art_types(self, stype: str) -> list[str]:
        """
        Map a source type to library query targets, filtered by content presence.

        :param stype: Source type from skin settings.
        :return: List of JSON-RPC method suffixes (e.g. "movies", "artists").
        """
        return [
            self.LIBRARY_MAP[key]
            for key in self.TYPE_MAP.get(stype, (stype,))
            if key in self.LIBRARY_MAP and condition(f"Library.HasContent({key})")
        ]

    def _fetch_library(self, art_types: list[str]) -> None:
        """
        Fetch random art batches from the video/music libraries.

        :param art_types: Library targets from _art_types().
        """
        for art_type in art_types:
            dbtype = "Audio" if art_type == "artists" else "Video"
            query = json_call(
                f"{dbtype}Library.Get{art_type}",
                properties=["art"],
                sort={"method": "random"},
                limit=self.BATCH_SIZE,
                parent="slideshow_fetch",
            )
            self.art.extend(
                {
                    "title": result.get("label", ""),
                    "type": art_type.removesuffix("s"),
                    **result["art"],
                }
                for result in query.get("result", {}).get(art_type, [])
                if result.get("art", {}).get("fanart")
            )

    def _fetch_custom(self, path: str) -> None:
        """
        Fetch art from a user path (library node, xsp, plugin, folder) in a
        single directory listing. A picture file with no art is its own fanart.
        Outside the library, more entries are listed than a batch needs.

        :param path: Custom source path from skin settings.
        """
        # Kodi reads a protocol in any case (CURL::SetProtocol lower-cases it).
        lowered = path.lower()
        library = lowered.startswith(self.LIBRARY_PATHS) or lowered.endswith(".xsp")
        query = json_call(
            "Files.GetDirectory",
            params={"directory": path, "properties": ["art"]},
            sort={"method": "random"},
            limit=self.BATCH_SIZE if library else self.CUSTOM_WINDOW,
            parent="slideshow_fetch",
        )
        for result in query.get("result", {}).get("files", []):
            art, file = result.get("art", {}), result["file"]
            picture = file.lower().endswith(self.PICTURE_EXTENSIONS) and (
                # Wrapped like Kodi's own art.
                f"image://{quote(file, safe='')}/"
            )
            if fanart := art.get("fanart") or art.get("thumb") or picture:
                self.art.append(
                    {
                        "title": result.get("label", ""),
                        "type": result["type"],
                        **art,
                        "fanart": fanart,
                    }
                )

    def _process(self, item: dict, fanart: str | None, query: str) -> dict | None:
        """
        Blur and darken the fanart and crop and measure the clearlogo through the
        shared cache. Background opts come from the skin-declared params.

        :param item: Art dict from the fetch batch.
        :param fanart: Fanart URL picked from the item's art set.
        :param query: The skin's slideshow_artwork_params.
        :return: Slide dict with fanart/blur/darken/clearlogo/title, or None.
        """
        if not fanart:
            return None
        clearlogo = item.get("clearlogo")
        params = dict(parse_qsl(query))
        if item.get("type") in MUSIC_TYPES and params.get("music_clearlogo") == "false":
            clearlogo = None
        params["background_url"] = fanart
        if "background_blur" not in params:
            params["background_blur"] = "true"
        background = ArtOpts.from_params(params, "background")
        art_opts = {"background": background}
        jobs = {}
        # A plain slide with nothing to measure never opens its fanart.
        if run := [
            p for p in policy.ART_PROCESS_MAP["background"] if background.enabled(p)
        ]:
            jobs["background"] = run
        if clearlogo:
            art_opts["clearlogo"] = ArtOpts.from_params(
                {"clearlogo_url": clearlogo, "clearlogo_crop": "true"},
                "clearlogo",
            )
            jobs["clearlogo"] = policy.ART_PROCESS_MAP["clearlogo"]
        processed = self.image_processor(jobs=jobs, art_opts=art_opts)
        # A multiimage needs the plain path.
        plain = url_decode_path(fanart)
        if not (blur := processed.get("background") or background.plain and plain):
            return None
        darken = processed.get("background_darken")
        return {
            "fanart": plain,
            "blur": blur,
            "clearlogo": processed.get("clearlogo"),
            "darken": str(darken) if darken is not None else None,
            "title": item.get("title", ""),
        }

    @staticmethod
    def _splash_blur(slide: dict, query: str) -> str | None:
        """
        The slide's own blur for the splash, when the skin's params ask for it
        (``splash_slide_blur=true``) and the slide was blurred, not served plain.

        :param slide: Slide dict from _process().
        :param query: The skin's slideshow_artwork_params.
        :return: The blur's path, or None for save_splash's own blur.
        """
        wanted = parse_bool(dict(parse_qsl(query)).get("splash_slide_blur"))
        return slide["blur"] if wanted and slide["blur"] != slide["fanart"] else None

    @staticmethod
    def _fanart_url(item: dict) -> str | None:
        """
        Pick a random fanart from the item's art (multiart and a parent show's or
        artist's included, not its movie set's), the whole picture for a picture's
        thumb. Left wrapped: the cache decodes it once.

        :param item: Art dict from the fetch batch.
        :return: Fanart URL as JSON-RPC wraps art, or None.
        """
        fanarts = [
            value
            for key, value in item.items()
            if "fanart" in key and not key.startswith("set.")
        ]
        if not fanarts:
            return None
        return random.choice(fanarts).removesuffix("transform?size=thumb")

    def _redarken(self, query: str) -> None:
        """
        Republish the current slide's darken and blur by new params, through the same
        cached serve; its fanart, logo, title and slot stay as published.

        :param query: The skin's slideshow_artwork_params.
        """
        self.query = query
        with log.muted():
            if slide := self._process(*self.shown, query):
                window_property("slideshow_darken", value=slide["darken"])
                # Kodi ignores an unchanged path; a plain or blur switch lands now.
                window_property("slideshow_blur", value=slide["blur"])

    def _publish(self, slide: dict) -> None:
        """
        Write the slide to window props, then its clearlogo and title to the idle
        slot and flip slideshow_slot to it last, so the skin still holds the
        outgoing pair. Falsy values clear their prop.

        :param slide: Slide dict from _process().
        """
        self.slot = "a" if self.slot == "b" else "b"
        window_property("slideshow_empty")
        for key in ("fanart", "blur", "darken", "clearlogo", "title"):
            window_property(f"slideshow_{key}", value=slide[key])
        for key in ("clearlogo", "title"):
            window_property(f"slideshow_{key}_{self.slot}", value=slide[key])
        window_property("slideshow_slot", value=self.slot)
