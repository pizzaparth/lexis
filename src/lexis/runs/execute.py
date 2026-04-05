"""Run an experiment and record everything about it."""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import replace
from typing import Any

from lexis.runs.config import Experiment
from lexis.runs.pipeline import discover, load_data, static_to_dict
from lexis.runs.store import Run, environment

Listener = Callable[[dict[str, Any]], None]


def execute(experiment: Experiment, listen: Listener | None = None, run: Run | None = None) -> Run:
    """Run `experiment` inside a run folder and return the folder."""
    run = run or Run.create(experiment)
    experiment = run.experiment
    (run.folder / "pid").write_text(str(os.getpid()))

    def emit(event: dict[str, Any]) -> None:
        run.log(event)
        if listen is not None:
            listen(event)

    emit({"type": "start", "name": experiment.name, "kind": experiment.kind})
    try:
        if experiment.kind == "ode":
            from lexis.dynamics.discover import discover_ode, load_series, ode_to_dict

            series = load_series(experiment)
            content = ode_to_dict(discover_ode(series, experiment, emit))
            fingerprint = series.fingerprint()
        else:
            data = load_data(experiment)
            content = static_to_dict(discover(data, experiment, emit))
            fingerprint = data.fingerprint()
    except KeyboardInterrupt:
        run.write("error.json", {"status": "cancelled", "message": "stopped by the user"})
        emit({"type": "end", "status": "cancelled"})
        raise
    except Exception as error:
        run.write("error.json", {"status": "failed", "message": str(error)})
        emit({"type": "end", "status": "failed", "message": str(error)})
        raise
    content["environment"] = environment()
    content["data_sha256"] = fingerprint
    run.write("result.json", content)
    emit({"type": "end", "status": "done"})
    return run


def repeat(run: Run) -> Experiment:
    """The experiment that reproduces `run`: same seed, same number of epochs, no clock."""
    experiment = run.experiment
    result = run.result
    if result is None:
        return experiment
    epochs = max(1, int(result["search"]["epochs"]))
    return replace(
        experiment,
        name=f"{experiment.name}-rerun"
        if not experiment.name.endswith("-rerun")
        else experiment.name,
        search=replace(experiment.search, max_epochs=epochs, time_limit_s=None),
    )
