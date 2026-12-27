# author: realcopacetic

"""
Service entry Kodi starts with the add-on: runs the background monitor in
service/monitor.py.
"""

from resources.lib.service.kept import show_kept

if __name__ == "__main__":
    try:
        kept = show_kept()

        from resources.lib.shared import guimeter

        guimeter.install()

        from resources.lib.service.monitor import Monitor

        Monitor(kept)
    except Exception:
        # Or every row would wait for a service that isn't coming.
        import xbmc
        from xbmcgui import Window

        if not xbmc.Monitor().abortRequested():
            Window(10000).setProperty("helper_started", "true")
        raise
