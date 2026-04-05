"""Run folders. Each run is a directory of plain files that can be read without Lexis."""

from __future__ import annotations

import json
import os
import platform
import re
import shutil
from dataclasses import replace
from datetime import datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

from lexis import __version__
from lexis.runs.config import Experiment, experiment_from

_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")


class RunError(ValueError):
    """A run could not be found or read."""


def runs_root() -> Path:
    """`$LEXIS_HOME/runs`, or `.lexis/runs` in the current folder."""
    return Path(os.environ.get("LEXIS_HOME", ".lexis")) / "runs"


class Run:
    """Paths and files of one run."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.id = folder.name

    @classmethod
    def create(cls, experiment: Experiment) -> Run:
        """Make a folder, copy the data into it, and write the configuration."""
        slug = re.sub(r"[^a-z0-9]+", "-", experiment.name.lower()).strip("-")[:32] or "run"
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        root = runs_root()
        root.mkdir(parents=True, exist_ok=True)
        for suffix in range(1, 1000):
            name = f"{stamp}-{slug}" + (f"-{suffix}" if suffix > 1 else "")
            try:
                (root / name).mkdir()
            except FileExistsError:
                continue
            break
        else:
            raise RunError("could not create a run folder")
        run = cls(root / name)
        source = Path(experiment.data.path)
        if source.is_file():
            kept = run.folder / f"data{source.suffix or '.csv'}"
            shutil.copyfile(source, kept)
            experiment = replace(
                experiment, data=replace(experiment.data, path=str(kept.resolve()))
            )
        run.write("config.json", experiment.to_dict())
        return run

    @classmethod
    def open(cls, run_id: str) -> Run:
        """Open a run by id, by unique prefix, or as `last`."""
        root = runs_root()
        if run_id == "last":
            existing = list_runs()
            if not existing:
                raise RunError("there are no runs yet")
            return existing[0]
        if not _ID.match(run_id):
            raise RunError(f"{run_id!r} is not a run id")
        matches = [p for p in root.glob(f"{run_id}*") if p.is_dir()] if root.exists() else []
        exact = [p for p in matches if p.name == run_id]
        if len(exact or matches) != 1:
            problem = "no run matches" if not matches else "more than one run matches"
            raise RunError(f"{problem} {run_id!r}")
        return cls((exact or matches)[0])

    @property
    def experiment(self) -> Experiment:
        return experiment_from(self.read("config.json"))

    @property
    def result(self) -> dict[str, Any] | None:
        return self.read("result.json") if (self.folder / "result.json").exists() else None

    @property
    def status(self) -> str:
        if (self.folder / "result.json").exists():
            return "done"
        if (self.folder / "error.json").exists():
            return str(self.read("error.json").get("status", "failed"))
        return "running" if self._alive() else "interrupted"

    def _alive(self) -> bool:
        path = self.folder / "pid"
        if not path.exists():
            return True  # created a moment ago and not started yet
        try:
            os.kill(int(path.read_text()), 0)
        except ProcessLookupError:
            return False
        except (PermissionError, ValueError):
            return True
        return True

    def write(self, name: str, content: Any) -> None:
        temporary = self.folder / f".{name}.tmp"
        temporary.write_text(json.dumps(content, indent=1, allow_nan=False))
        temporary.replace(self.folder / name)

    def read(self, name: str) -> Any:
        try:
            return json.loads((self.folder / name).read_text())
        except FileNotFoundError as error:
            raise RunError(f"run {self.id} has no {name}") from error

    def log(self, event: dict[str, Any]) -> None:
        with (self.folder / "events.jsonl").open("a") as file:
            file.write(json.dumps(event) + "\n")

    def events(self) -> list[dict[str, Any]]:
        path = self.folder / "events.jsonl"
        if not path.exists():
            return []
        return [json.loads(line) for line in path.read_text().splitlines() if line]


def list_runs() -> list[Run]:
    """All runs, newest first."""
    root = runs_root()
    if not root.exists():
        return []
    folders = [p for p in root.iterdir() if (p / "config.json").exists()]
    return [Run(p) for p in sorted(folders, key=lambda p: p.name, reverse=True)]


def environment() -> dict[str, str]:
    """Versions that can affect a result."""
    out = {"lexis": __version__, "python": platform.python_version(), "machine": platform.machine()}
    for package in ("numpy", "scipy", "pandas"):
        try:
            out[package] = version(package)
        except PackageNotFoundError:
            out[package] = "unknown"
    return out
