"""Candidate terms for sparse regression."""

from __future__ import annotations

from collections.abc import Sequence
from itertools import combinations_with_replacement

import numpy as np

from lexis.expr import Const, Expr, Program, Unary, Var, parse, simplify, variables
from lexis.expr.evaluate import Array, Columns

MAX_TERMS = 200


def build_library(
    names: Sequence[str],
    degree: int = 2,
    functions: Sequence[str] = (),
    custom: Sequence[str] = (),
) -> list[Expr]:
    """A constant, all monomials up to `degree`, functions of single variables, and custom terms."""
    terms: list[Expr] = [Const(1.0)]
    for d in range(1, degree + 1):
        for combo in combinations_with_replacement(names, d):
            term: Expr = Var(combo[0])
            for name in combo[1:]:
                term = term * Var(name)
            terms.append(simplify(term))
    terms += [Unary(f, Var(n)) for f in functions for n in names]
    for text in custom:
        extra = simplify(parse(text))
        unknown = set(variables(extra)) - set(names)
        if unknown:
            raise ValueError(f"custom term {text!r} uses unknown columns: {', '.join(unknown)}")
        terms.append(extra)
    unique = list(dict.fromkeys(terms))
    if len(unique) > MAX_TERMS:
        raise ValueError(
            f"{len(unique)} candidate terms is too many; lower the degree or use fewer columns"
        )
    return unique


def design_matrix(terms: Sequence[Expr], x: Columns) -> tuple[list[Expr], Array]:
    """Evaluate each term. Terms that are invalid on the data are left out."""
    kept, cols = [], []
    for term in terms:
        values = Program(term).values(x)
        if values is not None:
            kept.append(term)
            cols.append(values)
    return kept, np.column_stack(cols)
