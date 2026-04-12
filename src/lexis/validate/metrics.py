"""Errors on held-out data, and the rule that picks one candidate."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from lexis.data.splits import folds
from lexis.expr import Expr, Program
from lexis.expr.evaluate import Array, Columns
from lexis.search.fitting import refit

# Errors this small, relative to the target's variance, are treated as exact.
EXACT = 1e-14
# One standard error is common, but it let spurious terms through on noisy data: many candidates
# compete to be the best, so the best one is partly lucky.
_STANDARD_ERRORS = 2.0
# With few rows the standard error is itself unreliable, so a large loss is never accepted.
_MAX_RATIO = 2.0


@dataclass(frozen=True)
class Metrics:
    rmse: float
    mae: float
    r2: float
    nrmse: float

    @classmethod
    def of(cls, y: Array, predicted: Array, spread: float) -> Metrics:
        """`spread` is the standard deviation of the target over the whole dataset."""
        residual = y - predicted
        mse = float(np.mean(residual**2))
        variance = float(np.var(y))
        r2 = 1.0 - mse / variance if variance > 0 else float("nan")
        return cls(mse**0.5, float(np.abs(residual).mean()), r2, mse**0.5 / (spread or 1.0))


def squared_errors(expr: Expr, x: Columns, y: Array, weights: Array | None = None) -> Array:
    """Per-row weighted squared error. Rows are infinite if the expression is invalid."""
    values = Program(expr).values(x)
    if values is None:
        return np.full(len(y), np.inf)
    errors = np.square(y - values)
    return errors if weights is None else errors * weights


def cross_validated_errors(
    expr: Expr, x: Columns, y: Array, weights: Array | None, k: int, seed: int
) -> Array:
    """Per-row squared error when each fold is predicted by constants fitted without it."""
    out = np.full(len(y), np.inf)
    for train, held in folds(len(y), k, seed):
        fitted = refit(
            expr, {n: v[train] for n, v in x.items()}, y[train],
            None if weights is None else weights[train], steps=20,
        )  # fmt: skip
        if fitted is not None:
            out[held] = squared_errors(
                fitted, {n: v[held] for n, v in x.items()}, y[held],
                None if weights is None else weights[held],
            )  # fmt: skip
    return out


def choose(
    errors: Sequence[Array],
    complexities: Sequence[int],
    variance: float,
    exact: float = EXACT,
    tolerance: float = 0.0,
) -> int:
    """Two-standard-error rule: the simplest candidate that is not clearly worse than the best.

    Two candidates are compared row by row, so shared noise cancels out.
    Relative errors below `exact` count as zero. `tolerance` allows a further relative loss.
    """
    means = [float(np.mean(e)) for e in errors]
    best = int(np.argmin(means))
    for i in sorted(range(len(errors)), key=lambda i: (complexities[i], means[i])):
        if not np.isfinite(means[i]):
            continue
        gap = errors[i] - errors[best]
        slack = (
            _STANDARD_ERRORS * float(np.std(gap, ddof=1)) / len(gap) ** 0.5 if len(gap) > 1 else 0.0
        )
        slack = max(slack, tolerance * means[best])
        if means[i] <= exact * variance or float(np.mean(gap)) <= min(
            slack, (_MAX_RATIO - 1) * means[best]
        ):
            return i
    return best


def baselines(
    x: Columns, y: Array, x_test: Columns, y_test: Array, spread: float
) -> dict[str, Metrics]:
    """Mean, linear, and quadratic fits, for comparison."""
    out = {"mean": Metrics.of(y_test, np.full(len(y_test), y.mean()), spread)}
    names = list(x)

    def features(cols: Columns, degree: int) -> Array:
        parts = [np.ones(len(cols[names[0]]))] + [cols[n] for n in names]
        if degree == 2:
            parts += [cols[a] * cols[b] for i, a in enumerate(names) for b in names[i:]]
        return np.column_stack(parts)

    for label, degree in (("linear", 1), ("quadratic", 2)):
        a = features(x, degree)
        if a.shape[1] < len(y):
            coef = np.linalg.lstsq(a, y, rcond=None)[0]
            out[label] = Metrics.of(y_test, features(x_test, degree) @ coef, spread)
    return out
