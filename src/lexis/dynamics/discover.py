"""Discover coupled ODEs from one time series, following the SINDy workflow.

1. Estimate smooth states and derivatives on the first part of the series.
2. For each state, fit sparse models over a range of thresholds (and, on request, run the
   symbolic search on the derivative).
3. Pick one model per state by cross-validation over contiguous blocks of time.
4. Integrate the full system and compare it with the last part of the series, which no earlier
   step has used.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Any

import numpy as np

from lexis.data.table import DataError, load_table
from lexis.dynamics.derivatives import ESTIMATORS, Smoothed
from lexis.dynamics.simulate import Trajectory, simulate
from lexis.expr import Expr, Program, parse, to_latex, to_mathml, to_text, variables
from lexis.expr.evaluate import Array
from lexis.physics.dimensions import UnitChecker, parse_unit
from lexis.runs.config import Experiment
from lexis.search.engine import Progress, search
from lexis.search.fitting import refit
from lexis.search.polish import polish
from lexis.sparse import build_library, design_matrix, sparse_path, stlsq
from lexis.sparse.stlsq import SparseModel, least_squares
from lexis.validate.metrics import choose, squared_errors
from lexis.validate.uncertainty import Interval, bootstrap_constants
from lexis.validate.verdict import Check, Verdict, decide

Event = dict[str, Any]
Listener = Callable[[Event], None]

_BLOCKS = 6
_ENSEMBLE = 100
# Derivatives are never exact, so relative errors below this are treated as equal.
_DERIVATIVE_FLOOR = 1e-6
# Smoothing leaves a bias that extra terms can absorb, so they must cut the error by more than this.
_DERIVATIVE_TOLERANCE = 0.2
# The predicted path counts as lost once its error passes 40% of the spread of the data.
_LOST = 0.4


@dataclass(frozen=True)
class Series:
    """States sampled at increasing times."""

    time: str
    t: Array
    states: dict[str, Array]
    units: dict[str, str] = field(default_factory=dict)
    source: str = ""

    def __len__(self) -> int:
        return len(self.t)

    def part(self, rows: slice) -> Series:
        return replace(self, t=self.t[rows], states={k: v[rows] for k, v in self.states.items()})

    def fingerprint(self) -> str:
        digest = hashlib.sha256(np.ascontiguousarray(self.t).tobytes())
        for name in sorted(self.states):
            digest.update(name.encode())
            digest.update(np.ascontiguousarray(self.states[name]).tobytes())
        return digest.hexdigest()


@dataclass(frozen=True)
class Term:
    """One library term in a discovered equation."""

    expr: Expr
    coefficient: float
    low: float
    high: float
    inclusion: float


@dataclass(frozen=True)
class StateEquation:
    state: str
    expr: Expr
    method: str
    error: float
    terms: list[Term]
    intervals: list[Interval]
    front: list[tuple[int, float, Expr, str]]


@dataclass(frozen=True)
class OdeResult:
    series: Series
    cut: int
    equations: dict[str, StateEquation]
    fitted: Trajectory
    predicted: Trajectory
    horizon: float
    horizon_fraction: float
    alternatives: dict[str, dict[str, Expr]]
    checks: list[Check]
    verdict: Verdict
    epochs: int = 0
    elapsed_s: float = 0.0
    notes: list[str] = field(default_factory=list)


def load_series(experiment: Experiment) -> Series:
    c, o = experiment.data, experiment.ode
    states = list(o.states) if o.states else None
    # The loader needs a target. Time plays that role here, and the states are its inputs.
    data = load_table(c.path, o.time, states, units=experiment.units, missing=c.missing)
    t = data.y
    if not (np.diff(t) > 0).all():
        raise DataError(f"times in {o.time!r} must increase from row to row, without repeats")
    if len(t) < 20:
        raise DataError(f"only {len(t)} time points; ODE discovery needs at least 20")
    return Series(o.time, t, data.x, data.units, c.source)


def _smooth(series: Series, method: str) -> tuple[dict[str, Array], dict[str, Array]]:
    """Smoothed states and slopes, without the ends, where every estimator is least reliable."""
    done: dict[str, Smoothed] = {
        name: ESTIMATORS[method](series.t, v) for name, v in series.states.items()
    }
    n = len(series)
    trim = slice(max(2, n // 50), n - max(2, n // 50))
    return (
        {k: s.values[trim] for k, s in done.items()},
        {k: s.slopes[trim] for k, s in done.items()},
    )


def _block_errors(expr: Expr, x: dict[str, Array], y: Array) -> Array:
    """Mean squared error on each block of time, with constants fitted on the other blocks."""
    out = np.full(_BLOCKS, np.inf)
    for i, held in enumerate(np.array_split(np.arange(len(y)), _BLOCKS)):
        rest = np.setdiff1d(np.arange(len(y)), held)
        fitted = refit(expr, {k: v[rest] for k, v in x.items()}, y[rest], steps=15)
        if fitted is not None:
            errors = squared_errors(fitted, {k: v[held] for k, v in x.items()}, y[held])
            out[i] = float(np.mean(errors))
    return out


def _sparse_models(
    experiment: Experiment, x: dict[str, Array], y: Array
) -> tuple[list[Expr], Array, list[SparseModel]]:
    c = experiment.sparse
    try:
        library = build_library(tuple(x), c.degree, c.functions, c.terms)
    except ValueError as problem:
        raise DataError(str(problem)) from problem
    terms, matrix = design_matrix(library, x)
    if matrix.shape[1] >= len(y):
        raise DataError("too many candidate terms for this few rows; lower the degree")
    limit = 2 * experiment.search.max_complexity
    path = [m for m in sparse_path(terms, matrix, y, ridge=c.ridge) if m.expr.complexity <= limit]
    return terms, matrix, path


def _solve(
    experiment: Experiment,
    x: dict[str, Array],
    slopes: dict[str, Array],
    units: dict[str, UnitChecker],
    listen: Listener | None = None,
) -> tuple[dict[str, StateEquation], int, float]:
    out: dict[str, StateEquation] = {}
    epochs, elapsed = 0, 0.0
    for index, (state, y) in enumerate(slopes.items()):
        variance = float(np.var(y)) or 1.0
        pool: list[tuple[str, Expr, SparseModel | None]] = []
        terms: list[Expr] = []
        matrix = np.empty((len(y), 0))
        if "sparse" in experiment.methods:
            terms, matrix, path = _sparse_models(experiment, x, y)
            pool += [("sparse", m.expr, m) for m in path]
        if "symbolic" in experiment.methods and listen is not None:
            limit = experiment.search.time_limit_s
            config = replace(
                experiment.search,
                seed=experiment.seed + index,
                time_limit_s=None if limit is None else limit / len(slopes),
                target_error=1e-9,
            )

            def progress(p: Progress, name: str = state) -> None:
                assert listen is not None
                listen(_epoch_event(p, name))

            found = search(x, y, config, units=units.get(state), on_epoch=progress)
            epochs, elapsed = max(epochs, found.epochs), elapsed + found.elapsed_s
            polished = polish(found.archive, x, y, None, variance)
            pool += [("symbolic", m.expr, None) for m in polished]
        if state in units:
            pool = [p for p in pool if units[state].ok(p[1])]
        if not pool:
            raise DataError(f"no valid equation was found for {state!r}")
        pool.sort(key=lambda p: p[1].complexity)
        errors = [_block_errors(expr, x, y) for _, expr, _ in pool]
        pick = choose(
            errors,
            [p[1].complexity for p in pool],
            variance,
            _DERIVATIVE_FLOOR,
            _DERIVATIVE_TOLERANCE,
        )
        method, expr, model = pool[pick]
        out[state] = StateEquation(
            state=state,
            expr=expr,
            method=method,
            error=float(np.mean(errors[pick])) / variance,
            terms=_ensemble(model, terms, matrix, y, experiment.seed) if model else [],
            intervals=bootstrap_constants(expr, x, y, None, rounds=100, seed=experiment.seed),
            front=[
                (e.complexity, float(np.mean(err)) / variance, e, m)
                for (m, e, _), err in zip(pool, errors, strict=True)
                if np.isfinite(err).all()
            ],
        )
    return out, epochs, elapsed


def _ensemble(
    model: SparseModel, terms: list[Expr], matrix: Array, y: Array, seed: int
) -> list[Term]:
    """Refit on resampled blocks of rows and count how often each term is selected."""
    rng = np.random.default_rng(seed)
    blocks = np.array_split(np.arange(len(y)), max(_BLOCKS, min(40, len(y) // 10)))
    support = list(model.support)
    chosen = np.zeros(len(terms))
    draws = []
    for _ in range(_ENSEMBLE):
        rows = np.concatenate([blocks[int(i)] for i in rng.integers(len(blocks), size=len(blocks))])
        chosen += stlsq(matrix[rows], y[rows], model.threshold, ridge=1e-8) != 0
        draws.append(least_squares(matrix[np.ix_(rows, support)], y[rows]))
    low, high = np.percentile(np.array(draws), [2.5, 97.5], axis=0)
    return [
        Term(
            terms[i],
            float(model.coefficients[i]),
            float(low[k]),
            float(high[k]),
            float(chosen[i]) / _ENSEMBLE,
        )
        for k, i in enumerate(support)
    ]


def _path_error(series: Series, path: Trajectory, spread: dict[str, float]) -> Array:
    """Error at each time, averaged over states, relative to the spread of each state."""
    out = np.full(len(series), np.inf)
    if path.states is None:
        return out
    n = len(path.t)
    parts = [np.square((path.states[k] - v[:n]) / spread[k]) for k, v in series.states.items()]
    out[:n] = np.sqrt(np.mean(parts, axis=0))
    return out


def _start(series: Series) -> dict[str, float]:
    """A starting state read from the smoothed series, so that one noisy sample does not decide."""
    return {k: float(ESTIMATORS["spline"](series.t, v).values[0]) for k, v in series.states.items()}


def discover_ode(
    series: Series, experiment: Experiment, listen: Listener | None = None
) -> OdeResult:
    emit = listen or (lambda event: None)
    n = len(series)
    cut = n - max(8, round(n * experiment.data.test_fraction))
    train, test = series.part(slice(0, cut)), series.part(slice(cut, None))
    units: dict[str, UnitChecker] = {}
    if experiment.unit_mode != "off":
        for state in series.states:
            checker = UnitChecker(
                series.units, state, experiment.unit_mode, [*series.states, series.time]
            )
            checker.target = checker.target / parse_unit(series.units[series.time])
            units[state] = checker

    emit({"type": "stage", "name": "derivatives"})
    x, slopes = _smooth(train, experiment.ode.derivative)
    emit({"type": "stage", "name": "search"})
    equations, epochs, elapsed = _solve(experiment, x, slopes, units, emit)
    system = {k: e.expr for k, e in equations.items()}

    emit({"type": "stage", "name": "simulate"})
    bound = {k: float(np.max(np.abs(v))) for k, v in series.states.items()}
    fitted = simulate(system, _start(train), train.t, bound=bound)
    predicted = simulate(system, _start(test), test.t, bound=bound)
    spread = {k: float(np.std(v)) or 1.0 for k, v in series.states.items()}
    lost = np.flatnonzero(_path_error(test, predicted, spread) > _LOST)
    end = int(lost[0]) if len(lost) else len(test) - 1
    span = float(test.t[-1] - test.t[0])
    horizon = float(test.t[end] - test.t[0])

    emit({"type": "stage", "name": "compare estimators"})
    alternatives: dict[str, dict[str, Expr]] = {}
    sparse_only = replace(experiment, methods=("sparse",))
    for method in ESTIMATORS:
        if method == experiment.ode.derivative:
            continue
        try:
            other, _, _ = _solve(sparse_only, *_smooth(train, method), units)
            alternatives[method] = {k: e.expr for k, e in other.items()}
        except DataError:
            alternatives[method] = {}

    checks = _checks(experiment, equations, predicted, horizon / span, alternatives, units, test)
    notes = []
    if horizon < span:
        notes.append(
            "The predicted path leaves the data before the end of the held-out window. This is "
            "expected for a chaotic system. Otherwise it means the equations are incomplete."
        )
    return OdeResult(
        series, cut, equations, fitted, predicted, horizon, horizon / span, alternatives,
        checks, decide(checks), epochs, elapsed, notes,
    )  # fmt: skip


def _structure(expr: Expr) -> frozenset[str]:
    """The set of terms, ignoring coefficients."""
    from lexis.expr.simplify import _sum

    const, terms = _sum(expr)
    return frozenset([*(to_text(t) for t in terms), *(["1"] if const else [])])


def _checks(
    experiment: Experiment,
    equations: dict[str, StateEquation],
    predicted: Trajectory,
    fraction: float,
    alternatives: dict[str, dict[str, Expr]],
    units: dict[str, UnitChecker],
    test: Series,
) -> list[Check]:
    checks = [
        Check(
            "Simulation stays finite",
            predicted.completed,
            True,
            predicted.reason or "integrated over the whole held-out window",
        ),
        Check(
            "Follows held-out data",
            fraction >= 0.25,
            True,
            f"stays close for {fraction:.0%} of the held-out window",
        ),
        Check(
            "Follows it to the end",
            fraction >= 1.0,
            False,
            "stays close to the end" if fraction >= 1 else "drifts away before the end",
        ),
    ]
    weak = [
        f"{to_text(t.expr)} in d{e.state}/dt ({t.inclusion:.0%})"
        for e in equations.values()
        for t in e.terms
        if t.inclusion < 0.8
    ]
    if any(e.terms for e in equations.values()):
        checks.append(
            Check(
                "Stable terms",
                not weak,
                False,
                f"often dropped on resampled data: {', '.join(weak)}"
                if weak
                else "every term is selected in at least 80% of resamples",
            )
        )
    reference = {k: _structure(e.expr) for k, e in equations.items()}
    agree = [
        method
        for method, system in alternatives.items()
        if {k: _structure(e) for k, e in system.items()} == reference
    ]
    differ = [m for m in alternatives if m not in agree]
    detail = f"same terms with {', '.join(agree)}" if agree else ""
    detail += "; " if agree and differ else ""
    detail += f"different terms with {', '.join(differ)}" if differ else ""
    checks.append(Check("Confirmed by another derivative method", bool(agree), False, detail))
    checks.append(Check("Units", True if units else None, True,
                        "consistent" if units else "no units were given"))  # fmt: skip
    for text in experiment.ode.invariants:
        checks.append(_invariant_check(text, predicted, test))
    return checks


def _invariant_check(text: str, path: Trajectory, test: Series) -> Check:
    name = f"Conserves {text}"
    expr = parse(text)
    unknown = set(variables(expr)) - set(test.states)
    if unknown:
        raise DataError(f"invariant {text!r} uses unknown columns: {', '.join(sorted(unknown))}")
    values = None if path.states is None else Program(expr).values(path.states)
    if values is None:
        return Check(name, False, True, "undefined on the simulated path")
    drift = float(np.ptp(values)) / (float(np.mean(np.abs(values))) or 1.0)
    return Check(name, drift < 0.05, True, f"changes by {drift:.2%} along the simulated path")


def _epoch_event(p: Progress, state: str) -> Event:
    return {
        "type": "epoch",
        "state": state,
        "epoch": p.epoch,
        "elapsed": round(p.elapsed_s, 3),
        "evaluated": p.evaluated,
        "front": [
            {
                "complexity": m.expr.complexity,
                "error": m.error,
                "text": to_text(m.expr, 4),
                "latex": to_latex(m.expr),
            }
            for m in p.archive.values()
        ],
    }


def ode_to_dict(result: OdeResult, max_points: int = 1500) -> dict[str, Any]:
    from lexis.runs.pipeline import display

    series = result.series
    step = max(1, len(series) // max_points)

    def path(p: Trajectory) -> dict[str, Any]:
        states = p.states or {k: np.empty(0) for k in series.states}
        return {
            "t": [float(f"{v:.8g}") for v in p.t[: len(next(iter(states.values())))][::step]],
            "states": {k: [float(f"{a:.6g}") for a in v[::step]] for k, v in states.items()},
            "reason": p.reason,
        }

    def equation(state: str, expr: Expr) -> dict[str, Any]:
        rounded = display(expr)
        return {
            "text": to_text(expr),
            "short": to_text(rounded, 5),
            "latex": to_latex(rounded),
            "mathml": to_mathml(rounded, lhs=f"d{state}/dt"),
        }

    return {
        "kind": "ode",
        "time": series.time,
        "states": list(series.states),
        "units": series.units,
        "rows": {"total": len(series), "train": result.cut, "test": len(series) - result.cut},
        "search": {"epochs": result.epochs, "elapsed_s": round(result.elapsed_s, 2)},
        "equations": [
            {
                "state": e.state,
                **equation(e.state, e.expr),
                "method": e.method,
                "error": e.error,
                "terms": [
                    {
                        "text": to_text(t.expr),
                        "latex": to_latex(t.expr),
                        "value": t.coefficient,
                        "low": t.low,
                        "high": t.high,
                        "inclusion": t.inclusion,
                    }
                    for t in e.terms
                ],
                "front": [
                    {"complexity": c, "error": err, "latex": to_latex(display(x)), "method": m}
                    for c, err, x, m in e.front
                ],
            }
            for e in result.equations.values()
        ],
        "alternatives": {
            m: {k: equation(k, e)["short"] for k, e in system.items()}
            for m, system in result.alternatives.items()
        },
        "observed": {
            "t": [float(f"{v:.8g}") for v in series.t[::step]],
            "states": {k: [float(f"{a:.6g}") for a in v[::step]] for k, v in series.states.items()},
        },
        "fitted": path(result.fitted),
        "predicted": path(result.predicted),
        "split_time": float(series.t[result.cut]),
        "horizon": result.horizon,
        "horizon_fraction": result.horizon_fraction,
        "checks": [vars(c) for c in result.checks],
        "verdict": result.verdict,
        "notes": result.notes,
    }
