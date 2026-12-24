# author: realcopacetic

"""
Service entry Kodi starts with the add-on: runs the background monitor in
service/monitor.py.
"""

from resources.lib.service.kept import show_kept

KEPT = show_kept()

from resources.lib.shared import guimeter

guimeter.install()

from resources.lib.service.monitor import Monitor

if __name__ == "__main__":
    Monitor(KEPT)
