# author: realcopacetic

"""
A plugin call's ask for the running service to fill its row (service/rows.py), with
next to no imports: Kodi starts a new Python for every call.
"""

import sys
import time

# Not socket, whose own imports cost about what the ask saves.
import _socket
from xbmc import Monitor
from xbmcgui import Window

# Home's property with the service's "port:key", set while it takes asks.
ROWS_PROPERTY = "helper_rows"
# Home's property from the service's first line until it takes asks.
STARTING_PROPERTY = "helper_starting"
READY, FILLED, REFUSED = b"r", b"f", b"n"
READY_SECS = 1
# How often a wait for a slow row looks whether Kodi wants this call to end.
TURN_SECS = 0.2
GONE_SECS = 1
START_SECS = 10
# Starts a script call's arguments, which a plugin query never does.
SCRIPT = "script\x1f"


def filled(*ask: str) -> bool:
    """
    Ask the service to fill this call's row, and wait until it has: a plugin handle
    works from any Python in Kodi, but only while the call it came with runs.

    :return: False when the call must run its handler itself.
    """
    address = _address()
    if address is None:
        return True
    port, _, key = address.partition(":")
    if not port:
        return False
    door = _socket.socket(_socket.AF_INET, _socket.SOCK_STREAM)
    try:
        door.settimeout(READY_SECS)
        door.connect(("127.0.0.1", int(port)))
        # Asked only once the service answers, so a stuck one can't fill the row later.
        if door.recv(1) != READY:
            return False
        door.sendall("\n".join((key, *(ask or sys.argv[1:3]))).encode())
        door.shutdown(_socket.SHUT_WR)
        return _answer(door)
    except OSError:
        return False
    finally:
        door.close()


def _address() -> str | None:
    """
    Where the service takes asks. While a start's splash is up it is on its way, and a
    Python of its own would only hold it up, so wait for it.

    :return: "port:key", empty when there is no service to wait for; None once Kodi
        wants the call to end.
    """
    home, monitor = Window(10000), Monitor()
    end = time.monotonic() + START_SECS
    while not (address := home.getProperty(ROWS_PROPERTY)):
        starting = home.getProperty("splash") or home.getProperty(STARTING_PROPERTY)
        if not starting or time.monotonic() > end:
            # Read again: the service sets it before it says it has started.
            return home.getProperty(ROWS_PROPERTY)
        if monitor.waitForAbort(0.05):
            return None
    return address


def _answer(door: _socket.socket) -> bool:
    """
    Wait for the service's answer, in turns: Kodi can't stop a Python inside a recv.

    :param door: The connection, its ask sent.
    :return: False if refused or the service has gone; True once filled, or once Kodi
        wants the call to end.
    """
    monitor = Monitor()
    door.settimeout(TURN_SECS)
    while not monitor.abortRequested():
        try:
            answer = door.recv(1)
        except TimeoutError:
            continue
        # No answer: the service stopped, and as Kodi exits this call's turn comes next.
        return answer == FILLED or not answer and monitor.waitForAbort(GONE_SECS)
    return True
