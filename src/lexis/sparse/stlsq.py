"""Sequential thresholded least squares, the core of SINDy.

Fit all terms, remove those that contribute little, and repeat until the set stops changing.
Columns are scaled to unit size first, so the threshold compares contributions to the target and
not raw coefficients, whose size depends on the units.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace

import numpy as np

from lexis.expr import Const, Expr, simplify
from lexis.expr.evaluate import Array


@dataclass(frozen=True)
class SparseModel:
    """Coefficients for each library term. Most are zero."""

    terms: tuple[Expr, ...]
    coefficients: Array
    threshold: float = 0.0

    @property
    def support(self) -> tuple[int, ...]:
        return tuple(int(i) for i in np.flatnonzero(self.coefficients))

    @property
    def expr(self) -> Expr:
        out: Expr = Const(0.0)
        for i in self.support:
            out = out + Const(float(self.coefficients[i])) * self.terms[i]
        return simplify(out)


def least_squares(matrix: Array, y: Array, ridge: float = 0.0) -> Array:
    if ridge > 0:
        k = matrix.shape[1]
        matrix = np.vstack([matrix, np.sqrt(ridge * len(y)) * np.eye(k)])
        y = np.concatenate([y, np.zeros(k)])
    return np.asarray(np.linalg.lstsq(matrix, y, rcond=None)[0])


def stlsq(
    matrix: Array, y: Array, threshold: float, *, ridge: float = 0.0, max_iterations: int = 25
) -> Array:
    """Coefficients after thresholding. `threshold` is relative to the size of the target."""
    scale = np.sqrt(np.mean(matrix**2, axis=0))
    scale[scale == 0] = 1.0
    size = float(np.sqrt(np.mean(y**2))) or 1.0
    scaled = matrix / scale
    active = np.ones(matrix.shape[1], dtype=bool)
    coef = np.zeros(matrix.shape[1])
    for _ in range(max_iterations):
        coef[:] = 0.0
        if not active.any():
            break
        coef[active] = least_squares(scaled[:, active], y, ridge)
        keep = np.abs(coef) >= threshold * size
        if (keep == active).all():
            break
        active = keep
    coef[:] = 0.0
    if active.any():
        # The final fit has no ridge penalty, so the surviving coefficients are unbiased.
        coef[active] = least_squares(scaled[:, active], y)
    return coef / scale


def sparse_path(
    terms: Sequence[Expr],
    matrix: Array,
    y: Array,
    *,
    ridge: float = 1e-8,
    thresholds: Array | None = None,
) -> list[SparseModel]:
    """Distinct models over a range of thresholds, from sparse to dense."""
    grid = np.geomspace(1e-3, 1.0, 40) if thresholds is None else thresholds
    models: dict[tuple[int, ...], SparseModel] = {}
    ranges: dict[tuple[int, ...], list[float]] = {}
    for threshold in grid[::-1]:
        coefficients = stlsq(matrix, y, float(threshold), ridge=ridge)
        model = SparseModel(tuple(terms), coefficients)
        if model.support:
            models.setdefault(model.support, model)
            ranges.setdefault(model.support, []).append(float(threshold))
    # Report the middle of the range of thresholds that gives each model. At the edge of the
    # range, a small change in the data would already change the terms.
    middle = {s: float(np.exp(np.mean(np.log(r)))) for s, r in ranges.items()}
    return sorted(
        (replace(m, threshold=middle[s]) for s, m in models.items()),
        key=lambda m: len(m.support),
    )
