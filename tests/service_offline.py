"""
Offline checks for the service's build boundary (resources/lib/service/monitor.py):
a build that raises is logged, and the player monitor, slideshow and helper_active
still start; a start shows a slide before its build, unless asleep, and a slide that
raises is logged and the start goes on; a start whose check builds raises
helper_reloading=rebuild before that slide, moves it on to reload with the
ReloadSkin and clears it if no reload follows; helper_building is up from each check's
plan through its reload, cleared when planning raises; helper_speed_dial follows
the skin naming info=speed_dial; each skin keeps its own runtime state; a script
rebuild sets and clears helper_reloading, and the editor close and delete_orphans reload only when the
build wrote (or for a host open once the session has closed), else clear it; a
script reload queues helper_reloading=reload just before its ReloadSkin; an
editor that fails to open leaves no editor named; the service's reload waits while a
settings editor's session runs, ten minutes at most, and raises the dots again, with
a frame, before a covered reload unless an editor's rebuild holds them. Under the
screensaver only lyrics follow, while audio plays; a pass of the loop that raises is
logged once per traceback and the next one runs, an activation that raised tried again;
the loop ending releases the active state once, with no GUI calls, left for the next
start to clear (M836), Kodi's kill (SystemExit) never; asleep or
with the display off (helper_asleep set either way), only the slideshow rests.
played_version moves only for a counted play. Subtitles match the preferred languages as
codes on Omega and Kodi 22, never prefer a commentary, and step through several
languages in turn. A trailer request that lands under a modal is dropped; its path
reaches PlayMedia escaped, as a skin string's does; trailer_info and item_info are read
whole, and read empty leave trailer and item. A clashing add-on's feature turned on or
off queues the clashes check. Clear add-on cache's word has the server serve its lists
again and the slideshow move on at once; a start publishes the kept count of Clears
(cache_version), unset at 0. A skin switch, update or reload drops the loaded fonts. A
template edited without a version bump, or a choice saved but never built, rebuilds on
the next start, and outputs
replaced from outside (a same-version zip) are checked once settled. Run from the helper
root: python tests/service_offline.py
"""

import json
import sqlite3
import sys
import tempfile
import unittest
from contextlib import AbstractContextManager, contextmanager
from pathlib import Path
from unittest.mock import Mock, call, patch

from build_offline import HELPER, _module, install_stubs

STAGE = Path(tempfile.mkdtemp())
COUNTS = install_stubs(HELPER, STAGE, STAGE, verbose=False)
(STAGE / "addon.xml").write_text('<addon id="skin.test" />')
MAPPINGS = STAGE / "extras" / "templates" / "mappings"
MAPPINGS.mkdir(parents=True)
(MAPPINGS / "mappings_test.json").write_text(
    '{"test": {"mode": "dynamic", "items": ["row"]}}'
)
sys.modules["xbmc"].Monitor = type("Monitor", (), {"abortRequested": lambda self: True})
DIALOG = sys.modules["xbmcgui"].Dialog = Mock()


class Editor:
    """DynamicEditor stand-in: closes at once, its state changed if ``changed``."""

    changed = True

    def __init__(self, *args):
        self.runtime_manager = Mock(runtime_state=Editor.changed)
        self._runtime_state_snapshot = False
        # The id onInit reads; the stubbed top dialog is never it, so it's gone at once.
        self._window_id = "13002"

    def doModal(self):
        pass

    def release(self):
        pass


_module("resources.lib.windows.dynamiceditor", DynamicEditor=Editor)
_module(
    "resources.lib.art.slideshow",
    Slideshow=lambda kept=None: Mock(shown=None),
    clear_slides=Mock(),
)
_module("resources.lib.service.player", PlayerMonitor=Mock, clear_leftovers=Mock())
_module("resources.lib.service.rows", RowServer=Mock)
_module("resources.lib.service.serve", Server=Mock)
_module(
    "resources.lib.shared.profiles",
    PROFILES="special://masterprofile/profiles.xml",
    SWITCHING="helper_profile_switching",
    prepare_profiles=Mock(),
    publish_profiles=Mock(),
    save_outputs=Mock(),
)
sys.path.insert(0, str(HELPER))

from resources.lib.builders import build_elements  # noqa: E402
from resources.lib.builders.runtime import RuntimeStateManager  # noqa: E402
from resources.lib.builders.substitution import TokenError  # noqa: E402
from resources.lib.script import actions  # noqa: E402
from resources.lib.service import monitor, trailer  # noqa: E402
from resources.lib.shared import art_details, utilities  # noqa: E402
from resources.lib.shared.parser import parse_params  # noqa: E402
from resources.lib.shared.story_links import CHECKED  # noqa: E402
from resources.lib.shared.utilities import (  # noqa: E402
    resolver_cache_path,
    runtime_state_path,
    window_property,
)

CACHE, STATE = Path(resolver_cache_path()), Path(runtime_state_path())
RAISES = Mock(side_effect=TokenError("unknown token"))
REAL = monitor.BuildElements
monitor.ADDON.getLocalizedString = str
TOAST = call().notification("32000", "32215", time=8000)


def built(written: bool) -> Mock:
    """A BuildElements whose seeded state forces a full build, returning ``written``."""
    build = Mock()
    build.return_value.runtime_manager.initialize_runtime_state.return_value = True
    build.return_value.run.return_value = written
    return build


def home_label(text: str) -> str:
    """infolabel for ``Window(home).Property(name)``, read from the stub's Home."""
    name = text.removeprefix("Window(home).Property(")[:-1]
    return sys.modules["xbmcgui"].Window().getProperty(name)


def as_skin(skin_id: str) -> AbstractContextManager:
    """The active skin's id reads as ``skin_id`` (the cache stamp keeps skin.test)."""
    return patch.object(utilities, "skin_id", lambda folder: skin_id)


def not_expressions(path: str) -> bool:
    """Every output but the expressions file exists: a partial build."""
    return "expressions" not in path


@contextmanager
def making(built: dict):
    """Builds that make ``built``, the first with no last build to reuse."""
    Path(utilities.build_pieces_path()).unlink(missing_ok=True)
    with patch.object(REAL, "_process_builders", return_value=built):
        yield


@contextmanager
def failing_write():
    """A build with an output to write, whose XML save fails on a full disk."""
    with (
        making({"expressions": {"a": "b"}}),
        patch.object(build_elements, "write_xml", side_effect=OSError("disk full")),
    ):
        yield


class BuildBoundary(unittest.TestCase):
    def setUp(self):
        self.errors = COUNTS["ERROR"]
        DIALOG.reset_mock()
        self.start()

    def start(self):
        """A fresh service, as after a Kodi restart."""
        window_property(monitor.ACTIVE_PROPERTY)
        window_property(monitor.SPEED_DIAL_PROPERTY)
        self.service = monitor.Monitor()
        self.service._reload = Mock()

    def follow(self, build, version="1", output_exists=lambda path: True):
        with (
            patch.object(monitor, "BuildElements", build),
            patch.object(monitor, "skin_uses_builder", lambda: True),
            patch.object(monitor, "validate_path", output_exists),
        ):
            self.service._follow("skin", version)

    def test_a_skin_switch_or_update_drops_the_loaded_fonts(self):
        with patch.object(monitor, "load_font") as load_font:
            self.follow(Mock())
        load_font.cache_clear.assert_called_once()

    def test_reads_are_held_on_a_switch_of_skin_but_not_at_kodis_start(self):
        with patch.object(monitor, "settle_switch") as settle:
            self.follow(Mock())
            settle.assert_not_called()
            self.start()
            with (
                patch.object(monitor, "skin_uses_builder", lambda: False),
                patch.object(monitor.clashes, "restore"),
            ):
                self.service._follow("estuary", "1")
            settle.assert_not_called()
            self.follow(Mock())
            settle.assert_called_once()

    def test_raising_build_still_activates(self):
        self.follow(RAISES)
        self.assertTrue(self.service.player_monitor)
        self.assertTrue(self.service.slideshow)
        self.assertEqual(
            sys.modules["xbmcgui"].Window().getProperty(monitor.ACTIVE_PROPERTY),
            "true",
        )
        self.assertEqual(COUNTS["ERROR"], self.errors + 1)
        self.service._reload.assert_not_called()

    def test_a_start_shows_a_slide_before_the_build_unless_asleep(self):
        for asleep in (False, True):
            with self.subTest(asleep=asleep):
                self.start()
                self.service.asleep = asleep
                ticked = []
                build = built(written=False)
                build.return_value.run.side_effect = lambda: ticked.append(
                    self.service.slideshow.tick.called
                )
                self.follow(build)
                self.assertEqual(ticked, [not asleep])

    def test_a_first_slide_that_raises_still_lets_the_build_run(self):
        build = built(written=False)
        slideshow = Mock(shown=None, **{"tick.side_effect": OSError("share gone")})
        with patch.object(monitor, "Slideshow", return_value=slideshow):
            self.follow(build)
        build.return_value.run.assert_called_once()
        self.assertTrue(self.service.player_monitor)
        self.assertEqual(COUNTS["ERROR"], self.errors + 1)

    def test_pin_items_show_only_while_the_skin_names_speed_dial(self):
        window = sys.modules["xbmcgui"].Window()
        self.follow(built(written=False))
        self.assertEqual(window.getProperty(monitor.SPEED_DIAL_PROPERTY), "")
        widgets = MAPPINGS / "mappings_widgets.json"
        widgets.write_text('{"w": {"content": "plugin://x/?info=speed_dial&v=1"}}')
        self.addCleanup(widgets.unlink)
        self.follow(built(written=False), version="2")
        self.assertEqual(window.getProperty(monitor.SPEED_DIAL_PROPERTY), "true")
        self.service._deactivate()
        self.assertEqual(window.getProperty(monitor.SPEED_DIAL_PROPERTY), "")

    def test_raising_build_on_skin_update_keeps_monitors(self):
        self.follow(built(written=False))
        player_monitor = self.service.player_monitor
        self.follow(RAISES, version="2")
        self.assertIs(self.service.player_monitor, player_monitor)
        self.assertEqual(COUNTS["ERROR"], self.errors + 1)
        self.service._reload.assert_not_called()

    def test_raising_build_shows_a_toast(self):
        self.follow(RAISES)
        self.assertEqual(DIALOG.mock_calls, [call(), TOAST])

    def test_good_build_shows_no_toast(self):
        self.follow(built(written=True))
        DIALOG.assert_not_called()

    def test_kodi_stop_is_not_caught(self):
        with self.assertRaises(SystemExit):
            self.follow(Mock(side_effect=SystemExit))

    def test_written_outputs_reload(self):
        self.follow(built(written=True))
        self.service._reload.assert_called_once()
        self.assertEqual(COUNTS["ERROR"], self.errors)

    def builds_on_start(self):
        """Start the service with the real builder; return how many builds ran."""
        self.start()
        with patch.object(REAL, "run", autospec=True, side_effect=REAL.run) as run:
            self.follow(REAL)
        return run.call_count

    def seed(self):
        """Saved state and current cache, then drop the state: next start seeds."""
        STATE.unlink(missing_ok=True)
        CACHE.unlink(missing_ok=True)
        self.assertEqual(self.builds_on_start(), 1)
        self.assertEqual(self.builds_on_start(), 0)
        STATE.unlink()

    def test_seeded_failed_build_retries_next_start(self):
        self.seed()
        self.start()
        raises = TokenError("unknown token")
        with patch.object(REAL, "_process_builders", side_effect=raises):
            self.follow(REAL)
        self.assertTrue(STATE.exists())
        self.assertFalse(CACHE.exists())
        self.assertEqual(self.builds_on_start(), 1)
        self.assertTrue(CACHE.exists())
        self.assertEqual(self.builds_on_start(), 0)

    def test_seeded_then_mirrors_raise_retries_next_start(self):
        self.seed()
        self.start()
        raises = TokenError("unknown token")
        with patch.object(
            RuntimeStateManager, "reconcile_skin_mirrors", side_effect=raises
        ):
            self.follow(REAL)
        self.assertEqual(COUNTS["ERROR"], self.errors + 1)
        self.assertTrue(STATE.exists())
        self.assertFalse(CACHE.exists())
        self.assertEqual(self.builds_on_start(), 1)

    def test_run_seeding_for_itself_retries_next_start(self):
        self.seed()
        raises = TokenError("unknown token")
        with patch.object(REAL, "_process_builders", side_effect=raises):
            with self.assertRaises(TokenError):
                REAL().run()
        self.assertTrue(STATE.exists())
        self.assertFalse(CACHE.exists())
        self.assertEqual(self.builds_on_start(), 1)

    def test_seeded_good_build_needs_no_extra_build(self):
        self.seed()
        self.assertEqual(self.builds_on_start(), 1)
        self.assertTrue(CACHE.exists())
        self.assertEqual(self.builds_on_start(), 0)

    def current_cache(self):
        """Saved state and a current cache: a start with nothing to do."""
        STATE.unlink(missing_ok=True)
        CACHE.unlink(missing_ok=True)
        self.assertEqual(self.builds_on_start(), 1)
        self.assertEqual(self.builds_on_start(), 0)

    def test_same_stamp_failed_write_retries_next_start(self):
        self.current_cache()
        with failing_write(), self.assertRaises(OSError):
            REAL().run()
        self.assertFalse(CACHE.exists())
        self.assertEqual(self.builds_on_start(), 1)
        self.assertEqual(self.builds_on_start(), 0)

    def test_new_stamp_failed_write_retries_next_start(self):
        self.current_cache()
        stale = json.loads(CACHE.read_text()) | {"stamp": "old"}
        CACHE.write_text(json.dumps(stale))
        self.start()
        with failing_write():
            self.follow(REAL)
        self.assertEqual(COUNTS["ERROR"], self.errors + 1)
        self.service._reload.assert_not_called()
        self.assertFalse(CACHE.exists())
        self.assertEqual(self.builds_on_start(), 1)
        self.assertEqual(self.builds_on_start(), 0)

    def test_partial_build_keeps_a_current_cache(self):
        self.current_cache()
        before = CACHE.read_bytes()
        self.start()
        with patch.object(REAL, "run", autospec=True, side_effect=REAL.run) as run:
            self.follow(REAL, output_exists=not_expressions)
        run.assert_called_once()
        self.assertEqual(run.call_args.args[0].selected, ["expressions"])
        self.assertEqual(CACHE.read_bytes(), before)

    def test_an_output_another_profile_wrote_is_rebuilt(self):
        self.current_cache()
        output = STAGE / monitor.BUILDER_CONFIG["expressions"]["write_path"]
        output.parent.mkdir(exist_ok=True)
        self.addCleanup(output.unlink)
        with making({"expressions": {"a": "b"}}):
            REAL().run()
            ours = output.read_bytes()
            self.assertEqual(self.builds_on_start(), 0)
            output.write_bytes(ours.replace(b">b<", b">c<"))  # profile B's state
            self.assertEqual(self.builds_on_start(), 1)
            self.assertEqual(output.read_bytes(), ours)
            self.assertEqual(self.builds_on_start(), 0)

    def test_a_choice_saved_but_never_built_is_built_once(self):
        self.current_cache()
        RuntimeStateManager.from_templates().update_runtime_setting(
            "test", 0, "size", "large"
        )  # as an editor writes it, then Kodi is killed before its close builds
        self.assertEqual(self.builds_on_start(), 1)
        self.assertEqual(self.builds_on_start(), 0)

    def test_an_edited_template_is_rebuilt(self):
        self.current_cache()
        controls = STAGE / "extras" / "templates" / "controls" / "controls_test.json"
        controls.parent.mkdir(exist_ok=True)
        self.addCleanup(controls.unlink)
        controls.write_text('{"mapping": "test", "controls": {}}')  # same versions
        self.assertEqual(self.builds_on_start(), 1)
        self.assertEqual(self.builds_on_start(), 0)

    def test_a_deleted_output_is_built_alone(self):
        self.current_cache()
        built = {"expressions": {"a": "b"}, "variables": {"v": "w"}}
        includes, kept, deleted = (
            STAGE / monitor.BUILDER_CONFIG[b]["write_path"]
            for b in ("includes", *built)
        )
        includes.parent.mkdir(exist_ok=True)
        includes.write_text("<includes />")  # the build keeps what it doesn't make
        for path in (includes, kept, deleted):
            self.addCleanup(path.unlink, missing_ok=True)
        with making(built):
            REAL().run()
            before = json.loads(CACHE.read_text())
            deleted.unlink()
            self.start()
            with patch.object(REAL, "run", autospec=True, side_effect=REAL.run) as run:
                self.follow(REAL, output_exists=lambda path: Path(path).exists())
        run.assert_called_once()
        self.assertEqual(run.call_args.args[0].selected, ["variables"])
        self.assertTrue(deleted.exists())
        self.assertEqual(json.loads(CACHE.read_text()), before)

    def test_builders_with_no_templates_need_no_build_at_the_next_start(self):
        self.current_cache()  # this skin ships mappings alone
        self.start()
        with patch.object(REAL, "run", autospec=True, side_effect=REAL.run) as run:
            self.follow(REAL, output_exists=lambda path: Path(path).exists())
        run.assert_not_called()

    def test_failed_partial_build_is_a_full_build_next_start(self):
        self.current_cache()
        self.start()
        with failing_write():
            self.follow(REAL, output_exists=not_expressions)
        self.assertFalse(CACHE.exists())
        self.assertEqual(self.builds_on_start(), 1)

    def other_skin(self, skin_id: str) -> list[Path]:
        """Files ``skin_id`` will keep, removed after the test."""
        with as_skin(skin_id):
            files = [Path(runtime_state_path()), Path(resolver_cache_path())]
        for path in files:
            self.addCleanup(path.unlink, missing_ok=True)
        return files

    def test_each_skin_keeps_its_own_state(self):
        self.current_cache()
        before = STATE.read_bytes()
        other_state, other_cache = self.other_skin("skin.other")
        with as_skin("skin.other"):
            self.assertEqual(self.builds_on_start(), 1)
        self.assertTrue(other_state.exists() and other_cache.exists())
        self.assertEqual(STATE.read_bytes(), before)
        self.assertEqual(self.builds_on_start(), 0)

    def test_a_reset_clears_only_the_active_skin(self):
        self.current_cache()
        other_state, _ = self.other_skin("skin.other")
        with as_skin("skin.other"):
            self.builds_on_start()
        utilities.reset_dev_state()
        self.assertFalse(STATE.exists())
        self.assertTrue(other_state.exists())


class ServiceReload(unittest.TestCase):
    def setUp(self):
        self.addCleanup(window_property, "helper_reloading")
        self.service = monitor.Monitor()
        self.service.skin = "skin", "1"
        self.service._settle = Mock(return_value=True)
        self.service.waitForAbort = Mock(return_value=False)
        for patcher in (
            patch.object(monitor, "skin_path", lambda: "skin"),
            patch.object(monitor, "skin_version", lambda path: "1"),
            patch.object(monitor.xbmc, "executebuiltin"),
            # Its quiet has its own checks (reload_quiet_offline.py).
            patch.object(
                monitor,
                "reload_skin",
                lambda: monitor.xbmc.executebuiltin("ReloadSkin()"),
            ),
            patch.object(monitor, "infolabel", home_label),
        ):
            self.enterContext(patcher)

    def reloading(self):
        return sys.modules["xbmcgui"].Window().getProperty("helper_reloading")

    def test_skin_update_raises_the_dots_and_waits_before_the_checks(self):
        self.service.player_monitor = Mock()
        seen = []
        self.service._settle.side_effect = (
            lambda: seen.append(
                (self.reloading(), self.service.waitForAbort.call_count)
            )
            or True
        )
        self.service._reload()
        self.assertEqual(seen, [("reload", 1)])
        self.assertEqual(self.reloading(), "reload")
        monitor.xbmc.executebuiltin.assert_called_once_with("ReloadSkin()")

    def reload_after(self, during_settle: str) -> list:
        """Waits and builtins after a covered reload's settle left ``during_settle``."""
        self.service.player_monitor = Mock()
        steps = []
        self.service._settle.side_effect = lambda: (
            window_property("helper_reloading", value=during_settle) or True
        )
        self.service.waitForAbort.side_effect = lambda secs: steps.append(secs)
        monitor.xbmc.executebuiltin.side_effect = steps.append
        self.service._reload()
        return steps[1:]  # the first wait is the cover's before the settle

    def test_a_wait_the_splash_gave_up_on_raises_the_dots_with_a_frame(self):
        # reload_splash's 10 s cap cleared it while an editor was open.
        self.assertEqual(
            self.reload_after(""), [monitor.RELOAD_COVER_SECS, "ReloadSkin()"]
        )
        self.assertEqual(self.reloading(), "reload")

    def test_a_reload_over_an_editors_rebuild_leaves_its_dots_alone(self):
        self.service.player_monitor = Mock()
        for skin in ("skin", "other"):  # sent, then dropped
            with self.subTest(skin):
                window_property("helper_reloading", value="rebuild")
                self.service.skin = skin, "1"
                self.service._reload()
                self.assertEqual(self.reloading(), "rebuild")
                self.service.waitForAbort.assert_not_called()

    def test_an_editors_rebuild_keeps_its_own_dots(self):
        self.assertEqual(self.reload_after("rebuild"), ["ReloadSkin()"])
        self.assertEqual(self.reloading(), "rebuild")

    def test_a_reload_drops_the_loaded_fonts(self):
        with patch.object(monitor, "load_font") as load_font:
            self.service._reload()
        load_font.cache_clear.assert_called_once()

    def test_a_reload_clears_the_scan_versions(self):
        home = sys.modules["xbmcgui"].Window()
        for name in ("scan_version_video", "scan_version_music"):
            home.setProperty(name, "7")
            self.addCleanup(window_property, name)
        self.service.skin = "other", "1"  # dropped: the lists stay, so do they
        self.service._reload()
        self.assertEqual(home.getProperty("scan_version_video"), "7")
        self.service.skin = "skin", "1"
        self.service._reload()
        self.assertEqual(home.getProperty("scan_version_video"), "")
        self.assertEqual(home.getProperty("scan_version_music"), "")

    def test_a_start_clears_the_scan_versions(self):
        home = sys.modules["xbmcgui"].Window()
        for name in ("scan_version_video", "scan_version_music"):
            home.setProperty(name, "7")
            self.addCleanup(window_property, name)
        monitor.Monitor()  # a profile load restarts the service and reloads the skin
        self.assertEqual(home.getProperty("scan_version_video"), "")
        self.assertEqual(home.getProperty("scan_version_music"), "")

    def test_a_start_publishes_the_kept_cache_version_unset_at_0(self):
        home = sys.modules["xbmcgui"].Window()
        self.addCleanup(window_property, "cache_version")
        self.addCleanup(utilities.CACHE_VERSION_FILE.unlink, missing_ok=True)
        utilities.CACHE_VERSION_FILE.parent.mkdir(parents=True, exist_ok=True)
        utilities.CACHE_VERSION_FILE.write_text("3")  # three Clears, before a restart
        monitor.Monitor()
        self.assertEqual(home.getProperty("cache_version"), "3")
        utilities.CACHE_VERSION_FILE.unlink()  # images never cleared
        monitor.Monitor()
        self.assertEqual(home.getProperty("cache_version"), "")

    def test_fullscreen_video_gets_no_cover(self):
        self.service.player_monitor = Mock()
        with patch.object(monitor, "condition", lambda text: True):
            self.service._reload()
        self.assertEqual(self.reloading(), "")
        self.service.waitForAbort.assert_not_called()
        monitor.xbmc.executebuiltin.assert_called_once_with("ReloadSkin()")

    def test_dropped_reload_clears_the_dots(self):
        self.service.player_monitor = Mock()
        self.service.skin = "other", "1"
        self.service._reload()
        self.service.waitForAbort.assert_called_once()
        self.assertFalse(self.service.reload_due)
        self.assertEqual(self.reloading(), "")
        monitor.xbmc.executebuiltin.assert_not_called()

    def test_a_start_without_its_own_rebuild_dots_raises_none(self):
        # Over a film, or another's dots: the check raised none.
        self.service._reload()
        self.assertEqual(self.reloading(), "")
        self.service.waitForAbort.assert_not_called()
        monitor.xbmc.executebuiltin.assert_called_once_with("ReloadSkin()")

    def test_deferred_reload_clears_the_dots(self):
        self.service.player_monitor = Mock()
        self.service.skin = "skin", "0"
        self.service._reload()
        self.service.waitForAbort.assert_called_once()
        self.assertTrue(self.service.reload_due)
        self.assertEqual(self.reloading(), "")
        monitor.xbmc.executebuiltin.assert_not_called()

    def test_kodi_exiting_during_the_wait_sends_no_reload(self):
        self.service.player_monitor = Mock()
        self.service.waitForAbort.return_value = True
        self.service._reload()
        self.service._settle.assert_not_called()
        monitor.xbmc.executebuiltin.assert_not_called()

    def test_a_start_builds_dots_move_on_to_reload_with_no_wait(self):
        window_property("helper_reloading", value="rebuild")
        self.service.rebuilding = True
        self.service._reload()
        self.assertFalse(self.service.rebuilding)
        self.service.waitForAbort.assert_not_called()
        # Queued with the reload, so Kodi runs both in one pass of its messages.
        self.assertEqual(
            monitor.xbmc.executebuiltin.mock_calls,
            [call("SetProperty(helper_reloading,reload,home)"), call("ReloadSkin()")],
        )

    def test_lapsed_dots_are_not_raised_again_over_a_film_started_since(self):
        self.service.player_monitor = Mock()
        steps = []
        self.service._settle.side_effect = (
            lambda: window_property("helper_reloading") or True
        )
        self.service.waitForAbort.side_effect = steps.append
        monitor.xbmc.executebuiltin.side_effect = steps.append
        # Not full screen when _reload starts, full screen by the send.
        with patch.object(monitor, "condition", Mock(side_effect=[False, True])):
            self.service._reload()
        self.assertEqual(steps, [monitor.RELOAD_COVER_SECS, "ReloadSkin()"])
        self.assertEqual(self.reloading(), "")

    def test_a_film_since_the_check_drops_its_dots_before_the_reload(self):
        window_property("helper_reloading", value="rebuild")
        self.service.rebuilding = True
        # Not full screen when _reload starts, full screen by the send.
        with patch.object(monitor, "condition", Mock(side_effect=[False, True])):
            self.service._reload()
        self.assertEqual(self.reloading(), "")
        self.assertFalse(self.service.rebuilding)
        monitor.xbmc.executebuiltin.assert_called_once_with("ReloadSkin()")

    def test_a_start_builds_dots_that_lapsed_come_back_with_a_frame(self):
        # reload_splash's 60 s cap cleared them while an editor was open.
        window_property("helper_reloading", value="rebuild")
        self.service.rebuilding = True
        steps = []
        self.service._settle.side_effect = (
            lambda: window_property("helper_reloading") or True
        )
        self.service.waitForAbort.side_effect = steps.append
        monitor.xbmc.executebuiltin.side_effect = steps.append
        self.service._reload()
        self.assertEqual(steps, [monitor.RELOAD_COVER_SECS, "ReloadSkin()"])
        self.assertEqual(self.reloading(), "reload")


class StartRebuildDots(unittest.TestCase):
    """
    A start whose check builds raises helper_reloading=rebuild before its first slide
    and the build, moves it on to reload with the ReloadSkin and clears it when no
    reload follows; nothing to build, a skin update, a film or another's dots: none.
    """

    def setUp(self):
        self.addCleanup(window_property, "helper_reloading")
        DIALOG.reset_mock()
        self.addCleanup(window_property, "helper_building")
        self.seen, self.version, self.at_reload = [], "1", []
        slideshow = Mock(shown=None, **{"tick.side_effect": lambda: self.note("slide")})
        for patcher in (
            patch.object(monitor, "Slideshow", return_value=slideshow),
            patch.object(monitor, "skin_uses_builder", lambda: True),
            patch.object(monitor, "validate_path", lambda path: True),
            patch.object(monitor, "skin_path", lambda *args: "skin"),
            patch.object(monitor, "skin_version", lambda path: self.version),
            patch.object(monitor, "infolabel", home_label),
            patch.object(monitor.xbmc, "executebuiltin", self.builtin),
        ):
            self.enterContext(patcher)
        self.fresh()

    def fresh(self):
        """A fresh service, as after a Kodi restart."""
        self.seen.clear()
        self.service = monitor.Monitor()
        self.service._settle = Mock(return_value=True)
        self.service.waitForAbort = Mock(return_value=False)
        self.service.abortRequested = Mock(return_value=False)

    def note(self, step: str) -> None:
        self.seen.append((step, self.reloading()))

    def builtin(self, text: str, wait: bool = False) -> None:
        if text == "ReloadSkin()":
            self.seen.append(text)
            self.at_reload.append(self.building())
        elif text.startswith("SetProperty(helper_reloading,"):
            window_property("helper_reloading", value=text.split(",")[1])

    def reloading(self) -> str:
        return sys.modules["xbmcgui"].Window().getProperty("helper_reloading")

    def check(self, written=False, due=True, error=None, version="1"):
        """Follow the skin at ``version`` with a build due or not."""
        build = built(written)
        build.return_value.runtime_manager.initialize_runtime_state.return_value = due

        def run():
            self.note("build")
            if error:
                raise error
            return written

        build.return_value.run.side_effect = run
        self.version = version
        with (
            patch.object(monitor, "BuildElements", build),
            patch.object(monitor, "cache_is_current", lambda *args: not due),
        ):
            self.service._follow("skin", version)

    def test_a_start_that_builds_raises_the_dots_before_the_slide(self):
        self.check(written=True)
        self.assertEqual(
            self.seen, [("slide", "rebuild"), ("build", "rebuild"), "ReloadSkin()"]
        )
        self.assertEqual(self.reloading(), "reload")
        self.assertFalse(self.service.rebuilding)
        self.service.waitForAbort.assert_not_called()

    def test_a_start_with_nothing_to_build_leaves_the_property_alone(self):
        self.check(due=False)
        self.assertEqual(self.seen, [("slide", "")])
        self.assertEqual(self.reloading(), "")

    def test_a_start_build_that_writes_nothing_clears_the_dots(self):
        self.check(written=False)
        self.assertEqual(self.seen, [("slide", "rebuild"), ("build", "rebuild")])
        self.assertEqual(self.reloading(), "")
        self.assertFalse(self.service.rebuilding)

    def test_a_failed_start_build_clears_the_dots_with_a_toast(self):
        self.check(error=OSError("disk full"))
        self.assertEqual(self.seen, [("slide", "rebuild"), ("build", "rebuild")])
        self.assertEqual(self.reloading(), "")
        self.assertEqual(DIALOG.mock_calls, [call(), TOAST])
        self.assertTrue(self.service.player_monitor)

    def test_a_check_that_raises_still_shows_the_slide(self):
        with patch.object(monitor, "validate_path", side_effect=OSError):
            self.check(written=True)
        self.assertEqual(self.seen, [("slide", "")])
        self.assertEqual(self.reloading(), "")

    def test_a_postponed_start_reload_clears_the_dots(self):
        with patch.object(monitor, "skin_version", lambda path: "2"):  # updating
            self.check(written=True)
        self.assertNotIn("ReloadSkin()", self.seen)
        self.assertTrue(self.service.reload_due)
        self.assertEqual(self.reloading(), "")

    def test_dev_mode_raises_the_dots_and_always_reloads(self):
        with patch.object(monitor.ADDON, "getSettingBool", "dev_mode".__eq__):
            self.check(written=False, due=False)
        self.assertEqual(
            self.seen, [("slide", "rebuild"), ("build", "rebuild"), "ReloadSkin()"]
        )
        self.assertEqual(self.reloading(), "reload")

    def test_a_skin_update_build_raises_no_rebuild_dots(self):
        self.check(due=False)
        self.seen.clear()
        self.check(written=True, version="2")
        # The update's covered reload raises reload before its settle, as before.
        self.assertEqual(self.seen, [("build", ""), "ReloadSkin()"])

    def building(self) -> str:
        return sys.modules["xbmcgui"].Window().getProperty("helper_building")

    def test_every_planned_build_holds_helper_building_through_its_reload(self):
        held = []
        for case in ({}, {"version": "2"}):  # a start, then a skin update
            with self.subTest(case):
                self.at_reload.clear()
                with patch.object(
                    self, "note", lambda step: held.append(self.building())
                ):
                    self.check(written=True, **case)
                self.assertEqual(held[-1], "true")  # during the build
                self.assertEqual(self.at_reload, ["true"])  # as the reload is sent
                self.assertEqual(self.building(), "")

    def test_a_failed_build_still_clears_helper_building(self):
        self.check(error=OSError("disk full"))
        self.assertEqual(self.building(), "")

    def test_helper_building_is_up_while_planning_and_cleared_when_it_raises(self):
        held = []

        def plan(path):
            held.append(self.building())
            raise OSError("share gone")

        with patch.object(monitor, "validate_path", plan):
            self.check(written=True)
        self.assertEqual(held, ["true"])
        self.assertEqual(self.building(), "")

    def test_a_check_with_nothing_to_build_clears_one_left_set(self):
        window_property("helper_building", value="true")  # a killed service's
        self.check(due=False)
        self.assertEqual(self.building(), "")

    def test_no_rebuild_dots_over_a_film_or_anothers_dots(self):
        with self.subTest("film"):
            with patch.object(monitor, "condition", lambda text: True):
                self.check(written=False)
            self.assertEqual(self.seen, [("slide", ""), ("build", "")])
        with self.subTest("another's"):
            self.fresh()
            window_property("helper_reloading", value="rebuild")  # an editor's
            self.check(written=False)
            self.assertEqual(self.seen, [("slide", "rebuild"), ("build", "rebuild")])
            self.assertEqual(self.reloading(), "rebuild")

    def test_the_guard_names_every_full_screen_window(self):
        for window in (
            "fullscreenvideo",
            "fullscreengame",
            "visualisation",
            "slideshow",
        ):
            self.assertIn(f"Window.IsActive({window})", monitor.FULL_SCREEN)

    def test_a_film_started_during_the_build_drops_the_dots_for_its_reload(self):
        def film(text: str) -> bool:
            return ("build", "rebuild") in self.seen

        with patch.object(monitor, "condition", film):
            self.check(written=True)
        self.assertEqual(
            self.seen, [("slide", "rebuild"), ("build", "rebuild"), "ReloadSkin()"]
        )
        self.assertEqual(self.reloading(), "")
        self.assertFalse(self.service.rebuilding)

    def test_kodi_stopping_during_the_build_clears_the_dots(self):
        with self.assertRaises(SystemExit):
            self.check(error=SystemExit())
        self.assertEqual(self.seen, [("slide", "rebuild"), ("build", "rebuild")])
        self.assertEqual(self.reloading(), "")
        self.assertFalse(self.service.rebuilding)


class SettleWaitsForAnEditor(unittest.TestCase):
    """
    The service's reload waits while a settings editor's session runs (a reload would
    close its window), through its close and rebuild, ten minutes at most.
    """

    def waits(self, closes_after: int = 3) -> int:
        """Settle with the widgets editor named; how many 0.2 s waits it took."""
        home = sys.modules["xbmcgui"].Window()
        self.addCleanup(window_property, "active_editor_name")
        window_property("active_editor_name", value="widgets")
        service, waits = monitor.Monitor(), []

        def wait(secs):
            waits.append(secs)
            if len(waits) == closes_after:  # the editor's session ends
                window_property("active_editor_name")
            return False

        def builtin(text):
            name, value, _ = text.removeprefix("SetProperty(")[:-1].split(",")
            home.setProperty(name, value)

        service.waitForAbort = wait
        with (
            patch.object(monitor.xbmc, "executebuiltin", builtin),
            patch.object(monitor, "infolabel", home_label),
        ):
            self.assertTrue(service._settle())
        self.assertEqual(home.getProperty(monitor.SETTLE_PROPERTY), "")
        return len(waits)

    def test_settle_ends_only_once_the_editor_session_has_ended(self):
        self.assertEqual(self.waits(), 3)

    def test_no_editor_holds_the_reload_past_the_backstop(self):
        with patch.object(monitor, "EDITOR_WAIT_SECS", 0):
            self.assertEqual(self.waits(closes_after=1000), 0)


class RebuildSplash(unittest.TestCase):
    def reloading(self):
        return sys.modules["xbmcgui"].Window().getProperty("helper_reloading")

    def test_failed_rebuild_clears_the_splash_with_a_toast(self):
        DIALOG.reset_mock()
        with (
            patch.object(REAL, "run", side_effect=OSError("disk full")),
            self.assertRaises(OSError),
        ):
            actions._rebuild()
        self.assertEqual(self.reloading(), "")
        self.assertEqual(DIALOG.mock_calls, [call(), TOAST])

    def test_good_rebuild_keeps_the_splash(self):
        self.addCleanup(window_property, "helper_reloading")
        with patch.object(REAL, "run", return_value=True):
            self.assertTrue(actions._rebuild())
        self.assertEqual(self.reloading(), "rebuild")

    def test_rebuild_that_wrote_nothing_keeps_the_splash(self):
        self.addCleanup(window_property, "helper_reloading")
        with patch.object(REAL, "run", return_value=False):
            self.assertFalse(actions._rebuild())
        self.assertEqual(self.reloading(), "rebuild")


class ReloadSkinAction(unittest.TestCase):
    def test_clears_the_scan_versions_then_queues_reload_before_the_reload(self):
        home = sys.modules["xbmcgui"].Window()
        for name in ("scan_version_video", "scan_version_music"):
            home.setProperty(name, "7")
            self.addCleanup(window_property, name)
        did = []
        with (
            patch.object(actions.log, "execute", did.append),
            patch.object(actions, "reload_skin", lambda: did.append("reload_skin")),
        ):
            actions._reload_skin()
        # Queued with the reload, so no tick of reload_splash falls between them.
        self.assertEqual(
            did, ["SetProperty(helper_reloading,reload,home)", "reload_skin"]
        )
        self.assertEqual(home.getProperty("scan_version_video"), "")
        self.assertEqual(home.getProperty("scan_version_music"), "")


class ReloadGate(unittest.TestCase):
    """
    Editor close and delete_orphans reload only when the build wrote, or for a host
    active once the session has closed; otherwise they clear helper_reloading.
    """

    def outcome(self, action, written, host_active=False, **kwargs):
        """Run ``action``; return (rebuilt, reloaded, helper_reloading cleared)."""
        rebuild, reload = Mock(return_value=written), Mock()
        prop = Mock(wraps=window_property)
        # The host reads as active at the open, then only once the gate has reopened,
        # so a host check made before that (inside the session) misses it.
        reopened = call("active_editor_name", value="")
        with (
            patch.object(actions, "_rebuild", rebuild),
            patch.object(actions, "_reload_skin", reload),
            patch.object(
                actions,
                "condition",
                lambda text: not prop.called
                or host_active
                and reopened in prop.call_args_list,
            ),
            patch.object(actions, "window_property", prop),
            patch.object(
                actions.xbmc,
                "Monitor",
                return_value=Mock(**{"abortRequested.return_value": False}),
            ),
        ):
            action(**kwargs)
        cleared = call("helper_reloading") in prop.call_args_list
        return rebuild.called, reload.called, cleared

    def close(self, written, changed=True, **kwargs):
        Editor.changed = changed
        home = sys.modules["xbmcgui"].Window()

        def read(label):
            return home.getProperty(label.partition("Property(")[2][:-1])

        with patch.object(actions, "infolabel", read):
            return self.outcome(
                actions.dynamic_settings_window, written, mapping="test", **kwargs
            )

    def orphans(self, written, removed=1):
        manager = Mock(**{"delete_orphans.return_value": removed})
        with patch.object(RuntimeStateManager, "from_templates", return_value=manager):
            return self.outcome(actions.delete_orphans, written, child_mapping="test")

    def test_editor_close(self):
        cases = {
            "written": (self.close(True), (True, True, False)),
            "not written": (self.close(False), (True, False, True)),
            "host left": (self.close(False, host="skinsettings"), (True, False, True)),
            "host entered again": (
                self.close(False, host="skinsettings", host_active=True),
                (True, True, False),
            ),
            "unchanged": (self.close(True, changed=False), (False, False, False)),
        }
        for name, (got, wanted) in cases.items():
            with self.subTest(name):
                self.assertEqual(got, wanted)

    def test_a_host_left_during_the_open_delay_opens_nothing(self):
        editor = sys.modules["resources.lib.windows.dynamiceditor"]
        waits = []
        with (
            patch.object(editor, "DynamicEditor") as opened,
            patch.object(actions.xbmc, "sleep", waits.append, create=True),
            patch.object(actions, "condition", side_effect=lambda _: not waits),
        ):
            actions.dynamic_settings_window(
                mapping="test", host="skinsettings", open_delay="150"
            )
        self.assertEqual(waits, [150])
        opened.assert_not_called()

    def test_an_editor_that_fails_to_open_leaves_no_editor_named(self):
        missing = Mock(side_effect=RuntimeError("XML File for Window is missing"))
        with (
            patch.object(
                sys.modules["resources.lib.windows.dynamiceditor"],
                "DynamicEditor",
                missing,
            ),
            self.assertRaises(RuntimeError),
        ):
            actions.dynamic_settings_window(mapping="test")
        home = sys.modules["xbmcgui"].Window()
        self.assertEqual(home.getProperty("active_editor_name"), "")

    def test_delete_orphans(self):
        self.assertEqual(self.orphans(True), (True, True, False))
        self.assertEqual(self.orphans(False), (True, False, True))
        self.assertEqual(self.orphans(True, removed=0), (False, False, False))

    def test_delete_orphans_in_a_wizard_waits_for_its_end(self):
        wizard = "Window(home).Property(helper_wizard)"
        with patch.object(actions, "infolabel", lambda label: label == wizard):
            self.assertEqual(self.orphans(True), (False, False, False))


class RebuildAction(unittest.TestCase):
    """
    rebuild() closes every dialog, then rebuilds and always reloads, one at a time; a
    reset asks first and sets the state aside, which an undo swaps back in. A failed
    build puts the state, the outputs and the skin settings back.
    """

    def setUp(self):
        self.home = sys.modules["xbmcgui"].Window()
        self.before = Path(utilities.before_reset_path())
        STATE.write_text("mine")
        self.before.unlink(missing_ok=True)
        for path in (STATE, self.before):
            self.addCleanup(path.unlink, missing_ok=True)
        self.addCleanup(window_property, "helper_reloading")

    def run_action(self, yes=True, build=None, **kwargs):
        """Run it; return its steps in order, and the progress bar."""
        steps = Mock()
        steps.build.side_effect = build
        steps.wait.side_effect = lambda *args: steps.held(
            self.home.getProperty(actions.REBUILDING)
        )
        DIALOG.reset_mock()
        DIALOG.return_value.yesno.return_value = yes
        bar = Mock()
        with (
            patch.object(actions, "_rebuild", steps.build),
            patch.object(actions, "_reload_skin", steps.reload),
            patch.object(actions, "_wait_property", steps.wait),
            patch.object(actions.log, "execute", steps.execute),
            patch.object(actions.xbmcgui, "DialogProgressBG", bar, create=True),
        ):
            try:
                actions.rebuild(**kwargs)
            finally:
                self.assertEqual(self.home.getProperty(actions.REBUILDING), "")
        return steps.mock_calls, bar.return_value

    def test_always_reloads_under_a_bar_that_outlasts_the_reload(self):
        steps, bar = self.run_action()
        self.assertEqual(
            steps,
            [
                call.execute("Dialog.Close(all,true)"),
                call.build(),
                call.reload(),
                call.execute(f"SetProperty({actions.REBUILDING},reloaded,home)"),
                call.wait(actions.REBUILDING, "reloaded", 60),
                call.held("true"),
            ],
        )
        self.assertEqual(bar.mock_calls, [call.create("32013"), call.close()])
        self.assertEqual(STATE.read_text(), "mine")

    def test_open_settings_windows_close_before_the_other_dialogs(self):
        self.home.setProperty("active_editor_name", "viewsettings")
        self.addCleanup(window_property, "active_editor_name")
        steps, _ = self.run_action()
        self.assertEqual(
            steps[:6],
            [
                call.execute("NotifyAll(script.copacetic.helper,close_editors)"),
                call.wait("active_editor_name", "", 60),
                call.held("true"),
                call.wait("helper_reloading", "", 15),
                call.held("true"),
                call.execute("Dialog.Close(all,true)"),
            ],
        )

    def test_a_second_one_does_nothing(self):
        def press_again():
            for kwargs in ({}, {"reset": "true"}, {"undo": "true"}):
                actions.rebuild(**kwargs)

        steps, _ = self.run_action(build=press_again)
        self.assertEqual(steps.count(call.build()), 1)
        DIALOG.return_value.yesno.assert_not_called()

    def test_reuses_no_template_group(self):
        pieces = Path(utilities.build_pieces_path())
        pieces.write_text("{}")
        self.run_action()
        self.assertFalse(pieces.exists())

    def test_a_reset_answered_no_touches_nothing(self):
        self.assertEqual(self.run_action(yes=False, reset="true")[0], [])
        self.assertEqual(STATE.read_text(), "mine")
        self.assertFalse(self.before.exists())

    def test_a_reset_builds_with_no_state_and_undo_swaps_it_back(self):
        def seed():
            self.assertFalse(STATE.exists())
            STATE.write_text("defaults")

        self.run_action(build=seed, reset="true")
        for state, before in (("mine", "defaults"), ("defaults", "mine")):
            self.run_action(undo="true")
            self.assertEqual(STATE.read_text(), state)
            self.assertEqual(self.before.read_text(), before)

    def test_a_rebuild_that_fails_leaves_all_as_it_was(self):
        first, later, missing = (
            STAGE / config["write_path"] for config in monitor.BUILDER_CONFIG.values()
        )
        first.parent.mkdir(exist_ok=True)
        missing.unlink(missing_ok=True)
        for path in (first, later, missing):
            self.addCleanup(path.unlink, missing_ok=True)

        def half_a_build():
            for path in (STATE, first, missing):
                path.write_text("defaults")
            raise OSError("disk full")

        for kwargs in ({}, {"reset": "true"}, {"undo": "true"}):
            for path in (STATE, self.before, first, later):
                path.write_text(path.name)
            files = actions._rebuild_files()
            with (
                self.subTest(kwargs),
                patch.object(RuntimeStateManager, "reconcile_skin_mirrors") as mirrors,
            ):
                with self.assertRaises(OSError):
                    self.run_action(build=half_a_build, **kwargs)
                self.assertEqual(actions._rebuild_files(), files)
                self.assertIsNone(files[missing])
                mirrors.assert_called_once_with()

    def test_undo_with_no_reset_only_says_so(self):
        self.assertEqual(self.run_action(undo="true")[0], [])
        DIALOG.return_value.notification.assert_called_once_with("32052", "32257")
        self.assertEqual(STATE.read_text(), "mine")


class ReplacedOutputs(unittest.TestCase):
    """Outputs a same-version zip replaced are checked once two polls agree."""

    def polls(self, stats: list, current: bool = False, login: bool = False) -> Mock:
        service = object.__new__(monitor.Monitor)
        service.outputs = service.outputs_polled = ("built",)
        service.idle = False
        check = Mock()
        with (
            patch.object(monitor, "condition", return_value=login),
            patch.object(monitor, "output_stats", Mock(side_effect=stats)),
            patch.object(monitor, "cache_is_current", lambda stamp, digests: current),
            patch.object(monitor, "cache_stamp", lambda: "stamp"),
            patch.object(monitor, "output_digests", dict),
            patch.object(service, "_builder_elements", check, create=True),
        ):
            for _ in stats:
                service._watch_outputs()
        return check

    def test_unchanged_outputs_are_left(self):
        self.polls([("built",)] * 3).assert_not_called()

    def test_replaced_outputs_are_checked_once_settled(self):
        check = self.polls([("zip, half",), ("zip",), ("zip",), ("zip",)])
        check.assert_called_once_with()

    def test_another_profiles_outputs_are_left_on_the_login_screen(self):
        self.polls([("kids",)] * 3, login=True).assert_not_called()

    def test_removed_outputs_are_checked(self):
        check = self.polls([(None,), (None,)], current=True)
        check.assert_called_once_with()

    def test_an_editors_recorded_build_is_not_checked_again(self):
        self.polls([("edit",), ("edit",)], current=True).assert_not_called()


class PlayedVersion(unittest.TestCase):
    """played_version moves only when a closed song's play count changed."""

    def bumped(self, closed: dict, counts: dict) -> list:
        service = object.__new__(monitor.Monitor)
        service.closed, service.server = closed, None
        details = lambda type, dbid, properties, parent: {  # noqa: E731
            "playcount": counts[dbid]
        }
        with (
            patch.object(monitor, "condition", lambda expression: False),
            patch.object(monitor, "library_details", details),
            patch.object(monitor, "window_property") as prop,
        ):
            service._album_bump()
        self.assertEqual(service.closed, {})
        return [c.args[0] for c in prop.call_args_list]

    def test_a_counted_play_bumps(self):
        self.assertEqual(self.bumped({7: 3}, {7: 4}), ["played_version"])

    def test_a_skipped_song_does_not(self):
        self.assertEqual(self.bumped({7: 3}, {7: 3}), [])

    def test_one_counted_of_a_burst_bumps_once(self):
        self.assertEqual(self.bumped({7: 3, 8: 0}, {7: 3, 8: 1}), ["played_version"])

    def test_the_bar_is_the_list_the_server_served_it_in(self):
        service = object.__new__(monitor.Monitor)
        service.closed, service.server = {}, Mock(**{"served.return_value": 9123})
        read = []
        with (
            patch.object(monitor, "condition", lambda c: read.append(c) or True),
            patch.object(monitor, "window_property"),
        ):
            service._album_bump()
            service.server.served.return_value = 0  # none served: a plugin bar's
            service._album_bump()
        service.server.served.assert_called_with("progressbar")
        service.server.again.assert_called_once_with(9123)
        self.assertIn("Container(9123)", read[0])
        self.assertIn(f"Container({monitor.PLUGIN_BAR})", read[1])

    def test_stop_rewatch_serves_the_bar_again(self):
        service = object.__new__(monitor.Monitor)
        service.server = Mock(**{"served.return_value": 9010})
        word = f"Other.{monitor.REWATCH_STOPPED}"
        with patch.object(monitor, "window_property") as prop:
            service.onNotification("someone.else", word, "null")  # not the action's
            service.server.again.assert_not_called()
            service.onNotification(monitor.log.ADDON_ID, word, "null")
            service.server.again.assert_called_once_with(9010)  # its served list
            service.server = None  # the skin left: a plugin bar's version alone
            service.onNotification(monitor.log.ADDON_ID, word, "null")
        self.assertEqual(
            [c.args[0] for c in prop.call_args_list], ["progress_version"] * 2
        )

    def test_a_cleared_cache_serves_the_lists_again(self):
        service = object.__new__(monitor.Monitor)
        service.server, service.slideshow = Mock(), Mock(next_slide_at=99.0)
        word = f"Other.{monitor.CACHE_CLEARED}"
        service.onNotification("someone.else", word, "null")  # not the action's
        service.server.refill.assert_not_called()
        self.assertEqual(service.slideshow.next_slide_at, 99.0)
        service.onNotification(monitor.log.ADDON_ID, word, "null")
        service.server.refill.assert_called_once_with()
        self.assertEqual(service.slideshow.next_slide_at, 0.0)  # its blur is gone
        service.server = service.slideshow = None  # the skin left: nothing to serve
        service.onNotification(monitor.log.ADDON_ID, word, "null")

    def test_an_update_keeps_a_pending_close_waiting(self):
        service = object.__new__(monitor.Monitor)
        service.closed, service.player_monitor = {7: 3}, Mock()
        service._song_update = Mock()
        service.onNotification("xbmc", "AudioLibrary.OnUpdate", '{"type": "song"}')
        service._song_update.assert_not_called()  # its read would beat the write
        service.closed = {}
        service.onNotification("xbmc", "AudioLibrary.OnUpdate", '{"type": "song"}')
        service._song_update.assert_called_once_with()

    def test_a_video_update_serves_the_bar_and_details_again(self):
        service = object.__new__(monitor.Monitor)
        service.player_monitor, service._video_update = None, Mock()
        update = '{"item": {"type": "episode", "id": 5}, "playcount": 1}'
        service.onNotification("xbmc", "VideoLibrary.OnUpdate", update)
        service.player_monitor = Mock()  # active from here
        scan = (
            '{"item": {"type": "movie", "id": 6}, "added": true, "transaction": true}'
        )
        service.onNotification("xbmc", "VideoLibrary.OnUpdate", scan)
        saved = '{"id": -1, "type": ""}'  # a file's or plugin's play (CSaveFileState)
        service.onNotification("xbmc", "VideoLibrary.OnUpdate", saved)
        service._video_update.assert_not_called()  # inactive, a scan's, not library
        service.onNotification("xbmc", "VideoLibrary.OnUpdate", update)
        service._video_update.assert_called_once_with()
        lists = {"progressbar": 9010, "metadata": 9000}
        service.server = Mock(**{"served.side_effect": lambda info: lists.get(info, 0)})
        service._video_bump()  # metadata first: a follow_tmdb bar follows its fetch
        self.assertEqual(service.server.again.call_args_list, [call(9000), call(9010)])
        lists, service.server.again = {"metadata": 9000}, Mock()  # a plugin bar's
        service._video_bump()
        service.server.again.assert_called_once_with(9000)
        service.server = None  # the skin left
        service._video_bump()

    def test_a_scans_end_catches_its_updates_up(self):
        service = object.__new__(monitor.Monitor)
        service.player_monitor, service._video_update = None, Mock()
        with patch.object(monitor, "ApiCacheHandler") as cache:
            service.onNotification("xbmc", "VideoLibrary.OnScanFinished", "null")
            service._video_update.assert_not_called()  # inactive
            service.player_monitor = Mock()
            service.onNotification("xbmc", "VideoLibrary.OnScanFinished", "null")
            service._video_update.assert_called_once_with()
            service.onNotification("xbmc", "VideoLibrary.OnCleanFinished", "null")
            self.assertEqual(service._video_update.call_count, 2)  # a clean's alone too
            for end in ("OnScanFinished", "OnCleanFinished"):  # music's: no video bump
                service.onNotification("xbmc", f"AudioLibrary.{end}", "null")
            self.assertEqual(service._video_update.call_count, 2)
        # each end, inactive too, drops the genre ids genre_paths caches; music's, the
        # artists' places too, and its clean's the kept mixes; both, the story links'
        # check
        genres, places = "library:genres:%", "library:artist-places"
        self.assertEqual(
            cache.return_value.clear.call_args_list,
            [call(genres, CHECKED)] * 3
            + [
                call(genres, CHECKED, places),
                call(genres, CHECKED, places, "library:mix:%"),
            ],
        )
        # one title removed drops the check alone
        with patch.object(monitor, "ApiCacheHandler") as cache:
            for kind in ("movie", "episode"):
                data = json.dumps({"type": kind, "id": 5})
                service.onNotification("xbmc", "VideoLibrary.OnRemove", data)
        cache.return_value.drop.assert_called_once_with(CHECKED)
        with patch.object(monitor, "ApiCacheHandler") as cache:
            cache.return_value.clear.side_effect = sqlite3.OperationalError("locked")
            with self.assertRaises(sqlite3.OperationalError):
                service.onNotification("xbmc", "VideoLibrary.OnScanFinished", "null")
        self.assertEqual(service._video_update.call_count, 3)  # caught up first

    def test_a_scans_end_moves_its_librarys_scan_version(self):
        service = object.__new__(monitor.Monitor)
        service.player_monitor, service._video_update = None, Mock()
        with (
            patch.object(monitor, "ApiCacheHandler"),
            patch.object(monitor, "window_property") as prop,
        ):
            service.onNotification("xbmc", "VideoLibrary.OnScanFinished", "null")
            prop.assert_not_called()  # inactive
            service.player_monitor = Mock()
            for end in ("VideoLibrary.OnCleanFinished", "AudioLibrary.OnCleanFinished"):
                service.onNotification("xbmc", end, "null")
            prop.assert_not_called()  # a clean adds nothing to an empty list
            for end in ("VideoLibrary.OnScanFinished", "AudioLibrary.OnScanFinished"):
                service.onNotification("xbmc", end, "null")
        self.assertEqual(
            [c.args[0] for c in prop.call_args_list],
            ["scan_version_video", "scan_version_music"],
        )

    def test_a_one_item_refresh_drops_its_librarys_genre_ids(self):
        service = object.__new__(monitor.Monitor)
        service.player_monitor = None  # dropped whether active or not
        updates = (
            '{"item": {"type": "movie", "id": 6}, "added": true}',  # a refresh's
            '{"item": {"type": "episode", "id": 5}, "added": true}',
            '{"item": {"type": "movie", "id": 6}, "added": true, "transaction": true}',
            '{"item": {"type": "episode", "id": 5}, "playcount": 1}',  # watched
            '{"item": {"type": "unknown"}, "added": true}',  # no library of genres
        )
        with patch.object(monitor, "ApiCacheHandler") as cache:
            for update in updates:
                service.onNotification("xbmc", "VideoLibrary.OnUpdate", update)
        self.assertEqual(
            cache.return_value.drop.call_args_list,
            [
                call("library:genres:movie"),
                call(CHECKED),
                call("library:genres:tvshow"),
            ],
        )
        cache.return_value.clear.assert_not_called()  # a scan's end drops them all
        service.player_monitor, service._video_update = Mock(), Mock()
        with patch.object(monitor, "ApiCacheHandler") as cache:
            cache.return_value.drop.side_effect = sqlite3.OperationalError("locked")
            with self.assertRaises(sqlite3.OperationalError):
                service.onNotification("xbmc", "VideoLibrary.OnUpdate", updates[0])
        service._video_update.assert_called_once_with()  # re-served first

    def test_a_video_update_drops_the_items_kept_tmdb_id(self):
        from resources.lib.apis.tmdb import context

        service = object.__new__(monitor.Monitor)
        service.player_monitor = None  # dropped whether active or not
        ids = {("tvshow", 3): "1399", ("tvshow", 4): "1400", ("movie", 3): "603"}
        context._TMDB_IDS.update(ids)
        self.addCleanup(context._TMDB_IDS.clear)
        refresh = '{"item": {"type": "tvshow", "id": 3}, "added": true}'
        with patch.object(monitor, "ApiCacheHandler"):  # its genre ids (above)
            service.onNotification("xbmc", "VideoLibrary.OnUpdate", refresh)
        service.onNotification("xbmc", "VideoLibrary.OnUpdate", '{"type": "movie"}')
        kept = {("tvshow", 4): "1400", ("movie", 3): "603"}  # others, and a bare id
        self.assertEqual(context._TMDB_IDS, kept)
        update = '{"type": "tvshow", "id": 4}'  # AnnounceUpdate's shape
        service.onNotification("xbmc", "VideoLibrary.OnUpdate", update)
        self.assertEqual(context._TMDB_IDS, {("movie", 3): "603"})

    def test_overlapping_bumps_share_nothing(self):
        service = object.__new__(monitor.Monitor)
        seen = []

        class Racing(dict):
            """A second Timer takes the songs between the first's count and pop."""

            def popitem(self):
                if not seen:
                    seen.append("raced")
                    service._album_bump()
                return super().popitem()

        def details(type, dbid, properties, parent):
            seen.append(dbid)
            return {"playcount": 4}

        service.closed, service.server = Racing({7: 3}), None
        with (
            patch.object(monitor, "condition", lambda expression: False),
            patch.object(monitor, "library_details", details),
            patch.object(monitor, "window_property") as prop,
        ):
            service._album_bump()
        self.assertEqual(seen, [7])
        self.assertEqual([c.args[0] for c in prop.call_args_list], ["played_version"])


class LyricsUnderTheScreensaver(unittest.TestCase):
    def test_only_the_queue_and_lyrics_follow_while_audio_plays(self):
        service = object.__new__(monitor.Monitor)
        service.kept, service.starting = None, False
        service.idle, service.skin = True, ("skin", "1")
        service.activating = False
        service.player_monitor = Mock(
            **{
                "isPlayingAudio.side_effect": [True, False],
                "watch_lyrics.return_value": 0.2,
                "watch_queue.side_effect": ValueError,  # holds up no lyrics
            }
        )
        service.failures = set()
        waits = []
        service.waitForAbort = waits.append
        service.abortRequested = Mock(side_effect=[False, False, True])
        service.poller, service._deactivate = Mock(), Mock()
        service._watch_outputs = Mock()
        with (
            patch.object(monitor, "skin_path", lambda: "skin"),
            patch.object(monitor, "skin_version", lambda skin: "1"),
        ):
            service._run()
        self.assertEqual(waits, [0.2, 2])  # a song, then nothing playing
        service.player_monitor.watch_queue.assert_called_once()
        service.poller.assert_not_called()
        service._deactivate.assert_called_once()


class LoopRaises(unittest.TestCase):
    """One bad pass of the service's loop is logged once and the next one runs."""

    def service(self, passes: int) -> monitor.Monitor:
        """A service whose loop runs so many passes, its waits noted in self.waits."""
        service = object.__new__(monitor.Monitor)
        service.kept, service.starting = None, False
        service.idle, service.skin = False, ("skin", "1")
        service.activating = service.reload_due = False
        service.player_monitor, service.slideshow = Mock(), None
        service.server, service.activate_due, service.failures = None, 0.0, set()
        service.rows = None
        service.abortRequested = Mock(side_effect=[False] * passes + [True] * 9)
        service._deactivate, service._watch_outputs = Mock(), Mock()
        self.waits = []
        service.waitForAbort = self.waits.append
        return service

    def run_loop(self, service: monitor.Monitor) -> None:
        with (
            patch.object(monitor, "skin_path", lambda: "skin"),
            patch.object(monitor, "skin_version", lambda skin: "1"),
            patch.object(monitor, "skin_uses_builder", lambda: True),
        ):
            service._run()

    def test_a_raising_pass_is_logged_once_and_the_next_pass_runs(self):
        service = self.service(passes=4)
        # A message new on each pass is the same error.
        raises = [ValueError("a"), ValueError("b"), None, KeyError]
        service.poller = Mock(side_effect=raises)
        errors = COUNTS["ERROR"]
        self.run_loop(service)
        self.assertEqual(service.poller.call_count, 4)
        self.assertEqual(COUNTS["ERROR"], errors + 2)  # one per error type and place
        self.assertEqual(self.waits, [1, 1, 1])
        service._deactivate.assert_called_once_with(gui=False)  # at the stop alone

    def test_a_caller_logs_so_many_distinct_errors_at_most(self):
        seen, errors = set(), COUNTS["ERROR"]
        for n in range(monitor.log.ONCE_CAP + 5):
            try:
                raise type(f"Error{n}", (Exception,), {})
            except Exception:
                monitor.log.exception_once("pass", seen)
        self.assertEqual(len(seen), monitor.log.ONCE_CAP)
        self.assertEqual(COUNTS["ERROR"], errors + monitor.log.ONCE_CAP)

    def test_watching_the_outputs_never_holds_up_the_poll(self):
        service = self.service(passes=2)
        service._watch_outputs.side_effect = OSError
        service.poller = Mock()
        self.run_loop(service)
        self.assertEqual(service.poller.call_count, 2)

    def test_an_activation_that_keeps_raising_backs_off(self):
        # Each failed pass asks once more, before its GUI calls.
        service = self.service(passes=12)
        service.skin, service.player_monitor = (None, None), None
        service._builder_elements = Mock()
        clock = [100.0]
        tries = []

        def server() -> None:
            tries.append(clock[0])
            raise RuntimeError("can't start new thread")

        service.waitForAbort = lambda secs: clock.__setitem__(0, clock[0] + 10)
        with (
            patch.object(monitor, "Server", side_effect=server),
            patch.object(monitor.time, "monotonic", lambda: clock[0]),
        ):
            self.run_loop(service)
        self.assertEqual(tries[:4], [100.0, 110.0, 140.0, 170.0])

    def test_a_clashes_check_that_raises_still_activates(self):
        service = self.service(passes=3)
        service.skin, service.player_monitor = (None, None), None
        service.poller, service._builder_elements = Mock(), Mock()
        service._check_clashes = Mock(side_effect=OSError)
        errors = COUNTS["ERROR"]
        with patch.object(monitor, "Server", Mock()) as server:
            self.run_loop(service)
        server.assert_called_once()
        self.assertEqual(service.poller.call_count, 3)
        self.assertEqual(COUNTS["ERROR"], errors + 1)

    def test_kodis_kill_releases_nothing(self):
        # SystemExit can land after a restarted service set helper_active again.
        service = self.service(passes=1)
        service.poller = Mock(side_effect=SystemExit)
        with self.assertRaises(SystemExit):
            self.run_loop(service)
        service._deactivate.assert_not_called()

    def test_an_activation_that_raises_is_tried_again_without_its_check(self):
        # Three passes: the failed one asks once more, before its GUI calls.
        service = self.service(passes=4)
        service.skin, service.player_monitor = (None, None), None
        service.poller = Mock()
        service._builder_elements, service._check_clashes = Mock(), Mock()
        servers = [Mock(), Mock()]
        home = sys.modules["xbmcgui"].Window()
        with (
            patch.object(monitor, "Server", side_effect=servers),
            patch.object(
                monitor, "publish_profiles", side_effect=[ValueError("bad"), None]
            ),
        ):
            self.run_loop(service)
        service._builder_elements.assert_called_once_with(start=True)
        servers[0].stop.assert_called_once()  # no second worker beside the retry's
        self.assertIs(service.server, servers[1])
        self.assertFalse(service.activating)
        self.assertEqual(service.poller.call_count, 2)
        self.assertEqual(home.getProperty(monitor.ACTIVE_PROPERTY), "true")


class AbortMakesNoGuiCalls(unittest.TestCase):
    """M836: a log off from a key press holds the GUI lock while Kodi waits."""

    def service(self) -> monitor.Monitor:
        service = object.__new__(monitor.Monitor)
        service.kept, service.starting = None, False
        service.idle, service.skin = False, ("skin", "1")
        service.activating, service.failures = False, set()
        service.player_monitor, service.slideshow = Mock(), Mock()
        service.server = server = Mock()
        service.rows = Mock()
        service.song_bump, service.video_bump = Mock(), None
        self.server, self.bump = server, service.song_bump
        return service

    def test_the_loop_ending_on_abort_releases_without_gui_calls(self):
        service = self.service()
        player_monitor = service.player_monitor
        service.abortRequested = Mock(return_value=True)
        with (
            patch.object(monitor, "skin_path", lambda: "skin"),
            patch.object(monitor, "window_property") as prop,
            patch.object(monitor, "clear_slides") as slides,
        ):
            service._run()
        prop.assert_not_called()
        slides.assert_not_called()
        player_monitor.release.assert_not_called()
        self.bump.cancel.assert_called_once()
        self.server.stop.assert_called_once()
        self.assertIsNone(service.player_monitor)

    def test_a_raise_on_abort_makes_no_gui_calls(self):
        service = self.service()
        player_monitor = service.player_monitor
        service.abortRequested = Mock(side_effect=[False, True])
        service.poller = Mock(side_effect=ValueError)
        service.waitForAbort = Mock()
        service._watch_outputs = Mock()
        with (
            patch.object(monitor, "skin_path", lambda: "skin"),
            patch.object(monitor, "skin_version", lambda skin: "1"),
            patch.object(monitor, "window_property") as prop,
            patch.object(monitor, "clear_slides"),
        ):
            service._run()
        prop.assert_not_called()
        player_monitor.release.assert_not_called()

    def test_a_skin_switch_still_releases(self):
        service = self.service()
        player_monitor = service.player_monitor
        with (
            patch.object(monitor, "window_property") as prop,
            patch.object(monitor, "clear_slides") as slides,
        ):
            service._deactivate()
        self.assertEqual(
            [c.args for c in prop.call_args_list],
            [
                (monitor.ACTIVE_PROPERTY,),
                (monitor.SPEED_DIAL_PROPERTY,),
                (monitor.UNSCALED_PROPERTY,),
                (monitor.ROWS_PROPERTY,),
            ],
        )
        player_monitor.release.assert_called_once()
        slides.assert_called_once()

    def test_a_start_clears_what_an_abort_left(self):
        home = sys.modules["xbmcgui"].Window()
        home.setProperty(monitor.ACTIVE_PROPERTY, "true")
        home.setProperty(monitor.SPEED_DIAL_PROPERTY, "true")
        with (
            patch.object(monitor, "clear_leftovers") as leftovers,
            patch.object(monitor, "clear_slides") as slides,
        ):
            monitor.Monitor()  # Kodi's abort is already requested: it stops at once
        self.assertEqual(home.getProperty(monitor.ACTIVE_PROPERTY), "")
        self.assertEqual(home.getProperty(monitor.SPEED_DIAL_PROPERTY), "")
        leftovers.assert_called_once()
        slides.assert_called_once()


@contextmanager
def languages_of(kodi22: bool):
    """
    xbmc.convertLanguage for four languages: codes and English names, and on
    Kodi 22 also BCP 47 tags, narrowed to their language ("en-AU" is English).
    """
    rows = [
        ("en", "eng", "english"),
        ("fr", "fre", "fra", "french"),
        ("ja", "jpn", "japanese"),
        ("de", "ger", "deu", "german"),
    ]

    def convert(language: str, format: int) -> str:
        text = language.lower().split("-")[0] if kodi22 else language.lower()
        return next((row[format] for row in rows if text in row), "")

    with (
        patch.object(actions.xbmc, "ISO_639_1", 0, create=True),
        patch.object(actions.xbmc, "ISO_639_2", 1, create=True),
        patch.object(actions.xbmc, "convertLanguage", convert, create=True),
    ):
        yield


def subtitle(index: int, language: str) -> dict:
    """A full JSON-RPC subtitle stream in ``language``."""
    return {
        "index": index,
        "language": language,
        "name": "",
        "isforced": False,
        "isimpaired": False,
    }


class StreamLanguages(unittest.TestCase):
    """Streams match the preferred language as codes: Omega's eng, Kodi 22's en-AU."""

    KODIS = ((False, ["fre", "eng"]), (True, ["fr", "en-AU"]))

    def test_a_preferred_language_finds_its_stream_on_both_kodis(self):
        for kodi22, languages in self.KODIS:
            streams = [subtitle(i, language) for i, language in enumerate(languages)]
            with self.subTest(kodi22=kodi22), languages_of(kodi22):
                for lang in ("eng", "en", "English"):
                    found = actions.preferred_subtitle(
                        streams, actions.iso639_2(lang), ""
                    )
                    self.assertEqual(found["index"], 1)
                status = actions.subtitle_status(streams, None, ["ger"])
                self.assertEqual(status, "missing")

    def test_subtitle_limiter_matches_on_both_kodis(self):
        on = {"VideoPlayer.HasSubtitles", "VideoPlayer.SubtitlesEnabled"}
        for kodi22, languages in self.KODIS:
            for showing in languages:
                player = Mock(
                    getSubtitles=lambda: showing,
                    getAvailableSubtitleStreams=lambda: languages,
                )
                with (
                    self.subTest(kodi22=kodi22, showing=showing),
                    languages_of(kodi22),
                    patch.object(actions.xbmc, "Player", lambda: player, create=True),
                    patch.object(actions, "condition", lambda c: c in on),
                    patch.object(actions.log, "execute") as execute,
                ):
                    actions.subtitle_limiter("en")
                if showing == languages[0]:  # French showing: English turned on
                    player.setSubtitleStream.assert_called_once_with(1)
                else:  # English showing: pressed again, hidden
                    execute.assert_called_once_with("Action(ShowSubtitles)")


class CommentarySubtitles(unittest.TestCase):
    """A commentary is never the preferred stream, but stays listed (N156)."""

    def streams(self, *names: str) -> list[dict]:
        """English full streams named ``names``, in order."""
        return [subtitle(i, "eng") | {"name": name} for i, name in enumerate(names)]

    def preferred(self, streams: list[dict], kind: str = "") -> int | None:
        """The index of the preferred English stream of ``kind``."""
        with languages_of(kodi22=False):
            found = actions.preferred_subtitle(streams, "eng", kind)
        return found and found["index"]

    def test_a_commentary_listed_first_is_passed_over(self):
        for name in ("Director's Commentary", "COMMENTARY", "Commentaries (cast)"):
            with self.subTest(name=name):
                self.assertEqual(self.preferred(self.streams(name, "English")), 1)

    def test_a_word_containing_commentary_is_not_one(self):
        self.assertEqual(self.preferred(self.streams("Commentarylessness")), 0)

    def test_a_commentary_is_passed_over_for_the_fallback_type(self):
        streams = self.streams("Commentary", "English SDH")
        self.assertEqual(self.preferred(streams), 1)
        self.assertEqual(self.preferred(streams, "impaired"), 1)

    def test_only_a_commentary_reads_missing(self):
        streams = self.streams("Commentary")
        self.assertIsNone(self.preferred(streams))
        with languages_of(kodi22=False):
            self.assertEqual(actions.subtitle_status(streams, None, ["eng"]), "missing")
            # showing, picked by hand: still its own type
            self.assertEqual(actions.subtitle_status(streams, streams[0]), "full")


class MultiLanguageSubtitles(unittest.TestCase):
    """Several preferred subtitle languages: stored joined, stepped in turn."""

    def test_a_joined_value_stands_only_with_a_separator(self):
        from resources.lib.builders.runtime import allowed_value

        config = {"items": ["none", "eng", "jpn"], "separator": "|"}
        self.assertTrue(allowed_value("eng|jpn", config))
        self.assertTrue(allowed_value("none", config))
        self.assertFalse(allowed_value("eng|kor", config))
        self.assertFalse(allowed_value("eng|jpn", {"items": ["eng", "jpn"]}))

    def test_subtitles_step_through_the_languages_then_off(self):
        streams = [subtitle(0, "fre"), subtitle(1, "jpn"), subtitle(2, "eng")]
        shown, item = [], {"inputstream": "", "path": "/films/Heat.mkv"}
        player = Mock(
            setSubtitleStream=lambda i: shown.append(i),
            showSubtitles=lambda on: shown.append(on or None),
            getPlayingItem=lambda: Mock(
                getProperty=item.get, getPath=lambda: item["path"]
            ),
        )

        def press(current, selected):
            with patch.object(
                actions, "player_streams", lambda type: (streams, current, selected)
            ):
                actions.player_stream("subtitle", lang="eng|jpn")

        with (
            patch.object(actions.xbmc, "Player", lambda: player, create=True),
            languages_of(kodi22=False),
            patch.object(actions, "window_property", lambda *a, **k: None),
        ):
            press(None, streams[0])  # off, French held: English selected
            press(streams[2], streams[2])  # English: Japanese
            press(streams[1], streams[1])  # Japanese: off
            # Off with English held: shown as it is, not selected again (M329)
            press(None, streams[2])
            # An inputstream add-on or PVR client may have stopped it: selected
            item["inputstream"] = "inputstream.adaptive"
            press(None, streams[2])
            item.update(inputstream="", path="pvr://channels/tv/All/1.pvr")
            press(None, streams[2])
        self.assertEqual(shown, [2, 1, None, True, 2, 2])


class TrailerUnderAModal(unittest.TestCase):
    """A play_trailer that lands under a modal is dropped and unstamps its item."""

    def request(self, modal: bool, window: str, stamp: str = "Heat") -> tuple:
        props, flights = {"trailer_played_item": stamp}, []
        with (
            patch.object(
                actions, "condition", lambda c: modal and c == actions._MODAL_OPEN
            ),
            patch.object(
                actions,
                "infolabel",
                lambda label: props.get(label[len("Window(home).Property(") : -1], ""),
            ),
            patch.object(
                actions, "window_property", lambda k, value="": props.update({k: value})
            ),
            patch.object(actions, "start_flight", flights.append),
        ):
            actions.play_trailer("t.mp4", item="Heat", window=window)
        return props.get("trailer_played_item"), props.get("trailer_state"), flights

    def test_modal_drops_the_request_and_clears_the_stamp(self):
        self.assertEqual(self.request(True, "videos"), ("", None, []))

    def test_another_items_stamp_stays(self):
        self.assertEqual(self.request(True, "videos", "Ronin"), ("Ronin", None, []))

    def test_an_item_left_as_the_script_started_drops_too(self):
        for stamp, after in (("Heat", ""), ("Ronin", "Ronin")):
            with patch.object(actions, "is_stale", return_value=True) as stale:
                self.assertEqual(self.request(False, "home", stamp), (after, None, []))
            stale.assert_called_once_with("Heat", "", "")

    def test_the_info_dialog_and_no_modal_play(self):
        for modal, window in ((True, "infoscreen"), (False, "videos")):
            self.assertEqual(
                self.request(modal, window), ("Heat", "pending", ["t.mp4"])
            )


class TrailerFromAnInfoLabel(unittest.TestCase):
    """trailer_info and item_info are read by the action, the label first, RunScript's
    parsing never sees them; the trailer read empty (a busy dialog topmost, or an item
    with no trailer), trailer and item stand together, and a dropped request unstamps.
    """

    PATH = '\\\\NAS\\Trailers\\Heat, "1995"\\'
    LABEL = 'Heat "1995" \\\\'
    INFO = "Container(9000).ListItem.Trailer"
    ITEM = "Container(9000).ListItem.Label"
    BOTH = {"trailer_info": INFO, "item_info": ITEM}
    # The skin's "trailer=$INFO[…]" and "item=$INFO[…]", a \ and a " short
    PARSED = {"trailer": '\\NAS\\Trailers\\Heat, 1995"\\', "item": 'Heat 1995" \\'}

    def request(self, action, read: tuple = (INFO, ITEM), **kwargs) -> tuple:
        labels = {self.INFO: self.PATH, self.ITEM: self.LABEL}
        props, flights = {label: labels[label] for label in read}, []
        with (
            patch.object(actions, "condition", lambda c: False),
            patch.object(
                actions,
                "infolabel",
                lambda label: props.get(
                    label.removeprefix("Window(home).Property(").removesuffix(")"), ""
                ),
            ),
            patch.object(
                actions, "window_property", lambda k, value="": props.update({k: value})
            ),
            patch.object(actions, "start_flight", flights.append),
        ):
            action(**kwargs)
        return (
            props["trailer_request"],
            props["trailer_item"],
            props["trailer_fullscreen"],
            flights,
        )

    def test_play_trailer_reads_the_info_labels(self):
        self.assertEqual(
            self.request(actions.play_trailer, window="videos", **self.BOTH),
            (self.PATH, self.LABEL, "", [self.PATH]),
        )

    def test_the_info_labels_win_over_the_parsed_values(self):
        self.assertEqual(
            self.request(
                actions.play_trailer, window="videos", **self.BOTH, **self.PARSED
            ),
            (self.PATH, self.LABEL, "", [self.PATH]),
        )

    def test_read_empty_the_parsed_values_stand(self):
        parsed = self.PARSED["trailer"]
        for read in ((), (self.ITEM,)):  # the label alone read: still the passed pair
            self.assertEqual(
                self.request(
                    actions.play_trailer,
                    read,
                    window="videos",
                    **self.BOTH,
                    **self.PARSED,
                ),
                (parsed, self.PARSED["item"], "", [parsed]),
            )

    def test_the_label_is_read_first(self):
        # focus moves on to Ronin after the first read: the old label is kept, so the
        # service finds the start stale, never Ronin's label on Heat's trailer
        reads, moved = [], {self.INFO: "ronin.mp4", self.ITEM: "Ronin"}
        original = {self.INFO: self.PATH, self.ITEM: self.LABEL}

        def infolabel(label):
            if label in original:
                reads.append(label)
                return (moved if len(reads) > 1 else original)[label]
            return props.get(label.removeprefix("Window(home).Property(")[:-1], "")

        props, flights = {}, []
        with (
            patch.object(actions, "condition", lambda c: False),
            patch.object(actions, "infolabel", infolabel),
            patch.object(
                actions, "window_property", lambda k, value="": props.update({k: value})
            ),
            patch.object(actions, "start_flight", flights.append),
        ):
            actions.play_trailer(window="videos", **self.BOTH, **self.PARSED)
        self.assertEqual(reads, [self.ITEM, self.INFO])
        self.assertEqual(
            (props["trailer_request"], props["trailer_item"]), ("ronin.mp4", self.LABEL)
        )

    def unread(self, modal: bool = False, **kwargs) -> tuple:
        """Request with trailer_info read empty, the item stamped exactly ($ESCINFO)."""
        props, flights = {"trailer_played_item": self.LABEL}, []
        with (
            patch.object(
                actions, "condition", lambda c: modal and c == actions._MODAL_OPEN
            ),
            patch.object(
                actions,
                "infolabel",
                lambda label: props.get(
                    label.removeprefix("Window(home).Property(").removesuffix(")"), ""
                ),
            ),
            patch.object(
                actions, "window_property", lambda k, value="": props.update({k: value})
            ),
            patch.object(actions, "start_flight", flights.append),
        ):
            actions.play_trailer(window="videos", **kwargs)
        return props["trailer_played_item"], props.get("trailer_item"), flights

    def test_unread_under_a_modal_unstamps_a_title_its_parse_changed(self):
        # the parsed item lost a \ and a ": compared, the exact stamp was kept
        self.assertEqual(self.unread(True, **self.BOTH, **self.PARSED), ("", None, []))

    def test_unread_with_no_trailer_passed_unstamps(self):
        # the skins pass none: focus had moved on, or a dialog opened, before the read
        self.assertEqual(self.unread(**self.BOTH), ("", None, []))
        # an empty trailer from a skin that reads its own isn't a missed read
        self.assertEqual(self.unread(trailer=""), (self.LABEL, None, []))

    def test_unread_with_no_item_drops_the_request(self):
        # a lone " in the label swallowed item= into trailer=: no item to find stale
        trailer = self.PARSED["trailer"]
        self.assertEqual(self.unread(**self.BOTH, trailer=trailer), ("", None, []))
        # without item_info no item may be by design: it plays, the stamp kept
        self.assertEqual(
            self.unread(trailer_info=self.INFO, trailer=trailer),
            (self.LABEL, "", [trailer]),
        )

    def test_trailer_fullscreen_passes_them_on(self):
        self.assertEqual(
            self.request(actions.trailer_fullscreen, window="infoscreen", **self.BOTH),
            (self.PATH, self.LABEL, "true", [self.PATH]),
        )

    def test_the_parser_keeps_the_tokens(self):
        argv = ["script", "action=play_trailer", f"trailer_info={self.INFO}"]
        argv.append(f"item_info={self.ITEM}")
        self.assertEqual(
            parse_params(argv, mode="script"),
            {"action": "play_trailer", **self.BOTH},
        )


class TrailerPathQuoted(unittest.TestCase):
    """A trailer path and a skin string reach their builtin whole (Paramify)."""

    PATH = '\\\\NAS\\Trailers\\Heat, "1995".mp4'
    QUOTED = '"\\\\\\\\NAS\\\\Trailers\\\\Heat, \\"1995\\".mp4"'

    def test_play_media_and_set_string_escape_the_path(self):
        with (
            patch.object(trailer, "infolabel", lambda label: ""),
            patch.object(trailer, "window_property"),
            patch.object(trailer.log, "execute") as execute,
        ):
            trailer.start_flight(self.PATH)
            utilities.skin_string("folder", self.PATH)
        self.assertEqual(
            execute.mock_calls,
            [
                call(f"PlayMedia({self.QUOTED},1,noresume)"),
                call(f"Skin.SetString(folder,{self.QUOTED})"),
            ],
        )


class ClashesFollowTheFeatures(unittest.TestCase):
    """A clashing add-on's feature turned on or off mid-session queues the check."""

    CHECK = call("RunScript(script.copacetic.helper,action=check_clashes)")

    def setUp(self):
        self.on = {"Skin.HasSetting(lyrics)"}
        self.service = object.__new__(monitor.Monitor)
        self.service.player_monitor, self.service.slideshow = Mock(), Mock()
        self.service.prune_due = float("inf")
        self.service.others_stale = False
        self.service.opens_links = False
        self.service.others_build = None
        self.service.asleep = self.service.display_off = False
        self.service.waitForAbort, self.service.gui_state = Mock(), None
        for target, name, value in (
            (monitor.clashes, "condition", lambda text: text in self.on),
            (monitor.clashes, "apply", Mock(return_value=["script.cu.lrclyrics"])),
            (monitor, "release_refresh", Mock()),
        ):
            self.enterContext(patch.object(target, name, value))
        self.execute = self.enterContext(patch.object(monitor.log, "execute"))
        self.service._check_clashes()  # on entering the skin

    def poll(self):
        """One pass of the poll loop, its clash check due."""
        self.service.clash_due = 0.0
        self.service.poller()

    def test_unchanged_features_queue_nothing_more(self):
        self.poll()
        self.poll()
        self.assertEqual(self.execute.mock_calls, [self.CHECK])

    def test_a_feature_turned_on_or_off_queues_it_once(self):
        self.on.add("Skin.HasSetting(playnext_enabled)")
        self.poll()
        self.poll()
        self.on.clear()
        self.poll()
        self.assertEqual(self.execute.mock_calls, [self.CHECK] * 3)

    def test_a_change_waits_for_the_minute(self):
        self.poll()
        self.on.add("Skin.HasSetting(playnext_enabled)")
        self.service.poller()
        self.assertEqual(self.execute.mock_calls, [self.CHECK])

    def test_a_profile_switch_rests_the_slideshow_then_wants_a_slide(self):
        slideshow = self.service.slideshow
        window = Mock(**{"getProperty.return_value": "true"})
        with patch.object(monitor, "home", return_value=window):
            self.poll()
        slideshow.tick.assert_not_called()
        self.assertEqual(slideshow.next_slide_at, 0.0)
        self.poll()
        slideshow.tick.assert_called_once()


class GuiScaleFollows(unittest.TestCase):
    """helper_gui_unscaled is worked out once per save or mode, again if half written."""

    def test_once_per_change(self):
        service = object.__new__(monitor.Monitor)
        service.gui_state = None
        home = sys.modules["xbmcgui"].Window()
        seen = []
        scale = Mock()
        scale.state.side_effect = [("a", 0, 0)] * 2 + [("a", 1, 9)] * 3 + [("b", 1, 9)]
        scale.unscaled.side_effect = [True, monitor.ParseError, False, True]
        with patch.object(monitor, "gui_scale", scale):
            for _ in range(6):
                service._watch_gui_scale()
                seen.append(home.getProperty(monitor.UNSCALED_PROPERTY))
        self.assertEqual(seen, ["true", "true", "true", "", "", "true"])
        self.assertEqual(scale.unscaled.call_count, 4)
        self.assertEqual(scale.unscaled.call_args, call("b"))


class DailyPrune(unittest.TestCase):
    """
    The poll's daily prune: the API cache's expired rows, then Commons' pictures; a
    locked or damaged API cache retries in an hour, pruning nothing meanwhile. No step
    of the poll that raises holds up the ones after it.
    """

    def setUp(self):
        self.service = object.__new__(monitor.Monitor)
        self.service.asleep = self.service.display_off = False
        self.service.player_monitor, self.service.slideshow = Mock(), Mock()
        self.service.prune_due, self.service.failures = 0.0, set()
        self.service.others_stale = False
        self.service.opens_links = False
        self.service.others_build = None
        self.service.clash_features = monitor.clashes.features()
        self.service.clash_due = float("inf")
        self.service.gui_state = None
        self.service.waitForAbort = Mock()
        self.parts = Mock()
        for target, name, value in (
            (monitor, "release_refresh", Mock()),
            (monitor, "ApiCacheHandler", self.parts.api),
            (monitor, "commons", self.parts.commons),
        ):
            self.enterContext(patch.object(target, name, value))

    def test_once_a_day(self):
        with patch.object(monitor.time, "time", return_value=1000.0):
            self.service.poller()
            self.service.poller()
        self.assertEqual(
            self.parts.mock_calls,
            [
                call.api(),
                call.api().prune(),
                call.commons.prune(),
            ],
        )
        self.assertEqual(self.service.prune_due, 87400.0)

    def test_a_locked_or_damaged_database_retries_in_an_hour(self):
        for error in (sqlite3.OperationalError, sqlite3.DatabaseError):
            with self.subTest(error):
                self.service.prune_due = 0.0
                self.parts.api.return_value.prune.side_effect = error
                with patch.object(monitor.time, "time", return_value=1000.0):
                    self.service.poller()
                self.parts.commons.prune.assert_not_called()
                self.assertEqual(self.service.prune_due, 4600.0)
        self.assertEqual(self.service.player_monitor.watch_lyrics.call_count, 2)

    def test_a_step_that_raises_holds_up_none_after_it(self):
        player = self.service.player_monitor
        player.watch_trailer_session.side_effect = ValueError
        self.service.slideshow.tick.side_effect = OSError
        errors = COUNTS["ERROR"]
        self.service.poller()
        self.service.poller()
        self.assertEqual(player.watch_segments.call_count, 2)
        self.assertEqual(player.watch_queue.call_count, 2)
        self.assertEqual(monitor.release_refresh.call_count, 2)
        self.assertEqual(player.watch_lyrics.call_count, 2)
        self.assertEqual(COUNTS["ERROR"], errors + 2)  # once each


class SlideshowRestsAsleep(unittest.TestCase):
    """
    Only the slideshow rests, from System.OnSleep to System.OnWake and while the
    display is off (helper_asleep set meanwhile); the rest of the poll runs on.
    """

    def setUp(self):
        self.service = object.__new__(monitor.Monitor)
        self.service.asleep = self.service.display_off = False
        self.polls(self.service)
        for target, name in ((monitor, "release_refresh"), (monitor.log, "info")):
            setattr(self, name, self.enterContext(patch.object(target, name)))
        window_property(monitor.ASLEEP_PROPERTY)
        window_property(monitor.SLEEP_PROPERTY)
        self.addCleanup(window_property, monitor.SLEEP_PROPERTY)

    def polls(self, service: monitor.Monitor) -> None:
        """A service's poll with its work stubbed, so ticks can run it."""
        self.service = service
        service.player_monitor, service.slideshow = Mock(), Mock()
        service.prune_due = float("inf")
        service.others_stale = False
        service.opens_links = False
        service.others_build = None
        service.clash_features = monitor.clashes.features()
        service.clash_due = float("inf")
        service.gui_state = None
        service.waitForAbort = Mock()

    def ticks(self) -> int:
        """Slideshow ticks of one poll, which still runs the rest."""
        self.service.slideshow.tick.reset_mock()
        self.service.player_monitor.watch_trailer_session.reset_mock()
        self.service.poller()
        self.service.player_monitor.watch_trailer_session.assert_called_once_with()
        self.release_refresh.assert_called()
        return self.service.slideshow.tick.call_count

    @staticmethod
    def asleep_property() -> str:
        return sys.modules["xbmcgui"].Window().getProperty(monitor.ASLEEP_PROPERTY)

    def test_awake_it_ticks(self):
        self.assertEqual(self.ticks(), 1)

    def test_sleep_rests_it_until_wake(self):
        self.service.onNotification("xbmc", "System.OnSleep", "null")
        self.assertEqual((self.ticks(), self.asleep_property()), (0, "true"))
        self.service.onNotification("xbmc", "System.OnWake", "null")
        self.assertEqual((self.ticks(), self.asleep_property()), (1, ""))
        self.assertEqual(
            [c.args[0] for c in self.info.call_args_list],
            [
                "Monitor → System.OnSleep: slideshow rests",
                "Monitor → System.OnWake: slideshow resumes",
            ],
        )

    def test_the_display_off_rests_it(self):
        # helper_asleep too, so a skin's autoscroll rests on a dark screen (M663)
        self.service.onDPMSActivated()
        self.assertEqual((self.ticks(), self.asleep_property()), (0, "true"))
        self.service.onDPMSDeactivated()
        self.assertEqual((self.ticks(), self.asleep_property()), (1, ""))

    def test_a_wake_with_the_display_off_rests_it_until_it_is_on(self):
        self.service.onNotification("xbmc", "System.OnSleep", "null")
        self.service.onDPMSActivated()
        self.service.onNotification("xbmc", "System.OnWake", "null")
        self.assertEqual((self.ticks(), self.asleep_property()), (0, "true"))
        self.service.onDPMSDeactivated()
        self.assertEqual((self.ticks(), self.asleep_property()), (1, ""))

    def test_the_display_on_while_asleep_rests_it_until_wake(self):
        self.service.onDPMSActivated()
        self.service.onNotification("xbmc", "System.OnSleep", "null")
        self.service.onDPMSDeactivated()
        self.assertEqual((self.ticks(), self.asleep_property()), (0, "true"))
        self.service.onNotification("xbmc", "System.OnWake", "null")
        self.assertEqual((self.ticks(), self.asleep_property()), (1, ""))

    def test_the_skins_ring_ticks_it_at_once_unless_it_rests(self):
        ring = f"Other.{monitor.SLIDESHOW_PARAMS}"
        service, tick = self.service, self.service.slideshow.tick
        service.idle = False
        service.onNotification("someone.else", ring, "null")
        tick.assert_not_called()
        service.onNotification(monitor.log.ADDON_ID, ring, "null")
        tick.assert_called_once_with()
        for rest in ("idle", "asleep", "display_off"):
            with self.subTest(rest):
                setattr(service, rest, True)
                service.onNotification(monitor.log.ADDON_ID, ring, "null")
                setattr(service, rest, False)
        service.player_monitor = service.slideshow = None  # the skin left
        service.onNotification(monitor.log.ADDON_ID, ring, "null")
        tick.assert_called_once_with()

    def test_a_wake_alone_changes_nothing(self):
        self.service.onNotification("xbmc", "System.OnWake", "null")
        self.assertEqual((self.ticks(), self.asleep_property()), (1, ""))

    def started(self, display_off: bool = False) -> monitor.Monitor:
        """A service as a restart leaves it, its loop and walks stubbed."""
        dpms = {"System.DPMSActive": display_off}
        with (
            patch.object(monitor.Monitor, "_run"),
            patch.object(art_details, "walk"),
            patch.object(monitor, "condition", dpms.__getitem__),
        ):
            return monitor.Monitor()

    def test_a_restart_while_asleep_rests_it_until_wake(self):
        # an add-on update's restart: Kodi sends no second System.OnSleep
        self.service.onNotification("xbmc", "System.OnSleep", "null")
        started = self.started()
        self.assertEqual((started.asleep, self.asleep_property()), (True, "true"))
        self.polls(started)
        self.assertEqual(self.ticks(), 0)
        self.service.onNotification("xbmc", "System.OnWake", "null")
        self.assertEqual((self.ticks(), self.asleep_property()), (1, ""))

    def test_a_restart_asleep_and_dark_rests_it_until_wake(self):
        # input wakes the display before System.OnWake comes (M663 review)
        self.service.onNotification("xbmc", "System.OnSleep", "null")
        self.service.onDPMSActivated()
        started = self.started(display_off=True)
        self.assertEqual((started.asleep, started.display_off), (True, True))
        self.polls(started)
        self.service.onDPMSDeactivated()
        self.assertEqual((self.ticks(), self.asleep_property()), (0, "true"))
        self.service.onNotification("xbmc", "System.OnWake", "null")
        self.assertEqual((self.ticks(), self.asleep_property()), (1, ""))

    def test_a_display_on_between_two_services_holds_nothing(self):
        # the flag left for the display is no sleep: no wake is waited for
        self.service.onDPMSActivated()
        started = self.started(display_off=False)
        self.assertEqual(
            (started.asleep, started.display_off, self.asleep_property()),
            (False, False, ""),
        )
        self.polls(started)
        self.assertEqual(self.ticks(), 1)

    def test_a_start_awake_counts_it_awake(self):
        self.assertEqual((self.started().asleep, self.asleep_property()), (False, ""))

    def test_a_restart_with_the_display_off_rests_it_until_it_is_on(self):
        # the flag it finds was set for the display, not a sleep: the display's
        # return clears it (M663); one an older version left unset is set
        for found in ("true", ""):
            window_property(monitor.ASLEEP_PROPERTY, value=found)
            started = self.started(display_off=True)
            self.assertEqual(
                (started.asleep, started.display_off, self.asleep_property()),
                (False, True, "true"),
            )
            self.polls(started)
            self.assertEqual(self.ticks(), 0)
            self.service.onDPMSDeactivated()
            self.assertEqual((self.ticks(), self.asleep_property()), (1, ""))


class BuildOthers(unittest.TestCase):
    """The other profiles' outputs are built once Kodi is quiet, one thread at a time."""

    def setUp(self):
        self.service = Mock(others_stale=True, others_build=None, others_poll=0.0)

    def ask(self, quiet: bool) -> Mock:
        """The poll's call, with Kodi quiet or in use; returns the thread class."""
        with (
            patch.object(monitor, "condition", return_value=quiet),
            patch.object(monitor, "Thread") as thread,
        ):
            monitor.Monitor._build_others(self.service, now=self.service.others_poll)
        return thread

    def test_waits_for_quiet(self):
        self.ask(False).assert_not_called()
        self.assertTrue(self.service.others_stale)
        self.ask(True).return_value.start.assert_called_once()
        self.assertFalse(self.service.others_stale)

    def test_waits_for_the_last_build_to_end(self):
        self.service.others_build = Mock()
        self.service.others_build.is_alive.return_value = True
        self.ask(True).assert_not_called()
        self.assertTrue(self.service.others_stale)

    def test_a_video_ends_it_to_try_again(self):
        self.service.others_stale = False
        self.service.others_build = Mock()
        self.ask(True)  # Player.HasVideo
        self.assertTrue(self.service.others_stale)

    def test_a_stop_a_check_or_leaving_the_skin_ends_it(self):
        self.service.abortRequested.return_value = False
        (stopped,) = self.ask(True).call_args.kwargs["args"]
        self.assertFalse(stopped())
        self.service.others_stale = True
        self.assertTrue(stopped())
        self.service.others_stale, self.service.player_monitor = False, None
        self.assertTrue(stopped())
        self.service.player_monitor = Mock()
        self.service.abortRequested.return_value = True
        self.assertTrue(stopped())


class LookLinks(unittest.TestCase):
    """The story links are looked over once Kodi is quiet, for a skin that opens them."""

    def setUp(self):
        self.service = Mock(
            links_due=0.0, opens_links=None, asleep=False, display_off=False
        )

    def look(self, now, quiet=True, names=True, due=False):
        """One pass at a time of day; returns the look and the skin's read."""
        with (
            patch.object(monitor, "condition", return_value=quiet),
            patch.object(monitor, "skin_names", return_value=names) as read,
            patch(
                "resources.lib.shared.story_links.look_ahead", return_value=due
            ) as ahead,
        ):
            monitor.Monitor._look_links(self.service, now)
        return ahead.call_count, read.call_count

    def test_waits_for_quiet_then_a_minute_apart(self):
        self.assertEqual(self.look(100, quiet=False), (0, 0))
        self.assertEqual(self.look(159), (0, 0))
        self.assertEqual(self.look(160), (1, 1))
        self.assertEqual(self.look(220), (1, 0))

    def test_a_look_waits_an_hour_for_the_next(self):
        self.assertEqual(self.look(100, due=True), (1, 1))
        self.assertEqual(self.look(3699), (0, 0))
        self.assertEqual(self.look(3700), (1, 0))

    def test_not_asleep_nor_with_the_display_off(self):
        for name in ("asleep", "display_off"):
            setattr(self.service, name, True)
            self.assertEqual(self.look(100), (0, 0))
            setattr(self.service, name, False)
            self.service.links_due = 0.0

    def test_not_for_a_skin_that_opens_none(self):
        self.assertEqual(self.look(100, names=False), (0, 1))
        self.assertEqual(self.look(200, names=False), (0, 0))


if __name__ == "__main__":
    unittest.main()
