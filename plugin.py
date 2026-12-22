# author: realcopacetic

"""
Plugin entry (plugin://script.copacetic.helper/): notes the start time, then asks the
running service to fill the row, or hands over to plugin/main.py.
"""

import time

_T0 = time.perf_counter()

from resources.lib.plugin.ask import filled

if __name__ == "__main__" and not filled():
    from resources.lib.shared import guimeter

    guimeter.install()

    from resources.lib.plugin.main import Main

    Main(t0=_T0)
