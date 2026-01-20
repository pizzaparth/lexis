"""Parse formulas such as `2*pi*sqrt(L/g)` into expression trees."""

from __future__ import annotations

import math
import re
from fractions import Fraction

from lexis.expr.nodes import FUNCTIONS, Binary, Const, Expr, Pow, Unary, Var
from lexis.expr.simplify import simplify

_TOKEN = re.compile(
    r"\s*(?:(?P<num>\d+\.?\d*(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?)"
    r"|(?P<name>[A-Za-z_]\w*)|(?P<op>\*\*|[-+*/^()]))"
)
_NAMED = {"pi": math.pi}


class ParseError(ValueError):
    """Raised when a formula cannot be read."""


def parse(text: str) -> Expr:
    """Parse a formula. `^` and `**` both mean power, and exponents must be numbers."""
    return _Parser(text).run()


class _Parser:
    def __init__(self, text: str) -> None:
        self.text = text
        self.tokens: list[tuple[str, str]] = []
        self.pos = 0
        at = 0
        stripped = text.rstrip()
        while at < len(stripped):
            match = _TOKEN.match(stripped, at)
            if match is None or match.lastgroup is None:
                raise ParseError(f"unexpected character {stripped[at:].strip()[0]!r} in {text!r}")
            self.tokens.append((match.lastgroup, match.group(match.lastgroup)))
            at = match.end()

    def run(self) -> Expr:
        out = self.sum()
        if self.pos != len(self.tokens):
            raise ParseError(f"unexpected {self.tokens[self.pos][1]!r} in {self.text!r}")
        return out

    def peek(self) -> str | None:
        if self.pos < len(self.tokens) and self.tokens[self.pos][0] == "op":
            return self.tokens[self.pos][1]
        return None

    def take(self) -> tuple[str, str]:
        if self.pos >= len(self.tokens):
            raise ParseError(f"formula ends too early: {self.text!r}")
        self.pos += 1
        return self.tokens[self.pos - 1]

    def expect(self, op: str) -> None:
        if self.peek() != op:
            raise ParseError(f"expected {op!r} in {self.text!r}")
        self.pos += 1

    def sum(self) -> Expr:
        out = self.product()
        while (op := self.peek()) in ("+", "-"):
            self.pos += 1
            out = Binary(str(op), out, self.product())
        return out

    def product(self) -> Expr:
        out = self.signed()
        while (op := self.peek()) in ("*", "/"):
            self.pos += 1
            out = Binary(str(op), out, self.signed())
        return out

    def signed(self) -> Expr:
        if self.peek() == "-":
            self.pos += 1
            inner = self.signed()
            return Const(-inner.value) if isinstance(inner, Const) else Const(-1.0) * inner
        if self.peek() == "+":
            self.pos += 1
            return self.signed()
        return self.power()

    def power(self) -> Expr:
        base = self.atom()
        if self.peek() not in ("^", "**"):
            return base
        self.pos += 1
        exponent = simplify(self.signed())
        if not isinstance(exponent, Const):
            raise ParseError("exponents must be numbers; write a^b as exp(b*log(a))")
        q = Fraction(exponent.value).limit_denominator(24)
        if abs(float(q) - exponent.value) > 1e-9:
            raise ParseError(f"exponent {exponent.value} is not a simple fraction")
        return Pow(base, q)

    def atom(self) -> Expr:
        kind, value = self.take()
        if kind == "num":
            return Const(float(value))
        if kind == "name":
            if self.peek() == "(" and (value in FUNCTIONS or value == "sqrt"):
                self.pos += 1
                arg = self.sum()
                self.expect(")")
                return Pow(arg, Fraction(1, 2)) if value == "sqrt" else Unary(value, arg)
            if value in FUNCTIONS or value == "sqrt":
                raise ParseError(f"{value} needs an argument in parentheses")
            if value in _NAMED:
                return Const(_NAMED[value])
            return Var(value)
        if value == "(":
            out = self.sum()
            self.expect(")")
            return out
        raise ParseError(f"unexpected {value!r} in {self.text!r}")
