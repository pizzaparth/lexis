"""Search settings. Every limit is explicit."""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

from lexis.expr.nodes import ARITHMETIC, FUNCTIONS

EXPONENTS = tuple(
    Fraction(n, d) for n, d in [(2, 1), (3, 1), (4, 1), (1, 2), (3, 2), (5, 2), (1, 3), (2, 3)]
)
DEFAULT_OPERATORS = ("+", "-", "*", "/", "pow", "sqrt", "exp", "log", "sin", "cos")


@dataclass(frozen=True)
class SearchConfig:
    """Settings for the genetic search.

    A run ends at the first limit it meets: `max_epochs`, `time_limit_s`, or an error below
    `target_error`. In the last case it runs `settle_epochs` more, to look for a shorter form.
    The number of epochs completed is recorded, so a run that ended on the clock can still be
    repeated exactly.
    """

    operators: tuple[str, ...] = DEFAULT_OPERATORS
    max_complexity: int = 24
    islands: int = 8
    population: int = 160
    evaluations_per_epoch: int = 1200
    max_epochs: int = 200
    time_limit_s: float | None = 30.0
    target_error: float = 1e-22
    settle_epochs: int = 2
    fit_probability: float = 0.35
    fit_constants: bool = True
    migrants: int = 6
    max_rows: int = 256
    seed: int = 0
    workers: int | None = None

    def __post_init__(self) -> None:
        unknown = set(self.operators) - {*ARITHMETIC, *FUNCTIONS, "pow", "sqrt"}
        if unknown:
            raise ValueError(f"unknown operators: {', '.join(sorted(unknown))}")
        if not set(self.operators) & set(ARITHMETIC):
            raise ValueError("at least one of + - * / is required")
        for name in ("max_complexity", "islands", "population", "evaluations_per_epoch"):
            if getattr(self, name) < 1:
                raise ValueError(f"{name} must be at least 1")
        if self.max_epochs < 1:
            raise ValueError("max_epochs must be at least 1")

    @property
    def arithmetic(self) -> tuple[str, ...]:
        return tuple(op for op in self.operators if op in ARITHMETIC)

    @property
    def functions(self) -> tuple[str, ...]:
        return tuple(op for op in self.operators if op in FUNCTIONS)

    @property
    def exponents(self) -> tuple[Fraction, ...]:
        if "pow" in self.operators:
            return EXPONENTS
        return (Fraction(1, 2),) if "sqrt" in self.operators else ()
