# author: realcopacetic

"""
Runs the skin's template build: merges mappings, hands each template folder to its
builder and writes the outputs. Called by service/monitor.py and the script actions.
"""

import json
from collections import Counter
from collections.abc import Callable
import os
import re
from pathlib import Path
from time import monotonic, sleep

import xbmcvfs

from resources.lib.builders.builder_config import BUILDER_CONFIG
from resources.lib.builders.runtime import RuntimeStateManager
from resources.lib.builders.substitution import Registry
from resources.lib.builders.templates import (
    cache_stamp,
    effective_mappings,
    load_template_data_from_source,
    write_template_cache,
)
from resources.lib.shared import logger as log
from resources.lib.shared.hash import file_hash, short_hash
from resources.lib.shared.json import JSONMerger, read_json, write_json
from resources.lib.shared.profiles import copies_folder, save_outputs
from resources.lib.shared.utilities import (
    ADDONDATA,
    FACTORY_PIECES,
    TEMPLATES,
    build_pieces_path,
    replace_file,
    resolver_cache_path,
    runtime_state_path,
    skin_id,
    skin_path,
)
from resources.lib.shared.xml import XMLDictConverter, XMLMerger, write_xml

# Seconds between the build's 1 ms sleeps: on Python 3.11 a thread of another
# interpreter (a new script's start) waits for the GIL until this one blocks.
GIL_SHARE_SECS = 0.05
# Seconds a build for a profile that isn't loaded sleeps instead, so it takes half a
# core at most while Kodi is in use.
QUIET_SECS = 0.05
# The builders and every shared module they import, directly or through another
# (tests/builder_offline.py checks the list), in resources/lib.
BUILD_CODE = (
    "builders/*.py",
    "shared/genres.py",
    "shared/hash.py",
    "shared/json.py",
    "shared/logger.py",
    "shared/notices.py",
    "shared/profiles.py",
    "shared/sqlite.py",
    "shared/utilities.py",
    "shared/xml.py",
)


class BuildStopped(Exception):
    """A build for a profile that isn't loaded was told to stop, or can't be right."""


def code_stamp() -> str:
    """
    Digest of the Python code a build runs (BUILD_CODE), by content: an edited builder
    reuses no piece it made before, while an update that leaves it alone reuses them all.

    :return: Short hex digest.
    """
    lib = Path(__file__).parents[1]
    files = sorted(path for pattern in BUILD_CODE for path in lib.glob(pattern))
    digests = [(path.relative_to(lib).as_posix(), file_hash(path)) for path in files]
    return short_hash(repr(digests), 12)


def pieces_key() -> str:
    """
    What a kept build must share with this one: the skin and the build code. Not
    cache_stamp, which every update changes (versions, template times).
    """
    return f"{skin_id(skin_path())}/{code_stamp()}"


def adopt_factory_pieces() -> None:
    """
    Give a profile the build the skin ships, if this build code made it and not the
    profile's last one (a new profile, a helper update), so only the groups that differ
    are made. A build checks each by content; one that asked Kodi is never reused.
    """
    own = Path(build_pieces_path())
    # The key comes first in the file, so another build's isn't parsed.
    key = json.dumps({"key": pieces_key()})[:-1].encode()
    try:
        if own.exists():
            with open(own, "rb") as file:
                if file.read(len(key)) == key:
                    return
        content = Path(skin_path(FACTORY_PIECES)).read_bytes()
        if content.startswith(key):
            replace_file(own, content)
    except OSError as e:
        log.debug(f"adopt_factory_pieces → none adopted: {e}")


def output_path(config: dict, copies: Path | None = None) -> str:
    """
    Where a builder's output goes: the active skin's folder, or a profile's copies.

    :param config: The builder's BUILDER_CONFIG entry.
    :param copies: A profile's folder of output copies.
    :return: Absolute path.
    """
    live = skin_path(config["write_path"])
    return str(copies / Path(live).name) if copies else live


def output_digests(copies: Path | None = None) -> dict[str, str]:
    """
    Digest of each builder output in the active skin's folder, which every Kodi
    profile shares (each has its own state and cache); a missing output is absent.

    :param copies: A profile's folder of output copies, to read those instead.
    :return: {builder name: SHA-256 hex digest of the file}.
    """
    return {
        builder: digest
        for builder, config in BUILDER_CONFIG.items()
        if (digest := file_hash(output_path(config, copies)))
    }


def output_stats() -> tuple[tuple[int, int] | None, ...]:
    """
    Size and modified time of each builder output (None when missing): a cheap poll
    for outputs replaced from outside, as by a zip of the same skin version.
    """
    stats = []
    for config in BUILDER_CONFIG.values():
        try:
            stat = os.stat(skin_path(config["write_path"]))
            stats.append((stat.st_size, stat.st_mtime_ns))
        except FileNotFoundError:
            stats.append(None)
    return tuple(stats)


class _Reads(Registry):
    """
    The mapping registry, noting each mapping a builder looks up in it, and as
    ``name#state`` each whose runtime rows a reach read.
    """

    def __init__(self, mappings: dict, rows) -> None:
        super().__init__(mappings, rows)
        self.read = set()

    def fields(self, mapping: str, item: str) -> dict:
        """Registry.fields, noting a reach into a dynamic mapping's rows."""
        if self[mapping].get("mode") == "dynamic":
            self.read.add(f"{mapping}#state")
        return super().fields(mapping, item)

    def __getitem__(self, name: str):
        self.read.add(name)
        return super().__getitem__(name)

    def __contains__(self, name: object) -> bool:
        self.read.add(name)
        return super().__contains__(name)

    def get(self, name: str, default=None):
        self.read.add(name)
        return super().get(name, default)


class BuildElements:
    """
    Builds and writes processed data for skin elements like expressions and settings.
    Handles data merging across mappings and delegates processing to builder modules.
    """

    def __init__(
        self,
        builders_to_run: list[str] | None = None,
        folder: Path | None = None,
        stopped: Callable[[], bool] | None = None,
    ):
        """
        Load templates, read the cache stamp once for the whole check, and prepare
        the runtime manager and this build's record: its groups, those built afresh,
        the builders whose output changed and each builder's seconds.

        :param builders_to_run: Subset of builders to run; default is all.
        :param folder: Another profile's add-on data: build its copies, not the skin's.
        :param stopped: With folder, asked as it builds: True ends it (BuildStopped).
        """
        self.selected = (
            list(BUILDER_CONFIG.keys()) if builders_to_run is None else builders_to_run
        )
        self.folder = folder or ADDONDATA
        self.copies = copies_folder(folder) if folder else None
        self.stopped = stopped
        self.templates = skin_path(TEMPLATES)
        self.stamp = cache_stamp()
        (
            self.all_mappings,
            self.configs_data,
            self.controls_data,
        ) = load_template_data_from_source(self.templates)

        # Not key-sorted: builders loop over a mapping's dicts in file order.
        self.mapping_digests = {
            name: short_hash(json.dumps(mapping, default=str), 16)
            for name, mapping in self.all_mappings.items()
        }
        self.runtime_manager = RuntimeStateManager(
            mappings=self.all_mappings,
            configs_data=self.configs_data,
            controls_data=self.controls_data,
            state_path=runtime_state_path(self.folder),
            mirrors=not folder,
        )
        self.pieces, self.fresh, self.changed = {}, set(), set()
        self.states = {}
        self.spent = Counter()
        self.paused = monotonic()

    def _merged_inputs(self):
        """
        Yield (mapping_name, items_data) pairs across JSON and XML inputs
        for the selected builders.
        """
        json_merger = JSONMerger(
            base_folder=Path(self.templates),
            subfolders=self.selected,
            grouping_key="mapping",
        )
        yield from json_merger.yield_merged_data()

        if "includes" not in self.selected:
            return

        read_kwargs = BUILDER_CONFIG["includes"]["read_kwargs"]
        xml_merger = XMLMerger(
            base_folder=Path(self.templates),
            subfolders=["includes"],
            **read_kwargs,
        )
        for mapping_name, xml_root in xml_merger.yield_merged_data():
            yield mapping_name, XMLDictConverter(xml_root, **read_kwargs).xml_to_dict()

    def _process_builders(self, pieces: dict) -> dict:
        """
        Run each selected builder against its inputs, partitioning template elements
        by their effective mapping (``templates_from`` override). A group whose
        state, templates and the mappings it read are unchanged takes its output from
        ``pieces``.

        :param pieces: {group: [key, output, {mapping read: digest}]}, last build's.
        :return: Dict of {builder_name: {key: value}}; self.pieces holds the groups.
        """
        values_to_write = {}
        seen = Counter()
        for mapping_name, items_data in self._merged_inputs():
            for builder, builder_elements in (items_data or {}).items():
                if builder not in BUILDER_CONFIG:
                    continue
                partitioned = self._partition_by_mapping(mapping_name, builder_elements)
                target = values_to_write.setdefault(builder, {})
                for effective, elements in partitioned.items():
                    group = f"{builder}/{mapping_name}/{effective}"
                    seen[group] += 1
                    group += f"/{seen[group]}"
                    content = short_hash(json.dumps(elements, default=str), 16)
                    own = self.mapping_digests.get(effective, "")
                    fields = self._fields_named(effective, elements)
                    rows = self._read_digest(f"{effective}#state", fields)
                    state = f"{rows}/{content}/{own}"
                    piece = pieces.get(group)
                    if not piece or piece[0] != state or self._moved(piece[2], fields):
                        self.fresh.add(group)
                        built = self._build_group(
                            builder, effective, elements, state, fields
                        )
                        if not piece or built[1] != piece[1]:
                            self.changed.add(builder)
                        piece = built
                    self.pieces[group] = piece
                    self._merge_processed(target, piece[1], builder)
        return values_to_write

    def _build_group(
        self,
        builder: str,
        mapping: str,
        elements: dict,
        state: str,
        fields: frozenset[str],
    ) -> list:
        """
        Run one builder over a group's templates, sleeping a moment whenever
        GIL_SHARE_SECS have passed since the last sleep.

        :param builder: A BUILDER_CONFIG key.
        :param mapping: The group's effective mapping.
        :param elements: {template_name: template_data}.
        :param state: The group's key: state digest, templates and mapping digest.
        :param fields: The runtime fields the group may read (``_fields_named``).
        :return: [state, {key: value}, {mapping read: digest}]; state None if a
            filter asked Kodi, which only the loaded profile's build may do.
        """
        started = monotonic()
        registry = _Reads(self.all_mappings, self.runtime_manager.item_fields)
        instance = BUILDER_CONFIG[builder]["module"](
            mapping,
            self.all_mappings.get(mapping, {}),
            self.runtime_manager,
            registry=registry,
        )
        processed = {}
        for key, value in elements.items():
            for d in instance.process_elements(key, value):
                processed.update(d)
            if monotonic() - self.paused > GIL_SHARE_SECS:
                self._pause()
        self.spent[builder] += monotonic() - started
        if self.copies and instance.rules.asked_kodi:
            raise BuildStopped(f"{builder}/{mapping} asks Kodi")
        reads = {
            name: self._read_digest(name, fields) for name in sorted(registry.read)
        }
        return [None if instance.rules.asked_kodi else state, processed, reads]

    def _pause(self) -> None:
        """Sleep a moment; a build for another profile longer, or end if told to."""
        if self.copies and self.stopped():
            raise BuildStopped("told to")
        sleep(QUIET_SECS if self.copies else 0.001)
        self.paused = monotonic()

    def _moved(self, reads: dict[str, str], fields: frozenset[str]) -> bool:
        """
        Whether a mapping, or the runtime rows of one, that a group read from the
        registry changed since it was built.

        :param reads: {mapping name, or ``name#state``: digest when built}.
        :param fields: The runtime fields the group may read (``_fields_named``).
        :return: True when any differs (or is gone).
        """
        return any(self._read_digest(n, fields) != d for n, d in reads.items())

    def _read_digest(self, name: str, fields: frozenset[str]) -> str:
        """
        Digest of a registry read: a mapping's definition, or for ``name#state``
        its runtime rows' fields.

        :param name: As ``_Reads.read`` holds it.
        :param fields: The runtime fields the group may read (``_fields_named``).
        :return: Short hex digest, or "".
        """
        mapping, state, _ = name.partition("#")
        if state:
            key = mapping, fields
            if key not in self.states:
                self.states[key] = self._state_digest(mapping, fields)
            return self.states[key]
        return self.mapping_digests.get(mapping, "")

    def _fields_named(self, mapping: str, elements: dict) -> frozenset[str]:
        """
        The runtime fields a group may read: every word its templates and its
        mapping's metadata and tokens write, so a field read must be named whole.

        :param mapping: The group's effective mapping.
        :param elements: {template_name: template_data}.
        :return: Field names, with the item and parent every row keys on.
        """
        definition = self.all_mappings.get(mapping, {})
        text = json.dumps(
            [elements, definition.get("metadata"), definition.get("tokens")],
            default=str,
        )
        return frozenset({"mapping_item", "parent", *re.findall(r"\w+", text)})

    def _state_digest(self, mapping: str, fields: frozenset[str]) -> str:
        """
        Digest of a dynamic mapping's runtime rows, each resolved with its config
        defaults and cut to the given fields; empty for a static mapping, whose output
        never moves. A setting no template names (one a skin reads) rebuilds nothing.

        :param mapping: An effective mapping name.
        :param fields: The runtime fields the group may read (``_fields_named``).
        :return: Short hex digest, or "".
        """
        if self.all_mappings.get(mapping, {}).get("mode") != "dynamic":
            return ""
        manager = self.runtime_manager
        rows = [
            (
                index,
                {
                    k: v
                    for k, v in manager.resolved_entry(mapping, index).items()
                    if k in fields
                },
            )
            for index, _ in manager.live_rows(mapping)
        ]
        return short_hash(json.dumps(rows, sort_keys=True), 16)

    @staticmethod
    def _partition_by_mapping(default_mapping: str, elements):
        """
        Group template elements by effective mapping. ``templates_from``
        accepts a mapping name or a list (one expansion per listed mapping).

        :param default_mapping: The input file's declared mapping.
        :param elements: {template_name: template_data} for one file group.
        :return: {mapping_name: {template_name: template_data}}.
        """
        grouped = {}
        for name, data in elements.items():
            for mapping in effective_mappings(default_mapping, data):
                grouped.setdefault(mapping, {})[name] = data
        return grouped

    @staticmethod
    def _merge_processed(target, processed, builder: str) -> None:
        """
        Merge builder output, warning on same-name collisions with
        differing values (Kodi resolves first-wins; the build is last-wins).

        :param target: Accumulated output dict for this builder, mutated.
        :param processed: New output to merge in.
        :param builder: Builder name for the log line.
        """
        for key, value in processed.items():
            if key in target and target[key] != value:
                log.warning(
                    f"BuildElements → duplicate {builder} output '{key}' "
                    f"overwritten — disambiguate names via tokens"
                )
            target[key] = value

    @log.duration
    def run(self) -> bool:
        """
        Execute the build pipeline. Drops the template cache, so a failed build
        retries next start; seeds missing state mappings, runs the selected builders
        (reusing the last build's unchanged groups), writes the outputs that changed and
        keeps this profile's copy of them. Another profile's build writes only its copies
        and may reuse the loaded profile's groups, which the same checks clear.

        :return: True when any output file was written.
        """
        xbmcvfs.delete(resolver_cache_path(self.folder))
        self.runtime_manager.initialize_runtime_state()
        key = pieces_key()
        whole = len(self.selected) == len(BUILDER_CONFIG)
        last = read_json(build_pieces_path(self.folder), {}) if whole else {}
        if borrowed := bool(self.copies) and last.get("key") != key:
            last = read_json(build_pieces_path(), {})
        if last.get("key") != key or not isinstance(last.get("pieces"), dict):
            last = {}
        pieces = last.get("pieces", {})
        values_to_write = self._process_builders(pieces)
        # A group whose templates are gone leaves its builder's output too.
        self.changed |= {
            group.partition("/")[0] for group in pieces.keys() - self.pieces.keys()
        }
        log.info(
            f"{self.__class__.__name__} → built {len(self.fresh)} of "
            f"{len(self.pieces)} template groups"
            + "".join(f", {name} {secs:.2f} s" for name, secs in self.spent.items())
        )

        kept = last.get("outputs", {})
        on_disk = output_digests(self.copies)
        # Digests of the bytes this build made, not the folder's: another build (a
        # second profile, an overlapping script) may write there after this one.
        made, written = {}, False
        for builder, builder_data in values_to_write.items():
            log.debug(
                f"{self.__class__.__name__} → {builder} → "
                f"{len(builder_data)} entries generated"
            )
            if builder in self.changed or kept.get(builder, "") != on_disk.get(builder):
                # Finished only to write: an unchanged output skips the fold.
                self._pause()
                finished = BUILDER_CONFIG[builder].get("finish", dict)(builder_data)
                wrote, made[builder] = self._write_file(finished, builder)
                written |= wrote
            else:
                made[builder] = kept[builder]

        write_template_cache(
            self.all_mappings,
            self.configs_data,
            self.controls_data,
            self.stamp,
            {**on_disk, **made},
            self.runtime_manager.state_digest,
            resolver_cache_path(self.folder),
        )
        if not self.copies:
            save_outputs()
        if whole and (self.fresh or borrowed or made != kept):
            content = {"key": key, "outputs": made, "pieces": self.pieces}
            write_json(build_pieces_path(self.folder), content, indent=None)
        return written

    def _write_file(self, processed_data, builder_name: str) -> tuple[bool, str]:
        """
        Write builder output to disk, its names in case-blind order, through its
        BUILDER_CONFIG entry's to_xml.

        :param processed_data: Dictionary containing processed builder output.
        :param builder_name: A BUILDER_CONFIG key, as _process_builders gives it.
        :return: True when the file was written, and the bytes' SHA-256 hex digest.
        """
        builder_info = BUILDER_CONFIG[builder_name]
        write_path = output_path(builder_info, self.copies)
        ordered = dict(sorted(processed_data.items(), key=lambda kv: kv[0].casefold()))
        written, digest = write_xml(write_path, builder_info["to_xml"](ordered))
        if written:
            log.info(f"{builder_name.capitalize()} saved to XML file: {write_path}")
        return written, digest
