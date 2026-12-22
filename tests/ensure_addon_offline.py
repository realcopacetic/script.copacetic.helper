"""
Offline checks for ensure_addon (script/actions.py), Kodi's reads stubbed: an add-on
on gives no notification; one still off after the switch says it couldn't be switched
on; a missing one that Kodi asked about and that still isn't there (a No, or an
install that failed) says it wasn't installed; one no repository offers (Kodi shows no
dialog) says so, by its id, after a progress bar shown from 1 s in and closed once.
Run from the helper root: python tests/ensure_addon_offline.py
"""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from build_offline import HELPER, install_stubs

STAGE = Path(tempfile.mkdtemp())
install_stubs(HELPER, STAGE, STAGE, verbose=False)
sys.modules["xbmc"].Monitor = lambda: Mock(waitForAbort=lambda secs: False)
sys.path.insert(0, str(HELPER))

from resources.lib.script import actions  # noqa: E402

ID = "plugin.video.youtube"
ASKING = "Window.IsActive(yesnodialog)"


class EnsureAddon(unittest.TestCase):
    def run_action(self, installed: bool, enabled: bool, asks: int) -> str | None:
        """
        Run ensure_addon; return the notification's text, or None.

        :param installed: The add-on is installed.
        :param enabled: It is on after the install or switch.
        :param asks: Polls Kodi shows a dialog for during an install.
        """
        polls = iter(range(1000))

        def condition(text: str) -> bool:
            if text.startswith("System.HasAddon"):
                return installed
            if text.startswith("System.AddonIsEnabled"):
                return enabled
            return text.startswith(ASKING) and next(polls) < asks

        dialog, self.progress = Mock(), Mock()
        with (
            patch.multiple(
                actions,
                condition=condition,
                infolabel=lambda label: "YouTube" if installed else "",
                json_call=Mock(),
            ),
            patch.object(actions.log, "execute"),
            patch.object(actions.xbmcgui, "Dialog", return_value=dialog),
            patch.object(
                actions.xbmcgui,
                "DialogProgressBG",
                return_value=self.progress,
                create=True,
            ),
        ):
            actions.ensure_addon(id=ID)
        if not dialog.notification.called:
            return None
        return dialog.notification.call_args.args[1]

    def test_an_addon_that_is_on_says_nothing(self):
        self.assertIsNone(self.run_action(installed=True, enabled=True, asks=0))

    def test_one_kept_off_couldnt_be_switched_on(self):
        text = self.run_action(installed=True, enabled=False, asks=0)
        self.assertEqual(text, "YouTube couldn't be switched on")

    def test_a_no_or_a_failed_install_wasnt_installed(self):
        text = self.run_action(installed=False, enabled=False, asks=3)
        self.assertEqual(text, f"{ID} wasn't installed")
        self.progress.create.assert_not_called()

    def test_one_no_repository_offers_says_so(self):
        text = self.run_action(installed=False, enabled=False, asks=0)
        self.assertEqual(text, f"No add-on repository offers {ID}")
        self.progress.create.assert_called_once()
        self.progress.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
