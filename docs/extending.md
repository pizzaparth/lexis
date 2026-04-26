# Extending Lexis

## Add terms for sparse regression

No code is needed. List them in the experiment file:

```toml
[sparse]
degree = 2
functions = ["sin"]
terms = ["x*exp(-1*y)", "1/x"]
```

## Add a function

To add `atan`:

1. Append it to `FUNCTIONS` in `src/lexis/expr/nodes.py`. The parser, the search, and the settings read
   this list.
2. In `src/lexis/expr/evaluate.py`, add its NumPy function to `_NUMPY` and its derivative to
   `_derivative`. If it has a restricted domain, add the message for `_FAILURES`.
3. Check how it prints in `src/lexis/expr/printing.py`. Names that LaTeX does not know need an entry.
4. Add it to the list in `tests/strategies.py`. The property tests then compare its derivative with finite
   differences and check that it survives simplification, printing, and parsing.

## Add a constraint

1. Add a field to `Constraints` in `src/lexis/physics/constraints.py`, and describe it in `describe`.
   The description appears in reports.
2. Test it in `ConstraintChecker.violations`, which has the expression and sample points to work with.
3. Add a passing and a failing expression to `test_shape_constraints`.

The setting is then available under `[constraints]` in experiment files.

## Add a derivative estimator

Write a function from times and values to `Smoothed` in `src/lexis/dynamics/derivatives.py`, add it to
`ESTIMATORS`, and add its name to `Derivative` in `src/lexis/runs/config.py`. Every ODE report then
compares it with the others.

## Use the library from Python

```python
from lexis.data import load_table
from lexis.runs.config import Experiment
from lexis.runs.pipeline import discover

if __name__ == "__main__":  # the search starts worker processes
    data = load_table("data.csv", target="y")
    result = discover(data, Experiment(seed=1))
    print(result.best.expr, result.best.verdict)
```
