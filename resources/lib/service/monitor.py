# author: realcopacetic

"""
The helper's service: watches Kodi's notifications and settings, builds and
reloads an opted-in skin, and runs the player monitor and the serve worker.
Started by service.py.
"""

import json
import sqlite3
import sys
import time
from threading import Thread, Timer
from typing import Any, Callable
from xml.etree.ElementTree import ParseError

import xbmc
import xbmcvfs

from resources.lib.apis import commons
from resources.lib.apis.tmdb.context import forget_tmdb_id
from resources.lib.art.slideshow import Slideshow, clear_slides
from resources.lib.art.splash import bake_profiles
from resources.lib.builders.build_elements import (
    BuildElements,
    adopt_factory_pieces,
    output_digests,
    output_stats,
)
from resources.lib.builders.builder_config import BUILDER_CONFIG
from resources.lib.builders.templates import cache_is_current, cache_stamp
from resources.lib.plugin.ask import ROWS_PROPERTY, STARTED_PROPERTY
from resources.lib.service import clashes, gui_scale
from resources.lib.service.kept import KEPT
from resources.lib.service.player import PlayerMonitor, clear_leftovers
from resources.lib.service.rows import RowServer
from resources.lib.service.serve import Server
from resources.lib.shared import guimeter
from resources.lib.shared import logger as log
from resources.lib.shared.chips import GENRE_IDS, GENRE_LIBRARIES
from resources.lib.shared.music_queue import follow_shown
from resources.lib.shared.notices import (
    ART_WALK,
    ARTIST_STEP,
    CACHE_CLEARED,
    CACHE_VERSION,
    REWATCH_STOPPED,
    SCAN_VERSIONS,
)
from resources.lib.shared.profiles import (
    SWITCHING,
    prepare_profiles,
    publish_profiles,
    save_outputs,
)
from resources.lib.shared.settle import BUILDING
from resources.lib.shared.speed_dial import release_refresh, skin_uses_speed_dial
from resources.lib.shared.sqlite import ApiCacheHandler
from resources.lib.shared.text import load_font
from resources.lib.shared.utilities import (
    ADDON,
    FULL_SCREEN,
    cache_version,
    condition,
    home,
    infolabel,
    json_call,
    library_details,
    move_lookups,
    notify_build_failed,
    reload_skin,
    settle_switch,
    skin_names,
    skin_path,
    skin_uses_builder,
    skin_version,
    validate_path,
    window_property,
)

# Set while an opted-in skin is active; addon.xml's context items test it.
ACTIVE_PROPERTY = "helper_active"
# Set with it while the skin names speed dial; addon.xml's Pin/Unpin test it instead.
SPEED_DIAL_PROPERTY = "helper_speed_dial"
# Set with it while the GUI fills the screen exactly (service/gui_scale.py).
UNSCALED_PROPERTY = "helper_gui_unscaled"
# A token _settle posts through Kodi's builtin queue to see when the queue has run.
SETTLE_PROPERTY = "helper_settle"
# Seconds _settle waits at most for Kodi's queue to run with no yes/no dialog seen.
SETTLE_SECS = 60
# Seconds it waits at most for a settings editor's session to end: a killed
# interpreter can leave its name set.
EDITOR_WAIT_SECS = 600
# Time for the skin to draw helper_reloading's dots before ReloadSkin freezes the frame.
RELOAD_COVER_SECS = 0.2
# The id the helper's page asks a skin to give a plugin progress bar's container.
PLUGIN_BAR = 9010
# A video update's rebuilt listing rings in the same second, so re-serve this late.
VIDEO_UPDATE_SECS = 1.0
# Between tries of an activation that keeps failing; the first retry comes at once.
ACTIVATE_RETRY_SECS = 30
# When the other profiles' outputs may be built, and how often that is asked.
QUIET = "System.IdleTime(30) + !Player.HasVideo"
QUIET_POLL_SECS = 10
# Between tests of whether the story links are due a look, and from one look to the
# next (a page asks sooner after a refusal, a library change brings it forward).
LINKS_SECS, LINKS_AGAIN_SECS = 60, 3600
# Kodi refreshes list providers on play, resume
# and stop, not on queue edits or shuffles.
PLAYLIST_EDITS = {"Playlist.OnAdd", "Playlist.OnRemove", "Playlist.OnClear"}
# A scan's or clean's end can add or delete
# genres, and a new one may reuse a deleted id.
LIBRARY_ENDS = {
    "VideoLibrary.OnScanFinished",
    "VideoLibrary.OnCleanFinished",
    "AudioLibrary.OnScanFinished",
    "AudioLibrary.OnCleanFinished",
}
# Kodi's sleep starts no screensaver (it stops the screensaver's timer), so the
# slideshow rests on these, as the library may be out of reach.
SLEEP_WAKE = {"System.OnSleep", "System.OnWake"}
# Set on Home while the device sleeps or the display is off, for a skin to hold its
# own timed work.
ASLEEP_PROPERTY = "helper_asleep"
# Set on Home from System.OnSleep to System.OnWake alone, so a restarted service
# tells a sleep from the display being off.
SLEEP_PROPERTY = "copacetic.asleep"
# The skin's ring once it has set slideshow_artwork_params.
SLIDESHOW_PARAMS = "slideshow_params"


def _play_count(songid: int) -> int | None:
    """
    A library song's play count, as Kodi has it now.

    :param songid: Library song id.
    :return: Its play count; None if unread.
    """
    song = library_details("song", songid, ["playcount"], "song_closed")
    return (song or {}).get("playcount")


class Monitor(xbmc.Monitor):
    """
    Background service monitor. All work is gated on the active skin opting in
    (shipping the builder folders): entering such a skin activates the build
    check, player monitor and slideshow; leaving it releases them.
    """

    def __init__(self, kept: dict | None = None) -> None:
        """Initialise the service state, then run the loop until Kodi exits."""
        self.kept = kept
        self.starting = True
        self.idle = False
        # An add-on update restarts the service, and Kodi doesn't announce the display
        # off again to it.
        self.display_off = condition("System.DPMSActive")
        # Nor a second System.OnSleep: the sleep's own flag Home kept says it sleeps.
        self.asleep = bool(home().getProperty(SLEEP_PROPERTY))
        self._publish_asleep()
        self.skin = None, None
        # An activation has begun and not ended: one that raised is tried again.
        self.activating = False
        self.activate_due = 0.0
        # The loop's errors logged so far (log.exception_once).
        self.failures = set()
        self.reload_due = False
        # The start-up check raised helper_reloading's rebuild dots, not yet handed on.
        self.rebuilding = False
        # The outputs' stats after the last check, and at the last poll.
        self.outputs = self.outputs_polled = ()
        self.prune_due = 0.0
        # A check has run since the other profiles' outputs were last looked at.
        self.others_stale = False
        self.others_poll = 0.0
        self.others_build = None
        # The next look at whether the story links need one, and whether the skin's
        # chips open them (story_paths); None for not yet read.
        self.links_due = 0.0
        self.opens_links = None
        self.player_monitor = None
        self.slideshow = None
        self.server = None
        self.rows = None
        self.song_bump = None
        self.video_bump = None
        self.closed = {}
        self.clash_features = ()
        self.clash_due = 0.0
        # What UNSCALED_PROPERTY was last worked out from; None for not yet.
        self.gui_state = None
        # A profile load restarts services and reloads
        # the skin: a number left set fetches twice.
        for name in SCAN_VERSIONS.values():
            window_property(name)
        # Left by a service stopped on Kodi's abort, which makes no GUI calls.
        window_property(ACTIVE_PROPERTY)
        window_property(SPEED_DIAL_PROPERTY)
        window_property(UNSCALED_PROPERTY)
        window_property(BUILDING)
        window_property(ROWS_PROPERTY)
        # Left by a switch that loaded this profile, or one that never did.
        window_property(SWITCHING)
        # A hop rung as the last service stopped: left set, it swallows every Back.
        window_property("info_hop")
        clear_leftovers()
        if not kept:
            clear_slides()
        move_lookups()
        # Home's properties go with Kodi's exit, the kept count of Clears doesn't.
        window_property(CACHE_VERSION, str(cache_version() or ""))
        log.info(f"{self.__class__.__name__} → Started, Python {sys.version}")
        # Walks of marked folders that Kodi's exit or an unanswered picture cut short.
        from resources.lib.shared.art_details import walk

        walk()
        self._run()

    def _run(self) -> None:
        """
        Service loop, a raising pass logged: follow the skin's folder, and a new version
        unless empty (Kodi unregisters a skin it is installing); while it opts in, poll
        at most 1 s apart (screensaver: endless queue and lyrics only), else every 2 s.
        """
        while not self.abortRequested():
            try:
                skin = skin_path()
                version = skin_version(skin)
                if (
                    self.activating
                    and time.monotonic() >= self.activate_due
                    or skin != self.skin[0]
                    or version
                    and version != self.skin[1]
                ):
                    self._follow(skin, version)
                elif self.player_monitor and version:
                    self._guard(self._watch_outputs)
                self._started()
                if self.player_monitor and not self.idle:
                    self.poller()
                elif self.player_monitor and self.player_monitor.isPlayingAudio():
                    self._guard(self.player_monitor.watch_queue)
                    # A dim screensaver leaves the visualisation's lyrics in view.
                    self.waitForAbort(self.player_monitor.watch_lyrics())
                else:
                    self.waitForAbort(2)
            except Exception:
                # Kodi never restarts a service that ends, so one bad pass isn't fatal.
                self._started()
                log.exception_once(
                    f"{self.__class__.__name__} → Pass failed", self.failures
                )
                self.waitForAbort(1)
        # A log off from a key press holds the GUI lock until this stop times
        # out (M836): the next start clears Home's properties instead.
        if self.player_monitor:
            self._deactivate(gui=False)
        log.info(f"{self.__class__.__name__} → Stopped")

    def _started(self) -> None:
        """After the first pass, rows needn't wait, whether or not the skin opts in."""
        if self.starting:
            self.starting = False
            # No GUI calls on Kodi's abort: it may hold the GUI lock.
            if not self.abortRequested():
                window_property(STARTED_PROPERTY, value="true")

    def _guard(self, step: Callable, *args: Any) -> None:
        """
        Run one step of a pass; its error is logged once, so it never holds up the
        steps after it.

        :param step: The step to call.
        :param args: Its arguments.
        """
        try:
            step(*args)
        except Exception:
            log.exception_once(
                f"{self.__class__.__name__} → Step failed", self.failures
            )

    def _follow(self, skin: str, version: str) -> None:
        """
        Take a new (folder, version) key. A switch drops any due reload and releases the
        active state; an update keeps it, so a trailer plays on. Activates only with a
        readable version; a skin that doesn't opt in gets back add-ons switched off.

        :param skin: Loaded skin's folder.
        :param version: Its registered version, "" when unreadable.
        """
        retry = self.activating and self.skin == (skin, version)
        self.activating = False
        # Cached by special://skin, which follows the skin.
        load_font.cache_clear()
        if skin != self.skin[0]:
            # Kodi 22 crashes on a label read as a switch's Yes reloads Home. Not at
            # Kodi's start, when the service finds its first skin.
            if self.skin[0] is not None:
                settle_switch()
                if skin_path() != skin:
                    # Answered No: Kodi has gone back, and this skin is not followed.
                    return
            self.reload_due = False
            if self.player_monitor:
                self._deactivate()
        self.skin = skin, version
        if self.player_monitor:
            log.info(f"{self.__class__.__name__} → Skin updated to version {version}")
            self._builder_elements()
            window_property(
                SPEED_DIAL_PROPERTY, value=skin_uses_speed_dial() and "true"
            )
        elif version and skin_uses_builder():
            self.activating = True
            try:
                self._activate(retry)
            except Exception:
                # Half active, it would take the skin's rings and never poll.
                if self.server:
                    self.server.stop()
                if self.rows:
                    self.rows.stop()
                self.player_monitor = self.server = self.rows = None
                if not self.abortRequested():
                    window_property(ACTIVE_PROPERTY)
                    window_property(SPEED_DIAL_PROPERTY)
                    window_property(ROWS_PROPERTY)
                self.activate_due = (
                    time.monotonic() + ACTIVATE_RETRY_SECS if retry else 0.0
                )
                raise
            self.activating = False
        elif version:
            clashes.restore()

    def _activate(self, retry: bool) -> None:
        """
        Entering an opted-in skin: check the builder outputs (a slide before any build;
        reload if any changed), start the player monitor and server, publish the other
        profiles, bake login blurs, show context items, then check clashing add-ons.

        :param retry: The last pass's attempt raised after its check: don't repeat that.
        """
        if not (retry and self.slideshow):
            path, version = self.skin
            log.info(f"{self.__class__.__name__} → Active in {path}, version {version}")
            kept, self.kept = self.kept, None
            self.slideshow = Slideshow(kept)
            try:
                self.rows = self.rows or RowServer()
            except OSError:
                # Tried again after the check.
                log.exception(f"{self.__class__.__name__} → Rows not open yet")
            self._builder_elements(start=True)
        self.opens_links = None
        self.player_monitor = PlayerMonitor(song_closed=self._song_closed)
        self.server = Server()
        if not self.rows:
            self.rows = RowServer()
        publish_profiles()
        Thread(target=bake_profiles, daemon=True).start()
        window_property(SPEED_DIAL_PROPERTY, value=skin_uses_speed_dial() and "true")
        window_property(ACTIVE_PROPERTY, value="true")
        # A check killed mid-run would block the rest.
        window_property(clashes.ASKING)
        try:
            self._check_clashes()
        except Exception:
            # Not worth the activation; the poller checks again.
            log.exception(f"{self.__class__.__name__} → Clashes check failed")

    def _watch_gui_scale(self) -> None:
        """
        Publish whether the GUI fills the screen exactly, each time Kodi saves its
        settings or changes mode. A file caught half written is read again next pass.
        """
        if (state := gui_scale.state()) == self.gui_state:
            return
        try:
            unscaled = gui_scale.unscaled(state[0])
        except ParseError:
            return
        self.gui_state = state
        window_property(UNSCALED_PROPERTY, value=unscaled and "true")

    def _check_clashes(self, answers: dict | None = None) -> None:
        """
        Apply the answers about add-ons that clash, here alone so no two writes
        overlap, then note what it leaves; queue the question about any not asked yet.

        :param answers: Answers just clicked, handed over by check_clashes.
        """
        unasked = clashes.apply(answers)
        # After applying, so its own switches don't count as news.
        self.clash_features = clashes.features()
        if unasked and not answers:
            log.execute("RunScript(script.copacetic.helper,action=check_clashes)")

    def _deactivate(self, gui: bool = True) -> None:
        """
        Leaving the skin: hide the context items, release the monitors.

        :param gui: False on Kodi's abort: no GUI calls, the next start clears.
        """
        for bump in (self.song_bump, self.video_bump):
            if bump:
                bump.cancel()
        if gui:
            window_property(ACTIVE_PROPERTY)
            window_property(SPEED_DIAL_PROPERTY)
            window_property(UNSCALED_PROPERTY)
            window_property(ROWS_PROPERTY)
            self.player_monitor.release()
            clear_slides()
        self.server.stop()
        self.rows.stop()
        self.player_monitor = self.slideshow = self.server = self.rows = None
        self.gui_state = None
        log.info(f"{self.__class__.__name__} → Inactive, skin left")

    def _builder_elements(self, start: bool = False) -> None:
        """
        Check the outputs; a failed build is logged, shown and skips the reload. Drops
        the check's rebuild dots if no reload took them on.

        :param start: Entering the skin: a planned build raises dots, then a slide shows.
        """
        self.others_stale = True
        try:
            self._check_outputs(start)
        except Exception:
            log.exception(f"{self.__class__.__name__} → Build failed, no reload")
            notify_build_failed()
        finally:
            self.outputs = self.outputs_polled = output_stats()
            if self.rebuilding:
                self.rebuilding = False
                window_property("helper_reloading")

    def _build_others(self, now: float) -> None:
        """
        Once Kodi is quiet, start building the other profiles' outputs that the last
        update left stale. A check, leaving the skin or a stop ends the build, and a
        video, after which it is tried again.

        :param now: Wall-clock seconds.
        """
        if self.others_build and self.others_build.is_alive():
            if not self.others_stale and condition("Player.HasVideo"):
                self.others_stale = True
            return
        if not self.others_stale or now < self.others_poll:
            return
        self.others_poll = now + QUIET_POLL_SECS
        if not condition(QUIET):
            return
        self.others_stale = False
        self.others_build = Thread(
            target=prepare_profiles,
            args=(
                lambda: self.abortRequested()
                or self.others_stale
                or not self.player_monitor,
            ),
            daemon=True,
        )
        self.others_build.start()

    def _look_links(self, now: float) -> None:
        """
        Once Kodi is quiet but awake, bring the story links up to date with the
        library, for a skin whose chips open them, so the first page needn't wait.

        :param now: Wall-clock seconds.
        """
        if self.opens_links is False or now < self.links_due:
            return
        self.links_due = now + LINKS_SECS
        # Asleep, the library may be out of reach.
        if self.asleep or self.display_off or not condition(QUIET):
            return
        if self.opens_links is None:
            self.opens_links = skin_names("story_paths=true")
        if self.opens_links:
            from resources.lib.shared.story_links import look_ahead

            if look_ahead():
                self.links_due = now + LINKS_AGAIN_SECS

    def _watch_outputs(self) -> None:
        """
        Outputs replaced or removed from outside, as a zip of the same version does,
        aren't an update: once two polls agree, check them unless their build is on
        record.
        """
        # A script's rebuild holds this until its cache records what it wrote; a switch,
        # until the profile it put back the outputs for has loaded.
        if infolabel("Window(home).Property(helper_reloading)") or home().getProperty(
            SWITCHING
        ):
            return
        polled = output_stats()
        if polled == self.outputs:
            return
        # At the login screen, which a screensaver can hide, ready_profile may have put
        # back another profile's outputs; the start after a pick checks them.
        if self.idle or condition("Window.IsActive(loginscreen)"):
            return
        settled, self.outputs_polled = polled == self.outputs_polled, polled
        if not settled:
            return
        self.outputs = polled
        # An editor's build records what it wrote, so its outputs need no check; a
        # missing one counts as no record (a zip made by git archive has none).
        if None not in polled and cache_is_current(cache_stamp(), output_digests()):
            return
        log.info(f"{self.__class__.__name__} → Outputs replaced, checking them")
        self._builder_elements()

    def _check_outputs(self, start: bool) -> None:
        """
        Plan the build, run it, then reload if an output changed (dev: always). At a
        start, a planned build raises the rebuild dots, then the first slide shows
        (also if planning raised), before the build.

        :param start: Entering the skin.
        """
        # Held from the plan through the reload, as helper_reloading misses a skin
        # update's build. Not cleared on Kodi's abort (no GUI calls); start clears it.
        window_property(BUILDING, value="true")
        try:
            try:
                build, dev = self._planned_build()
                self.slideshow.settled = not build
                if build:
                    xbmcvfs.delete(KEPT)
                    self.slideshow.kept_for = None
                # Before the slide ends the start-up splash, so reload_splash holds it
                # (60 s cap); not over a film or another's dots.
                if (
                    start
                    and build
                    and not condition(FULL_SCREEN)
                    and not infolabel("Window(home).Property(helper_reloading)")
                ):
                    window_property("helper_reloading", value="rebuild")
                    self.rebuilding = True
            finally:
                if start:
                    self._first_slide()
            written = build and build.run()
            self.slideshow.settled = not dev
            if not build:
                # A profile from before copies were kept, or one whose copy is old.
                save_outputs()
            if written or dev or self.reload_due:
                # The skin loaded before this build; reload so it reads the new outputs.
                self._reload()
        finally:
            if not self.abortRequested():
                window_property(BUILDING)

    def _planned_build(self) -> tuple[BuildElements | None, bool]:
        """
        The check's build. Dev: rebuild. Else the missing outputs,
        or all when ids are fresh or the resolver cache is missing or stale (other skin
        or version, an edited template, a profile's write, a choice saved since).

        :return: The build, None when nothing is due; whether dev mode is on.
        """
        if ADDON.getSettingBool("dev_mode"):
            return BuildElements(), True

        build = BuildElements()
        seeded = build.runtime_manager.initialize_runtime_state()
        builders = [
            builder
            for builder, config in BUILDER_CONFIG.items()
            if (write_path := config.get("write_path"))
            and not validate_path(skin_path(write_path))
        ]
        state = build.runtime_manager.state_digest
        if seeded or not cache_is_current(build.stamp, output_digests(), state):
            # Fresh ids, a missing or stale resolver cache, or choices
            # saved but not built: full rebuild, one state for all.
            adopt_factory_pieces()
            return build, False
        if builders:
            build.selected = builders
            return build, False
        return None, False

    def _first_slide(self) -> None:
        """
        Show a slide, unless asleep or the display is off, so Home has its backdrop
        through a start-up build; one that raises is logged.
        """
        if self.asleep or self.display_off:
            return
        if self.slideshow.shown:
            return
        try:
            self.slideshow.tick()
        except Exception:
            log.exception(f"{self.__class__.__name__} → First slide failed")

    def _reload(self) -> None:
        """
        Once Kodi has settled, ReloadSkin unless the skin switched (dropped) or started
        updating (deferred: an unregistered skin's reload resets Kodi to the default).
        A skin update raises the splash's dots first; a start-up build's move on.
        """
        # No cover without monitors (start, switch-in, restart) unless the check raised
        # its dots, nor over a film; dots need a frame.
        covered = (self.player_monitor or self.rebuilding) and not condition(
            FULL_SCREEN
        )
        # Not over an editor's or delete_orphans' rebuild, whose dots stay theirs.
        raised = covered and not infolabel("Window(home).Property(helper_reloading)")
        if raised:
            window_property("helper_reloading", value="reload")
            if self.waitForAbort(RELOAD_COVER_SECS):
                return
        if not self._settle():
            return
        path, version = self.skin
        if skin_path() != path:
            self.reload_due = False
            log.info(f"{self.__class__.__name__} → Reload dropped, skin switched")
        elif skin_version(path) != version:
            self.reload_due = True
            log.info(f"{self.__class__.__name__} → Reload deferred, skin updating")
        else:
            self.reload_due = False
            # A dev rebuild may have changed a font in place.
            load_font.cache_clear()
            for name in SCAN_VERSIONS.values():
                window_property(name)
            reloading = infolabel("Window(home).Property(helper_reloading)")
            # Read again: a film may have started during the waits.
            full_screen = condition(FULL_SCREEN)
            # The check's dots are up: hand on at once, as an editor does, since
            # reload_splash drops reload once its 1 s has passed.
            if self.rebuilding and reloading:
                # A film since: drop them, as rebuild left set holds reload_splash 60 s.
                if full_screen:
                    window_property("helper_reloading")
                else:
                    # Queued: Kodi runs it before the reload, almost always in one
                    # pass of its messages, before reload_splash's next check.
                    xbmc.executebuiltin("SetProperty(helper_reloading,reload,home)")
            # Again, with its frame: reload_splash drops reload after 1 s, so a long
            # settle lets it lapse. Not over an editor's own rebuild or reload.
            elif covered and not reloading and not full_screen:
                window_property("helper_reloading", value="reload")
                if self.waitForAbort(RELOAD_COVER_SECS):
                    return
            self.rebuilding = False
            reload_skin()
            return
        if raised:
            window_property("helper_reloading")

    def _settle(self) -> bool:
        """
        Post tokens through Kodi's builtin queue until one lands with no settings editor
        open nor yes/no dialog seen (a YES queues "Keep this skin?", which runs queued
        builtins; a reload answers no). Polled: wait=True holds the GIL a stop needs.

        :return: False when Kodi is exiting.
        """
        # Backstop for a dropped Home property or a stuck dialog.
        deadline = time.monotonic() + SETTLE_SECS
        editor_deadline = time.monotonic() + EDITOR_WAIT_SECS
        while time.monotonic() < deadline:
            token = str(time.monotonic_ns())
            xbmc.executebuiltin(f"SetProperty({SETTLE_PROPERTY},{token},home)")
            seen = False
            while True:
                seen |= condition("Window.IsVisible(yesnodialog)")
                if infolabel(f"Window(home).Property({SETTLE_PROPERTY})") == token:
                    break
                if self.waitForAbort(0.2):
                    return False
                if time.monotonic() >= deadline:
                    return True
            # ReloadSkin would close an open settings editor (every window goes); the
            # name stays set through its close and its rebuild.
            if (
                infolabel("Window(home).Property(active_editor_name)")
                and time.monotonic() < editor_deadline
            ):
                deadline = time.monotonic() + SETTLE_SECS
            elif not seen:
                break
            if self.waitForAbort(0.2):
                return False
        window_property(SETTLE_PROPERTY)
        return True

    def onScreensaverActivated(self) -> None:
        """Kodi event hook: Pause monitoring when screensaver starts."""
        self.idle = True

    def onScreensaverDeactivated(self) -> None:
        """Kodi event hook: Resume monitoring when screensaver ends."""
        self.idle = False

    def onDPMSActivated(self) -> None:
        """Kodi event hook: the display went off (no screensaver starts): rest."""
        self.display_off = True
        self._publish_asleep()
        log.info(f"{self.__class__.__name__} → Display off: slideshow rests")

    def onDPMSDeactivated(self) -> None:
        """Kodi event hook: the display came back on."""
        self.display_off = False
        self._publish_asleep()
        log.info(f"{self.__class__.__name__} → Display on: slideshow resumes")

    def _publish_asleep(self) -> None:
        """
        helper_asleep on Home while the device sleeps or the display is off, and the
        sleep's own flag while it sleeps.
        """
        window_property(SLEEP_PROPERTY, value=self.asleep and "true")
        window_property(
            ASLEEP_PROPERTY, value=(self.asleep or self.display_off) and "true"
        )

    def onNotification(self, sender: str, method: str, data: str) -> None:
        """
        Kodi event hook, on the service's thread: scripts' clashes writes, artist steps,
        folder walks, sleep and wake, a stop, a video update's TMDb id, cached ids;
        active: slideshow params, queue edits, Stop rewatch, Clear, library news.

        :param sender: Announcement sender.
        :param method: Announcement name, e.g. "Playlist.OnAdd".
        :param data: Its data as JSON.
        """
        mine = sender == log.ADDON_ID
        if mine and method == f"Other.{clashes.ANSWERS}":
            if self.player_monitor:
                self._check_clashes(json.loads(data))
            return
        if mine and method == f"Other.{clashes.RESET}":
            clashes.restore(forget=True)
            # Checked next pass, as reads this frame are cached.
            self.clash_features = ()
            self.clash_due = 0.0
            return
        # In any skin, as it's a public action.
        if mine and method == f"Other.{ARTIST_STEP}":
            from resources.lib.shared.art_details import step_artist

            step_artist(**json.loads(data))
            return
        if mine and method == f"Other.{ART_WALK}":
            from resources.lib.shared.art_details import walk

            walk(json.loads(data)["path"])
            return
        if mine and method == f"Other.{REWATCH_STOPPED}":
            server = self.server
            self._serve_bar(server, server.served("progressbar") if server else 0)
            return
        if mine and method == f"Other.{CACHE_CLEARED}":
            if server := self.server:
                server.refill()
            # Home still names the deleted blur and logo: the next slide now, not later.
            if slideshow := self.slideshow:
                slideshow.next_slide_at = 0.0
                # The kept slide names that blur too, so keep the new one.
                slideshow.kept_for = None
            return
        if mine and method == f"Other.{SLIDESHOW_PARAMS}":
            # As in the loop: not under the screensaver.
            if self.player_monitor and not self.idle:
                self._tick_slideshow()
            return
        # In any skin, as the property is public.
        if method in SLEEP_WAKE:
            self.asleep = method == "System.OnSleep"
            self._publish_asleep()
            if (player := self.player_monitor) and self.asleep:
                player.sleep()
            elif player:
                player.wake()
            log.info(
                f"{self.__class__.__name__} → {method}: slideshow "
                f"{'rests' if self.asleep else 'resumes'}"
            )
            return
        if method == "Player.OnStop":
            if server := self.server:
                server.rest()
            return
        if method == "AudioLibrary.OnUpdate":
            # Music updates don't reach 9010's video item
            # (DirectoryProvider): re-serve per burst.
            data = json.loads(data)
            if (
                self.player_monitor
                and data.get("type") == "song"
                and "transaction" not in data
                and not self.closed
            ):
                self._song_update()
            return
        if method == "VideoLibrary.OnUpdate":
            data = json.loads(data)
            item = data.get("item", data)
            # A rescrape may give a new id.
            forget_tmdb_id(item.get("type"), item.get("id"))
            # Served lists rebind only on arrival; library
            # items only (a file announces id -1).
            if (
                self.player_monitor
                and item.get("id", 0) > 0
                and "transaction" not in data
            ):
                self._video_update()
            # A one-item refresh ends no scan (VideoInfoScanner
            # AddVideo): drop its genre ids now.
            kind = GENRE_LIBRARIES.get(item.get("type"))
            if data.get("added") and "transaction" not in data and kind:
                ApiCacheHandler().drop(f"{GENRE_IDS}:{kind}")
                # A film or show may be new: its story links are asked for next time.
                if item["type"] in ("movie", "tvshow"):
                    from resources.lib.shared.story_links import CHECKED

                    ApiCacheHandler().drop(CHECKED)
                    self.links_due = 0.0
            return
        if method == "VideoLibrary.OnRemove":
            # A chip may have led to it alone.
            if json.loads(data)["type"] in ("movie", "tvshow"):
                from resources.lib.shared.story_links import CHECKED

                ApiCacheHandler().drop(CHECKED)
                self.links_due = 0.0
            return
        if method in LIBRARY_ENDS:
            # Scan, clean and watched-toggle updates
            # carry transaction: catch up once it ends.
            if self.player_monitor and method.startswith("VideoLibrary."):
                self._video_update()
            # After a scan Kodi refreshes only lists holding
            # that library's items (DirectoryProvider).
            library, _, end = method.partition(".")
            if self.player_monitor and end == "OnScanFinished":
                window_property(SCAN_VERSIONS[library], value=str(time.monotonic_ns()))
            from resources.lib.shared.story_links import CHECKED

            patterns = [f"{GENRE_IDS}:%", CHECKED]
            self.links_due = 0.0
            if library == "VideoLibrary":
                from resources.lib.shared.find import forget

                forget()
            if library == "AudioLibrary":
                from resources.lib.library.music import ARTIST_PLACES
                from resources.lib.shared.mix import KEPT_MIXES

                # A clean deletes artists (ids reused) and
                # songs kept mixes queue: mixes go only then.
                patterns.append(ARTIST_PLACES)
                if end == "OnCleanFinished":
                    patterns.append(KEPT_MIXES)
            ApiCacheHandler().clear(*patterns)
            return
        shuffle = method == "Player.OnPropertyChanged"
        if not (shuffle or method in PLAYLIST_EDITS) or not self.player_monitor:
            return
        if infolabel("Window(home).Property(playlist_replacing)"):
            # play_files is filling the queue; its play refetches the lists.
            return
        data = json.loads(data)
        if shuffle:
            edited = "shuffled" in data["property"] and data["player"]["playerid"] == 0
        else:
            edited = data.get("playlistid") == 0
        if edited:
            window_property("playlist_revision", value=str(time.monotonic_ns()))
        if edited and shuffle:
            Thread(target=follow_shown, args=(True,), daemon=True).start()

    def _song_closed(self, songid: int, playcount: int | None) -> None:
        """
        A library song closed: PAPlayer saves its play count in a job once its stream
        has drained (PAPlayer.cpp CloseFileCB), so wait out a crossfade, and 2 s more.

        :param songid: Its library id.
        :param playcount: Its play count when it started; None if unread.
        """
        self.closed.setdefault(songid, playcount)
        response = json_call(
            "Settings.GetSettingValue",
            params={"setting": "musicplayer.crossfade"},
            parent="song_closed",
        )
        self._song_update(response.get("result", {}).get("value", 0) + 2)

    def _song_update(self, delay: float = 0.5) -> None:
        """
        One album bar re-serve (_album_bump) after the last of a burst of song updates
        and closes; an update doesn't cut a pending close's longer wait (its write).

        :param delay: Seconds to wait.
        """
        if self.song_bump:
            self.song_bump.cancel()
        self.song_bump = Timer(delay, self._album_bump)
        self.song_bump.daemon = True
        self.song_bump.start()

    def _album_bump(self) -> None:
        """
        Timer: the topmost window's served bar again, a plugin bar's progress_version,
        unless the bar on top shows a film's or show's (no blink); then a new
        played_version if a closed song's play counted (unannounced by real path).
        """
        server = self.server
        served = server.served("progressbar") if server else 0
        bar = served or PLUGIN_BAR
        if condition(
            f"!String.StartsWith(Container({bar}).ListItem.FileNameAndPath,plugin://)"
            f" | String.IsEqual(Container({bar}).ListItem.Property(album),true)"
        ):
            self._serve_bar(server, served)
        # Swapped, as a started Timer can't be cancelled.
        closed, self.closed = self.closed, {}
        if any(_play_count(songid) != count for songid, count in closed.items()):
            window_property("played_version", value=str(time.monotonic_ns()))

    def _video_update(self) -> None:
        """One bar and details re-serve (_video_bump) after the last of a burst."""
        if self.video_bump:
            self.video_bump.cancel()
        self.video_bump = Timer(VIDEO_UPDATE_SECS, self._video_bump)
        self.video_bump.daemon = True
        self.video_bump.start()

    def _video_bump(self) -> None:
        """Timer: the lists the topmost window served its bar and details in, again."""
        if server := self.server:
            for info in ("metadata", "progressbar"):
                if served := server.served(info):
                    server.again(served)

    @staticmethod
    def _serve_bar(server: Server | None, served: int) -> None:
        """
        The progress bar again: the topmost window's served list, and a plugin bar
        by a new progress_version in its URL.

        :param server: The server, read once by the caller; None once the skin left.
        :param served: The list the bar was served in (Server.served); 0 for none.
        """
        if served:
            server.again(served)
        window_property("progress_version", value=str(time.monotonic_ns()))

    def onSettingsChanged(self) -> None:
        """Kodi event hook: re-read debug_logging, and meter under it from now."""
        log.debug_logging.cache_clear()
        guimeter.install()

    def _tick_slideshow(self) -> None:
        """Move the slideshow on, unless a profile switch, sleep or a dark display."""
        if home().getProperty(SWITCHING):
            # load_profile cleared the slides: a cancelled switch gets one at once.
            self.slideshow.next_slide_at = 0.0
        elif not (self.asleep or self.display_off):
            self._guard(self.slideshow.tick)

    def poller(self) -> None:
        """
        Polling loop: whatever no notification or ring announces, from the trailer
        watchdog to the slideshow (not while asleep or the display is off) and a daily
        cache prune.
        """
        # Wall-clock, so it runs on through suspend.
        if (now := time.time()) >= self.prune_due:
            # First, so one that raises waits its hour too.
            self.prune_due = now + 3600
            try:
                ApiCacheHandler().prune()
            except sqlite3.DatabaseError:
                log.exception(f"{self.__class__.__name__} → API cache prune failed")
            else:
                commons.prune()
                self.prune_due = now + 86400
        for step in (
            self.player_monitor.watch_trailer_session,
            self.player_monitor.expire_seek_offset,
            self.player_monitor.watch_playnext,
            self.player_monitor.watch_segments,
            self.player_monitor.watch_queue,
            self.player_monitor.watch_game_osd,
        ):
            self._guard(step)
        self._tick_slideshow()
        self._guard(self._watch_gui_scale)
        self._guard(release_refresh)
        self._guard(self._build_others, now)
        self._guard(self._look_links, now)
        # A minute apart: its conditions each pause Kodi's frame.
        if now >= self.clash_due:
            self.clash_due = now + 60
            if clashes.features() != self.clash_features:
                self._check_clashes()
        # Last, as it times the wait.
        self.waitForAbort(self.player_monitor.watch_lyrics())
