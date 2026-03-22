import numpy as np
import pytest

from lexis.data.library import SYSTEMS
from lexis.dynamics.derivatives import ESTIMATORS
from lexis.dynamics.discover import Series, _structure, discover_ode
from lexis.dynamics.simulate import simulate
from lexis.expr import parse, simplify
from lexis.runs.config import Experiment, OdeConfig, SparseConfig
from lexis.sparse import build_library, design_matrix, sparse_path, stlsq


def series(name, n, noise=0.0):
    data = SYSTEMS[name].sample(n, noise)
    return Series("t", data.pop("t"), data)


def solve(name, n=600, noise=0.0, degree=2, **ode):
    experiment = Experiment(
        kind="ode", methods=("sparse",), sparse=SparseConfig(degree=degree), ode=OdeConfig(**ode)
    )
    return discover_ode(series(name, n, noise), experiment)


@pytest.mark.parametrize("method", list(ESTIMATORS))
def test_derivatives_of_a_sine(method):
    t = np.linspace(0, 10, 500)
    out = ESTIMATORS[method](t, np.sin(t))
    np.testing.assert_allclose(out.slopes[10:-10], np.cos(t)[10:-10], atol=2e-3)


def test_smoothing_beats_finite_differences_on_noise():
    t = np.linspace(0, 10, 500)
    y = np.sin(t) + np.random.default_rng(0).normal(0, 0.02, 500)
    error = {k: np.std(f(t, y).slopes[20:-20] - np.cos(t)[20:-20]) for k, f in ESTIMATORS.items()}
    assert error["spline"] < error["finite"] / 5
    assert error["savgol"] < error["finite"] / 3


def test_library_has_no_repeats():
    terms = build_library(["x", "y"], degree=3, functions=["sin"], custom=["x*y", "x/y"])
    assert len(terms) == len(set(terms)) == 10 + 2 + 1
    with pytest.raises(ValueError, match="unknown columns"):
        build_library(["x"], custom=["q^2"])


def test_stlsq_finds_the_sparse_support():
    rng = np.random.default_rng(0)
    x = {"x": rng.uniform(-2, 2, 300), "y": rng.uniform(-2, 2, 300)}
    y = 3 * x["x"] - 0.5 * x["x"] * x["y"] + rng.normal(0, 0.01, 300)
    terms, matrix = design_matrix(build_library(["x", "y"], 3), x)
    coef = stlsq(matrix, y, 0.05)
    found = {repr(terms[i]): coef[i] for i in np.flatnonzero(coef)}
    assert found == pytest.approx({"x": 3, "x*y": -0.5}, abs=0.01)
    sizes = [len(m.support) for m in sparse_path(terms, matrix, y)]
    assert sizes == sorted(sizes)


@pytest.mark.parametrize(
    ("name", "n", "degree"),
    [("oscillator", 600, 2), ("lotka_volterra", 600, 2), ("sir", 600, 2),
     ("van_der_pol", 600, 3), ("lorenz", 2000, 2)],
)  # fmt: skip
@pytest.mark.parametrize("noise", [0.0, 0.01])
def test_known_systems_are_recovered(name, n, degree, noise):
    result = solve(name, n, noise, degree)
    for state, truth in SYSTEMS[name].exprs.items():
        assert _structure(result.equations[state].expr) == _structure(simplify(truth))
    assert result.verdict != "unsupported"


def test_invariants_are_checked():
    # A damped oscillator loses energy, so claiming conservation must fail.
    result = solve("oscillator", invariants=("v^2 + 2*x^2",))
    check = next(c for c in result.checks if c.name.startswith("Conserves"))
    assert check.passed is False
    assert result.verdict == "unsupported"


def test_divergence_is_reported():
    t = np.linspace(0, 10, 50)
    path = simulate({"x": parse("x^2")}, {"x": 1.0}, t)
    assert not path.completed
    assert "diverged" in path.reason or "solver" in path.reason
