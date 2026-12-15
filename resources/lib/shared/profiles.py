# author: realcopacetic

"""
The other profiles, for a skin's profile switcher: Home window properties
other_profile.N.label and other_profile.N.thumb in Kodi's profile order, N from 1.
"""

from resources.lib.shared import logger as log
from resources.lib.shared.utilities import (
    home,
    infolabel,
    json_call,
    window_property,
)

PREFIX = "other_profile"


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
