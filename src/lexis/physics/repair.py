"""Turn dimensionally wrong candidates into consistent ones.

Random variation breaks units far more often than it respects them. Throwing those candidates
away wastes most of the search, so a broken part is multiplied by a product of variables that
has exactly the missing units: `exp(x)` becomes `exp(x*m*g/(k*T))`.
"""

from __future__ import annotations

from fractions import Fraction
from itertools import product

import numpy as np

from lexis.expr.nodes import Binary, Const, Expr, Pow, Unary, Var, rebuild
from lexis.expr.simplify import simplify
from lexis.physics.dimensions import PURE, WILD, Dimension, Found, UnitChecker, _Wild

_MAX_COMBINATIONS = 20_000


class UnitRepair:
    """Looks up products of variables by dimension."""

    def __init__(self, checker: UnitChecker, names: tuple[str, ...]) -> None:
        self.checker = checker
        self.table: dict[Dimension, list[tuple[Expr, float]]] = {}
        steps = (-2, -1, 0, 1, 2) if len(names) <= 4 else (-1, 0, 1)
        if len(steps) ** len(names) > _MAX_COMBINATIONS:
            names = names[:8]
            steps = (-1, 0, 1)
        dims = [checker.dims[n] for n in names]
        for powers in product(steps, repeat=len(names)):
            size = sum(abs(p) for p in powers)
            if size == 0:
                continue
            total = PURE
            expr: Expr = Const(1.0)
            for name, dim, p in zip(names, dims, powers, strict=True):
                if p:
                    total = total * dim**p
                    expr = expr * Pow(Var(name), p)
            self.table.setdefault(total, []).append((simplify(expr), 1.0 / size**2))
        self.groups = tuple(e for e, _ in self.table.get(PURE, []))

    def monomial(self, need: Dimension, rng: np.random.Generator) -> Expr | None:
        """A random product with the given units. Short products are more likely."""
        options = self.table.get(need)
        if not options:
            return None
        weights = np.cumsum([w for _, w in options])
        return options[int(np.searchsorted(weights, rng.random() * weights[-1]))][0]

    def repair(self, expr: Expr, rng: np.random.Generator) -> Expr | None:
        """A consistent variant of `expr`, or None if no product of variables can fix it."""
        fixed = self._fix(expr, rng)
        if fixed is None:
            return None
        out, dim = fixed
        return self._convert(out, dim, self.checker.target, rng)

    def _convert(
        self, expr: Expr, have: Found, need: Found, rng: np.random.Generator
    ) -> Expr | None:
        if isinstance(have, _Wild) or isinstance(need, _Wild) or have == need:
            return expr
        factor = self.monomial(need / have, rng)
        return None if factor is None else expr * factor

    def _fix(self, expr: Expr, rng: np.random.Generator) -> tuple[Expr, Found] | None:
        if isinstance(expr, Const):
            return expr, WILD if self.checker.mode == "infer" else PURE
        if isinstance(expr, Var):
            return expr, self.checker.dims[expr.name]
        parts = [self._fix(c, rng) for c in expr.children]
        if any(p is None for p in parts):
            return None
        args = [p for p in parts if p is not None]
        if isinstance(expr, Unary):
            inner = self._convert(*args[0], PURE, rng)
            return None if inner is None else (rebuild(expr, (inner,)), PURE)
        if isinstance(expr, Pow):
            base, dim = args[0]
            power: Fraction = expr.exponent
            out = rebuild(expr, (base,))
            return out, dim**power if isinstance(dim, Dimension) else WILD
        assert isinstance(expr, Binary)
        (a, da), (b, db) = args
        if expr.op in "+-":
            right = self._convert(b, db, da, rng)
            if right is None:
                return None
            return Binary(expr.op, a, right), db if isinstance(da, _Wild) else da
        whole = Binary(expr.op, a, b)
        if isinstance(da, _Wild) or isinstance(db, _Wild):
            return whole, WILD
        return whole, da * db if expr.op == "*" else da / db
