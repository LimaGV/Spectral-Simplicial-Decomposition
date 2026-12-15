"""Reuse Ledger with separate optimization and operational scopes.

Shared preparation belongs to the immutable instance artifact, not this run's
physical counter. Only a new query during search consumes the optimization cap.
"""

import sys
from time import perf_counter, process_time

import numpy as np

from .budget import Ledger

BUDGET_POLICY = "optimization-only-v1"


def split_budget(budget, groups):
    if (not isinstance(budget, int) or isinstance(budget, bool) or budget < 1 or
            not isinstance(groups, int) or isinstance(groups, bool) or groups < 1):
        raise ValueError("Positive integer optimization budget and group count required")
    quotient, remainder = divmod(budget, groups)
    return [quotient + int(i < remainder) for i in range(groups)]


def decision_key(x):
    return np.asarray(np.where(np.asarray(x) == 0., 0., x), dtype="<f8").tobytes()


class TimedLedger(Ledger):
    """Add wall time to the existing physical-query counter, without replacing it."""

    def __init__(self, limit):
        super().__init__(limit)
        self.evaluation_wall_seconds = 0.
        self.last_evaluation_end = None

    def evaluate(self, problem, x, phase="optimization"):
        wall = perf_counter()
        try:
            return super().evaluate(problem, x, phase)
        finally:
            self.last_evaluation_end = (perf_counter(), process_time())
            self.evaluation_wall_seconds += self.last_evaluation_end[0] - wall

    def summary(self):
        return {**super().summary(), "evaluation_wall_seconds": self.evaluation_wall_seconds}


class OptimizationLedger(TimedLedger):
    """Exact NBI model-vector cache; evolutionary row counting stays unchanged."""

    def __init__(self, limit):
        super().__init__(limit)
        self.cache = {}
        self.cache_hits = 0
        self.jacobians = 0
        self.closed = False
        self.cache_owner = None

    def seed_cache(self, problem, rows):
        if self.evaluations or self.closed:
            raise RuntimeError("Operational vectors can seed the cache only before search")
        self.cache_owner = problem
        for x, f, g, h, _ in rows:
            self.cache[decision_key(x)] = (f.copy(), g.copy(), h.copy())

    def evaluate(self, problem, x, phase="optimization"):
        if self.closed:
            raise RuntimeError("Optimization has ended; postprocessing cannot feed another search step")
        if self.cache_owner is not None and self.cache_owner is not problem:
            raise ValueError("A per-run cache cannot mix different model instances")
        self.cache_owner = problem
        if not phase.startswith("nbi_"):
            return super().evaluate(problem, x, phase)
        x = np.atleast_2d(np.asarray(x, dtype=float))
        if x.ndim != 2 or x.shape[1] != problem.n_var or not np.isfinite(x).all():
            raise ValueError("Invalid NBI decision matrix")
        keys = [decision_key(row) for row in x]
        missing = list(dict.fromkeys(key for key in keys if key not in self.cache))
        if missing:
            positions = {key: i for i, key in enumerate(keys)}
            probes = x[[positions[key] for key in missing]]
            f, g, h = super().evaluate(problem, probes, phase)
            for key, fi, gi, hi in zip(missing, f, g, h, strict=True):
                self.cache[key] = (fi.copy(), gi.copy(), hi.copy())
        self.cache_hits += len(keys) - len(missing)
        return tuple(np.asarray([self.cache[key][part] for key in keys]) for part in range(3))

    def summary(self):
        return {**super().summary(), "cache_hits": self.cache_hits,
                "cached_vectors": len(self.cache), "jacobians": self.jacobians,
                "analytic_gradient_callbacks": self.gradients - self.jacobians,
                "optimization_closed": self.closed}


class ExecutionAccounting:
    """Independent ledgers; historical shared costs never become new queries."""

    def __init__(self, optimization_budget):
        split_budget(optimization_budget, 1)
        if optimization_budget > 50000:
            raise ValueError("Optimization budget is capped at 50000 complete vectors")
        self.optimization = OptimizationLedger(optimization_budget)
        self.preparation = TimedLedger(sys.maxsize)
        self.verification = TimedLedger(sys.maxsize)
        self.reevaluation = TimedLedger(sys.maxsize)
        self.output_cache_hits = 0
        self.postprocessing_started = False

    def seed_optimization_cache(self, problem):
        self.optimization.seed_cache(problem, [*self.preparation.history, *self.verification.history])

    def final_vectors(self, problem, x):
        """Only after search: reuse full vectors, querying unique misses if needed."""
        if not self.optimization.closed:
            raise RuntimeError("Global final reevaluation is allowed only after optimization has ended")
        self.postprocessing_started = True
        x = np.atleast_2d(np.asarray(x, dtype=float))
        if x.ndim != 2 or x.shape[1] != problem.n_var or not np.isfinite(x).all():
            raise ValueError("Invalid final decision matrix")
        records = {}
        for ledger in (self.preparation, self.verification, self.optimization, self.reevaluation):
            records.update({decision_key(row[0]): row[1:4] for row in ledger.history})
        keys = [decision_key(row) for row in x]
        missing = list(dict.fromkeys(key for key in keys if key not in records))
        if missing:
            positions = {key: i for i, key in enumerate(keys)}
            f, g, h = self.reevaluation.evaluate(problem, x[[positions[key] for key in missing]], "global_final_reevaluation")
            records.update({key: (fi, gi, hi) for key, fi, gi, hi in zip(missing, f, g, h, strict=True)})
        self.output_cache_hits += len(x) - len(missing)
        return tuple(np.asarray([records[key][part] for key in keys]) for part in range(3))

    def summary(self):
        scopes = {"preparation_specific": self.preparation.summary(),
                  "anchor_verification": self.verification.summary(),
                  "optimization": self.optimization.summary(),
                  "global_final_reevaluation": self.reevaluation.summary()}
        return {"policy": BUDGET_POLICY, "scopes": scopes,
                "physical_evaluations_this_run": sum(s["evaluations"] for s in scopes.values()),
                "individual_functions_this_run": sum(s["individual_functions"] for s in scopes.values()),
                "solver_calls_this_run": sum(s["solver_calls"] for s in scopes.values()),
                "gradient_or_jacobian_callbacks_this_run": sum(s["gradients"] for s in scopes.values()),
                "jacobian_callbacks_this_run": self.optimization.jacobians,
                "output_cache_hits": self.output_cache_hits,
                "shared_preparation_physical_evaluations_this_run": 0}


class StageTimes:
    """Serializable accumulated durations. Active clocks stay in the runner."""

    def __init__(self):
        self.values = {name: {"cpu_seconds": 0., "wall_seconds": 0.} for name in (
            "preparation_specific", "anchor_verification", "spectral_simplicial",
            "optimization", "postprocessing", "metrics", "checkpoint_io")}

    def add(self, name, wall, cpu):
        self.values[name]["wall_seconds"] += max(0., float(wall))
        self.values[name]["cpu_seconds"] += max(0., float(cpu))

    def elapsed(self, name, start):
        self.add(name, perf_counter() - start[0], process_time() - start[1])
