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
from pathlib import Path

import xbmcvfs

from resources.lib.shared import logger as log
from resources.lib.shared.json import read_json
from resources.lib.shared.logger import ADDON_ID
from resources.lib.shared.utilities import (
    ADDONDATA,
    home,
    infolabel,
    json_call,
    resolver_cache_path,
    skin_id,
    skin_path,
    window_property,
)

PREFIX = "other_profile"
PROFILES = "special://masterprofile/profiles.xml"
# Set by load_profile until the profile loads: the service leaves the outputs alone.
SWITCHING = "helper_profile_switching"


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


def _copies(addon_data: str | Path) -> Path:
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
        copies = _copies(ADDONDATA)
        copies.mkdir(parents=True, exist_ok=True)
        for output in _outputs():
            shutil.copyfile(output, copies / output.name)
    except Exception:
        log.exception("profiles → Unable to keep a copy of the outputs")


def restore_outputs(name: str) -> bool:
    """
    Put profile name's copies of the builder outputs into the skin, each replaced
    whole; none unless it has every one and its last build was of this skin, helper
    and templates (else it rebuilds anyway).

    :param name: Profile name, as Kodi shows it.
    :return: True when the outputs were put back.
    """
    from resources.lib.builders.templates import cache_stamp

    try:
        folder = profile_folder(name)
        if not folder:
            return False
        addon_data = folder / "addon_data" / ADDON_ID
        cache = read_json(addon_data / Path(resolver_cache_path()).name, {})
        copies = _copies(addon_data)
        pairs = [(copies / output.name, output) for output in _outputs()]
        if cache.get("stamp") != cache_stamp() or not all(
            copy.is_file() for copy, _ in pairs
        ):
            return False
        for copy, output in pairs:
            staged = output.with_name(f"{output.name}.tmp")
            shutil.copyfile(copy, staged)
            os.replace(staged, output)
        return True
    except Exception:
        log.exception(f"profiles → Unable to put back {name}'s outputs")
        return False
