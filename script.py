# author: realcopacetic

"""
RunScript entry: hands the call to script/main.py, which runs the named action
from script/actions.py.
"""

import sys

from resources.lib.plugin.ask import SCRIPT, filled

SEED = "action=roll_seed"

if __name__ == "__main__" and not (
    SEED in sys.argv and filled("-1", SCRIPT + "\x1f".join(sys.argv))
):
    from resources.lib.shared import guimeter

    guimeter.install()

    from resources.lib.script.main import Main
    from resources.lib.script.actions import REGISTRY

    Main(REGISTRY)
