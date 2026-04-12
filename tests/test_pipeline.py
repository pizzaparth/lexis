import json
from dataclasses import replace

import numpy as np
import pytest
from typer.testing import CliRunner

from lexis.cli import app
from lexis.data import Dataset
from lexis.data.library import EQUATIONS
from lexis.expr import parse, skeleton
from lexis.runs.config import ConfigError, Experiment, experiment_from, load_experiment
from lexis.runs.pipeline import discover, with_known_constants
from lexis.runs.store import Run, RunError
from lexis.search import SearchConfig
from lexis.validate import Check, Interval, choose, decide, inspect_residuals, permutation_p
from lexis.validate.uncertainty import bootstrap_constants

runner = CliRunner()
QUICK = SearchConfig(islands=2, population=80, evaluations_per_epoch=500, max_epochs=4,
                     time_limit_s=None, workers=1)  # fmt: skip


def quick(**kwargs):
    return Experiment(search=QUICK, **kwargs)


def noise_table(seed, n=120):
    rng = np.random.default_rng(seed)
    return Dataset({k: rng.normal(size=n) for k in ("a", "b", "y")}, ("a", "b"), "y")


def test_noisy_law_is_found_and_supported():
    eq = EQUATIONS["free_fall"]
    result = discover(eq.sample(150, noise=0.02, seed=1), quick(unit_mode="infer"))
    assert result.best.verdict == "supported"
    assert result.best.test.r2 > 0.99
    assert sum(c.chosen for c in result.candidates) == 1


@pytest.mark.parametrize("seed", range(6))
def test_pure_noise_is_never_supported(seed):
    result = discover(noise_table(seed), quick(seed=seed))
    assert result.best.verdict == "unsupported"


def test_sparse_alone_recovers_a_polynomial():
    eq = EQUATIONS["ohm"]
    data = eq.sample(100)
    y = 2 * data.x["V"] - 0.5 * data.x["V"] * data.x["R"]
    data = replace(data, columns={**data.columns, "I": y})
    result = discover(data, quick(methods=("sparse",)))
    assert skeleton(result.best.expr) == "((#*V)-((#*R)*V))"
    assert result.best.method == "sparse"


def test_known_constants_become_inputs():
    data = with_known_constants(EQUATIONS["ohm"].sample(20), {"k": 2.0})
    assert data.inputs == ("V", "R", "k")
    assert (data.x["k"] == 2).all()


def test_simplest_adequate_candidate_is_chosen():
    rng = np.random.default_rng(0)
    base = rng.uniform(0.9, 1.1, 50)
    errors = [base * 5, base, base - rng.normal(0.001, 0.05, 50)]
    assert choose(errors, [1, 3, 9], 1.0) == 1
    few = np.array([0.0, 0.0, 0.0, 0.0, 0.0, 9.0])  # one bad row out of six is still a bad fit
    assert choose([few, np.full(6, 1e-3)], [1, 5], 1.0) == 1
    assert choose([np.full(5, 1e-20), np.zeros(5)], [3, 5], 1.0) == 0


def test_bootstrap_interval_covers_the_truth():
    rng = np.random.default_rng(0)
    x = {"x": rng.uniform(0, 1, 200)}
    y = 3 * x["x"] + rng.normal(0, 0.1, 200)
    (interval,) = bootstrap_constants(parse("3.0*x"), x, y, None)
    assert interval.low < 3 < interval.high
    assert interval.excludes_zero
    assert not Interval(0.1, -1, 1).excludes_zero


def test_residual_patterns_are_noticed():
    rng = np.random.default_rng(0)
    x = np.linspace(0, 1, 200)
    noise = rng.normal(0, 0.1, 200)
    assert inspect_residuals(noise, x, {"x": x}) == []
    kinds = {f.kind for f in inspect_residuals(noise + (x - 0.5) ** 2, x, {"x": x})}
    assert "trend" in kinds
    wave = {f.kind for f in inspect_residuals(noise + 0.2 * np.sin(40 * x), x, {"x": x})}
    assert "autocorrelation" in wave
    spread = {f.kind for f in inspect_residuals(noise * (0.1 + 3 * x), x, {"x": x})}
    assert "changing spread" in spread


def test_verdict_rules():
    ok = Check("a", True, True, "")
    skipped = Check("b", None, True, "")
    soft = Check("c", False, False, "")
    hard = Check("d", False, True, "")
    assert decide([ok, skipped]) == "supported"
    assert decide([ok, soft]) == "tentative"
    assert decide([ok, soft, hard]) == "unsupported"


def test_permutation_p():
    y = np.random.default_rng(0).normal(size=30)
    assert permutation_p(y, y) < 0.001
    assert permutation_p(y, np.random.default_rng(1).normal(size=30)) > 0.05


def test_config_reads_toml(tmp_path):
    path = tmp_path / "e.toml"
    path.write_text(
        'seed = 7\nunit_mode = "infer"\n[data]\npath = "d.csv"\ntarget = "y"\n'
        '[units]\ny = "m"\n[search]\noperators = ["+", "*"]\ntime_limit_s = 5\n'
        '[constraints]\npositive = true\nparity = {x = "even"}\nexchange = [["a", "b"]]\n'
    )
    e = load_experiment(path)
    assert e.name == "e"
    assert e.data.path == str(tmp_path / "d.csv")
    assert e.search.time_limit_s == 5.0
    assert e.constraints.exchange == [("a", "b")]
    assert experiment_from(json.loads(json.dumps(e.to_dict()))) == e


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        ({"sede": 1}, "unknown setting sede"),
        ({"search": {"islnds": 1}}, "unknown setting search.islnds"),
        ({"seed": "x"}, "seed must be a whole number"),
        ({"unit_mode": "maybe"}, "unit_mode must be one of"),
        ({"methods": ["magic"]}, "methods must only contain"),
        ({"search": {"operators": ["mod"]}}, "search: unknown operators: mod"),
        ({"data": 3}, "must be a table"),
    ],
)
def test_config_mistakes_are_named(raw, message):
    with pytest.raises(ConfigError, match=message):
        experiment_from(raw)


TOML = """
name = "Spring test"
unit_mode = "infer"
[data]
path = "spring.csv"
target = "E"
source = "synthetic <b>"
[search]
islands = 2
population = 60
evaluations_per_epoch = 300
max_epochs = 2
workers = 1
"""


def test_full_cycle(tmp_path):
    csv = tmp_path / "spring.csv"
    made = runner.invoke(app, ["synth", "spring_energy", "-n", "80", "-o", str(csv)])
    assert made.exit_code == 0
    assert "E [J]" in csv.read_text().splitlines()[0]
    (tmp_path / "e.toml").write_text(TOML)

    found = runner.invoke(app, ["discover", str(tmp_path / "e.toml")])
    assert found.exit_code == 0, found.output
    assert "supported" in found.output

    run = Run.open("last")
    assert run.status == "done"
    assert run.events()[-1] == {"type": "end", "status": "done"}
    assert "spring-test" in runner.invoke(app, ["runs"]).output
    assert "Validation error" in runner.invoke(app, ["show", run.id[:15]]).output

    page = tmp_path / "report.html"
    assert runner.invoke(app, ["report", "-o", str(page)]).exit_code == 0
    html = page.read_text()
    assert "<math" in html
    assert "<svg" in html
    assert "synthetic &lt;b&gt;" in html
    assert "http://" not in html.replace("http://www.w3.org", "").replace(
        "http://purl", ""
    ).replace("http://creativecommons", "")

    csv.unlink()  # the run keeps its own copy of the data
    again = runner.invoke(app, ["rerun", run.id])
    assert again.exit_code == 0, again.output
    assert "Same result" in again.output


def test_ode_cycle(tmp_path):
    csv = tmp_path / "o.csv"
    runner.invoke(app, ["synth", "oscillator", "-n", "300", "-o", str(csv)])
    found = runner.invoke(app, ["ode", str(csv)])
    assert found.exit_code == 0, found.output
    assert "dv/dt = -0.3*v - 2*x" in found.output
    page = tmp_path / "r.html"
    assert runner.invoke(app, ["report", "-o", str(page)]).exit_code == 0
    assert "Phase portrait" in page.read_text()


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["discover", "missing.csv", "-y", "y"], "no such file"),
        (["show"], "there are no runs yet"),
        (["show", "../../etc"], "not a run id"),
        (["synth", "nothing"], "no law named"),
    ],
)
def test_errors_are_one_line(args, message):
    result = runner.invoke(app, args)
    assert result.exit_code == 1
    assert message in result.output
    assert "Traceback" not in result.output


def test_run_lookup_rejects_unknown_ids():
    with pytest.raises(RunError):
        Run.open("20990101")
