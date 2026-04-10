"""Command-line interface."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any

import typer
from rich.console import Console
from rich.live import Live
from rich.table import Table

from lexis import __version__

if TYPE_CHECKING:
    from lexis.runs.config import Experiment
    from lexis.runs.store import Run

app = typer.Typer(no_args_is_help=True, add_completion=False, rich_markup_mode=None)
console = Console(highlight=False)
errors = Console(stderr=True, highlight=False)

_COLOURS = {"supported": "green", "tentative": "yellow", "unsupported": "red"}


def _version(show: bool) -> None:
    if show:
        typer.echo(f"lexis {__version__}")
        raise typer.Exit


@app.callback()
def root(
    version: bool = typer.Option(
        False, "--version", callback=_version, is_eager=True, help="Show the version and exit."
    ),
) -> None:
    """Find short equations in data, then try to prove them wrong."""


@contextmanager
def _friendly() -> Iterator[None]:
    """Show expected problems as one line instead of a traceback."""
    from lexis.data.table import DataError
    from lexis.expr import ParseError
    from lexis.physics import UnitError
    from lexis.runs.config import ConfigError
    from lexis.runs.store import RunError

    try:
        yield
    except (DataError, UnitError, ConfigError, RunError, ParseError) as problem:
        errors.print(f"[red]Error:[/red] {problem}")
        raise typer.Exit(1) from None
    except KeyboardInterrupt:
        errors.print("Stopped.")
        raise typer.Exit(130) from None


def _pairs(items: list[str], what: str) -> dict[str, str]:
    from lexis.runs.config import ConfigError

    out = {}
    for item in items:
        name, sep, value = item.partition("=")
        if not sep or not name.strip():
            raise ConfigError(f"{what} must look like name=value, not {item!r}")
        out[name.strip()] = value.strip()
    return out


@app.command()
def discover(
    source: Annotated[Path, typer.Argument(help="A CSV or TSV file, or an experiment in TOML.")],
    target: Annotated[str | None, typer.Option("--target", "-y", help="Column to explain.")] = None,
    inputs: Annotated[
        str | None, typer.Option("--inputs", "-x", help="Comma-separated input columns.")
    ] = None,
    time: Annotated[float, typer.Option("--time", "-t", help="Search time in seconds.")] = 30.0,
    seed: Annotated[int, typer.Option(help="Random seed.")] = 0,
    split: Annotated[str, typer.Option(help="random, extrapolate, or time.")] = "random",
    units: Annotated[
        str, typer.Option(help="off, infer, or strict. Read from headers such as `mass [kg]`.")
    ] = "auto",
    unit: Annotated[list[str] | None, typer.Option(help="Set a unit: --unit mass=kg.")] = None,
    operators: Annotated[
        str | None, typer.Option(help="Comma-separated, such as +,-,*,/,sqrt,exp.")
    ] = None,
    null_runs: Annotated[
        int, typer.Option(help="Also search this many shuffled copies of the data.")
    ] = 0,
) -> None:
    """Find an equation for one column of a table."""
    with _friendly():
        from lexis.runs.config import experiment_from, load_experiment

        if source.suffix.lower() == ".toml":
            experiment = load_experiment(source)
        else:
            from lexis.data.table import DataError, read_frame

            frame, header_units = read_frame(source)
            if target is None:
                raise DataError(f"choose a target with --target: {', '.join(frame.columns)}")
            given = {**header_units, **_pairs(unit or [], "a unit")}
            columns = inputs.split(",") if inputs else None
            relevant = [*(columns or [c for c in frame.columns if c in given]), target]
            mode = units
            if units == "auto":
                numeric = columns or [
                    c for c in frame.select_dtypes("number").columns if c != target
                ]
                mode = "infer" if given and all(c in given for c in [*numeric, target]) else "off"
            search: dict[str, Any] = {"time_limit_s": time}
            if operators:
                search["operators"] = operators.split(",")
            experiment = experiment_from(
                {
                    "name": source.stem,
                    "seed": seed,
                    "unit_mode": mode,
                    "units": {k: v for k, v in given.items() if k in relevant or units != "auto"},
                    "data": {
                        "path": str(source.resolve()),
                        "target": target,
                        "inputs": columns,
                        "split": split,
                    },
                    "search": search,
                    "validate": {"null_runs": null_runs},
                }
            )
        _run(experiment)


@app.command()
def ode(
    source: Annotated[Path, typer.Argument(help="A CSV or TSV file with one row per time.")],
    time: Annotated[str, typer.Option("--time", help="Name of the time column.")] = "t",
    states: Annotated[
        str | None, typer.Option(help="Comma-separated state columns. Default: all others.")
    ] = None,
    degree: Annotated[int, typer.Option(help="Highest power in the term library.")] = 2,
    functions: Annotated[str, typer.Option(help="Extra functions, such as sin,cos.")] = "",
    derivative: Annotated[str, typer.Option(help="spline, savgol, or finite.")] = "spline",
    invariant: Annotated[
        list[str] | None, typer.Option(help="Quantity that must stay constant.")
    ] = None,
    symbolic: Annotated[
        bool, typer.Option("--symbolic", help="Also run the symbolic search on each derivative.")
    ] = False,
    seed: Annotated[int, typer.Option(help="Random seed.")] = 0,
) -> None:
    """Find a system of differential equations for a time series."""
    with _friendly():
        from lexis.runs.config import experiment_from

        _run(
            experiment_from(
                {
                    "name": source.stem,
                    "kind": "ode",
                    "seed": seed,
                    "methods": ["sparse", "symbolic"] if symbolic else ["sparse"],
                    "data": {"path": str(source.resolve())},
                    "sparse": {
                        "degree": degree,
                        "functions": [f for f in functions.split(",") if f],
                    },
                    "ode": {
                        "time": time,
                        "states": states.split(",") if states else None,
                        "derivative": derivative,
                        "invariants": invariant or [],
                    },
                }
            )
        )


@app.command()
def synth(
    name: Annotated[str | None, typer.Argument(help="Name of an equation or system.")] = None,
    out: Annotated[Path | None, typer.Option("--out", "-o", help="CSV file to write.")] = None,
    rows: Annotated[int, typer.Option("--rows", "-n", help="Number of rows.")] = 200,
    noise: Annotated[float, typer.Option(help="Noise relative to the spread.")] = 0.0,
    seed: Annotated[int, typer.Option(help="Random seed.")] = 0,
) -> None:
    """Make a dataset from a known law. Without a name, list what is available."""
    import pandas as pd

    from lexis.data.library import EQUATIONS, SYSTEMS

    if name is None:
        table = Table("Name", "Law", "Kind", box=None, pad_edge=False)
        for eq in EQUATIONS.values():
            table.add_row(eq.name, f"{eq.target} = {eq.formula}", "equation")
        for system in SYSTEMS.values():
            table.add_row(system.name, system.title, "ODE system")
        console.print(table)
        return
    if name in EQUATIONS:
        eq = EQUATIONS[name]
        data = eq.sample(rows, noise, seed)
        frame = pd.DataFrame({f"{k} [{eq.units[k]}]": v for k, v in data.columns.items()})
        hint = f"lexis discover {{path}} --target {eq.target}"
    elif name in SYSTEMS:
        frame = pd.DataFrame(SYSTEMS[name].sample(rows, noise, seed))
        hint = "lexis ode {path}"
    else:
        errors.print(f"[red]Error:[/red] no law named {name!r}; run `lexis synth` to list them")
        raise typer.Exit(1)
    path = out or Path(f"{name}.csv")
    frame.to_csv(path, index=False)
    console.print(f"Wrote {len(frame)} rows to {path}")
    console.print(f"Next: {hint.format(path=path)}")


@app.command()
def examples(
    folder: Annotated[Path, typer.Argument(help="Folder to create.")] = Path("examples"),
) -> None:
    """Copy the example datasets and experiments into a folder."""
    from importlib.resources import files

    folder.mkdir(parents=True, exist_ok=True)
    for item in sorted(files("lexis.examples").iterdir(), key=lambda f: f.name):
        if item.name.endswith((".csv", ".toml")):
            (folder / item.name).write_text(item.read_text())
            console.print(f"Wrote {folder / item.name}")
    console.print(f"Next: lexis discover {folder}/kepler_1618.toml")


@app.command()
def runs() -> None:
    """List past runs, newest first."""
    from lexis.runs.store import list_runs

    found = list_runs()
    if not found:
        console.print("No runs yet. Start one with `lexis discover data.csv --target y`.")
        return
    table = Table("Run", "Status", "Verdict", "Result", box=None, pad_edge=False)
    for run in found:
        result = run.result
        verdict, text = "", ""
        if result is not None:
            verdict, text = _headline(result)
        table.add_row(run.id, run.status, _coloured(verdict), text)
    console.print(table)


@app.command()
def show(run: Annotated[str, typer.Argument(help="Run id, prefix, or `last`.")] = "last") -> None:
    """Show the ranked candidates and checks of a run."""
    with _friendly():
        from lexis.runs.store import Run, RunError

        found = Run.open(run)
        result = found.result
        if result is None:
            raise RunError(f"run {found.id} is {found.status} and has no result")
        _print_result(found, result)


@app.command()
def report(
    run: Annotated[str, typer.Argument(help="Run id, prefix, or `last`.")] = "last",
    out: Annotated[Path | None, typer.Option("--out", "-o", help="Where to write it.")] = None,
) -> None:
    """Write a single-file HTML report."""
    with _friendly():
        from lexis.report.html import render
        from lexis.runs.store import Run, RunError

        found = Run.open(run)
        result = found.result
        if result is None:
            raise RunError(f"run {found.id} is {found.status} and has no result")
        path = out or found.folder / "report.html"
        path.write_text(render(found.experiment.name, result, found.read("config.json")))
        console.print(f"Wrote {path}")


@app.command()
def rerun(run: Annotated[str, typer.Argument(help="Run id, prefix, or `last`.")] = "last") -> None:
    """Repeat a run exactly and check that the result is the same."""
    with _friendly():
        from lexis.runs.execute import repeat
        from lexis.runs.store import Run, RunError

        first = Run.open(run)
        before = first.result
        if before is None:
            raise RunError(f"run {first.id} is {first.status} and has no result")
        again = _run(repeat(first))
        after = again.result
        assert after is not None
        same = _headline(before)[1] == _headline(after)[1]
        if before["data_sha256"] != after["data_sha256"]:
            console.print("[red]The data has changed since the first run.[/red]")
        elif same:
            console.print(f"[green]Same result as {first.id}.[/green]")
        else:
            console.print(f"[red]Different result from {first.id}.[/red]")
            if before["environment"] != after["environment"]:
                console.print("Package versions differ between the two runs.")
        raise typer.Exit(0 if same else 1)


@app.command()
def ui(
    port: Annotated[int, typer.Option(help="Port to listen on.")] = 8420,
    browser: Annotated[bool, typer.Option(help="Open a browser window.")] = True,
) -> None:
    """Start the local workbench."""
    from lexis.server.app import serve

    serve(port, browser)


@app.command(hidden=True)
def execute(run: str) -> None:
    """Execute a run folder created by the workbench."""
    from lexis.runs.execute import execute as run_experiment
    from lexis.runs.store import Run

    with _friendly():
        found = Run.open(run)
        run_experiment(found.experiment, run=found)


def _run(experiment: Experiment) -> Run:
    """Execute with a live table, then print the result."""
    from lexis.runs.execute import execute as run_experiment

    if experiment.kind == "static" and experiment.unit_mode == "off":
        console.print("Units are off. Add them to the headers, such as `mass [kg]`, to use them.")
    with Live(console=console, refresh_per_second=8, transient=True) as live:

        def listen(event: dict[str, Any]) -> None:
            if event["type"] == "epoch":
                live.update(_front_table(event))
            elif event["type"] == "stage" and event["name"] != "search":
                live.update(f"Working on: {event['name']}")

        run = run_experiment(experiment, listen)
    result = run.result
    assert result is not None
    _print_result(run, result)
    return run


def _front_table(event: dict[str, Any]) -> Table:
    state = f"d{event['state']}/dt, " if "state" in event else ""
    table = Table("Complexity", "Error", "Equation", box=None, pad_edge=False)
    table.title = (
        f"{state}epoch {event['epoch']}, {event['evaluated']:,} evaluated, {event['elapsed']:.0f} s"
    )
    for row in event["front"]:
        table.add_row(str(row["complexity"]), f"{row['error']:.2e}", row["text"])
    return table


def _headline(result: dict[str, Any]) -> tuple[str, str]:
    if result["kind"] == "ode":
        lines = [f"d{e['state']}/dt = {e['short']}" for e in result["equations"]]
        return result["verdict"], "; ".join(lines)
    best = next(c for c in result["candidates"] if c["chosen"])
    return best["verdict"], f"{result['target']} = {best['short']}"


def _coloured(verdict: str) -> str:
    return f"[{_COLOURS[verdict]}]{verdict}[/]" if verdict in _COLOURS else verdict


def _print_result(run: Run, result: dict[str, Any]) -> None:
    verdict, text = _headline(result)
    console.print()
    for line in text.split("; "):
        console.print(f"  [bold]{line}[/bold]", soft_wrap=True)
    console.print()
    console.print(f"Verdict: {_coloured(verdict)}")
    checks = (
        result["checks"]
        if result["kind"] == "ode"
        else next(c for c in result["candidates"] if c["chosen"])["checks"]
    )
    table = Table(box=None, pad_edge=False, show_header=False)
    marks = {True: "[green]pass[/]", False: "[red]fail[/]", None: "[dim]skip[/]"}
    for check in checks:
        table.add_row(marks[check["passed"]], check["name"], f"[dim]{check['detail']}[/]")
    console.print(table)
    if result["kind"] == "static":
        console.print()
        front = Table("", "Complexity", "Validation error", "Test R²", "Equation",
                      box=None, pad_edge=False)  # fmt: skip
        for c in result["candidates"]:
            front.add_row(
                "*" if c["chosen"] else "",
                str(c["complexity"]),
                "n/a" if c["validation_error"] is None else f"{c['validation_error']:.2e}",
                f"{c['test']['r2']:.5f}" if c["test"] and c["test"]["r2"] is not None else "n/a",
                c["short"],
            )
        console.print(front)
    for note in result["notes"]:
        console.print(f"[dim]Note: {note}[/]")
    console.print()
    console.print(f"Saved as {run.id}. Write a report with `lexis report {run.id}`.")


def main() -> None:
    app()
