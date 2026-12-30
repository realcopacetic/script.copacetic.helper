# author: realcopacetic

"""
Info text: an item's metadata, its Wikidata band and story, and the art
gallery's details, artist and search rails. Mixed into PluginHandlers.
"""

from __future__ import annotations

import math
import random
import re
from datetime import date
from functools import cached_property
from typing import Any, Callable

from xbmc import ENGLISH_NAME, convertLanguage

from resources.lib.library.library import DirectoryItem
from resources.lib.library.music import (
    PEOPLE,
    artist_albums,
    artist_identity,
    artist_years,
    library_artist_ids,
)
from resources.lib.library.setter import apply_videoinfotag, set_items
from resources.lib.shared.chips import chip_shifts, fit_chips, genre_paths
from resources.lib.shared.metadata import DataHandler, merge_metadata
from resources.lib.shared import logger as log
from resources.lib.shared.parser import parse_plugin_argv
from resources.lib.shared.paths import folder, walkable
from resources.lib.shared.speed_dial import MUSIC_TYPES
from resources.lib.shared.text import (
    clamp_text,
    fit_lines,
    plain_text,
    single_quotes,
    skin_metric,
)
from resources.lib.shared.utilities import (
    ADDON,
    clipped,
    file_label,
    home,
    infolabel,
    kodi_major,
    library_details,
    parse_bool,
    plugin_path,
    session_salt,
    to_float,
    to_int,
    window_property,
)
from resources.lib.plugin.areas.base import SEARCH_LIMIT

SHOW_PARTS = ("season", "episode")
STORIES = ("movie", "tvshow", *SHOW_PARTS)


class MetadataHandlers:
    """
    info=metadata and the art gallery's art_details, art_artist, art_search, art_rail.
    """

    def _info_swapped(self) -> bool:
        """
        Kodi's own Information (a rail's context menu) swaps the open dialog's item
        with no onload to record it: hand the item to info_swap, as a rail click.

        :return: True when the dialog is about to reopen.
        """
        current = infolabel("Window(home).Property(info_current)")
        key = self._item_key()
        if (
            not current
            or key == current
            or infolabel("Window(home).Property(info_hop)")
        ):
            return False
        window_property("info_hop", value="forward")
        log.execute(f"RunScript(script.copacetic.helper,action=info_swap,key={key})")
        return True

    def _probe_text(self, param: str) -> str:
        """The label of the probe control a URL param names; empty if it names none.

        :param param: URL param holding the control id.
        :return: The control's label.
        """
        label_id = to_int(self.params.get(param, 0))
        return infolabel(f"Control.GetLabel({label_id})") if label_id else ""

    def _apply_truncated_label(
        self,
        data: dict[str, Any],
        *,
        target: str,
        default_text: str | None = None,
        probe: bool = True,
        probed: str = "",
    ) -> None:
        """Attach a truncated label to a metadata dict.
        Text precedence: truncate_label, truncate_label_id probe, default_text, Plot.
        Geometry is measured plugin-side against the declared skin font.

        :param data: Metadata dict to update in place.
        :param target: ListItem infolabel prefix for plot fallback.
        :param default_text: Optional plot to use before infolabel fallback.
        :param probe: Whether to use the truncate_label_id probe.
        :param probed: The truncate_label_id probe's text, read before any wait.
        """
        truncate_width = to_int(self.params.get("truncate_width", 0))
        truncate_font = self.params.get("truncate_font", "")
        if not truncate_width:
            return
        if not truncate_font:
            log.warning(
                f"{self.__class__.__name__} → truncate_width without "
                f"truncate_font; skipping"
            )
            return

        truncate_label = (
            self.params.get("truncate_label")
            or (probed if probe else "")
            or default_text
            or infolabel(f"{target}.Plot")
        )
        if not truncate_label:
            return

        truncated = clamp_text(
            text=truncate_label,
            font=truncate_font,
            max_width=truncate_width,
            max_lines=to_int(self.params.get("truncate_lines"), 3),
        )

        props = data.setdefault("properties", {})
        props["truncated_label"] = truncated

    def _apply_truncated_title(self, data: dict[str, Any], title: str) -> None:
        """Attach the title cut with an ellipsis, only if it overflows: a title that
        fits sets nothing, so the skin's live text never changes.

        :param data: Metadata dict to update in place.
        :param title: The truncate_title_id probe's text; empty does nothing.
        """
        width = to_int(self.params.get("truncate_title_width", 0))
        if not (title and width):
            return
        if not (font := self.params.get("truncate_title_font", "")):
            log.warning(
                f"{self.__class__.__name__} → truncate_title_width without "
                f"truncate_title_font; skipping"
            )
            return
        truncated = clamp_text(
            text=title,
            font=font,
            max_width=width,
            max_lines=to_int(self.params.get("truncate_title_lines"), 3),
            sentences=False,
        )
        if truncated.replace("[CR]", " ") != title:
            data.setdefault("properties", {})["truncated_title"] = truncated

    @log.duration
    def metadata(self) -> list[DirectoryItem] | None:
        """
        Cleaned metadata on a helper list item; aborts if focus changes. Its opt-in
        params are listed in resources/docs/plugins/metadata.md.

        :return: List of directory items for Kodi, or None if aborted/failed.
        """
        if self.dialog and not self._info_on_top():
            return
        if self.item and self._info_swapped():
            return
        guard = self._guard()
        if not guard.alive():
            return

        # Read before the TMDb wait, during which a probe can follow a rail elsewhere.
        caption = self._probe_text("truncate_label_id")
        title = self._probe_text("truncate_title_id")
        target = self.target_item
        counts = parse_bool(self.params.get("name_counts"), True)
        data = self._library_data(target, counts)
        # The caption probe holds the item's own plot: the line is cut in its place.
        previously, gone = self._previously(target)
        if previously:
            data["Plot"], caption = previously, ""

        if not guard.alive():
            return

        self._genre_props(data["properties"])
        own_plot, own_tagline = data["Plot"], data["TagLine"]
        data, language = self._tmdb_story(data)
        # Omega's library keeps no show tagline (Kodi 22 scrapes one): TMDb's is used.
        if self.dbtype == "tvshow" and not own_tagline and data["TagLine"]:
            data["properties"]["tagline"] = data["TagLine"]
        self._story_props(data, target, counts, language)
        data["properties"] |= self._recap() or {"recap_ago": gone}

        if not guard.alive():
            return

        # Some types skip the probe, as a season's reads its show's plot.
        skip = self.params.get("truncate_probe", "true")
        self._apply_truncated_label(
            data,
            target=target,
            default_text=data.get("Plot"),
            probe=skip != self.dbtype
            and (skip != "false" or self.dbtype in MUSIC_TYPES)
            and (bool(own_plot) or not data.get("Plot")),
            probed=caption,
        )
        self._apply_truncated_title(data, title)
        if self.params.get("tagline_quotes") == "single" and data["TagLine"]:
            data["properties"]["clean_tagline"] = single_quotes(data["TagLine"])

        return set_items([data], tag_applier=apply_videoinfotag)

    def _library_data(self, target: str, counts: bool) -> dict:
        """
        The item's library metadata, with the picks, chips and counts the params ask.
        """
        aliases = self.params.get("genre_aliases", "")
        pick = self.params.get("random_pick", "")
        return DataHandler(
            target=target,
            dbtype=self.dbtype,
            dbid=self.dbid,
        ).fetch_data(
            random_pick=("director", "genre") if parse_bool(pick) else pick.split(","),
            genre_aliases=[p.split(":", 1) for p in aliases.split(",") if p],
            genre_chips=to_int(self.params.get("genre_chips")),
            genre_row=to_int(self.params.get("genre_row")),
            mood_chips=to_int(self.params.get("mood_chips")),
            album_format=parse_bool(self.params.get("album_format")),
            most_played=parse_bool(self.params.get("most_played")),
            compilation_artists=parse_bool(self.params.get("compilation_artists")),
            name_counts=counts,
            one_track_album=parse_bool(self.params.get("one_track_album")),
            artist_links=to_int(self.params.get("artist_links")),
        )

    def _genre_props(self, props: dict) -> None:
        """
        Add the genre row's chip shifts and genre paths to props, when asked.
        """
        if row := to_int(self.params.get("genre_row")):
            names = [
                props[key] for n in range(1, row + 1) if (key := f"genre_{n}") in props
            ]
            if chip := self._chip_width("chip_"):
                gap = to_float(self.params.get("chip_gap"))
                props |= chip_shifts("genre", names, chip, gap)
            if parse_bool(self.params.get("genre_paths")):
                props |= genre_paths(self.dbtype, names)

    def _tmdb_story(self, data: dict) -> tuple[dict, str]:
        """
        data enriched from TMDb (the item, or a season's show) as the params ask, and
        the original language for the story chip ("" when not asked).
        """
        enrich_with_tmdb = parse_bool(self.params.get("enrich_with_tmdb"))
        tmdb_art = enrich_with_tmdb and parse_bool(self.params.get("tmdb_art"))
        wants_language = (
            self.dbtype in STORIES
            and parse_bool(self.params.get("original_language"))
            and to_float(self.params.get("story_width"))
            and self._chip_width("story_chip_")
            and parse_bool(self.params.get("wikidata"))
            and ADDON.getSettingBool("wikidata")
        )
        tmdb_found, tmdb_read = None, False
        if enrich_with_tmdb:
            # The one request also caches the art entry get_extra_multiart reads.
            masked = self.dbtype == "tvshow" or bool(wants_language)
            tmdb_item, asked = self._get_tmdb_item(
                append_artwork=tmdb_art, aside=self.again, masked=masked
            )
            tmdb_found, tmdb_read = tmdb_item, self.dbtype != "season"
            if tmdb_item:
                data = self._merge_tmdb(data, tmdb_item)
            if asked and masked:
                data["properties"]["tmdb_pending"] = "true"
        creators = parse_bool(self.params.get("show_creators"))
        if self.dbtype == "season" and (creators or enrich_with_tmdb or wants_language):
            masked = creators or bool(wants_language)
            show, asked = self._get_tmdb_item(
                append_artwork=False, aside=self.again, show=True, masked=masked
            )
            tmdb_found, tmdb_read = show, True
            # Kodi keeps no writers for a season, so it takes its show's.
            if creators:
                data["Writers"] = data["Writers"] or (show or {}).get("Writers", [])
            if asked and masked:
                data["properties"]["tmdb_pending"] = "true"
        language = ""
        if wants_language:
            if not tmdb_read:
                tmdb_found, asked = self._get_tmdb_item(
                    append_artwork=False,
                    aside=self.again,
                    show=self.dbtype in SHOW_PARTS,
                    masked=True,
                )
                if asked:
                    data["properties"]["tmdb_pending"] = "true"
            language = self._language(tmdb_found)
        return data, language

    def _merge_tmdb(self, data: dict, tmdb_item: dict) -> dict:
        """
        data with TMDb's item merged in: the library's own text kept, and the trailer
        picked as the params ask.
        """
        trailers = tmdb_item["properties"].pop("tmdb_trailers", "")
        if trailers and parse_bool(self.params.get("random_trailer")):
            # Seeded per item and Kodi session, so the pick holds until Kodi restarts.
            rng = random.Random(f"{session_salt()}:{trailers}")
            tmdb_item["Trailer"] = rng.choice(trailers.split(" | "))
        if parse_bool(self.params.get("tmdb_trailer_only")):
            tmdb_item = {"Trailer": tmdb_item.get("Trailer")}
        # Library plot, title and tagline keep their language; trailer files play first.
        fill_only = ("Plot", "Title", "TagLine", "Trailer")
        # Omega gives seasons their show's plot; Kodi 22 stores a season's own.
        if self.dbtype == "season" and kodi_major() < 22:
            fill_only = fill_only[1:]
        online = data["Trailer"].startswith(("plugin://", "http://", "https://"))
        if online and parse_bool(self.params.get("prefer_tmdb_trailer")):
            fill_only = fill_only[:-1]
        return merge_metadata(
            base=data,
            incoming=tmdb_item,
            prefer_incoming=True,
            fill_only=fill_only,
            ignore_keys=("art", "file"),
        )

    def _story_props(
        self, data: dict, target: str, counts: bool, language: str
    ) -> None:
        """
        Add the story and heading properties to data: Wikidata, bio, band info, heading
        lines, the set's short name, an artist's years and albums, as the params ask.
        """
        if parse_bool(self.params.get("wikidata")):
            data["properties"] |= self._wikidata(
                data["Title"], data["Writers"], counts, language
            )
        about = self.dbtype in ("album", "song")
        if about and parse_bool(self.params.get("story_bio")):
            data["properties"] |= self._bio(self.dbtype, self._about())
        if parse_bool(self.params.get("story_info")):
            data["properties"] |= self._band_info(data["properties"])
        heading = data["TagLine"] or data["Title"] or data["label"]
        data["properties"] |= self._heading_lines(heading)
        if (suffix := self.params.get("set_suffix")) and (
            collection := infolabel(f"{target}.Set")
        ):
            trim = collection.casefold().endswith(f" {suffix}".casefold())
            short = collection[: -len(suffix) - 1] if trim else collection
            data["properties"]["set_name"] = short
        if self.dbtype == "artist" and (present := self.params.get("years_present")):
            fields = ("yearsactive", "type", "born", "formed", "died", "disbanded")
            artist = {f: infolabel(f"{target}.Property(artist_{f})") for f in fields}
            data["properties"]["artist_years"] = artist_years(artist, present)
        if self.dbtype == "artist" and parse_bool(self.params.get("album_count")):
            artistid = to_int(self.dbid)
            if albums := artist_albums(artistid, "metadata", ["artistid"]):
                data["properties"]["album_count"] = str(len(albums))

    def _wikidata(
        self, title: str, writers: list[str], counts: bool, language: str = ""
    ) -> dict[str, str]:
        """
        A film's, show's (a season's or episode's: its show's), artist's or album's
        Wikidata details as wikidata_* properties, while the setting is on: kept ones
        only, a missing or stale one asked aside for a served call (wikidata_pending).

        :param title: The item's title, for the story band's wording.
        :param writers: The item's writers: a show's creators, TMDb's.
        :param counts: Whether Labels and Instruments count the rest (+N).
        :param language: Its original language for the story band; "" for none.
        :return: The properties; none for an item with no TMDb, IMDb or MusicBrainz id.
        """
        from resources.lib.shared import wikidata_details as wd

        width = to_float(self.params.get("story_width"))
        chip = self.dbtype in STORIES and width and self._chip_width("story_chip_")
        if not chip and (
            self.dbtype == "episode" or self.dbtype == "season" and writers
        ):
            return {}
        if not (details := self._details):
            return {}
        found, fresh = details
        properties = wd.properties(self.dbtype, found, counts)
        # Wikidata's creators stand in only for a show TMDb names none for.
        if writers:
            properties.pop("wikidata_created_by", None)
        if based := properties.get("wikidata_based_on"):
            properties["wikidata_based_on"] = self._one_line(based)
        if chip:
            properties |= self._story(found or {}, title, chip, width, language)
        if self.dbtype == "artist":
            kind = infolabel(f"{self.target_item}.Property(artist_type)")
            person = kind.casefold() in PEOPLE
            own = infolabel(f"{self.target_item}.Property(artist_instrument)")
            if own or not person:
                properties.pop("wikidata_instruments", None)
            if (place := properties.get("wikidata_place")) and (
                chips := to_int(self.params.get("place_chips"))
            ):
                dates = ("born", "formed") if person else ("formed", "born")
                labels = (f"{self.target_item}.Property(artist_{d})" for d in dates)
                date = next(filter(None, map(infolabel, labels)), "")
                properties["wikidata_place"] = clipped(place, chips - len(date))
            line = "member_of" if person else "members"
            properties |= self._bio("artist", found or {}, line)
        if not fresh and self.again:
            # A settled property of its own, so TMDb's wait never waits on this one.
            settled = self.again.settled and f"{self.again.settled}_wikidata"
            again = self.again._replace(settled=settled)
            wd.ASIDES.ask(self._wikidata_key, again, found, masked=True)
            properties["wikidata_pending"] = "true"
        return properties

    def _story(
        self,
        found: dict[str, Any],
        title: str,
        chip: Callable[[str], float],
        width: float,
        language: str,
    ) -> dict[str, str]:
        """
        A film's or show's story band (wikidata_details.story_chips; a season's or
        episode's: its show's, by its title and year) fitted to the width, as _band
        spaces it, a column at least as wide as its story_caption_{column}.

        :param found: The kept details; {} for none.
        :param title: The item's title.
        :param chip: A chip's width.
        :param width: The band's width.
        :param language: Its original language; "" for none.
        :return: The band's wikidata_{column}_{n} and {column}_caption_wide properties;
            with story_paths, each {n}_path and wikidata_band_links.
        """
        from resources.lib.shared import story_links
        from resources.lib.shared import wikidata_details as wd

        if self.dbtype in SHOW_PARTS:
            title, year = self._show.get("title", ""), self._show.get("year", 0)
        else:
            year = to_int(infolabel(f"{self.target_item}.Year"))
        film = self.dbtype == "movie"
        collection = infolabel(f"{self.target_item}.Set") if film else ""
        paths = self._story_paths(found)
        first = paths.get("about", {})
        columns = wd.story_chips(found, title, year, collection, language, first)
        drops = () if parse_bool(self.params.get("story_scroll")) else wd.DROPS
        sizes = chip, width, *self._band(wd.COLUMNS)
        band = wd.fit_band(columns, *sizes, drops)
        opened = {
            f"{key}_path": path
            for key, name in band.items()
            if (chip := wd.BAND_CHIP.fullmatch(key))
            for kind in ["about" if name in columns["period"] else chip[1]]
            if (path := paths.get(story_links.KINDS.get(kind), {}).get(name))
        }
        return band | self._opened(band, opened, sizes)

    def _story_paths(self, found: dict[str, Any]) -> dict[str, dict[str, str]]:
        """
        With story_paths, the lists the item's chips open (story_links.paths), the
        library looked over aside for a served call if that's due.

        :param found: The kept details; {} for none.
        :return: By kind of link, each value's path by its label; {} without it.
        """
        from resources.lib.shared import story_links

        if not parse_bool(self.params.get("story_paths")):
            return {}
        # Before the paths, or links landing in between go unnoticed.
        due = self.again and not story_links.checked()
        paths = story_links.paths(self._wikidata_key, found)
        if due:
            story_links.ask(self._wikidata_key, found, paths, self.again)
        return paths

    @staticmethod
    def _opened(
        band: dict[str, str], opened: dict[str, str], sizes: tuple
    ) -> dict[str, str]:
        """
        A band's {chip}_path properties, and wikidata_band_links while the first shows.

        :param band: The fitted band.
        :param opened: The paths, by property.
        :param sizes: The band's chip, width, gaps and captions (first_in_view's).
        :return: The properties.
        """
        from resources.lib.shared.wikidata_details import first_in_view

        seen = first_in_view(band, {key[:-5] for key in opened}, *sizes)
        return opened | ({"wikidata_band_links": "true"} if seen else {})

    @staticmethod
    def _language(tmdb_item: dict[str, Any] | None) -> str:
        """
        A TMDb entry's original language by its English name, as Kodi names it (TMDb's
        own "cn" too); "" for English, no entry, or an unknown code.
        """
        code = (
            tmdb_item["properties"].get("tmdb_original_language") if tmdb_item else ""
        )
        if code == "cn":
            # TMDb's "cn" isn't ISO 639-1, so Kodi can't name it.
            return "Cantonese"
        return convertLanguage(code, ENGLISH_NAME) if code and code != "en" else ""

    def _bio(self, kind: str, found: dict[str, Any], line: str = "") -> dict[str, str]:
        """
        With story_bio, a Biography tab's line, wikidata_{line} (its names cut to one
        line as Based on is), and a Biography or About tab's band
        (wikidata_details.bio_band) fitted as the story band is, in its params; with
        story_paths, an artist's awards' paths.

        :param kind: artist, painter, painting, album or song (wikidata_details.BIOS).
        :param found: The details: the line's and each column's labels by key.
        :param line: The line's key: members or member_of; "" for none (About).
        :return: The properties; none without story_bio.
        """
        from resources.lib.shared import wikidata_details as wd
        from resources.lib.shared.story_links import ARTIST_AWARD

        if not parse_bool(self.params.get("story_bio")):
            return {}
        names = line and wd.joined(found.get(line, []), found.get(f"{line}_cut", False))
        properties = {f"wikidata_{line}": self._one_line(names)} if names else {}
        if (width := to_float(self.params.get("story_width"))) and (
            chip := self._chip_width("story_chip_")
        ):
            sizes = chip, width, *self._band(wd.BIOS[kind][0])
            scroll = parse_bool(self.params.get("story_scroll"))
            band = wd.bio_band(kind, found, *sizes, scroll)
            properties |= band
            if kind == "artist":
                paths = self._story_paths(found).get(ARTIST_AWARD, {})
                opened = {f"{k}_path": paths[v] for k, v in band.items() if v in paths}
                properties |= self._opened(band, opened, sizes)
        return properties

    def _about(self) -> dict[str, list[str]]:
        """
        An album's or song's About band columns (wikidata_details.BIOS): a chip a
        library value, an album's original date only where it isn't its release
        date; with wikidata an album's awards, as kept.

        :return: Each column's chips.
        """

        def chips(label: str) -> list[str]:
            text = infolabel(f"{self.target_item}.{label}")
            return text.split(" / ") if text else []

        if self.dbtype == "album":
            date = infolabel(f"{self.target_item}.OriginalDate")
            # Compared as stored (ISO), since Kodi localises only a full date.
            original = self._album.get("originaldate", "")
            released = self._album.get("releasedate", "")
            same = released and (
                released.startswith(original) or original.startswith(released)
            )
            columns = {
                "original_date": [date] if original and not same else [],
                "theme": chips("Property(album_theme)"),
            }
        else:
            roles = ("Lyricist", "Producer")
            columns = {role.lower(): chips(f"Property(Role.{role})") for role in roles}
        columns["mood"] = chips("Mood")
        if parse_bool(self.params.get("wikidata")):
            columns["awards"] = self._kept_details.get("awards", [])
        return columns

    def _band_info(self, properties: dict[str, str]) -> dict[str, str]:
        """
        story_info: the library item a band chip names, beside it as {chip}_dbtype and
        {chip}_dbid: an artist column's artist (wikidata_details.ARTISTS), Part of's set.

        :param properties: The served properties, the band's chips among them.
        :return: The properties; none for a chip the library doesn't hold.
        """
        from resources.lib.shared import wikidata_details as wd

        named = {
            key: name
            for key, name in properties.items()
            if (chip := wd.BAND_CHIP.fullmatch(key)) and chip[1] in wd.ARTISTS
        }
        found = {}
        if named:
            mbids = self._kept_details.get("influence_mbids", {})
            ids = library_artist_ids({*named.values()}, mbids, "metadata")
            found = {
                key: ("artist", ids[name]) for key, name in named.items() if name in ids
            }
        if "wikidata_part_of_1" in properties and (
            set_id := infolabel(f"{self.target_item}.SetId")
        ):
            found["wikidata_part_of_1"] = ("set", set_id)
        return {
            f"{key}_{field}": str(value)
            for key, item in found.items()
            for field, value in zip(("dbtype", "dbid"), item)
        }

    def _band(
        self, columns: tuple[str, ...]
    ) -> tuple[tuple[float, float], dict[str, float]]:
        """
        A band's gaps, story_gap between columns and story_chip_gap between chips,
        and its columns' story_caption_{column} widths in story_caption_font.

        :param columns: The band's columns' keys.
        :return: The gaps, and each captioned column's caption width.
        """
        gaps = tuple(
            to_float(self.params.get(f"story_{k}")) for k in ("gap", "chip_gap")
        )
        font = self.params.get("story_caption_font")
        if not (font and (metric := skin_metric(font))):
            return gaps, {}
        return gaps, {
            key: metric.getlength(text)
            for key in columns
            if (text := self.params.get(f"story_caption_{key}"))
        }

    def _one_line(self, text: str) -> str:
        """
        Text cut to one line at a word in based_on_font at based_on_width, as the
        line under the Plot tab's text (Based on) draws it; as it is without both.
        """
        if (room := to_float(self.params.get("based_on_width"))) and (
            metric := skin_metric(self.params.get("based_on_font", ""))
        ):
            return fit_lines(metric, text, room, 1, sentences=False)[0]
        return text

    def _heading_lines(self, heading: str) -> dict[str, str]:
        """
        heading_lines: the lines (1 or 2) a heading takes in heading_font at
        heading_width as Kodi wraps it, so a skin can size what sits under it.

        :param heading: The heading's text, as an infolabel returns it.
        :return: The property; none without both params, or for no heading.
        """
        if (
            (width := to_float(self.params.get("heading_width")))
            and (metric := skin_metric(self.params.get("heading_font", "")))
            and (text := plain_text(heading))
        ):
            lines = fit_lines(metric, text, width, 2, sentences=False)
            return {"heading_lines": str(len(lines))}
        return {}

    def _chip_width(self, prefix: str) -> Callable[[str], float] | None:
        """
        A chip's width as Kodi sizes a button to its text: {prefix}font's text (in
        capitals with {prefix}upper), {prefix}padding each side, {prefix}max at most.

        :param prefix: The params' prefix, e.g. "chip_" or "story_chip_".
        :return: The width of a chip of a text; None for an unknown font.
        """
        if not (metric := skin_metric(self.params.get(f"{prefix}font", ""))):
            return None
        upper = parse_bool(self.params.get(f"{prefix}upper"))
        padding = 2 * to_float(self.params.get(f"{prefix}padding"))
        widest = to_float(self.params.get(f"{prefix}max"), math.inf)
        return lambda chip: min(
            metric.getlength(chip.upper() if upper else chip) + padding, widest
        )

    @cached_property
    def _wikidata_key(self) -> tuple[str, ...] | None:
        """
        The item's details key (wikidata_details.kept) by its ids: a film's or show's
        TMDb and IMDb ids (a season's or episode's show's), an artist's MusicBrainz
        id, an album's release group.

        :return: The key; None for another type or an item with no id.
        """
        from resources.lib.shared.wikidata_details import video_key

        if self.dbtype in ("movie", "tvshow"):
            uniqueid = {
                name: infolabel(f"{self.target_item}.UniqueID({name})")
                for name in ("tmdb", "imdb")
            }
            return video_key(self.dbtype, uniqueid)
        elif self.dbtype in SHOW_PARTS:
            # Seasons and episodes have no Wikidata entry of their own.
            return video_key("tvshow", self._show.get("uniqueid", {}))
        elif self.dbtype == "artist":
            ids = [(artist_identity(to_int(self.dbid), "metadata") or ("", ""))[1]]
        elif self.dbtype == "album":
            ids = [self._album.get("musicbrainzreleasegroupid", "")]
        else:
            return None
        return (self.dbtype, *ids) if any(ids) else None

    @cached_property
    def _details(self) -> tuple[dict[str, Any] | None, bool] | None:
        """
        The item's Wikidata details as kept, and whether they're fresh, read once a
        serve (wikidata_details.kept); None with the setting off or no id.
        """
        from resources.lib.shared import wikidata_details as wd

        if wd.wanted() and (key := self._wikidata_key):
            return wd.kept(key)
        return None

    @property
    def _kept_details(self) -> dict[str, Any]:
        """The item's kept Wikidata details for their links; {} for none."""
        return (self._details or (None,))[0] or {}

    @property
    def _show_id(self) -> int:
        """A season's or episode's library show id; 0 with no library show."""
        # A favourite's season (a helper item) has only Property(tvshowid).
        return to_int(
            infolabel(f"{self.target_item}.TvShowDBID")
            or infolabel(f"{self.target_item}.Property(tvshowid)")
        )

    @cached_property
    def _show(self) -> dict[str, Any]:
        """
        A season's or episode's library show: its ids, title and year, for its
        Wikidata details and story band; {} with no library show.
        """
        if not (show_id := self._show_id):
            return {}
        fields = ["uniqueid", "title", "year"]
        return library_details("tvshow", show_id, fields, "metadata") or {}

    @cached_property
    def _left(self) -> Any:
        """
        Where a show, or a season's or episode's show, was left (a recap.Recap), once
        its last play is recap_after days old; None before that, or with none watched.
        """
        after = to_int(self.params.get("recap_after"))
        if not after or self.dbtype not in ("tvshow", *SHOW_PARTS):
            return None
        from resources.lib.shared import recap

        show_id = to_int(self.dbid) if self.dbtype == "tvshow" else self._show_id
        count = to_int(self.params.get("recap_episodes")) or recap.EPISODES
        found = show_id and recap.recap(
            recap.played(show_id, count), date.today(), count
        )
        return found if found and found.told and found.days >= after else None

    def _recap(self) -> dict[str, str]:
        """recap=true: a left show's recap, recap_ago and recap_stopped."""
        if not parse_bool(self.params.get("recap")) or not (found := self._left):
            return {}
        from resources.lib.shared import recap

        return recap.properties(found, self.params)

    def _previously(self, target: str) -> tuple[str, str]:
        """
        recap_previously: for an unwatched episode its left show goes on with, the last
        watched episode's plot in a line, to show in place of its own, and how long ago.
        """
        if (
            "recap_previously" not in self.params
            or self.dbtype != "episode"
            or to_int(infolabel(f"{target}.PlayCount"))
            or not (found := self._left)
        ):
            return "", ""
        from resources.lib.shared import recap

        season, number = (
            to_int(infolabel(f"{target}.{label}")) for label in ("Season", "Episode")
        )
        if not recap.follows(found, to_int(self.dbid), season, number):
            return "", ""
        line = recap.previously(found, self.params, infolabel(f"{target}.Title"))
        return line, recap.ago(found.days, self.params)

    @cached_property
    def _album(self) -> dict[str, Any]:
        """An album's release group and its dates as stored (ISO); {} for none."""
        properties = ["musicbrainzreleasegroupid", "originaldate", "releasedate"]
        return library_details("album", to_int(self.dbid), properties, "metadata") or {}

    def art_details(self) -> list[DirectoryItem]:
        """
        A picture's details as art_* properties: its folder's details.json entry over
        its painting from Wikidata, looked up while the wikidata setting is on; a
        folder's own entry; the listing's state as Home properties. A plugin call
        reads kept verdicts only: the look-ups are the service's.

        :return: One item, its properties empty for no entry and no match (yet).
        """
        from resources.lib.shared import art_details as art
        from resources.lib.shared import details

        item = {"file": plugin_path("art_details"), "properties": {}}
        # Raw, as in clean_name: decoding again would split a name at its encoded "?".
        raw = parse_plugin_argv(["", "", self.query], raw={"folder", "path"})
        listing, path = raw.get("folder"), raw.get("path", "")
        on = ADDON.getSettingBool("wikidata")
        folders = art.marked() if on else []
        if listing is not None:
            # A listing's first serve starts a visit: each details file checked once.
            if listing != home().getProperty("art_details_checked"):
                details.visit()
            # An answer may come: a marked folder, or one with a details file.
            shown = folder(listing)
            answers = art.covers(folders, shown) or details.read(shown)
            window_property("art_details_checked", value=listing)
            window_property("art_details_folder", value=answers and listing)
        fields, pending = {}, False
        if path.endswith(("/", "\\")):
            if on:
                art.publish(folders, path)
            # Make details file shows by it: it never writes over a folder's file.
            unfiled = walkable(path) and not details.present(path)
            window_property("art_details_no_file", value=unfiled and path)
            fields = art.overlay({}, details.folder_entry(path))
        elif art.is_picture(path):
            fields, pending = self._art_picture(path, on, folders)
        item["properties"] = self._art_item(fields, path, pending) | self._camera()
        return set_items([item])

    def _camera(self) -> dict[str, str]:
        """
        Kodi's camera labels, passed as params, as a photographer writes them:
        "0.0040s (1/250)" as "1/250 s", "23.00mm" as "23 mm".

        :return: camera, exposure_time and focal_length, those with a label passed.
        """
        make, model, time, focal = (
            self.params.get(key, "").strip()
            for key in ("camera_make", "camera_model", "exposure_time", "focal_length")
        )
        # Many models open with the make: "Canon EOS R6", "NIKON Z 6".
        if make and not model.lower().startswith(make.split()[0].lower()):
            model = f"{make} {model}".strip()
        if time:
            seconds = to_float(time.split("s")[0])
            fraction = re.search(r"\((1/\d+)\)", time)
            # A camera's own dial gives fractions down to 1/4, then decimals.
            short = fraction and seconds <= 0.25
            time = fraction[1] if short else f"{round(seconds, 1):g}"
        if focal:
            focal = f"{round(to_float(focal.split('mm')[0]), 1):g}"
        tidied = {
            "camera": model,
            "exposure_time": time and f"{time} s",
            "focal_length": focal and f"{focal} mm",
        }
        return {key: value for key, value in tidied.items() if value}

    def _picture_details(self, path: str) -> dict[str, str]:
        """
        With art_details, an artwork serve's background picture's properties as
        info=art_details serves a picture's.

        :param path: The background picture's path, as read whole.
        :return: Its properties; {} without art_details, or for no picture.
        """
        # Tested before the import: every artwork serve passes here, most without it.
        if not parse_bool(self.params.get("art_details")):
            return {}
        from resources.lib.shared import art_details as art

        if not art.is_picture(path):
            return {}
        on = ADDON.getSettingBool("wikidata")
        fields, pending = self._art_picture(path, on, art.marked() if on else [])
        return self._art_item(fields, path, pending)

    def _art_picture(
        self, path: str, on: bool, folders: list[str]
    ) -> tuple[dict[str, Any], bool]:
        """
        A picture's fields (art.overlay): its details entry over its kept painting,
        asked for aside on a served call; and whether they wait on that look-up.

        :param path: The picture's path.
        :param on: The wikidata setting.
        :param folders: The marked folders; none with the setting off.
        :return: The fields, {} for none; True while an entry waits (art_pending).
        """
        from resources.lib.shared import art_details as art
        from resources.lib.shared import details

        entry, askable = details.entry(path), on and art.askable(folders, path)
        found, pending = art.verdict(path) if askable else None, False
        # An entry shown while it waits isn't asked again once unanswered.
        if found is None and askable and self.again:
            if not (entry and art.unanswered(path)):
                art.ASIDES.ask(path, self.again)
                # Its text is served meanwhile (art_pending), so the end is too.
                if pending := bool(entry):
                    art.ASIDES.join(path, self.again)
        return art.overlay(found or {}, entry, art.given(path) or ""), pending

    def _art_item(
        self, fields: dict[str, Any], path: str, pending: bool
    ) -> dict[str, str]:
        """
        A picture's or folder's item properties: its fields (_art_properties), its
        painting band (_bio), art_path and art_pending.

        :param fields: Its fields (art.overlay); {} for none.
        :param path: The picture's or folder's path, served as art_path.
        :param pending: Whether an entry waits on its look-up.
        :return: The properties; {} for no fields.
        """
        if not (properties := self._art_properties(fields)):
            return {}
        held = properties["art_collection"]
        band = {"depicts": fields["depicts"], "collection": [held] if held else []}
        return (
            properties
            | self._bio("painting", band)
            | {"art_path": path, "art_pending": "true" if pending else ""}
        )

    def _art_properties(self, found: dict[str, Any]) -> dict[str, str]:
        """
        A picture's fields (art.overlay) as art_* properties, art_found set, and
        art_{key}_hidden for those its details file hides; chips as art_chip1… (CHIPS,
        then extra's, as art_extra_N too); chip_row and summary_lines fit them.

        :param found: The file's fields; {} for none.
        :return: The item's properties.
        """
        from resources.lib.shared.art_details import CHIPS

        if not found:
            return {}
        extra, hidden = found["extra"], found["hidden"]
        lists = ("extra", "hidden")
        fields = {key: value for key, value in found.items() if key not in lists} | {
            "collection": (
                ADDON.getLocalizedString(32849)
                if found["collection"] is None
                else found["collection"]
            ),
            "depicts": ", ".join(found["depicts"]),
            "found": "true",
        }
        if (lines := to_int(self.params.get("summary_lines"))) and (
            metric := skin_metric(self.params.get("summary_font", ""))
        ):
            width = to_int(self.params.get("summary_width"))
            fields["summary"] = " ".join(
                fit_lines(metric, fields["summary"], width, lines)
            )
        chips = [fields.get(key) for key in CHIPS]
        # One chip for the magazine and its issue, as picture info's grid shows them.
        magazine = fields.get("published_in")
        joined = " • ".join(filter(None, (magazine, fields.get("issue"))))
        at = CHIPS.index("published_in")
        chips[at] = joined
        # Its place once the empty chips are left out.
        at = sum(map(bool, chips[:at]))
        chips += [": ".join(filter(None, chip.values())) for chip in extra]
        chips = [*filter(None, chips)]
        if (row := to_int(self.params.get("chip_row"))) and (
            width := self._chip_width("chip_")
        ):
            gap = to_float(self.params.get("chip_gap"))
            # fit_chips drops a chip whole, which would take the magazine too.
            kept = [len(fit_chips(chips[:n], width, row, gap)) for n in (at, at + 1)]
            if magazine and joined != magazine and kept[0] == kept[1]:
                chips[at] = magazine
            chips = fit_chips(chips, width, row, gap)
        extras = {
            f"art_extra_{n}{suffix}": chip[key]
            for n, chip in enumerate(extra, 1)
            for suffix, key in (("_label", "label"), ("", "value"))
        }
        return (
            {f"art_{key}": value for key, value in fields.items()}
            | {f"art_{key}_hidden": "true" for key in hidden}
            | extras
            | {f"art_chip{n}": chip for n, chip in enumerate(chips, 1)}
        )

    def art_artist(self) -> list[DirectoryItem]:
        """
        An artist's page from Wikidata (qid=) as art_* properties, its portrait's file
        as thumb, its Biography line and band (story_bio), heading_lines (heading_*):
        kept answers only, one missing or stale asked aside (wikidata_pending, and
        art_portrait_pending while its portrait is fetched).

        :return: One item, its properties empty until the answers land.
        """
        from resources.lib.apis import commons
        from resources.lib.shared import art_details as art

        item = {"file": plugin_path("art_artist"), "properties": {}}
        if not (ADDON.getSettingBool("wikidata") and (qid := self.params.get("qid"))):
            return set_items([item])
        found, fresh = art.page("painter", qid)
        if asked := not fresh and self.again:
            art.PAGES.ask(("painter", qid), self.again, found)
        if found:
            fields = art.artist_fields(found)
            portrait = fields.pop("portrait")
            # Masked: served again when its fetch ends, so pending always clears.
            thumb = portrait and art.tiles([portrait], self.again, masked=True)[0]
            item |= {
                "label": fields["name"],
                "art": {"thumb": thumb},
                "properties": {f"art_{key}": value for key, value in fields.items()}
                | self._bio("painter", art.artist_bio(found), "member_of")
                | self._heading_lines(fields["name"]),
            }
            if asked:
                item["properties"]["wikidata_pending"] = "true"
            # Asked aside, served again when that ends: a skin can hold the backdrop.
            if portrait and not thumb and self.again:
                if not commons.refused(portrait, art.TILE):
                    item["properties"]["art_portrait_pending"] = "true"
        return set_items([item])

    def art_search(self) -> list[DirectoryItem]:
        """
        Pictures in marked folders, or given an id, for a search (query=, limit=): kept
        art details with their details.json entries and file names only, never a
        request. Select shows an item: its path's a picture.

        :return: The pictures, best first; none with the wikidata setting off.
        """
        from resources.lib.shared import art_details as art

        if not ADDON.getSettingBool("wikidata"):
            return []
        limit = SEARCH_LIMIT if self.limit is None else self.limit
        return set_items(
            {
                "file": path,
                "label": fields.get("title") or file_label(path),
                "label2": fields.get("artist", ""),
                "art": {"thumb": path},
                "properties": {
                    key: value
                    for key, value in self._art_properties(fields).items()
                    if key != "art_summary"
                },
            }
            for path, fields in art.search(self.search_query, limit)
        )

    def art_rail(self) -> list[DirectoryItem]:
        """
        An artist's rail from Wikidata (qid=, kind=, ask=, focused=, list=): a picture's
        local file as thumb once fetched (tiles counts those), else an icon, full, qid,
        rail, a work's creator, no Add to favourites; a path of the artist's, per rail.

        :return: The rail's items, none until its answer lands.
        """
        from resources.lib.apis import commons
        from resources.lib.apis.wikidata import RAILS
        from resources.lib.shared import art_details as art

        kind, qid = self.params.get("kind"), self.params.get("qid")
        if not (ADDON.getSettingBool("wikidata") and qid and kind in RAILS):
            return []
        # ask=false, a rail not yet in view, lists what is kept and asks nothing.
        again = self.again if parse_bool(self.params.get("ask"), True) else None
        found, fresh = art.page(kind, qid)
        if not fresh and again:
            art.PAGES.ask((kind, qid), again, found)
        found = found or []
        # focused=false, a rail that hasn't had focus, fetches its first two screens.
        first = None if parse_bool(self.params.get("focused"), True) else 2 * art.SCREEN
        thumbs = art.tiles(
            [image for _, _, image, _ in found],
            again,
            first=first,
            list_id=self.params.get("list", ""),
        )
        creator = {"creator": qid} if kind == "gallery" else {}
        untitled = art.UNTITLED if kind == "gallery" else ""
        # A name, as Kodi gives an item with no thumb one of its own that never loads.
        pending = "DefaultPicture.png" if kind == "gallery" else "DefaultActor.png"
        # Changes as pictures land, so a list whose path reads it lists them anew.
        landed = str(sum(map(bool, thumbs)))
        # Without ask and focused, so a skin flipping them doesn't re-list its rail.
        rail = f"info=art_rail&kind={kind}&qid={qid}"
        return set_items(
            {
                "file": plugin_path(f"art_rail/{qid}/{item}"),
                "label": label or untitled,
                "label2": year,
                "art": {"thumb": thumb or pending},
                # Kodi's Add to favourites would keep a helper path that opens nothing.
                "properties": {
                    "qid": item,
                    "full": commons.url(image, art.FULL),
                    "hide_add_remove_favourite": "true",
                    "rail": rail,
                    "tiles": landed,
                }
                | creator,
            }
            for (item, label, image, year), thumb in zip(found, thumbs)
        )
