"""User-declared constraints on the shape of an equation.

Nothing is assumed. A constraint applies only if the user wrote it down, and every active
constraint is listed with its result in the report. Shape constraints are tested numerically at
sampled points inside the range of the data, so a pass is evidence and not a proof.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Literal

import numpy as np

from lexis.expr import Expr, Program, constants
from lexis.expr.evaluate import Array

Direction = Literal["increasing", "decreasing"]
Parity = Literal["even", "odd"]

_POINTS = 256
_SLACK = 1e-9


@dataclass(frozen=True)
class Constraints:
    """All supported constraints. Everything is off by default."""

    positive: bool = False
    lower: float | None = None
    upper: float | None = None
    monotonic: dict[str, Direction] = field(default_factory=dict)
    parity: dict[str, Parity] = field(default_factory=dict)
    exchange: list[tuple[str, str]] = field(default_factory=list)
    constant_range: tuple[float, float] | None = None

    def describe(self) -> list[str]:
        """One line per active constraint."""
        out = []
        if self.positive:
            out.append("the target is always positive")
        if self.lower is not None:
            out.append(f"the target is at least {self.lower:g}")
        if self.upper is not None:
            out.append(f"the target is at most {self.upper:g}")
        out += [f"the target is {way} in {name}" for name, way in self.monotonic.items()]
        out += [f"the target is {kind} in {name}" for name, kind in self.parity.items()]
        out += [f"swapping {a} and {b} changes nothing" for a, b in self.exchange]
        if self.constant_range is not None:
            lo, hi = self.constant_range
            out.append(f"every fitted constant lies between {lo:g} and {hi:g}")
        return out

    def names(self) -> set[str]:
        return {*self.monotonic, *self.parity, *(n for pair in self.exchange for n in pair)}


class ConstraintChecker:
    """Tests expressions at points drawn from the bounding box of the data."""

    def __init__(self, constraints: Constraints, x: Mapping[str, Array], seed: int = 0) -> None:
        self.constraints = constraints
        rng = np.random.default_rng(seed)
        self.box = {k: (float(v.min()), float(v.max())) for k, v in x.items()}
        self.points = {k: rng.uniform(lo, hi, _POINTS) for k, (lo, hi) in self.box.items()}
        self.active = bool(constraints.describe())
        unknown = constraints.names() - set(x)
        if unknown:
            raise ValueError(f"constraints mention unknown columns: {', '.join(sorted(unknown))}")

    def ok(self, expr: Expr) -> bool:
        return not self.active or not self.violations(expr)

    def violations(self, expr: Expr) -> list[str]:
        """Descriptions of the constraints that `expr` breaks."""
        c = self.constraints
        program = Program(expr)
        base = program.values(self.points)
        if base is None:
            return [f"undefined inside the data range: {program.reason}"]
        slack = _SLACK * (1.0 + float(np.abs(base).max()))
        out = []
        if c.positive and base.min() <= 0:
            out.append("the target is always positive")
        if c.lower is not None and base.min() < c.lower - slack:
            out.append(f"the target is at least {c.lower:g}")
        if c.upper is not None and base.max() > c.upper + slack:
            out.append(f"the target is at most {c.upper:g}")
        for name, way in c.monotonic.items():
            lo, hi = self.box[name]
            step = (hi - lo) * 1e-3
            moved = program.values({**self.points, name: self.points[name] + step})
            sign = 1.0 if way == "increasing" else -1.0
            if moved is None or (sign * (moved - base)).min() < -slack:
                out.append(f"the target is {way} in {name}")
        for name, kind in c.parity.items():
            flipped = program.values({**self.points, name: -self.points[name]})
            sign = 1.0 if kind == "even" else -1.0
            if flipped is None or np.abs(flipped - sign * base).max() > 1e-6 * (1 + slack / _SLACK):
                out.append(f"the target is {kind} in {name}")
        for a, b in c.exchange:
            swapped = program.values({**self.points, a: self.points[b], b: self.points[a]})
            if swapped is None or np.abs(swapped - base).max() > 1e-6 * (1 + slack / _SLACK):
                out.append(f"swapping {a} and {b} changes nothing")
        if c.constant_range is not None:
            lo, hi = c.constant_range
            if any(not lo <= v <= hi for v in constants(expr)):
                out.append(f"every fitted constant lies between {lo:g} and {hi:g}")
        return out
