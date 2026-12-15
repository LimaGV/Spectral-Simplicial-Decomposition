import csv
import importlib.util
import json
from unittest.mock import patch

import numpy as np
import pytest
import yaml

from dse.environment import ROOT
from dse.payoff_candidates import POLICY
from dse.runner import campaign_gate, run


def module(path, name):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def test_revised_campaign_has_1440_disabled_jobs_and_preserves_old_1820_manifest():
    protocol = yaml.safe_load((ROOT / "configs/experiment.yaml").read_text())
    rows = module("scripts/plan_campaign.py", "campaign_planner").campaign_rows(protocol)
    assert len(rows) == 1440 and sum(r["algorithm"] == "NBI" for r in rows) == 0
    assert all(r["budget"] == 50000 and r["enabled"] is False for r in rows)
    assert len({r["seed"] for r in rows if r["algorithm"] != "NBI"}) == 30
    assert {r["algorithm"] for r in rows} == {"NSGA-II", "NSGA-III", "MOEA/D"}
    assert {r["condition"] for r in rows} == {"Full", "DSC"}
    assert protocol["campaign_enabled"] is protocol["ablations"] is False
    with (ROOT / "reports/validation/references_and_metrics/campaign_plan.csv").open(newline="") as stream:
        manifest = list(csv.DictReader(stream))
    assert len(manifest) == 1820 and all(r["enabled"] == "False" for r in manifest)
    readiness = json.loads((ROOT / "configs/readiness.json").read_text())
    assert readiness["ready"] is False and len(readiness["blockers"]) >= 2
    with pytest.raises(RuntimeError):
        campaign_gate({"mode": "campaign", "payoff_policy": POLICY}, True)


@pytest.mark.parametrize("name", ["dtlz7", "wfg4"])
def test_new_problems_full_dse_all_algorithms_use_same_frozen_payoff(tmp_path, name):
    driver = module("scripts/prepare_geometric_payoffs.py", "extension_snapshot_import")
    record = json.loads((ROOT / f"reports/validation/benchmark_extension/frozen_benchmarks/{name}.json").read_text())
    spec = yaml.safe_load((ROOT / f"configs/problems/{name}.yaml").read_text())
    store = tmp_path / "store"
    driver.import_snapshot(store, name, spec, record)
    for i, algorithm in enumerate(("NSGA-II", "NSGA-III", "MOEA/D", "NBI")):
        for condition in ("Full", "DSE"):
            config = dict(schema=1, mode="smoke", problem=name, algorithm=algorithm, condition=condition,
                          seed=197313 + i, budget=96, population=8, payoff_policy=POLICY,
                          payoff_store=str(store), compute_metrics=False)
            path = tmp_path / "run.yaml"
            path.write_text(yaml.safe_dump(config))
            with patch("dse.payoff_selection.select_winner", side_effect=AssertionError("reuse frozen selection")):
                result = run(path, tmp_path / f"{i}-{condition}")
            assert result["selected_payoff_id"] == record["selection_id"]
            assert result["selected_payoff_record"] == record["record_sha256"]
            assert result["frozen_verification_queries"] == 8
            assert result["evaluations_consumed"] <= 96
            assert result["igd_plus"] is result["hypervolume"] is None
            if algorithm != "NBI":
                assert result["evaluations_consumed"] == 96
            if condition == "DSE":
                assert result["objective_groups"] == record["selected"]["geometry"]["groups"]
            with np.load(tmp_path / f"{i}-{condition}/decomposition.npz") as arrays:
                np.testing.assert_array_equal(arrays["payoff"], record["selected"]["payoff"])
