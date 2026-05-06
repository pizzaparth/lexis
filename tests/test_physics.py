import numpy as np
import pytest

from lexis.data.library import EQUATIONS
from lexis.expr import parse, simplify
from lexis.physics import ConstraintChecker, Constraints, UnitChecker, UnitError, parse_unit

UNITS = {"L": "m", "t": "s", "m": "kg", "v": "m/s", "g": "m/s^2", "theta": "1", "T": "s"}


def checker(mode, target="T"):
    return UnitChecker(UNITS, target, mode)


def test_units_parse():
    assert parse_unit("N") == parse_unit("kg*m/s^2")
    assert parse_unit("J") == parse_unit("N*m")
    assert parse_unit("").is_pure
    assert str(parse_unit("m/s^2")) == "m s^-2"
    assert parse_unit("AU") == parse_unit("m")
    assert parse_unit("AU^3/yr^2") == parse_unit("m^3/s^2")
    with pytest.raises(UnitError, match="unknown unit"):
        parse_unit("florps")


@pytest.mark.parametrize(
    "formula",
    ["L + t", "sin(L)", "exp(t)", "L + 3*sin(t/t) + t", "log(m)", "L", "L/v^2", "t + sin(t)"],
)
@pytest.mark.parametrize("mode", ["infer", "strict"])
def test_inconsistent_expressions_are_rejected(formula, mode):
    assert checker(mode).explain(parse(formula)) is not None


@pytest.mark.parametrize("formula", ["2*sqrt(L/g)", "L/v", "t*sin(theta) + v/g", "t*exp(L/(v*t))"])
def test_consistent_expressions_pass_in_both_modes(formula):
    assert checker("infer").ok(parse(formula))
    assert checker("strict").ok(parse(formula))


def test_infer_mode_lets_constants_carry_units():
    expr = parse("2.0*sqrt(L)")
    assert checker("infer").ok(expr)
    assert not checker("strict").ok(expr)
    (unit,) = checker("infer").constant_units(expr)
    assert unit == parse_unit("s/m^0.5")


def test_constant_units_inside_functions():
    units = checker("infer").constant_units(parse("3*exp(-2*t) + 1"))
    assert [str(u) for u in units] == ["s", "s^-1", "s"]


def test_reasons_are_readable():
    assert checker("strict").explain(parse("L + t")) == "cannot add m and s"
    assert "sin needs a pure number" in checker("strict").explain(parse("sin(L)"))
    assert "the target has s" in checker("strict").explain(parse("L"))


def test_missing_units_are_an_error():
    with pytest.raises(UnitError, match="missing for q"):
        UnitChecker(UNITS, "T", "infer", ["L", "q"])


@pytest.mark.parametrize("name", sorted(EQUATIONS))
def test_every_library_law_is_dimensionally_consistent(name):
    eq = EQUATIONS[name]
    for expr in (eq.expr, simplify(eq.expr)):
        assert UnitChecker(eq.units, eq.target, "strict").explain(expr) is None
        assert UnitChecker(eq.units, eq.target, "infer").explain(expr) is None


@pytest.mark.parametrize(
    ("constraints", "good", "bad"),
    [
        (Constraints(positive=True), "x^2 + 1", "x"),
        (Constraints(lower=0, upper=1), "tanh(x)^2", "2*x^2 - 1"),
        (Constraints(monotonic={"x": "increasing"}), "exp(x)", "x^2"),
        (Constraints(monotonic={"x": "decreasing"}), "-1*x", "x"),
        (Constraints(parity={"x": "even"}), "cos(x)", "x^3"),
        (Constraints(parity={"x": "odd"}), "sin(x)", "x^2"),
        (Constraints(exchange=[("x", "y")]), "x*y + x + y", "x - y"),
        (Constraints(constant_range=(0, 3)), "2*x", "4*x"),
    ],
)
def test_shape_constraints(constraints, good, bad):
    x = {"x": np.linspace(-2, 2, 50), "y": np.linspace(-1, 3, 50)}
    check = ConstraintChecker(constraints, x)
    assert check.violations(parse(good)) == []
    assert check.violations(parse(bad)) == constraints.describe()


def test_constraints_reject_unknown_columns_and_poles():
    x = {"x": np.linspace(-1, 1, 10)}
    with pytest.raises(ValueError, match="unknown columns: q"):
        ConstraintChecker(Constraints(parity={"q": "even"}), x)
    check = ConstraintChecker(Constraints(positive=True), x)
    assert "undefined" in check.violations(parse("sqrt(x)"))[0]
