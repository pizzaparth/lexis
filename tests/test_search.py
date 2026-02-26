from dataclasses import replace

import numpy as np
import pytest

from lexis.data.library import EQUATIONS
from lexis.expr import Program, parse, simplify, skeleton, to_text
from lexis.physics import Constraints, UnitChecker
from lexis.physics.repair import UnitRepair
from lexis.search import Member, SearchConfig, polish, refit, search
from lexis.search.engine import merge

QUICK = SearchConfig(
    islands=2, population=60, evaluations_per_epoch=300, max_epochs=3, time_limit_s=None, workers=1
)


def as_text(archive):
    return {c: (to_text(m.expr), m.error) for c, m in archive.items()}


def test_refit_recovers_nonlinear_constants():
    t = np.linspace(0, 4, 80)
    y = 3.0 * np.exp(-0.7 * t) + 0.5
    fitted = refit(parse("1.0*exp(-1.0*t) + 0.1"), {"t": t}, y)
    np.testing.assert_allclose(Program(fitted).theta, [3.0, -0.7, 0.5], rtol=1e-6)


def test_refit_respects_weights():
    x = {"x": np.ones(4)}
    y = np.array([1.0, 1.0, 5.0, 5.0])
    fitted = refit(parse("2*x"), x, y, np.array([1.0, 1.0, 1e-9, 1e-9]))
    assert Program(fitted).theta[0] == pytest.approx(1.0, abs=1e-6)


def test_merge_keeps_only_improvements():
    a = {1: Member(parse("x"), 0.5), 3: Member(parse("x + y"), 0.6)}
    b = {3: Member(parse("x*y"), 0.1), 5: Member(parse("x*y + x"), 0.1)}
    assert as_text(merge([a, b])) == {1: ("x", 0.5), 3: ("x*y", 0.1)}


def test_polish_removes_numerical_dust():
    data = EQUATIONS["pendulum"].sample(60)
    dusty = parse("6.283185307179*sqrt((L - 3e-18)/(g + 1e-17)) + 2e-17")
    variance = float(np.var(data.y))
    (best,) = polish({dusty.complexity: Member(dusty, 1e-25)}, data.x, data.y, None, variance)
    assert skeleton(best.expr) == skeleton(simplify(parse("6.28*sqrt(L/g)")))


def test_same_seed_gives_the_same_result():
    data = EQUATIONS["free_fall"].sample(80, noise=0.02)
    first = search(data.x, data.y, QUICK)
    second = search(data.x, data.y, QUICK)
    other = search(data.x, data.y, replace(QUICK, seed=1))
    assert as_text(first.archive) == as_text(second.archive)
    assert first.counts == second.counts
    assert as_text(first.archive) != as_text(other.archive)


@pytest.mark.slow
def test_worker_count_does_not_change_the_result():
    data = EQUATIONS["free_fall"].sample(80, noise=0.02)
    alone = search(data.x, data.y, QUICK)
    parallel = search(data.x, data.y, replace(QUICK, workers=2))
    assert as_text(alone.archive) == as_text(parallel.archive)


def test_only_allowed_operators_appear():
    data = EQUATIONS["pendulum"].sample(60)
    config = replace(QUICK, operators=("+", "*"))
    for member in search(data.x, data.y, config).archive.values():
        text = to_text(member.expr)
        assert not any(name in text for name in ("sqrt", "exp", "log", "sin", "cos"))


def test_archive_respects_units_and_constraints():
    eq = EQUATIONS["energy_total"]
    data = eq.sample(80)
    units = UnitChecker(eq.units, eq.target, "strict")
    result = search(data.x, data.y, QUICK, units=units, constraints=Constraints(positive=True))
    assert result.archive
    assert all(units.ok(m.expr) for m in result.archive.values())
    assert result.counts.repaired > 0


def test_repair_makes_expressions_consistent():
    eq = EQUATIONS["barometric"]
    checker = UnitChecker(eq.units, eq.target, "strict")
    repair = UnitRepair(checker, tuple(eq.ranges))
    rng = np.random.default_rng(0)
    for text in ("exp(x)", "n_0 + m", "sin(T)*n_0", "m*g"):
        expr = parse(text)
        assert not checker.ok(expr)
        fixed = repair.repair(expr, rng)
        assert fixed is not None
        assert checker.ok(fixed)


@pytest.mark.parametrize(
    "bad", [{"operators": ("+", "mod")}, {"operators": ("exp",)}, {"islands": 0}, {"max_epochs": 0}]
)
def test_bad_settings_are_rejected(bad):
    with pytest.raises(ValueError, match=r"operator|must be|required"):
        SearchConfig(**bad)
