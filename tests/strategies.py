"""Hypothesis strategies shared by the property tests."""

from fractions import Fraction

import numpy as np
from hypothesis import strategies as st

from lexis.expr import Binary, Const, Pow, Unary, Var

NAMES = ("x", "y", "z")
EXPONENTS = [Fraction(n, d) for n, d in [(2, 1), (3, 1), (-1, 1), (-2, 1), (1, 2), (3, 2), (1, 3)]]

consts = st.floats(-5, 5, allow_nan=False).filter(lambda v: abs(v) > 0.01).map(Const)
leaves = st.one_of(consts, st.sampled_from(NAMES).map(Var))


def _extend(children):
    return st.one_of(
        st.builds(Binary, st.sampled_from("+-*/"), children, children),
        st.builds(Unary, st.sampled_from(["exp", "log", "sin", "cos", "tanh"]), children),
        st.builds(Pow, children, st.sampled_from(EXPONENTS)),
    )


expressions = st.recursive(leaves, _extend, max_leaves=8)


def sample(n=40, seed=0, low=-3.0, high=3.0):
    rng = np.random.default_rng(seed)
    return {name: rng.uniform(low, high, n) for name in NAMES}
