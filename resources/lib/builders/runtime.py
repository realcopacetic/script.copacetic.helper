# author: realcopacetic

"""
Runtime state for the dynamic editor: RuntimeStateManager reads, seeds and writes
the skin's runtime state file and holds the configs and controls resolvers.
"""

import json
import uuid
from collections import Counter, defaultdict
from itertools import count
from pathlib import Path

import xbmcvfs
from xbmc import executebuiltin

from resources.lib.builders.resolver import ConfigsResolver, ControlsResolver
from resources.lib.builders.substitution import Registry, TokenError, render
from resources.lib.builders.templates import load_template_data
from resources.lib.shared import logger as log
from resources.lib.shared.hash import short_hash
from resources.lib.shared.json import read_json, write_json
from resources.lib.shared.utilities import (
    TEMPLATES,
    condition,
    expand_localize,
    infolabel,
    resolver_cache_path,
    runtime_state_path,
    skin_path,
    skin_string,
)

# Deterministic default-entry ids: a clean reseed reproduces the same runtime_ids,
# so baked XML references stay valid.
RUNTIME_ID_NAMESPACE = uuid.uuid5(uuid.NAMESPACE_URL, "script.copacetic.helper")

# Fields every entry carries; a row with nothing else holds no user choice.
IDENTITY_FIELDS = frozenset({"runtime_id", "mapping_item", "parent"})

# The item an editor's Add inserts after a browse: its row holds its own fields, so
# it is live without being in the mapping's ``items``.
CUSTOM_ITEM = "custom"

# An own row: a second row for an item, for the one place where ``override_info`` (an
# infolabel) reads ``override_value``; ``override`` names the skin string holding it.
OVERRIDE_INFO = "override_info"
OVERRIDE_VALUE = "override_value"

# Kodi's two spellings of the playlist folders: a playlist keeps the one it was opened
# by. An own row holds the second, and its ``override_alias`` skin string the first.
PLAYLIST_ALIASES = {
    "special://musicplaylists/": "special://profile/playlists/music/",
    "special://videoplaylists/": "special://profile/playlists/video/",
}


def allowed_value(value: object, config: dict) -> bool:
    """
    Whether a stored value is one of a config's items, or several of them joined by
    the config's separator (a multiselect's).

    :param value: The stored field value.
    :param config: The resolved config: items, and separator if it allows several.
    :return: True when the value stands.
    """
    items = config.get("items", ())
    if value in items:
        return True
    separator = config.get("separator")
    return bool(separator and isinstance(value, str)) and all(
        part in items for part in value.split(separator)
    )


class RuntimeStateManager:
    """
    Manages the skin's runtime state file plus configs and controls
    resolution. UUIDs provide stable, position-independent item identifiers.
    """

    def __init__(
        self,
        mappings: dict,
        configs_data: dict,
        controls_data: dict,
        state_path: str,
        mirrors: bool = True,
    ) -> None:
        """
        Initialise resolvers and runtime state handler.

        :param mappings: Dictionary containing all mappings.
        :param configs_data: {mapping_name: {tpl_name: tpl_data}}.
        :param controls_data: {mapping_name: {tpl_name: tpl_data}}.
        :param state_path: The skin's runtime state file, runtime_state_path().
        :param mirrors: Write skin mirrors; False for a profile that isn't loaded.
        """
        self._mappings = Registry(mappings, self.item_fields)
        self.configs = ConfigsResolver(self._mappings, configs_data)
        self.controls = ControlsResolver(self._mappings, controls_data)
        self.state_path = Path(state_path)
        self._mirrors = mirrors
        self._runtime_state_cache = None
        self._resolved_cache = {}
        self._substitutions_cache = {}
        self._reaching = set()
        self.state_version = 0

    @classmethod
    def from_templates(cls) -> "RuntimeStateManager":
        """
        Manager over the skin's templates (resolver cache first, else source)
        and its runtime state.
        """
        return cls(
            *load_template_data(skin_path(TEMPLATES)),
            state_path=runtime_state_path(),
        )

    @property
    def mappings(self) -> dict:
        """
        Retrieve merged mapping definitions.

        :return: Dict of mapping configurations.
        """
        return self._mappings

    @property
    def runtime_state(self) -> dict:
        """
        Load and return the current runtime state, ``{}`` when the file holds no
        object; a mapping whose value isn't a list reads as absent. Cached in
        memory; cache is invalidated after writes.

        :return: Dict of mapping_key → list of state entries.
        """
        if self._runtime_state_cache is None:
            loaded = read_json(self.state_path)
            self._runtime_state_cache = (
                {k: v for k, v in loaded.items() if isinstance(v, list)}
                if isinstance(loaded, dict)
                else {}
            )
        return self._runtime_state_cache

    @property
    def state_digest(self) -> str:
        """
        Digest of the runtime state as read, so a start finds one saved but not built.
        """
        return short_hash(json.dumps(self.runtime_state, sort_keys=True), 16)

    @property
    def exists(self) -> bool:
        """
        Check if the runtime state file exists on disk.

        :return: True if file exists.
        """
        return self.state_path.exists()

    def _write_and_invalidate(self, state: dict) -> None:
        """
        Write state to disk and invalidate the in-memory cache. When an unparseable
        file can't be set aside, it stays and the state is held in memory instead.

        :param state: Full runtime state dict to persist.
        """
        path = self.state_path
        held = None
        if path.exists() and not isinstance(read_json(path), dict):
            # The file holds no object: keep it, beside any earlier .bak, .bak1, …
            backups = (path.with_suffix(f".json.bak{n or ''}") for n in count())
            try:
                backup = path.replace(next(p for p in backups if not p.exists()))
            except OSError as e:
                log.error(
                    f"{self.__class__.__name__} → unreadable state left as is: {e}"
                )
                held = state
            else:
                log.error(
                    f"{self.__class__.__name__} → unreadable state kept as {backup}"
                )
        if held is None:
            write_json(path, state)
        self.reload_state()
        self._runtime_state_cache = held
        self._sync_skin_mirrors(state)

    def reload_state(self) -> None:
        """Discard cached state so next access re-reads from disk."""
        self._runtime_state_cache = None
        self._resolved_cache.clear()
        self._substitutions_cache.clear()
        self.state_version += 1

    def reconcile_skin_mirrors(self) -> None:
        """
        Reconcile every declared skin mirror against persisted state.
        Runs once per boot via initialize_runtime_state: writes sync live,
        but external edits (restores, skin-settings resets) don't.
        """
        self._sync_skin_mirrors(self.runtime_state)

    def _sync_skin_mirrors(self, state: dict) -> None:
        """
        Mirror declared fields to Kodi skin settings from the given state.
        Values are read resolved (stored or config default); the first entry
        carrying a field wins. Each own row's place goes to its skin string too.

        :param state: Full runtime state dict to mirror from.
        """
        if not self._mirrors:
            return
        for mapping_key, mapping in self.mappings.items():
            declared = mapping.get("skin_mirrors")
            if not declared:
                continue
            entries = state.get(mapping_key, [])
            for field, skin_name in declared.items():
                for entry in entries:
                    resolved = self._fill_defaults(mapping_key, entry)
                    if field in resolved:
                        self._apply_skin_mirror(skin_name, resolved[field])
                        break
        for name, value in self._override_strings(state).items():
            if infolabel(f"Skin.String({name})") != value:
                skin_string(name, value)

    @staticmethod
    def _override_strings(state: dict) -> dict[str, str]:
        """
        The skin strings own rows are matched by.

        :param state: Full runtime state dict.
        :return: Skin string name → the place it holds.
        """
        strings = {}
        for row in (row for rows in state.values() for row in rows):
            if "override" in row:
                strings[row["override"]] = value = row[OVERRIDE_VALUE]
            if "override_alias" in row:
                strings[row["override_alias"]] = next(
                    value.replace(folder, alias, 1)
                    for alias, folder in PLAYLIST_ALIASES.items()
                    if value.startswith(folder)
                )
        return strings

    def clear_override_strings(self, before: dict) -> None:
        """
        Clear the skin strings of own rows since removed. Only once no loaded XML reads
        them: an emptied one hides the view on screen.

        :param before: An earlier runtime state.
        """
        kept = self._override_strings(self.runtime_state)
        for name in self._override_strings(before).keys() - kept.keys():
            skin_string(name)

    @staticmethod
    def _apply_skin_mirror(name: str, value: object) -> None:
        """
        Idempotently write one mirrored value via Kodi skin builtins.
        Boolean-shaped values use SetBool/Reset; all others use SetString.

        :param name: Skin setting name.
        :param value: Mirrored value from runtime state.
        """
        text = str(value).lower() if isinstance(value, bool) else str(value)
        if text in ("true", "false"):
            desired = text == "true"
            if condition(f"Skin.HasSetting({name})") != desired:
                executebuiltin(
                    f"Skin.SetBool({name})" if desired else f"Skin.Reset({name})"
                )
                log.debug(f"skin_mirror: {name} → {text}")
        elif infolabel(f"Skin.String({name})") != text:
            skin_string(name, text)
            log.debug(f"skin_mirror: {name} → {text}")

    def _build_default_entry(
        self, mapping_key: str, item: str, deterministic: bool = False, repeat: int = 0
    ) -> dict:
        """
        Build the default entry for a single mapping_item: identity plus the
        structural ``parent`` ref only. All other metadata and config-field
        defaults resolve lazily at read time via ``resolved_entry``.

        :param mapping_key: Mapping group key.
        :param item: Mapping_item identifier.
        :param deterministic: Stable uuid5 id (seed/reset paths) vs random uuid4.
        :param repeat: Earlier rows of this item in the seed; 0 keeps the plain id.
        :return: Dict of identity fields (runtime_id, mapping_item, parent).
        """
        metadata = self.mappings[mapping_key].get("metadata", {}).get(item, {})
        if deterministic:
            name = f"{mapping_key}/{item}" + (f"/{repeat}" if repeat else "")
            runtime_id = str(uuid.uuid5(RUNTIME_ID_NAMESPACE, name))
        else:
            runtime_id = str(uuid.uuid4())

        return {
            "runtime_id": runtime_id,
            "mapping_item": item,
            **({"parent": metadata["parent"]} if "parent" in metadata else {}),
        }

    def _default_entries(self, mapping_key: str, items: list[str]) -> list[dict]:
        """
        Deterministic default entries for items in order. An item listed again (two
        rows of one preset) gets its repeat count in the id seed, so ids stay unique.

        :param mapping_key: Mapping group key.
        :param items: Mapping_items in order, repeats allowed.
        :return: One default entry per item.
        """
        repeats = Counter()
        entries = []
        for item in items:
            entries.append(
                self._build_default_entry(
                    mapping_key, item, deterministic=True, repeat=repeats[item]
                )
            )
            repeats[item] += 1
        return entries

    def seeded_entries(self, mapping_key: str, rows: list[dict]) -> list[dict]:
        """
        Entries for rows of ``{"mapping_item": …, **fields}`` with the stable ids a
        reset gives, so a layout written twice keeps its ids.

        :param mapping_key: Mapping group key.
        :param rows: One dict per row, its fields over the identity.
        :return: One entry per row, in order.
        """
        entries = self._default_entries(mapping_key, [r["mapping_item"] for r in rows])
        return [{**entry, **row} for entry, row in zip(entries, rows)]

    def replace_entries(self, lists: dict[str, list[dict]]) -> None:
        """
        Replace whole mappings' entries in one write, e.g. a menu and its rows laid
        out together; a ``parent`` given as an item's name becomes its entry's id.

        :param lists: mapping_key → the mapping's new entries.
        """
        state = self.runtime_state
        state.update(lists)
        self._resolve_parent_refs(state)
        self._write_and_invalidate(state)

    def default_children(self, child_mapping: str, parent_item: str) -> list[str]:
        """
        A parent item's default children: the child mapping's items whose metadata
        ``parent`` names it, in ``default_order`` (else ``items``) order.

        :param child_mapping: Child mapping key.
        :param parent_item: The parent entry's mapping_item.
        :return: Child mapping_items in order.
        """
        mapping = self.mappings[child_mapping]
        metadata = mapping.get("metadata", {})
        return [
            item
            for item in mapping.get("default_order") or mapping["items"]
            if metadata.get(item, {}).get("parent") == parent_item
        ]

    def _seed_children(self, state: dict, mapping_key: str, entry: dict) -> None:
        """
        Give a new or re-preset entry with no children in a ``seed_with_parent``
        mapping its default children.

        :param state: Full runtime state dict, mutated in place.
        :param mapping_key: The entry's mapping key.
        :param entry: The parent entry just inserted or rebuilt.
        """
        parent_id = entry["runtime_id"]
        for key, mapping in self.mappings.items():
            if not mapping.get("seed_with_parent"):
                continue
            if mapping.get("parent_mapping") != mapping_key:
                continue
            rows = state.setdefault(key, [])
            if any(row.get("parent") == parent_id for row in rows):
                continue
            rows.extend(
                {**self._build_default_entry(key, item), "parent": parent_id}
                for item in self.default_children(key, entry["mapping_item"])
            )

    def resolved_entry(self, mapping_key: str, index: int) -> dict:
        """
        Return the entry at ``index`` with config-field defaults layered in
        for any field not explicitly set. Cached per (mapping, index) until
        the next state write or reload.

        :param mapping_key: Mapping group key.
        :param index: Position in the state list.
        :return: Resolved entry dict; empty on lookup failure.
        """
        key = (mapping_key, index)
        if key in self._resolved_cache:
            return self._resolved_cache[key]
        try:
            entry = self.runtime_state[mapping_key][index]
        except (IndexError, KeyError):
            return {}
        resolved = self._fill_defaults(mapping_key, entry)
        self._resolved_cache[key] = resolved
        return resolved

    def _fill_defaults(self, mapping_key: str, entry: dict) -> dict:
        """
        Resolve a full entry: metadata base, stored entry over it, then config
        fields: a stored value the config's rules allow is kept, an absent or
        excluded one takes the metadata value or the default, in dependency order.

        :param mapping_key: Mapping group key.
        :param entry: Raw entry dict.
        :return: New dict; metadata + entry + resolved config fields.
        """
        item = entry.get("mapping_item")
        if not item:
            return dict(entry)

        metadata = self.mappings[mapping_key].get("metadata", {}).get(item, {})
        metadata_strings = {k: v for k, v in metadata.items() if isinstance(v, str)}
        base = {**metadata_strings, **entry}

        seed_fields = self._seed_fields_for(mapping_key, item)
        pending = {f: t for f, t in seed_fields.items() if f in entry or f not in base}
        if not pending:
            return base

        placeholders = self.mappings[mapping_key].get("placeholders", {})
        base_subs = {placeholders.get("key", ""): item}
        base_subs.update(
            {k: v for k, v in base.items() if isinstance(v, str) and k not in pending}
        )
        resolved = {}

        while pending:
            progressed = False
            for field, template in list(pending.items()):
                sub = {**base_subs, **resolved}
                if any(
                    d not in sub
                    for d in self.configs.dependent_fields(mapping_key, template)
                ):
                    continue
                try:
                    render(template, sub, registry=self.mappings)
                except TokenError:
                    continue
                if field in entry and allowed_value(
                    entry[field], self.configs.resolve(mapping_key, template, sub)
                ):
                    resolved[field] = entry[field]
                elif field in metadata_strings:
                    resolved[field] = metadata_strings[field]
                else:
                    resolved[field] = self.configs.resolve_default(
                        mapping_key, template, sub
                    )
                del pending[field]
                progressed = True
            if not progressed:
                raise ValueError(
                    f"Unresolvable seed templates in {mapping_key}/{item}: "
                    f"{list(pending)}"
                )
        return {**base, **resolved}

    def initialize_runtime_state(self) -> bool:
        """
        Create the runtime state from defaults if absent; in an existing file, add
        missing mappings; a fixed list gains rows for new items, carries saved values
        to a field's new row, drops bare rows of removed items, keeps ``items`` order.

        :return: True when state was written (fresh seed, new mappings, rows changed).
        """
        state = self.runtime_state
        changed = {}
        for mapping_key, mapping in self.mappings.items():
            if mapping.get("mode") != "dynamic":
                continue
            kept, order = state.get(mapping_key, []), {}
            if mapping_key not in state:
                items = mapping.get("default_order", mapping.get("items", []))
            elif self._is_fixed_list(mapping_key):
                order = {item: i for i, item in enumerate(mapping["items"])}
                entries = [dict(entry) for entry in state[mapping_key]]
                carried = self._carry_moved_fields(mapping_key, entries)
                kept, dropped = [], []
                for entry in entries:
                    if entry["mapping_item"] in order or entry.keys() - IDENTITY_FIELDS:
                        kept.append(entry)
                    else:
                        dropped.append(entry["mapping_item"])
                if dropped:
                    log.info(
                        f"{self.__class__.__name__} → {mapping_key}: dropped rows "
                        f"for {dropped}"
                    )
                present = {entry["mapping_item"] for entry in kept}
                items = [item for item in order if item not in present]
            else:
                continue
            rows = kept + self._default_entries(mapping_key, items)
            if order:
                for entry in rows:
                    for field, value in carried.get(entry["mapping_item"], {}).items():
                        entry.setdefault(field, value)
                # Users can't reorder a fixed list: rows follow items, orphans last.
                rows.sort(
                    key=lambda entry: order.get(entry["mapping_item"], len(order))
                )
            if rows != state.get(mapping_key):
                changed[mapping_key] = rows
        seeded = False
        if changed or not self.exists:
            merged = {**state, **changed}
            self._resolve_parent_refs(merged)
            # This state won't seed again: with the cache gone, a build that fails
            # after this retries next start.
            xbmcvfs.delete(resolver_cache_path(self.state_path.parent))
            self._write_and_invalidate(merged)
            seeded = True
        self.reconcile_skin_mirrors()
        return seeded

    def _carry_moved_fields(
        self, mapping_key: str, entries: list[dict]
    ) -> dict[str, dict]:
        """
        Pop saved values of fields an entry's item no longer seeds but one listed
        item does, so a field moved between items keeps the user's choice.

        :param mapping_key: Mapping group key.
        :param entries: Copied entries, edited in place.
        :return: Owning item → {field: value} to set where its row has none.
        """
        mapping = self.mappings[mapping_key]
        seeders = defaultdict(list)
        for item, fields in mapping.get("config_fields", {}).items():
            # Not global, nor an item no row is kept for.
            if item in mapping["items"]:
                for field in fields:
                    seeders[field].append(item)
        owners = {
            field: items[0] for field, items in seeders.items() if len(items) == 1
        }
        carried = defaultdict(dict)
        for entry in entries:
            seeded = self._seed_fields_for(mapping_key, entry["mapping_item"])
            for field in entry.keys() & owners.keys() - seeded.keys():
                carried[owners[field]][field] = entry.pop(field)
        if carried:
            log.info(
                f"{self.__class__.__name__} → {mapping_key}: carried "
                f"{dict(carried)} to their new rows"
            )
        return dict(carried)

    def _is_fixed_list(self, mapping_key: str) -> bool:
        """
        True when every item has a row (no ``default_order``) and the mapping's
        own controls carry no Add role, so a missing row can't be a deletion.

        :param mapping_key: Mapping group key.
        :return: True for a fixed list such as the view settings.
        """
        controls = self.controls.for_mappings([mapping_key]).values()
        return (
            "default_order" not in self.mappings[mapping_key]
            and bool(controls)
            and not any(
                control.get("role") in ("item_picker", "add_action")
                for control in controls
            )
        )

    def live_rows(self, mapping_key: str) -> list[tuple[int, dict]]:
        """
        A mapping's rows with their state-list index, skipping orphans: rows whose
        item has left ``items`` (a fixed list's kept choice, or an item a skin
        update removed); an added ``CUSTOM_ITEM`` row carries its own fields.

        :param mapping_key: Mapping group key.
        :return: (index, entry) pairs in state order.
        """
        items = {*self.mappings[mapping_key]["items"], CUSTOM_ITEM}
        return [
            (i, entry)
            for i, entry in enumerate(self.runtime_state.get(mapping_key, []))
            if entry["mapping_item"] in items
        ]

    def item_fields(self, mapping_key: str, item: str) -> dict:
        """
        The resolved fields of a dynamic mapping's first row for ``item``, which a
        ``{@mapping:item.field}`` reach reads before the item's metadata.

        :param mapping_key: Mapping group key.
        :param item: Mapping_item name.
        :return: Resolved entry; empty for a static mapping or when no row has it.
        """
        if self.mappings[mapping_key].get("mode") != "dynamic":
            return {}
        if (mapping_key, item) in self._reaching:
            raise TokenError(f"'{{@{mapping_key}:{item}.…}}' reaches back into itself")
        self._reaching.add((mapping_key, item))
        try:
            for index, entry in enumerate(self.runtime_state.get(mapping_key, [])):
                if entry.get("mapping_item") == item:
                    return self.resolved_entry(mapping_key, index)
            return {}
        finally:
            self._reaching.discard((mapping_key, item))

    def _resolve_parent_refs(self, state: dict) -> None:
        """
        Resolve string ``parent`` refs against each mapping's declared
        ``parent_mapping``. Mappings without one are skipped.

        :param state: Full runtime state dict, mutated in place.
        """
        for key, entries in state.items():
            parent_mapping = self.mappings.get(key, {}).get("parent_mapping")
            if not parent_mapping:
                continue
            lookup = {
                e["mapping_item"]: e["runtime_id"]
                for e in state.get(parent_mapping, [])
                if e.get("mapping_item")
            }
            for entry in entries:
                parent = entry.get("parent")
                if parent and parent in lookup:
                    entry["parent"] = lookup[parent]

    def get_runtime_setting(
        self, mapping_key: str, index: int, setting_name: str
    ) -> object:
        """
        Retrieve a value from a runtime state entry.

        :param mapping_key: Mapping group key.
        :param index: Position in the state list.
        :param setting_name: Field to retrieve.
        :return: Stored value.
        """
        mapping_list = self.runtime_state.get(mapping_key, [])
        if not 0 <= index < len(mapping_list):
            raise IndexError(
                f"{self.__class__.__name__} → Index '{index}' out of range "
                f"for mapping '{mapping_key}'."
            )
        instance = mapping_list[index]
        if setting_name not in instance:
            raise KeyError(
                f"{self.__class__.__name__} → Runtime setting '{setting_name}' "
                f"not found in mapping '{mapping_key}' at index '{index}'."
            )
        return instance[setting_name]

    def mapping_item_for_runtime_id(self, runtime_id: str) -> str | None:
        """
        Reverse-lookup: find the mapping_item of the entry with this runtime_id.

        :param runtime_id: UUID to look up.
        :return: The entry's mapping_item, or None if not found.
        """
        for entries in self.runtime_state.values():
            for entry in entries:
                if entry.get("runtime_id") == runtime_id:
                    return entry.get("mapping_item")
        return None

    def entry_substitutions(
        self,
        mapping_key: str,
        index: int,
        *,
        include_metadata: bool = False,
    ) -> dict:
        """
        Substitution dict for a runtime entry: resolved string fields, the key
        placeholder, optional metadata beneath, sibling entries' fields as fallbacks.
        Cached as ``resolved_entry`` is; callers only read it.

        :param mapping_key: Mapping group key.
        :param index: Position in the state list.
        :param include_metadata: Layer mapping metadata under entry fields.
        :return: Substitution dict; empty on lookup failure.
        """
        key = (mapping_key, index, include_metadata)
        if key in self._substitutions_cache:
            return self._substitutions_cache[key]
        resolved = self.resolved_entry(mapping_key, index)
        if not resolved:
            return {}

        mapping = self.mappings.get(mapping_key, {})
        item = resolved["mapping_item"]
        base = (
            dict(mapping.get("metadata", {}).get(item, {})) if include_metadata else {}
        )
        base.update({k: v for k, v in resolved.items() if isinstance(v, str)})
        key_placeholder = mapping.get("placeholders", {}).get("key", "")
        if key_placeholder:
            base[key_placeholder] = item
        base["mapping"] = mapping_key
        base["index"] = index
        for i, _ in self.live_rows(mapping_key):
            if i == index:
                continue
            for k, v in self.resolved_entry(mapping_key, i).items():
                if isinstance(v, str):
                    base.setdefault(k, v)
        self._substitutions_cache[key] = base
        return base

    def format_metadata(
        self,
        mapping_key: str,
        index: int,
        template: str,
        *,
        localize: bool = False,
    ) -> str:
        """
        Substitute placeholders in a template against a runtime entry,
        optionally resolving Kodi ``$`` tokens via infolabel.

        :param mapping_key: Mapping group key.
        :param index: Position in the state list.
        :param template: Template containing ``{placeholder}`` tokens.
        :param localize: If True, expand ``$LOCALIZE``, then resolve a ``$``-led result.
        :return: Formatted string, or original on lookup failure.
        """

        if localize and isinstance(template, str):
            template = expand_localize(template)
        if not isinstance(template, str) or "{" not in template:
            formatted = template
        else:
            try:
                formatted = template.format(
                    **self.entry_substitutions(
                        mapping_key, index, include_metadata=True
                    )
                )
            except KeyError as e:
                log.debug(f"{self.__class__.__name__} → format_metadata fallback: {e}")
                formatted = template

        if not localize or not isinstance(formatted, str):
            return formatted
        # Again after formatting, for a $LOCALIZE inside a substituted value.
        formatted = expand_localize(formatted)
        return infolabel(formatted) if formatted.startswith("$") else formatted

    @staticmethod
    def literal(text: str) -> str:
        """
        Escape text, such as a stored value, so ``format_metadata`` gives it back
        as written. It formats only text with a ``{``, so only there are braces
        doubled.

        :param text: Text to show as it is.
        :return: Escaped text.
        """
        return text.replace("{", "{{").replace("}", "}}") if "{" in text else text

    def field_template(
        self, mapping_key: str, item: str | None, field: str
    ) -> str | None:
        """
        Template governing a field for a given mapping_item.

        :param mapping_key: Mapping group key.
        :param item: Mapping_item name, or None for global-only scope.
        :param field: Runtime field name.
        :return: Config template name, or None when the item doesn't carry it.
        """
        return self._seed_fields_for(mapping_key, item).get(field)

    def _seed_fields_for(self, mapping_key: str, item: str) -> dict[str, str]:
        """
        Return the field→template map that applies to a given mapping_item.
        Combines the 'global' section with the item-specific section.

        :param mapping_key: Mapping group key.
        :param item: Mapping_item identifier.
        :return: Field→template map for fields that seed onto this entry.
        """
        cfg = self.mappings.get(mapping_key, {}).get("config_fields", {})
        return {**cfg.get("global", {}), **cfg.get(item, {})}

    def update_runtime_setting(
        self, mapping_key: str, index: int, setting_name: str, value: object
    ) -> None:
        """
        Update a single field in a runtime state entry.

        :param mapping_key: Mapping group key.
        :param index: Position in the state list.
        :param setting_name: Field to update.
        :param value: New value to set.
        """
        self.update_runtime_settings(mapping_key, index, {setting_name: value})

    def set_field(
        self, mapping_key: str, item: str, field: str, value: str = ""
    ) -> str:
        """
        Write one field on an item's first row, mirroring it as any write does; an
        empty value turns a true/false field over.

        :param mapping_key: Mapping group key.
        :param item: The row's mapping_item.
        :param field: Runtime field name.
        :param value: Value to store; empty turns "true" into "false" and else "true".
        :return: The value stored.
        """
        index = next(
            i
            for i, entry in self.live_rows(mapping_key)
            if entry["mapping_item"] == item
        )
        if not value:
            current = self.resolved_entry(mapping_key, index).get(field)
            value = "false" if current == "true" else "true"
        self.update_runtime_setting(mapping_key, index, field, value)
        return value

    def mirror_owner(self, skin_name: str) -> tuple[str, str, str] | None:
        """
        The entry and field a skin setting mirrors: the first entry carrying the field,
        the one the mirror is written from.

        :param skin_name: A skin setting named in a mapping's skin_mirrors.
        :return: (mapping_key, mapping_item, field), or None when no mapping mirrors it.
        """
        for mapping_key, mapping in self.mappings.items():
            for field, name in mapping.get("skin_mirrors", {}).items():
                if name != skin_name:
                    continue
                for entry in self.runtime_state.get(mapping_key, []):
                    if field in self._fill_defaults(mapping_key, entry):
                        return mapping_key, entry["mapping_item"], field
        return None

    def update_runtime_settings(
        self,
        mapping_key: str,
        index: int,
        fields: dict[str, object],
        unset: tuple[str, ...] = (),
    ) -> None:
        """
        Update multiple fields in a runtime state entry with a single write; an
        unset field is removed, so the entry takes its metadata or default again.
        A preset's write also removes its fields' overrides (``_preset_unsets``).

        :param mapping_key: Mapping group key.
        :param index: Position in the state list.
        :param fields: Field → value pairs to set.
        :param unset: Fields to remove.
        """
        self.reload_state()
        state = self.runtime_state
        mapping_list = state.setdefault(mapping_key, [])
        if not 0 <= index < len(mapping_list):
            raise IndexError(
                f"{self.__class__.__name__} → Index '{index}' out of range "
                f"for mapping '{mapping_key}'."
            )
        entry = mapping_list[index]
        dropped = self._preset_unsets(mapping_key, entry, fields)
        entry.update({k: v for k, v in fields.items() if k not in dropped})
        for field in (*unset, *dropped):
            entry.pop(field, None)
        self._write_and_invalidate(state)

    def _preset_unsets(
        self, mapping_key: str, entry: dict, fields: dict[str, object]
    ) -> set[str]:
        """
        Fields a write removes: a preset's ``preset_fields`` when the preset is
        written, and a written preset field equal to what its preset gives.

        :param mapping_key: Mapping group key.
        :param entry: The stored entry, before the write.
        :param fields: Field → value pairs being written.
        :return: Names to remove rather than store.
        """
        seeds = self._seed_fields_for(mapping_key, entry.get("mapping_item"))
        owned = {
            field: self.configs.preset(mapping_key, template)[0]
            for field, template in seeds.items()
        }
        cleared = {f for field in fields for f in owned.get(field, ())} - set(fields)
        preset_fields = {f for names in owned.values() for f in names}
        if not (overrides := preset_fields & set(fields)):
            return cleared
        written = {**entry, **fields}
        given = self._fill_defaults(
            mapping_key, {k: v for k, v in written.items() if k not in preset_fields}
        )
        return cleared | {f for f in overrides if given.get(f) == fields[f]}

    def insert_mapping_item(
        self,
        mapping_key: str,
        mapping_item: str,
        index: int | None = None,
        extra_fields: dict[str, object] | None = None,
    ) -> dict:
        """
        Insert a new mapping_item at the given position.

        :param mapping_key: Mapping group key.
        :param mapping_item: Mapping_item identifier to insert.
        :param index: Position to insert at, or None to append.
        :param extra_fields: Additional fields to set on the new entry.
        :return: Newly created entry dict.
        """
        state = self.runtime_state
        lst = state.setdefault(mapping_key, [])
        new_entry = self._build_default_entry(mapping_key, mapping_item)
        if extra_fields:
            new_entry.update(extra_fields)
        if index is None:
            lst.append(new_entry)
        else:
            lst.insert(index, new_entry)
        self._seed_children(state, mapping_key, new_entry)
        self._resolve_parent_refs(state)
        self._write_and_invalidate(state)
        return new_entry

    def insert_position_for(
        self, mapping_key: str, parent_filter: str | None, after_index: int | None
    ) -> int:
        """
        Source index for a new entry: after ``after_index`` when given;
        else after the last sibling of ``parent_filter``, before the first
        child of any later parent, or appended at the end.

        :param mapping_key: Mapping group key.
        :param parent_filter: Parent runtime_id scoping the insert, if any.
        :param after_index: Source index of the entry to insert after.
        :return: Source index to pass to insert_mapping_item.
        """
        if after_index is not None:
            return after_index + 1
        flat = self.runtime_state.get(mapping_key, [])
        if not parent_filter:
            return len(flat)
        last_sibling = next(
            (
                i
                for i in range(len(flat) - 1, -1, -1)
                if flat[i].get("parent") == parent_filter
            ),
            None,
        )
        if last_sibling is not None:
            return last_sibling + 1
        later_ids = self._later_parent_ids(mapping_key, parent_filter)
        return next(
            (i for i, e in enumerate(flat) if e.get("parent") in later_ids),
            len(flat),
        )

    def _later_parent_ids(self, child_mapping: str, parent_filter: str) -> set[str]:
        """
        Runtime_ids of parent entries ordered after ``parent_filter`` in
        the child's declared parent mapping.

        :param child_mapping: The child mapping key.
        :param parent_filter: Parent runtime_id to anchor on.
        :return: Set of runtime_ids for later parents, or empty set.
        """
        parent_mapping = self.mappings.get(child_mapping, {}).get("parent_mapping")
        entries = self.runtime_state.get(parent_mapping, [])
        for i, entry in enumerate(entries):
            if entry.get("runtime_id") == parent_filter:
                return {e["runtime_id"] for e in entries[i + 1 :]}
        return set()

    def rebuild_mapping_item(
        self,
        mapping_key: str,
        mapping_item: str,
        index: int,
        preserve: dict[str, object],
    ) -> dict | None:
        """
        Replace the entry at ``index`` with a freshly-built entry for
        ``mapping_item``, carrying forward only the fields in ``preserve``
        (typically runtime_id and parent).

        :param mapping_key: Mapping group key.
        :param mapping_item: Preset name to seed from.
        :param index: Position in the state list.
        :param preserve: Fields to carry over from the existing entry.
        :return: The rebuilt entry, or None on failure.
        """
        self.reload_state()
        state = self.runtime_state
        mapping_list = state.setdefault(mapping_key, [])
        if not 0 <= index < len(mapping_list):
            return None
        fresh = self._build_default_entry(mapping_key, mapping_item)
        fresh.update(preserve)
        mapping_list[index] = fresh
        self._seed_children(state, mapping_key, fresh)
        self._resolve_parent_refs(state)
        self._write_and_invalidate(state)
        return fresh

    def override_rows(self, mapping_key: str) -> list[tuple[int, dict]]:
        """
        A mapping's own rows, one per place with its own settings.

        :param mapping_key: Mapping group key.
        :return: (index, entry) pairs in state order.
        """
        return [row for row in self.live_rows(mapping_key) if "override" in row[1]]

    def add_override(
        self, mapping_key: str, item: str, info: str, value: str, name: str
    ) -> tuple[dict, bool]:
        """
        The own row of ``item`` for the place where ``info`` reads ``value``, added
        with the item's stored settings when there is none. Kodi compares strings
        without case, so the lookup does too.

        :param mapping_key: Mapping group key.
        :param item: Mapping_item the place shows.
        :param info: Infolabel that tells the place, such as Container.FolderPath.
        :param value: What it reads there.
        :param name: The place's name, shown before the item's label.
        :return: The row, and whether it was added.
        """
        for alias, folder in PLAYLIST_ALIASES.items():
            value = (
                value.replace(alias, folder, 1) if value.startswith(alias) else value
            )
        for _, row in self.override_rows(mapping_key):
            if (
                row["mapping_item"] == item
                and row[OVERRIDE_INFO] == info
                and row[OVERRIDE_VALUE].lower() == value.lower()
            ):
                return row, False
        rows = self.runtime_state[mapping_key]
        indices = [i for i, row in enumerate(rows) if row["mapping_item"] == item]
        base = rows[indices[0]]
        label = self.mappings[mapping_key]["metadata"][item]["label"]
        name_id = f"override_{uuid.uuid4().hex[:8]}"
        aliased = value.startswith(tuple(PLAYLIST_ALIASES.values()))
        # After the item's other rows: a fixed list keeps that order at the next start,
        # and the item's first row stays the one other templates reach.
        row = self.insert_mapping_item(
            mapping_key,
            item,
            indices[-1] + 1,
            extra_fields={
                **{k: v for k, v in base.items() if k not in IDENTITY_FIELDS},
                "label": f"{name} • {label}",
                "override": name_id,
                **({"override_alias": f"{name_id}_alias"} if aliased else {}),
                OVERRIDE_INFO: info,
                OVERRIDE_VALUE: value,
            },
        )
        return row, True

    def delete_mapping_item(self, mapping_key: str, index: int) -> None:
        """
        Remove a mapping_item from the state list.

        :param mapping_key: Mapping group key.
        :param index: Position to remove.
        """
        state = self.runtime_state
        lst = state.get(mapping_key, [])
        if not 0 <= index < len(lst):
            raise IndexError(
                f"{self.__class__.__name__} → Index '{index}' out of range "
                f"for mapping '{mapping_key}'."
            )
        lst.pop(index)
        self._write_and_invalidate(state)

    def swap_mapping_items(self, mapping_key: str, a: int, b: int) -> None:
        """
        Swap two entries in the state list.

        :param mapping_key: Mapping group key.
        :param a: First index.
        :param b: Second index.
        """
        state = self.runtime_state
        lst = state.get(mapping_key, [])
        lst[a], lst[b] = lst[b], lst[a]
        self._write_and_invalidate(state)

    def reset_runtime_state_for(self, mapping_key: str) -> None:
        """
        Reset the runtime state for a single mapping group, remapping
        surviving parent refs across child mappings. A child whose parent left the
        defaults moves to its item's metadata parent, or is dropped. Own rows stay.

        :param mapping_key: Group key to reset (e.g. 'widgets').
        """
        state = self.runtime_state
        mapping = self.mappings.get(mapping_key)
        if not mapping or mapping.get("mode") != "dynamic":
            return

        old_entries = state.get(mapping_key, [])
        old_ids = {e["runtime_id"]: e["mapping_item"] for e in old_entries}

        default_order = mapping.get("default_order") or mapping.get("items", [])
        state[mapping_key] = self._default_entries(mapping_key, default_order)

        new_by_item = {e["mapping_item"]: e["runtime_id"] for e in state[mapping_key]}
        if overrides := [
            e
            for e in old_entries
            if "override" in e and e["mapping_item"] in new_by_item
        ]:
            state[mapping_key] += overrides
            # Stable, so each stays after its item's first row.
            state[mapping_key].sort(
                key=lambda e: default_order.index(e["mapping_item"])
            )
        remap = {
            old_id: new_by_item[mi]
            for old_id, mi in old_ids.items()
            if mi in new_by_item
        }

        for key, entries in state.items():
            if key == mapping_key:
                continue
            child = self.mappings.get(key, {})
            # Metadata parents name parent_mapping items: only those children fall back.
            metadata = (
                child.get("metadata", {})
                if child.get("parent_mapping") == mapping_key
                else {}
            )
            kept = []
            for e in entries:
                if (parent := e.get("parent")) in old_ids:
                    # A parent no longer in the defaults hands over to the item's own.
                    own = metadata.get(e["mapping_item"], {}).get("parent")
                    if not (parent := remap.get(parent) or new_by_item.get(own)):
                        continue
                    e = {**e, "parent": parent}
                kept.append(e)
            state[key] = kept

        self._resolve_parent_refs(state)
        self._write_and_invalidate(state)

    def reseed_entries(
        self,
        mapping_key: str,
        values: list[str],
        field: str = "value",
        item_prefix: str = "slot",
    ) -> bool:
        """
        Replace a mapping's runtime entries with one entry per value, built
        from sequential ``{item_prefix}N`` mapping_items. Fails loudly when
        the roster cannot accommodate the value count.

        :param mapping_key: Mapping group key.
        :param values: Field values, one entry created per value in order.
        :param field: Entry field to receive each value.
        :param item_prefix: Roster item name prefix for sequential items.
        :return: True when entries were written.
        """
        roster = set(self.mappings.get(mapping_key, {}).get("items", []))
        entries = []
        for i, value in enumerate(values, start=1):
            item = f"{item_prefix}{i}"
            if item not in roster:
                raise KeyError(
                    f"{self.__class__.__name__} → '{item}' not in roster for "
                    f"'{mapping_key}' — {len(values)} values exceed capacity."
                )
            entry = self._build_default_entry(mapping_key, item, deterministic=True)
            entry[field] = value
            entries.append(entry)
        state = self.runtime_state
        state[mapping_key] = entries
        self._write_and_invalidate(state)
        return bool(entries)

    def delete_orphans(self, child_mapping: str, require_parent: bool = False) -> int:
        """
        Remove entries in ``child_mapping`` whose ``parent`` is absent from
        its declared parent mapping, then their own children in turn (a menu
        item's group widgets' tabs). No-op for mappings without one.

        :param child_mapping: Mapping key whose entries are inspected.
        :param require_parent: Remove entries lacking a parent entirely.
        :return: Number of entries removed, descendants included.
        """
        parent_mapping = self.mappings.get(child_mapping, {}).get("parent_mapping")
        if not parent_mapping:
            return 0
        state = self.runtime_state
        live = {e["runtime_id"] for e in state.get(parent_mapping, [])}
        children = state.get(child_mapping, [])
        cleaned = [
            c
            for c in children
            if c.get("parent") in live
            or (not require_parent and c.get("parent") is None)
        ]
        removed = len(children) - len(cleaned)
        if removed:
            state[child_mapping] = cleaned
            self._write_and_invalidate(state)
            removed += sum(
                self.delete_orphans(key)
                for key, mapping in self.mappings.items()
                if mapping.get("parent_mapping") == child_mapping
            )
        return removed
