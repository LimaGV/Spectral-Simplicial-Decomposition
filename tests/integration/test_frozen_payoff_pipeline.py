import importlib.util
import json
from unittest.mock import patch

import numpy as np
import pytest
import yaml

from dse.budget import Ledger
from dse.environment import ROOT
from dse.payoff_archive import migrate_snapshot
from dse.payoff_candidates import HISTORICAL_POLICY, POLICY, Settings
from dse.payoff_selection import prepare_selection
from dse.payoff_store import freeze_selection, load_selected, restore_for_run
from dse.problems import make_problem
from dse.runner import campaign_gate, read_config, run


def prepared(store, settings=None):
    spec = yaml.safe_load((ROOT / "configs/problems/dtlz5.yaml").read_text())
    problem = make_problem(spec)
    settings = settings or Settings(max_payoffs=1, max_candidates_per_objective=1)
    result = prepare_selection("dtlz5", problem, settings)
    record = freeze_selection(store, "dtlz5", spec, result)
    return spec, problem, result, record


def config(path, store, **overrides):
    cfg = {"schema": 1, "mode": "smoke", "problem": "dtlz5", "algorithm": "NSGA-II",
           "condition": "DSE", "seed": 197313, "budget": 64, "population": 8,
           "payoff_policy": POLICY, "payoff_store": str(store), "compute_metrics": False,
           "nbi_partitions": 1, "nbi_maxiter": 2}
    cfg.update(overrides)
    path.write_text(yaml.safe_dump(cfg), encoding="utf-8")
    return path


def test_actual_model_queries_match_preparation_and_restore_counters(tmp_path):
    spec = yaml.safe_load((ROOT / "configs/problems/dtlz5.yaml").read_text())
    p = make_problem(spec)
    original, called = p._evaluate, [0]
    def counted(x, out, *args, **kwargs):
        called[0] += len(x)
        return original(x, out, *args, **kwargs)
    p._evaluate = counted
    r = prepare_selection("dtlz5", p, Settings(max_payoffs=1, max_candidates_per_objective=1))
    assert called[0] == r["costs"]["ledger"]["evaluations"] == 16
    assert r["costs"]["ledger"]["phases"] == {"anchor_search": 8, "candidate_verification": 8}
    record = freeze_selection(tmp_path, "dtlz5", spec, r)
    with patch("dse.payoff_selection.select_cover", side_effect=AssertionError("must reuse frozen groups")):
        loaded = load_selected(tmp_path, "dtlz5", spec)
        assert called[0] == 16
        ledger = Ledger(8)
        _, payoff, _, _, groups, _, _ = restore_for_run(loaded, p, ledger)
    assert called[0] == 24 and ledger.evaluations == 8
    assert ledger.phases == {"frozen_payoff_verification": 8}
    np.testing.assert_array_equal(payoff, record["selected"]["payoff"])
    assert len(groups) == 7


def test_only_one_active_record_and_repeated_identical_selection_is_idempotent(tmp_path):
    spec, _, result, first = prepared(tmp_path)
    repeated = freeze_selection(tmp_path, "dtlz5", spec, result)
    assert repeated["record_sha256"] == first["record_sha256"]
    assert len(list((tmp_path / "dtlz5").glob("active.json"))) == 1
    assert len(list((tmp_path / "dtlz5").glob("selected-*.json"))) == 1
    other = prepare_selection("dtlz5", make_problem(spec), Settings(max_payoffs=1, max_candidates_per_objective=1, generation_seed=13))
    with pytest.raises(FileExistsError, match="active payoff"):
        freeze_selection(tmp_path, "dtlz5", spec, other)
    assert load_selected(tmp_path, "dtlz5", spec)["selection_id"] == first["selection_id"]


def test_selection_id_excludes_measured_timing_but_record_retains_original_cost(tmp_path):
    spec, _, result, original = prepared(tmp_path)
    result["costs"]["cpu_seconds"] += 5.
    same = freeze_selection(tmp_path, "dtlz5", spec, result)
    assert same["selection_id"] == original["selection_id"]
    assert same["costs"]["cpu_seconds"] == original["costs"]["cpu_seconds"]


def test_corrupted_record_is_rejected_without_model_evaluation(tmp_path):
    spec, p, _, _ = prepared(tmp_path)
    pointer = json.loads((tmp_path / "dtlz5/active.json").read_text())
    file = tmp_path / "dtlz5" / pointer["record"]
    record = json.loads(file.read_text())
    record["selected"]["payoff"][0][0] += 1
    file.write_text(json.dumps(record))
    with patch.object(p, "evaluate", side_effect=AssertionError("no query on corrupt load")):
        with pytest.raises(ValueError, match="Corrupt"):
            load_selected(tmp_path, "dtlz5", spec)


def test_wrong_instance_or_changed_spec_is_rejected(tmp_path):
    spec, _, _, _ = prepared(tmp_path)
    spec["n_variables"] += 1
    with pytest.raises(ValueError, match="differ|Malformed frozen decisions/payoff"):
        load_selected(tmp_path, "dtlz5", spec)


def test_blocked_selection_never_creates_an_active_record(tmp_path):
    spec = yaml.safe_load((ROOT / "configs/problems/dtlz5.yaml").read_text())
    r = prepare_selection("dtlz5", make_problem(spec), Settings(model_query_limit=8))
    assert r["status"] == "BLOCKED" and r["winner"] is None
    with pytest.raises(ValueError, match="blocked"):
        freeze_selection(tmp_path, "dtlz5", spec, r)
    assert not (tmp_path / "dtlz5/active.json").exists()


def test_all_four_algorithms_full_and_dse_share_exactly_one_frozen_payoff(tmp_path):
    store = tmp_path / "payoffs"
    _, _, _, record = prepared(store)
    identifiers, digests = set(), set()
    for i, algorithm in enumerate(("NSGA-II", "NSGA-III", "MOEA/D", "NBI")):
        for condition in ("Full", "DSE"):
            path = config(tmp_path / "run.yaml", store, algorithm=algorithm, condition=condition, seed=197313 + i)
            result = run(path, tmp_path / f"{i}-{condition}")
            identifiers.add(result["selected_payoff_id"])
            digests.add(result["selected_payoff_record"])
            assert result["frozen_verification_queries"] == 8
            assert result["shared_preparation_queries"] == 16
            assert result["standalone_application_evaluations_estimate"] == result["physical_evaluations_this_run"] + 16
            assert result["physical_evaluations_this_run"] == result["optimization_evaluations"] + 8
            assert result["evaluations_consumed"] <= 64
            if algorithm != "NBI":
                assert result["evaluations_consumed"] == 64
            assert result["igd_plus"] is result["hypervolume"] is None
            if condition == "DSE":
                assert result["objective_groups"] == record["selected"]["geometry"]["groups"]
                assert result["reused_decomposition"]
            with np.load(tmp_path / f"{i}-{condition}" / "decomposition.npz") as arrays:
                np.testing.assert_array_equal(arrays["payoff"], record["selected"]["payoff"])
    assert identifiers == {record["selection_id"]} and digests == {record["record_sha256"]}


def test_resume_does_not_repeat_frozen_verification_or_shared_preparation(tmp_path):
    store = tmp_path / "payoffs"
    prepared(store)
    path = config(tmp_path / "resume.yaml", store, budget=67)
    with pytest.raises(InterruptedError):
        run(path, tmp_path / "resumed", stop_after=24)
    resumed = run(path, tmp_path / "resumed", resume=True)
    direct = run(path, tmp_path / "direct")
    assert direct["evaluations_consumed"] == resumed["evaluations_consumed"] == 67
    assert resumed["frozen_verification_queries"] == 8
    assert resumed["selected_payoff_id"] == direct["selected_payoff_id"]
    with np.load(tmp_path / "resumed/solutions.npz") as a, np.load(tmp_path / "direct/solutions.npz") as b:
        np.testing.assert_array_equal(a["X"], b["X"])
        np.testing.assert_array_equal(a["F"], b["F"])


def test_campaign_stays_blocked_by_remaining_scientific_readiness():
    with patch("dse.runner.load_selected", side_effect=AssertionError("not a selection action")):
        with pytest.raises(RuntimeError, match="Final campaign disabled"):
            campaign_gate({"mode": "campaign", "payoff_policy": POLICY}, True)


def test_legacy_policy_cannot_bypass_new_campaign_protocol_even_with_ready_flags():
    protocol = {"campaign_enabled": True, "payoff_policy": POLICY, "new_seeds": [1]}
    with patch("dse.runner.yaml.safe_load", return_value=protocol), \
            patch("dse.runner.json.loads", return_value={"ready": True, "blockers": []}):
        with pytest.raises(RuntimeError, match="payoff policy differs"):
            campaign_gate({"mode": "campaign", "payoff_policy": HISTORICAL_POLICY, "budget": 50000, "seed": 1}, True)


def test_historical_policy_remains_explicit_for_legacy_smoke_configs(tmp_path):
    cfg, _ = read_config(ROOT / "configs/smoke_test.yaml")
    assert cfg["payoff_policy"] == HISTORICAL_POLICY
    cfg.update(budget=16, compute_metrics=False)
    path = tmp_path / "legacy.yaml"
    path.write_text(yaml.safe_dump(cfg))
    with patch("dse.runner.load_selected", side_effect=AssertionError("historical path must not load frozen")):
        result = run(path, tmp_path / "historical")
    assert result["payoff_policy"] == HISTORICAL_POLICY and result["selected_payoff_id"] is None


def test_new_configs_default_to_frozen_geometric_policy(tmp_path):
    path = config(tmp_path / "new.yaml", tmp_path / "registry")
    cfg = yaml.safe_load(path.read_text())
    del cfg["payoff_policy"]
    path.write_text(yaml.safe_dump(cfg))
    normalized, _ = read_config(path)
    assert normalized["payoff_policy"] == POLICY


def test_pinned_archive_copy_preserves_payload_cost_and_records_new_source_identity(tmp_path):
    source = importlib.util.spec_from_file_location("payoff_import_driver", ROOT / "scripts/prepare_geometric_payoffs.py")
    module = importlib.util.module_from_spec(source)
    source.loader.exec_module(module)
    record = json.loads((ROOT / "reports/validation/benchmark_extension/frozen_benchmarks/dtlz5.json").read_text())
    spec = yaml.safe_load((ROOT / "configs/problems/dtlz5.yaml").read_text())
    with patch.object(module, "prepare_selection", side_effect=AssertionError("must not rerun selection")), \
            patch.object(module, "make_problem", side_effect=AssertionError("must not evaluate a model")):
        with pytest.raises(ValueError, match="differ"):
            module.import_snapshot(tmp_path, "dtlz5", spec, record)
        imported = migrate_snapshot(tmp_path, "dtlz5", spec, record)
    assert imported["migration_source"]["record_sha256"] == record["record_sha256"]
    assert imported["selected"] == record["selected"]
    assert imported["costs"] == record["costs"]
    assert load_selected(tmp_path, "dtlz5", spec)["selection_id"] == imported["selection_id"]


@pytest.mark.parametrize("policy,budget", [("unknown-policy", 64), (POLICY, 0)])
def test_invalid_policy_or_insufficient_runtime_budget(tmp_path, policy, budget):
    path = config(tmp_path / "bad.yaml", tmp_path / "unused", payoff_policy=policy, budget=budget)
    with pytest.raises(ValueError):
        read_config(path)
