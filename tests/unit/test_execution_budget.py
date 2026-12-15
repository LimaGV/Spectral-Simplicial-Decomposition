"""Physical model queries, available capacity and operational scopes are distinct."""

import json
from unittest.mock import patch

import numpy as np
import pytest
import yaml

from dse.budget import BudgetExhausted
from dse.environment import ROOT
from dse.execution_budget import ExecutionAccounting, OptimizationLedger, split_budget
from dse.nbi import solve
from dse.optimizers import evolve, make_optimizer
from dse.problems import make_problem


class CountingModel:
    n_var, n_obj = 2, 8

    def __init__(self):
        self.calls = 0
        self.fail = False

    def evaluate(self, x, return_as_dictionary):
        assert return_as_dictionary
        self.calls += len(x)
        if self.fail:
            raise ArithmeticError("model failure")
        return dict(F=x.sum(axis=1)[:, None] + np.arange(8),
                    G=x[:, :1] - 1, H=x[:, 1:] - .5)


@pytest.mark.parametrize("name,groups", [
    ("dtlz2", 4), ("dtlz5", 7), ("dtlz6", 7), ("dtlz7", 7), ("wfg3", 7),
    ("wfg4", 4), ("maf6", 4), ("maf8", 2), ("maf9", 3), ("maf13", 6)])
def test_50000_available_from_actual_frozen_groups_without_a_campaign(name, groups):
    record = json.loads((ROOT / f"reports/validation/benchmark_extension/frozen_benchmarks/{name}.json").read_text())
    actual_groups = record["selected"]["geometry"]["groups"]
    assert len(actual_groups) == groups
    allocations = split_budget(50000, len(actual_groups))
    assert sum(allocations) == 50000 and max(allocations) - min(allocations) <= 1
    model, costs = CountingModel(), ExecutionAccounting(50000)
    costs.preparation.evaluate(model, np.zeros((8, 2)), "specific_preparation")
    costs.verification.evaluate(model, np.ones((8, 2)), "frozen_payoff_verification")
    assert costs.optimization.remaining == 50000
    assert split_budget(costs.optimization.remaining, 1) == [50000]  # Full
    assert costs.summary()["physical_evaluations_this_run"] == model.calls == 16
    assert costs.summary()["individual_functions_this_run"] == 128


@pytest.mark.parametrize("budget,groups", [(0, 1), (True, 2), (10, 0), (1.5, 2)])
def test_invalid_allocation(budget, groups):
    with pytest.raises(ValueError):
        split_budget(budget, groups)


def test_policy_caps_available_capacity_at_50000():
    with pytest.raises(ValueError, match="50000"):
        ExecutionAccounting(50001)


def test_exact_full_vector_cache_counts_unique_misses_and_respects_batch_ceiling():
    model, ledger = CountingModel(), OptimizationLedger(3)
    x = np.array([[0., .5], [1., .5], [0., .5]])
    f, g, h = ledger.evaluate(model, x, "nbi_solver")
    assert model.calls == ledger.evaluations == 2 and ledger.cache_hits == 1
    assert f.shape == (3, 8) and g.shape == h.shape == (3, 1)
    ledger.ceiling = 2
    np.testing.assert_array_equal(ledger.evaluate(model, x, "nbi_finite_difference")[0], f)
    assert ledger.evaluations == 2 and ledger.cache_hits == 4
    with pytest.raises(BudgetExhausted):
        ledger.evaluate(model, [[.2, .3]], "nbi_solver")
    ledger.ceiling = None
    with pytest.raises(BudgetExhausted):
        ledger.evaluate(model, [[.2, .3], [.3, .4]], "nbi_solver")
    assert ledger.evaluations == model.calls == 2
    ledger.evaluate(model, [[.2, .3]], "nbi_solver")
    assert ledger.remaining == 0 and ledger.evaluations == model.calls == 3
    with pytest.raises(ValueError, match="different model"):
        ledger.evaluate(CountingModel(), x, "nbi_solver")


def test_postprocessing_requires_sealed_search_and_charges_only_unique_missing_vectors():
    model, costs = CountingModel(), ExecutionAccounting(50000)
    costs.verification.evaluate(model, [[0., .5]], "frozen_payoff_verification")
    costs.seed_optimization_cache(model)
    costs.optimization.evaluate(model, [[0., .5]], "nbi_solver")
    assert costs.optimization.evaluations == 0 and costs.optimization.cache_hits == 1
    costs.optimization.evaluate(model, [[.2, .5]], "nbi_solver")
    with pytest.raises(RuntimeError, match="after optimization"):
        costs.final_vectors(model, [[.4, .5]])
    costs.optimization.closed = True
    f, _, _ = costs.final_vectors(model, [[0., .5], [.2, .5], [.4, .5], [.4, .5]])
    assert f.shape == (4, 8)
    assert costs.optimization.evaluations == costs.reevaluation.evaluations == 1
    assert costs.optimization.remaining == 49999
    summary = costs.summary()
    assert summary["physical_evaluations_this_run"] == model.calls == 3
    assert summary["individual_functions_this_run"] == 24
    assert summary["output_cache_hits"] == 3
    costs.final_vectors(model, [[.4, .5]])
    assert model.calls == 3
    with pytest.raises(RuntimeError, match="ended"):
        costs.optimization.evaluate(model, [[.7, .8]], "nbi_solver")


def test_failed_physical_calls_are_charged_and_cannot_overspend():
    model, ledger = CountingModel(), OptimizationLedger(1)
    model.fail = True
    with pytest.raises(ArithmeticError):
        ledger.evaluate(model, [[.1, .2]], "nbi_solver")
    assert ledger.evaluations == model.calls == 1 and not ledger.cache
    with pytest.raises(BudgetExhausted):
        ledger.evaluate(model, [[.1, .2]], "nbi_solver")
    assert model.calls == 1


def test_early_evolution_stop_and_population_initialization_are_honest():
    problem = make_problem(yaml.safe_load((ROOT / "configs/problems/dtlz2.yaml").read_text()))
    ledger = OptimizationLedger(67)
    algorithm = make_optimizer("NSGA-II", problem, range(8), ledger, 8, 17)
    ask = algorithm.ask
    with patch.object(algorithm, "ask", side_effect=[ask(), None]):
        decisions = evolve(algorithm, 67)
    assert len(decisions) == ledger.evaluations == 8
    assert ledger.phases == {"optimization_initialization": 8}
    assert algorithm.budget_stop_reason == "optimizer_stopped_early"
    assert ledger.remaining == 59
    other = make_optimizer("NSGA-II", problem, range(8), OptimizationLedger(7), 8, 17)
    assert evolve(other, 7).shape == (0, problem.n_var)
    assert other.problem.ledger.evaluations == 0


def test_nbi_numeric_derivatives_charge_only_new_complete_model_vectors():
    record = json.loads((ROOT / "reports/validation/benchmark_extension/frozen_benchmarks/dtlz5.json").read_text())
    problem = make_problem(yaml.safe_load((ROOT / "configs/problems/dtlz5.yaml").read_text()))
    selected = record["selected"]
    # Stored anchors, no new minimization or payoff preparation.
    x = np.asarray(selected["anchor_x"])
    payoff = np.asarray(selected["payoff"])
    costs = ExecutionAccounting(67)
    costs.verification.evaluate(problem, x, "frozen_payoff_verification")
    costs.seed_optimization_cache(problem)
    solve(problem, (0, 7), x, payoff, [.5, .5], costs.optimization, maxiter=2)
    ledger = costs.optimization
    assert 0 < ledger.evaluations <= 67
    assert ledger.phases["nbi_finite_difference"] > 0
    assert ledger.jacobians > 0 and ledger.gradients >= ledger.jacobians
    assert ledger.cache_hits > 0 and ledger.solver_calls == 1
    assert costs.verification.evaluations == 8
    assert costs.summary()["individual_functions_this_run"] == 8 * (8 + ledger.evaluations)
