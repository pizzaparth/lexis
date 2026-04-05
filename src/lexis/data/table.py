"""Load a table of measurements and make every cleaning decision visible."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Literal

import numpy as np
import pandas as pd
from numpy.typing import NDArray

Array = NDArray[np.float64]
MissingPolicy = Literal["drop", "error"]
DuplicatePolicy = Literal["keep", "drop"]

_HEADER = re.compile(r"^\s*(?P<name>[^\[\(]+?)\s*(?:[\[\(](?P<unit>[^\]\)]*)[\]\)])?\s*$")


class DataError(ValueError):
    """The table cannot be used as given. The message says what to change."""


@dataclass(frozen=True)
class Provenance:
    """Where the data came from."""

    source: str = ""
    licence: str = ""
    description: str = ""


@dataclass(frozen=True)
class CleaningReport:
    """How many rows were read, removed, and why."""

    rows_read: int
    missing: int = 0
    non_finite: int = 0
    duplicates: int = 0

    @property
    def rows_kept(self) -> int:
        return self.rows_read - self.missing - self.non_finite - self.duplicates

    def summary(self) -> str:
        parts = [f"{self.rows_kept} of {self.rows_read} rows kept"]
        for count, label in [
            (self.missing, "with missing values"),
            (self.non_finite, "with non-finite values"),
            (self.duplicates, "duplicated"),
        ]:
            if count:
                parts.append(f"{count} {label} removed")
        return ", ".join(parts)


@dataclass(frozen=True)
class Dataset:
    """Clean numeric columns with one target."""

    columns: dict[str, Array]
    inputs: tuple[str, ...]
    target: str
    units: dict[str, str] = field(default_factory=dict)
    descriptions: dict[str, str] = field(default_factory=dict)
    sigma: Array | None = None
    role: NDArray[np.str_] | None = None
    provenance: Provenance = field(default_factory=Provenance)
    cleaning: CleaningReport = field(default_factory=lambda: CleaningReport(0))

    def __len__(self) -> int:
        return len(self.y)

    @property
    def y(self) -> Array:
        return self.columns[self.target]

    @property
    def x(self) -> dict[str, Array]:
        return {name: self.columns[name] for name in self.inputs}

    @property
    def weights(self) -> Array | None:
        """Inverse-variance weights with mean 1, if uncertainties were given."""
        if self.sigma is None:
            return None
        w = 1.0 / self.sigma**2
        return np.asarray(w / w.mean())

    @property
    def noise_variance(self) -> float:
        """Weighted squared error expected from measurement noise alone, or 0 if unknown."""
        return 0.0 if self.sigma is None else float(1.0 / np.mean(1.0 / self.sigma**2))

    def take(self, index: NDArray[np.intp]) -> Dataset:
        """Select rows."""
        return replace(
            self,
            columns={k: v[index] for k, v in self.columns.items()},
            sigma=None if self.sigma is None else self.sigma[index],
            role=None if self.role is None else self.role[index],
        )

    def fingerprint(self) -> str:
        """SHA-256 over names and values, used to identify the data behind a result."""
        digest = hashlib.sha256()
        for name in sorted(self.columns):
            digest.update(name.encode())
            digest.update(np.ascontiguousarray(self.columns[name]).tobytes())
        return digest.hexdigest()


def split_header(header: str) -> tuple[str, str | None]:
    """Read `length [m]` as a name and a unit. Names become valid identifiers."""
    match = _HEADER.match(str(header))
    name, unit = (match["name"], match["unit"]) if match else (str(header), None)
    name = re.sub(r"\W+", "_", name.strip()).strip("_")
    if not name:
        raise DataError(f"column {header!r} has no usable name")
    if name[0].isdigit():
        name = f"x_{name}"
    return name, unit.strip() if unit else None


def read_frame(path: str | Path) -> tuple[pd.DataFrame, dict[str, str]]:
    """Read a CSV or TSV file. Lines starting with `#` are comments."""
    path = Path(path)
    if not path.exists():
        raise DataError(f"no such file: {path}")
    separator = "\t" if path.suffix.lower() in {".tsv", ".tab"} else ","
    try:
        frame = pd.read_csv(path, sep=separator, comment="#", skipinitialspace=True)
    except (pd.errors.ParserError, pd.errors.EmptyDataError, UnicodeDecodeError) as error:
        raise DataError(f"cannot read {path.name}: {error}") from error
    units: dict[str, str] = {}
    names: list[str] = []
    for header in frame.columns:
        name, unit = split_header(str(header))
        if name in names:
            raise DataError(f"two columns are both named {name!r}")
        names.append(name)
        if unit:
            units[name] = unit
    frame.columns = pd.Index(names)
    return frame, units


def load_table(
    path: str | Path,
    target: str,
    inputs: list[str] | None = None,
    *,
    uncertainty: str | None = None,
    relative_uncertainty: float | None = None,
    role: str | None = None,
    units: dict[str, str] | None = None,
    descriptions: dict[str, str] | None = None,
    provenance: Provenance | None = None,
    missing: MissingPolicy = "drop",
    duplicates: DuplicatePolicy = "keep",
) -> Dataset:
    """Load, check, and clean a table.

    `uncertainty` names a column of standard deviations for the target. `relative_uncertainty`
    gives them as a fraction of the target, such as 0.01 for 1%. `role` names a column
    holding `train`, `validation`, or `test`, for hand-made splits.
    """
    frame, header_units = read_frame(path)
    known = list(frame.columns)

    def need(name: str) -> None:
        if name not in known:
            raise DataError(f"no column {name!r}; the file has {', '.join(known)}")

    need(target)
    special = [c for c in (uncertainty, role) if c is not None]
    for name in special:
        need(name)
    if inputs is None:
        inputs = [
            c
            for c in known
            if c != target and c not in special and pd.api.types.is_numeric_dtype(frame[c])
        ]
    for name in inputs:
        need(name)
    if target in inputs:
        raise DataError(f"{target!r} is both the target and an input")
    if not inputs:
        raise DataError("no numeric input columns were found")

    numeric = [*inputs, target] + ([uncertainty] if uncertainty else [])
    for name in numeric:
        converted = pd.to_numeric(frame[name], errors="coerce")
        bad = converted.isna() & frame[name].notna()
        if bad.any():
            row = int(np.argmax(bad.to_numpy()))
            value = frame[name].iloc[row]
            raise DataError(f"column {name!r} is not numeric: row {row + 1} holds {value!r}")
        frame[name] = converted

    rows_read = len(frame)
    is_missing = frame[numeric].isna().any(axis=1)
    if missing == "error" and is_missing.any():
        raise DataError(f"{int(is_missing.sum())} rows have missing values")
    frame = frame[~is_missing]
    finite = np.isfinite(frame[numeric].to_numpy(dtype=float)).all(axis=1)
    frame = frame[finite]
    repeated = frame.duplicated(subset=numeric)
    dropped = int(repeated.sum()) if duplicates == "drop" else 0
    if dropped:
        frame = frame[~repeated]
    if len(frame) < 4:
        raise DataError(f"only {len(frame)} usable rows; at least 4 are needed")

    sigma = None
    if uncertainty:
        sigma = frame[uncertainty].to_numpy(dtype=float)
        if (sigma <= 0).any():
            raise DataError(f"uncertainties in {uncertainty!r} must be positive")
    elif relative_uncertainty is not None:
        size = np.abs(frame[target].to_numpy(dtype=float))
        if relative_uncertainty <= 0 or (size == 0).any():
            raise DataError("a relative uncertainty must be positive and needs a non-zero target")
        sigma = relative_uncertainty * size
    return Dataset(
        columns={c: frame[c].to_numpy(dtype=float).copy() for c in [*inputs, target]},
        inputs=tuple(inputs),
        target=target,
        units={**header_units, **(units or {})},
        descriptions=descriptions or {},
        sigma=sigma,
        role=frame[role].astype(str).str.strip().to_numpy(dtype=str) if role else None,
        provenance=provenance or Provenance(),
        cleaning=CleaningReport(rows_read, int(is_missing.sum()), int((~finite).sum()), dropped),
    )
