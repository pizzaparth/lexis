"""Plots for the report, as inline SVG."""

from __future__ import annotations

import io
import re
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

INK, MUTED, GRID = "#1b2430", "#66717f", "#dfe4ea"
BLUE, SKY, SUN = "#1b4b9b", "#7ba3d8", "#eda200"
# As in the workbench, yellow marks data that the search never saw.
ROLE_COLOURS = {"train": BLUE, "validation": SKY, "test": SUN}

_STYLE: Any = {
    "font.size": 9,
    "font.family": "sans-serif",
    "axes.edgecolor": MUTED,
    "axes.labelcolor": INK,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "grid.color": GRID,
    "grid.linewidth": 0.7,
    "xtick.color": MUTED,
    "ytick.color": MUTED,
    "legend.frameon": False,
    "svg.fonttype": "none",
    "svg.hashsalt": "lexis",
}


def _svg(figure: Any, label: str) -> str:
    buffer = io.StringIO()
    figure.savefig(buffer, format="svg", bbox_inches="tight", metadata={"Date": None})
    plt.close(figure)
    text = buffer.getvalue()
    text = text[text.index("<svg") :]
    # Element ids must be unique across all figures in the page.
    prefix = re.sub(r"\W+", "", label.title())
    text = re.sub(r'id="([^"]+)"', rf'id="{prefix}\1"', text)
    text = re.sub(r'(href="|url\()#', rf"\1#{prefix}", text)
    return text.replace("<svg", f'<svg role="img" aria-label="{label}"', 1)


def front(candidates: list[dict[str, Any]]) -> str:
    """Error against complexity."""
    with plt.rc_context(_STYLE):
        figure, axes = plt.subplots(figsize=(4.6, 3))
        xs = [c["complexity"] for c in candidates]
        ys = [max(c["validation_error"] or 1.0, 1e-30) for c in candidates]
        axes.plot(xs, ys, color=MUTED, lw=1, zorder=1)
        for c, x, y in zip(candidates, xs, ys, strict=True):
            axes.scatter(x, y, s=70 if c["chosen"] else 26, zorder=2,
                         color=BLUE if c["chosen"] else SKY)  # fmt: skip
        axes.set(yscale="log", xlabel="Complexity", ylabel="Validation error")
        return _svg(figure, "Error against complexity for each candidate")


def fit(points: dict[str, Any], predicted: list[float], target: str) -> str:
    """Predicted against measured values."""
    with plt.rc_context(_STYLE):
        figure, axes = plt.subplots(figsize=(4.6, 3))
        low, high = min(points["y"]), max(points["y"])
        axes.plot([low, high], [low, high], color=MUTED, lw=1)
        _by_role(axes, points["y"], predicted, points["role"])
        axes.set(xlabel=f"Measured {target}", ylabel=f"Predicted {target}")
        axes.legend()
        return _svg(figure, "Predicted against measured values")


def residuals(points: dict[str, Any], predicted: list[float], target: str) -> str:
    with plt.rc_context(_STYLE):
        figure, axes = plt.subplots(figsize=(4.6, 3))
        gaps = [y - p for y, p in zip(points["y"], predicted, strict=True)]
        axes.axhline(0, color=MUTED, lw=1)
        _by_role(axes, predicted, gaps, points["role"])
        axes.set(xlabel=f"Predicted {target}", ylabel="Residual")
        return _svg(figure, "Residuals against predictions")


def _by_role(axes: Any, xs: list[float], ys: list[float], roles: list[str]) -> None:
    for role, colour in ROLE_COLOURS.items():
        picked = [(x, y) for x, y, r in zip(xs, ys, roles, strict=True) if r == role]
        if picked:
            axes.scatter(*zip(*picked, strict=True), s=14, color=colour, alpha=0.75, label=role,
                         linewidths=0)  # fmt: skip


def paths(result: dict[str, Any]) -> str:
    """Observed and simulated states over time."""
    states = result["states"]
    with plt.rc_context(_STYLE):
        figure, grid = plt.subplots(
            len(states), 1, figsize=(9.4, 1.9 * len(states)), sharex=True, squeeze=False
        )
        for row, state in zip(grid[:, 0], states, strict=True):
            seen = result["observed"]
            row.plot(seen["t"], seen["states"][state], ".", ms=2.5, color=MUTED, label="observed")
            for key, colour, label in (
                ("fitted", BLUE, "simulated, training part"),
                ("predicted", SUN, "simulated, held-out part"),
            ):
                row.plot(result[key]["t"], result[key]["states"][state], color=colour, lw=1.3,
                         label=label)  # fmt: skip
            row.axvline(result["split_time"], color=MUTED, lw=0.8, ls="--")
            row.set_ylabel(state)
        grid[0, 0].legend(ncols=3, loc="lower left", bbox_to_anchor=(0, 1))
        grid[-1, 0].set_xlabel(result["time"])
        return _svg(figure, "Observed and simulated states over time")


def phase(result: dict[str, Any]) -> str:
    """The first two states against each other."""
    a, b = result["states"][:2]
    with plt.rc_context(_STYLE):
        figure, axes = plt.subplots(figsize=(4.6, 3.6))
        seen = result["observed"]["states"]
        axes.plot(seen[a], seen[b], ".", ms=2.5, color=MUTED, label="observed")
        for key, colour in (("fitted", BLUE), ("predicted", SUN)):
            states = result[key]["states"]
            axes.plot(states[a], states[b], color=colour, lw=1.1, label=key)
        axes.set(xlabel=a, ylabel=b)
        axes.legend()
        return _svg(figure, "Phase portrait")
