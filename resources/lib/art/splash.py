# author: realcopacetic

"""
Splash and login-screen backgrounds: blurred fanart saved in the master profile's
add-on data for every profile. Used by service/monitor.py, slideshow.py and the
script actions.
"""

import filecmp
import re
import xml.etree.ElementTree as ET
from collections.abc import Callable
from pathlib import Path

import xbmc
import xbmcvfs

from resources.lib.art import policy
from resources.lib.art.editor import ImageEditor
from resources.lib.art.opts import ArtOpts
from resources.lib.shared import logger as log
from resources.lib.shared.logger import ADDON_ID
from resources.lib.shared.profiles import PROFILES
from resources.lib.shared.utilities import create_dir

# In the master profile's add-on data, as the login screen runs as master and the
# splash opens before the service; the skin reads these paths by profile name.
SHARED = f"special://masterprofile/addon_data/{ADDON_ID}/"
LOGIN_BLURS = f"{SHARED}login/"
SPLASH_BLUR = f"{SHARED}splash.jpg"
# One per profile by name, so a switch can show the incoming profile's own picture.
PROFILE_SPLASHES = f"{SHARED}splash/"
# Characters some file systems refuse in a file name.
UNSAFE = re.compile(r'[\\/:*?"<>|]')


def blur(processor: Callable, url: str) -> str | None:
    """
    An image's background blur at the default radius, through the shared art cache.

    :param processor: An ImageEditor's image_processor.
    :param url: The image's path or URL.
    :return: Path of the blurred file, or None.
    """
    opts = ArtOpts.from_params(
        {"background_url": url, "background_blur": "true"}, "background"
    )
    return processor(
        jobs={"background": policy.ART_PROCESS_MAP["background"]},
        art_opts={"background": opts},
    ).get("background")


def place(source: str, dest: str) -> bool | None:
    """
    Copy a file over dest unless dest already holds its bytes.

    :param source: File to copy.
    :param dest: Where the skin reads it, as the skin names it.
    :return: True when written, None when dest already held it, False on failure.
    """
    path = Path(xbmcvfs.translatePath(dest))
    if path.is_file() and filecmp.cmp(source, path, shallow=False):
        return None
    create_dir(f"{path.parent}/")
    if not xbmcvfs.copy(source, str(path)):
        log.warning(f"splash → Unable to copy {source} → {dest}")
        return False
    return True


def refresh(urls: list[str]) -> None:
    """
    Drop this profile's cached copies of rewritten or removed files: Kodi rechecks
    a cached image's file at most once a day (CTextureDatabase::GetCachedTexture).

    :param urls: The files as the skin names them.
    """
    if urls:
        from resources.lib.script.library import remove_textures

        remove_textures(urls)


def bake_profiles() -> None:
    """
    Blur each profile's picture into LOGIN_BLURS by its name, for the login screen
    and the splash after it; a profile gone, renamed or without a picture loses its
    file. Stops when Kodi exits.
    """
    try:
        profiles = ET.parse(xbmcvfs.translatePath(PROFILES)).getroot().iter("profile")
    except (OSError, ET.ParseError) as error:
        log.debug(f"splash → No profiles to bake → {error}")
        return
    processor, monitor = ImageEditor().image_processor, xbmc.Monitor()
    keep, changed = set(), []
    for profile in profiles:
        if monitor.abortRequested():
            return
        name, thumb = profile.findtext("name", ""), profile.findtext("thumbnail", "")
        if not (name and thumb) or UNSAFE.search(name):
            continue
        dest = f"{LOGIN_BLURS}{name}.jpg"
        # A failed blur keeps the last one.
        keep.add(dest)
        if (blurred := blur(processor, thumb)) and place(blurred, dest):
            changed.append(dest)
    for file in Path(xbmcvfs.translatePath(LOGIN_BLURS)).glob("*.jpg"):
        if (url := f"{LOGIN_BLURS}{file.name}") not in keep:
            # Two bakes can race (window close and service).
            file.unlink(missing_ok=True)
            changed.append(url)
    refresh(changed)


def save_splash(processor: Callable, fanart: str, blurred: str | None = None) -> bool:
    """
    Save a slide's blur as SPLASH_BLUR and this profile's file in PROFILE_SPLASHES,
    the splash's picture at the next start: the blur given, else the fanart blurred
    at the default radius. A name the file system refuses gets no profile file.

    :param processor: An ImageEditor's image_processor.
    :param fanart: The slide's fanart URL.
    :param blurred: The slide's own blur file, saved as it is.
    :return: Whether SPLASH_BLUR holds it.
    """
    if not (blurred := blurred or blur(processor, fanart)):
        return False
    dests = _splashes()
    written = [place(blurred, dest) for dest in dests]
    refresh([dest for dest, done in zip(dests, written) if done])
    return written[0] is not False


def drop_splash() -> None:
    """Remove save_splash's files, as their picture may be one a new age tier hides."""
    dests = _splashes()
    for dest in dests:
        Path(xbmcvfs.translatePath(dest)).unlink(missing_ok=True)
    refresh(dests)


def _splashes() -> list[str]:
    """
    The files a slide is saved to.

    :return: SPLASH_BLUR, then this profile's, unless a file system refuses its name.
    """
    name = xbmc.getInfoLabel("System.ProfileName")
    if name and not UNSAFE.search(name):
        return [SPLASH_BLUR, f"{PROFILE_SPLASHES}{name}.jpg"]
    return [SPLASH_BLUR]
