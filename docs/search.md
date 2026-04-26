# How the search works

Lexis looks for an expression `f` such that `y ≈ f(x)`, and prefers short ones. This page explains the
choices behind the search. The code is in `src/lexis/search` and `src/lexis/expr`.

## Expressions

There are five kinds of node: constants, variables, functions of one argument, the four arithmetic
operators, and powers with a fixed rational exponent. Trees are immutable, so parts of one tree can be
reused in another without copying.

Exponents are not fitted. Mutation picks them from a short list (2, 3, 4, 1/2, 3/2, and so on). This
gives up laws with an exponent such as 1.98. In return, `x^2` cannot drift to `x^1.98` to absorb noise,
and units stay exact.

**No protected operators.** Many genetic programming systems define `x / 0` as 1 to keep going. The
equation they print is then not the one they scored. In Lexis, an expression that divides by zero
anywhere on the data is rejected, and the reason is recorded.

## Canonical form

Every candidate is rewritten as a sum of products of powers with a fixed order of terms. `y*x` and `x*y`
become one candidate, like terms are collected, and redundant constants merge. This removes duplicates
and stops the fitter from tuning two constants that do the work of one.

## Fitting constants

Evolution proposes the structure. Levenberg-Marquardt fits the constants, with exact derivatives from
forward-mode differentiation. Each constant occurs once in a tree, so the two sides of an operator never
share a derivative. That makes the forward pass a simple merge.

## Evolution

- Eight islands evolve separately. After each epoch they exchange a few members.
- Parents win a tournament of five. The price put on complexity is drawn at random for each tournament,
  so rough short equations and accurate long ones both survive.
- A child replaces the oldest member and not the worst. This prevents one good early candidate from
  taking over.
- An archive keeps the most accurate candidate at each level of complexity.

## Units

With units on, a candidate that adds metres to seconds is wrong before it is evaluated. Most random
changes break units, so throwing these candidates away wastes most of the search. Lexis repairs them: it
finds the smallest broken part and multiplies it by a product of variables with exactly the missing
units. `n0*exp(-x)` can become `n0*exp(-m*g*x/(k*T))` in one step.

The products come from a table, built once per run, that maps each dimension to the products of variables
that have it. Short products are more likely to be picked.

## Determinism

Each island owns a random generator derived from the seed. Islands advance in lockstep, so the number of
worker processes and their timing have no effect. A run that ends on the clock records how many epochs it
completed, and `lexis rerun` repeats exactly that many.

## Limits

- The search is random and can miss a law, above all with six or more variables and no units.
- A function inside another function, such as `sin(exp(x))`, is never tried.
- There are no conditionals, and exponents cannot depend on data. Write `a^b` as `exp(b*log(a))`.
