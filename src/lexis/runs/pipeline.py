"""From a table to ranked, tested candidates for a static equation."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Any

import numpy as np

from lexis.data.scaling import Scaling, fit_scaling
from lexis.data.splits import Split, make_split
from lexis.data.table import DataError, Dataset, Provenance, load_table
from lexis.expr import Expr, Program, constants, simplify, skeleton, to_latex, to_mathml, to_text
from lexis.expr.evaluate import Array
from lexis.expr.nodes import with_constants
from lexis.physics.constraints import ConstraintChecker
from lexis.physics.dimensions import UnitChecker
from lexis.runs.config import Experiment
from lexis.search.engine import Archive, Counts, Member, Progress, merge, search
from lexis.search.fitting import mean_square
from lexis.search.polish import polish
from lexis.sparse import build_library, design_matrix, sparse_path
from lexis.validate import (
    Check,
    Interval,
    Metrics,
    Verdict,
    baselines,
    bootstrap_constants,
    check_static,
    choose,
    cross_validated_errors,
    decide,
    inspect_residuals,
)
from lexis.validate.metrics import EXACT, squared_errors

Event = dict[str, Any]
Listener = Callable[[Event], None]


@dataclass(frozen=True)
class Candidate:
    """One equation with everything known about it."""

    expr: Expr
    method: str
    train_error: float
    validation_error: float
    test: Metrics | None
    intervals: list[Interval]
    constant_units: list[str]
    checks: list[Check]
    verdict: Verdict
    chosen: bool = False


@dataclass(frozen=True)
class StaticResult:
    data: Dataset
    split: Split
    scaling: Scaling
    candidates: list[Candidate]
    baseline: dict[str, Metrics]
    counts: Counts
    epochs: int
    elapsed_s: float
    stopped_by: str
    notes: list[str] = field(default_factory=list)

    @property
    def best(self) -> Candidate:
        return next(c for c in self.candidates if c.chosen)


def load_data(experiment: Experiment) -> Dataset:
    """Load the table named in the experiment and add declared constants as columns."""
    c = experiment.data
    if not c.target:
        raise DataError("no target column was given")
    data = load_table(
        c.path,
        c.target,
        list(c.inputs) if c.inputs is not None else None,
        uncertainty=c.uncertainty,
        relative_uncertainty=c.relative_uncertainty,
        role=c.split_column,
        units=experiment.units,
        provenance=Provenance(c.source, c.licence, c.description),
        missing=c.missing,
        duplicates=c.duplicates,
    )
    return with_known_constants(data, experiment.constants)


def with_known_constants(data: Dataset, known: dict[str, float]) -> Dataset:
    clash = set(known) & set(data.columns)
    if clash:
        raise DataError(f"constants share names with columns: {', '.join(sorted(clash))}")
    extra = {name: np.full(len(data), float(value)) for name, value in known.items()}
    return replace(data, columns={**data.columns, **extra}, inputs=(*data.inputs, *known))


def discover(data: Dataset, experiment: Experiment, listen: Listener | None = None) -> StaticResult:
    """Search, rank on validation data, then test once on held-out data."""
    emit = listen or (lambda event: None)
    split = make_split(
        data,
        experiment.data.split,
        test=experiment.data.test_fraction,
        seed=experiment.seed,
    )
    units = UnitChecker(data.units, data.target, experiment.unit_mode, list(data.inputs))
    used = data.take(np.concatenate([split.train, split.validation]))
    scaling = fit_scaling(used.columns, data.target)
    scaled = replace(data, columns=scaling.apply(data.columns))
    train = scaled.take(split.train)
    config = replace(experiment.search, seed=experiment.seed)
    weights = train.weights
    variance = mean_square(
        train.y - np.average(train.y, weights=weights), weights
    )  # fmt: skip
    if variance == 0:
        raise DataError(f"{data.target!r} is constant, so there is nothing to explain")

    archives: dict[str, Archive] = {}
    counts, epochs, elapsed, stopped_by = Counts(), 0, 0.0, "not run"
    if "symbolic" in experiment.methods:

        def progress(p: Progress) -> None:
            emit(_epoch_event(p, scaling))

        emit({"type": "stage", "name": "search"})
        found = search(
            train.x, train.y, config, weights=weights, units=units,
            constraints=experiment.constraints, on_epoch=progress,
        )  # fmt: skip
        archives["symbolic"] = found.archive
        counts, epochs, elapsed, stopped_by = (
            found.counts, found.epochs, found.elapsed_s, found.stopped_by,
        )  # fmt: skip
    if "sparse" in experiment.methods:
        emit({"type": "stage", "name": "sparse"})
        archives["sparse"] = _sparse_candidates(train, experiment, units, variance)

    emit({"type": "stage", "name": "validate"})
    pool: list[tuple[str, Member]] = []
    for method, archive in archives.items():
        pool += [(method, m) for m in polish(archive, train.x, train.y, weights, variance)]
    pool = _pareto(pool)
    if not pool:
        raise DataError("no valid equation was found; try more operators or a longer search")

    held = scaled.take(split.validation)
    errors = []
    for _, member in pool:
        if split.cross_validate:
            k = len(train) if len(train) <= 12 else 5
            errors.append(
                cross_validated_errors(member.expr, train.x, train.y, weights, k, experiment.seed)
            )
        else:
            errors.append(squared_errors(member.expr, held.x, held.y, held.weights))
    # An error within the stated measurement uncertainty cannot be told apart from a perfect fit.
    judged = train if split.cross_validate else held
    floor = max(EXACT, judged.noise_variance / scaling.factors[data.target] ** 2 / variance)
    pick = choose(errors, [m.expr.complexity for _, m in pool], variance, floor)

    null = None
    if experiment.validate.null_runs and "symbolic" in experiment.methods:
        emit({"type": "stage", "name": "null test"})
        null = _null_test(train, experiment, units, pool[pick][1].error, epochs)

    test = data.take(split.test)
    fit_rows = data.take(split.train)
    spread = float(np.std(data.y))
    baseline = baselines(fit_rows.x, fit_rows.y, test.x, test.y, spread)
    checker = ConstraintChecker(experiment.constraints, data.x)
    seen = data.take(np.sort(np.concatenate([split.train, split.validation])))
    candidates = []
    for i, ((method, member), errs) in enumerate(zip(pool, errors, strict=True)):
        expr = scaling.restore(member.expr)
        predicted = Program(expr).values(test.x)
        metrics = None if predicted is None else Metrics.of(test.y, predicted, spread)
        intervals = bootstrap_constants(
            expr, fit_rows.x, fit_rows.y, fit_rows.weights,
            rounds=experiment.validate.bootstrap, seed=experiment.seed,
        )  # fmt: skip
        inside = Program(expr).values(seen.x)
        findings = [] if inside is None else inspect_residuals(seen.y - inside, inside, seen.x)
        checks = check_static(
            y_test=test.y,
            predicted_test=predicted,
            test=metrics,
            baseline=baseline,
            intervals=intervals,
            findings=findings,
            residual_rows=len(seen),
            unit_problem=units.explain(expr),
            units_used=experiment.unit_mode != "off",
            violations=checker.violations(expr) if checker.active else [],
            constraints_used=checker.active,
            null=null if i == pick else None,
            trade_off=None if i == pick else _trade_off(i < pick),
        )
        candidates.append(
            Candidate(
                expr=expr,
                method=method,
                train_error=member.error,
                validation_error=float(np.mean(errs)) / variance,
                test=metrics,
                intervals=intervals,
                constant_units=[str(u) for u in units.constant_units(expr)],
                checks=checks,
                verdict=decide(checks),
                chosen=i == pick,
            )
        )
    notes = []
    if split.cross_validate:
        notes.append(
            f"Only {len(train)} training rows, so candidates were ranked by cross-validation "
            "and not on a separate validation set."
        )
    if stopped_by == "time limit":
        notes.append(
            f"The search ended on the clock after {epochs} epochs. `lexis rerun` repeats exactly "
            "that many epochs."
        )
    return StaticResult(
        data, split, scaling, candidates, baseline, counts, epochs, elapsed, stopped_by, notes
    )


def _trade_off(shorter: bool) -> str:
    if shorter:
        return "a longer candidate is clearly more accurate"
    return "a shorter candidate is about as accurate"


def _epoch_event(p: Progress, scaling: Scaling) -> Event:
    front = []
    for member in p.archive.values():
        expr = scaling.restore(member.expr)
        front.append(
            {
                "complexity": member.expr.complexity,
                "error": member.error,
                "text": to_text(expr, 4),
                "latex": to_latex(expr),
            }
        )
    return {
        "type": "epoch",
        "epoch": p.epoch,
        "elapsed": round(p.elapsed_s, 3),
        "evaluated": p.evaluated,
        "front": front,
    }


def _sparse_candidates(
    train: Dataset, experiment: Experiment, units: UnitChecker, variance: float
) -> Archive:
    c = experiment.sparse
    try:
        library = build_library(train.inputs, c.degree, c.functions, c.terms)
    except ValueError as problem:
        raise DataError(str(problem)) from problem
    terms, matrix = design_matrix(library, train.x)
    if matrix.shape[1] >= len(train):
        return {}
    checker = ConstraintChecker(experiment.constraints, train.x)
    singles = []
    for model in sparse_path(terms, matrix, train.y, ridge=c.ridge):
        expr = model.expr
        values = Program(expr).values(train.x)
        if values is None or not units.ok(expr) or not checker.ok(expr):
            continue
        if expr.complexity > 2 * experiment.search.max_complexity:
            continue
        error = mean_square(train.y - values, train.weights) / variance
        singles.append({expr.complexity: Member(expr, error)})
    return merge(singles)


def _pareto(pool: list[tuple[str, Member]]) -> list[tuple[str, Member]]:
    """Keep candidates that are more accurate than every shorter one."""
    out: list[tuple[str, Member]] = []
    best = np.inf
    for method, member in sorted(pool, key=lambda p: (p[1].expr.complexity, p[1].error)):
        if member.error < best * (1 - 1e-6):
            out.append((method, member))
            best = member.error
    return out


def _null_test(
    train: Dataset,
    experiment: Experiment,
    units: UnitChecker,
    achieved: float,
    epochs: int,
) -> tuple[int, int]:
    """Repeat the search on shuffled targets and count how often it does as well."""
    runs = experiment.validate.null_runs
    hits = 0
    for i in range(runs):
        seed = experiment.seed + 1000 + i
        shuffled = np.random.default_rng(seed).permutation(train.y)
        config = replace(experiment.search, seed=seed, max_epochs=max(1, epochs), time_limit_s=None)
        found = search(train.x, shuffled, config, units=units, constraints=experiment.constraints)
        best = min((m.error for m in found.archive.values()), default=np.inf)
        hits += best <= achieved
    return hits, runs


def static_to_dict(result: StaticResult, max_points: int = 600) -> dict[str, Any]:
    """Everything the report and the workbench need, as plain JSON types."""
    data = result.data
    role = np.empty(len(data), dtype="U10")
    role[result.split.train] = "train"
    role[result.split.validation] = "validation"
    role[result.split.test] = "test"
    rows = np.arange(len(data))
    if len(rows) > max_points:
        rows = np.sort(np.random.default_rng(0).choice(rows, max_points, replace=False))
    shown = data.take(rows)
    return {
        "kind": "static",
        "target": data.target,
        "inputs": list(data.inputs),
        "units": data.units,
        "rows": {
            "total": len(data),
            "train": len(result.split.train),
            "validation": len(result.split.validation),
            "test": len(result.split.test),
        },
        "cleaning": data.cleaning.summary() if data.cleaning.rows_read else "",
        "search": {
            "epochs": result.epochs,
            "elapsed_s": round(result.elapsed_s, 2),
            "stopped_by": result.stopped_by,
            **{name: getattr(result.counts, name) for name in result.counts.__slots__},
        },
        "baselines": {k: _metrics(m) for k, m in result.baseline.items()},
        "candidates": [_candidate(c, data.target, shown) for c in result.candidates],
        "points": {
            "role": role[rows].tolist(),
            "x": {k: _clean(v) for k, v in shown.x.items()},
            "y": _clean(shown.y),
        },
        "notes": result.notes,
    }


def _candidate(c: Candidate, target: str, shown: Dataset) -> dict[str, Any]:
    predicted = Program(c.expr).values(shown.x)
    rounded = display(c.expr)
    return {
        "text": to_text(c.expr),
        "short": to_text(rounded, 5),
        "latex": to_latex(rounded),
        "mathml": to_mathml(rounded, lhs=target),
        "skeleton": skeleton(c.expr),
        "complexity": c.expr.complexity,
        "method": c.method,
        "train_error": c.train_error,
        "validation_error": c.validation_error if np.isfinite(c.validation_error) else None,
        "test": _metrics(c.test) if c.test else None,
        "constants": [
            {
                "value": i.value,
                "low": i.low if np.isfinite(i.low) else None,
                "high": i.high if np.isfinite(i.high) else None,
                "unit": u,
            }
            for i, u in zip(c.intervals, c.constant_units or [""] * len(c.intervals), strict=True)
        ],
        "checks": [vars(k) for k in c.checks],
        "verdict": c.verdict,
        "chosen": c.chosen,
        "predicted": None if predicted is None else _clean(predicted),
    }


def display(expr: Expr) -> Expr:
    """Round constants to five significant figures for reading."""
    return simplify(with_constants(expr, [float(f"{v:.5g}") for v in constants(expr)]))


def _metrics(m: Metrics) -> dict[str, float | None]:
    return {k: (v if np.isfinite(v) else None) for k, v in vars(m).items()}


def _clean(values: Array) -> list[float]:
    return [float(f"{v:.8g}") for v in values]
