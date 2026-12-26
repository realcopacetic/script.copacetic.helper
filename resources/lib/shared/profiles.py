# author: realcopacetic

"""
The other profiles, for a skin's profile switcher: Home window properties
other_profile.N.label and other_profile.N.thumb in Kodi's profile order, N from 1.
Each profile keeps a copy of the builder outputs it last built, so a switch can put
them back before Kodi loads the skin, and the new profile needs no rebuild.
"""

import os
import shutil
import xml.etree.ElementTree as ET
from collections.abc import Callable
from pathlib import Path
from uuid import uuid4

import xbmcvfs

from resources.lib.shared import logger as log
from resources.lib.shared.json import read_json
from resources.lib.shared.logger import ADDON_ID
from resources.lib.shared.utilities import (
    ADDONDATA,
    home,
    infolabel,
    json_call,
    replace_file,
    resolver_cache_path,
    runtime_state_path,
    skin_id,
    skin_path,
    window_property,
)

PREFIX = "other_profile"
PROFILES = "special://masterprofile/profiles.xml"
# Set by load_profile until the profile loads or the switch fails: the service leaves
# the outputs alone and shows no slide.
SWITCHING = "helper_profile_switching"
# The profile whose outputs were last put back: it starts with no rebuild.
RESTORED = "helper_profile_restored"


def publish_profiles() -> None:
    """Set the other profiles' properties and clear any left past the last one."""
    try:
        profiles = (
            json_call(
                "Profiles.GetProfiles",
                properties=["thumbnail"],
                parent="publish_profiles",
            )
            .get("result", {})
            .get("profiles", [])
        )
        current = infolabel("System.ProfileName")
        others = [p for p in profiles if p.get("label") != current]
        for n, profile in enumerate(others, 1):
            window_property(f"{PREFIX}.{n}.label", profile["label"])
            window_property(f"{PREFIX}.{n}.thumb", profile.get("thumbnail", ""))
        n = len(others) + 1
        while home().getProperty(f"{PREFIX}.{n}.label"):
            window_property(f"{PREFIX}.{n}.label")
            window_property(f"{PREFIX}.{n}.thumb")
            n += 1
    except Exception:
        log.exception("profiles → Unable to publish the other profiles")


def _outputs() -> list[Path]:
    """The active skin's builder outputs."""
    from resources.lib.builders.builder_config import BUILDER_CONFIG

    return [Path(skin_path(config["write_path"])) for config in BUILDER_CONFIG.values()]


def copies_folder(addon_data: str | Path) -> Path:
    """A profile's folder of output copies for the active skin."""
    return Path(addon_data, f"outputs_{skin_id(skin_path())}")


def profile_folder(name: str) -> Path | None:
    """
    A profile's own folder (special://profile/ while it is loaded), from Kodi's
    profiles.xml: a profile's directory is relative to the master's unless absolute.

    :param name: Profile name, as Kodi shows it.
    :return: Absolute path, or None when no profile has that name.
    """
    for profile in ET.parse(xbmcvfs.translatePath(PROFILES)).getroot().iter("profile"):
        if profile.findtext("name") == name:
            folder = profile.findtext("directory", "")
            if "://" not in folder:
                folder = f"special://masterprofile/{folder}"
            return Path(xbmcvfs.translatePath(folder))
    return None


def save_outputs() -> None:
    """Copy the active skin's builder outputs into this profile, after a build."""
    try:
        copies = copies_folder(ADDONDATA)
        copies.mkdir(parents=True, exist_ok=True)
        for output in _outputs():
            shutil.copyfile(output, copies / output.name)
    except Exception:
        log.exception("profiles → Unable to keep a copy of the outputs")


def put_back_outputs() -> None:
    """Put this profile's copies back over any output a failed build replaced."""
    try:
        copies = copies_folder(ADDONDATA)
        for output in _outputs():
            data = (copies / output.name).read_bytes()
            if not output.is_file() or output.read_bytes() != data:
                replace_file(output, data)
    except Exception:
        log.exception("profiles → Unable to put back the outputs")


def _copies_current(addon_data: Path, stamp: str) -> bool:
    """
    Whether a profile has every output copy, from a build of this skin, helper and
    templates.

    :param addon_data: The helper's data folder in that profile.
    :param stamp: cache_stamp().
    """
    cache = read_json(resolver_cache_path(addon_data), {})
    copies = copies_folder(addon_data)
    return cache.get("stamp") == stamp and all(
        (copies / output.name).is_file() for output in _outputs()
    )


def prepare_profiles(stopped: Callable[[], bool]) -> None:
    """
    Build the copies an update left stale in each profile that has used this skin but
    isn't loaded, so its next switch needs no rebuild. Makes no GUI calls, which could
    hold up a stop.

    :param stopped: Asked as it builds; True ends it.
    """
    from resources.lib.builders.build_elements import BuildElements, BuildStopped
    from resources.lib.builders.templates import cache_stamp

    try:
        stamp = cache_stamp()
        names = [
            profile.findtext("name", "")
            for profile in ET.parse(xbmcvfs.translatePath(PROFILES)).iter("profile")
        ]
        for name in names:
            addon_data = profile_folder(name) / "addon_data" / ADDON_ID
            if (
                addon_data == Path(ADDONDATA)
                or not Path(runtime_state_path(addon_data)).is_file()
                or not copies_folder(addon_data).is_dir()
                or _copies_current(addon_data, stamp)
            ):
                continue
            if stopped():
                return
            log.info(f"profiles → Building {name}'s outputs ahead of a switch")
            BuildElements(folder=addon_data, stopped=stopped).run()
    except BuildStopped as reason:
        log.info(f"profiles → Build ahead stopped: {reason}")
    except Exception:
        log.exception("profiles → Unable to build ahead for the other profiles")


def restore_outputs(name: str, wanted: Callable[[], bool] | None = None) -> bool:
    """
    Put profile name's copies of the builder outputs into the skin, each replaced
    whole; none unless it has every one and its last build was of this skin, helper
    and templates (else it rebuilds anyway).

    :param name: Profile name, as Kodi shows it.
    :param wanted: Asked once all are ready to go in; False leaves the skin as it is.
    :return: True when the outputs were put back.
    """
    from resources.lib.builders.templates import cache_stamp

    window_property(RESTORED)
    staged = []
    try:
        folder = profile_folder(name)
        if not folder:
            return False
        addon_data = folder / "addon_data" / ADDON_ID
        if not _copies_current(addon_data, cache_stamp()):
            return False
        copies = copies_folder(addon_data)
        for output in _outputs():
            # Named apart, as two restores can overlap on the login screen.
            temp = output.with_name(f"{output.name}.{uuid4().hex}.tmp")
            staged.append((temp, output))
            shutil.copyfile(copies / output.name, temp)
        if wanted and not wanted():
            return False
        for temp, output in staged:
            os.replace(temp, output)
        window_property(RESTORED, name)
        return True
    except Exception:
        log.exception(f"profiles → Unable to put back {name}'s outputs")
        return False
    finally:
        for temp, _ in staged:
            temp.unlink(missing_ok=True)
