"""Look for structure left in the residuals. Structure means the equation is missing something."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import stats

from lexis.expr.evaluate import Array, Columns

_LEVEL = 0.01
MIN_ROWS = 12


@dataclass(frozen=True)
class ResidualFinding:
    kind: str
    detail: str


def inspect_residuals(residual: Array, predicted: Array, x: Columns) -> list[ResidualFinding]:
    """Findings that would be surprising if the residuals were independent noise.

    Three patterns are tested: a bend or slope against any column, neighbouring residuals that
    resemble each other, and a spread that changes with the prediction. The significance level is
    1% divided by the number of tests.
    """
    n = len(residual)
    if n < MIN_ROWS or np.ptp(residual) == 0:
        return []
    against = {"the prediction": predicted, **x}
    level = _LEVEL / (2 * len(against) + 1)
    out = []
    for name, values in against.items():
        if np.ptp(values) == 0:
            continue
        rank = stats.rankdata(values) / n - 0.5
        design = np.column_stack([np.ones(n), rank, rank**2])
        coef = np.linalg.lstsq(design, residual, rcond=None)[0]
        rss = float(np.sum((residual - design @ coef) ** 2))
        tss = float(np.sum((residual - residual.mean()) ** 2))
        f = ((tss - rss) / 2) / (rss / (n - 3)) if rss > 0 else np.inf
        if stats.f.sf(f, 2, n - 3) < level:
            out.append(ResidualFinding("trend", f"residuals change with {name}"))
        ordered = residual[np.argsort(values, kind="stable")] - residual.mean()
        correlation = float(ordered[1:] @ ordered[:-1] / (ordered @ ordered))
        if stats.norm.sf(correlation * n**0.5) < level:
            out.append(
                ResidualFinding(
                    "autocorrelation",
                    f"neighbouring residuals along {name} are alike (r = {correlation:.2f})",
                )
            )
    if np.ptp(predicted) > 0:
        rho, p = stats.spearmanr(np.abs(residual), predicted)
        if p < level:
            way = "grows" if rho > 0 else "shrinks"
            out.append(ResidualFinding("changing spread", f"the error {way} with the prediction"))
    return out
