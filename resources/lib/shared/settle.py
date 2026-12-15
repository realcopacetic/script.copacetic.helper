# author: realcopacetic

"""
Waiting for Home to settle before asking or opening anything over it, with a guard
property so one wait runs at a time. Called by service/clashes.py and
script/actions.py (when_settled).
"""

from collections.abc import Callable

import xbmc

from resources.lib.shared.utilities import home

SETTLED = (
    "Window.IsActive(home) + !System.HasActiveModalDialog + !System.ScreenSaverActive"
)
# Set by the service through each build it runs and the reload that may follow.
BUILDING = "helper_building"
# Set while a skin's wizard runs (script/actions.py), so no clash question joins it:
# "loading" until its first dialog, then "asking", which a skin may cover the screen.
WIZARD = "helper_wizard"


def holds(guard: str, token: str, skin: str) -> bool:
    """
    Whether a wait still holds its guard: the skin it began in is loaded and the guard
    property still has its token.

    :param guard: The guard's Home window property.
    :param token: The guard's value this wait set.
    :param skin: The skin's folder when this wait began.
    :return: False once the skin is left or the guard changes hands.
    """
    return xbmc.getSkinDir() == skin and home().getProperty(guard) == token


def settled(still: Callable[[], bool], quiet: Callable[[], bool]) -> bool:
    """
    Wait until a condition has held for 2 s, checked every 0.5 s.

    :param still: False once the wait should stop, e.g. the guard changed hands.
    :param quiet: The condition, e.g. Home on top with nothing over it (SETTLED).
    :return: False when Kodi exits or ``still`` fails first.
    """
    monitor, polls = xbmc.Monitor(), 0
    while polls < 4:
        if monitor.waitForAbort(0.5) or not still():
            return False
        polls = polls + 1 if quiet() else 0
    return True
