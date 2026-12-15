import importlib.util
import json

import numpy as np
import pytest
import yaml

from dse.environment import ROOT
from dse.payoff_archive import migrate_snapshot
from dse.evolutionary_analysis import analyze_run
from dse.payoff_candidates import POLICY
from dse.reference_store import load_reference
from dse.runner import campaign_gate, read_config, run


def configuration(tmp_path, algorithm, *, interval=5000, name="maf9"):
    source = importlib.util.spec_from_file_location("evolutionary_test_import", ROOT / "scripts/prepare_geometric_payoffs.py")
    driver = importlib.util.module_from_spec(source)
    source.loader.exec_module(driver)
    record = json.loads((ROOT / f"reports/validation/benchmark_extension/frozen_benchmarks/{name}.json").read_text())
    spec = yaml.safe_load((ROOT / f"configs/problems/{name}.yaml").read_text())
    store = tmp_path / "payoffs"
    record = migrate_snapshot(store, name, spec, record)
    cfg = dict(schema=1, mode="smoke", problem=name, algorithm=algorithm, condition="DSE", seed=202612151,
               budget=193, population=8, payoff_policy=POLICY, payoff_store=str(store), compute_metrics=True,
               checkpoint_interval_evaluations=interval)
    path = tmp_path / f"{algorithm.replace('/', '')}-{interval}.yaml"
    path.write_text(yaml.safe_dump(cfg))
    return path, spec, record


@pytest.mark.parametrize("algorithm", ["NSGA-II", "NSGA-III", "MOEA/D"])
def test_pilot_mode_for_evolutionary_algorithms_and_final_campaign_stays_blocked(tmp_path, algorithm):
    path, _, _ = configuration(tmp_path, algorithm)
    cfg = yaml.safe_load(path.read_text())
    cfg.update(mode="pilot", budget=50000)
    path.write_text(yaml.safe_dump(cfg))
    assert read_config(path)[0]["budget"] == 50000
    cfg["mode"] = "campaign"
    with pytest.raises(RuntimeError):
        campaign_gate(cfg, True)


@pytest.mark.parametrize("algorithm", ["NSGA-II", "NSGA-III", "MOEA/D"])
def test_checkpoint_cadence_preserves_exact_trajectory_and_history_feasibility(tmp_path, algorithm):
    path, spec, payoff = configuration(tmp_path, algorithm)
    with pytest.raises(InterruptedError):
        run(path, tmp_path / "resumed", stop_after=17)
    resumed = run(path, tmp_path / "resumed", resume=True)
    direct = run(path, tmp_path / "direct")
    other, _, _ = configuration(tmp_path, algorithm, interval=1)
    frequent = run(other, tmp_path / "frequent")
    assert resumed["optimization_evaluations"] == direct["optimization_evaluations"] == 193
    assert resumed["physical_evaluations_this_run"] == 201
    with np.load(tmp_path / "resumed/history.npz") as a, np.load(tmp_path / "direct/history.npz") as b, np.load(tmp_path / "frequent/history.npz") as c:
        for key in ("X", "F", "G", "H", "phase", "group"):
            np.testing.assert_array_equal(a[key], b[key])
            np.testing.assert_array_equal(b[key], c[key])
        assert a["F"].shape == (193, 8) and a["G"].shape == (193, 1)
        assert (a["G"] <= 0).all() and len(np.unique(a["group"])) == 3
    reference, reference_path = load_reference("maf9", spec)
    analysis = analyze_run(tmp_path / "direct", reference, reference_path, payoff, milestones=(30, 100, 193))
    assert analysis["analysis_model_queries"] == 0 and not analysis["violations"]
    assert analysis["archive_comparison"]["a_decision_fitness_associations_correct"]
    assert frequent["objective_groups"] == direct["objective_groups"]
