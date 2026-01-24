"""Data loading, cleaning, splitting, scaling, and synthesis."""

from lexis.data.scaling import Scaling, fit_scaling
from lexis.data.splits import Split, folds, make_split
from lexis.data.table import DataError, Dataset, Provenance, load_table, read_frame

__all__ = [
    "DataError",
    "Dataset",
    "Provenance",
    "Scaling",
    "Split",
    "fit_scaling",
    "folds",
    "load_table",
    "make_split",
    "read_frame",
]
