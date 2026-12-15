import copy
import importlib.util
import json
from unittest.mock import patch

import numpy as np
import pytest
import yaml
from moocore import is_nondominated

from dse.checkpoint import fingerprint
from dse.budget import Ledger
from dse.environment import ROOT
from dse.payoff_archive import migrate_snapshot
from dse.metrics import indicators
from dse.reference_store import PUBLIC, SYNTHETIC_NAMES, activate, check_record, freeze, load_reference
from dse.runner import read_config, run
from dse.problems import make_problem


def instance_spec(name):
    return yaml.safe_load((ROOT / f"configs/problems/{name}.yaml").read_text())


@pytest.mark.parametrize("name", SYNTHETIC_NAMES)
def test_frozen_references_have_eight_dimensions_integrity_and_coverage(name):
    record, path = load_reference(name, instance_spec(name))
    with np.load(path, allow_pickle=False) as data:
        f = data["F"]
        assert f.shape == (record["points"], 8) and np.isfinite(f).all()
        assert len(np.unique(f, axis=0)) == len(f) and is_nondominated(f, keep_weakly=False).all()
        if "X" in data:
            indices = np.linspace(0, len(f) - 1, 16, dtype=int)
            problem = make_problem(instance_spec(name))
            actual, g, h = Ledger(16).evaluate(problem, data["X"][indices], "reference_fixture_realizability")
            np.testing.assert_allclose(actual, f[indices], atol=2e-10, rtol=2e-11)
            assert not g.size or np.max(g) <= 1e-10
            assert not h.size or np.max(abs(h)) <= 1e-10
        if name == "dtlz7":
            assert set(data["region"]) == set(range(128)) and len(f) == 16393
        if name in {"dtlz2", "wfg4"}:
            scale = np.ones(8) if name == "dtlz2" else np.arange(2, 17, 2)
            np.testing.assert_allclose(np.sum((f / scale)**2, axis=1), 1., atol=1e-13)
        if name == "maf13":
            np.testing.assert_allclose(f[:, :3]**2 @ np.ones(3), 1., atol=1e-13)
            extra = f[:, 0]**2 + f[:, 1]**10 + f[:, 2]**10
            np.testing.assert_allclose(f[:, 3:], np.tile(extra[:, None], (1, 5)), atol=1e-13)
        if name in {"dtlz5", "dtlz6", "wfg3", "maf6"}:
            assert record["evidence"]["analytic_front_description_complete"] is False
            assert record["evidence"]["nadir_status"] == "independent_empirical_estimate"
            assert record["evidence"]["coverage_counterexample"]["rules_out_degenerate_component_completeness"]
            witness = record["evidence"]["coverage_counterexample"]
            actual = Ledger(1).evaluate(make_problem(instance_spec(name)), witness["X"], "reference_completeness_witness")[0][0]
            np.testing.assert_allclose(actual, witness["F"], atol=2e-10, rtol=2e-11)
            if name == "wfg3":
                assert actual[6] < 7 * (1 - actual[7] / 16)
            else:
                assert actual[7] == 0. and actual[0] < .125
        else:
            assert record["evidence"]["analytic_front_description_complete"] is True
    assert record["FU"] == record["ideal"] and record["FN"] == record["nadir"]
    assert record["hv_reference_normalized"] == [1.1] * 8


def prepared(tmp_path):
    f = np.eye(8)[:2]
    file = tmp_path / "input.npz"
    np.savez_compressed(file, F=f)
    parameters = {"ideal": [0.] * 8, "nadir": [1.] * 8, "FU": [0.] * 8, "FN": [1.] * 8,
                  "hv_reference_normalized": [1.1] * 8, "hv_reference_raw": [1.1] * 8}
    spec = instance_spec("dtlz2")
    record = freeze(tmp_path / "store", "dtlz2", spec, file, parameters, {"reference_type": "test_axis_subset"}, {"queries": 0})
    return record, spec, file


def test_reference_store_rejects_corruption_and_source_parameter_changes(tmp_path):
    record, spec, _ = prepared(tmp_path)
    forged = copy.deepcopy(record)
    forged["ideal"][0] = -.1
    with pytest.raises(ValueError, match="Corrupt"):
        check_record(forged, "dtlz2", spec)
    forged = copy.deepcopy(record)
    forged["metric_definition"] = "changed"
    forged["record_sha256"] = fingerprint({k: v for k, v in forged.items() if k != "record_sha256"})
    with pytest.raises(ValueError, match="differ"):
        check_record(forged, "dtlz2", spec)
    _, path = load_reference("dtlz2", spec, tmp_path / "store")
    path.write_bytes(b"corrupted dataset")
    with pytest.raises(ValueError, match="Corrupt"):
        load_reference("dtlz2", spec, tmp_path / "store")


def test_active_reference_is_immutable_and_import_does_not_query_models(tmp_path):
    record = json.loads((PUBLIC / "dtlz2/record.json").read_text())
    spec = instance_spec("dtlz2")
    with patch("dse.problems.make_problem", side_effect=AssertionError("no model calls")):
        imported = activate(tmp_path, "dtlz2", spec, record, PUBLIC / "dtlz2" / record["data_file"])
        assert activate(tmp_path, "dtlz2", spec, record, PUBLIC / "dtlz2" / record["data_file"]) == imported
    changed = copy.deepcopy(record)
    changed["reference_id"] = "a different frozen artifact"
    changed["record_sha256"] = fingerprint({k: v for k, v in changed.items() if k != "record_sha256"})
    with pytest.raises(FileExistsError):
        activate(tmp_path, "dtlz2", spec, changed, PUBLIC / "dtlz2" / changed["data_file"])


def test_inactive_application_registration_and_configuration_are_preserved():
    spec = instance_spec("turning")
    assert spec["name"] == "turning"
    cfg = yaml.safe_load((ROOT / "configs/smoke_dse.yaml").read_text())
    assert cfg["problem"] == "turning"
    with pytest.raises(ValueError, match="inactive"):
        read_config(ROOT / "configs/smoke_dse.yaml")
    assert len(SYNTHETIC_NAMES) == 11 and "turning" not in SYNTHETIC_NAMES


def test_full_dse_share_exact_metric_record_and_fixed_normalization(tmp_path):
    source = importlib.util.spec_from_file_location("metric_payoff_snapshot_import", ROOT / "scripts/prepare_geometric_payoffs.py")
    driver = importlib.util.module_from_spec(source)
    source.loader.exec_module(driver)
    payoff = json.loads((ROOT / "reports/validation/benchmark_extension/frozen_benchmarks/dtlz2.json").read_text())
    spec = instance_spec("dtlz2")
    store = tmp_path / "payoffs"
    migrate_snapshot(store, "dtlz2", spec, payoff)
    record, path = load_reference("dtlz2", spec)
    results = []
    for condition in ("Full", "DSE"):
        config = dict(schema=1, mode="smoke", problem="dtlz2", algorithm="NSGA-II", condition=condition,
                      seed=197313, budget=48, population=8, payoff_policy="geometric-payoff-selection-v2", payoff_store=str(store), compute_metrics=True)
        file = tmp_path / "run.yaml"
        file.write_text(yaml.safe_dump(config))
        result = run(file, tmp_path / condition)
        results.append(result)
        assert result["metric_reference_id"] == record["reference_id"]
        assert result["metric_reference_record"] == record["record_sha256"]
        with np.load(tmp_path / condition / "solutions.npz") as output, np.load(path) as reference:
            expected = indicators(output["nd_F"], reference["F"], record["ideal"], record["nadir"], record["hv_reference_normalized"])
        for key in ("igd_plus", "hypervolume", "spacing", "gain_entropy"):
            assert result[key] == pytest.approx(expected[key])
    assert results[0]["metric_normalization"] == results[1]["metric_normalization"]
