"""Create new expressions: at random, by mutation, and by crossover."""

from __future__ import annotations

from collections.abc import Callable
from fractions import Fraction

import numpy as np

from lexis.expr.nodes import (
    Binary,
    Const,
    Expr,
    Pow,
    Unary,
    Var,
    rebuild,
    replace_at,
    walk,
    with_constants,
)
from lexis.physics.repair import UnitRepair
from lexis.search.config import SearchConfig

Mutation = Callable[[Expr], Expr]


class Variation:
    """Random expression operators that share one generator."""

    def __init__(
        self,
        config: SearchConfig,
        names: tuple[str, ...],
        rng: np.random.Generator,
        repair: UnitRepair | None = None,
    ) -> None:
        self.rng = rng
        self.groups = repair.groups if repair is not None else ()
        self.names = names
        self.arithmetic = config.arithmetic
        self.functions = config.functions
        self.exponents = config.exponents
        self.mutations: list[tuple[Mutation, float]] = [
            (self.nudge_constant, 2.0),
            (self.change_node, 3.0),
            (self.replace_subtree, 2.0),
            (self.insert_node, 3.0),
            (self.grow_at_root, 2.5),
            (self.delete_node, 3.0),
            (self.swap_operands, 0.5),
        ]
        weights = np.array([w for _, w in self.mutations])
        self._cumulative = np.cumsum(weights / weights.sum())

    def pick[T](self, options: tuple[T, ...]) -> T:
        return options[int(self.rng.integers(len(options)))]

    def random_constant(self) -> Const:
        size = 10 ** self.rng.uniform(-1, 1)
        return Const(size if self.rng.random() < 0.7 else -size)

    def leaf(self) -> Expr:
        """A variable, a constant, or (with units) a dimensionless group."""
        if self.groups and self.rng.random() < 0.1:
            return self.pick(self.groups)
        if self.rng.random() < 0.7:
            return Var(self.pick(self.names))
        return self.random_constant()

    def random_tree(self, leaves: int) -> Expr:
        """A tree with the given number of leaves and occasional functions or powers."""
        if leaves <= 1:
            out = self.leaf()
        else:
            left = int(self.rng.integers(1, leaves))
            op = self.pick(self.arithmetic)
            out = Binary(op, self.random_tree(left), self.random_tree(leaves - left))
        if self.rng.random() < 0.2:
            out = self.wrap(out)
        return out

    def wrap(self, expr: Expr) -> Expr:
        """Apply a random function or power."""
        powers, functions = bool(self.exponents), bool(self.functions)
        if powers and (not functions or self.rng.random() < 0.4):
            return Pow(expr, self.pick(self.exponents))
        if functions:
            return Unary(self.pick(self.functions), expr)
        return expr

    def mutate(self, expr: Expr) -> Expr:
        index = int(np.searchsorted(self._cumulative, self.rng.random()))
        return self.mutations[min(index, len(self.mutations) - 1)][0](expr)

    def crossover(self, a: Expr, b: Expr) -> Expr:
        """Replace a random part of `a` with a random part of `b`."""
        donor = self._random_node(b)[1]
        return replace_at(a, int(self.rng.integers(a.size)), donor)

    def _random_node(self, expr: Expr) -> tuple[int, Expr]:
        index = int(self.rng.integers(expr.size))
        for i, node in enumerate(walk(expr)):
            if i == index:
                return i, node
        raise AssertionError("unreachable")

    def nudge_constant(self, expr: Expr) -> Expr:
        values = [n.value for n in walk(expr) if isinstance(n, Const)]
        if not values:
            return self.insert_node(expr)
        i = int(self.rng.integers(len(values)))
        if self.rng.random() < 0.1:
            values[i] = self.random_constant().value
        else:
            values[i] *= float(np.exp(self.rng.normal(0, 0.5)))
            if self.rng.random() < 0.1:
                values[i] = -values[i]
        return with_constants(expr, values)

    def change_node(self, expr: Expr) -> Expr:
        """Swap one node for another with the same number of children."""
        index, node = self._random_node(expr)
        new: Expr
        if isinstance(node, Binary):
            new = Binary(self.pick(self.arithmetic), node.left, node.right)
        elif isinstance(node, Pow):
            shifted = self.pick(self.exponents) if self.exponents else node.exponent + 1
            new = Pow(node.base, Fraction(shifted))
        elif isinstance(node, Unary):
            new = Unary(self.pick(self.functions), node.arg)
        else:
            new = self.leaf()
        return replace_at(expr, index, new)

    def replace_subtree(self, expr: Expr) -> Expr:
        index, _ = self._random_node(expr)
        return replace_at(expr, index, self.random_tree(int(self.rng.integers(1, 4))))

    def insert_node(self, expr: Expr) -> Expr:
        """Put a new operation between a node and its parent."""
        index, node = self._random_node(expr)
        return replace_at(expr, index, self._combine(node))

    def grow_at_root(self, expr: Expr) -> Expr:
        """Add, multiply, or wrap the whole expression."""
        return self._combine(expr)

    def _combine(self, node: Expr) -> Expr:
        if self.rng.random() < 0.25:
            return self.wrap(node)
        other = self.random_tree(int(self.rng.integers(1, 3)))
        op = self.pick(self.arithmetic)
        if self.rng.random() < 0.5:
            return Binary(op, node, other)
        return Binary(op, other, node)

    def delete_node(self, expr: Expr) -> Expr:
        """Replace an operation with one of its operands."""
        index, node = self._random_node(expr)
        if not node.children:
            if expr.size == 1:
                return self.leaf()
            index, node = 0, expr
        return replace_at(expr, index, self.pick(node.children))

    def swap_operands(self, expr: Expr) -> Expr:
        index, node = self._random_node(expr)
        if not isinstance(node, Binary):
            return self.change_node(expr)
        return replace_at(expr, index, rebuild(node, (node.right, node.left)))
