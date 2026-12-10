"""A deliberately tiny, safe arithmetic evaluator for derived fields.

ERP line amounts are formulas (`qty * unit_price`). Storing that expression in
the ontology — rather than writing it into a template or a trigger — keeps the
derivation visible to anything that reads the model. This evaluator only
supports numbers, names, `+ - * / %`, unary minus and a few math helpers, so a
malformed or hostile formula cannot do anything but fail.
"""

from __future__ import annotations

import ast
import operator
from decimal import Decimal, InvalidOperation

_BIN = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
}
_UNARY = {ast.USub: operator.neg, ast.UAdd: operator.pos}
_COMPARE = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
}


def _num(value) -> Decimal:
    if value is None or value == "":
        return Decimal(0)
    if isinstance(value, Decimal):
        return value
    if isinstance(value, bool):
        return Decimal(int(value))
    if isinstance(value, (int, float)):
        return Decimal(str(value))
    try:
        return Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError(f"non-numeric value {value!r} in formula") from exc


def _round(value: Decimal, digits: int = 0) -> Decimal:
    return value.quantize(Decimal(1).scaleb(-int(digits)))


_FUNCS = {
    "round": _round,
    "abs": abs,
    "min": min,
    "max": max,
    "int": lambda x: Decimal(int(_num(x))),
}


def evaluate(expression: str, values: dict) -> Decimal:
    tree = ast.parse(expression, mode="eval")
    return _eval(tree.body, values)


def check(expression: str, values: dict) -> bool:
    """Evaluate a constraint such as ``qty > 0``. Returns False on any error."""
    try:
        tree = ast.parse(expression, mode="eval")
        result = _eval(tree.body, values, want_bool=True)
        return bool(result)
    except Exception:
        return False


def _eval(node, values: dict, want_bool: bool = False):
    if isinstance(node, ast.Compare):
        left = _eval(node.left, values)
        for op, comparator in zip(node.ops, node.comparators):
            fn = _COMPARE.get(type(op))
            if fn is None:
                raise ValueError("unsupported comparison")
            right = _eval(comparator, values)
            if not fn(left, right):
                return False
            left = right
        return True
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise ValueError(f"unsupported constant in formula: {node.value!r}")
        return Decimal(str(node.value))
    if isinstance(node, ast.Name):
        return _num(values.get(node.id))
    if isinstance(node, ast.BinOp) and type(node.op) in _BIN:
        left = _eval(node.left, values)
        right = _eval(node.right, values)
        if isinstance(node.op, ast.Div) and right == 0:
            return Decimal(0)
        return _BIN[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
        return _UNARY[type(node.op)](_eval(node.operand, values))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCS:
        args = [_eval(a, values) for a in node.args]
        return _num(_FUNCS[node.func.id](*args))
    raise ValueError(f"unsupported formula node: {ast.dump(node)}")
