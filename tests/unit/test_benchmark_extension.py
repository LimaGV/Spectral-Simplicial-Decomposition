import hashlib
import importlib.util
import json

import numpy as np
import pytest
import yaml

from dse.anchors import analytic_anchors, dtlz7_certificate, dtlz7_landmarks, dtlz7_q
from dse.budget import Ledger
from dse.environment import ROOT
from dse.payoff_candidates import Settings, validate_candidate
from dse.payoff_selection import prepare_selection
from dse.problems import BASE_NAMES, NAMES, make_problem
from dse.reference_candidates import dtlz7_front_mask, dtlz7_reference, wfg4_reference


def instance(name):
    return make_problem(yaml.safe_load((ROOT / f"configs/problems/{name}.yaml").read_text()))


def test_only_two_instances_added_and_outer_inner_kernels_unchanged():
    assert NAMES == (*BASE_NAMES, "dtlz7", "wfg4", "dtlz1") and len(BASE_NAMES) == 9
    pin = json.loads((ROOT / "configs/payoff_migration_a9c1ccb.json").read_text())
    for path in ("payoff_selection.py", "geometry.py", "intersections.py", "spectral.py"):
        assert hashlib.sha256((ROOT / "src/dse" / path).read_bytes()).hexdigest() == pin["kernel_files"][path]


@pytest.mark.parametrize("name,changes", [("dtlz7", {"k": 19}), ("dtlz7", {"n_variables": 26}),
                         ("wfg4", {"k": 12}), ("wfg4", {"l": 8})])
def test_new_instances_reject_noncanonical_dimensions(name, changes):
    spec = yaml.safe_load((ROOT / f"configs/problems/{name}.yaml").read_text())
    spec.update(changes)
    with pytest.raises(ValueError):
        make_problem(spec)


def test_dtlz7_global_maximum_and_positive_last_lower_bound():
    a, b, c = dtlz7_landmarks()
    assert 0 < a < 1 / 3 < .5 < b < 2 / 3 < 5 / 6 < c < 1
    certificate = dtlz7_certificate()
    assert max(certificate[k] for k in ("first_stationarity_residual", "global_stationarity_residual", "crossing_residual")) < 1e-12
    assert dtlz7_q(c) > 5 / 3 > 4 / 3 > dtlz7_q(a)
    assert np.max(dtlz7_q(np.linspace(0., 1., 100001))) <= dtlz7_q(c) + 1e-14
    assert 0 < certificate["last_objective_minimum"] < 16


@pytest.mark.parametrize("name", ["dtlz7", "wfg4"])
def test_analytical_anchors_reach_individual_bounds_and_true_front(name):
    p = instance(name)
    x, lower, proof = analytic_anchors(name, p)
    f = Ledger(8).evaluate(p, x, "anchor_test")[0]
    np.testing.assert_allclose(f.diagonal(), lower, atol=1e-12, rtol=0.)
    assert all(r["global_certificate"] for r in proof)
    if name == "dtlz7":
        assert lower[-1] > 0. and dtlz7_front_mask(x).all()
    else:
        assert p.k == 14 and p.l == 10 and p.n_var == 24
        np.testing.assert_allclose(np.sum((f / np.arange(2, 17, 2))**2, axis=1), 1., atol=1e-13, rtol=0.)
        assert set(np.argmax(f / np.arange(2, 17, 2), axis=1)) == set(range(8))


@pytest.mark.parametrize("name", ["dtlz7", "wfg4"])
def test_new_payoffs_use_existing_v2_and_fixed_limits(name):
    result = prepare_selection(name, instance(name))
    assert result["status"] == "SELECTED" and result["policy"] == "geometric-payoff-selection-v2"
    winner = result["winner"]
    assert winner["geometry"]["dimension"] == 1 and winner["geometry"]["maximum_overlap"] == 1.
    assert winner["geometry"]["n_groups"] == (7 if name == "dtlz7" else 4)
    assert result["combinations_evaluated"] == 24
    assert result["settings"] == Settings().__dict__
    assert all(len(pool) <= 8 for pool in result["candidate_bundle"]["pools"])
    queries = 8 + sum(len(pool) for pool in result["candidate_bundle"]["pools"])
    assert result["costs"]["ledger"]["evaluations"] == queries <= 512
    assert winner["anchors"][-1]["reference"] > 0. if name == "dtlz7" else winner["anchors"][-1]["reference"] == 0.


@pytest.mark.parametrize("name", ["dtlz7", "wfg4"])
def test_unproven_near_minimum_is_rejected_without_a_query(name):
    p = instance(name)
    canonical, lower, _ = analytic_anchors(name, p)
    if name == "dtlz7":
        objective, witness = 7, {"kind": "dtlz7_global"}
        point = canonical[7].copy()
        point[0] += 1e-12
    else:
        objective, witness = 0, {"kind": "wfg4_axis", "axis": 0, "upper": False}
        point = canonical[0].copy()
    ledger = Ledger(8)
    record = validate_candidate(name, p, objective, point, witness, lower[objective], canonical, Settings(), ledger, origin="unproven")
    assert not record["accepted"] and ledger.evaluations == 0


def test_dtlz7_g_equals_one_is_insufficient_and_crossing_is_strict():
    a, b, c = dtlz7_landmarks()
    x = np.zeros((5, 27))
    x[1, 0], x[2, 0], x[3, 0], x[4, 0] = a, b, .5, c
    assert dtlz7_front_mask(x).tolist() == [True, True, False, False, True]
    f = instance("dtlz7").evaluate(x)
    assert np.all(f[0] <= f[3]) and np.any(f[0] < f[3])
    assert abs(f[1, -1] - f[2, -1]) < 1e-12 and f[1, 0] < f[2, 0]


def test_reference_candidates_cover_all_regions_and_scaled_sphere():
    a = dtlz7_reference(per_region=3)
    b = dtlz7_reference(per_region=3)
    assert np.array_equal(a["X"], b["X"])
    assert set(a["region"]) == set(range(128)) and dtlz7_front_mask(a["X"]).all()
    np.testing.assert_allclose(a["F"].min(axis=0), a["ideal"], atol=1e-12)
    np.testing.assert_allclose(a["F"].max(axis=0), a["nadir"], atol=1e-12)
    sphere = wfg4_reference(count=1000)
    np.testing.assert_allclose(np.sum((sphere["F"] / sphere["nadir"])**2, axis=1), 1., atol=1e-14)
    np.testing.assert_array_equal(sphere["F"][-8:], np.diag(sphere["nadir"]))


@pytest.mark.parametrize("name", ["dtlz7", "wfg4"])
def test_portable_independent_moea_and_scalar_fixtures(name):
    fixture = json.loads((ROOT / "tests/fixtures/benchmark_extension_moea_5_1.json").read_text())
    assert fixture["MOEAFramework"]["version"] == "5.1"
    sample = fixture["instances"][name]
    assert sample["full_distinct_decisions"] >= 1000
    x = np.asarray(sample["X"])
    actual = instance(name).evaluate(x)
    module_spec = importlib.util.spec_from_file_location("test_equation_oracle", ROOT / "validation/reference/benchmark_oracles.py")
    oracle = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(oracle)
    scalar = np.array([getattr(oracle, name)(row.tolist()) for row in x])
    for target in (sample["F_moea"], scalar):
        np.testing.assert_allclose(actual, target, atol=fixture["atol"], rtol=fixture["rtol"])
