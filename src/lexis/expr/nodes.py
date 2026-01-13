"""Immutable expression trees.

Five node kinds cover everything Lexis can discover: constants, variables, one-argument
functions, the four arithmetic operators, and powers with a fixed rational exponent. Keeping
exponents rational and out of the constant fitter means `x^2` can never drift to `x^1.98`, and
it lets units be tracked exactly.
"""

from __future__ import annotations

from collections.abc import Iterator
from fractions import Fraction
from typing import Any

FUNCTIONS = ("exp", "log", "sin", "cos", "tanh")
ARITHMETIC = ("+", "-", "*", "/")

# Node weights used by `Expr.complexity`. Leaves and arithmetic cost 1.
FUNCTION_COST = 2
POWER_COST = 2


class Expr:
    """Base class. Nodes are compared by structure and must never be mutated."""

    __slots__ = ("_hash", "_key", "complexity", "size")

    size: int
    complexity: int
    _hash: int | None
    _key: tuple[Any, ...] | None

    @property
    def children(self) -> tuple[Expr, ...]:
        return ()

    def _identity(self) -> tuple[Any, ...]:
        raise NotImplementedError

    def sort_key(self) -> tuple[Any, ...]:
        """Total order used to put commutative operands in canonical position."""
        raise NotImplementedError

    def __hash__(self) -> int:
        if self._hash is None:
            self._hash = hash(self._identity())
        return self._hash

    def __eq__(self, other: object) -> bool:
        if self is other:
            return True
        if type(self) is not type(other) or not isinstance(other, Expr):
            return False
        return hash(self) == hash(other) and self._identity() == other._identity()

    def __repr__(self) -> str:
        from lexis.expr.printing import to_text

        return to_text(self)

    # Operator overloads keep library code and tests readable.
    def __add__(self, other: Expr | float) -> Expr:
        return Binary("+", self, as_expr(other))

    def __radd__(self, other: float) -> Expr:
        return Binary("+", as_expr(other), self)

    def __sub__(self, other: Expr | float) -> Expr:
        return Binary("-", self, as_expr(other))

    def __rsub__(self, other: float) -> Expr:
        return Binary("-", as_expr(other), self)

    def __mul__(self, other: Expr | float) -> Expr:
        return Binary("*", self, as_expr(other))

    def __rmul__(self, other: float) -> Expr:
        return Binary("*", as_expr(other), self)

    def __truediv__(self, other: Expr | float) -> Expr:
        return Binary("/", self, as_expr(other))

    def __rtruediv__(self, other: float) -> Expr:
        return Binary("/", as_expr(other), self)

    def __pow__(self, exponent: Fraction | int | float) -> Expr:
        return Pow(self, Fraction(exponent).limit_denominator(12))


class Const(Expr):
    """A numeric constant. The fitter is free to change its value."""

    __slots__ = ("value",)

    def __init__(self, value: float) -> None:
        self.value = float(value)
        self.size = 1
        self.complexity = 1
        self._hash = None
        self._key = None

    def _identity(self) -> tuple[Any, ...]:
        return ("c", self.value)

    def sort_key(self) -> tuple[Any, ...]:
        return (0, "", self.value)

    def __reduce__(self) -> tuple[Any, ...]:
        return (Const, (self.value,))


class Var(Expr):
    """An input column, referred to by name."""

    __slots__ = ("name",)

    def __init__(self, name: str) -> None:
        self.name = name
        self.size = 1
        self.complexity = 1
        self._hash = None
        self._key = None

    def _identity(self) -> tuple[Any, ...]:
        return ("v", self.name)

    def sort_key(self) -> tuple[Any, ...]:
        return (1, self.name)

    def __reduce__(self) -> tuple[Any, ...]:
        return (Var, (self.name,))


class Unary(Expr):
    """A one-argument function from `FUNCTIONS`."""

    __slots__ = ("arg", "op")

    def __init__(self, op: str, arg: Expr) -> None:
        self.op = op
        self.arg = arg
        self.size = 1 + arg.size
        self.complexity = FUNCTION_COST + arg.complexity
        self._hash = None
        self._key = None

    @property
    def children(self) -> tuple[Expr, ...]:
        return (self.arg,)

    def _identity(self) -> tuple[Any, ...]:
        return ("u", self.op, self.arg)

    def sort_key(self) -> tuple[Any, ...]:
        if self._key is None:
            self._key = (3, self.op, self.arg.sort_key())
        return self._key

    def __reduce__(self) -> tuple[Any, ...]:
        return (Unary, (self.op, self.arg))


class Binary(Expr):
    """One of `+ - * /`."""

    __slots__ = ("left", "op", "right")

    def __init__(self, op: str, left: Expr, right: Expr) -> None:
        self.op = op
        self.left = left
        self.right = right
        self.size = 1 + left.size + right.size
        self.complexity = 1 + left.complexity + right.complexity
        self._hash = None
        self._key = None

    @property
    def children(self) -> tuple[Expr, ...]:
        return (self.left, self.right)

    def _identity(self) -> tuple[Any, ...]:
        return ("b", self.op, self.left, self.right)

    def sort_key(self) -> tuple[Any, ...]:
        if self._key is None:
            self._key = (4, self.op, self.left.sort_key(), self.right.sort_key())
        return self._key

    def __reduce__(self) -> tuple[Any, ...]:
        return (Binary, (self.op, self.left, self.right))


class Pow(Expr):
    """`base` raised to a fixed rational exponent. Square root is `Pow(x, 1/2)`."""

    __slots__ = ("base", "exponent")

    def __init__(self, base: Expr, exponent: Fraction | int) -> None:
        self.base = base
        self.exponent = Fraction(exponent)
        self.size = 1 + base.size
        self.complexity = POWER_COST + base.complexity
        self._hash = None
        self._key = None

    @property
    def children(self) -> tuple[Expr, ...]:
        return (self.base,)

    def _identity(self) -> tuple[Any, ...]:
        return ("p", self.exponent, self.base)

    def sort_key(self) -> tuple[Any, ...]:
        if self._key is None:
            self._key = (2, self.base.sort_key(), self.exponent)
        return self._key

    def __reduce__(self) -> tuple[Any, ...]:
        return (Pow, (self.base, self.exponent))


def as_expr(value: Expr | float) -> Expr:
    return value if isinstance(value, Expr) else Const(value)


def walk(expr: Expr) -> Iterator[Expr]:
    """Yield every node, parents before children, left to right."""
    stack = [expr]
    while stack:
        node = stack.pop()
        yield node
        stack.extend(reversed(node.children))


def rebuild(node: Expr, children: tuple[Expr, ...]) -> Expr:
    """Copy `node` with different children."""
    if isinstance(node, Unary):
        return Unary(node.op, children[0])
    if isinstance(node, Binary):
        return Binary(node.op, children[0], children[1])
    if isinstance(node, Pow):
        return Pow(children[0], node.exponent)
    return node


def replace_at(expr: Expr, index: int, new: Expr) -> Expr:
    """Replace the node at pre-order position `index`."""
    if index == 0:
        return new
    index -= 1
    children = list(expr.children)
    for i, child in enumerate(children):
        if index < child.size:
            children[i] = replace_at(child, index, new)
            return rebuild(expr, tuple(children))
        index -= child.size
    raise IndexError("node index out of range")


def substitute(expr: Expr, mapping: dict[str, Expr]) -> Expr:
    """Replace variables by expressions."""
    if isinstance(expr, Var):
        return mapping.get(expr.name, expr)
    if not expr.children:
        return expr
    return rebuild(expr, tuple(substitute(c, mapping) for c in expr.children))


def constants(expr: Expr) -> list[float]:
    """Constant values in pre-order."""
    return [n.value for n in walk(expr) if isinstance(n, Const)]


def with_constants(expr: Expr, values: list[float]) -> Expr:
    """Copy `expr` with its constants replaced, in pre-order."""
    supply = iter(values)

    def go(node: Expr) -> Expr:
        if isinstance(node, Const):
            return Const(next(supply))
        if not node.children:
            return node
        return rebuild(node, tuple(go(c) for c in node.children))

    return go(expr)


def variables(expr: Expr) -> list[str]:
    """Sorted names of the variables used."""
    return sorted({n.name for n in walk(expr) if isinstance(n, Var)})


def skeleton(expr: Expr) -> str:
    """Structure with constant values blanked out. Equal skeletons differ only in constants."""
    if isinstance(expr, Const):
        return "#"
    if isinstance(expr, Var):
        return expr.name
    if isinstance(expr, Pow):
        return f"({skeleton(expr.base)}^{expr.exponent})"
    if isinstance(expr, Unary):
        return f"{expr.op}({skeleton(expr.arg)})"
    assert isinstance(expr, Binary)
    return f"({skeleton(expr.left)}{expr.op}{skeleton(expr.right)})"
