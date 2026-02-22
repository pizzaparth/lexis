"""Genetic programming over expression trees.

Several populations ("islands") evolve apart and exchange members after each epoch. All shared
state is passed explicitly and every island owns a seeded generator, so results depend on the
seed and the number of epochs, never on timing or the number of worker processes.
"""

from __future__ import annotations

import math
import multiprocessing as mp
import os
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

import numpy as np

from lexis.expr.evaluate import Array, Program
from lexis.expr.nodes import Const, Expr, Pow, skeleton, walk, with_constants
from lexis.expr.simplify import simplify
from lexis.physics.constraints import ConstraintChecker, Constraints
from lexis.physics.dimensions import UnitChecker
from lexis.physics.repair import UnitRepair
from lexis.search.config import SearchConfig
from lexis.search.fitting import fit_constants, mean_square
from lexis.search.variation import Variation

_MAX_POWER = 6
_MAX_CONSTANT = 1e8


@dataclass(frozen=True, slots=True)
class Member:
    """An expression with its error, as a fraction of the target's variance."""

    expr: Expr
    error: float


Archive = dict[int, Member]


@dataclass(slots=True)
class Counts:
    """What happened to the candidates that were created."""

    created: int = 0
    evaluated: int = 0
    invalid: int = 0
    wrong_units: int = 0
    repaired: int = 0
    too_complex: int = 0
    duplicate: int = 0

    def add(self, other: Counts) -> None:
        for name in self.__slots__:
            setattr(self, name, getattr(self, name) + getattr(other, name))


@dataclass
class Problem:
    """Everything an island needs. Sent once to each worker."""

    x: dict[str, Array]
    y: Array
    weights: Array | None
    config: SearchConfig
    units: UnitChecker | None = None
    constraints: Constraints = field(default_factory=Constraints)

    def __post_init__(self) -> None:
        self.names = tuple(self.x)
        mean = self.y.mean() if self.weights is None else np.average(self.y, weights=self.weights)
        self.variance = mean_square(self.y - mean, self.weights) or 1.0
        self.checker = ConstraintChecker(self.constraints, self.x)
        self.repair = UnitRepair(self.units, self.names) if self.units is not None else None


@dataclass
class IslandState:
    rng: np.random.Generator
    members: list[Member]


@dataclass(frozen=True)
class Progress:
    """Sent to the caller after every epoch."""

    epoch: int
    elapsed_s: float
    evaluated: int
    archive: Archive


@dataclass(frozen=True)
class SearchResult:
    archive: Archive
    counts: Counts
    epochs: int
    elapsed_s: float
    stopped_by: str


class Island:
    """One population, advanced by one epoch at a time."""

    def __init__(self, problem: Problem, state: IslandState, archive: Archive) -> None:
        self.p = problem
        self.config = problem.config
        self.rng = state.rng
        self.members = state.members
        self.archive: Archive = dict(archive)
        self.counts = Counts()
        self.seen: dict[str, float] = {}
        self.vary = Variation(self.config, problem.names, self.rng, problem.repair)

    def run(self) -> tuple[IslandState, Archive, Counts]:
        budget = self.config.evaluations_per_epoch
        attempts = 0
        while len(self.members) < self.config.population and attempts < 50 * budget:
            attempts += 1
            member = self.score(self.vary.random_tree(int(self.rng.integers(1, 6))))
            if member is not None:
                self.members.append(member)
        if not self.members:
            return IslandState(self.rng, []), self.archive, self.counts
        while self.counts.evaluated < budget and self.counts.created < 20 * budget:
            self.step()
        return IslandState(self.rng, self.members), self.archive, self.counts

    def step(self) -> None:
        parent = self.select()
        if self.rng.random() < 0.25:
            child = self.vary.crossover(parent.expr, self.select().expr)
        else:
            child = self.vary.mutate(parent.expr)
            if self.rng.random() < 0.25:
                child = self.vary.mutate(child)
        member = self.score(child)
        if member is None:
            return
        # Replace the oldest member, so that no single good early candidate takes over.
        if len(self.members) >= self.config.population:
            self.members.pop(0)
        self.members.append(member)

    def select(self) -> Member:
        """Tournament with a random price on complexity.

        Varying the price keeps both rough short equations and accurate long ones alive.
        """
        price = 10 ** self.rng.uniform(-3, -0.7)
        picks = self.rng.integers(len(self.members), size=5)
        contenders = [self.members[int(i)] for i in picks]
        return min(
            contenders,
            key=lambda m: math.log10(m.error + 1e-24) + price * m.expr.complexity,
        )

    def score(self, raw: Expr) -> Member | None:
        """Simplify, screen, fit, and measure a candidate. None means it was rejected."""
        c = self.counts
        c.created += 1
        if raw.complexity > 2 * self.config.max_complexity:
            c.too_complex += 1
            return None
        expr = simplify(raw)
        if expr.complexity > self.config.max_complexity or not _reasonable(expr):
            c.too_complex += 1
            return None
        if self.p.units is not None and not self.p.units.ok(expr):
            c.wrong_units += 1
            assert self.p.repair is not None
            fixed = self.p.repair.repair(expr, self.rng)
            if fixed is None:
                return None
            expr = simplify(fixed)
            if expr.complexity > self.config.max_complexity or not _reasonable(expr):
                return None
            if not self.p.units.ok(expr):  # simplifying can cancel the repaired part
                return None
            c.repaired += 1

        key = skeleton(expr)
        known = self.seen.get(key)
        has_constants = "#" in key
        if known is not None and (not has_constants or self.rng.random() < 0.7):
            c.duplicate += 1
            return None

        c.evaluated += 1
        program = Program(expr)
        values = program.values(self.p.x)
        if values is None:
            c.invalid += 1
            self.seen[key] = math.inf
            return None
        error = mean_square(self.p.y - values, self.p.weights) / self.p.variance
        if (
            has_constants
            and self.config.fit_constants
            and (known is None or self.rng.random() < self.config.fit_probability)
        ):
            fitted = fit_constants(program, self.p.x, self.p.y, self.p.weights, steps=8)
            if fitted is not None and np.abs(fitted[0]).max() < _MAX_CONSTANT:
                expr = with_constants(expr, [float(v) for v in fitted[0]])
                error = fitted[1] / self.p.variance
        if not math.isfinite(error):
            c.invalid += 1
            return None
        self.seen[key] = min(error, self.seen.get(key, math.inf))
        member = Member(expr, error)
        self.record(member)
        return member

    def record(self, member: Member) -> None:
        if improves(self.archive, member) and self.p.checker.ok(member.expr):
            self.archive[member.expr.complexity] = member


def _reasonable(expr: Expr) -> bool:
    depth_of_functions = 0
    for node in walk(expr):
        if isinstance(node, Pow) and (
            abs(node.exponent) > _MAX_POWER or node.exponent.denominator > 4
        ):
            return False
        if isinstance(node, Const) and not math.isfinite(node.value):
            return False
        depth_of_functions += node.complexity - node.size - sum(
            c.complexity - c.size for c in node.children
        )  # fmt: skip
    return depth_of_functions <= 6 and not _nested(expr)


def _nested(expr: Expr, inside: bool = False) -> bool:
    """True if a function is applied to an expression that contains another function."""
    from lexis.expr.nodes import Unary

    if isinstance(expr, Unary):
        if inside:
            return True
        inside = True
    return any(_nested(c, inside) for c in expr.children)


def improves(archive: Archive, member: Member) -> bool:
    """True if nothing at the same or lower complexity is as accurate."""
    limit = member.expr.complexity
    return all(member.error < m.error for c, m in archive.items() if c <= limit)


def merge(archives: list[Archive]) -> Archive:
    """Best candidate at each complexity, keeping only those that improve on shorter ones."""
    pool = sorted(
        (m for a in archives for m in a.values()),
        key=lambda m: (m.expr.complexity, m.error, skeleton(m.expr)),
    )
    out: Archive = {}
    best = math.inf
    for member in pool:
        if member.error < best * (1 - 1e-9):
            out[member.expr.complexity] = member
            best = member.error
    return out


_problem: Problem | None = None


def _install(problem: Problem) -> None:
    global _problem
    _problem = problem


def _advance(args: tuple[IslandState, Archive]) -> tuple[IslandState, Archive, Counts]:
    assert _problem is not None
    return Island(_problem, *args).run()


def search(
    x: Mapping[str, Array],
    y: Array,
    config: SearchConfig,
    *,
    weights: Array | None = None,
    units: UnitChecker | None = None,
    constraints: Constraints | None = None,
    on_epoch: Callable[[Progress], None] | None = None,
) -> SearchResult:
    """Search for expressions of `x` that predict `y`."""
    seeds = np.random.SeedSequence(config.seed).spawn(config.islands + 1)
    rng = np.random.default_rng(seeds[-1])
    if len(y) > config.max_rows:
        rows = np.sort(rng.choice(len(y), config.max_rows, replace=False))
        x = {k: v[rows] for k, v in x.items()}
        y = y[rows]
        weights = None if weights is None else weights[rows]
    active = units if units is not None and units.mode != "off" else None
    problem = Problem(dict(x), y, weights, config, active, constraints or Constraints())
    states = [IslandState(np.random.default_rng(s), []) for s in seeds[:-1]]
    archive: Archive = {}
    counts = Counts()
    started = time.perf_counter()
    stopped_by = "epochs"
    epoch = settled = 0
    workers = min(config.workers or os.cpu_count() or 1, config.islands)
    pool = None
    if workers > 1:
        pool = mp.get_context("spawn").Pool(workers, _install, (problem,))
    else:
        _install(problem)
    try:
        for epoch in range(1, config.max_epochs + 1):
            jobs = [(s, archive) for s in states]
            results = pool.map(_advance, jobs, 1) if pool else [_advance(j) for j in jobs]
            states = [r[0] for r in results]
            archive = merge([r[1] for r in results])
            for r in results:
                counts.add(r[2])
            elapsed = time.perf_counter() - started
            if on_epoch is not None:
                on_epoch(Progress(epoch, elapsed, counts.evaluated, archive))
            if not archive:
                stopped_by = "no valid candidates"
                break
            if min(m.error for m in archive.values()) <= config.target_error:
                settled += 1
                if settled > config.settle_epochs:
                    stopped_by = "target error"
                    break
            if config.time_limit_s is not None and elapsed >= config.time_limit_s:
                stopped_by = "time limit"
                break
            _migrate(states, archive, config, rng)
    finally:
        if pool:
            pool.terminate()
            pool.join()
    return SearchResult(archive, counts, epoch, time.perf_counter() - started, stopped_by)


def _migrate(
    states: list[IslandState], archive: Archive, config: SearchConfig, rng: np.random.Generator
) -> None:
    """Seed each island with a few archive members and a few neighbours."""
    front = list(archive.values())
    n = len(states)
    outgoing = [
        [s.members[int(i)] for i in rng.integers(len(s.members), size=config.migrants)]
        if s.members
        else []
        for s in states
    ]
    for i, state in enumerate(states):
        incoming = [front[int(j)] for j in rng.integers(len(front), size=config.migrants)]
        incoming += outgoing[(i - 1) % n]
        for member in incoming:
            if state.members:
                state.members[int(rng.integers(len(state.members)))] = member
