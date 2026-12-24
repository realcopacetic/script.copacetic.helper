# author: realcopacetic

"""
Template loading for the resolvers: the build writes a consolidated cache, which
the dynamic editor reads on open, falling back to the source folders on a miss.
"""

from pathlib import Path

from resources.lib.shared import logger as log
from resources.lib.shared.genres import genre_mapping
from resources.lib.shared.hash import short_hash
from resources.lib.shared.json import JSONMerger, read_json, write_json
from resources.lib.shared.utilities import (
    ADDON,
    TEMPLATES,
    json_call,
    resolver_cache_path,
    skin_id,
    skin_path,
    skin_version,
)

_CACHE_VERSION = "2"


def effective_mappings(default_mapping: str, template: dict) -> list[str]:
    """
    Mappings a template serves: its ``templates_from`` (a name or a list), else
    its file's mapping.

    :param default_mapping: The input file's declared mapping.
    :param template: Template data.
    :return: Mapping names in declared order.
    """
    declared = template.get("templates_from") or default_mapping
    return [declared] if isinstance(declared, str) else declared


def cache_stamp() -> str:
    """
    Identity of the cache: schema version, the loaded skin's id and version (from
    its folder: lookandfeel.skin changes first on a switch), the running helper's,
    and its template files' sizes and times: an edit needs no version bump.

    :return: Stamp string, e.g. ``2/skin.copacetic2/2.0.1/1.1.13/<digest>``.
    """
    skin = skin_path()
    helper = ADDON.getAddonInfo("version")
    files = sorted(
        (str(path), stat.st_size, stat.st_mtime_ns)
        for path in Path(skin, TEMPLATES).rglob("*")
        if path.is_file() and (stat := path.stat())
    )
    templates = short_hash(repr(files), 12)
    return "/".join(
        (_CACHE_VERSION, skin_id(skin), skin_version(skin), helper, templates)
    )


def cache_is_current(
    stamp: str, outputs: dict[str, str], state: str | None = None
) -> bool:
    """
    True when the resolver cache exists, matches ``stamp``, and its build wrote every
    output now on disk: Kodi profiles share the skin's outputs but not the cache.

    :param stamp: The check's cache_stamp(), read once so compare and write agree.
    :param outputs: output_digests() of the outputs on disk; missing ones are absent.
    :param state: The runtime state's digest now, to compare with the build's too.
    :return: True when the stamp matches and nothing compared changed since the build.
    """
    cache = read_json(resolver_cache_path(), {})
    # Empty before outputs were recorded.
    built = cache.get("outputs", {})
    return (
        cache.get("stamp") == stamp
        and outputs.items() <= built.items()
        and state in (None, cache.get("state"))
    )


def load_template_data(base_folder: str) -> tuple[dict, dict, dict]:
    """
    Load merged mappings, configs, and controls templates. Reads from the
    consolidated resolver cache when present; falls back to walking source
    folders. Used by the Dynamic Editor and any other read-side caller.

    :param base_folder: Skin extras builders folder root.
    :return: (mappings, configs_data, controls_data) as nested dicts.
    """
    cache = read_json(resolver_cache_path(), {})
    if cache.get("stamp") == cache_stamp():
        return (
            cache.get("mappings", {}),
            cache.get("configs", {}),
            cache.get("controls", {}),
        )
    if cache:
        log.info(
            "load_template_data: resolver cache stamp mismatch — "
            "reading templates from source"
        )
    return load_template_data_from_source(base_folder)


def _library_genres() -> list[str]:
    """
    The music library's genre names, so the genre icons test only for those.

    :return: Genre labels; empty for no music library.
    """
    reply = json_call("AudioLibrary.GetGenres", parent="library_genres")
    return [row["label"] for row in reply.get("result", {}).get("genres", [])]


def load_template_data_from_source(base_folder: str) -> tuple[dict, dict, dict]:
    """
    Walk source template folders directly. Used by the build pipeline (which
    writes a fresh cache after) and as the cache-miss fallback. The helper's
    music_genres comes first, so a skin's own of that name wins.

    :param base_folder: Skin extras builders folder root.
    :return: (mappings, configs_data, controls_data) as nested dicts.
    """
    from resources.lib.builders.builder_config import (
        CONFIGS_FOLDER,
        CONTROLS_FOLDER,
        MAPPINGS_FOLDER,
    )

    mappings_merger = JSONMerger(
        base_folder=base_folder, subfolders=[MAPPINGS_FOLDER], grouping_key=None
    )
    mappings = {
        "music_genres": genre_mapping(_library_genres()),
        **dict(mappings_merger.yield_merged_data()),
    }
    configs_data = _templates_by_mapping(base_folder, CONFIGS_FOLDER)
    controls_data = _templates_by_mapping(base_folder, CONTROLS_FOLDER)
    return mappings, configs_data, controls_data


def _templates_by_mapping(base_folder: str, folder: str) -> dict:
    """
    Merge a resolver folder's templates (each file's section named as the folder),
    filing each template under every mapping in ``effective_mappings``.

    :param base_folder: Skin extras builders folder root.
    :param folder: Subfolder and section name, ``configs`` or ``controls``.
    :return: {mapping_name: {tpl_name: tpl_data}}.
    """
    data = {}
    merger = JSONMerger(
        base_folder=base_folder, subfolders=[folder], grouping_key="mapping"
    )
    for mapping_name, content in merger.yield_merged_data():
        for name, template in (content.get(folder) or {}).items():
            for mapping in effective_mappings(mapping_name, template):
                data.setdefault(mapping, {})[name] = template
    return data


def write_template_cache(
    mappings: dict,
    configs_data: dict,
    controls_data: dict,
    stamp: str,
    outputs: dict[str, str],
    state: str,
    path: str,
) -> None:
    """
    Write the consolidated template cache to disk for fast editor startup.

    :param mappings: Merged mappings dict (built-in + custom).
    :param configs_data: {mapping_name: {tpl_name: tpl_data}}.
    :param controls_data: {mapping_name: {tpl_name: tpl_data}}.
    :param stamp: The build's cache_stamp().
    :param outputs: {builder: digest} of each output as this build left it.
    :param state: Digest of the runtime state the build read.
    :param path: The built profile's resolver_cache_path().
    """
    write_json(
        path,
        {
            "stamp": stamp,
            "outputs": outputs,
            "state": state,
            "mappings": mappings,
            "configs": configs_data,
            "controls": controls_data,
        },
    )
    log.debug(f"write_template_cache: cache written to {path}")
