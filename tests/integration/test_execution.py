import json

import numpy as np
import pytest
import yaml

from dse.budget import Ledger
from dse.checkpoint import load, save
from dse.environment import ROOT
from dse.optimizers import evolve, make_optimizer
from dse.problems import make_problem
from dse.runner import campaign_gate, read_config, run, run_batch
from dse._legacy.turning import DATA


@pytest.mark.parametrize("algorithm", ["NSGA-II", "NSGA-III", "MOEA/D"])
def test_optimizer_exact_nonmultiple_budget(algorithm):
    spec = yaml.safe_load((ROOT / "configs/problems/dtlz2.yaml").read_text())
    problem = make_problem(spec)
    ledger = Ledger(59)
    optimizer = make_optimizer(algorithm, problem, tuple(range(8)), ledger, 12, 75431)
    if algorithm == "MOEA/D":
        from pymoo.decomposition.tchebicheff import Tchebicheff
        assert isinstance(optimizer.decomposition, Tchebicheff)
    decisions = evolve(optimizer, 59)
    assert ledger.evaluations == optimizer.evaluator.n_eval == 59
    assert len(decisions) == 12 and ledger.individual_functions == 59 * 8


@pytest.mark.parametrize("algorithm", ["NSGA-II", "NSGA-III", "MOEA/D"])
def test_resume_matches_uninterrupted_and_protects_results(tmp_path, algorithm):
    cfg = yaml.safe_load((ROOT / "configs/smoke_test.yaml").read_text())
    cfg.update(algorithm=algorithm, budget=59)
    config = tmp_path / "run.yaml"
    config.write_text(yaml.safe_dump(cfg))
    baseline = run(config, tmp_path / "baseline")
    with pytest.raises(InterruptedError):
        run(config, tmp_path / "resumed", stop_after=24)
    resumed = run(config, tmp_path / "resumed", resume=True)
    assert baseline["evaluations_consumed"] == resumed["evaluations_consumed"] == 59
    with np.load(tmp_path / "baseline/solutions.npz") as a, np.load(tmp_path / "resumed/solutions.npz") as b:
        np.testing.assert_array_equal(a["X"], b["X"])
        np.testing.assert_array_equal(a["F"], b["F"])
    assert run(config, tmp_path / "resumed", resume=True)["identity"] == resumed["identity"]
    with pytest.raises(FileExistsError):
        run(config, tmp_path / "resumed")
    cfg["seed"] += 1
    config.write_text(yaml.safe_dump(cfg))
    with pytest.raises(FileExistsError):
        run(config, tmp_path / "resumed", resume=True)


def test_checkpoint_identity_and_corruption(tmp_path):
    save(tmp_path, "a", {"state": [1, 2, 3]})
    assert load(tmp_path, "a") == {"state": [1, 2, 3]}
    with pytest.raises(ValueError, match="differs"):
        load(tmp_path, "b")
    metadata = json.loads((tmp_path / "checkpoint.json").read_text())
    (tmp_path / metadata["payload"]).write_bytes(b"corrupted")
    with pytest.raises(ValueError, match="Corrupt"):
        load(tmp_path, "a")


def test_controlled_parallel_independent_runs(tmp_path):
    cfg = yaml.safe_load((ROOT / "configs/smoke_test.yaml").read_text())
    cfg["budget"] = 24
    config = tmp_path / "parallel.yaml"
    config.write_text(yaml.safe_dump(cfg))
    results = run_batch([(config, tmp_path / "one"), (config, tmp_path / "two")], workers=2)
    assert [r["evaluations_consumed"] for r in results] == [24, 24]
    with pytest.raises(ValueError):
        run_batch([], workers=3)


def test_campaign_gate_and_config_rejections(tmp_path):
    config, _ = read_config(ROOT / "configs/smoke_test.yaml")
    config["mode"] = "campaign"
    for explicit in (False, True):
        with pytest.raises(RuntimeError, match="disabled"):
            campaign_gate(config, explicit)
    config["mode"], config["budget"] = "smoke", 50000
    path = tmp_path / "bad.yaml"
    path.write_text(yaml.safe_dump(config))
    with pytest.raises(ValueError, match="capped"):
        read_config(path)


def test_twelve_registered_specs_and_seed_disjointness():
    specs = list((ROOT / "configs/problems").glob("*.yaml"))
    assert len(specs) == 12
    for path in specs:
        spec = yaml.safe_load(path.read_text())
        assert spec["n_objectives"] == 8
        assert len(spec["lower_bounds"]) == len(spec["upper_bounds"]) == spec["n_variables"]
        if spec["name"] != "turning":
            p = make_problem(spec)
            output = p.evaluate(np.atleast_2d((p.xl + p.xu) / 2), return_values_of=["F"])
            assert output.shape == (1, 8) and np.isfinite(output).all()
    protocol = yaml.safe_load((ROOT / "configs/experiment.yaml").read_text())
    assert len(set(protocol["new_seeds"])) == 30 and protocol["budget_total"] == 50000
    assert protocol["campaign_enabled"] is False and protocol["ablations"] is False
    audit = ROOT / "reports/local/seed_audit.json"
    if audit.exists():
        data = json.loads(audit.read_text())
        assert set(data["historical_seeds"]).isdisjoint(protocol["new_seeds"])


@pytest.mark.local_data
@pytest.mark.skipif(not DATA.exists(), reason="Recovered industrial data unavailable")
@pytest.mark.parametrize("algorithm", ["NSGA-II", "NSGA-III", "MOEA/D"])
def test_dse_original_domain_total_budget_and_global_archive(tmp_path, algorithm):
    cfg = yaml.safe_load((ROOT / "configs/smoke_dse.yaml").read_text())
    cfg["algorithm"] = algorithm
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(cfg))
    result = run(path, tmp_path / "dse")
    assert result["evaluations_consumed"] == 104 and result["budget_total"] == 104
    assert result["counters"]["phases"]["payoff"] == 8
    assert result["counters"]["phases"]["optimization"] == 96
    assert result["n_simplices"] == 3 and result["spectral_dimension"] == 2
    with np.load(tmp_path / "dse/solutions.npz") as data:
        assert data["F"].shape[1] == 8 and data["G"].max() <= 1e-8
        assert np.all(np.linalg.norm(data["X"], axis=1) <= 2**.75 + 1e-10)
        from moocore import is_nondominated
        assert is_nondominated(data["nd_F"]).all()


@pytest.mark.local_data
@pytest.mark.skipif(not DATA.exists(), reason="Recovered industrial data unavailable")
def test_dse_resume_across_objective_groups(tmp_path):
    config = ROOT / "configs/smoke_dse.yaml"
    with pytest.raises(InterruptedError):
        run(config, tmp_path / "resumed", stop_after=50)
    resumed = run(config, tmp_path / "resumed", resume=True)
    direct = run(config, tmp_path / "direct")
    assert direct["evaluations_consumed"] == resumed["evaluations_consumed"] == 104
    with np.load(tmp_path / "resumed/solutions.npz") as a, np.load(tmp_path / "direct/solutions.npz") as b:
        np.testing.assert_array_equal(a["X"], b["X"])
        np.testing.assert_array_equal(a["F"], b["F"])
