"""
Offline checks for the artwork serve (PluginHandlers.artwork) with Kodi's reads
stubbed and the image work faked: the logo from clearlogo_source, with and without
a favourite's multiart_target, and the icon from icon_source (a cut band label the
item's own); a background read whole by a skin variable's name, standing only where
the URL's raw value is it or it cut at "&" or "|" (a cut-off URL only on top, an empty
one never), a family outranking it, art_details' picture that read (an error in it
costing only the details); multiart_first read from the serve's own item, not
multiart_target's; the parser keeps art URLs raw and url_decode_path leaves a bare
URL; a held serve names its position only for a move that stamped no visit; served,
the cursor and visit come from the request, nothing is stamped or held and every
serve names its identity, and a menu opening during the reads stops it; a guard
dead by the bridge write (a dialog closed) leaves the bridge alone; a family
lands only with two images or more; under Kodi's slideshow a run stops once its
picture has moved on;
the TV guide's time left (epg_time_left) from the programme's start and runtime,
across midnight too, only while the URL's channel is on air and before its end;
art_jobs measures a logo only where a darken names it or a palette reads it; the
neighbours' images (ahead) read by the keys the item's own came from.
Run from the helper root:
python tests/artwork_serve_offline.py
"""

import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from build_offline import HELPER, install_stubs

STAGE = Path(tempfile.mkdtemp())
install_stubs(HELPER, STAGE, STAGE, verbose=False)
sys.path.insert(0, str(HELPER))

from resources.lib.art import cache, editor, multiart  # noqa: E402
from resources.lib.art import opts  # noqa: E402
from resources.lib.plugin import handlers  # noqa: E402
from resources.lib.plugin.areas import artwork as areas_artwork  # noqa: E402

from areas import label_reads, patch_areas  # noqa: E402
from resources.lib.shared.parser import parse_plugin_argv  # noqa: E402
from resources.lib.shared.utilities import url_decode_path  # noqa: E402

WINDOW, MENU, PICTURES = 10025, 10106, 10002
LOGO = "https://x/logo.png|User-Agent=k"
SOURCE = "Container(50).ListItem.Art(clearlogo)"
ICON = "https://x/poster.jpg|User-Agent=k"
ICON_SOURCE = "Container(50).ListItem(0).Art(poster)"
FAMILY = {"multiart": "fav0.jpg", "multiart1": "fav1.jpg"}
VAR = "art_background_primary"
PROBE = "Control.GetLabel(6934)"  # a served row's background, read by its probe
PREVIEW = "art_preview_background"  # 9370's, read under the editor (a modal dialog)
PLEX = "https://plex/photo/x.jpg?width=500&X-Plex-Token=a%2Bb"


class ArtworkServe(unittest.TestCase):
    """A serve of the focused item in view 50, its window on top unless a menu is."""

    def serve(
        self,
        params: dict,
        on_top: bool = True,
        visit_ends: str = "",
        own: dict | None = None,
        tops: tuple[int, ...] = (),
        focus: tuple[int, ...] = (),
        guard_dies: bool = False,
        **served,
    ) -> dict:
        """
        Run artwork() and report what it saw: logo, icon and label (the image work's
        clearlogo, icon and band label), family (the item it was read from), seeded,
        register and seed_item (seed_multiart's), props (written) and items (returned).

        :param params: The URL's params past the fixed ones; a None drops one.
        :param on_top: Whether the serve's window is topmost (else a menu is).
        :param visit_ends: Where visit v1 gives way to v2: "images" or "seed".
        :param own: The family read from the serve's own item; none by default.
        :param tops: The topmost window the first on-top tests see, then on_top's.
        :param focus: The focused control each read sees, then view 50.
        :param guard_dies: Whether the guard dies once the seed is done (a dialog
            closing before the bridge write).
        :param served: A served run's superseded, again and cursors.
        :return: What it saw, by logo, icon, label, family, seeded, register, sized
            (each clearlogo_fit_ids control's height) and items.
        """
        seen = {"props": {}, "sized": {}}
        life = {"alive": True}
        visit = "Window(home).Property(artwork_visit)"
        labels = {
            visit: "v1",
            "Window(home).Property(artwork_cursor_primary)": "50/2/6/v0",
            "Container(50).ListItem.DBID": "7",
            SOURCE: LOGO,
            ICON_SOURCE: ICON,
            f"$VAR[{VAR}]": PLEX,
            PROBE: PLEX,
            f"$VAR[{PREVIEW}]": PLEX,
            "Container(50).CurrentItem": "3",
            "Container(50).ListItem.Label": "Title",
            "Player.Title": "Song",
        }
        handler = handlers.PluginHandlers(
            {
                "info": "artwork",
                "target": "50",
                "focus_guard": "3",
                "prop_key": "9300",
                "background_url": "fanart.jpg",
                # Every skin serve blurs; art_jobs drops an art with no job.
                "background_blur": "true",
            }
            | params,
            **served,
        )
        handler.params = {k: v for k, v in handler.params.items() if v is not None}
        handler.__dict__["window_id"] = WINDOW

        def images(jobs, art_opts, source, alive, aside):
            seen["aside"], seen["jobs"] = aside, jobs
            seen["logo"] = art_opts["clearlogo"].url
            seen["icon"] = art_opts["icon"].url
            seen["background"] = art_opts["background"].url
            seen["label"] = art_opts["icon"].darken.label
            if visit_ends == "images":
                labels[visit] = "v2"
            # A cropped logo's measure, 4:1, where the URL sizes one.
            logo = {"clearlogo_width": "400", "clearlogo_height": "100"}
            blur = {"background": "blur.png"} if "background" in jobs else {}
            return blur | (logo if fit else {})

        def family(self, item, multiart_type):
            seen["family"] = item
            return FAMILY if item.startswith("Container(9040)") else own or {}

        def seed(**kwargs):  # seed_multiart: None when its guard dies mid-seed
            seen["seeded"] = kwargs["multiart_dict"]
            seen["register"] = kwargs["fadelabel_id"]
            seen["seed_item"] = kwargs["seed_item"]
            if visit_ends == "seed":
                labels[visit] = "v2"
            art = kwargs["art"] if kwargs["alive"]() else None
            life["alive"] = not guard_dies
            return art

        tops, focus = iter(tops), iter(focus)
        fit = "clearlogo_fit" in params
        with (
            patch_areas(
                infolabel=lambda label: labels.get(label, ""),
                topmost_window_id=lambda: next(tops, WINDOW if on_top else MENU),
                focused_control_id=lambda window_id: next(focus, 50),
                reposition_control=lambda control_id, h: seen["sized"].update(
                    {control_id: h}
                ),
                window_property=lambda key, value="": seen["props"].update(
                    {key: value}
                ),
                set_items=lambda items: items,
                plugin_path=lambda name: name,
                _info_open=lambda: False,
            ),
            mock.patch.object(
                handlers.PluginHandlers,
                "_guard",
                lambda self, through_info=False: SimpleNamespace(
                    alive=lambda: life["alive"], lost_to=""
                ),
            ),
            mock.patch.object(handlers.PluginHandlers, "_multiart_dict", family),
            mock.patch.object(
                editor, "ImageEditor", lambda: SimpleNamespace(image_processor=images)
            ),
            mock.patch.object(multiart, "seed_multiart", seed),
        ):
            seen["items"] = handler.artwork()
        return seen

    def test_source_read_headers_kept(self):
        out = self.serve({"clearlogo_source": SOURCE})
        self.assertEqual(out["logo"], LOGO)
        self.assertEqual(out["family"], "Container(50).ListItem")
        self.assertTrue(out["items"])

    def test_source_over_a_header_less_url(self):
        url = LOGO.partition("|")[0]  # the URL's value, cut at Kodi's "|"
        out = self.serve({"clearlogo_source": SOURCE, "clearlogo_url": url})
        self.assertEqual(out["logo"], LOGO)

    def test_a_read_the_url_disagrees_with_stands_down(self):
        # the label moved on since Kodi built the URL (or a dialog answered)
        out = self.serve({"clearlogo_source": SOURCE, "clearlogo_url": "logo.png"})
        self.assertEqual(out["logo"], "logo.png")

    def test_empty_source_no_logo(self):
        out = self.serve({"clearlogo_source": ""})
        self.assertIsNone(out["logo"])
        self.assertTrue(out["items"])

    def test_no_source_keeps_the_url(self):
        self.assertEqual(self.serve({"clearlogo_url": "logo.png"})["logo"], "logo.png")

    def test_favourite_family_with_a_source(self):
        fav = {"multiart_target": "9040", "multiart": "fanart"}
        out = self.serve(fav | {"clearlogo_source": SOURCE})
        self.assertEqual(out["family"], "Container(9040).ListItem")
        self.assertEqual(out["seeded"], FAMILY)
        self.assertEqual(out["logo"], LOGO)

    def test_favourite_family_with_an_empty_source(self):
        fav = {"multiart_target": "9040", "multiart": "fanart"}
        out = self.serve(fav | {"clearlogo_source": ""})
        self.assertEqual(out["family"], "Container(9040).ListItem")
        self.assertEqual(out["seeded"], FAMILY)

    def test_menu_on_top_keeps_the_url(self):
        params = {"clearlogo_source": SOURCE, "clearlogo_url": "logo.png"}
        self.assertEqual(self.serve(params, on_top=False)["logo"], "logo.png")

    def test_menu_on_top_cut_serves_without_a_logo(self):
        out = self.serve({"clearlogo_source": SOURCE}, on_top=False)
        self.assertIsNone(out["logo"])
        self.assertTrue(out["items"])

    def test_icon_source_cut_reads_icon_and_label(self):
        out = self.serve({"clearlogo_source": SOURCE, "icon_source": ICON_SOURCE})
        self.assertEqual((out["logo"], out["icon"]), (LOGO, ICON))
        self.assertEqual(out["label"], "Title")

    def test_player_icon_source_cut_reads_the_title(self):
        out = self.serve({"target": "player", "icon_source": ICON_SOURCE})
        self.assertEqual((out["icon"], out["label"]), (ICON, "Song"))

    def test_icon_source_keeps_a_label_that_arrived(self):
        params = {"icon_source": ICON_SOURCE, "icon_darken_label": "Title • 2024"}
        out = self.serve(params | {"icon_url": "https://x/poster.jpg"})
        self.assertEqual((out["icon"], out["label"]), (ICON, "Title • 2024"))

    def test_empty_icon_source_keeps_the_url(self):
        out = self.serve({"icon_source": "", "icon_url": "black.png"})
        self.assertEqual((out["icon"], out["label"]), ("black.png", None))

    def test_no_icon_source_no_label_read(self):
        self.assertIsNone(self.serve({"icon_url": "poster.jpg"})["label"])

    def test_menu_on_top_icon_source_cut(self):
        out = self.serve({"icon_source": ICON_SOURCE}, on_top=False)
        self.assertEqual((out["icon"], out["label"]), (None, None))
        self.assertTrue(out["items"])

    def plex(self, on_top: bool = True, **params: str) -> dict:
        """Serve the URL Kodi passes for the Plex fanart, parsed as main.py does."""
        query = f"?info=artwork&background_var={VAR}&background_url={PLEX}"
        parsed = parse_plugin_argv(["plugin://x/", "1", query], raw=opts.ART_URLS)
        return self.serve(parsed | params, on_top)

    def test_a_variable_read_whole(self):
        self.assertEqual(self.plex()["background"], PLEX)

    def test_a_served_row_reads_its_background_by_its_probe(self):
        # no URL copy: the row names the hidden label holding the variable
        out = self.serve({"background_source": PROBE, "background_url": None})
        self.assertEqual(out["background"], PLEX)

    def test_the_preview_row_reads_its_backdrop_under_the_editor(self):
        # served in the view settings editor, a modal dialog over the call's window:
        # never on top, so the URL copy (cut at Plex's &KEY=) vouches for the read
        row = {"target": None, "prop_key": "9370", "background_var": PREVIEW}
        cut = row | {"background_url": PLEX.partition("&")[0]}
        self.assertEqual(self.serve(cut, False, **self.SERVED)["background"], PLEX)
        alone = {"target": None, "background_source": f"$VAR[{PREVIEW}]"}
        alone |= {"background_url": None}  # a probe read with no copy: none there
        self.assertNotIn("background", self.serve(alone, False, **self.SERVED))

    def test_art_details_read_for_the_background_read_whole(self):
        # the slideshow pill's: its picture's details on the same item as its blur
        asked = []

        def details(self, path):
            asked.append(path)
            return {"art_found": "true"} if self.params.get("art_details") else {}

        with mock.patch.object(handlers.PluginHandlers, "_picture_details", details):
            item = self.plex(art_details="true")["items"][0]
            self.assertEqual(asked, [PLEX])
            self.assertEqual(item["properties"]["art_found"], "true")
            self.assertNotIn("art_found", self.plex()["items"][0]["properties"])

    def test_a_details_error_costs_only_the_details(self):
        # a details file or cache that can't be read must not take the blur too
        def broken(self, path):
            raise ValueError("details.json")

        logged = mock.patch.object(areas_artwork.log, "exception")
        with mock.patch.object(handlers.PluginHandlers, "_picture_details", broken):
            with logged as exception:
                item = self.plex(art_details="true")["items"][0]
        self.assertEqual(item["art"]["background"], "blur.png")
        self.assertNotIn("art_found", item["properties"])
        exception.assert_called_once()

    def test_under_a_menu_a_read_the_url_vouches_for(self):
        self.assertEqual(self.plex(on_top=False)["background"], PLEX)

    def test_under_a_menu_an_empty_url_reads_nothing(self):
        out = self.serve({"background_var": VAR, "background_url": ""}, on_top=False)
        self.assertNotIn("background", out)  # no art: no image work at all

    def test_a_family_outranks_the_background_read(self):
        fav = {"multiart_target": "9040", "multiart": "fanart"}
        self.assertEqual(self.plex(**fav)["background"], "fav0.jpg")

    VISIT = {"visit": "v1", "multiart_fadelabel": "3400"}
    VISIT_REGISTER = {"multiart_fadelabel": "3400"}

    SERVED = {"superseded": lambda: False, "again": mock.Mock()}

    def identity(self, out: dict) -> str:
        """The identity the serve named (current, for a plugin's)."""
        return out["items"][0]["properties"]["identity"]

    def test_a_served_settle_keeps_the_requests_cursor_and_visit(self):
        cursor = {
            "cursors": {"artwork_cursor_primary": "50/2/6/v0"}
        }  # the live cursor, as rung
        params = {"cursor_key": "primary"} | self.VISIT_REGISTER
        out = self.serve(params, **self.SERVED, **cursor)
        self.assertEqual(self.identity(out), "50/3/7/v0")
        self.assertEqual(out["seed_item"], "3/7/v0")
        self.assertNotIn("artwork_cursor_primary", out["props"])  # it stamps nothing
        self.assertIn("background_blur_9300", out["props"])

    def test_a_served_call_fetches_web_art_aside_a_plain_one_in_place(self):
        served = self.serve({}, **self.SERVED)
        self.assertIs(served["aside"], self.SERVED["again"])
        self.assertIsNone(self.serve({})["aside"])

    PLAIN = {"background_blur": None, "background_plain": "true"}

    def test_a_plain_serve_clears_the_bridge(self):
        out = self.serve(self.PLAIN)
        self.assertEqual(out["items"][0]["art"]["background"], "fanart.jpg")
        self.assertEqual(out["props"]["background_blur_9300"], "")

    def test_a_plain_serve_that_blurs_publishes_its_blur(self):
        out = self.serve({"background_plain": "true"})
        self.assertEqual(out["props"]["background_blur_9300"], "blur.png")

    def test_a_dialogs_plain_serve_leaves_the_bridge(self):
        on_top = mock.patch.object(
            handlers.PluginHandlers, "_info_on_top", return_value=True
        )
        with on_top:
            out = self.serve(self.PLAIN | {"dialog": "true"})
        self.assertNotIn("background_blur_9300", out["props"])

    def test_a_served_settle_whose_cursor_moved_writes_no_bridge(self):
        cursor = {
            "cursors": {"artwork_cursor_primary": "50/3/7/v9"}
        }  # the live one is newer
        out = self.serve({"cursor_key": "primary"}, **self.SERVED, **cursor)
        self.assertEqual(self.identity(out), "50/3/7/v9")
        self.assertNotIn("background_blur_9300", out["props"])

    def test_a_dialog_closed_before_the_bridge_write_writes_no_bridge(self):
        on_top = mock.patch.object(
            handlers.PluginHandlers, "_info_on_top", return_value=True
        )
        with on_top:
            out = self.serve({"dialog": "true"}, guard_dies=True, **self.SERVED)
        self.assertNotIn("background_blur_9300", out["props"])
        self.assertNotIn("background_darken_9300", out["props"])

    def test_a_served_settle_under_a_modal_names_its_cursor(self):
        cursor = {"cursors": {"artwork_cursor_primary": "50/3/7/v9"}}
        out = self.serve({"cursor_key": "primary"}, False, **self.SERVED, **cursor)
        self.assertEqual(self.identity(out), "50/3/7/v9")  # no position read: 50//7

    def test_a_served_move_reads_the_live_visit_and_stamps_nothing(self):
        out = self.serve({"cursor_key": "primary"}, **self.SERVED)
        self.assertEqual(self.identity(out), "50/3/7/v1")
        self.assertNotIn("artwork_cursor_primary", out["props"])

    def test_a_plugin_serve_still_stamps_its_cursor(self):
        out = self.serve({"cursor_key": "primary", "visit": "v1"})
        self.assertEqual(out["props"]["artwork_cursor_primary"], "50/3/7/v1")
        props = out["items"][0]["properties"]
        self.assertEqual(props["current"], props["identity"])

    def test_a_menu_opening_during_the_reads_stops_a_served_serve(self):
        tops = (WINDOW, WINDOW)  # its position and the reads on top, then a menu
        out = self.serve({}, False, tops=tops, **self.SERVED)
        self.assertIsNone(out["items"])  # covered: the probe is read again
        self.assertNotIn("logo", out)  # no image work on half the art
        out = self.serve({}, False, tops=tops)  # a plugin call goes on as it was
        self.assertIn("logo", out)

    def test_a_stopped_served_serve_binds_nothing(self):
        out = self.serve({"cursor_key": "primary"}, superseded=lambda: True)
        self.assertIsNone(out["items"])  # no held item: the list keeps its own
        self.assertNotIn("artwork_holds", out["props"])

    def test_a_logo_left_unsized_as_focus_moved_off_says_so(self):
        # the view menu took focus mid-serve: bound unsized, marked for the service
        fit = {"clearlogo_fit": "840,240", "clearlogo_fit_ids": "4043,4044"}
        out = self.serve(fit, **self.SERVED)
        self.assertEqual(out["sized"], {4043: 210, 4044: 210})
        self.assertNotIn("unsized", out["items"][0]["properties"])
        out = self.serve(fit, focus=(50, 3020), **self.SERVED)
        self.assertEqual(out["sized"], {})
        self.assertEqual(out["items"][0]["properties"]["unsized"], "true")
        # with focus_ids the guard watches focus: sized whatever has it at the end
        out = self.serve(fit | {"focus_ids": "50"}, focus=(50, 3020), **self.SERVED)
        self.assertEqual(out["sized"], {4043: 210, 4044: 210})
        # not sized for another reason (a menu on top): nothing to serve again for
        tops = (WINDOW,) * 3  # the reads on top, then a menu
        out = self.serve(fit, False, focus=(50, 3020), tops=tops, **self.SERVED)
        self.assertEqual(out["sized"], {})
        self.assertNotIn("unsized", out["items"][0]["properties"])

    def test_a_family_lands_whole(self):
        out = self.serve({"multiart": "fanart"}, own=FAMILY, **self.SERVED)
        self.assertLessEqual(FAMILY.items(), out["items"][0]["art"].items())

    def test_a_family_of_one_never_lands(self):
        out = self.serve({"multiart": "fanart"}, own={"multiart": "one.jpg"})
        self.assertNotIn("multiart", out["items"][0]["art"])

    def test_no_art_answers_none_either_way(self):
        self.assertEqual(self.serve({"background_url": ""})["items"], [])
        self.assertEqual(self.serve({"background_url": ""}, **self.SERVED)["items"], [])

    def test_no_art_clears_a_dialog_items_backdrop_not_a_rails(self):
        # film info hops to a film with no art: the last film's blur must go
        bare = {"background_url": ""}
        with mock.patch.object(handlers.PluginHandlers, "_info_on_top", lambda _: True):
            out = self.serve(bare | {"target": "item"})
        self.assertEqual(out["props"]["background_blur_9300"], "")
        self.assertEqual(out["props"]["background_darken_9300"], "")
        self.assertTrue(out["items"])
        self.assertEqual(self.serve(bare)["props"], {})

    def test_a_logo_with_no_job_still_lands_its_identity(self):
        # A view drawing no logo asks no crop: art_jobs drops it, the item still lands.
        params = {"background_url": None, "clearlogo_source": SOURCE}
        out = self.serve(params, **self.SERVED)
        self.assertEqual(out["jobs"], {})
        self.assertEqual(self.identity(out), "50/3/7/v1")

    def test_plain_art_lands_its_source_where_no_job_made_one(self):
        # Light's backdrop asks no blur: its own URL is the art; a job's art stands.
        params = {"background_plain": "true", "clearlogo_plain": "true"}
        art = self.serve(params | {"clearlogo_source": SOURCE})["items"][0]["art"]
        self.assertEqual(art["background"], "blur.png")
        self.assertEqual(art["clearlogo"], LOGO)
        self.assertNotIn("icon", art)

    def held(self, out: dict) -> bool:
        """Whether the serve returned a hold."""
        return out["items"][0]["properties"]["current"].startswith("held/")

    def test_a_live_visit_seeds_its_register(self):
        out = self.serve(self.VISIT)
        self.assertEqual(out["register"], "3400")
        self.assertFalse(self.held(out))

    def test_a_visit_ended_before_the_seed_leaves_the_register(self):
        # A→B→A: back in the same window, the new visit's register is live
        self.assertIsNone(self.serve(self.VISIT, visit_ends="images")["register"])

    def test_a_visit_ending_mid_seed_holds(self):
        out = self.serve(self.VISIT, visit_ends="seed")
        self.assertEqual(out["register"], "3400")
        self.assertTrue(self.held(out))


class FirstFrame(unittest.TestCase):
    """multiart_first comes from the serve's own item, not multiart_target's."""

    ART = {
        "Container(50).ListItem.Art(thumb)": "own.jpg",
        "Container(9040).ListItem.Art(thumb)": "library.jpg",
        "Container(9040).ListItem.Art(fanart)": "f.jpg",
        "Container(9040).ListItem.Art(fanart1)": "f1.jpg",
    }

    def family(
        self, own: str = "own.jpg", art_type: str | None = "fanart", **params: str
    ) -> list[str]:
        """
        The family _multiart_dict reads from 9040 for a serve of view 50.

        :param own: The favourite's own thumb.
        :param art_type: The multiart type; None for no family.
        :return: The family's URLs, in order.
        """
        art = self.ART | {"Container(50).ListItem.Art(thumb)": own}
        self.reads = []

        def infolabel(key):
            self.reads.append(key)
            return art.get(key, "")

        handler = handlers.PluginHandlers({"info": "artwork", "target": "50"} | params)
        labels = label_reads(lambda path: art.get(path, ""))
        with (
            patch_areas(infolabel=infolabel),
            mock.patch.object(multiart, "get_infolabels", labels),
        ):
            family = handler._multiart_dict("Container(9040).ListItem", art_type)
        return list(family.values())

    def test_opens_on_the_own_items_art(self):
        out = self.family(multiart_first="thumb")
        self.assertEqual(out, ["own.jpg", "f.jpg", "f1.jpg"])

    def test_an_empty_art_changes_nothing(self):
        self.assertEqual(self.family(multiart_first="poster"), ["f.jpg", "f1.jpg"])

    def test_without_it_the_family_as_read(self):
        self.assertEqual(self.family(), ["f.jpg", "f1.jpg"])

    def test_a_skin_icon_or_pseudo_path_changes_nothing(self):
        for own in ("DefaultVideo.png", "thumb://None"):
            out = self.family(own=own, multiart_first="thumb")
            self.assertEqual(out, ["f.jpg", "f1.jpg"])

    def test_no_family_type_no_read(self):
        self.assertEqual(self.family(art_type=None, multiart_first="thumb"), [])
        self.assertEqual(self.reads, [])


class ArtUrls(unittest.TestCase):
    """The parser, the reads and url_decode_path keep an art URL as Kodi holds it."""

    def test_the_parser_keeps_art_urls_raw(self):
        query = f"?background_url={PLEX}&label=a%20b"
        parsed = parse_plugin_argv(["plugin://x/", "1", query], raw=opts.ART_URLS)
        self.assertEqual(parsed["background_url"], PLEX.partition("&")[0])
        self.assertEqual(parsed["label"], "a b")

    def test_reads_by_infolabel_or_variable_name(self):
        params = {"clearlogo_source": SOURCE, "icon_var": "v", "background_var": ""}
        self.assertEqual(
            opts.art_reads(params),
            {"clearlogo_url": SOURCE, "icon_url": "$VAR[v]"},
        )

    def test_a_source_outranks_a_variable(self):
        params = {"icon_source": ICON_SOURCE, "icon_var": "v"}
        self.assertEqual(opts.art_reads(params), {"icon_url": ICON_SOURCE})

    def reads(self, url: str | None, read: str, on_top: bool = True) -> dict:
        """read_art_urls of a background_var whose label reads ``read``."""
        params = {"background_var": VAR} | (
            {} if url is None else {"background_url": url}
        )
        return opts.read_art_urls(params, {f"$VAR[{VAR}]": read}.get, on_top)

    def test_a_read_must_extend_the_urls_value(self):
        self.assertEqual(self.reads("https://plex/other.jpg", PLEX), {})

    def test_an_ampersand_extension_stands(self):
        self.assertEqual(
            self.reads(PLEX.partition("&")[0], PLEX), {"background_url": PLEX}
        )

    def test_a_pipe_extension_stands(self):
        self.assertEqual(
            self.reads(LOGO.partition("|")[0], LOGO), {"background_url": LOGO}
        )

    def test_a_longer_name_is_another_image(self):
        self.assertEqual(self.reads("https://x/art/12", "https://x/art/123"), {})
        self.assertEqual(self.reads("https://x/f.jpg", "https://x/f.jpg.1"), {})

    def test_a_present_empty_url_is_no_image(self):
        # a clearlogo-only item: its neighbour's fanart, read after a move, never lands
        self.assertEqual(self.reads("", "https://x/neighbour.jpg"), {})

    def test_a_cut_off_url_reads_on_top_only(self):
        self.assertEqual(self.reads(None, PLEX), {"background_url": PLEX})
        self.assertEqual(self.reads(None, PLEX, on_top=False), {})

    def test_a_bare_url_is_kodis_key_as_it_stands(self):
        self.assertEqual(url_decode_path(PLEX), PLEX)
        self.assertEqual(url_decode_path("/media/a%20b.jpg"), "/media/a%20b.jpg")

    def test_a_wrapped_url_unwraps(self):
        wrapped = "image://https%3a%2f%2fx%2fa%20b.jpg/"
        self.assertEqual(url_decode_path(wrapped), "https://x/a b.jpg")


class HeldNaming(unittest.TestCase):
    """A held serve names its position only for a move that stamped no visit."""

    def hold(
        self,
        params: dict | None = None,
        lost_to: str = "9",
        visit: str = "v1",
        on_top: bool = True,
        cursor: str | None = None,
        serve: bool = False,
        key: str = "primary",
    ) -> tuple[str, str, str | None]:
        """
        Hold a serve of position 7 in view 50 and report Home's counts after.

        :param params: Params replacing the defaults.
        :param lost_to: The identity the failed guard read; empty for another failure.
        :param visit: The live visit stamp (the URL carries v1).
        :param on_top: Whether the serve's window is topmost.
        :param cursor: The cursor stamp; None for 50/3/12/v1, empty for cleared.
        :param serve: Run artwork(), whose real guard reads lost_to, not the hold alone.
        :param key: The held name read back (artwork_held_<key>).
        :return: (artwork_holds, artwork_holds_unstamped, artwork_held_<key>).
        """
        home = {
            "artwork_visit": visit,
            "artwork_holds": "4",
            "artwork_holds_unstamped": "2",
            "artwork_cursor_primary": "50/3/12/v1" if cursor is None else cursor,
        }
        # The cursor is back already; a serve's guard reads where it went instead.
        here = {"Container(50).CurrentItem": lost_to if serve else "7"}

        def infolabel(label):
            if label.startswith("Window(home).Property("):
                return home.get(label[22:-1], "")
            return here.get(label, "")

        def window_property(name, value=None, *args):
            home[name] = str(value)

        handler = handlers.PluginHandlers(
            {
                "info": "artwork",
                "target": "50",
                "prop_key": "9300",
                "focus_guard": "7",
                "cursor_key": "primary",
                "visit": "v1",
            }
            | (params or {})
        )
        handler.__dict__["window_id"] = WINDOW
        with patch_areas(
            infolabel=infolabel,
            window_property=window_property,
            topmost_window_id=lambda: WINDOW if on_top else MENU,
            set_items=lambda items: items,
            plugin_path=lambda name: name,
            focused_control_id=lambda window_id: 50,
            getCurrentWindowDialogId=lambda: 9999,
        ):
            if serve:
                handler.artwork()
            else:
                handler._artwork_held(lost_to)
        return (
            home["artwork_holds"],
            home["artwork_holds_unstamped"],
            home.get(f"artwork_held_{key}"),
        )

    NAMED, UNNAMED = ("5", "3", "7"), ("5", "2", None)

    def test_jumpbar_move_named_though_the_cursor_is_back(self):
        self.assertEqual(self.hold(), self.NAMED)

    def test_serve_names_the_position_its_guard_lost(self):
        self.assertEqual(self.hold(serve=True), self.NAMED)

    def test_list_move_new_visit(self):
        self.assertEqual(self.hold(visit="v2"), self.UNNAMED)

    def test_under_a_dialog(self):
        self.assertEqual(self.hold(on_top=False), self.UNNAMED)

    def test_not_a_move(self):
        self.assertEqual(self.hold(lost_to=""), self.UNNAMED)

    def test_cursor_container_in_another_window(self):
        cursor = "51/3/12/v1"  # Home over a trailer: Videos' view isn't here
        self.assertEqual(self.hold(cursor=cursor), self.UNNAMED)

    def test_cursor_cleared(self):
        self.assertEqual(self.hold(cursor=""), self.UNNAMED)

    def test_player_serve(self):
        params = {"target": "player", "cursor_key": ""}  # no cursor
        self.assertEqual(self.hold(params), self.UNNAMED)

    def test_identity_labels(self):
        params = {"identity_labels": "Container(50).ListItem.DBID"}
        self.assertEqual(self.hold(params), self.UNNAMED)

    def test_list_without_cursor_names_its_hold(self):
        params = {"cursor_key": "", "hold_key": "editor_50"}  # the playlist editor
        self.assertEqual(self.hold(params, cursor="", key="editor_50"), self.NAMED)
        self.assertEqual(self.hold(params, serve=True, key="editor_50"), self.NAMED)


class SlideshowGuard(unittest.TestCase):
    """Under Kodi's slideshow a run follows its picture; under another modal it holds."""

    def alive(
        self, live: str, modal: int = 12007, params: dict | None = None
    ) -> tuple[bool, str]:
        """
        Guard a run of picture 12/340 (or params' run) from Pictures, under a modal.

        :param live: The slide index Kodi shows now.
        :param modal: The topmost modal dialog.
        :param params: Guard params replacing the picture's.
        :return: (alive, lost_to).
        """
        handler = handlers.PluginHandlers(
            {"info": "artwork"}
            | (
                params
                or {
                    "focus_guard": "12/340",
                    "identity_labels": "Slideshow.SlideIndex",
                }
            )
        )
        handler.__dict__["window_id"] = PICTURES
        labels = {"Slideshow.SlideIndex": live}  # Container reads answer empty
        with patch_areas(
            infolabel=lambda label: labels.get(label, ""),
            getCurrentWindowId=lambda: PICTURES,
            getCurrentWindowDialogId=lambda: modal,
            _info_open=lambda: False,
        ):
            guard = handler._guard(through_info=True)
            return guard.alive(), guard.lost_to

    def test_the_same_picture_carries_on(self):
        self.assertEqual(self.alive("12/340"), (True, ""))

    def test_a_step_stops_the_run(self):
        self.assertEqual(self.alive("13/340"), (False, "13/340"))

    def test_another_modal_still_holds(self):
        self.assertEqual(self.alive("13/340", modal=MENU), (True, ""))

    def test_a_dual_rail_under_the_slideshow_holds(self):
        # Home's two-label guard reads "," at context 0 under the slideshow
        dual = {
            "focus_guard": "3,5",
            "identity_labels": "Container(32060).CurrentItem,Container(3206).CurrentItem",
        }
        self.assertEqual(self.alive("13/340", params=dual), (True, ""))


class EpgTimeLeft(unittest.TestCase):
    """A guide programme from its URL, against a fixed clock (UTC)."""

    def serve(
        self,
        now: str = "2026-11-16 20:22:05",
        start: str = "2026-11-16 20:00:00",
        runtime: int = 3600,
    ) -> list | None:
        """
        Run epg_time_left() with the clock stubbed; it reads nothing from Kodi.

        :param now: The clock.
        :param start: The programme's start, as its path holds it.
        :param runtime: The programme's runtime in seconds.
        :return: What it returned.
        """

        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                return datetime.fromisoformat(now).replace(tzinfo=tz)

        params = {
            "programme": f"pvr://guide/0012/{start}.epg",
            "runtime": str(runtime),
            "visit": "20:14:05",
        }
        with patch_areas(
            datetime=Clock,
            set_items=lambda items: items,
            plugin_path=lambda name: name,
        ):
            return handlers.PluginHandlers(params).epg_time_left()

    def test_time_left(self):
        (item,) = self.serve()
        self.assertEqual(item["label"], "pvr://guide/0012/2026-11-16 20:00:00.epg")
        self.assertEqual(item["properties"], {"time_left": "38m", "visit": "20:14:05"})

    def test_over_an_hour(self):
        (item,) = self.serve(now="2026-11-16 20:00:30", runtime=7200)
        self.assertEqual(item["properties"]["time_left"], "2h")

    def test_across_midnight(self):
        (item,) = self.serve(
            now="2026-11-17 00:05:00", start="2026-11-16 23:30:00", runtime=5400
        )
        self.assertEqual(item["properties"]["time_left"], "55m")

    def test_timeshifted_past_its_end(self):
        self.assertIsNone(self.serve(now="2026-11-16 21:00:10"))


class CoverSize(unittest.TestCase):
    """The visualisation's serve publishes its song's cover size, keyed by its file."""

    def publish(
        self,
        art: dict,
        params: dict | None = None,
        playing: str = "a.flac",
        alive: bool = True,
    ) -> list[tuple]:
        """
        Run _cover_size for a serve that started on a.flac and report its writes.

        :param art: The serve's art.
        :param params: The URL's params, the visualisation's by default.
        :param playing: Player.Filenameandpath at the write.
        :param alive: Whether the serve's guard holds.
        :return: The window_property calls, in order.
        """
        writes = []
        params = params or {"target": "player", "prop_key": "visualisation"}
        handler = handlers.PluginHandlers(
            {"info": "artwork", "icon_shape": "true"} | params
        )
        with patch_areas(
            infolabel=lambda label: playing,
            window_property=lambda *a: writes.append(a),
        ):
            handler._cover_size(art, "a.flac", lambda: alive)
        return writes

    def test_large(self):
        out = self.publish({"icon_width": "600", "icon_height": "700"})
        self.assertEqual(
            out,
            [
                ("cover_small_visualisation", False),
                ("cover_file_visualisation", "a.flac"),
            ],
        )

    def test_small_on_its_short_side(self):
        out = self.publish({"icon_width": "900", "icon_height": "499"})
        self.assertEqual(out[0], ("cover_small_visualisation", True))

    def test_no_cover_is_small(self):
        self.assertEqual(self.publish({})[0], ("cover_small_visualisation", True))

    def test_no_prop_key_no_suffix(self):
        out = self.publish({}, params={"target": "player"})
        self.assertEqual(out, [("cover_small", True), ("cover_file", "a.flac")])

    def test_song_moved_on(self):
        self.assertEqual(self.publish({}, playing="b.flac"), [])

    def test_guard_lost(self):
        self.assertEqual(self.publish({}, alive=False), [])

    def test_osd_serve_without_shape(self):
        params = {"target": "player", "prop_key": "musicosd", "icon_shape": "false"}
        self.assertEqual(self.publish({}, params), [])

    def test_shader(self):
        params = {"target": "player", "shader": "glow.glsl"}
        art = {"icon_width": "300", "icon_height": "300"}
        color = {"icon_palette_strong": "ffff0033"}
        small = {"COVER_SMALL": "1.0"}
        tinted = small | {"ACCENT": "vec3(1.000, 0.000, 0.200)"}
        for extra, changed, on_screen, defines, reloads in (
            (color, True, True, tinted, 1),
            (color, True, False, tinted, 0),
            (color, False, True, tinted, 0),
            ({}, True, True, small, 1),
        ):
            with (
                self.subTest(extra=extra, changed=changed, on_screen=on_screen),
                mock.patch(
                    "resources.lib.shared.shader.write_shader", return_value=changed
                ) as write,
                patch_areas(condition=lambda expr: on_screen),
                mock.patch.object(areas_artwork.log, "execute") as execute,
            ):
                self.publish(art | extra, params)
                write.assert_called_once_with("glow.glsl", defines, "")
                self.assertEqual(
                    execute.mock_calls,
                    [mock.call("Action(nextpreset,visualisation)")] * reloads,
                )

    def test_shader_picture_and_darken(self):
        player = {"target": "player", "shader": "aurora.glsl"}
        params = player | {"shader_picture": "background", "background_darken": "true"}
        for art, darken in (
            ({"background": "blur.png", "background_darken": "35"}, "0.35"),
            ({"background": "blur.png"}, "0.00"),
        ):
            with (
                self.subTest(art=art),
                mock.patch(
                    "resources.lib.shared.shader.write_shader", return_value=False
                ) as write,
            ):
                self.publish(art, params)
                write.assert_called_once_with(
                    "aurora.glsl", {"COVER_SMALL": "1.0", "DARKEN": darken}, "blur.png"
                )

    def test_unreadable_shader_keeps_the_art(self):
        params = {"target": "player", "shader": "none.glsl"}
        with mock.patch(
            "resources.lib.shared.shader.write_shader", side_effect=FileNotFoundError
        ):
            self.assertEqual(len(self.publish({}, params)), 2)

    def test_not_the_player(self):
        params = {"target": "50", "prop_key": "9300"}
        self.assertEqual(self.publish({}, params), [])


class ArtJobs(unittest.TestCase):
    """opts.art_jobs: a logo is measured only where a darken or a palette reads it."""

    BASE = {
        "background_url": "fanart.jpg",
        "background_blur": "true",
        "background_darken": "true",
        "clearlogo_url": "logo.png",
    }

    def jobs(self, **params: str) -> dict[str, list[str]]:
        """The jobs art_jobs gives for BASE plus params."""
        return opts.art_jobs(self.BASE | params)[1]

    def test_an_unread_logo_is_not_looked_up(self):
        self.assertNotIn("clearlogo", self.jobs())

    def test_a_crop_alone_is_not_measured(self):
        self.assertEqual(self.jobs(clearlogo_crop="true")["clearlogo"], ["crop"])

    def test_a_darken_naming_the_logo_measures_it(self):
        jobs = self.jobs(background_darken_source="clearlogo:1.5,fff0efef")
        self.assertEqual(jobs["clearlogo"], ["darken"])

    def test_a_slide_darken_naming_the_logo_measures_it(self):
        jobs = self.jobs(icon_url="slide.jpg", icon_darken_source="clearlogo:1.5")
        self.assertEqual(jobs["clearlogo"], ["darken"])

    def test_a_palette_measures_the_logo(self):
        jobs = self.jobs(clearlogo_crop="true", background_palette="true")
        self.assertEqual(jobs["clearlogo"], ["crop", "darken"])

    def test_other_arts_keep_their_measure(self):
        self.assertEqual(self.jobs()["background"], ["blur", "darken"])


class Neighbours(unittest.TestCase):
    """The images made ahead for the items next to the served one, in view 50."""

    PARAMS = {
        "info": "artwork",
        "target": "50",
        "background_source": PROBE,
        "background_blur": "true",
        "background_darken": "true",
        "clearlogo_source": SOURCE,
        "clearlogo_crop": "true",
        "icon_source": ICON_SOURCE,
        "icon_blur": "true",
        "icon_darken": "true",
        "icon_darken_label": "Heat • 1995",
    }

    def made(
        self,
        near: dict[str, str],
        cached: tuple[str, ...] = ("p1.jpg", "f1.jpg", "l1.png"),
        over: tuple[bool, ...] = (),
        fetched: dict[str, bool | None] | None = None,
        **params: str,
    ) -> list[tuple[dict, dict, str | None]]:
        """
        Prepare the item one on, and return each run's jobs, URLs and band label.

        :param near: The neighbour's labels, by field (Art(poster), Label, Year).
        :param cached: The images Kodi has a copy of.
        :param over: Whether the serve is over, at each ask; then not.
        :param fetched: Made at rest: what a fetch of each image Kodi lacks answers.
        :param params: Params over PARAMS.
        """
        own = {
            "Art(poster)": "p0.jpg",
            "Art(fanart)": "f0.jpg",
            "Art(clearlogo)": "l0.png",
            "Label": "Heat",
            "Year": "1995",
        }
        labels = {f"Container(50).ListItem(0).{k}": v for k, v in own.items()}
        labels |= {f"Container(50).ListItem(1).{k}": v for k, v in near.items()}
        labels |= {PROBE: "f0.jpg", SOURCE: "l0.png"}
        runs, over = [], iter(over)

        def images(jobs, art_opts, alive):
            urls = {art: opts.url for art, opts in art_opts.items() if opts.url}
            runs.append((jobs, urls, art_opts["icon"].darken.label))

        handler = handlers.PluginHandlers(
            self.PARAMS | params, superseded=lambda: next(over, False)
        )
        handler.__dict__["window_id"] = WINDOW
        with (
            patch_areas(
                infolabel=lambda label: labels.get(label, ""),
                get_infolabels=label_reads(lambda label: labels.get(label, "")),
                topmost_window_id=lambda: WINDOW,
            ),
            mock.patch.object(cache, "kodi_cached_file", lambda url: url in cached),
            mock.patch.object(
                editor, "ImageEditor", lambda: SimpleNamespace(image_processor=images)
            ),
        ):
            if fetched is None:
                handler._prepare_neighbours((1,))
            else:
                with mock.patch.object(cache, "fetch_ahead", fetched.get):
                    self.went_on = handler._prepare_items(
                        handler._recipe(), (1,), fetch=True
                    )
        return runs

    NEAR = {
        "Art(poster)": "p1.jpg",
        "Art(fanart)": "f1.jpg",
        "Art(clearlogo)": "l1.png",
        "Label": "Ronin",
        "Year": "1998",
    }

    def test_each_image_by_the_key_its_own_came_from(self):
        ((jobs, urls, label),) = self.made(self.NEAR)
        self.assertEqual(
            urls, {"background": "f1.jpg", "clearlogo": "l1.png", "icon": "p1.jpg"}
        )
        self.assertEqual(jobs["background"], ["blur", "darken"])
        self.assertEqual(jobs["icon"], ["blur", "darken"])
        self.assertEqual(label, "Ronin • 1998")

    def test_a_label_of_other_words_leaves_the_band(self):
        ((jobs, _, label),) = self.made(
            self.NEAR, icon_darken_label="A crew of thieves"
        )
        self.assertEqual((jobs["icon"], label), (["blur"], None))

    def test_no_art_under_the_key_no_image(self):
        ((jobs, urls, _),) = self.made(self.NEAR | {"Art(fanart)": ""})
        self.assertNotIn("background", jobs)
        self.assertEqual(urls["icon"], "p1.jpg")

    def test_art_kodi_lacks_is_left(self):
        ((jobs, *_),) = self.made(self.NEAR, cached=("p1.jpg", "l1.png"))
        self.assertEqual(set(jobs), {"clearlogo", "icon"})

    def test_a_year_on_one_side_only_leaves_the_band(self):
        ((jobs, _, label),) = self.made(self.NEAR | {"Year": ""})
        self.assertEqual((jobs["icon"], label), (["blur"], None))

    def test_a_move_during_the_reads_makes_nothing(self):
        self.assertEqual(self.made(self.NEAR, over=(True,)), [])

    def test_at_rest_art_kodi_lacks_is_fetched_first(self):
        fetched = {"f1.jpg": True, "l1.png": False}
        ((jobs, *_),) = self.made(self.NEAR, cached=("p1.jpg",), fetched=fetched)
        self.assertEqual(set(jobs), {"background", "icon"})
        self.assertIs(self.went_on, False)  # the logo is tried at the next rest
        self.made(self.NEAR, cached=("p1.jpg", "l1.png"), fetched={"f1.jpg": True})
        self.assertIs(self.went_on, True)

    def test_a_server_that_keeps_a_fetch_waiting_ends_the_rest(self):
        runs = self.made(self.NEAR, cached=("p1.jpg",), fetched={"f1.jpg": None})
        self.assertEqual((runs, self.went_on), ([], None))

    def test_only_an_episodes_still_kodi_lacks_is_fetched(self):
        video = "image://video@%2fa.mkv/"
        for thumb, dbtype, fetched, asked in (
            ("image://http%3a%2f%2fs%2f1.jpg/", "episode", True, ["http://s/1.jpg"]),
            ("s1.jpg", "episode", False, ["s1.jpg"]),
            ("s1.jpg", "episode", None, ["s1.jpg"]),  # a silent server: tried again
            ("p1.jpg", "episode", True, []),  # Kodi has it
            ("DefaultVideo.png", "episode", True, []),
            (video, "episode", True, []),
            ("", "episode", True, []),
            ("s1.jpg", "movie", True, []),
        ):
            with self.subTest(thumb=thumb, dbtype=dbtype, fetched=fetched):
                item = "Container(50).ListItem(1)"
                labels = {f"{item}.DBType": dbtype, f"{item}.Art(thumb)": thumb}
                handler = handlers.PluginHandlers(self.PARAMS)
                handler.superseded = lambda: False
                with (
                    patch_areas(infolabel=lambda label: labels.get(label, "")),
                    mock.patch.object(cache, "kodi_cached_file", "p1.jpg".__eq__),
                    mock.patch.object(
                        cache, "fetch_ahead", return_value=fetched
                    ) as ask,
                ):
                    self.assertIs(handler._fetch_still(1), bool(fetched))
                self.assertEqual([call.args[0] for call in ask.mock_calls], asked)

    def test_a_recipe_makes_the_same_of_any_item(self):
        recipe = areas_artwork.Recipe(
            self.PARAMS | {"icon_url": "a"}, {"icon": "x"}, []
        )
        other = recipe._replace(params=recipe.params | {"icon_url": "b"})
        radius = recipe._replace(params=recipe.params | {"icon_blur_radius": "9"})
        self.assertEqual(recipe.shape(), other.shape())
        self.assertNotEqual(recipe.shape(), radius.shape())

    def test_recipes_are_kept_for_the_next_session(self):
        recipe = areas_artwork.Recipe({"a": "b"}, {"icon": "poster"}, ["Heat", "1995"])
        kept = {(10000, "3200"): ("q", recipe, 0), (10025, None): ("r", recipe, 10025)}
        with mock.patch.object(areas_artwork, "RECIPES", STAGE / "recipes.json"):
            self.assertEqual(areas_artwork.read_recipes(), {})
            areas_artwork.write_recipes(kept)
            self.assertEqual(areas_artwork.read_recipes(), kept)


if __name__ == "__main__":
    unittest.main()
