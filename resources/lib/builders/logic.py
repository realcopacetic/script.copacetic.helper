# author: realcopacetic

"""
RuleEngine: evaluates template conditions (constants, xml(), focused(), | and +,
named evaluators) and builds inversion expressions. Used by the builders and
windows/controls.py.
"""

import re

from resources.lib.shared import logger as log
from resources.lib.shared.utilities import condition


class RuleEngine:
    """
    Evaluates conditional expressions using predefined operators or Kodi conditions.
    Supports caching, inversion, and dynamic expression parsing.
    """

    # Matches "[not] EvaluatorKeyword(param1, param2)".
    CONDITION_PATTERN = re.compile(r"^(not\s+)?(\w+)\(\s*([^,]+)\s*,\s*([^)]+)\s*\)$")

    CONSTANTS = {"true": True, "false": False, "not true": False, "not false": True}

    CONDITION_MAP = {
        "in": lambda subj, vals: subj
        in [x.strip() for x in vals.strip("[]").split(",")],
        "equals": lambda subj, val: subj == val,
        "not_equals": lambda subj, val: subj != val,
        "startswith": lambda subj, prefix: subj.startswith(prefix),
        "endswith": lambda subj, suffix: subj.endswith(suffix),
        "contains": lambda subj, substring: substring in subj,
        "greaterthan": lambda subj, val: float(subj) > float(val),
        "lessthan": lambda subj, val: float(subj) < float(val),
        "greaterorequal": lambda subj, val: float(subj) >= float(val),
        "lessorequal": lambda subj, val: float(subj) <= float(val),
    }

    def __init__(self):
        """Initializes the RuleEngine with an empty condition cache."""
        self.condition_cache = {}
        # Set once an xml() or focused() test asked Kodi, so the answer can change.
        self.asked_kodi = False

    def evaluate(self, condition_str: str, runtime: bool = False) -> bool:
        """
        Evaluates a condition string, using cached results if available.

        :param condition_str: The condition string to evaluate.
        :param runtime: If True, disables result caching.
        :return: Boolean result of the evaluated condition.
        """
        if not runtime and condition_str in self.condition_cache:
            return self.condition_cache[condition_str]

        result = self._evaluate_condition(condition_str)

        if not runtime:
            self.condition_cache[condition_str] = result

        return result

    @staticmethod
    def _split_top(condition_str: str, operator: str) -> list[str]:
        """
        Split on operator where it sits outside every bracket.

        :param condition_str: Condition to split.
        :param operator: ``|`` or ``+``.
        :return: The operands; one when operator isn't at depth zero.
        """
        parts, depth, start = [], 0, 0
        for i, ch in enumerate(condition_str):
            if ch in "([{":
                depth += 1
            elif ch in ")]}":
                depth -= 1
            elif ch == operator and depth == 0:
                parts.append(condition_str[start:i])
                start = i + 1
        return [*parts, condition_str[start:]]

    def _evaluate_condition(self, condition_str: str) -> bool:
        """
        Parses and evaluates a condition string using regex and evaluators.

        :param condition_str: The full condition string to evaluate.
        :return: True if the condition evaluates successfully, else False.
        """
        # Constants, bare or negated (a token substituted into "not {flag}").
        if (constant := self.CONSTANTS.get(condition_str)) is not None:
            return constant

        if condition_str.lower().startswith("xml("):
            if not condition_str.endswith(")"):
                log.debug(f"RuleEngine: Malformed xml() condition: {condition_str}")
                return False

            inner = condition_str[4:-1].strip()
            self.asked_kodi = True
            return condition(inner)

        # focused(123) becomes Control.HasFocus(123), so a builder can substitute a name
        # for the id.
        if condition_str.lower().startswith("focused(") and condition_str.endswith(")"):
            inner = condition_str[8:-1].strip()
            if inner.isdigit():
                self.asked_kodi = True
                return condition(f"Control.HasFocus({inner})")

            # Non-numeric focused() args are resolved at runtime by the dynamic editor.
            return False

        # '|' (OR) binds looser than '+' (AND); a bracketed group is one operand.
        for operator, combine in (("|", any), ("+", all)):
            if len(parts := self._split_top(condition_str, operator)) > 1:
                return combine(self._evaluate_condition(part.strip()) for part in parts)

        # A token wrapped by the builder's _delimit, bare or negated.
        negated = condition_str.startswith("not [")
        group = condition_str[4:] if negated else condition_str
        if group.startswith("[") and group.endswith("]"):
            return negated != self._evaluate_condition(group[1:-1].strip())

        if match := self.CONDITION_PATTERN.match(condition_str):
            is_negative = match.group(1) is not None
            evaluator_keyword = match.group(2).lower()
            item1 = match.group(3).strip()
            item2 = match.group(4).strip()

            evaluator_func = self.CONDITION_MAP.get(evaluator_keyword)

            if evaluator_func:
                result = evaluator_func(item1, item2)
                return not result if is_negative else result

        return False

    def invert(self, values_dict: dict[str, str]) -> str:
        """
        Builds a Kodi boolean inversion expression from a dictionary of values.

        :param values_dict: Dictionary of expression values to invert.
        :return: A Kodi-formatted inversion expression string.
        """
        # "true" entries mean unconditional, and fallback allows at most one per group.
        values = [v for v in values_dict.values() if v and v != "false" and v != "true"]

        return "true" if not values else f"![{ ' | '.join(values) }]"
