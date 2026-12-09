# author: realcopacetic

"""
Words the script and the service share: what the script's actions send the service
(JSONRPC.NotifyAll, heard in service/monitor.py) for art_artist's step
(art_details.step_artist), a folder walk, stop_rewatch's bar and a cleared cache's
lists, and the scan and cache versions' Home properties. Import-free, so either side
reads them without loading more.
"""

# Moved by the service at a scan's end; cleared before each ReloadSkin and at
# service start, so a reloaded skin's empty lists don't fetch each one twice.
SCAN_VERSIONS = {
    "VideoLibrary": "scan_version_video",
    "AudioLibrary": "scan_version_music",
}

# The word art_artist sends the service to take this step.
ARTIST_STEP = "artist_step"
# A marked folder for the service to walk (art_details.walk).
ART_WALK = "art_walk"

# The word the action sends the service to serve the bar.
REWATCH_STOPPED = "rewatch_stopped"

# The word Clear add-on cache sends the service once the images are deleted, so the
# lists holding them are served again (Server.refill).
CACHE_CLEARED = "cache_cleared"
# Home's copy of the count of Clears, set by Clear and at service start, for a skin to
# put in a plugin path that makes images, so the path changes with each Clear.
CACHE_VERSION = "cache_version"
