import json
from math import nextafter, inf
from unittest.mock import patch

import numpy as np
import pytest
import yaml

from dse.adaptive_dsc import (
    adaptive_geometry,
    candidate_matrices,
    certify,
    minimum_distance,
    select_original,
)
from dse.budget import Ledger
from dse.dtlz1_validation import front_decisions, objective_oracle, reference_front
from dse.environment import ROOT
from dse.problems import make_problem


def problem(name):
    return make_problem(yaml.safe_load((ROOT / f"configs/problems/{name}.yaml").read_text()))


def test_dtlz1_matches_scalar_and_external_oracles_including_boundaries():
    fixture = json.loads((ROOT / "tests/fixtures/dtlz1_moea_5_1.json").read_text())
    p = problem("dtlz1")
    actual = Ledger(len(fixture["X"])).evaluate(p, fixture["X"], "function_validation")[0]
    np.testing.assert_allclose(actual, fixture["F"], atol=2e-10, rtol=2e-12)
    np.testing.assert_allclose(actual, objective_oracle(fixture["X"]), atol=2e-10, rtol=2e-12)
    assert (p.n_var, p.n_obj) == (12, 8)
    np.testing.assert_array_equal(p.xl, np.zeros(12))
    np.testing.assert_array_equal(p.xu, np.ones(12))


@pytest.mark.parametrize(
    "changes", [{"k": 10}, {"n_variables": 17}, {"n_objectives": 7}, {"lower_bounds": [-1.0] * 12}]
)
def test_dtlz1_rejects_noncanonical_dimensions_or_domain(changes):
    spec = yaml.safe_load((ROOT / "configs/problems/dtlz1.yaml").read_text())
    spec.update(changes)
    with pytest.raises(ValueError):
        make_problem(spec)


def test_independent_simplex_realizability_and_alternative_global_minima():
    f, x = reference_front(64, 17)
    np.testing.assert_allclose(f.sum(axis=1), 0.5, atol=1e-14)
    p = problem("dtlz1")
    actual = Ledger(len(x)).evaluate(p, x, "analytic_reference_validation")[0]
    np.testing.assert_allclose(actual, f, atol=2e-14)
    alternate = np.full((8, 12), 0.5)
    alternate[:, 0] = 0
    alternate[7, 0] = 1
    # For f7 use x1=0 too; for f8 choose x1=1. All lie on g=0.
    actual = Ledger(8).evaluate(p, alternate, "alternative_minima")[0]
    assert all(certify("dtlz1", p, i, alternate[i], actual[i])["accepted"] for i in range(8))
    with pytest.raises(ValueError):
        front_decisions(np.ones((1, 8)))


@pytest.mark.parametrize("name", ["dtlz1", "dtlz2", "wfg4"])
def test_axes_attain_bound_and_full_dimension_never_calls_cover_search(name):
    p = problem(name)
    _, x, _ = next(candidate_matrices(name, p))
    f = Ledger(8).evaluate(p, x, "axes_validation")[0]
    assert all(certify(name, p, i, x[i], f[i])["accepted"] for i in range(8))
    scale = (
        np.full(8, 0.5)
        if name == "dtlz1"
        else np.arange(2, 17, 2)
        if name == "wfg4"
        else np.ones(8)
    )
    assert minimum_distance(f, np.zeros(8), scale) == pytest.approx(np.sqrt(2), abs=1e-12)
    with patch(
        "dse.adaptive_dsc.select_cover", side_effect=AssertionError("d=7 must bypass selection")
    ):
        g = adaptive_geometry(f)
    assert g["dimension"] == 7 and not g["decomposed"] and g["groups"] == [list(range(8))]


def test_maximin_uses_original_scaling_and_cannot_prefer_small_dimension():
    rows = [
        dict(
            origin="coincident",
            tie_order=0,
            anchors=[{"accepted": True}] * 8,
            payoff=np.zeros((8, 8)).tolist(),
            geometry={"dimension": 1},
        ),
        dict(
            origin="separated",
            tie_order=1,
            anchors=[{"accepted": True}] * 8,
            payoff=np.eye(8).tolist(),
            geometry={"dimension": 7},
        ),
    ]
    selected = select_original(rows, np.zeros(8), np.ones(8))
    assert selected["origin"] == "separated"
    permutation = [5, 0, 7, 3, 6, 1, 4, 2]
    units = np.arange(1, 9)
    f = np.eye(8)
    np.testing.assert_allclose(
        minimum_distance(f[:, permutation] * units, np.zeros(8), units),
        minimum_distance(f, np.zeros(8), np.ones(8)),
        atol=1e-14,
    )


@pytest.mark.parametrize("name", ["dtlz1", "dtlz2", "dtlz5", "maf13"])
def test_dominated_distance_perturbations_cannot_certify_efficient_anchors(name):
    p = problem(name)
    _, x, _ = next(candidate_matrices(name, p))
    x = x.copy()
    x[0, -1] += 0.01
    f = Ledger(8).evaluate(p, x, "reject_dominated_perturbation")[0]
    assert not certify(name, p, 0, x[0], f[0])["accepted"]


def test_maf13_keeps_shared_optimum_and_uses_predeclared_shape_tie():
    p = problem("maf13")
    candidates = []
    for label, x, order in candidate_matrices("maf13", p):
        f = Ledger(8).evaluate(p, x, "tie_validation")[0]
        candidates.append(
            dict(
                origin=label,
                tie_order=order,
                anchor_x=x.tolist(),
                payoff=f.tolist(),
                anchors=[certify("maf13", p, i, x[i], f[i]) for i in range(8)],
            )
        )
        np.testing.assert_array_equal(f[3:], np.tile(f[3], (5, 1)))
    selected = select_original(candidates, [0, 0, 0, *([1 / 16] * 5)], [1.0] * 8)
    assert (
        selected["origin"] == "nearest_shape_center" and selected["minimum_original_distance"] == 0
    )
    np.testing.assert_array_equal(
        np.asarray(selected["anchor_x"])[:3, :2], [[0, 0.5], [0.5, 0], [0.5, 1]]
    )


def test_coincident_payoff_is_blocked_without_fabricated_separation():
    g = adaptive_geometry(np.zeros((8, 8)))
    assert g["status"] == "BLOCKED" and g["groups"] == []


def test_maf9_vertices_exceed_midpoints_with_efficient_zero_minima():
    p = problem("maf9")
    vertices = p.vertices
    midpoints = (vertices + np.roll(vertices, -1, axis=0)) / 2
    f = Ledger(16).evaluate(p, np.vstack([vertices, midpoints]), "edge_validation")[0]
    assert all(certify("maf9", p, i, vertices[i], f[i])["accepted"] for i in range(8))
    scale = np.full(8, 2 * np.cos(np.pi / 8))
    assert minimum_distance(f[:8], np.zeros(8), scale) == pytest.approx(
        2 * np.tan(np.pi / 8), abs=1e-12
    )
    assert minimum_distance(f[:8], np.zeros(8), scale) > minimum_distance(f[8:], np.zeros(8), scale)


@pytest.mark.parametrize(
    "roundoff", [True, False], ids=["one_ulp_serialized_vertex", "dominated_displacement"]
)
def test_maf8_vertex_encoding_roundoff_does_not_admit_artificial_separation(roundoff):
    p = problem("maf8")
    x = p.vertices[0].copy()
    x[0] = nextafter(float(x[0]), inf) if roundoff else x[0] + 1e-6
    f = Ledger(1).evaluate(p, x, "vertex_encoding_validation")[0][0]
    assert certify("maf8", p, 0, x, f)["accepted"] is roundoff
