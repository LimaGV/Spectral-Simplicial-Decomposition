import numpy as np
import pytest
import yaml

from dse.anchors import ANCHOR_POLICY, analytic_anchors, maf13_link
from dse.budget import Ledger
from dse.environment import ROOT
from dse.geometry import select_cover
from dse.problems import anchor_decisions, make_problem
from dse.spectral import decompose


@pytest.mark.parametrize("name,dimension,q,overlap", [("maf6", 2, 4, 0.),
                         ("maf9", 2, 3, .5), ("maf13", 3, 5, 1.)])
def test_equivalent_minimizers_change_geometry_without_changing_individual_optima(name, dimension, q, overlap):
    p = make_problem(yaml.safe_load((ROOT / f"configs/problems/{name}.yaml").read_text()))
    x, lower, _ = analytic_anchors(name, p)
    if name == "maf6":
        for i in range(7):
            x[i, 7:] += .01 * i
    elif name == "maf9":
        x = p.vertices[(np.arange(8) + np.arange(8) % 2) % 8]
    else:
        x[0], x[1], x[2] = maf13_link(0., 0.), maf13_link(1., .5), maf13_link(0., 1.)
    f = p.evaluate(x, return_values_of=["F"])
    assert np.all(x >= p.xl) and np.all(x <= p.xu)
    if name == "maf9":
        assert not p.invalid_mask(x).any()
    np.testing.assert_allclose(f.diagonal(), lower, atol=1e-10)
    s = decompose(f)
    groups, fractions = select_cover(s.project(s.dimensions["ceil"]))
    assert s.dimensions["ceil"] == dimension and len(groups) == q
    assert all(len(group) == dimension + 1 for group in groups)
    assert set().union(*map(set, groups)) == set(range(8))
    assert np.isclose(max(fractions), overlap, atol=1e-10)


def test_minimum_norm_policy_depends_on_origin_and_is_not_silently_redefined():
    p = make_problem(yaml.safe_load((ROOT / "configs/problems/maf9.yaml").read_text()))
    canonical, _, _ = analytic_anchors("maf9", p)
    tangent = np.roll(p.vertices, -1, axis=0) - p.vertices
    tangent /= np.linalg.norm(tangent, axis=1, keepdims=True)
    origin = np.array([.1, .2])
    shifted = canonical + (tangent @ origin)[:, None] * tangent
    assert not p.invalid_mask(shifted).any()
    np.testing.assert_allclose(p.evaluate(shifted, return_values_of=["F"]).diagonal(), 0., atol=1e-15)
    assert np.all(np.linalg.norm(shifted - origin, axis=1) <= np.linalg.norm(canonical - origin, axis=1))
    assert not np.allclose(p.evaluate(canonical, return_values_of=["F"]),
                           p.evaluate(shifted, return_values_of=["F"]))
    ledger = Ledger(8)
    x, _, details = anchor_decisions("maf9", p, ledger)
    np.testing.assert_array_equal(x, canonical)
    assert ledger.evaluations == 8 and ledger.solver_calls == 0
    assert all(r["policy_id"] == ANCHOR_POLICY for r in details)


def test_maf8_nearby_feasible_points_are_approximate_not_exact_minimizers():
    p = make_problem(yaml.safe_load((ROOT / "configs/problems/maf8.yaml").read_text()))
    x, _, _ = analytic_anchors("maf8", p)
    perturbed = x + 1e-12
    # A numerical acceptance tolerance can include these points, but Euclidean
    # distances prove that only the unperturbed vertices are exact minimizers.
    diagonal = p.evaluate(perturbed, return_values_of=["F"]).diagonal()
    assert np.all(diagonal > 0.) and np.all(diagonal < 1e-10)
