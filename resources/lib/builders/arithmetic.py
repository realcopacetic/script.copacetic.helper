# author: realcopacetic

"""
Arithmetic in the builder's tokens ("{count*100}"), worked out from the values
around them. Called by builders/substitution.py.
"""

import ast
import math
import operator
from functools import cache
from typing import Any, Mapping

_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
}

_FUNCS = {"min": min, "max": max, "ceil": math.ceil, "sqrt": math.sqrt}


def _eval_node(node: ast.AST, names: Mapping[str, Any]) -> Any:
    """
    Recursive AST walker for evaluate_expression.

    :param node: AST node to evaluate.
    :param names: Mapping of identifier to value; numbers and integer strings count.
    :return: Numeric result of the node.
    :raises ValueError: For unknown or non-numeric names, or unsupported syntax.
    """
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.Name):
        value = names.get(node.id)
        if isinstance(value, (int, float)):
            return value
        if isinstance(value, str):
            return int(value)
        raise ValueError(f"Unknown name '{node.id}'")
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return -_eval_node(node.operand, names)
    if isinstance(node, ast.BinOp) and type(node.op) in _BIN_OPS:
        return _BIN_OPS[type(node.op)](
            _eval_node(node.left, names), _eval_node(node.right, names)
        )
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id in _FUNCS
        and not node.keywords
    ):
        return _FUNCS[node.func.id](*(_eval_node(a, names) for a in node.args))
    raise ValueError(f"Unsupported expression node: {type(node).__name__}")


@cache
def _parse_expression(expr: str) -> ast.AST | None:
    """
    An expression's syntax tree, parsed once per text (the builder asks again for
    every pass); None when it isn't Python syntax.

    :param expr: Expression text.
    :return: The tree's body, or None.
    """
    try:
        return ast.parse(expr, mode="eval").body
    except (SyntaxError, ValueError):
        return None


def evaluate_expression(expr: str, names: Mapping[str, Any]) -> str | None:
    """
    Evaluate a small numeric expression against a name table. Supports + - * /,
    //, %, unary minus, parentheses, and min(), max(), ceil(), sqrt() with
    positional arguments.

    :param expr: Expression text (e.g. "count*100", "min(count*100, 800)").
    :param names: Identifier to numeric value; integer strings parsed, others ignored.
    :return: Stringified result (int when whole), or None if it cannot be evaluated.
    """
    if (node := _parse_expression(expr)) is None:
        return None
    try:
        # _eval_node reads only the names used: the builder passes all its tokens.
        result = _eval_node(node, names)
    except (ValueError, TypeError, ZeroDivisionError):
        return None

    if isinstance(result, float) and result.is_integer():
        result = int(result)
    return str(result)
