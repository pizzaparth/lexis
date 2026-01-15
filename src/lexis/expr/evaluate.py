"""Vectorised evaluation and exact derivatives.

A tree is compiled once to postfix form and then run over whole columns. Any step that leaves
the real numbers stops evaluation with a reason. Lexis never uses "protected" operators such as
`x / 0 = 1`: they let a search return an equation that is not the one being scored.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np
from numpy.typing import NDArray

from lexis.expr.nodes import Binary, Const, Expr, Pow, Unary, Var

Array = NDArray[np.float64]
Columns = Mapping[str, Array]

_CONST, _VAR, _ADD, _SUB, _MUL, _DIV, _POW, _FUNC = range(8)
_BINARY = {"+": _ADD, "-": _SUB, "*": _MUL, "/": _DIV}
_NUMPY: dict[str, Any] = {
    "exp": np.exp,
    "log": np.log,
    "sin": np.sin,
    "cos": np.cos,
    "tanh": np.tanh,
}
_FAILURES = {
    "/": "division by zero",
    "log": "logarithm of a non-positive number",
    "exp": "overflow in exp",
    "pow": "power outside its real domain",
}


class InvalidExpression(ValueError):
    """Raised when an expression has no finite real value somewhere on the data."""


class Program:
    """A compiled expression. `theta` holds its constants in pre-order."""

    __slots__ = ("ops", "reason", "theta")

    def __init__(self, expr: Expr) -> None:
        ops: list[tuple[int, Any]] = []
        theta: list[float] = []

        def emit(node: Expr) -> None:
            if isinstance(node, Const):
                ops.append((_CONST, len(theta)))
                theta.append(node.value)
            elif isinstance(node, Var):
                ops.append((_VAR, node.name))
            elif isinstance(node, Unary):
                emit(node.arg)
                ops.append((_FUNC, node.op))
            elif isinstance(node, Pow):
                emit(node.base)
                q = node.exponent
                ops.append((_POW, int(q) if q.denominator == 1 else float(q)))
            elif isinstance(node, Binary):
                emit(node.left)
                emit(node.right)
                ops.append((_BINARY[node.op], None))

        emit(expr)
        self.ops = ops
        self.theta: Array = np.array(theta, dtype=float)
        self.reason: str | None = None

    def values(self, x: Columns, theta: Array | None = None) -> Array | None:
        """Evaluate, or return None and set `reason` if any point is invalid."""
        th = self.theta if theta is None else theta
        stack: list[Any] = []
        with np.errstate(all="ignore"):
            for code, arg in self.ops:
                if code == _VAR:
                    stack.append(x[arg])
                    continue
                if code == _CONST:
                    stack.append(th[arg])
                    continue
                if code == _FUNC:
                    out = _NUMPY[arg](stack[-1])
                    label = arg
                elif code == _POW:
                    out = _power(stack[-1], arg)
                    label = "pow"
                else:
                    right = stack.pop()
                    left = stack[-1]
                    label = "/"
                    if code == _ADD:
                        out = left + right
                    elif code == _SUB:
                        out = left - right
                    elif code == _MUL:
                        out = left * right
                    else:
                        out = left / right
                if not np.isfinite(out).all():
                    self.reason = (
                        "overflow"
                        if code in (_ADD, _SUB, _MUL)
                        else _FAILURES.get(label, "overflow")
                    )
                    return None
                stack[-1] = out
        self.reason = None
        out = stack[0]
        if np.ndim(out) == 0:
            if not np.isfinite(out):
                self.reason = "non-finite constant"
                return None
            return np.full(_length(x), float(out))
        return out  # type: ignore[no-any-return]

    def jacobian(self, x: Columns, theta: Array) -> tuple[Array, Array] | None:
        """Values and derivatives with respect to each constant, by forward-mode differentiation.

        Each constant appears once in the tree, so the two sides of a binary node never carry
        derivatives for the same constant and can simply be merged.
        """
        stack: list[tuple[Any, dict[int, Any]]] = []
        with np.errstate(all="ignore"):
            for code, arg in self.ops:
                if code == _VAR:
                    stack.append((x[arg], {}))
                    continue
                if code == _CONST:
                    stack.append((theta[arg], {arg: 1.0}))
                    continue
                if code in (_FUNC, _POW):
                    v, dv = stack.pop()
                    if code == _POW:
                        out = _power(v, arg)
                        slope = arg * _power(v, arg - 1) if dv else None
                    else:
                        out = _NUMPY[arg](v)
                        slope = _derivative(arg, v, out) if dv else None
                    stack.append((out, {k: slope * d for k, d in dv.items()}))
                else:
                    b, db = stack.pop()
                    a, da = stack.pop()
                    if code == _ADD:
                        out, grads = a + b, {**da, **db}
                    elif code == _SUB:
                        out, grads = a - b, {**da, **{k: -d for k, d in db.items()}}
                    elif code == _MUL:
                        out = a * b
                        grads = {k: d * b for k, d in da.items()}
                        grads.update({k: a * d for k, d in db.items()})
                    else:
                        out = a / b
                        grads = {k: d / b for k, d in da.items()}
                        if db:
                            slope = -out / b
                            grads.update({k: slope * d for k, d in db.items()})
                    stack.append((out, grads))
                if not np.isfinite(out).all():
                    return None
        value, grads = stack[0]
        n = _length(x)
        jac = np.empty((n, len(theta)))
        for k in range(len(theta)):
            jac[:, k] = grads.get(k, 0.0)
        if not np.isfinite(jac).all():
            return None
        return np.broadcast_to(np.asarray(value, dtype=float), (n,)), jac


def _length(x: Columns) -> int:
    return len(next(iter(x.values())))


def _power(v: Any, q: float) -> Any:
    if q == 2:
        return v * v
    if q == 0.5:
        return np.sqrt(v)
    if q == -1:
        return 1.0 / v
    return np.power(np.asarray(v, dtype=float), q)


def _derivative(name: str, v: Any, out: Any) -> Any:
    if name == "exp":
        return out
    if name == "log":
        return 1.0 / v
    if name == "sin":
        return np.cos(v)
    if name == "cos":
        return -np.sin(v)
    return 1.0 - out * out


def evaluate(expr: Expr, x: Columns) -> Array:
    """Evaluate `expr`, raising `InvalidExpression` with the reason if it cannot be done."""
    program = Program(expr)
    out = program.values(x)
    if out is None:
        raise InvalidExpression(program.reason)
    return out


def columns(names: Sequence[str], matrix: Array) -> dict[str, Array]:
    """View a 2-D array as named columns."""
    return {name: matrix[:, i] for i, name in enumerate(names)}
