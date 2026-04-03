"""Canonical form.

`simplify` rewrites an expression as a sum of products of powers, with constants folded, like
terms collected, and commutative operands in a fixed order. Where the input has a finite value,
the output has the same value; cancelling `x / x` can only widen the domain.
"""

from __future__ import annotations

import math
from fractions import Fraction

import numpy as np

from lexis.expr.nodes import Binary, Const, Expr, Pow, Unary

Factors = dict[Expr, Fraction]
_ONE = Fraction(1)


def simplify(expr: Expr) -> Expr:
    """Return the canonical form of `expr`."""
    if isinstance(expr, Unary):
        return _simplify_function(expr.op, simplify(expr.arg))
    if isinstance(expr, Binary) and expr.op in "+-":
        return _build_sum(*_sum(expr))
    if isinstance(expr, Binary | Pow):
        return _build_product(*_product(expr))
    return expr


def _simplify_function(op: str, arg: Expr) -> Expr:
    if isinstance(arg, Const):
        return Const(_apply(op, arg.value))
    if op == "exp":
        if isinstance(arg, Unary) and arg.op == "log":
            return arg.arg
        # exp(u + c) carries a redundant constant: write it as k * exp(u).
        offset, terms = _sum(arg)
        if offset != 0.0:
            scale = _apply("exp", offset)
            if math.isfinite(scale) and scale > 0:
                inner = _simplify_function("exp", _build_sum(0.0, terms))
                return _build_product(*_times((scale, {}), _product(inner)))
    if op == "log":
        if isinstance(arg, Unary) and arg.op == "exp":
            return arg.arg
        scale, factors = _product(arg)
        if scale > 0 and scale != 1.0 and factors:
            inner = Unary("log", _build_product(1.0, factors))
            return _build_sum(math.log(scale), {inner: 1.0})
    return Unary(op, arg)


def _apply(op: str, value: float) -> float:
    with np.errstate(all="ignore"):
        return float(getattr(np, op)(value))


def _sum(expr: Expr) -> tuple[float, dict[Expr, float]]:
    """Split into a constant and `{term: coefficient}`, where terms have coefficient 1."""
    if isinstance(expr, Const):
        return expr.value, {}
    if isinstance(expr, Binary) and expr.op in "+-":
        const, terms = _sum(expr.left)
        other, more = _sum(expr.right)
        sign = 1.0 if expr.op == "+" else -1.0
        terms = dict(terms)
        for term, coef in more.items():
            terms[term] = terms.get(term, 0.0) + sign * coef
        return const + sign * other, {t: c for t, c in terms.items() if c != 0.0}
    scale, factors = _product(expr)
    if not factors:
        return scale, {}
    if len(factors) == 1:
        (base, power), *_ = factors.items()
        if power == 1 and scale == 1.0 and isinstance(base, Binary) and base.op in "+-":
            return _sum(base)
    return 0.0, {_build_product(1.0, factors): scale}


def _product(expr: Expr) -> tuple[float, Factors]:
    """Split into a scale and `{base: exponent}`."""
    if isinstance(expr, Const):
        return expr.value, {}
    if isinstance(expr, Binary) and expr.op == "*":
        return _times(_product(expr.left), _product(expr.right))
    if isinstance(expr, Binary) and expr.op == "/":
        return _times(_product(expr.left), _raise(_product(expr.right), Fraction(-1)))
    if isinstance(expr, Pow):
        return _raise(_product(expr.base), expr.exponent)
    canonical = simplify(expr)
    if isinstance(canonical, Const):
        return canonical.value, {}
    if isinstance(canonical, Pow) or (isinstance(canonical, Binary) and canonical.op in "*/"):
        return _product(canonical)
    return 1.0, {canonical: _ONE}


def _times(a: tuple[float, Factors], b: tuple[float, Factors]) -> tuple[float, Factors]:
    factors = dict(a[1])
    for base, power in b[1].items():
        factors[base] = factors.get(base, Fraction(0)) + power
    return _expand(_fold_mul(a[0], b[0]), {f: p for f, p in factors.items() if p != 0})


def _expand(scale: float, factors: Factors) -> tuple[float, Factors]:
    """Open up a compound base once its power is whole again, as in `sqrt(x^2)^2 = x^2`."""
    for base, power in factors.items():
        compound = isinstance(base, Pow) or (isinstance(base, Binary) and base.op in "*/")
        if compound and power.denominator == 1:
            rest = {f: p for f, p in factors.items() if f is not base}
            return _times((scale, rest), _raise(_product(base), power))
    return scale, factors


def _fold_mul(a: float, b: float) -> float:
    with np.errstate(all="ignore"):
        return float(np.float64(a) * np.float64(b))


def _raise(product: tuple[float, Factors], q: Fraction) -> tuple[float, Factors]:
    scale, factors = product
    if q == 0:
        return 1.0, {}
    if q.denominator == 1:
        return _expand(_const_power(scale, q), {f: p * q for f, p in factors.items()})
    if not factors:
        return _const_power(scale, q), {}
    if scale < 0:
        # A negative scale cannot leave a fractional power: keep the product whole.
        return 1.0, {_build_product(scale, factors): q}
    if len(factors) == 1:
        ((base, power),) = factors.items()
        # (x^2)^(1/2) is |x|, not x, so only merge when the inner power is not even.
        if power.numerator % 2 == 1:
            return _const_power(scale, q), {base: power * q}
    return _const_power(scale, q), {_build_product(1.0, factors): q}


def _const_power(value: float, q: Fraction) -> float:
    with np.errstate(all="ignore"):
        return float(np.power(np.float64(value), float(q)))


def _build_sum(const: float, terms: dict[Expr, float]) -> Expr:
    if not terms:
        return Const(const)
    ordered = sorted(terms.items(), key=lambda tc: (tc[1] < 0, tc[0].sort_key()))
    first, coef = ordered[0]
    if coef < 0 and const > 0:
        # Write 1 - x, not -1*x + 1, which would carry an extra constant.
        out: Expr = Const(const)
        const = 0.0
        ordered.insert(0, ordered[0])
    else:
        out = _scaled(first, coef)
    for term, c in ordered[1:]:
        out = Binary("+", out, _scaled(term, c)) if c > 0 else Binary("-", out, _scaled(term, -c))
    if const > 0 or math.isnan(const):
        out = Binary("+", out, Const(const))
    elif const < 0:
        out = Binary("-", out, Const(-const))
    return out


def _scaled(term: Expr, coef: float) -> Expr:
    if coef == 1.0:
        return term
    scale, factors = _product(term)
    return _build_product(scale * coef, factors)


def _build_product(scale: float, factors: Factors) -> Expr:
    if scale == 0.0 or not factors or not math.isfinite(scale):
        return Const(scale)
    ordered = sorted(factors.items(), key=lambda fp: fp[0].sort_key())
    top = [f if p == 1 else Pow(f, p) for f, p in ordered if p > 0]
    bottom = [f if p == -1 else Pow(f, -p) for f, p in ordered if p < 0]
    if scale != 1.0 or not top:
        top.insert(0, Const(scale))
    numerator = top[0]
    for factor in top[1:]:
        numerator = Binary("*", numerator, factor)
    if not bottom:
        return numerator
    denominator = bottom[0]
    for factor in bottom[1:]:
        denominator = Binary("*", denominator, factor)
    return Binary("/", numerator, denominator)
