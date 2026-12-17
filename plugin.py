# author: realcopacetic

"""
Plugin entry (plugin://script.copacetic.helper/): notes the start time, then
hands over to plugin/main.py.
"""

import time

_T0 = time.perf_counter()

from resources.lib.shared import guimeter

guimeter.install()

from resources.lib.plugin.main import Main

if __name__ == "__main__":
    Main(t0=_T0)
