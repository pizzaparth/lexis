"""Dimensional analysis.

A dimension is a vector of rational exponents over the SI base quantities. Fitted constants are
handled in one of two ways:

* `infer`: a constant may carry whatever units make the equation consistent, and those units are
  reported. `F = k*x` is accepted, with `k` in N/m.
* `strict`: constants are pure numbers. Dimensional constants must be declared by the user.

Both modes reject `length + time` and `sin(length)`.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from fractions import Fraction
from functools import cache
from typing import Literal

from lexis.expr.nodes import Binary, Const, Expr, Pow, Unary, Var

UnitMode = Literal["off", "infer", "strict"]

_BASE = (
    ("[mass]", "kg"),
    ("[length]", "m"),
    ("[time]", "s"),
    ("[current]", "A"),
    ("[temperature]", "K"),
    ("[substance]", "mol"),
    ("[luminosity]", "cd"),
)


class UnitError(ValueError):
    """A unit string could not be understood."""


@dataclass(frozen=True)
class Dimension:
    """Exponents of mass, length, time, current, temperature, amount, and luminosity."""

    powers: tuple[Fraction, ...] = (Fraction(0),) * len(_BASE)

    def __mul__(self, other: Dimension) -> Dimension:
        return Dimension(tuple(a + b for a, b in zip(self.powers, other.powers, strict=True)))

    def __truediv__(self, other: Dimension) -> Dimension:
        return Dimension(tuple(a - b for a, b in zip(self.powers, other.powers, strict=True)))

    def __pow__(self, q: Fraction | int) -> Dimension:
        return Dimension(tuple(a * q for a in self.powers))

    @property
    def is_pure(self) -> bool:
        return not any(self.powers)

    def __str__(self) -> str:
        parts = [
            unit if p == 1 else f"{unit}^{p if p.denominator == 1 else f'({p})'}"
            for (_, unit), p in zip(_BASE, self.powers, strict=True)
            if p
        ]
        return " ".join(parts) or "dimensionless"


PURE = Dimension()


@cache
def parse_unit(text: str) -> Dimension:
    """Read a unit such as `m/s^2`. An empty string or `1` means dimensionless."""
    if text.strip() in {"", "1", "-", "dimensionless"}:
        return PURE
    import pint

    # Pint reads AU as an absorbance unit. In a table of measurements it means astronomical unit.
    spelled = re.sub(r"\bAU\b", "au", text.replace("^", "**"))
    try:
        found = _registry().parse_units(spelled).dimensionality
    except (pint.PintError, AttributeError, TypeError, ValueError, SyntaxError) as error:
        raise UnitError(f"unknown unit {text!r}") from error
    known = {name: i for i, (name, _) in enumerate(_BASE)}
    powers = [Fraction(0)] * len(_BASE)
    for name, power in found.items():
        if name not in known:
            raise UnitError(f"unit {text!r} uses unsupported dimension {name}")
        powers[known[name]] = Fraction(power).limit_denominator(24)
    return Dimension(tuple(powers))


@cache
def _registry():  # type: ignore[no-untyped-def]
    import pint

    return pint.UnitRegistry()


class Violation(Exception):
    """An operation that has no physical meaning."""


class _Wild:
    """The dimension of a sub-expression that a free constant can adjust to anything."""


WILD = _Wild()
Found = Dimension | _Wild


class UnitChecker:
    """Checks expressions against the units of the variables and the target."""

    def __init__(
        self, units: Mapping[str, str], target: str, mode: UnitMode, names: list[str] | None = None
    ) -> None:
        self.mode = mode
        self.target = PURE
        self.dims: dict[str, Dimension] = {}
        if mode == "off":
            return
        missing = [n for n in [*(names or []), target] if n not in units]
        if missing:
            raise UnitError(
                f"units are missing for {', '.join(missing)}; use 1 for dimensionless columns"
            )
        self.dims = {name: parse_unit(unit) for name, unit in units.items()}
        self.target = self.dims[target]

    def ok(self, expr: Expr) -> bool:
        return self.explain(expr) is None

    def explain(self, expr: Expr) -> str | None:
        """Why `expr` is inconsistent, or None if it is fine."""
        if self.mode == "off":
            return None
        try:
            found = self._find(expr)
        except Violation as violation:
            return str(violation)
        if isinstance(found, Dimension) and found != self.target:
            return f"the result has units {found}, but the target has {self.target}"
        return None

    def constant_units(self, expr: Expr) -> list[Dimension]:
        """Units each constant needs, in pre-order. Assumes `expr` passed the check."""
        out: list[Dimension] = []
        if self.mode != "off":
            self._assign(expr, self.target, out)
        return out

    def _find(self, expr: Expr) -> Found:
        if isinstance(expr, Const):
            return WILD if self.mode == "infer" else PURE
        if isinstance(expr, Var):
            return self.dims[expr.name]
        if isinstance(expr, Unary):
            inner = self._find(expr.arg)
            if isinstance(inner, Dimension) and not inner.is_pure:
                raise Violation(f"{expr.op} needs a pure number, not {inner}")
            return PURE
        if isinstance(expr, Pow):
            inner = self._find(expr.base)
            return inner**expr.exponent if isinstance(inner, Dimension) else WILD
        assert isinstance(expr, Binary)
        a, b = self._find(expr.left), self._find(expr.right)
        if expr.op in "+-":
            if isinstance(a, _Wild):
                return b
            if isinstance(b, Dimension) and a != b:
                verb = "add" if expr.op == "+" else "subtract"
                raise Violation(f"cannot {verb} {a} and {b}")
            return a
        if isinstance(a, _Wild) or isinstance(b, _Wild):
            return WILD
        return a * b if expr.op == "*" else a / b

    def _assign(self, expr: Expr, need: Dimension, out: list[Dimension]) -> None:
        """Push the required dimension down to the constants."""
        if isinstance(expr, Const):
            out.append(need)
        elif isinstance(expr, Unary):
            self._assign(expr.arg, PURE, out)
        elif isinstance(expr, Pow):
            self._assign(expr.base, need ** (1 / expr.exponent), out)
        elif isinstance(expr, Binary):
            if expr.op in "+-":
                self._assign(expr.left, need, out)
                self._assign(expr.right, need, out)
                return
            a, b = self._find(expr.left), self._find(expr.right)
            if isinstance(a, _Wild) and isinstance(b, _Wild):
                # Either side could absorb the units. Give them to the left one.
                b = self._natural(expr.right)
            if isinstance(a, _Wild):
                assert isinstance(b, Dimension)
                a = need / b if expr.op == "*" else need * b
            elif isinstance(b, _Wild):
                b = need / a if expr.op == "*" else a / need
            self._assign(expr.left, a, out)
            self._assign(expr.right, b, out)

    def _natural(self, expr: Expr) -> Dimension:
        """Dimension of a flexible sub-expression when its constants are pure numbers."""
        strict = UnitChecker.__new__(UnitChecker)
        strict.mode, strict.dims, strict.target = "strict", self.dims, self.target
        try:
            found = strict._find(expr)
        except Violation:
            return PURE
        return found if isinstance(found, Dimension) else PURE
