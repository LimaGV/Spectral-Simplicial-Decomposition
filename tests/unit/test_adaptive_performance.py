import importlib.util
import json
from unittest.mock import patch

import numpy as np
import pytest
import yaml

from dse.environment import ROOT
from dse.runner import read_config, campaign_gate
from dse.adaptive_dsc import POLICY
from dse.adaptive_performance import diagnose_igd

pytestmark = pytest.mark.adaptive_mola_pilot


def test_nsgaii_no_direction_factory_preserves_pinned_trajectory(tmp_path):
    spec = importlib.util.spec_from_file_location(
        "task_nsgaii_parity", ROOT / "scripts/validate_adaptive_performance.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    rows = module.nsgaii_parity(tmp_path, one=True)
    assert (
        len(rows) == 1
        and rows[0]["trajectories_identical"]
        and rows[0]["new_reference_direction_calls"] == 0
    )


@pytest.mark.parametrize("mode", ["smoke", "campaign"])
def test_mola_is_reactivated_only_in_pilot_mode(tmp_path, mode):
    path = tmp_path / "cfg.yaml"
    path.write_text(
        yaml.safe_dump(
            dict(
                schema=1,
                mode=mode,
                problem="dtlz1",
                condition="DSC",
                algorithm="MOLA",
                seed=1,
                budget=997,
                population=48,
                payoff_policy=POLICY,
            )
        )
    )
    with pytest.raises(ValueError):
        read_config(path)
    with pytest.raises(RuntimeError):
        campaign_gate(dict(mode="campaign", algorithm="MOLA"), True)


@pytest.mark.parametrize("change", [{"refinement": 0.5}, {"grids": 31}, {"archive_size": 101}])
def test_mola_pilot_rejects_tuning(tmp_path, change):
    path = tmp_path / "cfg.yaml"
    parameters = dict(refinement=0.4, grids=30, archive_size=100, checkpoint_interval=1000)
    parameters.update(change)
    path.write_text(
        yaml.safe_dump(
            dict(
                schema=1,
                mode="pilot",
                problem="maf13",
                condition="Full",
                algorithm="MOLA",
                seed=1,
                budget=997,
                population=48,
                payoff_policy=POLICY,
                mola_parameters=parameters,
            )
        )
    )
    with pytest.raises(ValueError, match="fixed"):
        read_config(path)


def test_history_igd_prefixes_are_synchronized_and_do_not_compute_hv_or_models(
    tmp_path, monkeypatch
):
    x = np.arange(8, dtype=float).reshape(-1, 1)
    f = np.eye(8)
    empty = np.empty((8, 0))
    np.savez(
        tmp_path / "history.npz",
        X=x,
        F=f,
        G=empty,
        H=empty,
        phase=np.array(["optimization"] * 8),
        group=np.repeat([0, 1], 4),
    )
    ids = [0, 4]
    np.savez(
        tmp_path / "solutions.npz",
        X=x[ids],
        F=f[ids],
        G=empty[ids],
        H=empty[ids],
        nd_X=x[ids],
        nd_F=f[ids],
    )
    np.savez(tmp_path / "reference.npz", F=f)
    result = dict(
        problem="dtlz2",
        condition="DSC",
        metric_reference_record="r",
        optimization_allocations=[4, 4],
        optimization_by_group=[
            dict(returned_decisions=1, objectives=[0, 1, 2, 3], allocated=4, consumed=4),
            dict(returned_decisions=1, objectives=[4, 5, 6, 7], allocated=4, consumed=4),
        ],
        igd_plus=1.0,
        hypervolume=0.1,
    )
    (tmp_path / "result.json").write_text(json.dumps(result))
    reference = dict(record_sha256="r", ideal=[0.0] * 8, nadir=[1.0] * 8)
    payoff = dict(
        selected=dict(
            geometry=dict(
                groups=[[0, 1, 2, 3], [4, 5, 6, 7]],
                dimension=3,
                maximum_overlap=0.0,
                minimum_edge=1.0,
            )
        )
    )
    monkeypatch.setattr("dse.adaptive_performance.MILESTONES", (2, 4, 8))
    with (
        patch("dse.metrics.hypervolume", side_effect=AssertionError("HV is a separate diagnostic")),
        patch("dse.budget.Ledger.evaluate", side_effect=AssertionError("no new models")),
    ):
        analysis = diagnose_igd(tmp_path, reference, tmp_path / "reference.npz", payoff)
    assert [r["prefix_counts"] for r in analysis["convergence"]] == [[1, 1], [2, 2], [4, 4]]
    assert analysis["archive_comparison"]["b_igd_plus"] == 0
    assert analysis["archive_comparison"]["b_hypervolume"] is None
    assert not analysis["violations"] and analysis["analysis_model_queries"] == 0
