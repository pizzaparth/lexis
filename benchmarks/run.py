"""Regenerate every published benchmark number.

    python benchmarks/run.py            run what is missing, then summarise
    python benchmarks/run.py --fresh    start over
    python benchmarks/run.py --quick    a one-minute sanity check, written nowhere

Budgets are counted in epochs and never in seconds, so results do not depend on the speed or load
of the machine. Each finished case is appended to `results/cases.jsonl`, and an interrupted run
continues where it stopped.

A law counts as recovered if the chosen equation, with its constants refitted to noise-free data
over ranges twice as wide, is exact and needs every one of its constants. This accepts any
algebraic form of the law, and rejects equations that only fit well or that carry extra terms.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

from lexis.data import Dataset
from lexis.data.library import EQUATIONS, SYSTEMS, Equation
from lexis.dynamics.discover import Series, _structure, discover_ode
from lexis.expr import Expr, evaluate, simplify, to_text
from lexis.runs.config import Experiment, SparseConfig, ValidateConfig
from lexis.runs.pipeline import discover, display
from lexis.runs.store import environment
from lexis.search import Member, SearchConfig, polish, refit

RESULTS = Path(__file__).parent / "results"
CASES = RESULTS / "cases.jsonl"
LANDING = Path(__file__).parent.parent / "web" / "landing" / "src" / "data" / "bench.json"
NOISE = (0.0, 0.01, 0.05, 0.1)
SEEDS = (0, 1, 2)
ROWS = 200
EPOCHS = 10
WORKERS = min(8, max(1, (os.cpu_count() or 2) - 1))


def experiment(seed: int, *, units: str = "infer", fit: bool = True) -> Experiment:
    return Experiment(
        seed=seed,
        unit_mode=units,
        search=SearchConfig(
            max_epochs=EPOCHS, time_limit_s=None, workers=WORKERS, fit_constants=fit
        ),
        validate=ValidateConfig(bootstrap=60),
    )


def recovered(found: Expr, law: Equation) -> bool:
    wide = {
        k: (lo - (hi - lo) / 2 if lo > hi - lo else lo, hi + (hi - lo) / 2)
        for k, (lo, hi) in law.ranges.items()
    }
    if law.name == "relativistic_mass":
        wide = {**law.ranges, "m_0": (0.5, 8.0)}  # v must stay below c
    rng = np.random.default_rng(12345)
    x = {k: rng.uniform(lo, hi, 400) for k, (lo, hi) in wide.items()}
    y = evaluate(law.expr, x)
    variance = float(np.var(y))
    fitted = refit(found, x, y, steps=200)
    if fitted is None:
        return False
    error = float(np.mean((evaluate(fitted, x) - y) ** 2)) / variance
    if error > 1e-16:
        return False
    before = simplify(found).complexity
    (clean, *_) = polish({before: Member(fitted, error)}, x, y, None, variance)
    return clean.expr.complexity >= before


def law_case(name: str, noise: float, seed: int, variant: str) -> dict:
    law = EQUATIONS[name]
    data = law.sample(ROWS, noise, seed=200 + seed)
    setup = experiment(
        seed,
        units="off" if variant == "no units" else "infer",
        fit=variant != "no constant fitting",
    )
    started = time.perf_counter()
    result = discover(data, setup)
    best = result.best
    return {
        "recovered": recovered(best.expr, law),
        "found": to_text(display(best.expr), 5),
        "r2": best.test.r2 if best.test else None,
        "verdict": best.verdict,
        "epochs": result.epochs,
        "evaluated": result.counts.evaluated,
        "seconds": round(time.perf_counter() - started, 2),
    }


def system_case(name: str, noise: float, seed: int, variant: str) -> dict:
    system = SYSTEMS[name]
    data = system.sample(2000 if name == "lorenz" else 600, noise, seed=200 + seed)
    t = data.pop("t")
    setup = Experiment(
        kind="ode",
        methods=("sparse",),
        seed=seed,
        sparse=SparseConfig(degree=3 if name == "van_der_pol" else 2),
    )
    started = time.perf_counter()
    result = discover_ode(Series("t", t, data), setup)
    truth = {k: _structure(simplify(e)) for k, e in system.exprs.items()}
    return {
        "recovered": all(_structure(result.equations[k].expr) == truth[k] for k in truth),
        "found": "; ".join(
            f"d{k}/dt = {to_text(display(e.expr), 5)}" for k, e in result.equations.items()
        ),
        "horizon": result.horizon_fraction,
        "verdict": result.verdict,
        "seconds": round(time.perf_counter() - started, 2),
    }


def random_case(name: str, noise: float, seed: int, variant: str) -> dict:
    rng = np.random.default_rng(5000 + seed)
    columns = {k: rng.normal(size=ROWS) for k in ("a", "b", "c", "y")}
    result = discover(Dataset(columns, ("a", "b", "c"), "y"), experiment(seed, units="off"))
    best = result.best
    return {
        "found": to_text(display(best.expr), 5),
        "r2": best.test.r2 if best.test else None,
        "verdict": best.verdict,
    }


KINDS = {"law": law_case, "system": system_case, "random": random_case}


def plan() -> list[tuple[str, str, float, int, str]]:
    cases = [("system", n, z, s, "full") for z in NOISE for n in SYSTEMS for s in SEEDS]
    for seed in SEEDS:
        cases += [("law", n, z, seed, "full") for z in NOISE for n in EQUATIONS]
        for variant in ("no units", "no constant fitting"):
            cases += [("law", n, 0.0, seed, variant) for n in EQUATIONS]
    cases += [("random", "noise", 1.0, s, "full") for s in range(40)]
    return cases


def read() -> dict[tuple, dict]:
    if not CASES.exists():
        return {}
    rows = [json.loads(line) for line in CASES.read_text().splitlines()]
    return {(r["kind"], r["name"], r["noise"], r["seed"], r["variant"]): r for r in rows}


def run_case(case: tuple[str, str, float, int, str]) -> dict:
    kind, name, noise, seed, variant = case
    keys = dict(zip(("kind", "name", "noise", "seed", "variant"), case, strict=True))
    return {**keys, **KINDS[kind](name, noise, seed, variant)}


def share(rows: list[dict]) -> dict:
    hits = sum(r["recovered"] for r in rows)
    return {"recovered": hits, "runs": len(rows), "rate": round(hits / len(rows), 4)}


def summarise(done: dict[tuple, dict]) -> dict:
    rows = list(done.values())

    def pick(**want: object) -> list[dict]:
        return [r for r in rows if all(r[k] == v for k, v in want.items())]

    noise_rows = pick(kind="random")
    full = pick(kind="law", variant="full")
    supported = [r for r in full if r["verdict"] == "supported"]
    return {
        "settings": {
            "rows": ROWS,
            "seeds": len(SEEDS),
            "epochs": EPOCHS,
            "evaluations_per_epoch": SearchConfig().islands * SearchConfig().evaluations_per_epoch,
        },
        "environment": {**environment(), "processor": processor()},
        "laws": [{"noise": z, **share(pick(kind="law", variant="full", noise=z))} for z in NOISE],
        "systems": [{"noise": z, **share(pick(kind="system", noise=z))} for z in NOISE],
        "ablations": {
            v: share(pick(kind="law", variant=v, noise=0.0))
            for v in ("full", "no units", "no constant fitting")
        },
        "random": {
            "runs": len(noise_rows),
            **{
                v: sum(r["verdict"] == v for r in noise_rows)
                for v in ("supported", "tentative", "unsupported")
            },
        },
        "supported_and_right": {
            "supported": len(supported),
            "recovered": sum(r["recovered"] for r in supported),
        },
        "median_seconds": float(np.median([r["seconds"] for r in full])),
        "per_law": [
            {
                "name": law.name,
                "title": law.title,
                "law": f"{law.target} = {law.formula}",
                "recovered": [
                    sum(r["recovered"] for r in pick(kind="law", variant="full", name=n, noise=z))
                    for z in NOISE
                ],
            }
            for n, law in EQUATIONS.items()
        ],
        "per_system": [
            {
                "name": s.name,
                "title": s.title,
                "recovered": [
                    sum(r["recovered"] for r in pick(kind="system", name=n, noise=z)) for z in NOISE
                ],
            }
            for n, s in SYSTEMS.items()
        ],
    }


def processor() -> str:
    if sys.platform == "darwin":
        out = subprocess.run(
            ["sysctl", "-n", "machdep.cpu.brand_string"],
            capture_output=True,
            text=True,
            check=False,
        )
        return out.stdout.strip()
    return platform.processor()


def markdown(s: dict) -> str:
    seeds = s["settings"]["seeds"]
    head = " | ".join(f"{z['noise']:.0%} noise" for z in s["laws"])
    lines = [
        "# Benchmark results",
        "",
        "Written by `python benchmarks/run.py`. Do not edit by hand.",
        "",
        f"Each cell counts recoveries out of {seeds} seeds. {s['settings']['rows']} rows per "
        f"dataset, at most {s['settings']['epochs']} epochs of "
        f"{s['settings']['evaluations_per_epoch']:,} evaluations.",
        f"Run on {s['environment']['processor']}, Python {s['environment']['python']}, "
        f"NumPy {s['environment']['numpy']}.",
        "",
        f"| Law | Formula | {head} |",
        "|---|---|" + "---|" * len(s["laws"]),
    ]
    for r in s["per_law"]:
        cells = " | ".join(f"{h}/{seeds}" for h in r["recovered"])
        lines.append(f"| {r['title']} | `{r['law']}` | {cells} |")
    total = " | ".join(f"**{z['rate']:.0%}**" for z in s["laws"])
    lines += [f"| **All laws** | | {total} |", "", f"| System | {head} |",
              "|---|" + "---|" * len(s["systems"])]  # fmt: skip
    for r in s["per_system"]:
        lines.append(
            f"| {r['title']} | " + " | ".join(f"{h}/{seeds}" for h in r["recovered"]) + " |"
        )
    lines.append(
        "| **All systems** | " + " | ".join(f"**{z['rate']:.0%}**" for z in s["systems"]) + " |"
    )
    lines += ["", "| Variant, without noise | Recovered |", "|---|---|"]
    names = {"full": "Full search", "no units": "Units ignored"}
    lines += [
        f"| {names.get(k, 'Constants not fitted')} | {v['recovered']} of {v['runs']} |"
        for k, v in s["ablations"].items()
    ]
    r = s["random"]
    a = s["supported_and_right"]
    lines += [
        "",
        f"On {r['runs']} tables of pure noise, {r['supported']} results were labelled supported, "
        f"{r['tentative']} tentative, and {r['unsupported']} unsupported.",
        "",
        f"Of {a['supported']} law results labelled supported, {a['recovered']} were the true law.",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--fresh", action="store_true")
    parser.add_argument("--quick", action="store_true")
    args = parser.parse_args()
    if args.quick:
        for case in (
            ("law", "gravity", 0.0, 0, "full"),
            ("law", "free_fall", 0.05, 0, "full"),
            ("system", "lorenz", 0.01, 0, "full"),
            ("random", "noise", 1.0, 0, "full"),
        ):
            print(json.dumps(run_case(case)), flush=True)
        return
    RESULTS.mkdir(exist_ok=True)
    if args.fresh:
        CASES.unlink(missing_ok=True)
    done = read()
    todo = [c for c in plan() if c not in done]
    for i, case in enumerate(todo, 1):
        row = run_case(case)
        done[case] = row
        with CASES.open("a") as file:
            file.write(json.dumps(row) + "\n")
        print(f"{i}/{len(todo)}", *case, row.get("recovered", row["verdict"]), flush=True)
    summary = summarise(done)
    (RESULTS / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    LANDING.write_text(json.dumps(summary, indent=1) + "\n")
    (RESULTS / "README.md").write_text(markdown(summary))
    print(markdown(summary))


if __name__ == "__main__":
    main()
