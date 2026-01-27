"""Integrate a discovered system and notice when it blows up."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

import numpy as np
from scipy.integrate import solve_ivp

from lexis.expr import Expr, Program
from lexis.expr.evaluate import Array

_ESCAPE = 1e3
_MAX_CALLS = 200_000


@dataclass(frozen=True)
class Trajectory:
    """States at the requested times. If integration failed, `states` ends early or is None."""

    t: Array
    states: dict[str, Array] | None
    reason: str | None = None

    @property
    def completed(self) -> bool:
        return self.reason is None


class _Stop(Exception):
    pass


def simulate(
    equations: Mapping[str, Expr],
    initial: Mapping[str, float],
    t: Array,
    *,
    bound: Mapping[str, float] | None = None,
) -> Trajectory:
    """Integrate `d(name)/dt = expr` for each equation.

    Integration stops when a state exceeds 1000 times its `bound` (default: its own starting
    size), since a diverged model says nothing further.
    """
    names = list(equations)
    programs = [Program(equations[n]) for n in names]
    sizes = np.array([abs((bound or initial).get(n, 1.0)) or 1.0 for n in names])
    calls = 0

    def slope(time: float, state: Array) -> Array:
        nonlocal calls
        calls += 1
        if calls > _MAX_CALLS:
            raise _Stop("integration needed too many steps")
        x = {n: state[i : i + 1] for i, n in enumerate(names)}
        x["t"] = np.array([time])
        out = np.empty(len(names))
        for i, program in enumerate(programs):
            value = program.values(x)
            if value is None:
                raise _Stop(program.reason or "invalid value")
            out[i] = value[0]
        return out

    def escaped(time: float, state: Array) -> float:
        return float(_ESCAPE - np.max(np.abs(state) / sizes))

    escaped.terminal = True  # type: ignore[attr-defined]
    start = np.array([float(initial[n]) for n in names])
    try:
        result = solve_ivp(
            slope, (t[0], t[-1]), start, t_eval=t, method="LSODA", rtol=1e-8, atol=1e-10,
            events=escaped,
        )  # fmt: skip
    except _Stop as stop:
        return Trajectory(t, None, str(stop))
    states = {n: result.y[i] for i, n in enumerate(names)}
    if result.status == 1:
        return Trajectory(result.t, states, f"diverged at t = {result.t_events[0][0]:.3g}")
    if not result.success:
        return Trajectory(result.t, states, "the solver failed")
    return Trajectory(result.t, states)
