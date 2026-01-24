"""Divide rows into training, validation, and test sets.

Training data fits constants, validation data ranks candidates, and test data is read once.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import NDArray

from lexis.data.table import DataError, Dataset

Index = NDArray[np.intp]
SplitKind = Literal["random", "extrapolate", "time", "manual"]

# Below this many training rows, a separate validation set wastes too much data. Candidates are
# then ranked by cross-validation inside the training set instead.
MIN_ROWS_FOR_VALIDATION = 40


@dataclass(frozen=True)
class Split:
    train: Index
    validation: Index
    test: Index

    @property
    def cross_validate(self) -> bool:
        return len(self.validation) == 0


def make_split(
    data: Dataset,
    kind: SplitKind = "random",
    *,
    test: float = 0.2,
    validation: float = 0.2,
    seed: int = 0,
) -> Split:
    """Split the rows of `data`.

    `random` shuffles. `extrapolate` tests on the outer edge of the input ranges. `time` tests on
    the last rows. `manual` follows the role column.
    """
    n = len(data)
    if kind == "manual":
        return _manual(data)
    if not 0 < test < 1 or not 0 <= validation < 1 or test + validation >= 1:
        raise DataError("test and validation fractions must be positive and sum to less than 1")
    rng = np.random.default_rng(seed)
    n_test = max(1, round(n * test))
    n_validation = round(n * validation) if n - n_test >= MIN_ROWS_FOR_VALIDATION else 0

    if kind == "time":
        order = np.arange(n)
        cut = n - n_test
        return Split(order[: cut - n_validation], order[cut - n_validation : cut], order[cut:])
    if kind == "random":
        order = rng.permutation(n)
    elif kind == "extrapolate":
        distance = np.zeros(n)
        for values in data.x.values():
            rank = values.argsort(kind="stable").argsort(kind="stable")
            distance = np.maximum(distance, np.abs(2 * rank / max(1, n - 1) - 1))
        order = np.argsort(distance, kind="stable")
        inner = order[: n - n_test]
        order = np.concatenate([rng.permutation(inner), order[n - n_test :]])
    else:
        raise DataError(f"unknown split {kind!r}")
    cut = n - n_test
    parts = order[: cut - n_validation], order[cut - n_validation : cut], order[cut:]
    return Split(*(np.sort(p) for p in parts))


def _manual(data: Dataset) -> Split:
    if data.role is None:
        raise DataError("a manual split needs a role column with train, validation, or test")
    unknown = set(data.role.tolist()) - {"train", "validation", "test"}
    if unknown:
        raise DataError(f"unknown roles in the split column: {', '.join(sorted(unknown))}")
    train, validation, test = (
        np.flatnonzero(data.role == name) for name in ("train", "validation", "test")
    )
    if len(train) < 3 or len(test) < 1:
        raise DataError("a manual split needs at least 3 train rows and 1 test row")
    return Split(train, validation, test)


def folds(n: int, k: int, seed: int) -> list[tuple[Index, Index]]:
    """`k` shuffled (train, held-out) index pairs that cover every row once."""
    order = np.random.default_rng(seed).permutation(n)
    parts = np.array_split(order, min(k, n))
    return [(np.sort(np.setdiff1d(order, part)), np.sort(part)) for part in parts]
