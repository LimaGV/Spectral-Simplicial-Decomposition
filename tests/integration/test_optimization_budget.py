"""Resume and complete small searches without moving operational costs into search."""

import importlib.util
import json
from unittest.mock import patch

import numpy as np
import pytest
import yaml

from dse.environment import ROOT
from dse.payoff_archive import migrate_snapshot
from dse.execution_budget import BUDGET_POLICY, split_budget
from dse.payoff_candidates import POLICY
from dse.runner import run


def frozen_config(tmp_path, algorithm="NSGA-II", condition="DSE", name="dtlz5"):
    source = importlib.util.spec_from_file_location("budget_snapshot_import", ROOT / "scripts/prepare_geometric_payoffs.py")
    module = importlib.util.module_from_spec(source)
    source.loader.exec_module(module)
    record = json.loads((ROOT / f"reports/validation/benchmark_extension/frozen_benchmarks/{name}.json").read_text())
    spec = yaml.safe_load((ROOT / f"configs/problems/{name}.yaml").read_text())
    store = tmp_path / "store"
    record = migrate_snapshot(store, name, spec, record)
    config = dict(schema=1, mode="smoke", problem=name, algorithm=algorithm, condition=condition,
                  seed=197313, budget=67, population=8, payoff_policy=POLICY, payoff_store=str(store),
                  compute_metrics=False, nbi_partitions=1, nbi_maxiter=2)
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(config))
    return path, record


@pytest.mark.parametrize("algorithm", ["NSGA-II", "NSGA-III", "MOEA/D", "NBI"])
def test_continuous_and_resumed_search_keep_identical_physical_counters(tmp_path, algorithm):
    config, record = frozen_config(tmp_path, algorithm)
    with pytest.raises(InterruptedError):
        run(config, tmp_path / "resumed", stop_after=8)
    resumed = run(config, tmp_path / "resumed", resume=True)
    continuous = run(config, tmp_path / "continuous")
    for key in ("optimization_evaluations", "physical_evaluations_this_run", "individual_functions_this_run",
                "optimization_allocations", "optimization_by_group", "optimization_unused", "solver_status"):
        assert resumed[key] == continuous[key]
    for scope in resumed["physical_accounting"]["scopes"]:
        for key in ("evaluations", "individual_functions", "solver_calls", "gradients", "phases"):
            assert resumed["physical_accounting"]["scopes"][scope][key] == continuous["physical_accounting"]["scopes"][scope][key]
    assert resumed["frozen_verification_queries"] == 8
    assert resumed["shared_preparation"] == record["costs"]
    assert resumed["budget_policy"] == BUDGET_POLICY
    assert resumed["optimization_allocations"] == split_budget(67, len(record["selected"]["geometry"]["groups"]))
    with np.load(tmp_path / "resumed/solutions.npz") as a, np.load(tmp_path / "continuous/solutions.npz") as b:
        for key in a.files:
            np.testing.assert_array_equal(a[key], b[key])
    with np.load(tmp_path / "resumed/history.npz") as a, np.load(tmp_path / "continuous/history.npz") as b:
        for key in a.files:
            np.testing.assert_array_equal(a[key], b[key])
    assert run(config, tmp_path / "resumed", resume=True) == resumed


def test_unsafe_rollback_cannot_erase_queries_or_its_failure_receipt(tmp_path):
    config, _ = frozen_config(tmp_path)

    def fail_after_query(algorithm, allocation, checkpoint):
        ledger = algorithm.problem.ledger
        ledger.evaluate(algorithm.problem.original, np.full((1, algorithm.problem.n_var), .43))
        raise ArithmeticError("failure after physical model query before next checkpoint")

    with patch("dse.runner.evolve", side_effect=fail_after_query), pytest.raises(ArithmeticError):
        run(config, tmp_path / "failed")
    receipt = json.loads((tmp_path / "failed/timing_receipt.json").read_text())
    assert receipt["resume_safe"] is False
    assert receipt["physical_accounting"]["physical_evaluations_this_run"] == 9
    for _ in range(2):
        with pytest.raises(RuntimeError, match="unaccounted rollback"):
            run(config, tmp_path / "failed", resume=True)
        assert json.loads((tmp_path / "failed/timing_receipt.json").read_text()) == receipt


def test_missing_final_vector_is_paid_after_search_and_cannot_change_iterations(tmp_path):
    config, _ = frozen_config(tmp_path)

    def final_unknown(algorithm, allocation, checkpoint):
        assert not algorithm.problem.ledger.closed
        return np.full((1, algorithm.problem.n_var), .4321)

    with patch("dse.runner.evolve", side_effect=final_unknown):
        result = run(config, tmp_path / "post")
    assert result["optimization_evaluations"] == 0
    assert result["optimization_unused"] == 67
    assert result["additional_output_reevaluations"] == 1
    assert result["physical_evaluations_this_run"] == 9
    assert result["physical_accounting"]["scopes"]["optimization"]["optimization_closed"] is True
    assert all(g["consumed"] == 0 for g in result["optimization_by_group"])
