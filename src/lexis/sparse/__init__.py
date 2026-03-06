"""Sparse regression over a library of candidate terms."""

from lexis.sparse.library import build_library, design_matrix
from lexis.sparse.stlsq import SparseModel, sparse_path, stlsq

__all__ = ["SparseModel", "build_library", "design_matrix", "sparse_path", "stlsq"]
