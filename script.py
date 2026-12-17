# author: realcopacetic

"""
RunScript entry: hands the call to script/main.py, which runs the named action
from script/actions.py.
"""

from resources.lib.shared import guimeter

guimeter.install()

from resources.lib.script.main import Main
from resources.lib.script.actions import REGISTRY

if __name__ == "__main__":
    Main(REGISTRY)
