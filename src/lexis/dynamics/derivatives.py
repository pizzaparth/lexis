"""Estimate time derivatives from sampled data.

Differentiation amplifies noise, so the choice of method matters. All three methods are run and
compared in every ODE report.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from scipy.interpolate import make_smoothing_spline
from scipy.signal import savgol_filter

from lexis.expr.evaluate import Array


@dataclass(frozen=True)
class Smoothed:
    """Cleaned values and their slopes at the sample times."""

    values: Array
    slopes: Array


def finite_difference(t: Array, y: Array) -> Smoothed:
    """Second-order central differences. No smoothing."""
    return Smoothed(y, np.gradient(y, t, edge_order=2))


def savgol(t: Array, y: Array) -> Smoothed:
    """Local cubic fits in a sliding window. Uneven samples are interpolated first."""
    n = len(t)
    window = max(7, min(n // 12, 31) | 1)
    even = np.linspace(t[0], t[-1], n)
    step = float(even[1] - even[0])
    uniform = np.allclose(even, t, atol=1e-6 * step)
    source = y if uniform else np.interp(even, t, y)
    values = savgol_filter(source, window, 3)
    slopes = savgol_filter(source, window, 3, deriv=1, delta=step)
    if uniform:
        return Smoothed(values, slopes)
    return Smoothed(np.interp(t, even, values), np.interp(t, even, slopes))


def spline(t: Array, y: Array) -> Smoothed:
    """Cubic smoothing spline. Cross-validation sets the amount of smoothing."""
    scale = float(np.std(y)) or 1.0
    span = float(t[-1] - t[0]) / len(t)
    fitted = make_smoothing_spline(t / span, y / scale)
    values = np.asarray(fitted(t / span)) * scale
    slopes = np.asarray(fitted.derivative()(t / span)) * scale / span
    return Smoothed(values, slopes)


ESTIMATORS: dict[str, Callable[[Array, Array], Smoothed]] = {
    "spline": spline,
    "savgol": savgol,
    "finite": finite_difference,
}
