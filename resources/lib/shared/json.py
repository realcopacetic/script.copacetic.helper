# author: realcopacetic

"""
JSON files: read_json and write_json for one file, json_files for a folder's, and
JSONMerger, which merges a folder's. Called by builders/, service/ (clashes, games)
and shared/speed_dial.py.
"""

import json
from pathlib import Path
from typing import Any, Iterator

from resources.lib.shared import logger as log
from resources.lib.shared.utilities import replace_file


def read_json(path: str | Path, default: Any = None) -> Any:
    """
    What a JSON file holds; default when it's missing or can't be read (logged).

    :param path: The file.
    :param default: The answer for a missing or unreadable file.
    :return: The file's content, or default.
    """
    try:
        with open(path, "r", encoding="utf-8") as file:
            return json.load(file)
    except FileNotFoundError:
        return default
    except json.JSONDecodeError as e:
        log.error(f"read_json → Error parsing {path}: {e}")
    except OSError as e:
        log.warning(f"read_json → Error reading {path}: {e}")
    return default


def json_files(folder: Path) -> Iterator[tuple[Path, Any]]:
    """
    A folder's .json files in name order, each with its content; one that can't be
    read is left out.

    :param folder: The folder; none when it's missing.
    :return: (path, content) pairs.
    """
    for path in sorted(folder.glob("*.json")):
        if (content := read_json(path)) is not None:
            yield path, content


def write_json(path: str | Path, content: Any, indent: int | None = 4) -> None:
    """
    Write content as JSON atomically (replace_file), so a crash mid-write can't
    truncate the file; a failure is logged.

    :param path: The file.
    :param content: JSON-serialisable data.
    :param indent: Spaces per level; None writes it on one line, five times faster.
    """
    try:
        replace_file(Path(path), json.dumps(content, indent=indent).encode())
    except (OSError, TypeError, ValueError) as e:
        log.error(f"write_json → Error updating JSON file '{path}' --> {e}")
    else:
        log.info(f"write_json → JSON file '{path}' updated successfully.")


class JSONMerger:
    """
    Merges the JSON files of several folders, lazily: (key, content) pairs that
    callers wrap in dict() if they need them at once.
    """

    def __init__(
        self,
        base_folder: str | Path,
        subfolders: list[str],
        grouping_key: str | None = None,
    ) -> None:
        """
        :param base_folder: Root folder path.
        :param subfolders: Subfolder names to read, in order.
        :param grouping_key: A key each file names its group by (e.g. "mapping").
        """
        self.base_folder = base_folder
        self.subfolders = subfolders or []
        self.grouping_key = grouping_key

    def _merge_json_files(self, folder_path: Path):
        """
        Lazily merges JSON data from a single folder.

        :param folder_path: Path to a subfolder containing JSON files.
        :yields: (grouping_key, content) or (key, value) pairs.
        """
        for file_path, content in json_files(folder_path):
            if self.grouping_key:
                key = content.get(self.grouping_key)
                if not key:
                    log.debug(
                        f"{self.__class__.__name__} → Missing '{self.grouping_key}' key in {file_path}. Skipping file."
                    )
                    continue
                filtered = {k: v for k, v in content.items() if k != self.grouping_key}
                yield key, filtered
            else:
                yield from content.items()

    def yield_merged_data(self):
        """
        Lazily yields all JSON mappings across the configured subfolders.

        :yields: (mapping_key, content) tuples.
        """
        for subfolder in self.subfolders:
            yield from self._merge_json_files(Path(self.base_folder) / subfolder)
