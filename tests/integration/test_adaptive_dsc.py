import hashlib
import copy
import importlib.util
import json
import os
from unittest.mock import patch

import numpy as np
import pytest
import yaml

from dse.adaptive_dsc import ACTIVE, ALGORITHMS, DEFAULT_STORE, POLICY, load, restore
from dse.budget import Ledger
from dse.environment import ROOT
from dse.runner import read_config, run, campaign_gate
from dse.checkpoint import fingerprint


def test_active_protocol_and_manifest_have_1440_disabled_runs_and_old_seeds():
    protocol = yaml.safe_load((ROOT / "configs/experiment.yaml").read_text())
    assert protocol["active_instances"] == list(ACTIVE) and protocol["algorithms"] == list(
        ALGORITHMS
    )
    assert protocol["conditions"] == ["Full", "DSC"] and not protocol["campaign_enabled"]
    assert len(set(protocol["new_seeds"])) == 30
    spec = importlib.util.spec_from_file_location(
        "adaptive_planner", ROOT / "scripts/plan_campaign.py"
    )
    planner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(planner)
    rows = planner.campaign_rows(protocol)
    assert len(rows) == 1440 and sum(r["budget"] for r in rows) == 72000000
    assert all(r["enabled"] is False for r in rows)
    with pytest.raises(RuntimeError):
        campaign_gate(dict(mode="campaign", payoff_policy=POLICY, algorithm="NSGA-II"), True)


@pytest.mark.parametrize("name", ACTIVE)
def test_all_frozen_payoffs_restore_certified_anchors_and_robust_full_coverage(name):
    spec = yaml.safe_load((ROOT / f"configs/problems/{name}.yaml").read_text())
    from dse.problems import make_problem

    record = load(ROOT / DEFAULT_STORE, name, spec)
    ledger = Ledger(8)
    with patch("dse.adaptive_dsc.prepare", side_effect=AssertionError("must reuse frozen payoff")):
        _, p, _, _, groups, _, anchors = restore(record, make_problem(spec), ledger)
    assert ledger.evaluations == 8 and ledger.individual_functions == 64
    assert all(c["accepted"] for c in anchors) and set().union(*map(set, groups)) == set(range(8))
    np.testing.assert_array_equal(p, record["selected"]["payoff"])


@pytest.mark.parametrize("name", ["dtlz1", "dtlz2", "wfg4"])
@pytest.mark.parametrize("algorithm", ALGORITHMS)
def test_full_dsc_have_identical_trajectories_when_d_equals_seven(tmp_path, name, algorithm):
    # Two generations, metrics disabled: this tests execution identity, not performance.
    seed = 2026121599
    outputs = []
    results = []
    for condition in ("Full", "DSC"):
        cfg = dict(
            schema=1,
            mode="smoke",
            problem=name,
            algorithm=algorithm,
            condition=condition,
            seed=seed,
            budget=96,
            population=48,
            payoff_policy=POLICY,
            payoff_store=DEFAULT_STORE,
            compute_metrics=False,
            checkpoint_interval_evaluations=96,
        )
        path = tmp_path / f"{condition}.yaml"
        path.write_text(yaml.safe_dump(cfg))
        target = tmp_path / condition
        results.append(run(path, target))
        outputs.append(target)
    for file in ("history.npz", "solutions.npz"):
        with np.load(outputs[0] / file) as left, np.load(outputs[1] / file) as right:
            assert left.files == right.files
            for key in left.files:
                np.testing.assert_array_equal(left[key], right[key])
    assert all(
        r["objective_groups"] == [list(range(8))] and r["optimization_evaluations"] == 96
        for r in results
    )
    assert results[0]["selected_payoff_record"] == results[1]["selected_payoff_record"]
    receipts = os.environ.get("DSC_TRAJECTORY_RECEIPTS")
    if receipts:
        from pathlib import Path

        directory = Path(receipts)
        directory.mkdir(parents=True, exist_ok=True)
        with np.load(outputs[0] / "history.npz") as data:
            digest = hashlib.sha256(data["X"].tobytes() + data["F"].tobytes()).hexdigest()
        (directory / f"{name}-{algorithm.replace('/', '-')}.json").write_text(
            json.dumps(
                dict(
                    problem=name,
                    algorithm=algorithm,
                    seed=seed,
                    budget_per_condition=96,
                    population=48,
                    arrays_equal=True,
                    history_xf_sha256=digest,
                    compute_metrics=False,
                    performance_pilot=False,
                    actual_optimization_queries=sum(r["optimization_evaluations"] for r in results),
                    anchor_verification_queries=sum(
                        r["frozen_verification_queries"] for r in results
                    ),
                )
            ),
            encoding="utf-8",
        )


@pytest.mark.parametrize(
    "name",
    [
        pytest.param("dtlz6", id="distance6"),
        pytest.param("dtlz7", id="disconnected7"),
        pytest.param("maf6", id="distance_maf"),
        pytest.param("turning", id="industrial_registration"),
    ],
)
def test_excluded_instances_cannot_enter_current_executor(tmp_path, name):
    path = tmp_path / "inactive.yaml"
    path.write_text(
        yaml.safe_dump(
            dict(
                schema=1,
                mode="smoke",
                problem=name,
                algorithm="NSGA-II",
                condition="Full",
                seed=1,
                budget=48,
                population=48,
                payoff_policy=POLICY,
            )
        )
    )
    with pytest.raises(ValueError, match="inactive"):
        read_config(path)


@pytest.mark.parametrize(
    "algorithm",
    [pytest.param("NBI", id="preserved_solver_a"), pytest.param("MOLA", id="preserved_solver_b")],
)
def test_preserved_algorithms_are_inactive_in_adaptive_scope(tmp_path, algorithm):
    path = tmp_path / "inactive.yaml"
    path.write_text(
        yaml.safe_dump(
            dict(
                schema=1,
                mode="smoke",
                problem="dtlz1",
                algorithm=algorithm,
                condition="DSC",
                seed=1,
                budget=48,
                population=48,
                payoff_policy=POLICY,
            )
        )
    )
    with pytest.raises(ValueError, match="active algorithms"):
        read_config(path)


@pytest.mark.parametrize("condition", ["Full", "DSC"])
def test_new_run_defaults_to_adaptive_policy_for_both_conditions(tmp_path, condition):
    path = tmp_path / "default.yaml"
    path.write_text(
        yaml.safe_dump(
            dict(
                schema=1,
                mode="smoke",
                problem="dtlz1",
                algorithm="NSGA-II",
                condition=condition,
                seed=1,
                budget=96,
                population=48,
            )
        )
    )
    cfg, _ = read_config(path)
    assert cfg["payoff_policy"] == POLICY and cfg["payoff_store"] == DEFAULT_STORE


@pytest.mark.parametrize("change", ["normalization", "digest", "uncertified"])
def test_store_rejects_changed_normalization_metadata_or_certificate_before_model_queries(
    tmp_path, change
):
    spec = yaml.safe_load((ROOT / "configs/problems/dtlz1.yaml").read_text())
    record = copy.deepcopy(load(ROOT / DEFAULT_STORE, "dtlz1", spec))
    if change == "normalization":
        record["normalization"]["nadir"][0] = 1.0
    elif change == "uncertified":
        record["selected"]["anchors"][0]["global_pareto_efficiency"] = False
    digest = fingerprint({k: v for k, v in record.items() if k != "record_sha256"})
    record["record_sha256"] = "a" * 64 if change == "digest" else digest
    path = tmp_path / "dtlz1"
    path.mkdir()
    (path / "active.json").write_text(json.dumps(dict(record_sha256=digest)))
    (path / f"selected-{digest}.json").write_text(json.dumps(record))
    with patch(
        "dse.budget.Ledger.evaluate",
        side_effect=AssertionError("invalid metadata must not query model"),
    ):
        with pytest.raises(ValueError):
            load(tmp_path, "dtlz1", spec)
