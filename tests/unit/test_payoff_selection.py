from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pytest
import yaml

from dse.anchors import analytic_anchors, maf13_link
from dse.budget import Ledger
from dse.environment import ROOT
from dse.intersections import NUMERICALLY_INCONCLUSIVE, GeometryUnresolved, IntersectionResult
from dse.payoff_candidates import Settings, validate_candidate
from dse.payoff_selection import evaluate_geometry, prepare_selection, select_winner
from dse.problems import make_problem


def instance(name):
    return make_problem(yaml.safe_load((ROOT / f"configs/problems/{name}.yaml").read_text()))


def scored(index, overlap=0., dimension=2, groups=3, edge=1., status="VALID"):
    return {"id": str(index), "ordinal": index, "geometry": {"status": status,
            "maximum_overlap": overlap, "dimension": dimension, "n_groups": groups, "minimum_edge": edge}}


@pytest.mark.parametrize("left,right,expected", [
    (scored(0, 0., 3), scored(1, .5, 2), 1),
    (scored(0, 0., 7), scored(1, 1., 1), 1),
    (scored(0, 0., 2), scored(1, 0., 3), 0),
    (scored(0, groups=4), scored(1, groups=3), 1),
    (scored(0, edge=1.), scored(1, edge=2.), 1),
    (scored(0, groups=2, edge=.01), scored(1, groups=3, edge=100.), 0),
    (scored(0), scored(1), 0),
])
def test_four_lexicographic_tiers_and_deterministic_tie(left, right, expected):
    assert select_winner([right, left])["ordinal"] == expected


def test_overlap_equivalence_relative_to_minimum_within_best_dimension():
    a = scored(0, .1, groups=4)
    b = scored(1, .1 + .9e-8, groups=3)
    c = scored(2, .1 + 1.8e-8, groups=2)
    for order in ([a, b, c], [c, b, a], [b, a, c]):
        assert select_winner(order)["id"] == b["id"]


def test_overlap_minimum_in_a_larger_dimension_cannot_exclude_the_best_dimension():
    records = [scored(0, 0., 7), scored(1, 1., 1), scored(2, .5, 1)]
    assert select_winner(records)["id"] == "2"


@pytest.mark.parametrize("record", [scored(0, -1.), scored(0, np.nan), scored(0, dimension=8),
                         scored(0, groups=0), scored(0, edge=0.)])
def test_invalid_criteria_never_win(record):
    with pytest.raises(ValueError):
        select_winner([record])


def test_inconclusive_and_empty_lists_have_no_winner():
    assert select_winner([]) is None
    assert select_winner([scored(0, status="INCONCLUSIVE")]) is None


@pytest.mark.parametrize("name", ["dtlz5", "dtlz6", "maf8"])
def test_only_one_known_certified_payoff_is_not_artificially_expanded(name):
    result = prepare_selection(name, instance(name))
    assert result["status"] == "SELECTED" and result["valid_unique_payoffs"] == 1
    assert all(len(pool) == 1 for pool in result["candidate_bundle"]["pools"])
    assert result["costs"]["ledger"]["evaluations"] == 16


@pytest.mark.parametrize("name", ["maf6", "maf9", "maf13"])
def test_small_optimality_residual_is_not_a_membership_certificate(name):
    p = instance(name)
    x, lower, _ = analytic_anchors(name, p)
    if name == "maf6":
        point, witness = x[0].copy(), {"kind": "maf6_endpoint"}
        point[0] -= 1e-12
    elif name == "maf9":
        point, witness = x[0].copy() + 1e-10, {"kind": "maf9_line", "parameter": 0.}
    else:
        point, witness = maf13_link(1e-12, .5), {"kind": "maf13_link", "a": 1e-12, "b": .5}
    ledger = Ledger(8)
    record = validate_candidate(name, p, 0, point, witness, lower[0], x, Settings(), ledger, origin="unproven")
    assert not record["accepted"] and ledger.evaluations == 0


@pytest.mark.parametrize("point", [[np.nan] * 17, [np.inf] * 17, [0.] * 2, [2.] * 17])
def test_invalid_decision_candidates_are_rejected_before_model_calls(point):
    p = instance("maf6")
    x, _, _ = analytic_anchors("maf6", p)
    ledger = Ledger(8)
    r = validate_candidate("maf6", p, 0, point, {"kind": "maf6_endpoint"}, 0., x, Settings(), ledger, origin="bad")
    assert not r["accepted"] and r["F"] is None and ledger.evaluations == 0


def test_original_constraint_violation_rejects_even_an_individual_minimum():
    p = instance("maf9")
    x, _, _ = analytic_anchors("maf9", p)
    original = p._evaluate
    def constrained(points, out, *args, **kwargs):
        original(points, out, *args, **kwargs)
        out["G"] = np.ones((len(points), 1))
    ledger = Ledger(8)
    with patch.object(p, "_evaluate", constrained):
        r = validate_candidate("maf9", p, 0, x[0], {"kind": "maf9_line", "parameter": 0.},
                               0., x, Settings(), ledger, origin="infeasible")
    assert not r["accepted"] and r["inequality_residual"] == 1. and ledger.evaluations == 1


def test_no_cover_and_numerical_failure_are_not_zero_overlap_successes():
    p = np.eye(8)
    with patch("dse.payoff_selection.select_cover", return_value=((), ())):
        assert evaluate_geometry(p)["status"] == "INVALID"
    unknown = IntersectionResult(NUMERICALLY_INCONCLUSIVE, None, None, None, None, {"test": "forced"})
    with patch("dse.payoff_selection.select_cover", side_effect=GeometryUnresolved(unknown)):
        result = evaluate_geometry(p)
    assert result["status"] == "INCONCLUSIVE" and result["maximum_overlap"] is None


def test_failed_geometry_blocks_selection_without_a_fallback_winner():
    unknown = SimpleNamespace()
    with patch("dse.payoff_selection.select_cover", side_effect=ArithmeticError(str(unknown))):
        result = prepare_selection("dtlz5", instance("dtlz5"), Settings(max_payoffs=1, max_candidates_per_objective=1))
    assert result["status"] == "BLOCKED" and result["winner"] is None


def test_budget_exhaustion_keeps_actual_charges_and_blocks_selection():
    ledger = Ledger(8)
    r = prepare_selection("dtlz5", instance("dtlz5"), Settings(model_query_limit=8), ledger)
    assert r["status"] == "BLOCKED" and r["winner"] is None
    assert ledger.evaluations == r["costs"]["ledger"]["evaluations"] == 8


def test_same_payoff_different_wfg3_decisions_is_deduplicated():
    r = prepare_selection("wfg3", instance("wfg3"), Settings(max_payoffs=4, max_candidates_per_objective=2))
    assert r["valid_unique_payoffs"] == 1 and r["combinations_evaluated"] > 1
    assert r["winner"]["origin"] == "canonical"
    assert any(m["duplicate_of"] for m in r["matrices"])


@pytest.mark.parametrize("settings", [{"max_payoffs": 0}, {"generation_seed": -1},
                         {"model_query_limit": 50000}, {"overlap_equivalence_atol": .5}])
def test_invalid_limits_or_modified_policy_tolerances_are_rejected(settings):
    with pytest.raises(ValueError):
        Settings(**settings)


@pytest.mark.parametrize("source,perturb", [(7, 0.), (0, 1e-12), (-1, 0.), (True, 0.)])
def test_dtlz2_axis_certificate_rejects_target_axis_and_unproven_decisions(source, perturb):
    p = instance("dtlz2")
    # Construction is separately charged; rejection below must make no query.
    from dse.problems import anchor_decisions
    canonical, _, _ = anchor_decisions("dtlz2", p, Ledger(8))
    point = canonical[0].copy()
    if source == 7:
        point = canonical[7].copy()
    point[-1] += perturb
    ledger = Ledger(8)
    record = validate_candidate("dtlz2", p, 0, point,
        {"kind": "dtlz2_axis", "canonical_row": source}, 0., canonical, Settings(), ledger, origin="invalid-axis")
    assert not record["accepted"] and ledger.evaluations == 0
