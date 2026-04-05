"""Experiment files: TOML in, checked dataclasses out."""

from __future__ import annotations

import tomllib
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field, fields, is_dataclass
from pathlib import Path
from typing import Any, Literal, get_type_hints

from lexis.data.splits import SplitKind
from lexis.data.table import DuplicatePolicy, MissingPolicy
from lexis.physics.constraints import Constraints
from lexis.physics.dimensions import UnitMode
from lexis.search.config import SearchConfig

Method = Literal["symbolic", "sparse"]
Derivative = Literal["spline", "savgol", "finite"]


class ConfigError(ValueError):
    """The experiment file has a mistake. The message names the setting."""


@dataclass(frozen=True)
class DataConfig:
    path: str = ""
    target: str = ""
    inputs: tuple[str, ...] | None = None
    uncertainty: str | None = None
    relative_uncertainty: float | None = None
    split: SplitKind = "random"
    split_column: str | None = None
    test_fraction: float = 0.2
    missing: MissingPolicy = "drop"
    duplicates: DuplicatePolicy = "keep"
    source: str = ""
    licence: str = ""
    description: str = ""


@dataclass(frozen=True)
class SparseConfig:
    degree: int = 2
    functions: tuple[str, ...] = ()
    terms: tuple[str, ...] = ()
    ridge: float = 1e-8


@dataclass(frozen=True)
class OdeConfig:
    time: str = "t"
    states: tuple[str, ...] | None = None
    derivative: Derivative = "spline"
    invariants: tuple[str, ...] = ()


@dataclass(frozen=True)
class ValidateConfig:
    bootstrap: int = 200
    null_runs: int = 0


@dataclass(frozen=True)
class Experiment:
    """Everything needed to repeat a run."""

    name: str = "experiment"
    kind: Literal["static", "ode"] = "static"
    methods: tuple[Method, ...] = ("symbolic", "sparse")
    seed: int = 0
    unit_mode: UnitMode = "off"
    data: DataConfig = field(default_factory=DataConfig)
    units: dict[str, str] = field(default_factory=dict)
    constants: dict[str, float] = field(default_factory=dict)
    search: SearchConfig = field(default_factory=SearchConfig)
    sparse: SparseConfig = field(default_factory=SparseConfig)
    ode: OdeConfig = field(default_factory=OdeConfig)
    constraints: Constraints = field(default_factory=Constraints)
    validate: ValidateConfig = field(default_factory=ValidateConfig)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def load_experiment(path: str | Path) -> Experiment:
    """Read a TOML file. A relative data path is taken from the file's own folder."""
    path = Path(path)
    try:
        raw = tomllib.loads(path.read_text())
    except FileNotFoundError as error:
        raise ConfigError(f"no such file: {path}") from error
    except tomllib.TOMLDecodeError as error:
        raise ConfigError(f"{path.name} is not valid TOML: {error}") from error
    raw.setdefault("name", path.stem)
    experiment = experiment_from(raw)
    data_path = Path(experiment.data.path)
    if experiment.data.path and not data_path.is_absolute():
        raw["data"]["path"] = str((path.parent / data_path).resolve())
        experiment = experiment_from(raw)
    return experiment


def experiment_from(raw: Mapping[str, Any]) -> Experiment:
    """Build an experiment from nested dictionaries, rejecting unknown settings."""
    out = _build(Experiment, raw, "")
    assert isinstance(out, Experiment)
    return out


def _build(cls: type[Any], raw: Mapping[str, Any], prefix: str) -> Any:
    if not isinstance(raw, Mapping):
        raise ConfigError(f"[{prefix.rstrip('.')}] must be a table")
    hints = get_type_hints(cls)
    known = {f.name for f in fields(cls)}
    unknown = set(raw) - known
    if unknown:
        name = sorted(unknown)[0]
        raise ConfigError(f"unknown setting {prefix}{name}; choose from {', '.join(sorted(known))}")
    values = {k: _coerce(v, hints[k], f"{prefix}{k}") for k, v in raw.items()}
    try:
        return cls(**values)
    except (TypeError, ValueError) as error:
        raise ConfigError(f"{prefix.rstrip('.') or 'experiment'}: {error}") from error


def _coerce(value: Any, hint: Any, name: str) -> Any:
    if isinstance(hint, type) and is_dataclass(hint):
        return _build(hint, value, f"{name}.")
    text = str(hint)
    if text.startswith("typing.Literal"):
        if value not in hint.__args__:
            raise ConfigError(f"{name} must be one of {', '.join(map(str, hint.__args__))}")
        return value
    if value is None:
        if "None" in text:
            return None
        raise ConfigError(f"{name} cannot be empty")
    if hint in (float, float | None):
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise ConfigError(f"{name} must be a number")
        return float(value)
    if hint in (int, int | None):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ConfigError(f"{name} must be a whole number")
        return value
    if hint is bool:
        if not isinstance(value, bool):
            raise ConfigError(f"{name} must be true or false")
        return value
    if hint in (str, str | None):
        if not isinstance(value, str):
            raise ConfigError(f"{name} must be text")
        return value
    if text.startswith("tuple"):
        if not isinstance(value, list | tuple):
            raise ConfigError(f"{name} must be a list")
        if "Literal" in text:
            allowed = hint.__args__[0].__args__
            bad = [v for v in value if v not in allowed]
            if bad:
                raise ConfigError(f"{name} must only contain {', '.join(allowed)}")
        return tuple(value)
    if text.startswith("list[tuple"):
        return [tuple(v) for v in value]
    if text.startswith("dict"):
        if not isinstance(value, Mapping):
            raise ConfigError(f"{name} must be a table")
        return dict(value)
    return value
