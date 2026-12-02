"""Historical SVD conventions, retained without mathematical changes."""

import numpy as np

from ._legacy.spectral import Spectrum, decompose

__all__ = ["Spectrum", "decompose", "orient", "payoff_from_decisions"]


def orient(values, directions):
    if any(d not in {"min", "max"} for d in directions):
        raise ValueError("Directions must be 'min' or 'max'")
    values = np.asarray(values, dtype=float)
    if values.shape[-1] != len(directions):
        raise ValueError("Orientation dimension mismatch")
    return values * np.array([1 if d == "min" else -1 for d in directions])


def payoff_from_decisions(problem, decisions, ledger):
    if np.shape(decisions) != (problem.n_obj, problem.n_var):
        raise ValueError("One anchor decision per objective is required")
    return ledger.evaluate(problem, decisions, phase="payoff")[0]
