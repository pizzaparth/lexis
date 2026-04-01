"""Write expressions as text, Python, LaTeX, MathML, SymPy, and JSON."""

from __future__ import annotations

import re
from fractions import Fraction
from html import escape
from typing import Any

from lexis.expr.nodes import Binary, Const, Expr, Pow, Unary, Var

_SUM, _PRODUCT, _POWER, _ATOM = range(4)

_LOWER = (
    "alpha beta gamma delta epsilon eta theta kappa lambda mu nu xi pi rho sigma tau phi chi "
    "psi omega"
)
_UPPER = "Gamma Delta Theta Lambda Sigma Phi Psi Omega"
_GREEK_CHARS = {
    **dict(zip(_LOWER.split(), "αβγδεηθκλμνξπρστφχψω", strict=True)),
    **dict(zip(_UPPER.split(), "ΓΔΘΛΣΦΨΩ", strict=True)),
}
GREEK = frozenset(_GREEK_CHARS)


def format_number(value: float, digits: int | None = None) -> str:
    """Shortest text that reads back exactly, or `digits` significant figures."""
    if digits is None:
        text = repr(float(value))
        return text[:-2] if text.endswith(".0") else text
    return f"{value:.{digits}g}"


def to_text(expr: Expr, digits: int | None = None) -> str:
    """Plain text that `parse` can read back."""
    return _text(expr, digits, "^")[0]


def to_python(expr: Expr) -> str:
    """A NumPy expression, usable after `import numpy as np`."""
    return re.sub(r"\b(exp|log|sin|cos|tanh|sqrt)\(", r"np.\1(", _text(expr, None, "**")[0])


def _text(expr: Expr, digits: int | None, caret: str) -> tuple[str, int]:
    if isinstance(expr, Const):
        text = format_number(expr.value, digits)
        return text, _SUM if text.startswith("-") else _ATOM
    if isinstance(expr, Var):
        return expr.name, _ATOM
    if isinstance(expr, Unary):
        return f"{expr.op}({_text(expr.arg, digits, caret)[0]})", _ATOM
    if isinstance(expr, Pow):
        inner, level = _text(expr.base, digits, caret)
        if expr.exponent == Fraction(1, 2):
            return f"sqrt({inner})", _ATOM
        q = str(expr.exponent)
        q = f"({q})" if expr.exponent.denominator != 1 or expr.exponent < 0 else q
        return f"{_wrap(inner, level, _ATOM)}{caret}{q}", _POWER
    assert isinstance(expr, Binary)
    left, left_level = _text(expr.left, digits, caret)
    right, right_level = _text(expr.right, digits, caret)
    if expr.op in "+-":
        if isinstance(expr.left, Const):
            left_level = _ATOM
        need = _SUM if expr.op == "+" and not right.startswith("-") else _PRODUCT
        # Keep a - (b + c) and a + (b + c) distinct so that parsing restores the same tree.
        need = _PRODUCT if isinstance(expr.right, Binary) else need
        return f"{left} {expr.op} {_wrap(right, right_level, need)}", _SUM
    # A leading sign needs no brackets here, but does if this product is then an operand.
    signed = isinstance(expr.left, Const) or (
        isinstance(expr.left, Binary) and expr.left.op in "*/"
    )
    left = left if signed else _wrap(left, left_level, _PRODUCT)
    level = _SUM if left.startswith("-") else _PRODUCT
    return f"{left}{expr.op}{_wrap(right, right_level, _POWER)}", level


def _wrap(text: str, level: int, need: int) -> str:
    return text if level >= need else f"({text})"


def to_latex(expr: Expr, digits: int | None = 4) -> str:
    """LaTeX for display."""
    return _latex(expr, digits)[0]


def latex_name(name: str) -> str:
    base, _, sub = name.partition("_")
    if base in GREEK:
        head = rf"\{base}"
    elif len(base) == 1:
        head = base
    else:
        head = rf"\mathrm{{{base}}}"
    if not sub:
        return head
    sub = sub.replace("_", r"\,")
    body = rf"\{sub}" if sub in GREEK else (sub if len(sub) == 1 else rf"\mathrm{{{sub}}}")
    return f"{head}_{{{body}}}"


def _latex_number(value: float, digits: int | None) -> str:
    text = format_number(value, digits)
    if "e" in text:
        mantissa, exponent = text.split("e")
        power = f"10^{{{int(exponent)}}}"
        return power if mantissa == "1" else rf"{mantissa} \times {power}"
    return text


def _latex(expr: Expr, digits: int | None) -> tuple[str, int]:
    if isinstance(expr, Const):
        text = _latex_number(expr.value, digits)
        return text, _SUM if text.startswith("-") else _ATOM
    if isinstance(expr, Var):
        return latex_name(expr.name), _ATOM
    if isinstance(expr, Unary):
        inner = _latex(expr.arg, digits)[0]
        if expr.op == "exp" and expr.arg.size <= 6 and r"\frac" not in inner:
            return f"e^{{{inner}}}", _POWER
        name = r"\ln" if expr.op == "log" else rf"\{expr.op}"
        return rf"{name}\left({inner}\right)", _ATOM
    if isinstance(expr, Pow):
        inner, level = _latex(expr.base, digits)
        if expr.exponent == Fraction(1, 2):
            return rf"\sqrt{{{inner}}}", _ATOM
        q = expr.exponent
        power = str(q.numerator) if q.denominator == 1 else f"{q.numerator}/{q.denominator}"
        return f"{_paren(inner, level, _ATOM)}^{{{power}}}", _POWER
    assert isinstance(expr, Binary)
    left, left_level = _latex(expr.left, digits)
    right, right_level = _latex(expr.right, digits)
    if expr.op in "+-":
        need = _PRODUCT if expr.op == "-" or right.startswith("-") else _SUM
        return f"{left} {expr.op} {_paren(right, right_level, need)}", _SUM
    if expr.op == "/":
        return rf"\frac{{{left}}}{{{right}}}", _ATOM
    if left == "-1":
        return f"-{_paren(right, right_level, _PRODUCT)}", _SUM
    left = left if isinstance(expr.left, Const) else _paren(left, left_level, _PRODUCT)
    right = _paren(right, right_level, _PRODUCT)
    joiner = r" \times " if right[0].isdigit() else r"\,"
    return f"{left}{joiner}{right}", _PRODUCT


def _paren(text: str, level: int, need: int) -> str:
    return text if level >= need else rf"\left({text}\right)"


def to_mathml(expr: Expr, digits: int | None = 4, lhs: str | None = None) -> str:
    """Presentation MathML, which browsers render without any library."""
    body = _mathml(expr, digits)[0]
    if lhs is not None:
        body = f"<mrow>{mathml_name(lhs)}<mo>=</mo>{body}</mrow>"
    return f'<math display="block">{body}</math>'


def mathml_name(name: str) -> str:
    if name.startswith("d") and name.endswith("/dt"):
        top = f"<mrow><mi>d</mi>{mathml_name(name[1:-3])}</mrow>"
        return f"<mfrac>{top}<mrow><mi>d</mi><mi>t</mi></mrow></mfrac>"
    base, _, sub = name.partition("_")
    head = f"<mi>{escape(_GREEK_CHARS.get(base, base))}</mi>"
    if not sub:
        return head
    return f"<msub>{head}<mi>{escape(_GREEK_CHARS.get(sub, sub.replace('_', ' ')))}</mi></msub>"


def _mathml(expr: Expr, digits: int | None) -> tuple[str, int]:
    if isinstance(expr, Const):
        text = format_number(abs(expr.value), digits)
        if "e" in text:
            mantissa, exponent = text.split("e")
            body = (
                f"<mn>{mantissa}</mn><mo>×</mo>"
                f"<msup><mn>10</mn><mn>{str(int(exponent)).replace('-', '−')}</mn></msup>"
            )
        else:
            body = f"<mn>{text}</mn>"
        if expr.value < 0:
            return f"<mrow><mo>−</mo>{body}</mrow>", _SUM
        return f"<mrow>{body}</mrow>", _ATOM
    if isinstance(expr, Var):
        return mathml_name(expr.name), _ATOM
    if isinstance(expr, Unary):
        inner = _mathml(expr.arg, digits)[0]
        if expr.op == "exp":
            return f"<msup><mi>e</mi>{inner}</msup>", _POWER
        name = "ln" if expr.op == "log" else expr.op
        return f"<mrow><mi>{name}</mi><mo>(</mo>{inner}<mo>)</mo></mrow>", _ATOM
    if isinstance(expr, Pow):
        inner, level = _mathml(expr.base, digits)
        if expr.exponent == Fraction(1, 2):
            return f"<msqrt>{inner}</msqrt>", _ATOM
        return (
            f"<msup>{_fence(inner, level, _ATOM)}<mn>{expr.exponent}</mn></msup>",
            _POWER,
        )
    assert isinstance(expr, Binary)
    left, left_level = _mathml(expr.left, digits)
    right, right_level = _mathml(expr.right, digits)
    if expr.op in "+-":
        need = _PRODUCT if expr.op == "-" else _SUM
        sign = "−" if expr.op == "-" else "+"
        return f"<mrow>{left}<mo>{sign}</mo>{_fence(right, right_level, need)}</mrow>", _SUM
    if expr.op == "/":
        return f"<mfrac>{left}{right}</mfrac>", _ATOM
    left = left if isinstance(expr.left, Const) else _fence(left, left_level, _PRODUCT)
    gap = "<mspace width='0.17em'/>"
    return f"<mrow>{left}{gap}{_fence(right, right_level, _PRODUCT)}</mrow>", _PRODUCT


def _fence(text: str, level: int, need: int) -> str:
    return text if level >= need else f"<mrow><mo>(</mo>{text}<mo>)</mo></mrow>"


def to_sympy(expr: Expr) -> Any:
    """SymPy expression with real symbols. Imported on demand because SymPy is slow to load."""
    import sympy as sp

    if isinstance(expr, Const):
        return sp.Float(expr.value)
    if isinstance(expr, Var):
        return sp.Symbol(expr.name, real=True)
    if isinstance(expr, Unary):
        return getattr(sp, expr.op)(to_sympy(expr.arg))
    if isinstance(expr, Pow):
        return to_sympy(expr.base) ** sp.Rational(
            expr.exponent.numerator, expr.exponent.denominator
        )
    assert isinstance(expr, Binary)
    left, right = to_sympy(expr.left), to_sympy(expr.right)
    return {"+": left + right, "-": left - right, "*": left * right}.get(expr.op) or left / right


def to_json(expr: Expr) -> Any:
    """Nested lists: numbers, names, and `[op, args...]`."""
    if isinstance(expr, Const):
        return expr.value
    if isinstance(expr, Var):
        return expr.name
    if isinstance(expr, Pow):
        return ["^", to_json(expr.base), str(expr.exponent)]
    if isinstance(expr, Unary):
        return [expr.op, to_json(expr.arg)]
    assert isinstance(expr, Binary)
    return [expr.op, to_json(expr.left), to_json(expr.right)]


def from_json(data: Any) -> Expr:
    if isinstance(data, int | float):
        return Const(data)
    if isinstance(data, str):
        return Var(data)
    op, *args = data
    if op == "^":
        return Pow(from_json(args[0]), Fraction(args[1]))
    if len(args) == 1:
        return Unary(op, from_json(args[0]))
    return Binary(op, from_json(args[0]), from_json(args[1]))
