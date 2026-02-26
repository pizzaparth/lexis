"""Clean up the constants of finished candidates."""

from __future__ import annotations

from lexis.expr.evaluate import Array, Columns, Program
from lexis.expr.nodes import Expr, constants, with_constants
from lexis.expr.simplify import simplify
from lexis.search.engine import Archive, Member, merge
from lexis.search.fitting import mean_square, refit

# Relative errors below this are rounding noise and count as equal.
ROUNDING = 1e-24


def relative_error(
    expr: Expr, x: Columns, y: Array, weights: Array | None, variance: float
) -> float | None:
    values = Program(expr).values(x)
    return None if values is None else mean_square(y - values, weights) / variance


def polish(
    archive: Archive, x: Columns, y: Array, weights: Array | None, variance: float
) -> list[Member]:
    """Refit every candidate on all rows, then drop constants that do no work.

    The fitter leaves behind terms such as `+ 3e-17`, and values such as `0.4999999999999`. Each
    constant is tried at zero and at the nearest short number, and the change is kept only if the
    error stays the same to within 0.01%, or stays at rounding level.
    """
    out: Archive = {}
    for member in archive.values():
        expr = simplify(refit(member.expr, x, y, weights) or member.expr)
        error = relative_error(expr, x, y, weights, variance)
        if error is None:
            continue
        expr, error = _tidy(expr, error, x, y, weights, variance)
        cleaned = Member(expr, error)
        rival = out.get(expr.complexity)
        if rival is None or error < rival.error:
            out[expr.complexity] = cleaned
    if out and min(m.error for m in out.values()) < ROUNDING:
        # Several forms are exact. Longer ones only differ by rounding, so keep the shortest.
        limit = min(c for c, m in out.items() if m.error < ROUNDING)
        out = {c: m for c, m in out.items() if c <= limit}
    return list(merge([out]).values())


def _tidy(
    expr: Expr, error: float, x: Columns, y: Array, weights: Array | None, variance: float
) -> tuple[Expr, float]:
    for _ in range(4 * expr.size):
        improved = False
        values = constants(expr)
        for i, value in enumerate(values):
            for target in dict.fromkeys((0.0, float(f"{value:.6g}"))):
                if target == value or (target != 0 and abs(target - value) > 1e-9 * abs(value)):
                    continue
                trial = simplify(with_constants(expr, [*values[:i], target, *values[i + 1 :]]))
                if target == 0.0:
                    trial = refit(trial, x, y, weights) or trial
                trial_error = relative_error(trial, x, y, weights, variance)
                # Dropping a constant must shorten the equation, or the loop could go in circles.
                allowed = expr.complexity - (target == 0.0)
                if trial_error is None or trial.complexity > allowed:
                    continue
                if trial_error <= max(error * 1.0001, ROUNDING):
                    expr, error, improved = trial, trial_error, True
                    break
            if improved:
                break
        if not improved:
            break
    return expr, error
