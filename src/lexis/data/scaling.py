"""Rescale columns whose magnitudes would hurt the search.

Columns are only ever divided by a power of ten. There is no centring, because a shift cannot be
folded back into most equations and has no meaning in dimensional analysis. Columns of ordinary
size are left alone, so an exact law such as `F = m*a` is not searched for with extra constants.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass

import numpy as np

from lexis.data.table import Array
from lexis.expr import Const, Expr, Var, simplify, substitute

_LOW, _HIGH = 1e-3, 1e3


@dataclass(frozen=True)
class Scaling:
    """Divisors for each column. Missing names mean 1."""

    factors: dict[str, float]
    target: str

    def apply(self, columns: Mapping[str, Array]) -> dict[str, Array]:
        return {k: v / self.factors.get(k, 1.0) for k, v in columns.items()}

    def undo(self, columns: Mapping[str, Array]) -> dict[str, Array]:
        return {k: v * self.factors.get(k, 1.0) for k, v in columns.items()}

    def restore(self, expr: Expr) -> Expr:
        """Rewrite an equation found on scaled columns in the original units."""
        swaps: dict[str, Expr] = {
            name: Var(name) / Const(f)
            for name, f in self.factors.items()
            if f != 1.0 and name != self.target
        }
        out = substitute(expr, swaps)
        top = self.factors.get(self.target, 1.0)
        return simplify(Const(top) * out) if swaps or top != 1.0 else out


def fit_scaling(columns: Mapping[str, Array], target: str) -> Scaling:
    factors = {}
    for name, values in columns.items():
        size = float(np.sqrt(np.mean(np.square(values))))
        extreme = size > 0 and not _LOW <= size <= _HIGH
        factors[name] = 10.0 ** round(math.log10(size)) if extreme else 1.0
    return Scaling(factors, target)
