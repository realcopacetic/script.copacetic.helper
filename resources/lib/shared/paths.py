# author: realcopacetic

"""
Folder paths as Kodi shows them: a folder's path with its separator, a path without
its user details, whether a listed folder shows a file and whether a folder's
subfolders are named paths. Called by shared/art_details.py, plugin/areas/ (labels,
metadata) and script/actions.py.
"""

import re

# Protocols whose folders hold their children by name: a listing's names make paths.
WALKABLE = frozenset(
    ("", "file", "special", "smb", "nfs", "dav", "davs", "ftp", "sftp")
)
_USER = re.compile(r"^([a-z][a-z0-9+.-]*://)[^/@]*@", re.I)


def folder(path: str) -> str:
    """A folder's path ending in its separator, so a prefix is a whole folder."""
    if path.endswith(("/", "\\")):
        return path
    return path + ("\\" if "\\" in path and "/" not in path else "/")


def without_user(path: str) -> str:
    """A path as Kodi shows it (ListItem.FolderPath): no user name or password."""
    return _USER.sub(r"\1", path)


def shown_by(path: str, listed: str) -> bool:
    """
    Whether the folder a window lists (Container.FolderPath; empty for its sources)
    shows a file: the file is in it, or in a folder of its own, maybe newly made.
    """
    parent = path[: max(path.rfind("/"), path.rfind("\\")) + 1]
    cut = max(parent.rfind("/", 0, -1), parent.rfind("\\", 0, -1)) + 1
    return bool(listed) and folder(listed) in map(without_user, (parent, parent[:cut]))


def walkable(path: str) -> bool:
    """
    Whether a folder's subfolders are its path and their names, so a walk lists real
    folders: not a multipath://, upnp:// or plugin:// folder, nor an archive's.
    """
    scheme, found, _ = path.partition("://")
    return (scheme.lower() if found else "") in WALKABLE
