"""Audited small-budget evolutionary adapters; Tchebycheff in both MOEA/D arms."""

import numpy as np
from pymoo.algorithms.moo.moead import ParallelMOEAD
from pymoo.algorithms.moo.nsga2 import NSGA2
from pymoo.algorithms.moo.nsga3 import NSGA3
from pymoo.core.problem import Problem
from pymoo.core.repair import Repair
from pymoo.decomposition.tchebicheff import Tchebicheff
from pymoo.operators.crossover.sbx import SBX
from pymoo.operators.mutation.pm import PM
from pymoo.util.ref_dirs import get_reference_directions


class OriginalDomainRepair(Repair):
    def _do(self, problem, x, random_state=None, **kwargs):
        original = problem.original
        if hasattr(original, "radius"):
            x = x / np.maximum(1., np.linalg.norm(x, axis=1) /
                               (original.radius * (1 - 4e-16)))[:, None]
        if hasattr(original, "invalid_mask") and original.number == 9:
            for _ in range(1000):
                invalid = original.invalid_mask(x)
                if not invalid.any():
                    break
                x[invalid] = random_state.uniform(original.xl, original.xu,
                                                  (invalid.sum(), original.n_var))
            else:
                raise RuntimeError("MaF9 invalid-domain rejection failed")
        return x


class SelectedProblem(Problem):
    def __init__(self, original, subset, ledger, phase="optimization", unconstrained=False):
        self.original, self.subset, self.ledger, self.phase = original, tuple(subset), ledger, phase
        super().__init__(n_var=original.n_var, n_obj=len(subset), xl=original.xl, xu=original.xu,
                         n_ieq_constr=0 if unconstrained else original.n_ieq_constr,
                         n_eq_constr=0 if unconstrained else original.n_eq_constr)

    def _evaluate(self, x, out, *args, **kwargs):
        f, g, h = self.ledger.evaluate(self.original, x, self.phase)
        if self.n_ieq_constr:
            out["G"] = g
        if self.n_eq_constr:
            out["H"] = h
        if not self.n_ieq_constr and g.size and np.any(g > 1e-8):
            raise ArithmeticError("Repair failed to preserve original constraints")
        out["F"] = f[:, self.subset]


def make_optimizer(name, problem, subset, ledger, population, seed):
    if population < 4:
        raise ValueError("Population must be at least four")
    dirs = (get_reference_directions("energy", len(subset), population, seed=seed, n_max_iter=50)
            if name in {"NSGA-III", "MOEA/D"} else None)
    operators = dict(crossover=SBX(prob=.9, eta=20),
                     mutation=PM(prob=1., prob_var=1 / problem.n_var, eta=20),
                     repair=OriginalDomainRepair())
    if name == "NSGA-II":
        algorithm = NSGA2(pop_size=population, **operators)
    elif name == "NSGA-III":
        algorithm = NSGA3(pop_size=population, ref_dirs=dirs, **operators)
    elif name == "MOEA/D":
        if problem.n_eq_constr or (problem.n_ieq_constr and
                                  not (hasattr(problem, "radius") or
                                       getattr(problem, "number", None) == 9)):
            raise ValueError("MOEA/D has no validated original-domain repair for this problem")
        algorithm = ParallelMOEAD(ref_dirs=dirs, n_neighbors=min(15, population),
                                  prob_neighbor_mating=.9, decomposition=Tchebicheff(), **operators)
    else:
        raise ValueError(f"Unsupported evolutionary algorithm: {name}")
    selected = SelectedProblem(problem, subset, ledger, unconstrained=name == "MOEA/D")
    algorithm.setup(selected, termination=("n_eval", 2**62), seed=seed, verbose=False)
    return algorithm


def evolve(algorithm, allocation, checkpoint=None):
    """Resume an ask/tell trajectory, truncating only its final batch before evaluation."""
    if allocation < algorithm.pop_size:
        algorithm.budget_stop_reason = "insufficient_allocation_for_initial_population"
        return np.empty((0, algorithm.problem.n_var))
    while algorithm.evaluator.n_eval < allocation:
        if not algorithm.has_next():
            algorithm.budget_stop_reason = "optimizer_terminated_early"
            break
        infills = algorithm.ask()
        if infills is None or not len(infills):
            algorithm.budget_stop_reason = "optimizer_stopped_early"
            break
        count = min(len(infills), allocation - algorithm.evaluator.n_eval)
        if isinstance(algorithm, ParallelMOEAD) and algorithm.indices is not None:
            algorithm.indices = algorithm.indices[:count]
        infills = infills[:count]
        algorithm.problem.phase = "optimization_initialization" if algorithm.evaluator.n_eval == 0 else "optimization"
        algorithm.evaluator.eval(algorithm.problem, infills)
        algorithm.tell(infills=infills)
        if checkpoint is not None:
            checkpoint(algorithm)
    if algorithm.evaluator.n_eval > allocation:
        raise ArithmeticError("Evolutionary evaluation ceiling exceeded")
    if algorithm.evaluator.n_eval == allocation:
        algorithm.budget_stop_reason = "allocation_completed"
    return algorithm.pop.get("X") if algorithm.pop is not None else np.empty((0, algorithm.problem.n_var))
