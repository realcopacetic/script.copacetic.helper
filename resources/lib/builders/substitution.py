# author: realcopacetic

"""
Mapping-to-substitution expansion, shared by the build-time BaseBuilder (with
per-template items) and the runtime resolvers (without).
"""

import re
from functools import cache
from itertools import product
from typing import Any, Mapping

from resources.lib.builders.arithmetic import evaluate_expression


def inject_metadata(metadata: dict, substitutions: dict, *keys: str) -> dict:
    """
    Layer metadata for the given keys onto a substitution dict.

    :param metadata: Mapping-level metadata dict (item → fields).
    :param substitutions: Substitution dict to layer onto.
    :param keys: Item keys whose metadata should be merged in order.
    :return: New dict with metadata fields below substitutions.
    """
    combined = {}
    for k in keys:
        combined.update(metadata.get(k, {}))
    return {**combined, **substitutions}


def enumerate_mapping_subs(
    mapping: dict,
    items: list | None = None,
    dynamic_key: str | None = None,
) -> list[dict[str, Any]]:
    """
    Enumerate substitution dicts for a mapping's loop values, optionally
    cartesian-producted with per-template items.

    :param mapping: Mapping definition (items, placeholders, metadata).
    :param items: Optional per-template values for cross-product.
    :param dynamic_key: Placeholder name for the per-template item value.
    :return: List of substitution dicts; ``[{}]`` when no loop values.
    """
    loop_values = mapping.get("items")
    placeholders = mapping.get("placeholders", {})
    metadata = mapping.get("metadata", {})
    key_name = placeholders.get("key", "")
    value_name = placeholders.get("value", "")
    cross = bool(items and dynamic_key)

    if isinstance(loop_values, dict):
        if cross:
            return [
                inject_metadata(
                    metadata,
                    {key_name: outer, value_name: inner, dynamic_key: item},
                    outer,
                    inner,
                )
                for outer, inner_values in loop_values.items()
                for inner, item in product(inner_values, items)
            ]
        return [
            inject_metadata(
                metadata, {key_name: outer, value_name: inner}, outer, inner
            )
            for outer, inner_values in loop_values.items()
            for inner in inner_values
        ]

    if isinstance(loop_values, list):
        if cross:
            return [
                inject_metadata(metadata, {key_name: lv, dynamic_key: item}, lv)
                for lv, item in product(loop_values, items)
            ]
        return [inject_metadata(metadata, {key_name: lv}, lv) for lv in loop_values]

    if cross:
        return [{dynamic_key: item} for item in items]

    return [{}]


class TokenError(KeyError):
    """A token could not be resolved in a loud context."""


_FOREIGN_PATTERN = re.compile(r"^@(\w+):(.+)\.(\w+)$")


class Registry(dict):
    """
    Mapping registry for ``{@…}`` reaches; ``rows`` (the runtime manager's
    ``item_fields``) lets a reach read a dynamic mapping's resolved row first.
    """

    def __init__(self, mappings: dict, rows=None) -> None:
        super().__init__(mappings)
        self.rows = rows

    def fields(self, mapping: str, item: str) -> dict:
        """
        The resolved runtime fields of ``mapping``'s row for ``item``.

        :param mapping: Mapping name.
        :param item: Mapping item.
        :return: Field dict; empty without runtime state or a row for the item.
        """
        return self.rows(mapping, item) if self.rows else {}


def _match_brace(text: str, start: int) -> int:
    """
    Find the index of the brace matching ``text[start]``.

    :param text: Text being scanned.
    :param start: Index of an opening brace.
    :return: Index of the matching close brace, or -1 if unbalanced.
    """
    depth = 0
    for i in range(start, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return i
    return -1


def resolve_foreign(key: str, registry: dict | None, context: str = "") -> str:
    """
    Resolve an ``@mapping:item.field`` reference: the item's resolved runtime row
    when a ``Registry`` has one with the field, else its metadata. Always loud.

    :param key: Token body including the leading ``@``.
    :param registry: Whole-mapping registry.
    :param context: Error-message suffix identifying the caller.
    :return: The referenced metadata value.
    """
    match = _FOREIGN_PATTERN.match(key)
    if not match:
        raise TokenError(f"malformed foreign reference '{{{key}}}'{context}")
    mapping, item, field = match.groups()
    if registry is None:
        raise TokenError(f"'{{{key}}}' used where no registry is available{context}")
    if mapping not in registry:
        raise TokenError(f"unknown mapping '{mapping}' in '{{{key}}}'{context}")
    row = registry.fields(mapping, item) if isinstance(registry, Registry) else {}
    meta = registry[mapping].get("metadata", {})
    if field in row:
        value = row[field]
    elif item not in meta:
        raise TokenError(f"unknown item '{item}' in '{{{key}}}'{context}")
    elif field not in meta[item]:
        raise TokenError(f"unknown field '{field}' in '{{{key}}}'{context}")
    else:
        value = meta[item][field]
    if not isinstance(value, str):
        raise TokenError(f"non-string field '{field}' in '{{{key}}}'{context}")
    return value


def _resolve_key(
    key: str,
    tokens: Mapping[str, Any],
    mode: str,
    registry: dict | None,
    context: str,
) -> str:
    """
    Resolve one flat token body; an unknown one raises unless the body ends
    ``?`` (optional: ``''``), and in 'leave' mode either is kept intact.

    :param key: Token body with inner tokens already rendered.
    :param tokens: Local substitution values.
    :param mode: 'loud' or 'leave'.
    :param registry: Registry for foreign references.
    :param context: Error-message suffix.
    :return: Resolved text.
    """
    if key.startswith("@"):
        return resolve_foreign(key, registry, context)
    name = key.removesuffix("?")
    if name in tokens:
        return tokens[name]
    result = evaluate_expression(name, tokens)
    if result is not None:
        return result
    if mode == "leave":
        return "{" + key + "}"
    if name != key:
        return ""
    raise TokenError(f"unknown token '{{{key}}}'{context}")


def render(
    text: str,
    tokens: Mapping[str, Any],
    *,
    mode: str = "loud",
    registry: dict | None = None,
    context: str = "",
) -> str:
    """
    Substitute ``{tokens}`` with balanced-brace scanning, innermost first.

    :param text: Template text.
    :param tokens: Local substitution values.
    :param mode: 'loud' (unknown tokens raise) or 'leave' — see ``_resolve_key``.
    :param registry: Registry for ``@`` foreign references (always loud).
    :param context: Error-message suffix identifying the caller.
    :return: Rendered text.
    """
    if "{" not in text:
        return text
    return _render(_compile(text), tokens, mode, registry, context)


@cache
def _compile(text: str) -> tuple:
    """
    Split a template once into literal strings and tokens, each token a tuple of
    its own inner parts; an unbalanced brace and all after it stay literal.

    :param text: Template text.
    :return: Parts in order: ``str`` for literal text, ``tuple`` for a token.
    """
    parts = []
    i = 0
    while (start := text.find("{", i)) != -1:
        end = _match_brace(text, start)
        if end == -1:
            break
        parts += text[i:start], _compile(text[start + 1 : end])
        i = end + 1
    parts.append(text[i:])
    return tuple(part for part in parts if part != "")


def unbalanced(text: str) -> bool:
    """
    Whether template text holds a ``{`` that opens no token, which ``render`` keeps
    as literal text; a ``{`` in a substituted value isn't template text.

    :param text: Template text.
    :return: True if a ``{`` is left unmatched.
    """
    return any("{" in part for part in _compile(text) if isinstance(part, str))


def _render(
    parts: tuple,
    tokens: Mapping[str, Any],
    mode: str,
    registry: dict | None,
    context: str,
) -> str:
    """
    Join compiled parts, rendering each token's inner parts before resolving it.

    :param parts: ``_compile``'s parts.
    :param tokens: Local substitution values.
    :param mode: Strictness for unknown tokens — see ``_resolve_key``.
    :param registry: Registry for ``@`` foreign references.
    :param context: Error-message suffix identifying the caller.
    :return: Rendered text.
    """
    return "".join(
        [
            (
                part
                if isinstance(part, str)
                else _resolve_key(
                    _render(part, tokens, mode, registry, context),
                    tokens,
                    mode,
                    registry,
                    context,
                )
            )
            for part in parts
        ]
    )


def token_words(text: str) -> list[str]:
    """
    Collect word tokens appearing inside any ``{…}`` region, nesting included.

    :param text: Template text.
    :return: Words found inside brace regions.
    """
    words = []
    i = 0
    while i < len(text):
        start = text.find("{", i)
        if start == -1:
            break
        end = _match_brace(text, start)
        if end == -1:
            break
        words.extend(re.findall(r"\w+", text[start + 1 : end]))
        i = end + 1
    return words
