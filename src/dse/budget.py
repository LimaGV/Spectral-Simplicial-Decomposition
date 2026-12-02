"""Hard evaluation ceiling in complete objective-vector queries, including finite differences."""

from dataclasses import dataclass, field, fields
from time import process_time

import numpy as np


class BudgetExhausted(RuntimeError):
    pass


@dataclass
class Ledger:
    limit: int
    evaluations: int = 0
    individual_functions: int = 0
    gradients: int = 0
    solver_calls: int = 0
    cpu_seconds: float = 0.0
    ceiling: int | None = None
    phases: dict = field(default_factory=dict)
    history: list = field(default_factory=list, repr=False)

    @property
    def remaining(self):
        return min(self.limit, self.ceiling if self.ceiling is not None else self.limit) - self.evaluations

    def evaluate(self, problem, x, phase="optimization"):
        x = np.atleast_2d(np.asarray(x, dtype=float))
        if not np.isfinite(x).all() or x.shape[1] != problem.n_var:
            raise ValueError("Invalid decision matrix")
        if len(x) > self.remaining:
            raise BudgetExhausted(f"{phase}: {len(x)} queries requested; {self.remaining} remain")
        # Charge before calling the model: failed calls cannot disappear from the ledger.
        self.evaluations += len(x)
        self.individual_functions += len(x) * problem.n_obj
        self.phases[phase] = self.phases.get(phase, 0) + len(x)
        start = process_time()
        try:
            out = problem.evaluate(x, return_as_dictionary=True)
        finally:
            self.cpu_seconds += process_time() - start
        f = np.asarray(out["F"], dtype=float)
        if f.shape != (len(x), problem.n_obj) or not np.isfinite(f).all():
            raise ArithmeticError("Non-finite or malformed objective vector")
        g = np.asarray(out.get("G", np.empty((len(x), 0))), dtype=float)
        h = np.asarray(out.get("H", np.empty((len(x), 0))), dtype=float)
        for xi, fi, gi, hi in zip(x, f, g, h, strict=True):
            self.history.append((xi.copy(), fi.copy(), gi.copy(), hi.copy(), phase))
        return f, g, h

    def summary(self):
        return {f.name: getattr(self, f.name) for f in fields(self) if f.name != "history"}
