# Lexis

**Lexis searches your data for a short equation, then tries to prove it wrong.**

[See it work on the website](https://pizzalexis.vercel.app)

Give it the six planets Kepler knew in 1618. It returns `period = 364.8 * distance^(3/2)`, which predicts
the length of Neptune's year to within 0.06%. Neptune was found 228 years later.

![A search on Kepler's planets in the Lexis workbench](docs/demo.gif)

Everything runs on your own computer. There is no account, server, or telemetry.

## Quick start

You need Python 3.12 or newer.

```sh
pip install git+https://github.com/pizzaparth/lexis
lexis examples                              # copies the example data into ./examples
lexis discover examples/kepler_1618.toml    # finds Kepler's third law in about 10 seconds
lexis ui                                    # or do it all in the browser
```

On your own table:

```sh
lexis discover data.csv --target y          # one equation for column y
lexis ode data.csv --time t                 # a system of differential equations
lexis report <run>                          # a single HTML file you can send to someone
```

Put units in the column headers, such as `mass [kg]`, and Lexis uses them to rule out impossible equations.

## What it does

- **Finds equations** with a genetic search over expression trees, written from scratch on NumPy.
- **Finds differential equations** in time series with sparse regression, then simulates them to check them.
- **Uses units.** Equations that add metres to seconds are repaired or rejected during the search.
- **Holds data back.** The chosen equation meets one fifth of the rows once, at the very end.
- **Gives a verdict** of supported, tentative, or unsupported, and lists the checks behind it.
- **Repeats exactly.** Each run stores its settings, seed, and data hash. `lexis rerun` checks the result.

## Results

The benchmark covers 25 laws of physics and 5 systems of differential equations, with 3 seeds each and 200
rows per law. A law counts as recovered only if the equation is the law itself, in any algebraic form. A
close fit does not count.

| Recovered | No noise | 1% noise | 5% noise | 10% noise |
|---|---|---|---|---|
| 25 laws of physics | 91% | 84% | 80% | 77% |
| 5 systems of differential equations | 100% | 100% | 87% | 67% |

- **Units and constant fitting matter.** Without noise, the full search recovers the law in 68 of 75 runs.
  That falls to 57 when units are ignored, and to 53 when constants are not fitted.
- **Random numbers stay random.** On 40 tables of pure noise, Lexis labelled all 40 results unsupported.
- **"Supported" can still be wrong.** Of 272 law results with that verdict, 249 were the true law. The other
  23 fit the data in another form. With noise, for example, Lexis often finds `m_0/cos(v/c)` for relativistic
  mass, which is almost equal to the true law at low speed.
- **Some laws are hard.** Two-beam interference, relativistic velocity addition, and the distance between two
  points are missed in most runs.

[Every law and every miss](benchmarks/results/README.md) is in the repository.

## Real data

**Kepler, 1618.** Lexis fits six planets and is tested on eight orbits measured later, from Vesta to Eris.
All eight predictions are within 0.12%. NASA's values for Uranus and Neptune are the stronger test, because
JPL computes the periods of comets and dwarf planets from their fitted orbits.

**Lynx and hare, 1900 to 1920.** From 21 yearly pelt counts, Lexis recovers the predator and prey equations
of Lotka and Volterra, and they follow the eight held-out years. The example allows only growth, decay, and
one interaction term. With so few rows, treat it as a demonstration and not as evidence about lynxes.

Sources and licences are in the header of each file in [`src/lexis/examples`](src/lexis/examples).

## Design notes

**No protected operators.** Many symbolic regression tools define `x / 0` as 1 to keep the search going. The
equation they print is then not the one they scored. Lexis rejects the candidate and records why.

**Units repair candidates.** Most random edits break units, so rejecting them wastes most of the search.
Lexis multiplies the broken part by a product of variables with exactly the missing units.

**Scale, but never shift.** A scale factor can be put back into the equation exactly. Centring the data
would add terms that are not in the law, and it has no meaning in terms of units.

**Budgets can be counted.** Results do not depend on the number of processor cores or their timing. A run
that stops on the clock records how far it got, so it can still be repeated.

**The verdict is separate from the search.** The search proposes and never judges its own output.

More detail:

- [How the search works](docs/search.md)
- [How verdicts are decided](docs/verdicts.md)
- [How to add functions, terms, and constraints](docs/extending.md)

## Limitations

- An equation that passes every check is a candidate. Other equations may fit the same data equally well.
- The search is random. It gets much harder with more than about five inputs, above all without units.
- Exponents come from a fixed list of simple fractions, so an exponent such as 1.98 cannot be found.
- Differential equations need regular sampling and little noise. Partial differential equations are not
  supported.

## Development

```sh
make setup     # create .venv and install everything
make check     # Ruff, mypy in strict mode, and the tests
make bench     # repeat every benchmark, about 1.5 hours
make web       # rebuild the workbench (needs Node)
```

| Folder | Contents |
|---|---|
| `src/lexis` | The library, command line, and local server |
| `tests` | Unit, property, and end-to-end tests |
| `benchmarks` | Benchmark runner and committed results |
| `web/workbench` | The local interface, in React and TypeScript |
| `web/landing` | The public website |

The plan and the reasons behind it are in [dev.md](dev.md).

## Licence

[MIT](LICENSE)
