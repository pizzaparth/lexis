# How verdicts are decided

A flexible search always finds something. The verdict says whether to take it seriously. The rules are in
`src/lexis/validate/verdict.py`.

- **Unsupported:** at least one critical check failed.
- **Tentative:** all critical checks passed, but another check failed.
- **Supported:** every check that could be run passed.

"Supported" does not mean proven. Different equations can fit the same data equally well inside the range
that was measured.

## Choosing one candidate

Candidates are ranked on validation rows, which the search does not use. Lexis takes the simplest
candidate whose error is within two standard errors of the best one. Errors are compared row by row, so
noise shared by both candidates cancels out.

- One standard error is the usual choice. In trials at 5% and 10% noise it often let spurious terms in,
  because the best of many candidates is partly lucky.
- A candidate with more than twice the best error is never taken. With few rows, the standard error itself
  is unreliable.
- If you state the measurement uncertainty, errors below it count as equal.
- With fewer than 40 rows left after the test split, five-fold cross-validation replaces the validation
  set.

## Checks for one equation

| Check | Critical | Passes when |
|---|---|---|
| Held-out data | yes | R² is at least 0.5 on rows that no earlier step used |
| Better than chance | yes | shuffled held-out values are predicted as well in at most 1% of shuffles |
| Units | yes | the equation is dimensionally consistent |
| Constraints | yes | every constraint you declared holds at sampled points |
| Shuffled-target search | yes | no search on shuffled data did as well (only with `--null-runs`) |
| Matches or beats simple fits | no | the error is at most 5% above the best of a mean, linear, or quadratic fit |
| Stable constants | no | every 95% bootstrap interval excludes zero |
| Clean residuals | no | no trend, autocorrelation, or changing spread at the 1% level, corrected for the number of tests |
| Best trade-off | no | the candidate is the one picked by the rule above |

## Checks for a system of ODEs

| Check | Critical | Passes when |
|---|---|---|
| Simulation stays finite | yes | the system can be integrated over the held-out window |
| Follows held-out data | yes | the simulated path stays close for at least 25% of the window |
| Units | yes | every equation is dimensionally consistent |
| Conserves (your invariant) | yes | the quantity changes by less than 5% along the simulated path |
| Follows it to the end | no | the path stays close for the whole window |
| Stable terms | no | every term is selected in at least 80% of resamples |
| Confirmed by another derivative method | no | a second way of estimating derivatives gives the same terms |

"Close" means that the error, averaged over the states, is below 40% of the spread of the data. For a
chaotic system the path must drift away in the end, even with the right equations.

## What the verdict does not cover

- Errors that affect all rows alike, such as a badly calibrated instrument.
- Inputs you did not measure.
- Behaviour outside the range of the data. Use `split = "extrapolate"` to test the edges.
- Repeated attempts. If you try ten settings and keep the best, the checks do not know about the other nine.
