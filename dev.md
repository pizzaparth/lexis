# Lexis development plan

Lexis takes a table of measurements and searches for a short equation that explains it. It then tries to prove that equation wrong: on held-out data, on units, on resampled data, and against shuffled noise.

This file is the working plan. `Lexis.md` holds the original requirements. Where the two disagree on scope, this file wins.

## Status

| Phase | Deliverable | State |
|---|---|---|
| 0 | Project skeleton and local checks | Not started |
| 1 | Data ingestion and synthetic generator | Not started |
| 2 | Expression trees and safe evaluator | Not started |
| 3 | Symbolic regression and Pareto front | Not started |
| 4 | Units and physics constraints | Not started |
| 5 | Sparse regression and ODE discovery | Not started |
| 6 | Statistical validation and reports | Not started |
| 7 | Local workbench (web UI) | Not started |
| 8 | Benchmarks and real-data case studies | Not started |
| 9 | Landing page, README, release | Not started |

States: Not started, In progress, Done. A phase is Done only when every box in its section is ticked and its exit test passes.

## Decisions

### Interface

Lexis has three surfaces over one Python library:

1. **CLI.** The main interface. Everything Lexis can do is available here.
2. **Local workbench.** `lexis ui` starts a server on `127.0.0.1` and opens a browser. The user loads a CSV, sets units, starts a run, and watches the Pareto front fill in.
3. **Landing page.** A static React site that explains the project and shows real results. It runs no discovery code and has no playground. To use Lexis, the visitor installs it.

All computation happens on the user's machine. There is no hosted backend, account, or telemetry.

### Stack

| Part | Choice | Reason |
|---|---|---|
| Language | Python 3.12+ | The scientific tools are here, and so are the likely users |
| Numerics | NumPy, SciPy | Vectorised evaluation, least squares, ODE solvers |
| Tables | pandas | CSV and TSV parsing with sane missing-value handling |
| Symbolic output | SymPy | Final simplification and LaTeX export only, because it is too slow for the search loop |
| Unit parsing | Pint | Parses strings such as `m/s^2`; dimension propagation is our own code |
| CLI | Typer, Rich | Typed commands and a readable live display |
| Local server | FastAPI, Uvicorn | Small API, with server-sent events for live progress |
| Web | React, TypeScript, Vite | Used for both the landing page and the workbench |
| Equations on screen | KaTeX | Fast and works offline |
| Charts | Hand-written SVG with `d3-scale` | Four chart types do not justify a chart library |
| Report plots | Matplotlib | Static SVG embedded in a single HTML file |
| Tests | pytest, Hypothesis | Property tests suit expression trees |
| Lint and types | Ruff, mypy (strict on the core) | Quick to run locally |
| Packaging | `pyproject.toml`, Hatchling | Standard `pip install` |

The search engine, expression evaluator, sparse regression, and dimensional analysis are written from scratch. Wrapping PySR or PySINDy would remove the part of the project worth showing.

### Left out on purpose

- **CI.** Not now. `make check` runs lint, types, and tests locally.
- **Browser playground.** Everything starts locally.
- **Database.** A run is a folder of plain files.
- **Custom language.** Experiments are TOML files, which Python can already parse.
- **PDE discovery.** Listed as a stretch goal and not needed for release.
- **Plugin system.** Operators, scorers, and constraints are registered through plain Python registries.
- **Rust or C++ core.** Reconsider only if profiling shows that NumPy misses the speed target.

## How it works

```
CSV + experiment.toml
        |
   data: clean, split, scale
        |
        +--> search:  genetic programming over expression trees
        +--> sparse:  STLSQ over a term library (static data or ODEs)
        |
   constraints: units, positivity, bounds, symmetry, monotonicity
        |
   validate: held-out error, bootstrap, residual tests, null test
        |
   runs/<id>/: config, seed, data hash, candidates, report.html
```

Generation never judges its own output. `search` and `sparse` propose candidates; `constraints` and `validate` score them.

### Repository layout

```
src/lexis/
  data/          loading, cleaning, splits, scaling, synthetic generators
  expr/          nodes, operators, evaluator, simplifier, parser, export
  search/        population, variation, constant fitting, Pareto archive
  sparse/        term library, STLSQ, derivative estimation
  physics/       dimensions, unit propagation, constraints
  validate/      metrics, bootstrap, residual tests, null test, verdicts
  dynamics/      ODE simulation and trajectory comparison
  runs/          config schema, run folders, reproducibility
  report/        HTML report and plots
  server/        FastAPI app and the built workbench files
  cli.py
tests/
benchmarks/      equation suite, runner, committed results
examples/        datasets with provenance, ready-to-run TOML files
web/
  landing/       public site
  workbench/     local UI, built into src/lexis/server/static
```

### CLI

```
lexis discover data.csv --target T          # find an equation
lexis discover experiment.toml              # same, fully specified
lexis ode data.csv --time t                 # find a system of ODEs
lexis synth pendulum --noise 0.02 -o p.csv  # make a dataset
lexis runs                                  # list past runs
lexis show <run>                            # ranked candidates
lexis report <run>                          # write the HTML report
lexis rerun <run>                           # repeat a run and compare results
lexis ui                                    # start the local workbench
```

### Experiment file

```toml
[data]
path = "planets.csv"
target = "period"
split = "extrapolate"        # random | extrapolate | time

[units]
period = "year"
semi_major_axis = "AU"

[search]
operators = ["+", "-", "*", "/", "sqrt", "pow"]
max_complexity = 20
time_limit_s = 60
seed = 7

[constraints]
units = "infer"              # off | infer | strict
positive = ["period"]
```

### Technical choices worth explaining

**Evaluation.** Trees are immutable and compiled to postfix order. Each operation runs over the whole data column. Invalid results (division by zero, log of a negative number, overflow) mark the candidate as invalid with a reason. They are never replaced by a "protected" value, because protected operators produce equations that are not what they claim to be.

**Constants.** Evolution finds the structure. Levenberg-Marquardt fits the constants, using exact derivatives from forward-mode differentiation over the tree.

**Search.** Several populations evolve separately and exchange members at intervals. The archive keeps the best candidate at each complexity level. Duplicates are removed by canonical form first, then by a numerical fingerprint at fixed probe points.

**Scaling.** Variables are divided by a scale factor and never shifted. A pure scale factor can be substituted back exactly and does not break dimensional analysis.

**Units.** Dimensions are vectors of rational exponents. In `infer` mode a fitted constant may carry units, and the report states which units it needs. In `strict` mode only declared constants may carry units. Both modes reject expressions such as `length + time` and `sin(length)`.

**Data splits.** Training data fits constants, validation data ranks candidates, and test data is read once at the end. The `extrapolate` split holds out the edge of the input range, which is where curve fits usually fail. ODE data is split by time or by trajectory, never by random rows.

**ODEs.** Derivatives come from finite differences, Savitzky-Golay, or smoothing splines. Discovered systems are integrated from the initial conditions and compared with the observed path, since a good derivative fit can still give a bad trajectory.

**Null test.** Lexis can shuffle the target and rerun the search with the same budget. If shuffled data yields an equally good equation, the result is reported as unsupported.

**Verdicts.** Each candidate is labelled *supported*, *tentative*, or *unsupported*, with the checks behind the label. The word "law" is never used for a result.

**Reproducibility.** Each run stores its config, seed, data hash, and package versions. A run limited by evaluation count is deterministic for a given seed. A run stopped by the clock is marked as not exactly repeatable.

## Phases

### Phase 0: Skeleton

- [ ] `pyproject.toml`, package layout, MIT licence, `.gitignore`
- [ ] `make setup`, `make check`, `make test`
- [ ] Ruff, mypy, and pytest configured
- [ ] `lexis --version` works after `pip install -e .`

**Exit test:** a fresh clone passes `make setup && make check`.

### Phase 1: Data

- [ ] CSV and TSV loading with clear errors for bad columns
- [ ] Missing, duplicate, and non-finite rows handled by an explicit policy, with counts reported
- [ ] Optional measurement-uncertainty column, used as fit weights
- [ ] Random, extrapolation, and time splits
- [ ] Reversible scaling
- [ ] Metadata: units, descriptions, source, licence
- [ ] Synthetic generator for static equations and ODE systems, with noise control
- [ ] `lexis synth`

**Exit test:** scaling round-trips within floating-point tolerance, and splits never overlap (property tests).

### Phase 2: Expressions

- [ ] Immutable nodes for constants, variables, unary, and binary operators
- [ ] Operator registry: `+ - * / pow sqrt exp log sin cos tanh`
- [ ] Vectorised postfix evaluator with invalid-value reasons
- [ ] Forward-mode derivatives with respect to constants
- [ ] Simplification and canonical form
- [ ] Complexity and description length
- [ ] Parser, plus export to text, LaTeX, SymPy, Python, and JSON

**Exit test:** simplification preserves values on random trees, derivatives match finite differences, and parse/print round-trips.

### Phase 3: Symbolic regression

- [ ] Random tree generation within depth and complexity limits
- [ ] Tournament selection, crossover, mutation, elitism
- [ ] Constant fitting with Levenberg-Marquardt
- [ ] Island populations across processes
- [ ] Duplicate removal
- [ ] Pareto archive of error against complexity
- [ ] Budgets by time, evaluations, and target error
- [ ] Seeded runs that repeat exactly
- [ ] `lexis discover` with a live Pareto table

**Exit test:** recovers at least 8 of 10 simple noiseless equations in under 60 seconds each on a laptop, and two runs with one seed match exactly.

### Phase 4: Physics constraints

- [ ] Dimension vectors and unit propagation
- [ ] `infer` and `strict` modes, with required constant units reported
- [ ] Dimension check used during search as well as at the end
- [ ] Positivity, bounds, symmetry, and monotonicity checks
- [ ] Known constants and parameter ranges
- [ ] Plausibility reported separately from fit
- [ ] Every active constraint listed in the output

**Exit test:** a set of dimensionally wrong expressions is fully rejected, a matching valid set is fully accepted, and the search effort saved by units is measured.

### Phase 5: Sparse regression and ODEs

- [ ] Term library: polynomials, trigonometric terms, custom terms
- [ ] Sequential thresholded least squares with ridge option
- [ ] Threshold chosen on validation data
- [ ] Three derivative estimators, with a noise-sensitivity comparison
- [ ] Coupled ODE discovery
- [ ] Trajectory simulation with divergence detection
- [ ] User-supplied invariants (such as energy) checked for drift
- [ ] Sparse and symbolic candidates ranked in one table
- [ ] `lexis ode`

**Exit test:** recovers the correct terms for a damped oscillator, Lotka-Volterra, and Lorenz from clean data. Lorenz is judged on terms and short-horizon error, because long trajectories diverge by nature.

### Phase 6: Validation and reports

- [ ] Metrics on held-out data: RMSE, MAE, R², normalised error
- [ ] Baselines: mean, linear, and polynomial
- [ ] Cross-validation
- [ ] Bootstrap intervals for constants and selection frequency for sparse terms
- [ ] Residual checks for trend, autocorrelation, and changing variance
- [ ] Shuffled-target null test
- [ ] Verdict rules, written down and tested
- [ ] Run folders and `lexis runs`, `show`, `rerun`
- [ ] Single-file HTML report with equation, plots, assumptions, and limitations

**Exit test:** the pipeline runs from CSV to report, and pure-noise datasets are almost never labelled *supported* (measured rate published in the benchmarks).

This phase completes the definition of done in `Lexis.md`.

### Phase 7: Local workbench

- [ ] FastAPI endpoints for datasets, runs, and reports, bound to `127.0.0.1`
- [ ] Runs execute in a separate process and can be cancelled
- [ ] Live progress through server-sent events
- [ ] New run screen: CSV preview, target, units, operators, budget
- [ ] Run screen: live Pareto front, selected equation, fit, and residuals
- [ ] ODE view: trajectories and phase portrait
- [ ] Run history and side-by-side comparison
- [ ] Empty, loading, and error states; keyboard access; light and dark themes
- [ ] Built files ship inside the Python package, so users do not need Node

**Exit test:** a new user can go from `lexis ui` to a finished report without reading the docs.

### Phase 8: Benchmarks and case studies

- [ ] 25 physics equations, with data generated by our own code
- [ ] Recovery rate at 0%, 1%, 5%, and 10% noise, over several seeds
- [ ] Recovery judged by symbolic equivalence as well as low error
- [ ] Ablations: units on and off, constant fitting on and off
- [ ] False-discovery rate on random data
- [ ] Case study: Kepler's third law from real planetary data
- [ ] Case study: lynx and hare populations, including where the model falls short
- [ ] Source and licence recorded for each real dataset
- [ ] `make bench` regenerates every published number

**Exit test:** results are committed with hardware, seeds, and versions. Failures are listed with the successes.

### Phase 9: Landing page and release

- [ ] React landing page in `web/landing`
- [ ] Hero replays the recorded log of a real run as candidates improve
- [ ] Sections: the problem, how it works, case studies, benchmarks, install
- [ ] Benchmark figures read from the committed results file
- [ ] Responsive, accessible, respects reduced motion, Lighthouse 95 or higher
- [ ] Deployed to GitHub Pages with a local `npm run deploy`
- [ ] README: one-line pitch, demo recording, quick start, results, design notes, limitations
- [ ] Short docs: how the search works, how verdicts are decided, how to add an operator
- [ ] Version 0.1.0 tagged, with a wheel attached to the GitHub release

**Exit test:** someone who has never seen the project can say what it does after 30 seconds on the page, and can install and run it in under 3 minutes.

### Stretch goals

- [ ] PDE discovery for the 1D heat and Burgers equations
- [ ] Optional comparison against PySR on the same benchmark
- [ ] PyPI release
- [ ] CI

## What makes this a strong resume project

A reviewer gives a repository about a minute, then perhaps ten more if it looks serious.

**In the first minute:** a clear pitch, a recording of a real discovery, one honest results table, and an install command that works.

**In the next ten:** a search engine written from scratch, property tests on the core, a small dependency list, readable modules, and design notes that explain the trade-offs.

**In an interview:** questions with real answers. Why not protected division? Why scale without centring? How do you know the equation is not a coincidence? Why does Lorenz fail on long horizons?

Resume lines get written after Phase 8, using measured numbers only.

## Working rules

1. Finish a phase before starting the next. Each phase leaves something that runs.
2. Tests land in the same commit as the code they cover.
3. Run `make check` before each push.
4. Use small commits with conventional messages, such as `feat(expr): add postfix evaluator`.
5. Tick boxes and update the status table in the commit that finishes the work.
6. Publish no number that `make bench` cannot reproduce.
7. Targets in this file are goals. If one is missed, record the real result and the reason.

## Risks

| Risk | Response |
|---|---|
| Python search is too slow | Cache subtrees, fit constants only for promising candidates, spread islands across cores, then profile |
| Noise ruins derivative estimates | Offer smoothing methods and report the sensitivity |
| Search overfits | Held-out selection, complexity limits, and the null test |
| Many equations fit equally well | Show the whole Pareto front and say so in the report |
| The UI takes over the project | The library and CLI are complete at Phase 6, before UI work starts |
