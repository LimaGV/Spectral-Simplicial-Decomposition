"""Actual MOLA integration on frozen payoffs, including constrained MaF9."""

import importlib.util
import json
import warnings
from unittest.mock import patch

import numpy as np
import pytest
import yaml

from dse.environment import ROOT
from dse.execution_budget import split_budget
from dse.payoff_candidates import POLICY
from dse.problems import make_problem
from dse.runner import campaign_gate, read_config, run, run_batch


def configuration(tmp_path, name, condition, seed=202612151):
    source = importlib.util.spec_from_file_location("mola_snapshot_import", ROOT / "scripts/prepare_geometric_payoffs.py")
    driver = importlib.util.module_from_spec(source)
    source.loader.exec_module(driver)
    record = json.loads((ROOT / f"reports/validation/benchmark_extension/frozen_benchmarks/{name}.json").read_text())
    spec = yaml.safe_load((ROOT / f"configs/problems/{name}.yaml").read_text())
    store = tmp_path / "store"
    driver.import_snapshot(store, name, spec, record)
    config = dict(schema=1, mode="smoke", problem=name, algorithm="MOLA", condition=condition,
                  seed=seed, budget=193, population=10, payoff_policy=POLICY, payoff_store=str(store),
                  compute_metrics=False, mola_parameters=dict(checkpoint_interval=10))
    path = tmp_path / f"{name}-{condition}-{seed}.yaml"
    path.write_text(yaml.safe_dump(config))
    return path, spec, record


@pytest.mark.parametrize("name", ["dtlz2", "dtlz7", "wfg4", "maf6", "maf8", "maf9"])
@pytest.mark.parametrize("condition", ["Full", "DSE"])
def test_pilot_problems_physical_queries_and_global_archive(tmp_path, name, condition):
    path, spec, record = configuration(tmp_path, name, condition)
    problem = make_problem(spec)
    original, calls = problem._evaluate, [0]

    def counted(x, out, *args, **kwargs):
        calls[0] += len(x)
        return original(x, out, *args, **kwargs)

    problem._evaluate = counted
    with patch("dse.runner.make_problem", return_value=problem):
        result = run(path, tmp_path / "result")
    assert result["optimization_evaluations"] == 193
    assert result["physical_evaluations_this_run"] == calls[0] == 201
    assert result["individual_functions_this_run"] == 1608
    assert result["additional_output_reevaluations"] == 0
    assert result["physical_accounting"]["shared_preparation_physical_evaluations_this_run"] == 0
    assert result["shared_preparation"] == record["costs"]
    assert result["memory_peak_rss_bytes"] > 0
    assert sum(g["consumed"] for g in result["optimization_by_group"]) == 193
    assert all(g["unused"] == 0 for g in result["optimization_by_group"])
    groups = record["selected"]["geometry"]["groups"] if condition == "DSE" else [range(8)]
    assert result["objective_groups"] == [list(g) for g in groups]
    assert result["optimization_allocations"] == split_budget(193, len(groups))
    assert all(g["archive_count"] <= g["archive_limit"] == 100 for g in result["mola"])
    with np.load(tmp_path / "result/solutions.npz") as data:
        out = problem.evaluate(data["X"], return_as_dictionary=True)
        np.testing.assert_array_equal(data["F"], out["F"])
        assert len(data["nd_X"]) > 0
        assert np.all(data["X"] >= problem.xl) and np.all(data["X"] <= problem.xu)
        if name == "maf9":
            assert not problem.invalid_mask(data["X"]).any()
            assert np.all(data["G"] <= 0)
        from moocore import is_nondominated
        assert is_nondominated(data["nd_F"]).all()


@pytest.mark.parametrize("condition", ["Full", "DSE"])
def test_checkpoint_resumes_exact_mola_trajectory(tmp_path, condition):
    path, _, _ = configuration(tmp_path, "maf9", condition)
    with pytest.raises(InterruptedError):
        run(path, tmp_path / "resumed", stop_after=17)
    resumed = run(path, tmp_path / "resumed", resume=True)
    direct = run(path, tmp_path / "direct")
    for key in ("optimization_by_group", "physical_evaluations_this_run", "mola", "objective_groups"):
        assert resumed[key] == direct[key]
    with np.load(tmp_path / "resumed/solutions.npz") as a, np.load(tmp_path / "direct/solutions.npz") as b:
        for key in a.files:
            np.testing.assert_array_equal(a[key], b[key])


def test_parallel_processes_preserve_independent_seeded_trajectories(tmp_path):
    jobs = []
    for seed in (202612151, 202612152):
        path, _, _ = configuration(tmp_path, "dtlz2", "Full", seed)
        jobs.append((path, tmp_path / f"parallel-{seed}"))
    with warnings.catch_warnings():
        warnings.simplefilter("error", DeprecationWarning)
        parallel = run_batch(jobs, workers=2)
    for (path, output), result in zip(jobs, parallel, strict=True):
        direct_output = tmp_path / f"direct-{result['seed']}"
        direct = run(path, direct_output)
        assert result["optimization_by_group"] == direct["optimization_by_group"]
        with np.load(output / "solutions.npz") as a, np.load(direct_output / "solutions.npz") as b:
            np.testing.assert_array_equal(a["X"], b["X"])
    with np.load(jobs[0][1] / "solutions.npz") as a, np.load(jobs[1][1] / "solutions.npz") as b:
        assert not np.array_equal(a["X"], b["X"])


def test_50000_pilot_is_allowed_but_conditional_campaign_cannot_be_enabled(tmp_path):
    path, _, _ = configuration(tmp_path, "dtlz2", "Full")
    cfg = yaml.safe_load(path.read_text())
    cfg.update(mode="pilot", budget=50000)
    path.write_text(yaml.safe_dump(cfg))
    assert read_config(path)[0]["budget"] == 50000
    cfg["mode"] = "campaign"
    with pytest.raises(RuntimeError, match="conditional"):
        campaign_gate(cfg, allow_campaign=True)


@pytest.mark.parametrize("name", ["dtlz5", "dtlz6", "wfg3", "maf13"])
def test_remaining_four_reduced_integration(tmp_path, name):
    for condition in ("Full", "DSE"):
        path, _, _ = configuration(tmp_path, name, condition)
        result = run(path, tmp_path / condition)
        assert result["optimization_evaluations"] == 193 and result["nondominated_count"] > 0
        assert result["physical_evaluations_this_run"] == 201
