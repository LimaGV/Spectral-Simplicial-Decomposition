import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest
import yaml

from dse import cumulative_analysis as analysis
from dse import cumulative_hv as hv
from dse import cumulative_pilot as pilot
from dse.environment import ROOT
from dse.history_protocols import sha256
from dse.metrics import gain_entropy, spacing
from dse.runner import read_config


def test_plan_is_192_independent_fresh_runs_and_uses_only_frozen_B(tmp_path):
    jobs = pilot.plan(tmp_path / "study")
    assert len(jobs) == len({j["output"] for j in jobs}) == 192
    assert sum(j["config"]["budget"] for j in jobs) == 9600000
    for job in jobs:
        cfg = job["config"]
        path = tmp_path / "config.yaml"
        path.write_text(yaml.safe_dump(cfg))
        checked, spec = read_config(path)
        assert checked["mode"] == "pilot" and checked["compute_metrics"] is False
        assert spec["n_objectives"] == 8
        assert job["groups"] == (
            [list(range(8))]
            if cfg["condition"] == "Full"
            else pilot.frozen_design(cfg["problem"])["groups"]
        )
        assert Path(job["output"]).is_relative_to(tmp_path / "study/raw/search")
    assert not pilot.settings()["campaign_enabled"]


def test_bind_all_eight_frozen_designs_without_geometry_or_reference_search():
    for name in pilot.settings()["benchmarks"]:
        d = pilot.frozen_design(name)
        payoff = json.loads((ROOT / d["frozen_record"]).read_text())
        points = np.asarray(payoff["selected"]["geometry"]["projection"])
        groups, _ = pilot.bind_design(d, payoff, points)
        assert [list(g) for g in groups] == d["groups"]
        with pytest.raises(ValueError, match="projection differs"):
            pilot.bind_design(d, payoff, points + 1)


def test_known_reference_boundary_is_reported_as_noncompliant():
    r = pilot.reference_boundary_report()
    assert r["held_out_boundary_compliant"] is False
    assert r["empirical_scale_cases"] == ["dtlz5", "wfg3"]
    assert r["reference_used_by_diversity_selector"] is False


def test_reused_implementation_bytes_match_history_branch():
    assert (
        sha256(ROOT / "src/dse/history_protocols.py")
        == "87d66073104b3e5793fd5fd962234aabfd27d49ea00327056ee91e4e50724226"
    )
    assert (
        sha256(ROOT / "scripts/java/HistoryOracle.java")
        == "53a63608f8890cc7ceaf1ce2db781fa5324275de871de52d5ca2f47a128d31c1"
    )


def synthetic_sources(tmp_path):
    x = np.array([[0.0], [0.5], [1.0]])
    f = np.array([[0.0, 2.0] + [0.0] * 6, [1.0, 1.0] + [0.0] * 6, [2.0, 3.0] + [0.0] * 6])
    indices = np.arange(50000) % 3
    empty = np.empty((50000, 0))
    pair = dict(problem="dtlz1", algorithm="NSGA-II", seed=202612151)
    for condition in ("Full", "DSC"):
        output = tmp_path / condition
        output.mkdir()
        np.savez_compressed(
            output / "history.npz",
            X=x[indices],
            F=f[indices],
            G=empty,
            H=empty,
            phase=np.full(50000, "optimization"),
            group=np.zeros(50000, dtype=int),
        )
        # Natural archive lost the globally ND middle point: it must be recovered.
        np.savez_compressed(
            output / "solutions.npz",
            X=x[:1],
            F=f[:1],
            G=empty[:1],
            H=empty[:1],
            nd_X=x[:1],
            nd_F=f[:1],
        )
        pair[condition] = dict(
            output=condition,
            artifact_hashes={p.name: sha256(p) for p in output.iterdir()},
            result=dict(objective_groups=[list(range(8))], optimization_allocations=[50000]),
        )
    (tmp_path / "configs/problems").mkdir(parents=True)
    (tmp_path / "configs/problems/dtlz1.yaml").write_text(
        yaml.safe_dump(dict(n_variables=1, lower_bounds=[0.0], upper_bounds=[1.0]))
    )
    (tmp_path / "scripts/java").mkdir(parents=True)
    (tmp_path / "scripts/java/HistoryOracle.java").write_bytes(
        (ROOT / "scripts/java/HistoryOracle.java").read_bytes()
    )
    return pair, f


def test_global_archive_pipeline_recovers_lost_points_and_selects_before_reference(
    tmp_path, monkeypatch
):
    pair, f = synthetic_sources(tmp_path)
    (tmp_path / "study").mkdir()
    (tmp_path / "study/preparation.json").write_text(
        json.dumps(dict(frozen_inputs=dict(dtlz1=dict(normalization_reference_record="synthetic"))))
    )
    monkeypatch.setattr(analysis, "ROOT", tmp_path)
    monkeypatch.setattr(analysis, "REPORT", tmp_path / "study")
    monkeypatch.setattr(analysis, "code_hash", lambda: "synthetic")
    selected = []
    original = analysis.equal_cardinality

    def select(*args):
        selected.append(True)
        return original(*args)

    def reference(*args):
        assert selected
        np.savez(tmp_path / "ref.npz", F=f[:2])
        return dict(
            ideal=[0.0] * 8,
            nadir=[4.0] * 8,
            hv_reference_normalized=[1.1] * 8,
            record_sha256="synthetic",
            data_sha256="synthetic",
        ), tmp_path / "ref.npz"

    monkeypatch.setattr(analysis, "equal_cardinality", select)
    monkeypatch.setattr(analysis, "load_reference", reference)
    result = analysis.analyze_pair(pair)
    assert result["failure"] is None
    r = json.loads(next((tmp_path / "study/cases").glob("*.json")).read_text())
    assert r["no_decomposition_history_identical"]
    for condition in ("Full", "DSC"):
        c = r["conditions"][condition]
        assert c["integrity"]["conventional_count"] == 1
        assert c["protocols"]["history_nd"]["cardinality"] == 2
        assert c["protocols"]["history_nd"]["igd_plus"] == 0
        assert c["protocols"]["history_equal"]["cardinality"] == 2
        assert c["protocols"]["history_nd"]["hypervolume"] is None
        assert (
            c["protocols"]["history_nd"]["independent_pareto_check"]["unrepresented_nd_source_rows"]
            == 0
        )
    assert analysis.analyze_pair(pair)["reused"]
    (tmp_path / "Full/history.npz").write_bytes(b"changed")
    # Raw integrity must also be rechecked on pair assembly, not trusted from a derived cache.
    with pytest.raises(ValueError, match="hash differs"):
        analysis.history_archive(
            tmp_path / "Full", dict(n_variables=1), pair["Full"]["artifact_hashes"]
        )


def test_bounded_HV_is_separate_and_does_not_implicitly_repeat(tmp_path, monkeypatch):
    monkeypatch.setattr(hv, "REPORT", tmp_path)
    hv.run_hv()
    first = (tmp_path / "hv_allocation.json").read_bytes()
    hv.run_hv()
    assert (tmp_path / "hv_allocation.json").read_bytes() == first
    hv.run_hv(retry=True)
    assert json.loads((tmp_path / "hv_allocation.json").read_text())["allocations"] == 2
    status = json.loads((tmp_path / "hv_status.json").read_text())
    assert status["case_limit_seconds"] == 2 and status["stage_limit_seconds"] == 60


def test_complementary_indicators_and_missing_gains_keep_original_definitions():
    f = np.array([[0.0, 1.0] + [0.0] * 6, [0.4, 0.6] + [0.0] * 6, [1.0, 0.0] + [0.0] * 6])
    distances = np.abs(f[:, None, :] - f[None, :, :]).sum(axis=2)
    np.fill_diagonal(distances, np.inf)
    assert spacing(f) == pytest.approx(np.std(distances.min(axis=1), ddof=1))
    assert np.all(
        (gain_entropy(f, np.zeros(8), np.ones(8)) >= 0)
        & (gain_entropy(f, np.zeros(8), np.ones(8)) <= 1)
    )
    assert analysis.relative_gain(2.0, 1.0) == 50.0
    assert analysis.relative_gain(1.0, 2.0, True) == 100.0
    assert analysis.relative_gain(0.0, 1.0) is None
    assert analysis.relative_gain(None, 1.0) is None


def test_executor_default_prepares_only_and_publication_requires_validation():
    path = ROOT / "scripts/run_cumulative_archive_pilot.py"
    spec = importlib.util.spec_from_file_location("cumulative_executor", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert "AGENTS.md" not in module.OWNED_FILES
    assert not any(p.startswith((".codex/", ".serena/")) for p in module.OWNED_FILES)
    assert (
        module.memory_status()["available_bytes"] is None
        or module.memory_status()["available_bytes"] > 0
    )


def test_search_wrapper_and_completed_receipt_recovery_without_new_model_queries(
    tmp_path, monkeypatch
):
    job = pilot.plan()[1]
    job["output"] = str(tmp_path / "study/raw/search" / job["key"])
    points = np.zeros((8, 7))
    import hashlib

    design = dict(
        payoff_record="frozen",
        groups=job["groups"],
        pair_overlaps=[],
        projection_sha256=hashlib.sha256(points.tobytes()).hexdigest(),
    )
    payoff = dict(record_sha256="frozen", selected=dict(geometry=dict(groups=job["groups"])))
    monkeypatch.setattr(pilot, "ROOT", tmp_path)
    monkeypatch.setattr(pilot, "REPORT", tmp_path / "study")
    monkeypatch.setattr(pilot, "plan", lambda: [job])
    monkeypatch.setattr(pilot, "code_hash", lambda: "synthetic")
    monkeypatch.setattr(pilot, "load_payoff", lambda *a: payoff)
    monkeypatch.setattr(pilot, "frozen_design", lambda *a: design)
    monkeypatch.setattr(pilot, "audit_output", lambda *a: dict(synthetic=True))

    class Model:
        def _evaluate(self, x, out):
            return None

    model = Model()
    monkeypatch.setattr(pilot, "make_problem", lambda *a: model)
    spec = tmp_path / "configs/problems/dtlz1.yaml"
    spec.parent.mkdir(parents=True)
    spec.write_text("{}")
    result = dict(
        optimization_evaluations=50000,
        frozen_verification_queries=8,
        run_preparation_queries=0,
        physical_evaluations_this_run=50008,
        additional_output_reevaluations=0,
        objective_groups=job["groups"],
        igd_plus=None,
        hypervolume=None,
        spacing=None,
        gain_entropy=None,
    )

    def backend(config_path, out, resume):
        from dse import runner

        d = runner.load_coverage_design(job["config"], payoff)
        assert runner.bind_coverage_design(d, payoff, points)[0] == tuple(map(tuple, job["groups"]))
        if (out / "result.json").exists():
            assert resume
            return result
        assert not resume
        model._evaluate(np.zeros((50008, 1)), {})
        out.mkdir(parents=True)
        (out / "history.npz").write_bytes(b"synthetic-not-a-benchmark")
        (out / "solutions.npz").write_bytes(b"synthetic-not-a-benchmark")
        (out / "result.json").write_text(json.dumps(result))
        return result

    monkeypatch.setattr(pilot, "run", backend)
    assert pilot.execute_case(job)["status"] == "completed"
    assert pilot.execute_case(job)["reused"]
    target = next((tmp_path / "study/cases/search").glob("*.json"))
    target.unlink()
    assert pilot.execute_case(job)["status"] == "completed"
    recovered = json.loads(target.read_text())
    assert recovered["recovered_completed_receipt"] and recovered["observed_physical_queries"] == 0
