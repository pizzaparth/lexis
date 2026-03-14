"""Held-out errors, uncertainty, residual tests, and verdicts."""

from lexis.validate.metrics import Metrics, baselines, choose, cross_validated_errors
from lexis.validate.residuals import ResidualFinding, inspect_residuals
from lexis.validate.uncertainty import Interval, bootstrap_constants
from lexis.validate.verdict import Check, Verdict, check_static, decide, permutation_p

__all__ = [
    "Check",
    "Interval",
    "Metrics",
    "ResidualFinding",
    "Verdict",
    "baselines",
    "bootstrap_constants",
    "check_static",
    "choose",
    "cross_validated_errors",
    "decide",
    "inspect_residuals",
    "permutation_p",
]
