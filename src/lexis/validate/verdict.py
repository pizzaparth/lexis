"""Turn checks into a verdict.

A candidate is *unsupported* if any critical check fails, *tentative* if only a non-critical one
fails, and *supported* otherwise. A verdict never says that an equation is a law.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

import numpy as np

from lexis.expr.evaluate import Array
from lexis.validate.metrics import EXACT, Metrics
from lexis.validate.residuals import MIN_ROWS, ResidualFinding
from lexis.validate.uncertainty import Interval

Verdict = Literal["supported", "tentative", "unsupported"]

MIN_R2 = 0.5
MAX_P = 0.01


@dataclass(frozen=True)
class Check:
    """One test of a candidate. `passed` is None if the test could not be run."""

    name: str
    passed: bool | None
    critical: bool
    detail: str


def decide(checks: Sequence[Check]) -> Verdict:
    failed = [c for c in checks if c.passed is False]
    if any(c.critical for c in failed):
        return "unsupported"
    return "tentative" if failed else "supported"


def permutation_p(y: Array, predicted: Array, *, rounds: int = 2000, seed: int = 0) -> float:
    """Chance that shuffled test values are predicted as well as the real ones."""
    rng = np.random.default_rng(seed)
    observed = float(np.mean((y - predicted) ** 2))
    hits = sum(
        float(np.mean((rng.permutation(y) - predicted) ** 2)) <= observed for _ in range(rounds)
    )
    return (hits + 1) / (rounds + 1)


def check_static(
    *,
    y_test: Array,
    predicted_test: Array | None,
    test: Metrics | None,
    baseline: dict[str, Metrics],
    intervals: Sequence[Interval],
    findings: Sequence[ResidualFinding],
    residual_rows: int,
    unit_problem: str | None,
    units_used: bool,
    violations: Sequence[str],
    constraints_used: bool,
    null: tuple[int, int] | None,
    trade_off: str | None,
) -> list[Check]:
    """All checks for a static equation."""
    checks = []
    if predicted_test is None or test is None:
        return [Check("Held-out data", False, True, "undefined on some held-out rows")]
    checks.append(
        Check(
            "Held-out data",
            bool(test.r2 >= MIN_R2) if len(y_test) > 1 else None,
            True,
            f"R² = {test.r2:.4g} on {len(y_test)} rows the search never saw"
            if len(y_test) > 1
            else "only one held-out row",
        )
    )
    if len(y_test) >= 5:
        p = permutation_p(y_test, predicted_test)
        checks.append(
            Check("Better than chance", p <= MAX_P, True, f"permutation test, p = {p:.2g}")
        )
    else:
        checks.append(
            Check("Better than chance", None, True, "too few held-out rows for a permutation test")
        )
    name, rival = min(baseline.items(), key=lambda kv: kv[1].rmse)
    # A simple law may itself be linear or quadratic, so matching the baseline is enough.
    beaten = test.rmse <= rival.rmse * 1.05 or test.nrmse**2 <= EXACT
    checks.append(
        Check(
            "Matches or beats simple fits",
            beaten,
            False,
            f"error {test.rmse:.3g}, against {rival.rmse:.3g} for the best baseline ({name})",
        )
    )
    checks.append(
        Check("Units", None if not units_used else unit_problem is None, True,
              unit_problem or ("consistent" if units_used else "no units were given"))
    )  # fmt: skip
    checks.append(
        Check("Constraints", None if not constraints_used else not violations, True,
              f"broken: {'; '.join(violations)}" if violations
              else ("all satisfied" if constraints_used else "none were declared"))
    )  # fmt: skip
    if intervals:
        loose = sum(not i.excludes_zero for i in intervals)
        checks.append(
            Check(
                "Stable constants",
                loose == 0,
                False,
                "all 95% intervals exclude zero"
                if loose == 0
                else f"{loose} of {len(intervals)} constants could be zero",
            )
        )
    if test.nrmse**2 <= EXACT:
        checks.append(Check("Clean residuals", True, False, "residuals are at rounding level"))
    elif residual_rows < MIN_ROWS:
        checks.append(
            Check("Clean residuals", None, False, f"needs at least {MIN_ROWS} rows")
        )  # fmt: skip
    else:
        checks.append(
            Check("Clean residuals", not findings, False,
                  "; ".join(f.detail for f in findings) or "no pattern found")
        )  # fmt: skip
    checks.append(
        Check("Best trade-off", trade_off is None, False,
              trade_off or "the simplest candidate within two standard errors of the best")
    )  # fmt: skip
    if null is not None:
        hits, runs = null
        checks.append(
            Check(
                "Shuffled-target search",
                hits == 0,
                True,
                f"{hits} of {runs} searches on shuffled data did as well",
            )
        )
    return checks
