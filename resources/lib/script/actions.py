# author: realcopacetic

"""
Every RunScript action the skin and context menu call, registered in REGISTRY by
@action. Run by script/main.py and context.py; those in serve's CALLS and LONG_CALLS
by service/serve.py too.
"""

import json
import os
import random
import re
import time
from collections.abc import Callable, Iterable, Iterator
from contextlib import suppress
from datetime import date
from functools import cache, partial, reduce
from pathlib import Path
from urllib.parse import quote, urlsplit

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

from resources.lib.service.trailer import (
    TrailerZoomController,
    enter_fullscreen,
    is_stale,
    start_flight,
)
from resources.lib.shared import logger as log
from resources.lib.shared.paths import folder, shown_by, walkable, without_user
from resources.lib.shared.shader import PRESETS, write_shader
from resources.lib.shared.speed_dial import (
    SpeedDial,
    entry as dial_entry,
    mark_source,
    take_source,
)
from resources.lib.shared.streams import (
    iso639_2,
    player_streams,
    preferred_subtitle,
    subtitle_status,
)
from resources.lib.shared.utilities import (
    ADDON,
    DETAILS,
    HOME_WINDOW,
    INFO_DIALOGS,
    NO_DIALOG,
    PVR_CHANNEL_MANAGER,
    SKINXML,
    before_reset_path,
    build_pieces_path,
    clear_cache as _clear_cache_util,
    clear_label as _clear_label_util,
    clear_playlists,
    condition,
    container_position,
    expand_localize,
    home,
    infolabel,
    json_call,
    library_details,
    notify_build_failed,
    paramify,
    parse_bool,
    play_files,
    reload_skin,
    replace_file,
    reset_dev_state,
    runtime_state_path,
    skin_path,
    skin_string,
    skin_uses_builder,
    to_float,
    to_int,
    topmost_window_id,
    undo_reset,
    url_decode_path,
    window_property,
    xsp_path,
)

REGISTRY = {}
# Settings windows open in this interpreter: close_editors.
_EDITORS = []

_LIBRARY_ITEMS = {"album": "albumid", "artist": "artistid", "genre": "genreid"}
# A modal dialog is up, busy spinners aside: the skin's modal_open spelt out.
_MODAL_OPEN = (
    "System.HasVisibleModalDialog + !Window.IsModalDialogTopmost(busydialog)"
    " + !Window.IsModalDialogTopmost(busydialognocancel)"
)
API_SOURCES = {
    "tmdb": ("TMDB", 32033),
    "listenbrainz": ("ListenBrainz", 32034),
    "deezer": ("Deezer", 32036),
    "theintrodb": ("TheIntroDB", 32041),
    "lrclib": ("LRCLIB", 32044),
    "wikidata": ("Wikidata", 32049),
}
SHADERTOY = "visualization.shadertoy"
# Older ones delete one of Kodi's own textures when they start (visualization.shadertoy
# issue 139), which turns parts of the skin dark red or black.
SHADERTOY_FIXED = (22, 1, 2)
WAVEFORM = "visualization.waveform"
VISUALISER = "musicplayer.visualisation"  # Kodi's setting for it
WHEN_SETTLED = "helper_when_settled"
# Set while the rebuild action runs; "reloaded" once Kodi is past its skin reload.
REBUILDING = "helper_rebuilding"
# Ends Kodi's 1 s wait for its event server on a profile switch.
NUDGE = "special://home/addons/script.copacetic.helper/resources/nudge.py"
# 250 points a line is calmest unresampled; Waveform can't blend: lines ghost, no fill.
WAVEFORM_LOOK = {
    "points-per-line": 250,
    "line-thickness": 2,
    "line-red": 0.941,
    "line-green": 0.937,
    "line-blue": 0.937,
    "bg-red": 0.0,
    "bg-green": 0.0,
    "bg-blue": 0.0,
}


def action(fn: Callable[..., None]) -> Callable[..., None]:
    """Decorator to auto-register actions to whitelist"""
    REGISTRY[fn.__name__] = fn
    return fn


def _rebuild() -> bool:
    """
    Rebuild builder outputs under Window(home).Property(helper_reloading)=rebuild,
    so the skin can cover the rebuild and the reload after it, then clear it. A failed
    build clears it here (toast, raise); a caller that sends no reload clears it.

    :return: True when any output file was written.
    """
    from resources.lib.builders.build_elements import BuildElements

    window_property("helper_reloading", value="rebuild")
    try:
        return BuildElements().run()
    except Exception:
        window_property("helper_reloading")
        notify_build_failed()
        raise


def _reload_skin() -> None:
    """
    ReloadSkin, with helper_reloading moved on to reload and the scan versions cleared
    (the reloaded lists start empty).
    """
    from resources.lib.shared.notices import SCAN_VERSIONS

    for name in SCAN_VERSIONS.values():
        window_property(name)
    # Queued: Kodi runs it before the reload, almost always in one pass of its
    # messages, so reload_splash's 1 s check can't drop reload before the reload.
    log.execute("SetProperty(helper_reloading,reload,home)")
    reload_skin()


@action
def art_details_folder(path: str, mark: str = "", **kwargs: str) -> None:
    """
    Mark a folder for art details look-ups (subfolders follow), or unmark it, and
    publish its new state, as the serve does, for the context menu's next open; the
    service then walks a marked folder's pictures, its subfolders' too (art.walk).

    :param path: The folder's path; one inside an archive (zip://, rar://) is refused.
    :param mark: "true" marks it; anything else unmarks it.
    """
    from resources.lib.shared import art_details as art
    from resources.lib.shared import details
    from resources.lib.shared.notices import ART_WALK

    # An archive's inner URL keeps its user details, so its mark could never match
    if path.startswith(art.ARCHIVES):
        return
    # A context item's path is Kodi's own, unredacted.
    path = without_user(path)
    folders = art.mark(path, mark == "true")
    art.publish(folders, path)
    listing = infolabel("Container.FolderPath")
    shown = folder(listing)
    answers = art.covers(folders, shown) or details.read(shown)
    window_property("art_details_folder", value=answers and listing)
    if mark == "true":
        json_call(
            "JSONRPC.NotifyAll",
            params={
                "sender": log.ADDON_ID,
                "message": ART_WALK,
                "data": {"path": path},
            },
            parent="art_details_folder",
        )


@action
def art_details_file(path: str, **kwargs: str) -> None:
    """
    Make a starter details.json in a folder (art.starter), never over one there, and
    toast how it went, the folder's name under it. Asks Wikidata nothing.

    :param path: The folder's path; one no walk can list (walkable) is refused.
    """
    from resources.lib.shared import art_details as art
    from resources.lib.shared import details

    # As a walk lists it: no user details, Kodi's password manager signs in.
    directory = folder(without_user(path))
    if not walkable(directory):
        return
    name = directory.rstrip("/\\").replace("\\", "/").rpartition("/")[2]
    try:
        if xbmcvfs.exists(directory + details.NAME):
            heading = 32248
        elif not (found := art.starter(directory))["files"]:
            heading = 32249
        else:
            details.make(directory, found)
            heading = 32247
    except Exception:
        log.exception(f"art_details_file: none made in {directory}")
        heading = 32250
    # The serve offers the item by this, until the folder is served again.
    if heading in (32247, 32248):
        window_property("art_details_no_file")
    xbmcgui.Dialog().notification(ADDON.getLocalizedString(heading), name)


@action
def art_details_refresh(
    path: str = "", prop: str = "", ring: str = "", **kwargs: str
) -> None:
    """
    Read details.json files again at their next serve, and look one picture up on
    Wikidata afresh (its kept verdict and answers asked again), then send the skin's
    ring, if passed; nothing more while any of Wikidata's queues is busy.

    :param path: The picture's path, as the art_details serve was passed it.
    :param prop: A Home property holding the path, read as written (no decode).
    :param ring: A served ring to send once it is found (serve.md), with no is.
    """
    from resources.lib.apis import wikidata
    from resources.lib.apis.cache import busy
    from resources.lib.shared import art_details as art
    from resources.lib.shared import details

    path = path or home().getProperty(prop)
    details.visit(forced=True)
    if art.wanted(path) and art.is_picture(path):
        # With a queue busy do nothing: each press runs its own script, which would
        # give up.
        if any(map(busy, wikidata.queues())):
            return
        art.forget(path)
        art.look_up(
            path,
            lambda: art.wanted(path) and not any(map(busy, wikidata.queues())),
        )
    if ring:
        from resources.lib.service.serve import ring as send

        send(ring)


@action
def art_artist(prop: str, qid: str = "", ring: str = "", **kwargs: str) -> None:
    """
    Show another artist on the skin's artist page: its Q-id goes in prop, and the one
    shown joins a short Back history in prop_back, which a call without qid steps
    back through. The service takes each step in turn, then sends the skin's ring.

    :param prop: The Home property the page reads its artist's Q-id from.
    :param qid: The artist to show; none for the one before.
    :param ring: A served ring to send once it is set (serve.md), with no is.
    """
    from resources.lib.shared.notices import ARTIST_STEP

    # Each RunScript press runs on its own: two reading the history at once lose a step
    json_call(
        "JSONRPC.NotifyAll",
        params={
            "sender": log.ADDON_ID,
            "message": ARTIST_STEP,
            "data": {"prop": prop, "qid": qid, "ring": ring},
        },
        parent="art_artist",
    )


def _save_folders(name: str, dialog: xbmcgui.Dialog) -> Iterator[str]:
    """
    Where Save to Pictures tries to save an artist's work, in turn: beside the picture
    its page was opened from, then the artist's folder in art_save_folder (asked once).
    """
    from resources.lib.shared import art_details as art

    # Picture info sets Kodi's current slide too, so it is the picture opened from.
    if picture := infolabel("Slideshow.Filename"):
        yield art.save_folder(infolabel("Slideshow.Path") + picture, name)
    if not (root := ADDON.getSettingString("art_save_folder")):
        if not (root := dialog.browse(3, ADDON.getLocalizedString(32050), "pictures")):
            return
        ADDON.setSettingString("art_save_folder", root)
    yield folder(root) + art.save_artist(name)


@action
def art_save(path: str, choose: str = "", **kwargs: str) -> None:
    """
    Save a gallery rail's work from Commons to Pictures: where _save_folders says (the
    next if one can't be written), or with choose to a folder and name the user picks.
    Its Q-id goes in the folder's details.json (else in its name), its art details kept.

    :param path: The rail item's path, as art_rail gives it: …/<artist>/<work>.
    :param choose: "true" asks for the folder and the name.
    """
    from resources.lib.apis import wikidata
    from resources.lib.apis.cache import busy
    from resources.lib.shared import art_details as art

    artist, qid = path.split("/")[-2:]
    dialog, title, failed = xbmcgui.Dialog(), "", False
    try:
        if not (work := art.gallery_work(artist, qid)):
            raise LookupError(f"no answer for {qid} on {artist}'s gallery")
        name, title, year, url = work
        file_name = art.save_name(name, title, year, qid)
        folders = _save_folders(name, dialog)
        if choose == "true":
            # A cancelled browse returns Kodi's start folder: go on to the keyboard.
            heading = ADDON.getLocalizedString(32852)
            # Starts in the picture's folder: Kodi lists local drives beside sources.
            start = infolabel("Slideshow.Path") or ADDON.getSettingString(
                "art_save_folder"
            )
            if not (directory := dialog.browse(3, heading, "pictures", defaultt=start)):
                return
            heading = ADDON.getLocalizedString(32244)
            if not (file_name := art.safe(dialog.input(heading, file_name))):
                return
            folders = [directory]
        # Notify first, as reading or making the folder can wait on a sleeping share.
        dialog.notification(ADDON.getLocalizedString(32245), title, time=1000)
        # In the artist's folder any title of the work counts; Save to… tests its name.
        any_title = choose != "true"
        # Fetched once, at the first folder without the work: a bad picture isn't a
        # folder's fault, so it never moves the save on.
        fetch = cache(lambda: art.picture(url))
        for directory in folders:
            try:
                saved = art.save_work(fetch, directory, file_name, qid, any_title)
                break
            except art.Unwritable:
                # Read-only, or a share's sign-in missing: the next folder, if any.
                log.exception(f"art_save: {qid} not saved in {directory}")
                failed = True
        else:
            if failed:
                dialog.notification(ADDON.getLocalizedString(32243), title)
            return
        if not saved:
            dialog.notification(ADDON.getLocalizedString(32242), title)
            return
    except Exception:
        log.exception(f"art_save: {qid} on {artist}'s gallery not saved")
        dialog.notification(ADDON.getLocalizedString(32243), title)
        return
    saved, written = saved
    dialog.notification(ADDON.getLocalizedString(32241 if written else 32246), title)
    # Kodi lists a folder once: Pictures lists it again only if it shows the save, as
    # a cancelled relist falls back to the root (GUIMediaWindow::Update).
    if condition("Window.IsActive(pictures)") and shown_by(
        saved, infolabel("Container.FolderPath")
    ):
        log.execute("Container.Refresh")
    # Keyed by the slideshow's path (no user details), as its serve reads it.
    if ADDON.getSettingBool("wikidata"):
        art.look_up(
            without_user(saved),
            lambda: ADDON.getSettingBool("wikidata")
            and not any(map(busy, wikidata.queues())),
        )


@action
def bake_profiles(**kwargs: str) -> None:
    """
    Publish the other profiles and bake the login screen's profile blurs again, as
    the Profiles window closes.
    """
    from resources.lib.art.splash import bake_profiles as bake
    from resources.lib.shared.profiles import publish_profiles

    publish_profiles()
    bake()


@action
def load_profile(name: str = "", held: str = "", **kwargs: str) -> None:
    """
    Load profile name, asking for a locked one's code, with this profile's slides
    cleared so none shows in it. A builder skin gets its outputs back first, so it
    starts without a rebuild; ours return if the code is cancelled or wrong.

    :param name: Profile name, by default the value of held.
    :param held: Home property the skin holds through the switch, cleared if it fails.
    """
    from resources.lib.art.slideshow import clear_slides
    from resources.lib.shared.profiles import SWITCHING, restore_outputs

    name = name or home().getProperty(held)
    current = infolabel("System.ProfileName")
    # Set first, so a slide on its way isn't published after the clear.
    window_property(SWITCHING, value="true")
    clear_slides()
    restored = skin_uses_builder() and restore_outputs(name)
    monitor = xbmc.Monitor()
    # The load freezes the picture, so the skin's cover is drawn first.
    if held and not (_await_frame(monitor) and _await_frame(monitor)):
        return
    port = json_call(
        "Settings.GetSettingValue",
        params={"setting": "services.esport"},
        parent="load_profile",
    )
    # Its own script, as Kodi stops this service before its event server.
    if "result" in port:
        xbmc.executebuiltin(f"RunScript({NUDGE},{port['result']['value']})")
    xbmc.executebuiltin(f"LoadProfile({paramify(name)},prompt)")
    _await_load(monitor)
    # The new profile's service clears SWITCHING.
    if infolabel("System.ProfileName") != current or monitor.abortRequested():
        return
    if restored:
        restore_outputs(current)
    if held:
        window_property(held)
    window_property(SWITCHING)


def _await_frame(monitor: xbmc.Monitor) -> bool:
    """
    Wait until a builtin sent now has run and a frame has ended. wait=True would hold
    the GIL.

    :param monitor: Kodi's monitor.
    :return: False if Kodi is stopping us.
    """
    token = str(time.monotonic_ns())
    landed = f"String.IsEqual(Window(home).Property(helper_load_token),{token})"
    # Kodi keeps a condition's answer until the frame ends, so asked before the
    # token is sent, it can't turn true inside a profile load, which draws none.
    condition(landed)
    xbmc.executebuiltin(f"SetProperty(helper_load_token,{token},home)")
    while not condition(landed):
        if monitor.waitForAbort(0.05):
            return False
    return True


def _await_load(monitor: xbmc.Monitor) -> None:
    """
    Wait until a LoadProfile just sent has loaded or been given up: two builtins in a
    row land, and a frame ends, with no dialog up. Kodi runs builtins under its code
    prompt and while the load stops services.

    :param monitor: Kodi's monitor.
    """
    quiet = 0
    while quiet < 2:
        if not _await_frame(monitor):
            return
        quiet = 0 if condition("System.HasVisibleModalDialog") else quiet + 1
        if monitor.waitForAbort(0.1):
            return
    window_property("helper_load_token")


@action
def ready_profile(name: str, property: str, **kwargs: str) -> None:
    """
    On Kodi's login screen, put back the builder outputs of the profile in focus, so
    picking it needs no rebuild. No change once the screen has gone or focus has moved,
    as the skin may be loading: the profile then builds its own.

    :param name: Profile name.
    :param property: Home property the skin keeps the focused profile's name in.
    """
    from resources.lib.shared.profiles import restore_outputs

    if skin_uses_builder():
        restore_outputs(
            name,
            lambda: condition("Window.IsActive(loginscreen)")
            and home().getProperty(property) == name,
        )


@action
def clean_image_cache(**kwargs: str) -> None:
    """
    After a yes/no on what was found, remove this device's cached images that no
    library item uses and that haven't been shown for 30 days.
    """
    from datetime import datetime, timedelta, timezone

    from resources.lib.script.library import EVERYTHING, LIBRARY, library_art

    heading = ADDON.getLocalizedString(32028)
    progress = xbmcgui.DialogProgress()
    progress.create(heading, ADDON.getLocalizedString(32224))
    used = {
        url_decode_path(url)
        for kind in LIBRARY
        for _, _, art in library_art(kind, EVERYTHING.get(kind))
        for url in art.values()
    }
    textures = json_call(
        "Textures.GetTextures",
        properties=["url", "cachedurl", "sizes"],
        parent="clean_image_cache",
    )["result"].get("textures", [])
    # lastused is sqlite's CURRENT_TIMESTAMP: UTC, "YYYY-MM-DD HH:MM:SS"
    cutoff = f"{datetime.now(timezone.utc) - timedelta(days=30):%Y-%m-%d %H:%M:%S}"
    stale = [
        texture
        for texture in textures
        if url_decode_path(texture["url"]) not in used
        and max((size["lastused"] for size in texture["sizes"]), default="") < cutoff
    ]
    files = (f"special://thumbnails/{texture['cachedurl']}" for texture in stale)
    size = sum(xbmcvfs.Stat(file).st_size() for file in files if xbmcvfs.exists(file))
    progress.close()
    if not stale:
        xbmcgui.Dialog().notification(heading, ADDON.getLocalizedString(32226))
        return
    message = ADDON.getLocalizedString(32222) % (len(stale), size / 1e6)
    if not xbmcgui.Dialog().yesno(heading, message):
        return
    progress = xbmcgui.DialogProgressBG()
    progress.create(heading)
    for index, texture in enumerate(stale):
        progress.update(100 * index // len(stale))
        json_call(
            "Textures.RemoveTexture",
            params={"textureid": texture["textureid"]},
            parent="clean_image_cache",
        )
    progress.close()
    xbmcgui.Dialog().notification(heading, ADDON.getLocalizedString(32223) % len(stale))


@action
def clear_api_cache(source: str, **kwargs: str) -> None:
    """
    After a yes/no, forget every saved answer from one web API, so each is fetched
    again when next needed.

    :param source: tmdb, listenbrainz, deezer, theintrodb, lrclib or wikidata.
    """
    from resources.lib.shared.sqlite import ApiCacheHandler

    name, label = API_SOURCES[source]
    heading = ADDON.getLocalizedString(label)
    if xbmcgui.Dialog().yesno(heading, ADDON.getLocalizedString(32035) % name):
        ApiCacheHandler().clear(f"{source}:%")
        xbmcgui.Dialog().notification(heading, ADDON.getLocalizedString(32230))


@action
def clear_art(type: str = "", online_only: str = "", **kwargs: str) -> None:
    """
    After a yes/no, remove the current art of every artist or album in Kodi's list,
    so refreshing them all fills it again: Kodi's scan only fills missing types.

    :param type: artists or albums; asks when empty.
    :param online_only: true to remove only web art, so local files take its place.
    """
    from resources.lib.script.library import library_art

    kinds = {
        "artists": xbmc.getLocalizedString(133),
        "albums": xbmc.getLocalizedString(132),
    }
    heading = ADDON.getLocalizedString(32025)
    if not type:
        choice = xbmcgui.Dialog().select(heading, list(kinds.values()))
        if choice < 0:
            return
        type = list(kinds)[choice]
    if not online_only:
        sources = [ADDON.getLocalizedString(32029), ADDON.getLocalizedString(32030)]
        choice = xbmcgui.Dialog().select(heading, sources)
        if choice < 0:
            return
        online_only = str(choice == 0)
    online_only = parse_bool(online_only)
    message = ADDON.getLocalizedString(32031 if online_only else 32032)
    if not xbmcgui.Dialog().yesno(heading, message % kinds[type]):
        return
    # The items Kodi's Artists or Albums node lists, which its refresh-all fills again.
    targets = [
        (type, item_id, label, art_types)
        for item_id, label, art in library_art(type)
        if (
            art_types := [
                art_type
                for art_type, url in art.items()
                if _removable(url, online_only)
            ]
        )
    ]
    _remove_art(heading, targets)
    xbmcgui.Dialog().notification(
        heading, ADDON.getLocalizedString(32216) % len(targets)
    )


def _removable(url: str, online_only: bool) -> bool:
    """
    Whether clear_art removes an art URL: web images, or with online_only off all
    but embedded art (image://music@…), which a refresh never extracts again.

    :param url: Art URL as Kodi returns it.
    :param online_only: Only web images.
    :return: True to remove it.
    """
    path = url_decode_path(url)
    if online_only:
        return path.startswith(("http://", "https://"))
    return not path.startswith("image://")


def _remove_art(
    heading: str, targets: list[tuple[str, int, str, Iterable[str]]]
) -> None:
    """
    Remove art from library items under a background progress bar.

    :param heading: Progress heading.
    :param targets: (kind, id, label, art types) per item.
    """
    from resources.lib.script.library import remove_art

    progress = xbmcgui.DialogProgressBG()
    progress.create(heading)
    for index, (kind, item_id, label, art_types) in enumerate(targets):
        progress.update(100 * index // len(targets), message=label)
        remove_art(kind, item_id, art_types)
    progress.close()


@action
def clear_cache(**kwargs: str) -> None:
    """
    After a yes/no, delete processed artwork and the pictures fetched from Wikimedia
    Commons, and reset the artwork lookup database; also forget saved web service
    answers, the daily mix cards' kept mixes and saved text truncations.
    """
    heading = ADDON.getLocalizedString(32019)
    if xbmcgui.Dialog().yesno(heading, ADDON.getLocalizedString(32240)):
        _clear_cache_util(**kwargs)


@action
def clear_label(id: str, **kwargs: str) -> None:
    """
    Clear fadelabel registers, one run for all. Sanctioned for window load only
    (the arriving window owns them); mid-session skin-side clears violate the
    single-writer doctrine.

    :param id: Control ids, comma-separated.
    """
    for label_id in id.split(","):
        _clear_label_util(label_id)


@action
def container_reset(id: str, item: str = "1", **kwargs: str) -> None:
    """
    Select a container's item in the topmost dialog or window, without focusing
    it: a kept-in-memory window reopens on each list's last selection.

    :param id: Container id.
    :param item: The item to select, from 1 (MusicPlayer.PlaylistPosition reads so).
    """
    window = xbmcgui.Window(topmost_window_id())
    window.getControl(int(id)).selectItem(max(to_int(item) - 1, 0))


@action
def rails_reset(ids: str = "", match: str = "", dbid: str = "", **kwargs: str) -> None:
    """
    For 30 s on top after an info dialog opens, select each rail's first item (match's
    dbid item, if listed) where it rests elsewhere and isn't fetching, until it takes
    focus: Kodi keeps a list's place and follows its item into new lists.

    :param ids: The dialog's shown rails' container ids, "|" separated.
    :param match: A rail of one item type that opens on the item with dbid instead.
    :param dbid: The database id of match's item.
    """
    top = topmost_window_id()
    active = (wid for wid in INFO_DIALOGS if condition(f"Window.IsActive({wid})"))
    if not (window_id := top if top in INFO_DIALOGS else next(active, None)):
        return
    window = xbmcgui.Window(window_id)
    key = f"Window({window_id}).Property(info_key)"
    visit, pending = infolabel(key), set(filter(None, ids.split("|")))
    first = "Integer.IsGreater(Container({}).CurrentItem,1)"
    monitor, passes, landed = xbmc.Monitor(), 150, False
    # Five minutes at most, covered or not.
    for _ in range(1500):
        if not (passes and pending) or monitor.waitForAbort(0.2):
            return
        # A close, or a hop's reopen on another item, ends the run.
        if not condition(f"Window.IsVisible({window_id})") or infolabel(key) != visit:
            return
        # Conditions read the topmost modal dialog: under a menu or busy, wait.
        if topmost_window_id() != window_id:
            continue
        passes -= 1
        for rail in [*pending]:
            if rail == match:
                landed = _match_rail(window, rail, dbid, landed, pending)
            elif condition(
                f"!Control.HasFocus({rail}) + !Container({rail}).IsUpdating + "
                f"{first.format(rail)}"
            ):
                window.getControl(int(rail)).selectItem(0)
            elif condition(f"Control.HasFocus({rail})"):
                pending.discard(rail)


def _match_rail(
    window: xbmcgui.Window, rail: str, dbid: str, landed: bool, pending: set[str]
) -> bool:
    """
    One rails_reset poll of its match rail: select the item with dbid, else the first,
    once listed; focused at the first poll that sees its items, selected all the same.

    :param window: The info dialog.
    :param rail: The rail's container id.
    :param dbid: The database id of the item it opens on.
    :param landed: An earlier poll saw its items.
    :param pending: The run's rails, which it leaves once it's the user's.
    :return: Whether this or an earlier poll saw its items.
    """
    if not condition(
        f"!Container({rail}).IsUpdating + "
        f"Integer.IsGreater(Container({rail}).NumItems,0)"
    ):
        return landed
    focused = condition(f"Control.HasFocus({rail})")
    # Kodi focuses a fetching list; whatever the user does in it before it lands is
    # lost to the kept index, so only a focus after the first landing is theirs.
    if focused and landed:
        pending.discard(rail)
        return True
    if infolabel(f"Container({rail}).ListItem.DBID") != dbid:
        item = container_position(rail, "DBID", dbid)
        # Not listed (gone, or the last item's list still up): as any rail.
        if item is None and condition(
            f"Integer.IsGreater(Container({rail}).CurrentItem,1)"
        ):
            item = 0
        if item is not None:
            window.getControl(int(rail)).selectItem(item)
    if focused:
        pending.discard(rail)
    return True


@action
def delete_orphans(**kwargs: str) -> None:
    """
    Remove child entries whose parent is missing or ineligible, then rebuild
    outputs if anything was removed, and reload the skin if a file changed; a live
    editor or wizard rebuilds when it ends instead.
    """
    child_mapping = kwargs.get("child_mapping")
    if not child_mapping:
        log.error("delete_orphans: 'child_mapping' kwarg is required")
        return

    from resources.lib.builders.runtime import RuntimeStateManager
    from resources.lib.shared.settle import WIZARD

    removed = RuntimeStateManager.from_templates().delete_orphans(
        child_mapping,
        require_parent=kwargs.get("require_parent", "").lower() == "true",
    )
    log.info(
        f"delete_orphans: removed {removed} entr"
        f"{'y' if removed == 1 else 'ies'} from '{child_mapping}'"
    )
    if removed:
        if infolabel("Window(home).Property(active_editor_name)") or infolabel(
            f"Window(home).Property({WIZARD})"
        ):
            # The live editor's or wizard's end sees these; a reload now would end it.
            log.info("delete_orphans: editor or wizard live — rebuild deferred")
        elif _rebuild():
            _reload_skin()
        else:
            window_property("helper_reloading")


@action
def dialog_textviewer(heading: str, label: str, **kwargs: str) -> None:
    """
    Opens Kodi's text viewer on an infolabel's text, read here so the skin passes
    no text through RunScript's arguments (an add-on's changelog has commas).

    :param heading: Dialog heading.
    :param label: InfoLabel whose text the viewer shows, e.g. ListItem.AddonNews.
    """
    # Empty once the dialog has closed, when the viewer would keep its last text.
    if text := infolabel(label):
        xbmcgui.Dialog().textviewer(heading, text)


@action
def dialog_yesno(heading: str, message: str, **kwargs: str) -> None:
    """
    Opens a yes/no dialog and runs a set of Kodi actions based on the result.

    :param heading: Dialog heading.
    :param message: Dialog body text.
    :param yes_actions: Pipe-separated string of built-in actions if "Yes" selected.
    :param no_actions: Pipe-separated string of actions if "No" selected.
    """
    if xbmcgui.Dialog().yesno(heading, message):
        builtins = kwargs.get("yes_actions", "")
    else:
        builtins = kwargs.get("no_actions", "Null")
    for builtin in builtins.split("|"):
        log.execute(builtin)


def _wait_top_dialog(until: Callable[[int], bool]) -> bool:
    """
    Waits up to a second until ``until`` holds for the top modal dialog: doModal returns
    as a dialog's close fade starts, and builtins and labels address it till it ends.

    :param until: Takes the top dialog's id, NO_DIALOG when there is none.
    :return: True when Kodi asked the add-on to stop meanwhile.
    """
    monitor = xbmc.Monitor()
    # First, as a stopping service closes its windows and mustn't start a rebuild.
    if monitor.abortRequested():
        return True
    for _ in range(50):
        if until(xbmcgui.getCurrentWindowDialogId()):
            return False
        if monitor.waitForAbort(0.02):
            return True
    return False


def _open_editors() -> list[str]:
    """
    Reads the open settings windows, in the service and in scripts alike.

    :return: Their tokens, lowest first.
    """
    return infolabel("Window(home).Property(open_editors)").split()


@action
def close_editors(**kwargs: str) -> None:
    """
    Closes the settings windows a ring opened: as the service stops, since Kodi waits
    five seconds for one, then kills its thread and leaves the window up; and on a ring.
    """
    for editor in _EDITORS:
        editor.close()


@action
def dynamic_settings_window(**kwargs: str) -> None:
    """
    Opens a dynamic settings window as a modal dialog and collects
    any static and dynamic controls that have been expanded from
    skinner templates and tagged with this window's name.
    """
    from resources.lib.windows.dynamiceditor import DynamicEditor

    if not (mapping := kwargs.get("mapping")):
        log.error("dynamic_settings_window: 'mapping' kwarg is required")
        return

    controls, controls_from = (
        [m.strip() for m in kwargs.get(key, "").split(",") if m.strip()]
        for key in ("controls", "controls_from")
    )
    optional_buttons = {
        b.strip() for b in kwargs.get("optional_buttons", "reset,close").split(",")
    }
    name = kwargs.get("name", "dynamic_window")
    host = kwargs.get("host")
    # Kodi draws nothing while it reads the window: a slide on the host ends first.
    if delay := to_int(kwargs.get("open_delay")):
        xbmc.sleep(delay)
    # The script can start after its host has closed, e.g. late during a skin build.
    if host and not condition(f"Window.IsActive({host})"):
        log.debug(f"dynamic_settings_window: {host} closed, {name} not opened")
        return
    host_focus = kwargs.get("host_focus")
    first_focus = kwargs.get("first_focus")
    focus_item = kwargs.get("focus_item")
    item = kwargs.get("item")
    parent_filter = kwargs.get("parent")
    ring = kwargs.get("ring")
    override = kwargs.get("override")
    # Read before the window opens, while the place is still on screen.
    if override and override != "all":
        place = infolabel(override)
        place_name = infolabel(kwargs.get("override_label", override)) or place
        if not (place and item):
            log.error(
                f"dynamic_settings_window: {override} is '{place}', item '{item}'"
            )
            return

    myWindow = DynamicEditor(f"{name}.xml", skin_path(SKINXML), "Default", "")
    myWindow.parent_filter = parent_filter
    myWindow.mapping = mapping
    myWindow.host = host
    myWindow.host_focus = host_focus
    myWindow.first_focus = first_focus
    myWindow.focus_item = focus_item
    myWindow.item = item
    myWindow.controls = controls
    myWindow.controls_from = controls_from
    myWindow.optional_buttons = optional_buttons
    myWindow.ring = ring
    manager = myWindow.runtime_manager
    if parse_bool(kwargs.get("pick_parent")):
        parent_filter = myWindow.pick_parent(kwargs.get("heading", ""))
        if not parent_filter:
            myWindow.release()
            del myWindow
            return
    suffix = f"_{parent_filter}" if parent_filter else ""
    mapping_slot = f"current_mapping{suffix}"
    added = None
    if override == "all":
        if not manager.override_rows(mapping):
            myWindow.release()
            del myWindow
            xbmcgui.Dialog().ok(
                ADDON.getLocalizedString(32861), ADDON.getLocalizedString(32864)
            )
            return
        myWindow.override = override
    elif override:
        row, is_new = manager.add_override(mapping, item, override, place, place_name)
        myWindow.override = row["override"]
        added = row if is_new else None
    rebuilt = written = False
    # Read just before they're written, as the editor under this one may be closing.
    previous_editor = infolabel("Window(home).Property(active_editor_name)")
    previous_label = infolabel("Window(home).Property(editor_label)")
    previous_mapping = infolabel(f"Window(home).Property({mapping_slot})")
    # The open editors, lowest first, by object: two can share a name.
    token = str(id(myWindow))
    below = _open_editors() if previous_editor else []
    try:
        window_property("open_editors", value=" ".join([*below, token]))
        # Once the window exists, so a constructor that raises leaves them unset (the
        # host's onload gate, the service's reload wait).
        window_property("active_editor_name", value=name)
        window_property(mapping_slot, value=mapping)
        _EDITORS.append(myWindow)
        myWindow.doModal()
        # Left as it opened: the place keeps its item's settings and nothing builds.
        if added:
            manager.reload_state()
            rows = manager.runtime_state[mapping]
            if added in rows:
                manager.delete_mapping_item(mapping, rows.index(added))
            # Removed in the window too: no loaded XML reads a new row's strings.
            manager.clear_override_strings({mapping: [added]})
        # Its own id, not NO_DIALOG: a nested editor's parent stays the top dialog.
        aborted = _wait_top_dialog(lambda top: str(top) != myWindow._window_id)

        # The service stopped and closed those under this one: now the outermost.
        if previous_editor and _open_editors()[:1] == [token]:
            previous_editor = previous_label = previous_mapping = ""
            if aborted:
                return

        # Leave the host before the rebuild's reload re-fires its onload.
        if not previous_editor and host:
            # ReplaceWindow and Back don't reach the host past a modal, e.g. busy.
            if aborted or _wait_top_dialog(lambda top: top == NO_DIALOG):
                return
            target = infolabel("Window(home).Property(host_exit_target)")
            window_property("host_exit_target")
            log.debug(f"dynamic_settings_window: host exit — target='{target}'")
            if target:
                # The arriving window must not see editor_label; a Back exit keeps it so
                # the shell strip stays hidden.
                window_property("editor_label", value=previous_label)
                log.execute(f"ReplaceWindow({target})")
            elif condition(f"Window.IsActive({host})"):
                log.execute("Action(Back)")

        # Only the outermost editor rebuilds; nested ones leave it to their parent.
        if not previous_editor:
            myWindow.runtime_manager.reload_state()
            if (
                myWindow.runtime_manager.runtime_state
                != myWindow._runtime_state_snapshot
            ):
                rebuilt = True
                written = _rebuild()
                manager.clear_override_strings(myWindow._runtime_state_snapshot)
    finally:
        # An editor still open over this one reads them, and ends them.
        editors = _open_editors()
        window_property(
            "open_editors", value=" ".join(e for e in editors if e != token)
        )
        if editors[-1:] == [token]:
            # active_editor_name goes last, as it reopens the host's onload gate.
            window_property(mapping_slot, value=previous_mapping)
            window_property("editor_label", value=previous_label)
            window_property("active_editor_name", value=previous_editor)
        if myWindow in _EDITORS:
            _EDITORS.remove(myWindow)
        myWindow.release()
        del myWindow

    # After the restores, as a host may have skipped its onload while the gate was shut.
    if rebuilt:
        if written or host and condition(f"Window.IsActive({host})"):
            _reload_skin()
        else:
            window_property("helper_reloading")


@action
def play_album(**kwargs: str) -> None:
    """
    Starts playback of an album by ID.

    :param id: Album ID.
    """
    if dbid := to_int(kwargs.get("id")):
        clear_playlists()
        json_call(
            "Player.Open",
            item={"albumid": dbid},
            options={"shuffled": False},
            parent="play_album",
        )


@action
def play_album_from_track(id: str, **kwargs: str) -> None:
    """
    Plays a song's album starting from that song, in disc and track order.

    :param id: Song ID.
    """
    songid = to_int(id)
    if not (
        song := library_details("song", songid, ["albumid"], "play_album_from_track")
    ):
        return

    # Sort by track is disc-aware: Kodi stores the track as (disc << 16) | track.
    songs = json_call(
        "AudioLibrary.GetSongs",
        properties=["file"],
        sort={"method": "track"},
        query_filter={"albumid": song["albumid"]},
        parent="play_album_from_track",
    )["result"].get("songs", [])
    # index() raises for a missing song before the speed dial is marked.
    position = [s["songid"] for s in songs].index(songid)
    mark_source(dial_entry("album", song["albumid"]))
    play_files(songs, position=position)


@action
def play_album_resume(
    id: str, album_days: str = "14", resume: str = "", close: str = "", **kwargs: str
) -> None:
    """
    Plays an album in disc and track order. A part-heard one first asks, as Kodi's
    video resume menu does, whether to pick up at its next track (album_progress).

    :param id: Album ID.
    :param album_days: How far back a song's play counts, as the progress bar's.
    :param resume: "true" picks up at the next track without asking.
    :param close: A dialog to close once it plays, as Kodi's own Play closes info.
    """
    from resources.lib.shared.progress import album_progress

    album_id = to_int(id)
    album = album_progress(album_id, to_int(album_days), "file")
    if not album.songs:
        return
    position = album.position
    if position and resume != "true":
        point = album.resume
        track = point["album_next_track"]
        label = (
            ADDON.getLocalizedString(32846) % (point["album_next_disc"], track)
            if "album_next_disc" in point
            else ADDON.getLocalizedString(32845) % track
        )
        # Kodi's resume menu (ChoosePlayOrResume): resume, then Play from beginning.
        choice = xbmcgui.Dialog().contextmenu([label, xbmc.getLocalizedString(12021)])
        if choice < 0:
            return
        if choice:
            position = 0
    if close:
        log.execute(f"Dialog.Close({close})")
    mark_source(dial_entry("album", album_id))
    play_files(album.songs, position=position)


@action
def play_item(type: str, id: str, **kwargs: str) -> None:
    """
    Plays one library video from where it was left, in place of what plays: Kodi
    makes it the video playlist's only item and stays full screen.

    :param type: movie, episode or musicvideo.
    :param id: Its library id.
    """
    json_call(
        "Player.Open",
        item={f"{type}id": int(id)},
        options={"resume": True},
        parent="play_item",
    )


# Unwatched, and not a special: Season 0 is extras, not the next episode.
_UNWATCHED = {"field": "playcount", "operator": "lessthan", "value": "1"}
_NO_SPECIALS = {"field": "season", "operator": "greaterthan", "value": "0"}
_LIBRARY_VIDEOS = {
    "movie": "VideoLibrary.GetMovies",
    "episode": "VideoLibrary.GetEpisodes",
}
# The played episodes resume_last looks through for a show with more to watch.
_PLAYED_EPISODES = 10


def _latest(type: str, rules: list[dict], limit: int = 1) -> list[dict]:
    """
    The library videos of a type meeting rules that were played last, latest first.

    :param type: movie or episode.
    :param rules: Filter rules, ANDed.
    :param limit: How many to ask for.
    :return: Item dicts with lastplayed and resume (an episode's show and number too).
    """
    from resources.lib.library.library import fetch_raw

    episode = (
        ["playcount", "tvshowid", "season", "episode"] if type == "episode" else []
    )
    found = fetch_raw(
        _LIBRARY_VIDEOS[type],
        type,
        rules,
        {"order": "descending", "method": "lastplayed"},
        "resume_last",
        limit=limit,
        properties=["lastplayed", "resume", *episode],
    )
    return [item for item in found if item["lastplayed"]]


@action
def resume_last(folders: str = "", folders_mode: str = "", **kwargs: str) -> None:
    """
    Carries on with the latest part-watched movie or episode, or the episode after the
    one played last: the newest that has more to watch. A playing video (no trailer)
    is brought back full screen instead.

    :param folders: Path fragments split on ";" the videos keep to.
    :param folders_mode: "hide" to leave the folders out instead.
    """
    # Kodi writes the play's lastplayed and resume point only once it stops; a
    # trailer isn't carried on with, but replaced.
    trailer = infolabel("Window(home).Property(trailer_file)")
    if condition("Player.HasVideo") and infolabel("Player.Filenameandpath") != trailer:
        log.execute("ActivateWindow(fullscreenvideo)")
        return
    from resources.lib.library.library import folder_rules

    rules = folder_rules(folders, folders_mode)
    inprogress = {"field": "inprogress", "operator": "true", "value": ""}
    # Each show's latest among the last few played, so a show watched to its end
    # leaves the next show's next episode in reach.
    played = _latest("episode", rules, _PLAYED_EPISODES)
    shows = {item["tvshowid"]: item for item in played[::-1]}.values()
    found = [
        *(("movie", item) for item in _latest("movie", [inprogress, *rules])),
        *(("episode", item) for item in shows),
        *(("episode", item) for item in _latest("episode", [inprogress, *rules])),
    ]
    # Newest first: a finished show's last episode gives way to the next newest.
    for type, item in sorted(found, key=lambda pair: pair[1]["lastplayed"])[::-1]:
        # An episode stopped early has no resume point and no play either.
        if type == "movie" or item["resume"]["position"] or not item["playcount"]:
            play_item(type, item[f"{type}id"])
            return
        if upcoming := _next_episode(item, rules):
            play_item(type, upcoming["episodeid"])
            return
    xbmcgui.Dialog().notification(
        ADDON.getLocalizedString(32000), ADDON.getLocalizedString(32253)
    )


def _next_episode(finished: dict, rules: list[dict]) -> dict | None:
    """
    The first unwatched episode after a finished one, else its show's first unwatched
    (one skipped earlier), specials left out: by episode, Kodi sorts by season first.

    :param finished: Episode dict with tvshowid, season and episode.
    :param rules: Further filter rules, ANDed.
    :return: Episode dict with episodeid, or None when none is left.
    """
    from resources.lib.library.library import fetch_raw

    season, number = str(finished["season"]), str(finished["episode"])
    later = {
        "or": [
            {"field": "season", "operator": "greaterthan", "value": season},
            {
                "and": [
                    {"field": "season", "operator": "is", "value": season},
                    {"field": "episode", "operator": "greaterthan", "value": number},
                ]
            },
        ]
    }
    for after in ([later], []):
        if found := fetch_raw(
            "VideoLibrary.GetEpisodes",
            "episode",
            [_UNWATCHED, _NO_SPECIALS, *after, *rules],
            {"order": "ascending", "method": "episode"},
            "resume_last",
            {"tvshowid": finished["tvshowid"]},
            limit=1,
            properties=["title"],
        ):
            return found[0]
    return None


@action
def play_random(
    type: str = "movie", folders: str = "", folders_mode: str = "", **kwargs: str
) -> None:
    """
    Plays a random unwatched library video; specials are left out.

    :param type: movie or episode.
    :param folders: Path fragments split on ";" the pick keeps to.
    :param folders_mode: "hide" to leave the folders out instead.
    """
    from resources.lib.library.library import fetch_raw, folder_rules

    found = fetch_raw(
        _LIBRARY_VIDEOS[type],
        type,
        [
            _UNWATCHED,
            *([_NO_SPECIALS] if type == "episode" else []),
            *folder_rules(folders, folders_mode),
        ],
        {"method": "random"},
        "play_random",
        limit=1,
        properties=["title"],
    )
    if found:
        play_item(type, found[0][f"{type}id"])
    else:
        xbmcgui.Dialog().notification(
            ADDON.getLocalizedString(32000), ADDON.getLocalizedString(32254)
        )


def _select_first(id: str, path: str) -> None:
    """
    Select a queue list's first song once its refetch lists the new queue, for up
    to 3 s: a refetch keeps the old selection by path, maybe a later song.

    :param id: Container id of the queue list.
    :param path: The new queue's first file.
    """
    monitor = xbmc.Monitor()
    for _ in range(30):
        if not condition(f"Container({id}).IsUpdating") and path == infolabel(
            f"Container({id}).ListItemAbsolute(0).FileNameAndPath"
        ):
            container_reset(id)
            return
        if monitor.waitForAbort(0.1):
            return


@action
def play_items(id: str, **kwargs: str) -> None:
    """
    Plays all media items in a container by index.

    :param id: Container ID.
    :param method: "from_here" or "shuffle" for behavior control.
    :param type: "music" or "video".
    :param select: Music: a queue list to select the first song in, once it shows.
    """
    method = kwargs.get("method", "")
    scope = "NoWrap" if method == "from_here" else "Absolute"
    prefix = f"Container({id}).ListItem{scope}"
    indices = range(to_int(infolabel(f"Container({id}).NumItems")))

    if kwargs.get("type", "") == "music":
        songs = []
        for i in indices:
            if url := infolabel(f"{prefix}({i}).FileNameAndPath"):
                # The playlist rail shows it (add_songs): Title, not the view mask.
                song = {"file": url, "label": infolabel(f"{prefix}({i}).Title")}
                if infolabel(f"{prefix}({i}).DBType") == "song" and (
                    (songid := to_int(infolabel(f"{prefix}({i}).DBID"))) > 0
                ):
                    song["songid"] = songid
                songs.append(song)
        play_files(songs, shuffled=method == "shuffle")
        if (select := kwargs.get("select")) and songs:
            _select_first(select, songs[0]["file"])
        return

    clear_playlists()
    items = []
    for i in indices:
        dbtype = infolabel(f"{prefix}({i}).DBType")
        dbid = to_int(infolabel(f"{prefix}({i}).DBID"))
        if dbid and dbtype in ("movie", "episode", "musicvideo"):
            items.append({f"{dbtype}id": dbid})
        elif url := infolabel(f"{prefix}({i}).FileNameAndPath"):
            items.append({"file": url})

    json_call(
        "Playlist.Add",
        item=items,
        params={"playlistid": 1},
        parent="play_items",
    )
    json_call(
        "Player.Open",
        item={"playlistid": 1, "position": 0},
        options={"shuffled": method == "shuffle"},
        parent="play_items",
    )


@action
def playlist_goto(position: str = "", index: str = "", **kwargs: str) -> None:
    """
    Plays the music queue from one of its songs, keeping the queue: a list's own
    click on a queue item plays the song on its own.

    :param position: The song's place in the queue, from 1 (Container.CurrentItem).
    :param index: The same from 0, instead of position (Property(playlistposition)).
    """
    json_call(
        "Player.GoTo",
        params={
            "playerid": 0,
            "to": to_int(index) if index else to_int(position) - 1,
        },
        parent="playlist_goto",
    )


@action
def queue_select(id: str, **kwargs: str) -> None:
    """
    Selects the playing song in a list of the queue's stretch (info=queue) in the
    topmost window, moving the stretch to it first if it has fallen behind.

    :param id: Container id of the list.
    """
    from resources.lib.shared.music_queue import follow, select_playing

    follow()
    select_playing(id, topmost_window_id())


@action
def play_trailer(trailer: str = "", **kwargs: str) -> None:
    """
    Request a trailer, stamped with its item so a stale start is parked. It waits for
    one still resolving; one already playing for the same item and window plays on.
    None starts under a modal or for an item focus has left.

    :param trailer: Player path or plugin URL to play.
    :param trailer_info: Optional info label to read the trailer from, else trailer.
    :param item: Item label captured skin-side; a start for another item is stale.
    :param item_info: Optional info label to read item from, with trailer_info only.
    :param focus_ids: Optional comma-separated control ids that must keep focus.
    :param viewport: Optional "WxH" trailer region; enables aspect zoom.
    :param source_prefix: Optional container id or infolabel prefix of the item.
    :param window: Optional name of the window or page the trailer plays in.
    :param fullscreen: "true" to take the trailer full screen as soon as it starts.
    :param measure: "true" to measure a YouTube trailer's bars for the viewport zoom.
    :param zoom: "ladder" to zoom by the skin's videowindow animations, not Kodi's.
    """
    item, window = kwargs.get("item", ""), kwargs.get("window", "")
    # Read as a pair, clear of RunScript and parser decoding; an empty read keeps both.
    unread = False
    if info := kwargs.get("trailer_info"):
        # Label first: a focus move between the reads gives an old label, found stale.
        label = infolabel(kwargs["item_info"]) if kwargs.get("item_info") else item
        if read := infolabel(info):
            trailer, item = read, label
        # Read empty: item is RunScript's parse, which may not equal the $ESCINFO stamp.
        unread = not read
    if not trailer:
        if unread:
            # Focus moved or a dialog opened before the read: the item may ask again.
            window_property("trailer_played_item")
        return
    if unread and kwargs.get("item_info") and not item:
        # A lone quote in the skin's token lost it; with no item, nothing is stale.
        window_property("trailer_played_item")
        return
    # A disabled plugin needs a press: Kodi offers to install its add-on over the view.
    url = urlsplit(trailer)
    if (
        url.scheme == "plugin"
        and not parse_bool(kwargs.get("fullscreen"))
        and not condition(f"System.AddonIsEnabled({url.netloc})")
    ):
        return
    if ("playing", trailer, item, window) == tuple(
        infolabel(f"Window(home).Property(trailer_{key})")
        for key in ("state", "request", "item", "window")
    ):
        # Landed after a quick away-and-back: the return's rest asks again.
        return
    if (window != "infoscreen" and condition(_MODAL_OPEN)) or is_stale(
        item, kwargs.get("source_prefix", ""), kwargs.get("focus_ids", "")
    ):
        # A dialog opened or focus moved on after the gate, while this script started:
        # unstamp the item so its next focus asks again.
        if unread or infolabel("Window(home).Property(trailer_played_item)") == item:
            window_property("trailer_played_item")
        return

    window_property("trailer_state", value="pending")
    window_property("trailer_request", value=trailer)
    window_property("trailer_viewport", value=kwargs.get("viewport", ""))
    window_property("trailer_zoom", value=kwargs.get("zoom", ""))
    window_property("trailer_zoom_coarse")
    window_property("trailer_zoom_fine")
    window_property("trailer_source", value=kwargs.get("source_prefix", ""))
    window_property("trailer_source_ar")
    window_property("trailer_matte_ar")
    window_property("trailer_content_ar")
    window_property("trailer_item", value=item)
    window_property("trailer_focus_ids", value=kwargs.get("focus_ids", ""))
    window_property("trailer_window", value=window)
    window_property("trailer_fullscreen", value=kwargs.get("fullscreen", ""))
    start_flight(trailer)
    if parse_bool(kwargs.get("measure")):
        from resources.lib.service.matte import measure

        # After the play request, so the stills' fetch never holds the trailer up.
        measure(trailer)


@action
def trailer_fullscreen(trailer: str = "", **kwargs: str) -> None:
    """
    Take a window's trailer full screen: at once while it plays there, else as
    soon as it starts, requesting it first when it isn't already on its way.

    :param trailer: Player path or plugin URL; the other params as play_trailer.
    :param window: Window the trailer plays in; required, or each press restarts it.
    """
    ours = infolabel("Window(home).Property(trailer_window)") == kwargs.get("window")
    state = infolabel("Window(home).Property(trailer_state)") if ours else ""
    if state == "playing":
        enter_fullscreen()
    elif state == "pending":
        window_property("trailer_fullscreen", value="true")
    else:
        play_trailer(trailer, **kwargs | {"fullscreen": "true"})


@action
def trailer_return(**kwargs: str) -> None:
    """
    Full screen has closed on the info dialog's trailer: reopen that dialog,
    which takes a still-playing trailer back into its tab. With none to reopen,
    end the hop and stop the trailer.
    """
    key = infolabel("Window(home).Property(trailer_return)")
    window_property("trailer_return")
    playing = infolabel("Window(home).Property(trailer_state)") == "fullscreen"
    if not (item := _info_item(key)):
        window_property("info_hop")
        if playing:
            log.execute("PlayerControl(Stop)")
        return
    if playing:
        TrailerZoomController().apply_zoom_if_needed()
    _show_info(item, key)


@action
def focus(target: str, **kwargs: str) -> None:
    """
    Focuses a control, retrying until focus lands or a timeout expires.
    Optionally first moves a container's selection to the item whose
    property matches a value, probed live by absolute position.

    :param target: Control ID to focus.
    :param select_container: Container whose selection to move first.
    :param select_property: Item property to match in the container.
    :param select_value: Property value identifying the item.
    :param from: Control focused at the call: nothing moves once focus has left it.
    :param timeout: Retry window in milliseconds, defaults to 500.
    """
    container = kwargs.get("select_container")
    prop = kwargs.get("select_property")
    value = kwargs.get("select_value")
    position = None
    if container and prop and value:
        position = container_position(container, f"Property({prop})", value)
        if position is None:
            log.debug(f"focus → no item with {prop}={value} in {container}")
            return
    # A script starts, or a ring queues, after the press: a late call moves nothing.
    source = kwargs.get("from")
    if source and not condition(f"Control.HasFocus({source})"):
        log.debug(f"focus → {source} no longer has focus")
        return
    if position is not None:
        # Waited for, so the check below sees a select that focused the target.
        log.execute(f"SetFocus({container},{position},absolute)", wait=True)
    monitor = xbmc.Monitor()
    remaining = max(to_int(kwargs.get("timeout", "500"), 500) // 20, 1)
    while remaining:
        if condition(f"Control.HasFocus({target})"):
            break
        log.execute(f"SetFocus({target})")
        if monitor.waitForAbort(0.02):
            return
        remaining -= 1
    # Rows above may show or hide meanwhile: reselect unfocused so a key's row stands.
    if position is None:
        return
    if infolabel(f"Container({container}).ListItem.Property({prop})") == value:
        return
    moved = container_position(container, f"Property({prop})", value)
    # Moved elsewhere: a key moved the selection.
    if moved not in (None, position):
        window = xbmcgui.Window(topmost_window_id())
        window.getControl(int(container)).selectItem(moved)


def _info_item(key: str) -> xbmcgui.ListItem | None:
    """
    Build the ListItem Dialog().info() resolves to the library item a trail key
    names. Seasons are left out: Python can't set a tag's show or season id.

    :param key: "dbtype:dbid".
    :return: ListItem, or None for another type or an item not in the library.
    """
    dbtype, _, dbid = key.partition(":")
    dbid = to_int(dbid)
    if dbtype in ("album", "artist"):
        item = xbmcgui.ListItem(path=f"musicdb://{dbtype}s/{dbid}/")
        item.setIsFolder(True)
        item.getMusicInfoTag().setDbId(dbid, dbtype)
        return item
    if dbtype == "season" or dbtype not in DETAILS:
        return None
    properties = ["title", "plot" if dbtype == "set" else "file"]
    if not (found := library_details(dbtype, dbid, properties, "info")):
        return None
    if dbtype == "song":
        item = xbmcgui.ListItem(found["title"], path=found["file"])
        item.getMusicInfoTag().setDbId(dbid, dbtype)
        return item
    # Kodi reads videos by dbid and music videos by file; a set shows this tag as built.
    path = f"videodb://movies/sets/{dbid}/" if dbtype == "set" else found["file"]
    item = xbmcgui.ListItem(found["title"], path=path)
    item.setIsFolder(dbtype in ("set", "tvshow"))
    tag = item.getVideoInfoTag()
    tag.setDbId(dbid)
    tag.setMediaType(dbtype)
    tag.setTitle(found["title"])
    if dbtype == "set":
        tag.setPlot(found["plot"])
        tag.setSetId(dbid)
    return item


def _show_info(item: xbmcgui.ListItem | None, key: str = "") -> None:
    """
    Force-close the open info dialogs, then show info for item (None only closes).
    Dialog().info() blocks until that dialog closes; if Kodi never opened it,
    the hop ends here.

    :param item: ListItem from _info_item, or None.
    :param key: The item's trail key, which the dialog's onload records.
    """
    # Read first: a read waits out a frame, which would show the window under.
    shown = [d for d in INFO_DIALOGS if condition(f"Window.IsVisible({d})")]
    stamp = infolabel("Window(home).Property(info_stamp)")
    for dialog in shown:
        log.execute(f"Dialog.Close({dialog},true)", wait=True)
    if item:
        xbmcgui.Dialog().info(item)
        # No onload set a new stamp (or, with none, recorded the key): Kodi declined.
        if after := infolabel("Window(home).Property(info_stamp)"):
            declined = after == stamp
        else:
            declined = infolabel("Window(home).Property(info_current)") != key
        if declined:
            window_property("info_hop")


@action
def info(dbtype: str, dbid: str, **kwargs: str) -> None:
    """
    Replace the open info dialog with a library item's info (an infoscreen hop).
    The skin handles the dialog's own item; a call for it anyway, or for an item
    that can't be opened, clears info_hop and leaves the dialog open.

    :param dbtype: Library media type (not season).
    :param dbid: Library id.
    """
    key = f"{dbtype}:{dbid}"
    if key != infolabel("Window(home).Property(info_current)") and (
        item := _info_item(key)
    ):
        _show_info(item, key)
        return
    window_property("info_hop")


@action
def info_swap(key: str, **kwargs: str) -> None:
    """
    Kodi's own Information swapped the dialog's item with no onload (metadata
    caught it): reopen on it as a hop, or on the last item if it can't be opened.

    :param key: The swapped-in item's "dbtype:dbid".
    """
    if not (item := _info_item(key)):
        key = infolabel("Window(home).Property(info_current)")
        item = _info_item(key)
        window_property("info_hop", value="back" if item else False)
    _show_info(item, key)


@action
def info_back(**kwargs: str) -> None:
    """
    Pop the infoscreen trail to its newest openable item and show it. With none,
    clear info_hop and close, so the dialog's unload clears the trail.
    """
    current = infolabel("Window(home).Property(info_current)")
    trail = infolabel("Window(home).Property(info_trail)").split("|")
    page = ""
    for i, key in enumerate(trail):
        if key.startswith("@"):
            page = key[1:]
        elif key != current and (item := _info_item(key)):
            window_property("info_trail", "|".join(trail[i + 1 :]))
            window_property("info_page", page)
            _show_info(item, key)
            return
        else:
            page = ""
    window_property("info_hop")
    _show_info(None)


# Per library_open type: its window, its title listing and the xsp field for its name.
_TITLE_LISTINGS = {
    "movie": ("Videos", "videodb://movies/titles/", "title"),
    "tvshow": ("Videos", "videodb://tvshows/titles/", "title"),
    "musicvideo": ("Videos", "videodb://musicvideos/titles/", "title"),
    "album": ("Music", "musicdb://albums/", "album"),
}
# Home property set while a library_open runs.
_LIBRARY_OPENING = "helper_library_opening"


@action
def library_open(dbtype: str, dbid: str, **kwargs: str) -> None:
    """
    Open a library title's own listing, matched by name and year (an album's by name
    and artists) in an xsp the helper encodes, so "&" or "+" can't break it; reuses
    the open window.

    :param dbtype: movie, tvshow, musicvideo or album.
    :param dbid: Library id.
    :param focus: Control to focus once the listing has loaded.
    :param onfound: Builtins, separated by |, run once the title is found.
    :param onmissing: Builtins, separated by |, run when the lookup finds nothing.
    :param replace: true to replace the open window's history with the listing.
    """
    home_window = home()
    # A second press during the lookup would open a second listing.
    if home_window.getProperty(_LIBRARY_OPENING):
        return
    home_window.setProperty(_LIBRARY_OPENING, "true")
    try:
        window, listing, field = _TITLE_LISTINGS[dbtype]
        album = dbtype == "album"
        dialog = xbmcgui.getCurrentWindowDialogId()
        found = library_details(
            dbtype,
            to_int(dbid),
            ["title", "artist" if album else "year"],
            "library_open",
        )
        # Back (still topmost while it fades out) or another dialog cancels the open.
        if xbmcgui.getCurrentWindowDialogId() != dialog or not condition(
            f"Window.IsActive({dialog})"
        ):
            return
        if not found:
            for builtin in filter(None, kwargs.get("onmissing", "").split("|")):
                log.execute(builtin)
            return
        rules = [{"field": field, "operator": "is", "value": [found["title"]]}]
        # An album's year can come from a date its rule skips, so its album artists
        # narrow it by name; [Missing Tag] reads "", which no rule can match.
        if album:
            rules += [
                {"field": "albumartist", "operator": "is", "value": [artist]}
                for artist in found["artist"]
                if artist
            ]
        # Year 0 is no date, which Kodi's year rule can miss (NULL never equals 0).
        elif found["year"]:
            rules.append(
                {"field": "year", "operator": "is", "value": [f"{found['year']}"]}
            )
        path = xsp_path(
            listing,
            rules,
            order={"direction": "ascending", "ignorefolders": 0, "method": "sorttitle"},
            type=f"{dbtype}s",
        )
        if onfound := kwargs.get("onfound"):
            for builtin in onfound.split("|"):
                log.execute(builtin)
        # Kodi refuses ActivateWindow while a modal dialog is open (GUIWindowManager).
        log.execute("Dialog.Close(all,true)")
        if condition(f"Window.IsVisible({window})"):
            replace = ",replace" if kwargs.get("replace") == "true" else ""
            log.execute(f"Container.Update({path}{replace})", wait=True)
        else:
            log.execute(f"ActivateWindow({window},{path})", wait=True)
        if focus := kwargs.get("focus"):
            log.execute(f"SetFocus({focus})")
    finally:
        home_window.clearProperty(_LIBRARY_OPENING)


# Broadcast fields the smart select reads besides label and title (masked if locked).
_SMART_SELECT = ["clientid", "isactive", "hastimer", "hasreminder", "hastimerrule"]


def _broadcast(id: str) -> dict:
    """
    A programme's label, client, on-air and timer state, by broadcastid.

    :param id: The programme's broadcastid.
    :return: PVR.GetBroadcastDetails' broadcastdetails.
    """
    return (
        json_call(
            "PVR.GetBroadcastDetails",
            properties=_SMART_SELECT,
            params={"broadcastid": int(id)},
            parent="pvr_smart_select",
        )
        .get("result", {})
        .get("broadcastdetails", {})
    )


def _can_record(clientid: int) -> bool:
    """
    Whether a programme's PVR client records, as CPVRChannel::CanRecord asks:
    it supports recordings and timers.

    :param clientid: The programme's PVR client id.
    :return: True when the client records.
    """
    clients = json_call("PVR.GetClients", parent="pvr_smart_select")
    return any(
        client["clientid"] == clientid
        and client["supportsrecordings"]
        and client["supportstimers"]
        for client in clients.get("result", {}).get("clients", [])
    )


def _delete_timer(id: str, broadcast: dict) -> bool:
    """
    Delete a programme's timer. One a rule made asks first, as Kodi's
    ConfirmDeleteTimer: only this timer, or the rule and all it scheduled.

    :param id: The programme's broadcastid.
    :param broadcast: Its _broadcast details.
    :return: True when Kodi deleted it.
    """
    text = xbmc.getLocalizedString
    rule = False
    if broadcast["hastimerrule"]:
        choice = xbmcgui.Dialog().yesnocustom(
            text(122), f"{text(840)}\n\n{broadcast['label']}", "", text(841), text(593)
        )
        if choice < 0:
            return False
        rule = choice == 1
    result = json_call(
        "PVR.ToggleTimer",
        params={"broadcastid": int(id), "timerrule": rule},
        parent="pvr_smart_select",
    )
    if result.get("result") == "OK":
        return True
    xbmcgui.Dialog().ok(text(257), text(19110))
    return False


def _await_timer(id: str, wanted: bool) -> None:
    """
    Wait up to 10 s for Kodi's timers to show a change: a backend's timer reaches
    them only when the client next updates them.

    :param id: The programme's broadcastid.
    :param wanted: Whether the programme should now have a timer.
    """
    monitor = xbmc.Monitor()
    for _ in range(50):
        if _broadcast(id)["hastimer"] == wanted or monitor.waitForAbort(0.2):
            return


def _switch(switch: str, when: str, channelid: str) -> None:
    """
    Switch to the programme's channel: the skin's builtins while its list still
    shows that channel, else Player.Open, which plays it (PlayerOperations.cpp).

    :param switch: Pipe-separated builtins.
    :param when: Condition for the builtins.
    :param channelid: The channel, for Player.Open.
    """
    if condition(when):
        for builtin in switch.split("|"):
            log.execute(builtin)
        return
    json_call(
        "Player.Open", item={"channelid": int(channelid)}, parent="pvr_smart_select"
    )


@action
def pvr_smart_select(
    id: str,
    switch: str,
    channelid: str,
    when: str = "true",
    stamp: str = "",
    busy: str = "",
    window_id: str = "10000",
    **kwargs: str,
) -> None:
    """
    Kodi's guide "Smart select" for a later programme: record (set a reminder where
    the channel can't record) or switch; one on air by now switches. Kodi edits an
    existing timer, which JSON-RPC can't, so then: delete it or switch.

    :param id: The programme's broadcastid.
    :param switch: Pipe-separated builtins that switch to its channel.
    :param channelid: Its channel, which Switch plays when when is false.
    :param when: Condition for the switch builtins (the skin's list still on it).
    :param stamp: Window property set afresh once Kodi's timers show a change.
    :param busy: Window property the skin set for this run, cleared as it ends.
    :param window_id: The window holding stamp and busy.
    """
    text = xbmc.getLocalizedString
    window = to_int(window_id, HOME_WINDOW)
    try:
        broadcast = _broadcast(id)
        if broadcast["isactive"]:
            _switch(switch, when, channelid)
            return
        has_timer = broadcast["hastimer"]
        record = not has_timer and _can_record(broadcast["clientid"])
        if has_timer:
            message, other = 19034, (827 if broadcast["hasreminder"] else 19060)
        else:
            message, other = (19302, 264) if record else (19344, 826)
        choice = xbmcgui.Dialog().yesnocustom(
            text(19096), text(message), "", text(other), text(19165)
        )
        if choice == 1:
            _switch(switch, when, channelid)
            return
        if choice != 0:
            return
        if has_timer:
            changed = _delete_timer(id, broadcast)
        else:
            result = json_call(
                "PVR.AddTimer",
                params={"broadcastid": int(id), "reminder": not record},
                parent="pvr_smart_select",
            )
            changed = result.get("result") == "OK"
        if changed and stamp:
            _await_timer(id, not has_timer)
            window_property(stamp, str(time.time()), window)
    finally:
        if busy:
            window_property(busy, window_id=window)


@action
def pvr_manager_back(focus: str, busy: str, **kwargs: str) -> None:
    """
    Kodi's channel manager question for Back with unsaved edits, which Kodi discards:
    Yes clicks OK (4, save and close), No Cancel (6), Back refocuses what it left.
    The answer is dropped if the manager is no longer the topmost dialog.

    :param focus: The control Back left.
    :param busy: Property the skin set on the manager for this run, cleared as it ends.
    """
    text = xbmc.getLocalizedString
    try:
        choice = xbmcgui.Dialog().yesnocustom(
            text(20052), f"{text(19212)}\n{text(20103)}", ""
        )
        if condition("Window.IsModalDialogTopmost(pvrchannelmanager)"):
            log.execute(
                {-1: f"SetFocus({focus})", 0: "SendClick(6)", 1: "SendClick(4)"}[choice]
            )
    finally:
        window_property(busy, window_id=PVR_CHANNEL_MANAGER)


@action
def mark_album(id: str = "", played: str = "", **kwargs: str) -> None:
    """
    Marks every song on an album played (a play count of at least 1, last played
    now) or unplayed (play count 0); the service then has its bar served again.

    :param id: Album ID (defaults to ListItem.DBID).
    :param played: "true" marks it played; anything else, unplayed.
    """
    album = to_int(id or infolabel("ListItem.DBID"))
    response = json_call(
        "AudioLibrary.GetSongs",
        params={"filter": {"albumid": album}, "properties": ["playcount"]},
        parent="mark_album",
    )
    mark = played == "true"
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    for song in response.get("result", {}).get("songs", []):
        details = (
            {"playcount": max(song["playcount"], 1), "lastplayed": now}
            if mark
            else {"playcount": 0}
        )
        json_call(
            "AudioLibrary.SetSongDetails",
            params={"songid": song["songid"], **details},
            parent="mark_album",
        )
    window_property("album_played", value=str(album) if mark else "")
    window_property("album_unplayed", value="" if mark else str(album))
    # Either way the album is no longer part-heard.
    window_property("album_resume")


@action
def stop_rewatch(id: str = "", **kwargs: str) -> None:
    """
    Stop rewatch: the focused show's or season's rewatch hides on this device until
    a later play, by a mark on its show (rewatch_show, which the progress serve
    published); then the service serves the bar again. Nothing goes to the library.

    :param id: The item's DBID, as context.py passes it: only the serve's (rewatch).
    """
    from resources.lib.shared import notices, progress

    if id != home().getProperty("rewatch"):
        return
    progress.stop_rewatch(to_int(home().getProperty("rewatch_show")))
    # Cleared so the menu item hides at once.
    window_property("rewatch")
    window_property("rewatch_show")
    json_call(
        "JSONRPC.NotifyAll",
        params={"sender": log.ADDON_ID, "message": notices.REWATCH_STOPPED},
        parent="stop_rewatch",
    )


@action
def rate_song(id: str = "", rating: str = "", **kwargs: str) -> None:
    """
    Sets a song's user rating; Kodi updates the playing song's tag itself. Then
    bumps liked_songs_version, which liked songs lists carry in their URL, since
    an empty list ignores the library's own update announcement.

    :param id: Song ID (defaults to ListItem.DBID).
    :param rating: 0-10, 0 clears it (defaults to Skin.String(like_threshold)).
    """
    json_call(
        "AudioLibrary.SetSongDetails",
        params={
            "songid": to_int(id or infolabel("ListItem.DBID")),
            "userrating": to_int(rating or infolabel("Skin.String(like_threshold)")),
        },
        parent="rate_song",
    )
    window_property("liked_songs_version", value=str(time.time_ns()))


@action
def refresh_cached(id: str, type: str, **kwargs: str) -> None:
    """
    Mark one library item's saved web answers stale and forget its processed art and
    cached images, then refresh the list, so each is made again when next shown.

    :param id: The item's library id.
    :param type: Its DBType.
    """
    from resources.lib.script.library import refresh_cached as refresh

    changed = refresh(type, int(id))
    xbmc.executebuiltin("Container.Refresh")
    xbmcgui.Dialog().notification(
        ADDON.getLocalizedString(32835),
        ADDON.getLocalizedString(32231 if changed else 32232),
    )


@action
def remove_broken_art(**kwargs: str) -> None:
    """
    Check every art link of artists, albums, films, sets, shows and seasons, then,
    after a yes/no on what was found, remove the dead ones.
    """
    from resources.lib.script.library import CHECKED, broken_urls, library_art, online

    heading = ADDON.getLocalizedString(32027)
    if not online():
        xbmcgui.Dialog().notification(heading, ADDON.getLocalizedString(32220))
        return
    progress = xbmcgui.DialogProgress()
    progress.create(heading, ADDON.getLocalizedString(32224))
    items = [
        (kind, item_id, label, art)
        # Shows before seasons, as a show's save rewrites its seasons' art as it was.
        for kind in ("artists", "albums", "movies", "sets", "tvshows", "seasons")
        for item_id, label, art in library_art(kind, CHECKED.get(kind))
    ]
    urls = {url for *_, art in items for url in art.values()}
    checking = ADDON.getLocalizedString(32225) % len(urls)

    monitor = xbmc.Monitor()

    def report(done: int) -> bool:
        progress.update(100 * done // len(urls), checking)
        return progress.iscanceled() or monitor.abortRequested()

    result = broken_urls(urls, report)
    cancelled = progress.iscanceled() or monitor.abortRequested()
    progress.close()
    # Cancelled, or offline after the check.
    if result is None:
        if not cancelled:
            xbmcgui.Dialog().notification(heading, ADDON.getLocalizedString(32220))
        return
    broken, dead_hosts, skipped = result
    if skipped:
        log.info(
            f"remove_broken_art: {skipped} links skipped, their server didn't answer"
        )

    def targets_for(wanted: set[str]) -> list[tuple[str, int, str, list[str]]]:
        return [
            (kind, item_id, label, [art for art, url in arts.items() if url in wanted])
            for kind, item_id, label, arts in items
            if not wanted.isdisjoint(arts.values())
        ]

    note = f" {ADDON.getLocalizedString(32228) % skipped}" if skipped else ""

    def with_skipped(message: str) -> str:
        return message + note

    # A name this device alone can't resolve isn't gone, so ask.
    if dead_hosts:
        hosts = sorted(set(dead_hosts.values()))
        named = ", ".join(hosts[:5]) + (" …" if len(hosts) > 5 else "")
        slots = sum(len(art) for *_, art in targets_for(set(dead_hosts)))
        if xbmcgui.Dialog().yesno(
            heading, ADDON.getLocalizedString(32227) % (named, slots)
        ):
            broken.update(dead_hosts)
    if not (targets := targets_for(broken)):
        message = with_skipped(ADDON.getLocalizedString(32229 if dead_hosts else 32219))
        xbmcgui.Dialog().notification(heading, message)
        return
    count = sum(len(art_types) for *_, art_types in targets)
    message = ADDON.getLocalizedString(32218) % (count, len(targets), note)
    if not xbmcgui.Dialog().yesno(heading, message):
        return
    for kind, _, label, art_types in targets:
        log.info(f"remove_broken_art: {kind} {label}: {', '.join(art_types)}")
    _remove_art(heading, targets)
    message = with_skipped(ADDON.getLocalizedString(32221) % count)
    xbmcgui.Dialog().notification(heading, message)


@action
def roll_seed(
    prop: str,
    window_id: int | str = HOME_WINDOW,
    genres: str = "",
    min_items: str = "10",
    folders: str = "",
    folders_mode: str = "",
    folders_rule: str = "",
    **kwargs: str,
) -> None:
    """
    Set a fresh random seed into the named window property. genres= then writes each
    type's picks in that seed's genre order as random_genre_{type}_{slot}, then its
    _options: a videodb:// path's xsp=…&seed=… for the genre, in one write.

    :param prop: Window property name to write the seed into.
    :param window_id: ID of the Kodi window, defaults to 10000 for home.
    :param genres: Picks per video type, type:count joined by | (movie:2|tvshow:1).
    :param min_items: Fewest items a genre must hold to be picked.
    :param folders: Path fragments split on ";" the picks and paths keep to.
    :param folders_mode: "hide" to leave the folders out instead.
    :param folders_rule: Skin string to keep the folders' URL-encoded xsp rule in.
    """
    if not prop:
        log.debug("roll_seed → 'prop' kwarg is required")
        return
    seed = str(random.randrange(2**31))
    window_id = to_int(window_id, HOME_WINDOW)
    window_property(prop, value=seed, window_id=window_id)
    if not (genres or folders_rule):
        return
    from resources.lib.library.library import folder_rules

    rules = folder_rules(folders, folders_mode)
    if folders_rule:
        rule = quote(json.dumps(rules[0]), safe="") if rules else ""
        # A write saves the skin's settings, so only a changed rule is written.
        if rule != infolabel(f"Skin.String({folders_rule})"):
            skin_string(folders_rule, rule)
    if not genres:
        return
    for name, value in _genre_picks(genres, to_int(min_items, 10), seed, rules).items():
        window_property(name, value=value, window_id=window_id)


def _genre_picks(
    genres: str, least: int, seed: str, rules: list[dict]
) -> dict[str, str]:
    """
    roll_seed's genre properties: each type's slots in the seed's genre order, which
    starts again from its first genre when fewer genres hold least items than slots.
    """
    from resources.lib.library.library import seeded_genres, video_genre_sizes
    from resources.lib.plugin.areas.base import _VIDEO_METHODS

    picks = {}
    for pair in genres.split("|"):
        media_type, _, count = pair.partition(":")
        if media_type not in ("movie", "tvshow"):
            log.warning(f"roll_seed → genres: skipped {pair!r}, not movie or tvshow")
            continue
        if not (slots := to_int(count)):
            continue
        method = f"VideoLibrary.Get{_VIDEO_METHODS[media_type]}s"
        sizes = video_genre_sizes(method, media_type, "roll_seed", rules)
        order = seeded_genres(sizes, least, seed, media_type)
        for slot in range(slots):
            genre = order[slot % len(order)] if order else ""
            name = f"random_genre_{media_type}_{slot}"
            # Name first: items fetched with the new seed then have their label.
            picks[name] = genre
            # With no genre, "" matches nothing, so the rail empties.
            rule = {"field": "genre", "operator": "is", "value": [genre]}
            xsp = json.dumps(
                {"rules": {"and": [rule, *rules]}, "type": f"{media_type}s"}
            )
            picks[f"{name}_options"] = f"xsp={quote(xsp, safe='')}&seed={seed}"
    return picks


@action
def seed_keyboard_layout(layout: str | None = None, **kwargs: str) -> None:
    """
    Reseed the keyboard mapping from a Kodi keyboardlayout, chosen via dialog
    when not passed; the dialog marks every layout giving the keys seeded now.
    The editor's close-time snapshot comparison handles rebuild and reload.

    :param layout: Kodi layout identifier; prompts with a picker when absent.
    """
    from resources.lib.builders.runtime import RuntimeStateManager
    from resources.lib.shared.keyboard import (
        keyboard_layout_trees,
        layout_characters,
        usable_layouts,
    )

    trees = keyboard_layout_trees()
    manager = RuntimeStateManager.from_templates()
    if layout is None:
        choices = [
            f"{element.get('language')} {element.get('layout')}"
            for _, tree in sorted(trees.items())
            for element in usable_layouts(tree)
        ]
        seeded = [
            manager.resolved_entry("keyboard", i).get("value")
            for i, _ in manager.live_rows("keyboard")
        ]
        items = [xbmcgui.ListItem(choice) for choice in choices]
        for item, choice in zip(items, choices):
            item.select(layout_characters(choice, trees) == seeded)
        picked = xbmcgui.Dialog().select(ADDON.getLocalizedString(32400), items)
        if picked < 0:
            return
        layout = choices[picked]

    manager.reseed_entries("keyboard", layout_characters(layout, trees))


@action
def set_edit(id: str, **kwargs: str) -> None:
    """
    Focuses a Kodi edit control and sets its text via Input.SendText.

    :param id: Control ID to write to.
    :param return_id: Optional control to refocus after the write.
    :param text: Text payload for set/append modes.
    :param mode: set (default) | append | backspace | space | clear.
    """
    mode = kwargs.get("mode", "set")
    text = str(kwargs.get("text", ""))
    current = infolabel(f"Control.GetLabel({id}).index(1)")
    if mode == "append":
        text = current + text
    elif mode == "backspace":
        text = current[:-1]
    elif mode == "space":
        text = current + " "
    elif mode == "clear":
        text = ""
    log.execute(f"SetFocus({id})", wait=True)
    json_call("Input.SendText", params={"text": text, "done": True}, parent="set_edit")
    return_id = kwargs.get("return_id")
    if return_id:
        log.execute(f"SetFocus({return_id})", wait=True)


@action
def search_backspace(**kwargs: str) -> None:
    """
    Rewrite search_query from search_log, the on-screen keys' record (← a delete),
    on Kodi's main thread between clicks, until the log is unchanged after the
    write: keys pressed meanwhile and runs in any order end on the log's text.

    :param hold: A Home property kept equal to the query, at each write it equals.
    :param hold_while: A Kodi condition hold also needs at that write.
    :param ring: A served ring to send once it is written (serve.md), with no is.
    """
    hold, hold_while = kwargs.get("hold"), kwargs.get("hold_while")
    keys = None
    while (logged := home().getProperty("search_log")) != keys:
        keys = logged
        _write_query(reduce(_key, keys, ""), hold, hold_while)
    _ring_search(kwargs.get("ring"))


@action
def search_next(**kwargs: str) -> None:
    """
    Write what is likeliest to follow search_query into Home properties <prefix>.1 to
    <prefix>.<slots> (<prefix>.N.label its letter: after a whole word the value starts
    with a space), then move the focus onto them if the skin asks.

    :param prefix: Property name stem.
    :param slots: How many properties to write.
    :param focus: Optional control to focus at its first item, when any is written.
    :param fallback: Optional control to focus instead when none is.
    :param if: A Kodi condition either focus move needs, such as the cursor's place.
    """
    from resources.lib.shared.find import next_keys

    prefix, slots = kwargs["prefix"], to_int(kwargs["slots"])
    keys = next_keys(home().getProperty("search_query"), slots)
    for slot, key in enumerate(keys + [""] * (slots - len(keys)), 1):
        window_property(f"{prefix}.{slot}", value=key)
        window_property(f"{prefix}.{slot}.label", value=key.strip())
    target = kwargs.get("focus" if keys else "fallback")
    if target and (not (test := kwargs.get("if")) or condition(test)):
        xbmc.executebuiltin(f"SetFocus({target}{',0,absolute' if keys else ''})")


@action
def search_speak(**kwargs: str) -> None:
    """
    Search by voice (Android): Kodi's keyboard opens listening, and what it hears
    replaces search_query and search_log. Not heard, it stays open to type in.

    :param heading: The keyboard's heading.
    :param ring: A served ring to send once it is written (serve.md), with no is.
    :param prefix: With slots, search_next's, run once the query is written.
    """
    from threading import Thread

    keyboard = xbmc.Keyboard("", kwargs.get("heading", ""))
    Thread(target=_listen, daemon=True).start()
    keyboard.doModal()
    # These would end or change the query in a library path.
    text = re.sub(r'[\s&+%|?#"\\]+', " ", keyboard.getText()).strip(" .").lower()
    if not text:
        return
    home().setProperty("search_log", text)
    _write_query(text, None, None)
    _ring_search(kwargs.get("ring"))
    if "prefix" in kwargs:
        search_next(prefix=kwargs["prefix"], slots=kwargs["slots"])


def _listen() -> None:
    """
    Start speech-to-text once Kodi's keyboard is up, and accept what it hears: the text
    lands whole, where the first typed key is one character, which ends the watch.
    """
    monitor, shown = xbmc.Monitor(), "Window.IsActive(virtualkeyboard)"
    for _ in range(40):
        if condition(shown) or monitor.waitForAbort(0.05):
            break
    xbmc.executebuiltin("Action(VoiceRecognizer)")
    while condition(shown) and not monitor.waitForAbort(0.1):
        if text := infolabel("Control.GetLabel(312).index(1)"):
            if len(text) > 1:
                xbmc.executebuiltin("Action(Enter)")
            return


def _key(text: str, key: str) -> str:
    """
    Apply one search_log entry: ← deletes the last character, anything else appends.

    :param text: Query so far.
    :param key: One log character.
    :return: The query after the key.
    """
    return text[:-1] if key == "←" else text + key


@action
def set_search_query(id: str, **kwargs: str) -> None:
    """
    Mirror an edit control's text into the search_query property, encoded for the
    search rails' paths, until the edit is unchanged (or covered) after the write:
    runs in any order end on its text. Keyboard mode's writer; the keys write raw.

    :param id: Edit control id to read.
    :param min_length: Minimum characters before the query is published.
    :param hold: A Home property kept equal to the query, if it equals it now.
    :param hold_while: A Kodi condition hold also needs.
    :param ring: A served ring to send once it is published (serve.md), with no is.
    """
    label = f"Control.GetLabel({id}).index(1)"
    min_length, hold = to_int(kwargs.get("min_length"), 3), kwargs.get("hold")
    text = infolabel(label)
    while True:
        _write_query(_encode_query(text, min_length), hold, kwargs.get("hold_while"))
        typed = infolabel(label)
        # Python reads the topmost modal dialog's controls first: under one, or once
        # the edit's window has gone, the read is not the edit's.
        if typed == text or not condition(f"Control.IsVisible({id})"):
            break
        text = typed
    _ring_search(kwargs.get("ring"))


def _encode_query(text: str, min_length: int) -> str:
    """
    Text JSON-escaped and URL-encoded, so `&`, `+` and `%` survive a library
    path's xsp option; empty below min_length.

    :param text: Query text.
    :param min_length: Minimum characters before the query is published.
    :return: The query as search_query holds it.
    """
    return quote(json.dumps(text)[1:-1]) if len(text) >= min_length else ""


def _write_query(query: str, hold: str | None, hold_while: str | None) -> None:
    """
    Write search_query on Kodi's main thread, and hold's property with it when
    that equals search_query at this moment and hold_while, if given, is true.

    :param query: The query, as search_query should hold it.
    :param hold: A Home property kept equal to the query, or None.
    :param hold_while: A Kodi condition hold also needs, or None.
    """
    held = f"SetProperty({hold},{paramify(query)},home)"
    written = f"SetProperty(search_query,{paramify(query)},home)"
    holds = (
        hold
        and home().getProperty(hold) == home().getProperty("search_query")
        and (not hold_while or condition(hold_while))
    )
    log.log(f"Search query: {held}, {written}" if holds else f"Search query: {written}")
    if holds:
        # Queued back to back, they almost always run in one frame; two setProperty
        # calls each take the GUI lock, so a frame can fall between them.
        xbmc.executebuiltin(held)
    xbmc.executebuiltin(written, True)


def _ring_search(message: str | None) -> None:
    """
    The results change under the keys or the edit: the skin's served ring, if it
    passed one, once the rails' paths have the new query (their probes wait meanwhile).

    :param message: The ring, serve?…, with no is; None for none.
    """
    if message:
        from resources.lib.service.serve import ring

        ring(message)


def _year_rule(year: str) -> dict:
    """
    Smart playlist rule for one year's songs.

    :param year: Year, as a string.
    :return: Smart playlist rule for songs from that year.
    """
    return {"field": "year", "operator": "is", "value": year}


def _mix_seed(type: str, dbid: int) -> dict | None:
    """
    The song a mix starts from: the song itself, or one of the album's (or the
    artist's own albums', else their credits', albumartist the artist so it counts for
    them) ten most played, those heard lately left out while any remain.

    :param type: song, album or artist.
    :param dbid: Library ID of the item.
    :return: Song dict (file, artist, artistid, albumartist, genre), or None.
    """
    from resources.lib.shared.mix import heard

    properties = ["file", "artist", "artistid", "albumartist", "genre"]
    if type == "song":
        return library_details("song", dbid, properties, "start_mix")
    # An artist's own songs, not guest spots on others' albums, while they have any.
    if type == "artist":
        from resources.lib.library.music import artist_identity

        if not (identity := artist_identity(dbid, "start_mix")):
            return None
        name = identity[0]
        own = {"field": "albumartist", "operator": "is", "value": name}
        # Else any song they're credited on, counted for them, not its album's lead.
        filters = ((own, {}), ({"artistid": dbid}, {"albumartist": [name]}))
    else:
        filters = (({"albumid": dbid}, {}),)
    for query_filter, credited in filters:
        # Ten, as Kodi breaks play-count ties by track: five repeat closing tracks.
        if top := json_call(
            "AudioLibrary.GetSongs",
            properties=[*properties, "lastplayed"],
            sort={"method": "playcount", "order": "descending"},
            limit=10,
            query_filter=query_filter,
            parent="start_mix",
        )["result"].get("songs"):
            return random.choice([s for s in top if not heard(s)] or top) | credited
    return None


@action
def move_pin(
    id: str = "", type: str = "", path: str = "", offset: str = "1", **kwargs: str
) -> None:
    """
    Moves a pinned speed dial entry up (negative offset) or down.

    :param id: Library ID.
    :param type: album, artist or song; anything else is a playlist.
    :param path: Playlist path.
    :param offset: Positions to move.
    """
    SpeedDial().move(dial_entry(type, id, path), to_int(offset))


@action
def pin(id: str = "", type: str = "", path: str = "", **kwargs: str) -> None:
    """
    Pins an artist, album, song or music playlist to the front of speed dial.

    :param id: Library ID.
    :param type: album, artist or song; anything else is a playlist.
    :param path: Playlist path.
    """
    SpeedDial().pin(dial_entry(type, id, path))


@action
def shuffle(id: str = "", type: str = "artist", path: str = "", **kwargs: str) -> None:
    """
    Plays an artist, album, genre, year or music playlist in random order.

    :param id: Library ID; the year itself for type year.
    :param type: artist, album, genre or year; anything else plays path.
    :param path: Playlist path, for types without a library ID.
    """
    if type == "year":
        from resources.lib.shared.mix import random_songs

        # With no songs Kodi starts nothing.
        if songs := random_songs(_year_rule(id)):
            mark_source(None)
            play_files(songs)
        return
    mark_source(None if type == "genre" else dial_entry(type, id, path))
    clear_playlists()
    item = (
        {_LIBRARY_ITEMS[type]: to_int(id)}
        if type in _LIBRARY_ITEMS
        else {"directory": path, "media": "music"}
    )
    opened = json_call(
        "Player.Open", item=item, options={"shuffled": True}, parent="shuffle"
    )
    # Nothing to play, so no start takes the mark.
    if "error" in opened:
        take_source()


@action
def shuffle_artist(id: str = "", **kwargs: str) -> None:
    """
    Starts shuffled playback for an artist; kept for skins that call it.

    :param id: Artist ID.
    """
    shuffle(id=id, type="artist")


@action
def start_mix(id: str = "", type: str = "song", **kwargs: str) -> None:
    """
    Plays a mix grown from seed songs (shared.mix.mix_songs): a song, or one of an
    album's or artist's; the SEEDS heard last (recent); a genre's played lately
    (genre_mix; daily, the kept list of the genre's card); a year's songs alone.

    :param id: Library ID (defaults to ListItem.DBID); the year for year.
    :param type: song, album, artist, recent, genre, year or daily (id a genre ID).
    """
    from resources.lib.apis.cache import cache_only
    from resources.lib.shared.mix import (
        MIX_SIZE,
        SEED_SHARE,
        card,
        genre_ids,
        genre_mix,
        kept_mix,
        lead_id,
        look_up_similar,
        mix_songs,
        played_songs,
        recheck_similar,
    )

    if type in ("genre", "daily"):
        # None when the genre left the library since its item or card loaded.
        if not (genre := {v: k for k, v in genre_ids().items()}.get(to_int(id))):
            return
        # Play first; the similar artists are looked up after.
        with cache_only():
            if type == "genre":
                mix = genre_mix([genre], played_songs([genre]))
            else:
                # The card's list, kept or stale, so it plays what the card names.
                mix = kept_mix(key := card(genre), stale=True)
        # With no songs Kodi starts nothing.
        if mix["songs"]:
            mark_source(None)
            # The Endless queue keeps to these genres, read from the playing song.
            play_files(mix["songs"], mix_genres=json.dumps(mix["genres"]))
        if type == "daily":
            recheck_similar(key, mix)
        else:
            look_up_similar(mix)
        return
    if type == "year":
        if songs := mix_songs([], MIX_SIZE, keep=_year_rule(id)):
            mark_source(None)
            play_files(songs)
        return
    if type == "recent":
        # Heard just now, so they seed the mix without playing again.
        seeds, first, mark, dbid = _recent_songs(), [], None, None
    else:
        dbid = to_int(id or infolabel("ListItem.DBID"))
        seeds = first = [seed] if (seed := _mix_seed(type, dbid)) else []
        mark = dial_entry(type, dbid)
    if not seeds:
        # Only recent says why: the others start from an item the user can see.
        if type == "recent":
            xbmcgui.Dialog().notification(
                ADDON.getLocalizedString(32000), ADDON.getLocalizedString(32255)
            )
        return
    from resources.lib.library.music import artist_names, similar_artists

    mark_source(mark)
    # Album artists only: a mix plays their albums; a top song may be a collaboration.
    if artistid := dbid if type == "artist" else lead_id(seeds[0]):
        owned = artist_names("start_mix", album_artists=True)
    # Play first, from the similar artists cached; the network look-up runs after.
    with cache_only():
        similar = similar_artists(artistid, "start_mix", owned) if artistid else []
    exclude = {s["songid"] for s in seeds}
    songs = mix_songs(seeds, MIX_SIZE - len(first), exclude, SEED_SHARE[type], similar)
    play_files([*first, *songs])
    if artistid:
        similar_artists(artistid, "start_mix", owned)


def _recent_songs() -> list[dict]:
    """
    The SEEDS library songs played last, latest first: an Endless queue's seeds.
    A song with plays but no last played date (imported) sorts after them and is left.

    :return: Song dicts (file, artist, artistid, albumartist, genre, lastplayed).
    """
    from resources.lib.shared.mix import SEEDS

    songs = json_call(
        "AudioLibrary.GetSongs",
        properties=["file", "artist", "artistid", "albumartist", "genre", "lastplayed"],
        sort={"method": "lastplayed", "order": "descending"},
        limit=SEEDS,
        query_filter={"field": "playcount", "operator": "greaterthan", "value": "0"},
        parent="start_mix",
    )["result"].get("songs", [])
    return [song for song in songs if song["lastplayed"]]


# Former name, kept for skins that call it.
REGISTRY["play_radio"] = start_mix


@action
def save_mix(id: str, **kwargs: str) -> None:
    """
    Saves a daily mix card's songs, the list its click plays, as a music playlist named
    for the card and the day (shared.mix.save_playlist).

    :param id: The card's genre ID (mix_genreid).
    """
    from resources.lib.apis.cache import cache_only
    from resources.lib.shared.art_details import safe
    from resources.lib.shared.mix import card, genre_ids, kept_mix, save_playlist

    name = ""
    try:
        # A KeyError when the genre left the library since its card loaded.
        genre = {v: k for k, v in genre_ids().items()}[to_int(id)]
        with cache_only():
            songs = kept_mix(card(genre), stale=True)["songs"]
        name = safe(f"{ADDON.getLocalizedString(32838) % genre} {date.today()}")
        name, saved = save_playlist(name, songs)
        heading = 32866 if saved else 32867
    except Exception:
        log.exception(f"save_mix: genre {id}'s mix not saved")
        heading = 32868
    xbmcgui.Dialog().notification(ADDON.getLocalizedString(heading), name)


def _languages(lang: str) -> list[str]:
    """
    The skin's preferred subtitle languages, in order, as ISO 639-2/B codes.

    :param lang: One language, or several with | between them (e.g. "eng|jpn").
    :return: Their codes; empty for none.
    """
    return [iso639_2(one) for one in lang.split("|") if one]


def _publish_subtitle(langs: list[str], kind: str) -> None:
    """
    Writes player_subtitle_kind from the playing video's subtitle; empty with no
    video (a refresh while playback stops).

    :param langs: Preferred ISO 639-2/B language codes; empty for none.
    :param kind: Preferred subtitle type.
    """
    status = condition("Player.HasVideo") and subtitle_status(
        *player_streams("subtitle")[:2], langs, kind
    )
    window_property("player_subtitle_kind", value=status)


def _reads_hidden_subtitles(item: xbmcgui.ListItem) -> bool:
    """
    Whether Kodi's own demuxer reads the playing video: it keeps reading a hidden
    subtitle. An inputstream add-on or PVR client may stop it, and showing it again
    doesn't restart it (VideoPlayer.cpp, PLAYER_SET_SUBTITLESTREAM_VISIBLE).

    :param item: The playing item, as Player.getPlayingItem returns it.
    :return: True for a file Kodi demuxes itself.
    """
    no_addon = item.getProperty("inputstream") in ("", "inputstream.ffmpeg")
    return no_addon and not item.getPath().startswith("pvr://")


@action
def chapter_focus(chapter: str, **kwargs: str) -> None:
    """
    Sets player_chapter_focus to the Player.Chapters pair ending where chapter n
    starts, so a ranges control draws that chapter's tick (empty without one), and
    player_chapter_focus_number to n, so the skin can hide a tick that lags focus.

    :param chapter: Kodi's 1-based chapter number, e.g. ListItem.Property(chapter).
    """
    # Kodi drops the pair of a chapter at 0, so the pairs belong to the last chapters.
    values = iter(infolabel("Player.Chapters").split(","))
    pairs = [f"{start},{end}" for start, end in zip(values, values)]
    index = to_int(chapter) - to_int(infolabel("Player.ChapterCount")) + len(pairs) - 1
    # The upper bound covers a stop before this runs, when there are no chapters.
    window_property(
        "player_chapter_focus", value=pairs[index] if 0 <= index < len(pairs) else ""
    )
    window_property("player_chapter_focus_number", value=chapter)


@action
def player_stream(type: str, lang: str = "", kind: str = "", **kwargs: str) -> None:
    """
    Steps the playing video's audio or video stream, wrapping, or its subtitles:
    each preferred language's stream in turn, then off, else each stream in turn,
    then off. Sets streams directly, so Kodi shows no toast.

    :param type: audio, subtitle or video.
    :param lang: Preferred subtitle languages, | between them (e.g. "en|jpn").
    :param kind: Preferred subtitle type: forced, full (default) or impaired.
    """
    player = xbmc.Player()
    langs = _languages(lang)
    streams, current, selected = player_streams(type)
    on = current["index"] if current else -1
    if type != "subtitle":
        # Skip a lone stream, as Kodi reopens and seeks even for the same one.
        if len(streams) < 2:
            return
        step = player.setAudioStream if type == "audio" else player.setVideoStream
        step((on + 1) % len(streams))
        # A forced subtitle follows the audio language; Kodi caches its index for 1 s.
        if type == "audio" and not xbmc.Monitor().waitForAbort(1.1):
            _publish_subtitle(langs, kind)
        return
    if langs:
        # The next language's stream after the one showing, or the first if none is.
        picks = [s for one in langs if (s := preferred_subtitle(streams, one, kind))]
        shown = next((i for i, s in enumerate(picks) if s["index"] == on), -1)
        target = picks[shown + 1] if shown + 1 < len(picks) else None
    else:
        target = streams[on + 1] if on + 1 < len(streams) else None
    if (
        target
        and not current
        and selected
        and target["index"] == selected["index"]
        and _reads_hidden_subtitles(player.getPlayingItem())
    ):
        # Reselecting a hidden stream drops its read-ahead (up to 8 s), so just show it.
        player.showSubtitles(True)
    elif target:
        # Setting a stream also shows subtitles.
        player.setSubtitleStream(target["index"])
    elif current:
        player.showSubtitles(False)
    status = subtitle_status(streams, target, langs, kind)
    window_property("player_subtitle_kind", value=status)


@action
def player_stream_refresh(lang: str = "", kind: str = "", **kwargs: str) -> None:
    """
    Re-reads the playing video's subtitle into player_subtitle_kind, as Kodi
    raises no event when its dialogs or keys change it; empty with no video.

    :param lang: Preferred subtitle languages, as for player_stream.
    :param kind: Preferred subtitle type, as for player_stream.
    """
    _publish_subtitle(_languages(lang), kind)


@action
def subtitle_limiter(lang: str, user_trigger: bool | str = True, **kwargs: str) -> None:
    """
    Switches to preferred subtitle stream or toggles through them.

    :param lang: Preferred language, read as for player_stream (e.g. "eng", "en").
    :param user_trigger: True (or "true") also toggles subtitles on/off; see parse_bool.
    """
    user_trigger = parse_bool(user_trigger)
    if condition("VideoPlayer.HasSubtitles"):
        player = xbmc.Player()
        lang = iso639_2(lang)
        subtitles = [iso639_2(one) for one in player.getAvailableSubtitleStreams()]
        if iso639_2(player.getSubtitles()) != lang or (
            user_trigger and condition("!VideoPlayer.SubtitlesEnabled")
        ):
            try:
                index = subtitles.index(lang)
            except ValueError as error:
                log.debug(
                    f"subtitle_limiter: Error - Preferred subtitle stream ({lang}) not "
                    f"available, toggling through available streams instead → {error}",
                )
                log.execute("Action(NextSubtitle)")
            else:
                player.setSubtitleStream(index)
                log.debug(
                    f"subtitle_limiter: Switching to subtitle stream {index} in "
                    f"preferred language: {lang}"
                )
        elif condition("VideoPlayer.SubtitlesEnabled") and user_trigger:
            log.execute("Action(ShowSubtitles)")
    else:
        log.debug("subtitle_limiter: Error - Playing video has no subtitles")


@action
def size_identity(id: str, fit: str, window: str = "videoosd", **kwargs: str) -> None:
    """
    A window's onload: fit its identity logo to the playing item's, for an open the
    service didn't size (the OSD's first, any after a skin reload).

    :param id: The window's logo control, kept for the service's sizing at video start.
    :param fit: The logo's box, "W,H", kept with the id.
    :param window: videoosd, seekbar or fullscreeninfo.
    """
    from resources.lib.shared.placement import size_identity as size

    size(window, id, fit)


@action
def skip_segment(seek: str, **kwargs: str) -> None:
    """
    The skin's skip button: seek to the end of the segment, passed by the skin
    once it has checked that segment is still the one the button opened on.

    :param seek: Seconds, player_skip_seek when pressed.
    """
    if seconds := to_float(seek):
        xbmc.Player().seekTime(seconds)


@action
def lyrics_seek(time: str, **kwargs: str) -> None:
    """
    OK on a browsed lyric line: seek the playing song to it, a line at 0 too.
    The service's lists follow on its next pass.

    :param time: Milliseconds, the line's ListItem.Property(time).
    """
    xbmc.Player().seekTime(to_int(time) / 1000)


@action
def listenbrainz_test(**kwargs: str) -> None:
    """
    Verify the configured ListenBrainz token by making a test request.
    Reports success or failure via notification.
    """
    from resources.lib.apis import listenbrainz
    from resources.lib.apis.http import HttpError

    if not listenbrainz.enabled():
        message = 32212
    else:
        try:
            valid = listenbrainz.get_json("validate-token")["valid"]
        except HttpError:
            valid = False
        message = 32213 if valid else 32214
    xbmcgui.Dialog().notification(
        ADDON.getLocalizedString(32000), ADDON.getLocalizedString(message), time=4000
    )


@action
def ensure_addon(id: str, settings: str = "", **kwargs: str) -> None:
    """
    Install an add-on if it is missing (Kodi asks first) or switch it on if it is off,
    with a notification saying why when it still isn't on; one already on can open its
    settings.

    :param id: Add-on id.
    :param settings: 'true' to open the settings of one already on, until they close.
    """
    if parse_bool(settings) and condition(f"System.AddonIsEnabled({id})"):
        open_settings(id)
        return
    installed = condition(f"System.HasAddon({id})")
    if on := _ensure_addon(id):
        return
    # Kept off, or not installed: no repository offers it, or declined or failed.
    message = 32251 if installed else 32858 if on is None else 32859
    name = infolabel(f"System.AddonTitle({id})") or id
    xbmcgui.Dialog().notification(
        ADDON.getLocalizedString(32000), ADDON.getLocalizedString(message) % name
    )


def _ensure_addon(addon_id: str) -> bool | None:
    """
    Install an add-on if it is missing (Kodi asks first) or switch it on if it is off.

    :param addon_id: Add-on id.
    :return: True once on; None if no repository has it; False if declined or failed.
    """
    enabled = f"System.AddonIsEnabled({addon_id})"
    if not condition(f"System.HasAddon({addon_id})"):
        log.execute(f"InstallAddon({addon_id})")
        # Polled, as wait=True holds the GIL through Kodi's question: done once enabled
        # or its dialogs are gone for 2 s (10 s before the first: a busy GUI is slow).
        asking = (
            "Window.IsActive(yesnodialog) | Window.IsActive(okdialog)"
            " | Window.IsActive(progressdialog) | Window.IsActive(numericinput)"
            " | Window.IsActive(virtualkeyboard) | Window.IsActive(gamepadinput)"
        )
        monitor, quiet, asked, progress = xbmc.Monitor(), 0, False, None
        while quiet < (10 if asked else 50) and not condition(enabled):
            if monitor.waitForAbort(0.2):
                return False
            if condition(asking):
                quiet, asked = 0, True
            else:
                quiet += 1
            # 1 s in with nothing asked, a modeless bar: Kodi's dialogs keep the keys.
            if quiet == 5 and not asked:
                progress = xbmcgui.DialogProgressBG()
                progress.create(
                    xbmc.getLocalizedString(24086), xbmc.getLocalizedString(20186)
                )
            elif asked and progress:
                progress = progress.close()
        if progress:
            progress.close()
        # InstallModal returns before any dialog when no repository has it.
        if not asked and not condition(enabled):
            return None
    elif not condition(enabled):
        json_call(
            "Addons.SetAddonEnabled",
            params={"addonid": addon_id, "enabled": True},
            parent="ensure_addon",
        )
        # An info bool holds its value for the frame: give the switch a few to show.
        monitor = xbmc.Monitor()
        for _ in range(10):
            if condition(enabled) or monitor.waitForAbort(0.02):
                break
    return condition(enabled)


@action
def open_settings(id: str, **kwargs: str) -> None:
    """
    Open an add-on's settings and return once they close, so a settings window row
    run as a runtime_script redraws with what was changed there.

    :param id: Add-on id, installed and enabled.
    """
    xbmcaddon.Addon(id).openSettings()


@action
def set_kodi_setting(id: str, value: str, **kwargs: str) -> None:
    """
    Write one of Kodi's own settings, as its settings window does; the value is read
    as the type the setting holds now. Not for a list setting.

    :param id: The setting's id, e.g. filelists.showparentdiritems.
    :param value: The value to store: 'true' for on, anything else off, for a bool.
    """
    current = json_call(
        "Settings.GetSettingValue", params={"setting": id}, parent="set_kodi_setting"
    )["result"]["value"]
    value = parse_bool(value) if isinstance(current, bool) else type(current)(value)
    json_call(
        "Settings.SetSettingValue",
        params={"setting": id, "value": value},
        parent="set_kodi_setting",
    )
    # JSON-RPC changes it in memory only; Skin.Reset has Kodi write guisettings.xml, and
    # of a name no skin setting has, changes nothing else.
    log.execute("Skin.Reset(set_kodi_setting)")


@action
def set_runtime_field(
    mapping: str, item: str, field: str, value: str = "", **kwargs: str
) -> None:
    """
    Write one field of a mapping item's row in the skin's runtime state, then wait for
    its skin mirror, so a row reading the mirrored setting redraws with the new value.

    :param mapping: Mapping name, e.g. copacetic.
    :param item: The row's mapping item, e.g. player.
    :param field: The field, e.g. endless_queue.
    :param value: The value to store; empty turns a true/false field over.
    """
    from resources.lib.builders.runtime import RuntimeStateManager

    manager = RuntimeStateManager.from_templates()
    value = manager.set_field(mapping, item, field, value)
    if name := manager.mappings[mapping].get("skin_mirrors", {}).get(field):
        _await_skin_setting(name, value)


def _await_skin_setting(name: str, value: str) -> None:
    """
    Wait up to a second until a skin setting reads a value: runtime state posts its
    mirror writes, and Kodi makes them on its own thread.

    :param name: Skin setting name.
    :param value: The value written: "true" or "false" for a bool, else a string.
    """
    monitor = xbmc.Monitor()
    for _ in range(50):
        if value in ("true", "false"):
            done = condition(f"Skin.HasSetting({name})") == (value == "true")
        else:
            done = infolabel(f"Skin.String({name})") == value
        if done or monitor.waitForAbort(0.02):
            return


@action
def tmdb_test(**kwargs: str) -> None:
    """
    Verify the configured TMDb token by making a test request.
    Reports success or failure via notification.
    """
    from resources.lib.apis.http import HttpError
    from resources.lib.apis.tmdb.client import get_tmdb_client

    if not (client := get_tmdb_client()):
        message = 32208
    else:
        try:
            valid = "images" in client.get_json("/configuration")
        except HttpError:
            valid = False
        message = 32209 if valid else 32210
    xbmcgui.Dialog().notification(
        ADDON.getLocalizedString(32000), ADDON.getLocalizedString(message), time=4000
    )


@action
def check_clashes(**kwargs: str) -> None:
    """
    Once Home settles, ask about the add-ons doing a job the skin's features do, not
    asked about yet. The service applies the answers, and runs it when one needs
    asking: on entering the skin, or when one of those features is turned on or off.
    """
    from resources.lib.service import clashes

    clashes.check()


@action
def reset_clashes(**kwargs: str) -> None:
    """
    Have the service switch back on the add-ons switched off for clashing and forget
    the answers; in a skin using the helper, it asks again once Home settles.
    """
    from resources.lib.service import clashes

    clashes.notify(clashes.RESET)
    xbmcgui.Dialog().notification(
        ADDON.getLocalizedString(32046), ADDON.getLocalizedString(32230)
    )


@action
def clash_answer(id: str, off: str, **kwargs: str) -> None:
    """
    Answer an add-on's clash question ahead of it, as its buttons do: the service
    switches the add-on off while a feature it overlaps is on, or keeps both.

    :param id: The add-on's id, e.g. service.upnext.
    :param off: 'true' to switch it off; anything else keeps both.
    """
    from resources.lib.service import clashes

    clashes.notify(clashes.ANSWERS, {id: parse_bool(off)})


@action
def input_setting(id: str, setting: str, heading: str, **kwargs: str) -> None:
    """
    Kodi's keyboard, filled with an add-on's text setting, writing what is entered;
    cancelled or left empty, the setting stays as it was.

    :param id: The add-on's id.
    :param setting: The setting's id, e.g. tmdb_access_token.
    :param heading: The keyboard's heading; $LOCALIZE[id] is expanded.
    """
    addon = xbmcaddon.Addon(id)
    current = addon.getSetting(setting)
    if value := xbmcgui.Dialog().input(expand_localize(heading), current).strip():
        addon.setSetting(setting, value)


@action
def wizard(file: str, when: str = "", tag: str = "", **kwargs: str) -> None:
    """
    Run a skin's wizard (script/wizard.py), one at a time, then rebuild and reload if
    it changed the runtime state, unless a settings window beneath does on its close.

    :param file: The wizard's JSON file, relative to the skin's folder.
    :param when: A condition read just before the first dialog; false runs nothing.
    :param tag: Runs only the steps with this tag, after the file's intro for it.
    """
    from resources.lib.script.wizard import PROGRESS, STEP, STEPS, run
    from resources.lib.shared.settle import WIZARD

    window, monitor = home(), xbmc.Monitor()
    # One still loading may be about to give up (its when false): wait up to 5 s.
    for _ in range(25):
        if not window.getProperty(WIZARD):
            break
        if monitor.waitForAbort(0.2):
            return
    else:
        return
    window.setProperty(WIZARD, "loading")
    try:
        # Inside, so a skin's cover stays up until the rebuild's own takes over.
        if run(skin_path(file), when, tag) and not infolabel(
            "Window(home).Property(active_editor_name)"
        ):
            if _rebuild():
                _reload_skin()
            else:
                window_property("helper_reloading")
    finally:
        for name in (WIZARD, PROGRESS, STEP, STEPS):
            window.clearProperty(name)


@action
def when_settled(then: str, when: str = "", quiet: str = "", **kwargs: str) -> None:
    """
    Run builtins once Home has been on top for 2 s with nothing over it, the helper
    active and no build, reload or clash question under way. A later call replaces one
    still waiting, so Home's onload, which runs again after a reload, can call it.

    :param then: Builtins to run in order, separated by |.
    :param when: A condition read just before they run; false runs nothing.
    :param quiet: A condition of the skin's own to wait for as well, e.g. no splash.
    """
    from uuid import uuid4

    from resources.lib.service.clashes import ACTIVE, ASKING
    from resources.lib.shared.settle import BUILDING, SETTLED, holds, settled

    waits = [
        SETTLED,
        ACTIVE,
        "String.IsEmpty(Window(home).Property(helper_reloading))",
        f"String.IsEmpty(Window(home).Property({BUILDING}))",
        f"String.IsEmpty(Window(home).Property({ASKING}))",
        *([f"[{quiet}]"] if quiet else []),
    ]
    token, skin, window = uuid4().hex, xbmc.getSkinDir(), home()
    window.setProperty(WHEN_SETTLED, token)
    try:
        if settled(
            partial(holds, WHEN_SETTLED, token, skin),
            partial(condition, " + ".join(waits)),
        ) and (not when or condition(when)):
            for builtin in then.split("|"):
                log.execute(builtin)
    finally:
        if window.getProperty(WHEN_SETTLED) == token:
            window.clearProperty(WHEN_SETTLED)


@action
def import_timing(info: str = "next_up", **kwargs: str) -> None:
    """
    Log how long each module a plugin call imports takes to load, the twenty slowest,
    timed as a fresh plugin interpreter loads them.

    :param info: The plugin call's info, which picks the handler area it imports.
    """
    from resources.lib.script.import_timing import time_plugin_imports

    time_plugin_imports(info)
    xbmcgui.Dialog().notification(
        ADDON.getLocalizedString(32051), ADDON.getLocalizedString(32258)
    )


@action
def toggle_addon(id: str, **kwargs: str) -> None:
    """
    Enables or disables an addon and shows a notification.

    :param id: Addon ID.
    """
    enabled = condition(f"System.AddonIsEnabled({id})")
    json_call(
        "Addons.SetAddonEnabled",
        params={"addonid": id, "enabled": not enabled},
        parent="toggle_addon",
    )
    xbmcgui.Dialog().notification(
        id, ADDON.getLocalizedString(32205 if enabled else 32206)
    )


@action
def toggle_setting(id: str, **kwargs: str) -> None:
    """
    Turn one of the helper's on/off settings over, so a skin's row flips it in place.

    :param id: The setting's id, e.g. lrclib.
    """
    ADDON.setSettingBool(id, not ADDON.getSettingBool(id))


@action
def toggle_skin_bool(id: str, **kwargs: str) -> None:
    """
    Turn a skin bool over and wait until Kodi has, so a settings window row reading
    Skin.HasSetting(<id>) redraws with the new value.

    :param id: The skin bool's name, one no skin_mirrors writes, e.g. show_weather.
    """
    log.execute(f"Skin.ToggleSetting({id})", wait=True)


@action
def unpin(id: str = "", type: str = "", path: str = "", **kwargs: str) -> None:
    """
    Unpins a speed dial entry.

    :param id: Library ID.
    :param type: album, artist or song; anything else is a playlist.
    :param path: Playlist path.
    """
    SpeedDial().unpin(dial_entry(type, id, path))


@action
def waveform_background(enabled: str, shader: str = "", **kwargs: str) -> None:
    """
    On: enable Waveform, or Shadertoy running the skin's shader (installing it if
    asked), style it for the blurred background and make it the visualiser, keeping
    the user's and its own look. Off: give them back; the visualiser only if unchanged.

    :param enabled: 'true' to switch on, anything else to switch back.
    :param shader: A Shadertoy shader file to run instead of Waveform.
    """
    current = json_call(
        "Settings.GetSettingValue",
        params={"setting": VISUALISER},
        parent="waveform_background",
    )["result"]["value"]
    if not parse_bool(enabled):
        if current in (WAVEFORM, SHADERTOY):
            saved = infolabel("Skin.String(waveform_restore)")
            # One removed or disabled since can't run, so restore none, as Kodi would.
            restore = saved if condition(f"System.AddonIsEnabled({saved})") else ""
            set_kodi_setting(VISUALISER, restore)
        kept = infolabel("Skin.String(waveform_look)")
        if kept and condition(f"System.AddonIsEnabled({WAVEFORM})"):
            _waveform_look(
                {
                    key: type(value)(text)
                    for (key, value), text in zip(
                        WAVEFORM_LOOK.items(), kept.split(",")
                    )
                }
            )
        skin_string("waveform_look")
        kept = infolabel("Skin.String(shadertoy_look)")
        if kept and condition(f"System.AddonIsEnabled({SHADERTOY})"):
            _shadertoy_look(json.loads(kept))
        skin_string("shadertoy_look")
        return
    # Already on, Waveform standing in for a declined Shadertoy: ask nothing again.
    if current == WAVEFORM and infolabel("Skin.String(waveform_look)"):
        return
    # Shadertoy refused, declined or too old: Waveform still draws the background.
    if shader and _shadertoy_background(shader, current):
        return
    if not _ensure_addon(WAVEFORM):
        # Declined or not offered: the skin keeps its usual layers.
        xbmcgui.Dialog().notification(
            ADDON.getLocalizedString(32000), ADDON.getLocalizedString(32233)
        )
        return
    waveform = xbmcaddon.Addon(WAVEFORM)
    kept = (
        (
            waveform.getSettingInt(key)
            if isinstance(value, int)
            else waveform.getSettingNumber(key)
        )
        for key, value in WAVEFORM_LOOK.items()
    )
    skin_string("waveform_look", ",".join(map(str, kept)))
    _waveform_look(WAVEFORM_LOOK)
    skin_string("waveform_restore", current)
    set_kodi_setting(VISUALISER, WAVEFORM)


def _shadertoy_background(shader: str, current: str) -> bool:
    """
    The on half of waveform_background for a skin's shader: Shadertoy plays our copy as
    the only preset of a presets file of ours, its own settings kept in shadertoy_look.

    :param shader: The shader file, special:// paths included.
    :param current: The visualiser in use, kept to switch back to.
    :return: False if Shadertoy is too old or couldn't be switched on.
    """
    if not _ensure_addon(SHADERTOY):
        return False
    try:
        write_shader(shader)
    except OSError:
        log.exception("waveform_background → shader")
        return False
    # Not "Use own shader": Kodi drops Shadertoy's lastpresetfile (no allowempty), so
    # every start differs from the presets file and plays its preset 0 (main.cpp).
    presets = str(PRESETS)
    shadertoy = xbmcaddon.Addon(SHADERTOY)
    # Already running it (a repeated on): keeping it now would keep the skin's look.
    if current == SHADERTOY and shadertoy.getSettingString("presetfile") == presets:
        return True
    version = shadertoy.getAddonInfo("version")
    if tuple(map(int, re.findall(r"\d+", version))) < SHADERTOY_FIXED:
        log.info(f"waveform_background → Shadertoy {version} is too old: Waveform")
        return False
    look = {"ownshader": False, "presetfile": presets}
    kept = {
        "ownshader": shadertoy.getSettingBool("ownshader"),
        "presetfile": shadertoy.getSettingString("presetfile"),
    }
    skin_string("shadertoy_look", json.dumps(kept))
    _shadertoy_look(look)
    skin_string("waveform_restore", current)
    set_kodi_setting(VISUALISER, SHADERTOY)
    return True


def _shadertoy_look(look: dict[str, bool | str]) -> None:
    """
    Write Shadertoy's own settings: switches as booleans, the shader as a path.

    :param look: Setting id → value.
    """
    shadertoy = xbmcaddon.Addon(SHADERTOY)
    for key, value in look.items():
        if isinstance(value, bool):
            shadertoy.setSettingBool(key, value)
        else:
            shadertoy.setSettingString(key, value)


def _waveform_look(look: dict[str, int | float]) -> None:
    """
    Write Waveform's own settings: whole numbers as integers, colours as numbers.

    :param look: Setting id → value.
    """
    waveform = xbmcaddon.Addon(WAVEFORM)
    for key, value in look.items():
        if isinstance(value, int):
            waveform.setSettingInt(key, value)
        else:
            waveform.setSettingNumber(key, value)


def _wait_property(name: str, value: str, seconds: float) -> None:
    """
    Wait until a Home property holds a value, or Kodi quits.

    :param name: Property name.
    :param value: The value to wait for.
    :param seconds: Longest wait.
    """
    window, monitor = home(), xbmc.Monitor()
    deadline = time.monotonic() + seconds
    while window.getProperty(name) != value and time.monotonic() < deadline:
        if monitor.waitForAbort(0.1):
            return


def _rebuild_files() -> dict[Path, tuple[bytes, int] | None]:
    """
    What a rebuild can change: the runtime state, the one kept for an undo and each
    builder output.

    :return: Path → its bytes and modified time in ns, or None for a missing file.
    """
    from resources.lib.builders.builder_config import BUILDER_CONFIG

    outputs = (skin_path(config["write_path"]) for config in BUILDER_CONFIG.values())
    return {
        path: (path.read_bytes(), path.stat().st_mtime_ns) if path.is_file() else None
        for path in map(Path, (runtime_state_path(), before_reset_path(), *outputs))
    }


def _cancel_rebuild(before: dict[Path, tuple[bytes, int] | None]) -> None:
    """
    Put back what a failed rebuild changed, and the skin settings that mirror the
    runtime state. Modified times too, or the service would check the outputs.

    :param before: _rebuild_files() from before it.
    """
    from resources.lib.builders.runtime import RuntimeStateManager

    for path, now in _rebuild_files().items():
        if now == before[path]:
            continue
        if before[path] is None:
            path.unlink()
            continue
        data, modified = before[path]
        replace_file(path, data)
        # A mount owned by another uid refuses it: the service then builds again.
        with suppress(OSError):
            os.utime(path, ns=(modified, modified))
    RuntimeStateManager.from_templates().reconcile_skin_mirrors()


@action
def rebuild(**kwargs: str) -> None:
    """
    Rebuild every builder output, reusing no template group, and reload the skin,
    under a progress bar; a failed build leaves the skin as it was. One runs at a time.
    Closes every dialog first: Kodi holds a reload while one is open.

    :param reset: 'true' to ask, then start from the skin's defaults.
    :param undo: 'true' to bring back the runtime state the last reset set aside.
    """
    reset, undo = kwargs.get("reset") == "true", kwargs.get("undo") == "true"
    window, dialog = home(), xbmcgui.Dialog()
    if window.getProperty(REBUILDING):
        log.info("rebuild: one is already running")
        return
    heading = ADDON.getLocalizedString(32012 if reset else 32052 if undo else 32013)
    window.setProperty(REBUILDING, "true")
    try:
        if reset and not dialog.yesno(heading, ADDON.getLocalizedString(32256)):
            return
        if undo and not os.path.exists(before_reset_path()):
            dialog.notification(heading, ADDON.getLocalizedString(32257))
            return
        progress = xbmcgui.DialogProgressBG()
        progress.create(heading)
        try:
            # An open editor would write its own copy of the state back, and a reload
            # under one leaves the skin's settings blank until Kodi restarts.
            if window.getProperty("active_editor_name"):
                log.execute("NotifyAll(script.copacetic.helper,close_editors)")
                _wait_property("active_editor_name", "", 60)
                # One closed with changes builds and reloads first: let that end.
                _wait_property("helper_reloading", "", 15)
            log.execute("Dialog.Close(all,true)")
            before = _rebuild_files()
            if reset:
                reset_dev_state()
            elif undo:
                undo_reset()
            xbmcvfs.delete(build_pieces_path())
            try:
                _rebuild()
            except Exception:
                _cancel_rebuild(before)
                raise
            _reload_skin()
            # Queued behind the reload, so it lands once that is done.
            log.execute(f"SetProperty({REBUILDING},reloaded,home)")
            _wait_property(REBUILDING, "reloaded", 60)
        finally:
            progress.close()
    finally:
        window.clearProperty(REBUILDING)
    dialog.notification(
        heading, ADDON.getLocalizedString(32207 if reset else 32211), time=4000
    )
