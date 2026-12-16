import importlib.util
import json

import numpy as np
import pytest
import yaml

from dse.adaptive_dsc import DEFAULT_STORE, POLICY
from dse.environment import ROOT

pytestmark = pytest.mark.adaptive_mola_pilot


def driver():
    spec = importlib.util.spec_from_file_location(
        "task_adaptive_pilot_driver", ROOT / "scripts/validate_adaptive_performance.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def configuration(path, name, algorithm, condition, budget=997):
    cfg = dict(
        schema=1,
        mode="pilot",
        problem=name,
        algorithm=algorithm,
        condition=condition,
        seed=202612151,
        budget=budget,
        population=48,
        payoff_policy=POLICY,
        payoff_store=DEFAULT_STORE,
        compute_metrics=False,
        checkpoint_interval_evaluations=5000,
    )
    if algorithm == "MOLA":
        cfg["mola_parameters"] = dict(
            refinement=0.4, grids=30, archive_size=100, checkpoint_interval=1000
        )
    path.write_text(yaml.safe_dump(cfg))
    return path


@pytest.mark.parametrize("algorithm", ["NSGA-II", "NSGA-III", "MOEA/D", "MOLA"])
def test_four_algorithms_use_frozen_adaptive_payoff_without_preparation(tmp_path, algorithm):
    module = driver()
    path = configuration(tmp_path / "cfg.yaml", "maf13", algorithm, "DSC")
    job = dict(
        config=str(path),
        output=str(tmp_path / "run"),
        evidence=str(tmp_path / "evidence.json"),
        preflight=False,
    )
    result = module.execute_case(job)
    assert result["phase"] == "completed" and not result["failure"]
    receipt = json.loads((tmp_path / "evidence.json").read_text())
    assert receipt["audit"]["optimization_queries"] == 997
    assert receipt["search"]["cumulative_physical_queries_verified"] == 1005
    assert receipt["result"]["run_preparation_queries"] == 0


def test_mola_resume_keeps_exact_trajectory_and_cumulative_model_counter(tmp_path):
    module = driver()
    path = configuration(tmp_path / "cfg.yaml", "maf13", "MOLA", "DSC")
    job = dict(
        config=str(path),
        output=str(tmp_path / "resumed"),
        evidence=str(tmp_path / "paused.json"),
        preflight=False,
        stop_after=167,
    )
    interrupted = module.execute_case(job)
    assert interrupted["phase"] == "paused_at_checkpoint" and interrupted["failure"] is None
    job.pop("stop_after")
    completed = module.execute_case(job)
    assert completed["phase"] == "completed" and not completed["failure"]
    direct = dict(
        config=str(path),
        output=str(tmp_path / "direct"),
        evidence=str(tmp_path / "direct.json"),
        preflight=False,
    )
    assert module.execute_case(direct)["phase"] == "completed"
    for file in ("history.npz", "solutions.npz"):
        with np.load(tmp_path / "resumed" / file) as a, np.load(tmp_path / "direct" / file) as b:
            for key in a.files:
                np.testing.assert_array_equal(a[key], b[key])
