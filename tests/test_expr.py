import pickle

import numpy as np
import pytest
from hypothesis import assume, given, settings
from strategies import expressions, sample

from lexis.expr import (
    Const,
    InvalidExpression,
    ParseError,
    Program,
    Var,
    evaluate,
    from_json,
    parse,
    simplify,
    skeleton,
    to_json,
    to_latex,
    to_mathml,
    to_python,
    to_sympy,
    to_text,
    walk,
)
from lexis.expr.nodes import replace_at

X = sample()
X_POSITIVE = sample(low=0.1, high=3.0)


def finite(expr, x):
    values = Program(expr).values(x)
    assume(values is not None)
    assume(np.abs(values).max() < 1e8)
    return values


@settings(max_examples=400, deadline=None)
@given(expressions)
def test_simplify_preserves_values(expr):
    # Rounding is amplified by nested functions, so require well-conditioned inputs.
    before = finite(expr, X_POSITIVE)
    nudged = Program(expr).values({k: v * (1 + 1e-10) for k, v in X_POSITIVE.items()})
    assume(nudged is not None)
    assume(np.allclose(before, nudged, rtol=1e-6, atol=1e-8))
    after = evaluate(simplify(expr), X_POSITIVE)
    np.testing.assert_allclose(after, before, rtol=1e-4, atol=1e-5)


@settings(max_examples=300, deadline=None)
@given(expressions)
def test_simplify_is_stable(expr):
    once = simplify(expr)
    assert skeleton(simplify(once)) == skeleton(once)
    assert once.size <= 2 * expr.size + 1


@settings(max_examples=300, deadline=None)
@given(expressions)
def test_text_and_json_round_trip(expr):
    x = {**X_POSITIVE}
    before = finite(expr, x)
    np.testing.assert_allclose(evaluate(parse(to_text(expr)), x), before, rtol=1e-9)
    assert from_json(to_json(expr)) == expr
    assert pickle.loads(pickle.dumps(expr)) == expr


@settings(max_examples=200, deadline=None)
@given(expressions)
def test_python_export_matches(expr):
    before = finite(expr, X_POSITIVE)
    out = eval(to_python(expr), {"np": np}, dict(X_POSITIVE))
    np.testing.assert_allclose(np.broadcast_to(out, before.shape), before, rtol=1e-9)


@settings(max_examples=300, deadline=None)
@given(expressions)
def test_derivatives_match_finite_differences(expr):
    program = Program(expr)
    theta = program.theta
    assume(len(theta) > 0)
    result = program.jacobian(X_POSITIVE, theta)
    assume(result is not None)
    _, jac = result
    for k in range(len(theta)):
        h = 1e-6 * max(1.0, abs(theta[k]))
        up, down = theta.copy(), theta.copy()
        up[k] += h
        down[k] -= h
        hi, lo = program.values(X_POSITIVE, up), program.values(X_POSITIVE, down)
        assume(hi is not None)
        assume(lo is not None)
        numeric = (hi - lo) / (2 * h)
        ok = (np.abs(jac[:, k]) < 1e4) & (np.abs(hi) < 1e4)
        np.testing.assert_allclose(jac[ok, k], numeric[ok], rtol=1e-2, atol=1e-2)


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("x + x", "2*x"),
        ("x*x*x", "x^3"),
        ("x - x", "0"),
        ("x/x", "1"),
        ("y*x", "x*y"),
        ("2*(3*x)", "6*x"),
        ("sqrt(x)*sqrt(x)", "x"),
        ("sqrt(4*x)", "2*sqrt(x)"),
        ("exp(log(x))", "x"),
        ("(x^2)^(1/2)", "sqrt(x^2)"),
        ("(x^(1/2))^2", "x"),
        ("1/(1/x)", "x"),
        ("x/(y/z)", "x*z/y"),
        ("0*x + 3", "3"),
        ("a - (b - c)", "a + c - b"),
        ("1 - x", "1 - x"),
        ("sqrt(x^2)*sqrt(x^2)", "x^2"),
    ],
)
def test_simplify_examples(source, expected):
    assert to_text(simplify(parse(source))) == expected


def test_even_root_keeps_absolute_value():
    x = {"x": np.array([-2.0, 3.0])}
    np.testing.assert_allclose(evaluate(simplify(parse("sqrt(x^2)")), x), [2, 3])


@pytest.mark.parametrize(
    ("source", "reason"),
    [
        ("1/x", "division by zero"),
        ("log(x)", "logarithm"),
        ("sqrt(x - 1)", "real domain"),
        ("exp(1000 + x)", "overflow"),
        ("tanh(1/x)", "division by zero"),
    ],
)
def test_invalid_values_are_reported_not_hidden(source, reason):
    with pytest.raises(InvalidExpression, match=reason):
        evaluate(parse(source), {"x": np.array([0.0, 1.0])})


@pytest.mark.parametrize("bad", ["", "x +", "sin", "x $ y", "x^y", "(x", "x y", "x^0.123456"])
def test_parse_errors(bad):
    with pytest.raises(ParseError):
        parse(bad)


def test_replace_at_reaches_every_node():
    expr = parse("sin(x*y) + z^2/3")
    for i, _ in enumerate(walk(expr)):
        new = replace_at(expr, i, Var("q"))
        assert list(walk(new))[i] == Var("q")


def test_exports():
    expr = parse("6.2832*sqrt(L/g_0) - exp(-1*t/tau)")
    assert r"\sqrt{\frac{L}{g_{0}}}" in to_latex(expr)
    assert "<msqrt>" in to_mathml(expr, lhs="T")
    assert str(to_sympy(parse("x^2 + 1"))) == "x**2 + 1.0"
    assert Const(2) != Var("x")
