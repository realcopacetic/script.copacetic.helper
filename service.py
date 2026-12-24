# author: realcopacetic

"""
Service entry Kodi starts with the add-on: runs the background monitor in
service/monitor.py.
"""

from resources.lib.service.kept import show_kept

KEPT = show_kept()

if __name__ == "__main__":
    try:
        from resources.lib.shared import guimeter

        guimeter.install()

        from resources.lib.service.monitor import Monitor

        Monitor(KEPT)
    except Exception:
        # Or every row would wait for a service that isn't coming.
        from xbmcgui import Window

        Window(10000).clearProperty("helper_starting")
        raise
