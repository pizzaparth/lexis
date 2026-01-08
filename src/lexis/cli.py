"""Command-line interface."""

from __future__ import annotations

import typer

from lexis import __version__

app = typer.Typer(no_args_is_help=True, add_completion=False, help=__doc__)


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


def main() -> None:
    app()
