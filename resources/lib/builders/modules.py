# author: realcopacetic

"""
The template builders (expressions, includes, variables): each expands mappings
into Kodi XML values through BaseBuilder. Picked per folder by builder_config.py.
"""

import json
import re
from collections import Counter, defaultdict
from typing import Any
from urllib.parse import quote

from resources.lib.builders.logic import RuleEngine
from resources.lib.builders.substitution import (
    TokenError,
    enumerate_mapping_subs,
    inject_metadata,
    render,
    token_words,
    unbalanced,
)
from resources.lib.shared import logger as log
from resources.lib.shared.utilities import expand_index

# Tokens Kodi's CGUIInfoLabel::Parse matches literally must survive URL-encoding.
XSP_LITERAL_PATTERN = re.compile(r"\$(?:ESC)?(?:INFO|VAR)\[[^\]]*\]")
# Escaped variants supply their own quotes (CInfoPortion::Get, Paramify), so the
# JSON quotes around them are stripped after encoding.
XSP_ESC_QUOTES_PATTERN = re.compile(r"%22(\$ESC(?:INFO|VAR)\[[^\]]*\])%22")

# A ``true`` conjunct opening or closing a term.
_TRUE_TERM = re.compile(
    r"(?:^|(?<=\[)|(?<=\| )|(?<= \+ ))true \+ | \+ true(?=$|\]| \|)"
)


def elide_true(condition: str) -> str:
    """
    Strip identity ``true`` conjuncts from a rendered Kodi condition, until none is
    left: one pass leaves the last of a run that closes it (``a + true + true``).

    :param condition: The rendered condition.
    :return: It without them; empty if it was all true.
    """
    while ("true + " in condition or " + true" in condition) and (
        stripped := _TRUE_TERM.sub("", condition)
    ) != condition:
        condition = stripped
    return "" if condition == "true" else condition


# InfoExpression::Parse reads these as operators even inside parentheses; a $EXP is
# flattened bracketed and Register expands $LOCALIZE first, so each is one operand.
_OPERAND_SPLIT = re.compile(r"((?:[^\[\]!+|$]|\$LOCALIZE\[\d+\])+|\$EXP\[[^\[\]]*\]|.)")
_EXP_REF = re.compile(r"\$EXP\[([^\[\]]*)\]")
_OPAQUE = re.compile(r"\$(?!EXP\[|LOCALIZE\[\d+\])")
_LITERALS = {"true": True, "yes": True, "false": False, "no": False}
_HAS_LITERAL = re.compile(r"(?i)(?:^|[\[!+|])\s*(?:true|yes|false|no)\s*(?=$|[\]+|])")


def _fold(condition: str):
    """
    Parse a Kodi condition, folding its literals: binding ``!`` > ``+`` > ``|``.

    :param condition: Condition text whose only ``$`` are $EXP and $LOCALIZE.
    :return: True, False, a test string, or an (operator, operands) tuple.
    :raises ValueError: On text Kodi can't parse either.
    """
    tokens = [t.strip() for t in _OPERAND_SPLIT.findall(condition) if t.strip()]
    pos = 0

    def group(op, items):
        absorb = op == "|"
        if absorb in items:
            return absorb
        items = [item for item in items if item is not (not absorb)]
        if not items:
            return not absorb
        return items[0] if len(items) == 1 else (op, items)

    def binary(op, lower):
        nonlocal pos
        items = [lower()]
        while pos < len(tokens) and tokens[pos] == op:
            pos += 1
            items.append(lower())
        return group(op, items)

    def unary():
        nonlocal pos
        if pos == len(tokens):
            raise ValueError(f"missing operand in {condition}")
        token = tokens[pos]
        pos += 1
        if token in "]+|":
            raise ValueError(f"misplaced {token} in {condition}")
        if token == "!":
            node = unary()
            return (not node) if isinstance(node, bool) else ("!", node)
        if token == "[":
            node = binary("|", lambda: binary("+", unary))
            if tokens[pos : pos + 1] != ["]"]:
                raise ValueError(f"unmatched [ in {condition}")
            pos += 1
            return node
        return _LITERALS.get(token.lower(), token)

    node = binary("|", lambda: binary("+", unary))
    if pos != len(tokens):
        raise ValueError(f"unmatched ] in {condition}")
    return node


def _render(node, parent: str = "") -> str:
    """
    Write a folded condition back as text, bracketing only where binding needs it.

    :param node: As _fold returns it.
    :param parent: The enclosing operator, if any.
    :return: Kodi condition text.
    """
    if isinstance(node, bool):
        return str(node).lower()
    if isinstance(node, str):
        return node
    op, body = node
    if op == "!":
        return f"!{_render(body, op)}"
    text = f" {op} ".join(_render(item, op) for item in body)
    return f"[{text}]" if parent == "!" or (parent == "+" and op == "|") else text


def fold_constants(expressions: dict[str, str]) -> dict[str, str]:
    """
    Fold expressions that are always true or false into the expressions reading
    them, so Kodi never registers the dead tests; every runtime test stays.

    :param expressions: {name: body}, as the build writes them.
    :return: The same names; a body reading a constant or a literal, folded.
    """
    opaque = set()
    for name, body in expressions.items():
        try:
            if not _OPAQUE.search(body):
                _fold(body)
                continue
        except ValueError as error:
            log.warning(f"fold_constants → {name} left as written: {error}")
        opaque.add(name)
    readers = defaultdict(set)
    for name, body in expressions.items():
        if name not in opaque:
            for ref in _EXP_REF.findall(body):
                readers[ref].add(name)

    def substituted(body):
        return _EXP_REF.sub(lambda m: constants.get(m[1], m[0]), body)

    constants = {}
    pending = set(expressions) - opaque
    while pending:
        found = {}
        for name in pending - constants.keys():
            node = _fold(substituted(expressions[name]))
            if isinstance(node, bool):
                found[name] = str(node).lower()
        constants.update(found)
        pending = {reader for name in found for reader in readers[name]}

    folded = {}
    for name, body in expressions.items():
        if name in constants:
            folded[name] = constants[name]
        elif name in opaque:
            folded[name] = body
        elif (text := substituted(body)) != body or _HAS_LITERAL.search(body):
            folded[name] = _render(_fold(text))
        else:
            folded[name] = body
    return folded


class BaseBuilder:
    """
    Base class for all builders that handles loop expansion and substitution logic.
    Used by all specialized builder types to generate template values.
    """

    def __init__(
        self,
        mapping_name: str,
        mapping_values,
        runtime_manager=None,
        registry=None,
    ):
        """
        Initialise the builder with the mapping it operates on.

        :param mapping_name: Name of the mapping driving this builder.
        :param mapping_values: Mapping definition (items, placeholders, metadata).
        :param runtime_manager: Runtime state manager for dynamic-mode lookups.
        :param registry: Read-only whole-mapping registry for foreign references.
        """

        self.mapping_name = mapping_name
        self.loop_values = mapping_values.get("items")
        self.placeholders = mapping_values.get("placeholders", {})
        self.metadata = {
            item: dict(fields)
            for item, fields in mapping_values.get("metadata", {}).items()
        }
        self.mapping_values = {**mapping_values, "metadata": self.metadata}
        self.runtime_manager = runtime_manager
        self.registry = registry
        self.rules = RuleEngine()
        self.group_map = {}
        self._mapping_passes = {}
        self._prepare_xsp_urls()

    def process_elements(self, element_name: str, element_data):
        """
        Processes a template element by generating and expanding substitutions.

        :param element_name: The name of the expression/template.
        :param element_data: Data dict containing rules and item values.
        :return: Generator yielding {name: value} dicts.
        """
        self.element_name = element_name
        template_items = element_data.get("items")
        template_index_data = element_data.get("index")
        template_range_data = element_data.get("range")
        index_list = expand_index(template_index_data)
        index_start = int(index_list[0]) if index_list else 1

        dynamic = self.mapping_values.get("mode", "static") == "dynamic"
        key = index_start if dynamic or template_index_data else None
        if key not in self._mapping_passes:
            self._mapping_passes[key] = self._expand_mapping(dynamic, key)
        substitutions = [dict(sub) for sub in self._mapping_passes[key]]
        if dynamic and not substitutions:
            log.debug(
                f"{self.__class__.__name__} → No runtime state for "
                f"'{self.mapping_name}' — dynamic template '{element_name}' "
                f"expands with no per-entry substitutions."
            )

        if template_range_data:
            substitutions = [
                {**sub, "range": str(r)}
                for sub in substitutions
                for r in expand_index(template_range_data)
            ]

        if items_from := element_data.get("items_from"):
            substitutions = self._cross_foreign_roster(
                substitutions, items_from, element_name
            )
        if template_items:
            substitutions = [
                {**sub, "item": str(item)}
                for sub in substitutions
                for item in template_items
            ]

        if filter_expr := element_data.get("filter"):
            what = f"filter of '{element_name}'"
            substitutions = [
                sub for sub in substitutions if self._passes(filter_expr, sub, what)
            ]

        self._add_loop_position_flags(substitutions)

        yield from (
            {k: v}
            for k, v in self.group_and_expand(
                element_name, element_data, substitutions
            ).items()
        )

    def _expand_mapping(self, dynamic: bool, index_start: int | None) -> list[dict]:
        """
        The mapping's own passes, which every template of this builder shares: its
        entries or items (indexed from ``index_start`` unless None), ``also``, tokens.

        :param dynamic: True to read the runtime state's rows, else the items.
        :param index_start: The first ``index``; None for a static template without.
        :return: Substitution dicts, never to be changed in place.
        """
        if dynamic:
            substitutions = self.generate_runtimejson_substitutions(
                self.runtime_manager.live_rows(self.mapping_name), index_start
            )
        else:
            substitutions = enumerate_mapping_subs(self.mapping_values)
            if index_start is not None:
                substitutions = [
                    {**sub, "index": str(index_start + i)}
                    for i, sub in enumerate(substitutions)
                ]
        # An item's ``also`` metadata adds a pass per row, its fields over the item's.
        substitutions = [
            {**sub, **extra}
            for sub in substitutions
            for extra in ({}, *sub.get("also", ()))
        ]
        if mapping_tokens := self.mapping_values.get("tokens"):
            for key, value in mapping_tokens.items():
                if unbalanced(value):
                    raise TokenError(
                        f"token '{key}' has a '{{' that opens no token: '{value}' "
                        f"(mapping '{self.mapping_name}')"
                    )
            substitutions = [
                {
                    **{
                        key: self._delimit(
                            self.substitute_loud(value, sub, f"token '{key}'")
                        )
                        for key, value in mapping_tokens.items()
                    },
                    **sub,
                }
                for sub in substitutions
            ]
        return substitutions

    def _passes(self, filter_expr: str, sub: dict[str, str], what: str) -> bool:
        """
        Evaluate a build-time ``filter`` against one substitution; an empty filter
        passes. An unknown token, or a ``{`` in the template opening none, stops the
        build; a substituted value is used as it is, braces and all.

        :param filter_expr: Rule-engine condition, possibly with placeholders.
        :param sub: Substitution dictionary for formatting.
        :param what: Caller description for the error message.
        :return: True if the filter passes.
        """
        if not filter_expr:
            return True
        if unbalanced(filter_expr):
            raise TokenError(
                f"{what} has a '{{' that opens no token: '{filter_expr}' "
                f"(mapping '{self.mapping_name}')"
            )
        return self.rules.evaluate(self.substitute_loud(filter_expr, sub, what))

    @staticmethod
    def _delimit(value: str) -> str:
        """
        Encapsulate condition-like token values in ``[]`` when a boolean
        operator sits at bracket depth zero, mirroring Kodi's own wrapping
        of skin ``<expression>`` bodies (GUIIncludes.cpp).

        :param value: Raw token value from the mapping.
        :return: Value, wrapped if it needs self-delimiting.
        """
        depth = 0
        for ch in value:
            if ch in "([{":
                depth += 1
            elif ch in ")]}":
                depth -= 1
            elif ch in "|+" and depth == 0:
                return f"[{value}]"
        return value

    def generate_runtimejson_substitutions(
        self, runtime_rows: list[tuple[int, dict]], index_start: int
    ):
        """
        Layer each entry's scalar (string) fields over per-item metadata; non-string
        runtime values (e.g. xsp dicts) come from metadata only. Gated xsp specs
        compose here, where entry values are known; config defaults resolve lazily.

        :param runtime_rows: (state index, entry) pairs from ``live_rows``.
        :param index_start: Starting index value (default 1).
        :return: List of substitution dictionaries for template expansion.
        """
        # Numbered by built row, so a skipped orphan leaves no gap for {index±1}.
        return [
            self._runtimejson_substitution(index, item, index_start + position)
            for position, (index, item) in enumerate(runtime_rows)
        ]

    def _runtimejson_substitution(self, index: int, item: dict, number: int) -> dict:
        """
        Build the substitution dict for a single runtime entry: resolved
        string fields over metadata, plus a composed xsp when the entry's
        metadata declares a gated spec.

        :param index: Position in the runtime state list.
        :param item: Raw runtime state entry.
        :param number: The entry's ``index`` token.
        :return: Substitution dict for template expansion.
        """
        mapping_item = item["mapping_item"]
        resolved = self.runtime_manager.resolved_entry(self.mapping_name, index)
        sub = inject_metadata(
            self.metadata,
            {
                self.placeholders.get("key"): mapping_item,
                "index": str(number),
                **{
                    k: v
                    for k, v in resolved.items()
                    if k != "mapping_item" and isinstance(v, str)
                },
            },
            mapping_item,
        )
        if composed := self.compose_xsp(mapping_item, resolved):
            sub["xsp"] = composed
        return sub

    def encode_xsp(self, xsp: dict) -> str:
        """
        Encode an xsp dict into a query string, keeping infolabel and
        variable tokens literal so Kodi resolves them at runtime.

        :param xsp: Smart-playlist definition.
        :return: URL-encoded ``?xsp=`` query string.
        """
        literals = []

        def _stash(match: re.Match) -> str:
            literals.append(match.group(0))
            return f"\x00{len(literals) - 1}\x00"

        encoded = quote(XSP_LITERAL_PATTERN.sub(_stash, json.dumps(xsp)))
        for position, literal in enumerate(literals):
            encoded = encoded.replace(f"%00{position}%00", literal)
        encoded = XSP_ESC_QUOTES_PATTERN.sub(r"\1", encoded)
        return f"?xsp={encoded}"

    @staticmethod
    def _xsp_is_gated(spec) -> bool:
        """
        True when an xsp spec dict carries any rule with a ``gate`` field,
        meaning it composes per-entry at runtime rather than encoding at
        build time.

        :param spec: Candidate xsp spec.
        :return: True for gated dict specs.
        """
        if not isinstance(spec, dict):
            return False
        rules = next(iter(spec.get("rules", {}).values()), [])
        return any("gate" in rule for rule in rules)

    def compose_xsp(self, item: str, fields: dict) -> str | None:
        """
        Compose an entry's xsp from a gated ``xsp`` spec, whose rules carry ``gate``
        keys naming entry fields that must read true to include them. Plain (ungated)
        specs return None and pass through untouched.

        :param item: Mapping_item whose metadata carries the spec.
        :param fields: Resolved entry fields gating the optional rules.
        :return: ``?xsp=`` query string, or None when no spec is declared.
        """
        spec = self.metadata.get(item, {}).get("xsp")
        if not self._xsp_is_gated(spec):
            return None
        combinator, rules = next(iter(spec["rules"].items()))
        kept = [
            {k: v for k, v in rule.items() if k != "gate"}
            for rule in rules
            if "gate" not in rule or str(fields.get(rule["gate"], "")).lower() == "true"
        ]
        return self.encode_xsp({**spec, "rules": {combinator: kept}})

    def _prepare_xsp_urls(self) -> None:
        """
        Encode static xsp dicts in the builder-local metadata copy into ``?xsp=``
        strings, preserving infolabel and variable tokens. Gated specs stay dicts
        for per-entry composition. The shared registry is never touched.
        """

        for meta in self.metadata.values():
            if "xsp" in meta and not self._xsp_is_gated(meta["xsp"]):
                meta["xsp"] = self.encode_xsp(meta["xsp"])

    def _cross_foreign_roster(
        self,
        substitutions,
        foreign_name: str,
        element_name: str,
    ):
        """
        Cross-multiply substitutions with a foreign mapping's item roster,
        injected under the foreign mapping's own placeholder names.

        :param substitutions: Current substitution dicts.
        :param foreign_name: Foreign mapping whose items form the axis.
        :param element_name: Template name for error context.
        :return: Cross-multiplied substitution dicts.
        """
        if not self.registry or foreign_name not in self.registry:
            raise TokenError(
                f"items_from '{foreign_name}' unknown (template '{element_name}')"
            )
        foreign = self.registry[foreign_name]
        placeholders = foreign.get("placeholders", {})
        key_name = placeholders.get("key")
        value_name = placeholders.get("value")
        roster = foreign.get("items") or []
        if not key_name:
            raise TokenError(
                f"items_from '{foreign_name}' declares no key placeholder "
                f"(template '{element_name}')"
            )
        if isinstance(roster, dict):
            if not value_name:
                raise TokenError(
                    f"items_from '{foreign_name}' has a dict roster but no "
                    f"value placeholder (template '{element_name}')"
                )
            pairs = [
                {key_name: outer, value_name: inner}
                for outer, inners in roster.items()
                for inner in inners
            ]
        else:
            pairs = [{key_name: item} for item in roster]
        return [{**sub, **pair} for sub in substitutions for pair in pairs]

    def _group_substitutions(
        self, template_name: str, substitutions, items: list | None = None
    ):
        """
        Group substitutions by their expanded template name. When all were filtered
        out, a name that fills in without a row (literal, mapping tokens, the
        template's ``items``) still yields empty groups, so a reader finds it.

        :param template_name: Template name, possibly with placeholders.
        :param substitutions: List of substitution dicts (may be empty).
        :param items: The template's ``items``, if it has any.
        :return: Mapping of expanded name → list of substitutions.
        """
        grouped = defaultdict(list)
        for sub in substitutions:
            key = self.substitute_loud(template_name, sub, f"name '{template_name}'")
            grouped[key].append(sub)
            self.group_map[key] = sub
        if not grouped:
            for name in self._token_only_names(template_name, items):
                grouped[name] = []
        return grouped

    def _token_only_names(self, template_name: str, items: list | None) -> list[str]:
        """
        Render a name per template item against mapping-level tokens alone.

        :param template_name: Template name, possibly with placeholders.
        :param items: The template's ``items``, if it has any.
        :return: Fully resolved names, none if per-row placeholders remain.
        """
        tokens = self.mapping_values.get("tokens") or {}
        constant = {k: v for k, v in tokens.items() if "{" not in v}
        passes = [{"item": str(item)} for item in items] if items else [{}]
        try:
            return [
                self.substitute_loud(
                    template_name, {**constant, **loop}, "a token-only name"
                )
                for loop in passes
            ]
        except TokenError:
            return []

    def substitute(self, template: str, substitutions: dict[str, str]) -> str:
        """
        Value substitution: an unknown token raises, naming the template, unless
        marked optional as ``{name?}``.

        :param template: Template string with placeholders.
        :param substitutions: Dict of key-value substitutions.
        :return: Formatted string.
        """
        return render(
            template,
            substitutions,
            registry=self.registry,
            context=f" in '{self.element_name}' (mapping '{self.mapping_name}')",
        )

    def substitute_loud(
        self, template: str, substitutions: dict[str, str], what: str
    ) -> str:
        """
        Loud substitution for names and filters: unknown tokens raise.

        :param template: Template string with placeholders.
        :param substitutions: Dict of key-value substitutions.
        :param what: Caller description for the error message.
        :return: Formatted string.
        """
        return render(
            template,
            substitutions,
            registry=self.registry,
            context=f" in {what} (mapping '{self.mapping_name}')",
        )

    def substitute_strict(self, template, tokens: dict[str, str]):
        """
        Walk a template tree and substitute only placeholders resolvable from
        ``tokens``, leaving all others intact. Does not prune empty values —
        pruning happens in the downstream per-item expansion.

        :param template: Template string, list, or dict to walk.
        :param tokens: Dict of template-level token values.
        :return: Tree with template-level placeholders resolved.
        """
        if isinstance(template, str):
            return render(
                template,
                tokens,
                mode="leave",
                registry=self.registry,
                context=f" (mapping '{self.mapping_name}')",
            )
        if isinstance(template, list):
            return [self.substitute_strict(item, tokens) for item in template]
        if isinstance(template, dict):
            return {k: self.substitute_strict(v, tokens) for k, v in template.items()}
        return template

    def _add_loop_position_flags(self, substitutions: list[dict[str, str]]) -> None:
        """
        Inject loop-position strings into every substitution dict in place: ``count``,
        ``is_first``/``is_last`` ('true' on the first/last entry only), and how many
        earlier entries share its mapping item (``instance``) or ``parent`` ('0' first).

        :param substitutions: List of substitution dictionaries to annotate.
        """
        total = len(substitutions)
        last = total - 1
        count_str = str(total)
        key = self.placeholders.get("key")
        seen = Counter()
        siblings = Counter()
        for i, sub in enumerate(substitutions):
            sub["count"] = count_str
            sub["is_first"] = "true" if i == 0 else "false"
            sub["is_last"] = "true" if i == last else "false"
            sub["instance"] = str(seen[sub.get(key)])
            sub["parent_instance"] = str(siblings[sub.get("parent")])
            seen[sub.get(key)] += 1
            siblings[sub.get("parent")] += 1


class ExpressionsBuilder(BaseBuilder):
    """
    Builder that processes expression definitions by expanding all possible
    variations and handles conditional logic.
    """

    def process_elements(self, element_name: str, element_data):
        """
        Overrides BaseBuilder class, calling super().process_elements then
        applying fallback logic after substitution.

        :param element_name: Expression name template.
        :param element_data: Dictionary of rule definitions and items.
        :return: Generator yielding final expression dict.
        """
        resolved = {}
        for d in super().process_elements(element_name, element_data):
            resolved.update(d)

        yield self._apply_fallbacks(resolved, element_data)

    def group_and_expand(
        self,
        template_name: str,
        data,
        substitutions,
    ) -> dict[str, str | None]:
        """
        Groups substitutions and resolves values based on expression rules.

        :param template_name: Expression key pattern with placeholders.
        :param data: Raw template and rule data.
        :param substitutions: List of substitution dicts.
        :return: Dictionary of {expression_key: expression_value}.
        """
        grouped = self._group_substitutions(
            template_name, substitutions, data.get("items")
        )
        return {
            key: " | ".join(resolved) if resolved else None
            for key, subs in grouped.items()
            for resolved in [self.resolve_values(subs, data)]
        }

    def resolve_values(self, subs, data) -> list[str]:
        """
        Resolves rules for each substitution group and returns values.
        Repeated values are kept once, in the order they first fired.

        :param subs: List of substitution dictionaries for one group.
        :param data: Template rule data.
        :return: List of expression values (or "false" fallback).
        """
        resolved = []
        rules = data.get("rules", [])

        for sub in subs:
            for rule in rules:
                condition = rule.get("condition")

                if condition:
                    formatted_condition = self.substitute(condition, sub)
                    if not self.rules.evaluate(formatted_condition):
                        continue

                value = self.substitute(rule["value"], sub)
                value = elide_true(value) or value

                if rule["type"] == "assign":
                    return [value]
                elif rule["type"] == "append":
                    resolved.append(value)
                else:
                    raise ValueError(f"Unsupported rule type: {rule['type']}")
        return list(dict.fromkeys(resolved)) or ["false"]

    def _apply_fallbacks(
        self, resolved: dict[str, str | None], expr_data
    ) -> dict[str, str | None]:
        """
        Applies fallback values to expression groups when needed.

        :param resolved: Dict of resolved expressions.
        :param expr_data: The expression's full rule definition.
        :return: Updated resolved expression dict with fallbacks applied.
        """
        fallbacks = expr_data.get("fallbacks")
        fallback_key = expr_data.get("fallback_key")
        if not fallbacks or not fallback_key:
            return resolved

        all_exprs_by_group = defaultdict(list)
        for expr_name in resolved:
            sub = self.group_map.get(expr_name, {})
            if fallback_key in sub:
                all_exprs_by_group[sub[fallback_key]].append(expr_name)

        for group_key, expr_list in all_exprs_by_group.items():
            fallback_entry = fallbacks.get(group_key) or fallbacks.get("*")
            if not fallback_entry:
                continue

            fallback_item = fallback_entry.get("target_item")
            fallback_value = fallback_entry.get("value")
            if not fallback_item or fallback_value is None:
                continue

            target_expr = next(
                (
                    name
                    for name in expr_list
                    if self.group_map[name].get("item") == fallback_item
                ),
                None,
            )

            if not target_expr:
                log.verbose(
                    f"{self.__class__.__name__} → [Fallback skipped] No match for "
                    f"fallback_item '{fallback_item}' in group '{group_key}'",
                )
                continue

            others = {
                name: resolved[name]
                for name in expr_list
                if self.group_map[name].get("item") != fallback_item
                and resolved.get(name) not in ("false", None)
            }

            resolved[target_expr] = (
                self.rules.invert(others)
                if fallback_value in ("invert()", "{invert}")
                else fallback_value
            ) or "true"

            log.verbose(
                f"{self.__class__.__name__} → [Fallback applied] {target_expr} = "
                f"{resolved[target_expr]} (group: {group_key}, others: {list(others)})",
            )

        return resolved


class IncludesBuilder(BaseBuilder):
    """
    Expands Kodi XML 'include' templates by substituting placeholders and encoding
    XSP metadata. Handles recursive multi-level expansions for dynamic XML generation.
    """

    def group_and_expand(
        self,
        template_name: str,
        data,
        substitutions,
    ):
        """
        Groups substitutions by expanded template names and expands values.

        :param template_name: Template string possibly containing placeholders.
        :param data: Dictionary representing XML structure.
        :param substitutions: List of substitution dictionaries.
        :return: Dictionary of {include_name: expanded include element}.
        """
        grouped = self._group_substitutions(
            template_name, substitutions, data.get("items")
        )
        return {
            key: (
                self.resolve_values(subs, data["include"])
                if subs
                else {"include": self._empty_include_shell(data["include"], key)}
            )
            for key, subs in grouped.items()
        }

    def resolve_values(self, substitutions, include_element):
        """
        Resolves the include element recursively with substitutions. Template-level
        tokens (currently 'count') are pre-substituted tree-wide before per-item
        expansion, so they don't trigger multiplication in contains_placeholder.

        :param substitutions: List of substitution dictionaries.
        :param include_element: Dictionary representing the include XML structure.
        :return: Dictionary holding the expanded ``include`` element.
        """
        template_tokens = {"count": str(len(substitutions))}
        pre_resolved = self.substitute_strict(include_element, template_tokens)
        return {"include": self.recursive_expand(pre_resolved, substitutions)}

    def contains_placeholder(self, data, substitutions) -> bool:
        """
        Recursively check whether data contains any placeholder that references
        a substitution key, including arithmetic placeholders such as
        ``{index1}``, ``{index-count-1}`` or ``{min(count*100, 800)}``.

        :param data: Data structure (dict, list, or string) to inspect.
        :param substitutions: List of substitution dictionaries.
        :return: True if any ``{...}`` token in ``data`` references a substitution key.
        """
        if isinstance(data, dict):
            return any(
                self.contains_placeholder(value, substitutions)
                for value in data.values()
            )
        elif isinstance(data, list):
            return any(self.contains_placeholder(item, substitutions) for item in data)
        elif isinstance(data, str):
            if "{" not in data:
                return False
            sub_keys = {key for sub in substitutions for key in sub}
            return any(word in sub_keys for word in token_words(data))
        return False

    def recursive_expand(self, data, substitutions):
        """
        Recursively expands placeholders within dictionaries and lists, explicitly
        removing elements and attributes with empty "@value" or "#text" after
        substitution.

        :param data: Data structure (dict, list, or string) with potential placeholders.
        :param substitutions: List of substitution dictionaries.
        :return: The data with placeholders expanded and empty entries removed.
        """

        if isinstance(data, dict):
            expanded_dict = {
                key: self.recursive_expand(value, substitutions)
                for key, value in data.items()
            }
            if expanded_dict.get("@value") == "" or expanded_dict.get("#text") == "":
                return {}
            return {
                k: v
                for k, v in expanded_dict.items()
                if v not in ({}, [], "", None) or k == "nested"
            }

        elif isinstance(data, list):
            expanded_list = []
            for item in data:
                expand_multiple = self.contains_placeholder(item, substitutions)
                sub_list = substitutions if expand_multiple else [substitutions[0]]
                for sub in sub_list:
                    expanded_item = self.recursive_expand(item, [sub])
                    if expanded_item not in ({}, [], "", None):
                        expanded_list.append(expanded_item)

            return expanded_list

        elif isinstance(data, str):
            return self.substitute(data, substitutions[0])

        return data

    @staticmethod
    def _empty_include_shell(include_element: dict, name: str) -> dict:
        """
        Reduce an include element to its attributes only — a named include
        with an empty body. Emitted when every loop value was filtered out,
        so an include hardcoded-referenced in skin XML still resolves.

        :param include_element: Include element dict from the template.
        :param name: The include's expanded name.
        :return: Its ``@`` attributes and a placeholder description, so it isn't empty.
        """
        shell = {k: v for k, v in include_element.items() if k.startswith("@")}
        shell["@name"] = name
        shell["description"] = "placeholder"
        return shell


class VariablesBuilder(BaseBuilder):
    """
    Builder that generates Kodi-style variable definitions with condition/value pairs:
    ordinary shape (``{values: [...]}``, one variable per template) or cluster shape
    (``{outputs, rows}``, multiple variables sharing a single row cascade).
    """

    def group_and_expand(
        self,
        template_name: str,
        data,
        substitutions,
    ):
        """
        Cluster templates emit one variable per declared output sharing a row
        cascade; ordinary templates emit one variable per template (optionally indexed).
        ``split`` moves each guard's rows into a variable of their own (``_split``).

        :param template_name: Template for variable name.
        :param data: Rule and value definitions for the variable.
        :param substitutions: List of substitution dicts.
        :return: Dictionary of variable name → value list.
        """
        if "outputs" in data:
            return self._expand_cluster(data, substitutions)

        grouped = self._group_substitutions(
            template_name, substitutions, data.get("items")
        )
        return {
            variable["name"]: variable["values"]
            for name, subs in grouped.items()
            for variable in self.resolve_values(name, subs, data)
        }

    def _expand_cluster(
        self,
        data: dict[str, Any],
        substitutions: list[dict[str, Any]],
    ) -> dict[str, list[dict[str, str]]]:
        """
        Expand a cluster into one variable per declared output. Subs are
        grouped by the variable name each produces, then expanded with the
        same block rules as ordinary templates.

        :param data: Cluster template dict with ``outputs`` and ``rows``.
        :param substitutions: Substitution dicts from the loop expansion.
        :return: Mapping of variable name to list of value dicts.
        """
        outputs = data.get("outputs", {})
        blocks = self._as_blocks(data.get("rows", []))
        result = {}

        for output_key, name_template in outputs.items():
            projected = self._project_cluster_output(blocks, output_key)

            # With no subs a name still emits if it needs no row (a constant, or filled
            # by mapping tokens and template items), with token-free rows only.
            if substitutions:
                grouped = defaultdict(list)
                for sub in substitutions:
                    grouped[self.substitute(name_template, sub)].append(sub)
            else:
                grouped = {
                    name: []
                    for name in self._token_only_names(name_template, data.get("items"))
                }

            for name, group_subs in grouped.items():
                result |= self._split(name, projected, group_subs, data)

        return result

    def _project_cluster_output(
        self,
        blocks: list[list[dict[str, str]]],
        output_key: str,
    ) -> list[list[dict[str, str]]]:
        """
        Project cluster blocks onto one output. Rows not contributing to it
        (sparse rows) and blocks empty for it are dropped.

        :param blocks: Normalised cluster row blocks.
        :param output_key: Output name to project onto.
        :return: List of {condition, value} pair blocks for this output.
        """
        projected = []
        for block in blocks:
            pairs = [
                {
                    "condition": row.get("condition", ""),
                    "filter": row.get("filter", ""),
                    "value": row[output_key],
                }
                for row in block
                if output_key in row
            ]
            if pairs:
                projected.append(pairs)
        return projected

    def resolve_values(
        self,
        template_name: str,
        subs: list[dict[str, Any]],
        data: dict[str, Any],
    ) -> list[dict[str, Any]]:
        """
        Build one variable from a template and its substitution group.

        :param template_name: Name pattern of variable.
        :param subs: Substitution group for this variable (may be empty).
        :param data: Variable definition including values.
        :return: The resolved variable dict, then those split from it.
        """
        name = self.substitute(template_name, subs[0] if subs else {})
        blocks = self._as_blocks(data.get("values", []))
        return [
            {"name": key, "values": values}
            for key, values in self._split(name, blocks, subs, data).items()
        ]

    def _split(
        self,
        name: str,
        blocks: list[list[dict[str, str]]],
        subs: list[dict[str, Any]],
        data: dict[str, Any],
    ) -> dict[str, list[dict[str, str]]]:
        """
        Expand blocks into ``name``. With ``split``, the rows its condition opens go
        into one ``{name}__{n}`` per distinct guard, with the rows after them, and
        ``name`` keeps a row for each: Kodi 22 copies every row on each read.

        :param name: Variable name.
        :param blocks: Normalised list of blocks.
        :param subs: Substitution group (may be empty).
        :param data: Template, for ``split`` and ``split_filter``.
        :return: Mapping of variable name to list of value dicts.
        """
        guard = data.get("split")
        rule, what = data.get("split_filter", ""), f"the split_filter of '{name}'"
        guards = defaultdict(list)
        if guard and all(self._passes(rule, sub, what) for sub in subs):
            for sub in subs:
                guards[self.substitute(guard, sub)].append(sub)
        opened = [
            i
            for i, block in enumerate(blocks)
            if any(row.get("condition", "").startswith(guard or " ") for row in block)
        ]
        if len(guards) < 2 or not opened:
            return {
                name: self._ensure_nonempty(self._expand_blocks(blocks, subs, name))
            }

        first, last = opened[0], opened[-1] + 1
        bare = [
            [
                {
                    **row,
                    "condition": row.get("condition", "")
                    .removeprefix(guard)
                    .removeprefix(" + "),
                }
                for row in block
            ]
            for block in blocks[first:last]
        ]
        tail = self._expand_blocks(blocks[last:], subs, name)
        outer, inner = self._expand_blocks(blocks[:first], subs, name), {}
        for number, (condition, group) in enumerate(guards.items()):
            if rows := self._expand_blocks(bare, group, name):
                part = f"{name}__{number}"
                inner[part] = self._dedup_rows(rows + tail)
                outer.append({"condition": condition, "value": f"$VAR[{part}]"})
        return {name: self._ensure_nonempty(self._dedup_rows(outer + tail))} | inner

    @staticmethod
    def _as_blocks(values: list) -> list[list[dict[str, str]]]:
        """
        Normalise a values/rows list into blocks. A bare dict becomes a
        one-row block; a list is an explicit multi-row block.

        :param values: Raw values (ordinary) or rows (cluster) list.
        :return: List of blocks, each a list of row dicts.
        """
        return [v if isinstance(v, list) else [v] for v in values]

    @staticmethod
    def _ensure_nonempty(values: list) -> list:
        """
        Guarantee at least one value row: a ``<variable>`` with no ``<value>`` children
        is undefined in Kodi (``$VAR[...] is not defined``), so a single empty
        ``<value/>`` keeps it defined, resolving to an empty string.

        :param values: Resolved list of value dicts (may be empty).
        :return: The list, or a single empty value row if it was empty.
        """
        return values or [{"value": ""}]

    @staticmethod
    def _block_has_placeholder(block: list[dict[str, str]]) -> bool:
        """
        Report whether a block varies per substitution.

        :param block: A list of {condition, value} pair dicts.
        :return: True if any field of any row contains a placeholder.
        """
        return any(
            isinstance(field, str) and "{" in field
            for pair in block
            for field in pair.values()
        )

    def _resolve_pair(
        self, pair: dict[str, str], sub: dict[str, Any]
    ) -> dict[str, str]:
        """
        Format one condition/value pair against a substitution. ``condition`` is
        omitted if absent or empty after substitution, giving a bare ``<value>``;
        an empty ``value`` is preserved as an explicit terminator.

        :param pair: A {condition, value} template dict.
        :param sub: Substitution dictionary for formatting.
        :return: Formatted value dict.
        """
        resolved = {"value": self.substitute(pair.get("value", ""), sub)}
        condition = elide_true(self.substitute(pair.get("condition", ""), sub))
        if condition:
            resolved["condition"] = condition
        return resolved

    def _expand_blocks(
        self,
        blocks: list[list[dict[str, str]]],
        subs: list[dict[str, Any]],
        name: str,
    ) -> list[dict[str, str]]:
        """
        Expand blocks into a flat list in declared order: a block with any placeholder
        once per substitution, as a unit, else once in place. Rows failing their own
        ``filter`` and rows Kodi never reads (``_dedup_rows``) are dropped.

        :param blocks: Normalised list of blocks.
        :param subs: Substitution group (may be empty).
        :param name: Variable name, for the row filter's error message.
        :return: Flat list of formatted value dicts.
        """
        flattened = []
        what = f"a row filter of '{name}'"
        for block in blocks:
            for sub in subs if self._block_has_placeholder(block) else [{}]:
                flattened.extend(
                    self._resolve_pair(p, sub)
                    for p in block
                    if self._passes(p.get("filter", ""), sub, what)
                )
        return self._dedup_rows(flattened)

    @staticmethod
    def _dedup_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
        """
        Drop rows Kodi never reads: duplicates of an earlier (condition, value), and
        every row after the first unconditioned one (SkinVariable.cpp stops there).

        :param rows: Flat list of resolved {condition, value} dicts.
        :return: Filtered list preserving first occurrences.
        """
        seen = set()
        result = []
        for row in rows:
            key = (row.get("condition", ""), row["value"])
            if key not in seen:
                seen.add(key)
                result.append(row)
                if "condition" not in row:
                    break
        return result
