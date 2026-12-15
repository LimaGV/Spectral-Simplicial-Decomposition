import json

import numpy as np
import pytest
import yaml

from dse._legacy.turning import DATA
from dse.budget import Ledger
from dse.environment import ROOT
from dse.payoff_archive import migrate_snapshot
from dse.payoff_candidates import Settings
from dse.payoff_selection import prepare_selection
from dse.payoff_store import DEFAULT_STORE, _check_record, load_selected, restore_for_run
from dse.problems import make_problem


@pytest.mark.parametrize("name,maximum", [("maf6", 2), ("maf9", 3), ("maf13", 3)])
def test_recompute_known_geometries_with_unchanged_inner_selector(name, maximum):
    p = make_problem(yaml.safe_load((ROOT / f"configs/problems/{name}.yaml").read_text()))
    result = prepare_selection(name, p, Settings(max_payoffs=maximum, max_candidates_per_objective=4))
    g = {r["origin"]: r["geometry"] for r in result["matrices"]}
    assert result["status"] == "SELECTED"
    if name == "maf6":
        assert g["canonical"]["dimension"] == 1 and g["canonical"]["maximum_overlap"] == 1.
        assert g["audited_distance_ties"]["dimension"] == 2 and g["audited_distance_ties"]["maximum_overlap"] == 0.
        assert result["winner"]["origin"] == "canonical"
    elif name == "maf9":
        assert g["canonical"]["maximum_overlap"] == 0.
        assert g["audited_alternating_vertices"]["dimension"] == 2
        assert np.isclose(g["audited_alternating_vertices"]["maximum_overlap"], .5)
        assert result["winner"]["geometry"]["maximum_overlap"] == 0.
    else:
        assert g["canonical"]["dimension"] == 2 and g["canonical"]["n_groups"] == 6
        assert g["audited_endpoint_ties"]["dimension"] == 3
        assert g["audited_interior_ties"]["dimension"] == 2 and g["audited_interior_ties"]["n_groups"] == 5
        assert result["winner"]["origin"] == "audited_interior_ties"


@pytest.mark.skipif(not DATA.exists(), reason="Private industrial CCD is local only")
def test_turning_global_certificates_and_uniqueness_are_checked_before_alternatives():
    p = make_problem(yaml.safe_load((ROOT / "configs/problems/turning.yaml").read_text()))
    result = prepare_selection("turning", p, Settings(max_payoffs=1, max_candidates_per_objective=1))
    assert result["status"] == "SELECTED"
    certs = result["candidate_bundle"]["turning_uniqueness"]
    assert len(certs) == 8 and all(c["valid"] and c["unique"] for c in certs)
    assert all(len(pool) == 1 for pool in result["candidate_bundle"]["pools"])
    assert all(r["certification"] == "NUMERICAL_GLOBAL_CERTIFICATE" for r in result["winner"]["anchors"])


def test_generation_and_selection_are_deterministic_for_same_configuration():
    spec = yaml.safe_load((ROOT / "configs/problems/maf13.yaml").read_text())
    settings = Settings(max_payoffs=5, max_candidates_per_objective=4, generation_seed=17)
    a = prepare_selection("maf13", make_problem(spec), settings)
    b = prepare_selection("maf13", make_problem(spec), settings)
    assert [m["choices"] for m in a["matrices"]] == [m["choices"] for m in b["matrices"]]
    assert a["winner"]["id"] == b["winner"]["id"]
    np.testing.assert_array_equal(a["winner"]["payoff"], b["winner"]["payoff"])


def test_maf13_shared_pole_is_an_admissible_one_dimensional_payoff():
    spec = yaml.safe_load((ROOT / "configs/problems/maf13.yaml").read_text())
    result = prepare_selection("maf13", make_problem(spec), Settings(max_payoffs=4, max_candidates_per_objective=4))
    winner = result["winner"]
    assert winner["origin"] == "shared_pole_minima"
    assert winner["geometry"]["dimension"] == 1 and winner["geometry"]["n_groups"] == 6
    assert winner["geometry"]["maximum_overlap"] == 1.


@pytest.mark.parametrize("name", ["dtlz2", "dtlz5", "dtlz6", "wfg3", "maf6", "maf8", "maf9", "maf13"])
def test_recorded_selected_benchmark_payoffs_restore_on_this_platform(name, tmp_path):
    path = ROOT / f"reports/validation/benchmark_extension/frozen_benchmarks/{name}.json"
    record = json.loads(path.read_text())
    spec = yaml.safe_load((ROOT / f"configs/problems/{name}.yaml").read_text())
    with pytest.raises(ValueError, match="differ"):
        _check_record(record, name, spec)
    record = migrate_snapshot(tmp_path, name, spec, record)
    _check_record(record, name, spec)
    ledger = Ledger(8)
    _, payoff, _, _, groups, _, _ = restore_for_run(record, make_problem(spec), ledger)
    np.testing.assert_array_equal(payoff, record["selected"]["payoff"])
    assert ledger.evaluations == 8 and set().union(*map(set, groups)) == set(range(8))


@pytest.mark.skipif(not DATA.exists(), reason="Private industrial CCD is local only")
def test_private_selected_turning_payoff_restores_without_public_response_fixture():
    spec = yaml.safe_load((ROOT / "configs/problems/turning.yaml").read_text())
    record = load_selected(ROOT / DEFAULT_STORE, "turning", spec)
    ledger = Ledger(8)
    _, payoff, _, _, groups, _, _ = restore_for_run(record, make_problem(spec), ledger)
    assert payoff.shape == (8, 8) and ledger.evaluations == 8 and len(groups) == 3


def test_dtlz2_all_axis_recombinations_and_dimension_before_overlap():
    spec = yaml.safe_load((ROOT / "configs/problems/dtlz2.yaml").read_text())
    result = prepare_selection("dtlz2", make_problem(spec), Settings(max_payoffs=7))
    assert result["status"] == "SELECTED"
    for matrix in result["matrices"]:
        k = 8 if matrix["origin"] == "canonical" else int(matrix["origin"].split("_k")[-1])
        g = matrix["geometry"]
        assert g["status"] == "VALID" and g["dimension"] == k - 1
        assert g["maximum_overlap"] == (0. if k == 8 else 1.)
        assert g["n_groups"] == {2: 4, 3: 3, 4: 2, 5: 2, 6: 2, 7: 2, 8: 1}[k]
        assert set().union(*map(set, g["groups"])) == set(range(8))
    winner = result["winner"]
    assert winner["origin"] == "axis_recombination_k2"
    assert winner["lexicographic_criteria"][:3] == [1, 1., 4]
    assert winner["criterion_order"] == ["dimension", "maximum_overlap", "n_groups", "negative_minimum_edge"]
    assert all(a["accepted"] and abs(a["F"][i]) <= 1e-10 for i, a in enumerate(winner["anchors"]))
    assert result["costs"]["ledger"]["evaluations"] == 34
    # With overlap first, the same enlarged candidate set would keep d=7.
    zero_overlap = [m for m in result["matrices"] if m["geometry"]["maximum_overlap"] == 0.]
    assert len(zero_overlap) == 1 and zero_overlap[0]["origin"] == "canonical"
