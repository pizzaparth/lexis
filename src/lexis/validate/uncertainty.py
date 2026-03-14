"""Bootstrap intervals for fitted constants."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from lexis.expr import Expr, constants
from lexis.expr.evaluate import Array, Columns, Program
from lexis.search.fitting import fit_constants


@dataclass(frozen=True)
class Interval:
    """A fitted constant with its 95% bootstrap interval."""

    value: float
    low: float
    high: float

    @property
    def excludes_zero(self) -> bool:
        return self.low > 0 or self.high < 0

    @property
    def relative_width(self) -> float:
        return (self.high - self.low) / abs(self.value) if self.value else math.inf


def bootstrap_constants(
    expr: Expr, x: Columns, y: Array, weights: Array | None, *, rounds: int = 200, seed: int = 0
) -> list[Interval]:
    """Refit on resampled rows. Returns one interval per constant, in pre-order."""
    values = constants(expr)
    if not values:
        return []
    rng = np.random.default_rng(seed)
    program = Program(expr)
    draws = []
    for _ in range(rounds):
        rows = rng.integers(len(y), size=len(y))
        fitted = fit_constants(
            program,
            {n: v[rows] for n, v in x.items()},
            y[rows],
            None if weights is None else weights[rows],
            steps=10,
        )
        if fitted is not None:
            draws.append(fitted[0])
    if len(draws) < rounds // 2:
        return [Interval(v, -math.inf, math.inf) for v in values]
    low, high = np.percentile(np.array(draws), [2.5, 97.5], axis=0)
    return [
        Interval(v, min(float(a), v), max(float(b), v))
        for v, a, b in zip(values, low, high, strict=True)
    ]
