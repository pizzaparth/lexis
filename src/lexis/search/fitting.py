"""Fit the constants of a fixed structure with Levenberg-Marquardt."""

from __future__ import annotations

import numpy as np

from lexis.expr.evaluate import Array, Columns, Program
from lexis.expr.nodes import Expr, with_constants


def mean_square(residual: Array, weights: Array | None) -> float:
    if weights is None:
        return float(residual @ residual) / len(residual)
    return float((weights * residual) @ residual) / len(residual)


def fit_constants(
    program: Program,
    x: Columns,
    y: Array,
    weights: Array | None = None,
    *,
    steps: int = 12,
    tolerance: float = 1e-10,
) -> tuple[Array, float] | None:
    """Improve `program.theta`. Returns the fitted constants and their mean squared error.

    Returns None if the starting point is invalid. The damping is scaled by the diagonal of the
    normal matrix, so constants of very different sizes are treated alike.
    """
    theta = program.theta.copy()
    state = program.jacobian(x, theta)
    if state is None:
        return None
    values, jac = state
    residual = y - values
    loss = mean_square(residual, weights)
    damping = 1e-3
    eye = np.arange(len(theta))
    for _ in range(steps):
        if np.abs(jac).max() > 1e100:  # squaring this would overflow
            break
        weighted = jac if weights is None else jac * weights[:, None]
        gradient = weighted.T @ residual
        normal = weighted.T @ jac
        diagonal = normal[eye, eye].copy()
        diagonal[diagonal <= 0] = 1e-12
        improved = False
        for _ in range(8):
            damped = normal.copy()
            damped[eye, eye] += damping * diagonal
            try:
                step = np.linalg.solve(damped, gradient)
            except np.linalg.LinAlgError:
                damping *= 10
                continue
            trial = theta + step
            guess = program.values(x, trial)
            if guess is not None:
                trial_residual = y - guess
                trial_loss = mean_square(trial_residual, weights)
                if trial_loss < loss:
                    improved = True
                    break
            damping *= 10
        if not improved:
            break
        gain = (loss - trial_loss) / loss if loss > 0 else 0.0
        theta, residual, loss = trial, trial_residual, trial_loss
        damping = max(damping * 0.15, 1e-12)
        if gain < tolerance or loss < 1e-300:
            break
        state = program.jacobian(x, theta)
        if state is None:
            break
        jac = state[1]
    return theta, loss


def refit(
    expr: Expr, x: Columns, y: Array, weights: Array | None = None, *, steps: int = 60
) -> Expr | None:
    """Copy of `expr` with constants fitted to the data, or None if it is invalid there."""
    program = Program(expr)
    if len(program.theta) == 0:
        return expr if program.values(x) is not None else None
    fitted = fit_constants(program, x, y, weights, steps=steps, tolerance=1e-14)
    if fitted is None:
        return None
    return with_constants(expr, [float(v) for v in fitted[0]])
