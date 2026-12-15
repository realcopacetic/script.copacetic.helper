"""
Offline checks for shared/profiles.py with Kodi stubbed: the other profiles are
published in Kodi's order without the current one, and a profile gone since the
last publish has its properties cleared.
Run from the helper root: python tests/profiles_offline.py
"""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from build_offline import HELPER, install_stubs

STAGE = Path(tempfile.mkdtemp())
install_stubs(HELPER, STAGE, STAGE, verbose=False)

sys.path.insert(0, str(HELPER))
from resources.lib.shared import profiles  # noqa: E402


class Window:
    """A Home window's properties, as a dict."""

    def __init__(self) -> None:
        self.props = {}

    def getProperty(self, key: str) -> str:
        return self.props.get(key, "")


def publish(names: list[str], current: str, window: Window) -> None:
    """Publish with Profiles.GetProfiles answering names, current logged in."""
    answer = {
        "result": {"profiles": [{"label": n, "thumbnail": f"{n}.png"} for n in names]}
    }

    def prop(key, value=False):
        if value:
            window.props[key] = value
        else:
            window.props.pop(key, None)

    with (
        patch.object(profiles, "json_call", return_value=answer),
        patch.object(profiles, "infolabel", return_value=current),
        patch.object(profiles, "home", return_value=window),
        patch.object(profiles, "window_property", side_effect=prop),
    ):
        profiles.publish_profiles()


class Publish(unittest.TestCase):
    def test_others_in_order_without_the_current_one(self):
        window = Window()
        publish(["Master user", "Ash", "Kids"], "Ash", window)
        self.assertEqual(
            window.props,
            {
                "other_profile.1.label": "Master user",
                "other_profile.1.thumb": "Master user.png",
                "other_profile.2.label": "Kids",
                "other_profile.2.thumb": "Kids.png",
            },
        )

    def test_a_profile_gone_is_cleared(self):
        window = Window()
        publish(["Master user", "Ash", "Kids", "Guest"], "Ash", window)
        publish(["Master user", "Ash"], "Ash", window)
        self.assertEqual(
            window.props,
            {
                "other_profile.1.label": "Master user",
                "other_profile.1.thumb": "Master user.png",
            },
        )


if __name__ == "__main__":
    unittest.main()
