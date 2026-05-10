"""Record the runs shown on the landing page. Nothing on that page is written by hand.

    python benchmarks/landing_data.py

Budgets are counted in epochs, so the output does not depend on the speed of the machine.
"""

from __future__ import annotations

import json
import sys
from dataclasses import replace
from importlib.resources import files
from pathlib import Path

import numpy as np

from lexis.data import Dataset, read_frame
from lexis.data.library import SYSTEMS
from lexis.dynamics.discover import Series, discover_ode, load_series, ode_to_dict
from lexis.expr import evaluate, parse
from lexis.runs.config import Experiment, load_experiment
from lexis.runs.pipeline import discover, load_data, static_to_dict
from lexis.search import SearchConfig

OUT = Path(__file__).parent.parent / "web" / "landing" / "src" / "data"
EXAMPLES = Path(str(files("lexis.examples")))


def brief(candidate: dict) -> dict:
    keys = ("text", "short", "latex", "complexity", "validation_error", "test", "checks",
            "verdict", "chosen", "predicted", "train_error")  # fmt: skip
    return {k: candidate[k] for k in keys}


def curve(candidate: dict, name: str, low: float, high: float, points: int) -> list[float]:
    """The equation drawn over an even grid."""
    grid = {name: np.linspace(low, high, points)}
    return [float(f"{v:.5g}") for v in evaluate(parse(candidate["text"]), grid)]


def kepler() -> dict:
    setup = load_experiment(EXAMPLES / "kepler_1618.toml")
    setup = replace(setup, search=replace(setup.search, max_epochs=12, time_limit_s=None))
    result = static_to_dict(discover(load_data(setup), setup))
    frame, _ = read_frame(EXAMPLES / "kepler_1618.csv")
    return {
        "bodies": frame["body"].tolist(),
        "distance": result["points"]["x"]["distance"],
        "period": result["points"]["y"],
        "role": result["points"]["role"],
        "evaluated": result["search"]["evaluated"],
        "candidates": [
            {**brief(c), "curve": curve(c, "distance", 0.02, 72, 181)}
            for c in result["candidates"][:3]
        ],
    }


def lynx() -> dict:
    setup = load_experiment(EXAMPLES / "lynx_hare.toml")
    return ode_to_dict(discover_ode(load_series(setup), setup))


def noise() -> dict:
    """Random numbers with no law behind them."""
    rng = np.random.default_rng(11)
    data = Dataset({"x": rng.uniform(0, 10, 60), "y": rng.normal(5, 1.5, 60)}, ("x",), "y")
    setup = Experiment(seed=3, search=SearchConfig(max_epochs=12, time_limit_s=None))
    result = static_to_dict(discover(data, setup))
    return {
        "x": result["points"]["x"]["x"],
        "y": result["points"]["y"],
        "role": result["points"]["role"],
        "evaluated": result["search"]["evaluated"],
        # The chosen candidate is a constant. The page shows a wavier one, to make the point that a
        # better fit to the training rows proves nothing.
        "candidate": {
            **brief(result["candidates"][3]),
            "curve": curve(result["candidates"][3], "x", 0, 10, 301),
        },
        "chosen": brief(next(c for c in result["candidates"] if c["chosen"])),
    }


def wave() -> dict:
    """150 noisy points from a fading wave, and the surfaces the search tried on the way."""
    rng = np.random.default_rng(3)
    x = {"x": rng.uniform(0, 6, 150), "t": rng.uniform(0, 4, 150)}
    clean = evaluate(parse("2*exp(-0.35*t)*cos(1.6*x)"), x)
    data = Dataset({**x, "y": clean + rng.normal(size=150) * 0.03 * clean.std()}, ("x", "t"), "y")
    search = SearchConfig(max_epochs=12, time_limit_s=None, max_complexity=16)
    result = static_to_dict(discover(data, Experiment(seed=1, search=search)))
    a, b = np.meshgrid(np.linspace(0, 6, 61), np.linspace(0.02, 4, 31))
    grid = {"x": a.ravel(), "t": b.ravel()}
    chosen = next(i for i, c in enumerate(result["candidates"]) if c["chosen"])
    # The constant, then every other candidate on the front up to the chosen one.
    steps = [0, *range(chosen % 2 or 2, chosen + 1, 2)]
    return {
        "points": {
            **{k: [round(v, 3) for v in result["points"]["x"][k]] for k in ("x", "t")},
            "y": [round(v, 3) for v in result["points"]["y"]],
        },
        "role": result["points"]["role"],
        "evaluated": result["search"]["evaluated"],
        "steps": [
            {
                **{k: c[k] for k in ("text", "latex", "complexity", "validation_error", "verdict")},
                "r2": c["test"]["r2"],
                "surface": np.broadcast_to(evaluate(parse(c["text"]), grid), a.size)
                .round(3)
                .tolist(),
            }
            for c in (result["candidates"][i] for i in steps)
        ],
    }


def lorenz() -> dict:
    data = SYSTEMS["lorenz"].sample(2000, 0.01, seed=0)
    series = Series("t", data.pop("t"), data)
    result = ode_to_dict(
        discover_ode(series, Experiment(kind="ode", methods=("sparse",))), max_points=2000
    )

    def path(source: dict) -> list[list[float]]:
        states = source["states"]
        return [[round(x, 2), round(z, 2)] for x, z in zip(states["x"], states["z"], strict=True)]

    return {
        "equations": [{"state": e["state"], "latex": e["latex"]} for e in result["equations"]],
        "observed": path(result["observed"]),
        "predicted": path(result["predicted"]),
        "rows": result["rows"],
        "verdict": result["verdict"],
        "checks": result["checks"],
        "horizon_fraction": result["horizon_fraction"],
    }


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    records = {f.__name__: f for f in (wave, kepler, lynx, noise, lorenz)}
    for record in [records[name] for name in sys.argv[1:]] or records.values():
        path = OUT / f"{record.__name__}.json"
        path.write_text(json.dumps(record()) + "\n")
        print(f"Wrote {path.name}, {path.stat().st_size // 1024} kB", flush=True)
