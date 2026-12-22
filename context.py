# author: realcopacetic

"""
Context-menu entry: runs a script action on the clicked library item,
passing its id, media type and path.
"""

import sys

from resources.lib.script.actions import REGISTRY
from resources.lib.shared import logger as log
from resources.lib.shared.parser import parse_script_argv

if __name__ == "__main__":
    # Kodi passes a context item [addon_id, args], args in RunScript's comma syntax.
    params = parse_script_argv([sys.argv[0], *sys.argv[1].split(",")])
    music = sys.listitem.getMusicInfoTag()
    tag = music if music.getMediaType() else sys.listitem.getVideoInfoTag()
    # Year nodes report a media type of year or originalyear.
    year = tag.getMediaType().endswith("year")
    action = params.pop("action")
    try:
        REGISTRY[action](
            id=str(tag.getYear() if year else tag.getDbId()),
            type="year" if year else tag.getMediaType(),
            path=sys.listitem.getPath(),
            **params,
        )
    except Exception:
        log.exception(f"Action '{action}' raised with params {params}")
        # A tester with the add-on's debug logging on still gets Kodi's notice.
        if log.debug_logging():
            raise
