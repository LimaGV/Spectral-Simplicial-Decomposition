import json

import numpy as np
import pytest
from scipy.stats.qmc import Sobol

from dse.environment import ROOT
from dse.maf import MaF
from dse.validation.reference import octagon_decimal_distances, paper_invalid, scalar_objectives

FIXTURE = json.loads((ROOT / "tests/fixtures/maf_moea_5_1.json").read_text())


@pytest.mark.parametrize("name", ["maf6", "maf8", "maf9", "maf13"])
def test_external_moea_5_1_vectors_and_independent_equations(name):
    data = FIXTURE["points"][name]
    p = MaF(int(name[3:]))
    x, java = np.asarray(data["X"]), np.asarray(data["F_java"])
    actual = p.evaluate(x, return_values_of=["F"])
    equation = np.asarray([scalar_objectives(int(name[3:]), row) for row in x])
    forward = 64 * np.finfo(float).eps * np.maximum(1., np.linalg.norm(x, axis=1)) if p.n_var == 2 else np.zeros(len(x))
    for reference in (java, equation):
        assert np.all(np.abs(actual - reference) <= 5e-12 + forward[:, None] + 5e-13 * np.abs(reference))
    np.testing.assert_array_equal(actual, p.evaluate(x, return_values_of=["F"]))
    assert np.isfinite(actual).all() and actual.shape == (len(x), 8)
    for row, expected in zip(x[:10], actual[:10], strict=True):
        np.testing.assert_array_equal(p.evaluate(row, return_values_of=["F"]), expected)


@pytest.mark.parametrize("number,dimension", [(6, 17), (8, 2), (9, 2), (13, 5)])
def test_canonical_domains_and_return_structure(number, dimension):
    p = MaF(number)
    assert p.n_obj == 8 and p.n_var == dimension
    assert p.n_ieq_constr == int(number == 9)
    assert p.n_eq_constr == 0
    x = p.xl + Sobol(dimension, scramble=True, seed=792).random_base2(4) * (p.xu - p.xl)
    output = p.evaluate(x, return_as_dictionary=True)
    assert output["F"].shape == (16, 8)
    if number == 9:
        assert output["G"].shape == (16, 1)
        np.testing.assert_equal(output["G"][:, 0] > 0, paper_invalid(x))
    if number in {8, 9}:
        np.testing.assert_equal(p.xl, [-10000., -10000.])
        np.testing.assert_equal(p.xu, [10000., 10000.])
    elif number == 6:
        np.testing.assert_equal(p.xl, np.zeros(17))
        np.testing.assert_equal(p.xu, np.ones(17))
    else:
        np.testing.assert_equal(p.xl, [0., 0., -2., -2., -2.])
        np.testing.assert_equal(p.xu, [1., 1., 2., 2., 2.])
    with pytest.raises(ValueError):
        p.evaluate(np.full((1, dimension), np.nan), return_values_of=["F"])


def test_maf6_explicit_pi_convention_and_distance_structure():
    p = MaF(6)
    x = np.full(17, .5)
    canonical = p.evaluate(x, return_values_of=["F"])
    literal = scalar_objectives(6, x, literal_paper_maf6=True)
    assert np.max(np.abs(canonical - literal)) > .1
    y = x.copy()
    y[1:7] = np.linspace(0, 1, 6)
    np.testing.assert_allclose(p.evaluate(y, return_values_of=["F"]), canonical, atol=1e-15)
    y[7:] = .6
    assert np.isclose(np.linalg.norm(p.evaluate(y, return_values_of=["F"])), 11.)


def test_maf9_open_regions_concavity_parallel_lines_and_line_not_segment():
    p = MaF(9)
    x = -3 + 6 * Sobol(2, scramble=True, seed=84113).random_base2(9)
    np.testing.assert_equal(p.invalid_mask(x), paper_invalid(x))
    # The center is feasible: replacing the nonconvex regions by convex hulls is wrong.
    assert not p.invalid_mask([[0., 0.]])[0]
    assert len(p.polygons) == 16
    a, b = p.vertices[0], p.vertices[1]
    beyond = a + 100 * (b - a)
    f = p.evaluate(beyond, return_values_of=["F"])
    assert f[0] < 1e-12 and min(np.linalg.norm(beyond - a), np.linalg.norm(beyond - b)) > 10
    mid = (a + b) / 2
    assert not p.invalid_mask(mid)[0] and np.isclose(p.evaluate(mid, return_values_of=["F"])[4], 2 * np.cos(np.pi / 8))
    # Search all reflected-region edges; boundaries themselves are allowed unless
    # they belong to another open forbidden region. An inward perturbation is not.
    witnessed = False
    for polygon in p.polygons:
        for a, b in zip(polygon, np.roll(polygon, -1, axis=0), strict=True):
            z = (a + b) / 2
            if not paper_invalid(z)[0] and np.linalg.norm(z) > 1:
                assert not p.invalid_mask(z)[0], f"Forbidden-region boundary {z.tolist()}"
                witnessed = True
    assert witnessed


def test_maf13_index_sets_and_repeated_functions():
    p = MaF(13)
    x = np.array([.27, .61, -.4, .2, -.7])
    f = p.evaluate(x, return_values_of=["F"])
    np.testing.assert_allclose(f, scalar_objectives(13, x), rtol=5e-13)
    np.testing.assert_array_equal(f[3:], np.full(5, f[3]))
    for number,kwargs in [(6, {"n_var": 2}), (13, {"n_var": 6}), (8, {"n_obj": 2})]:
        with pytest.raises(ValueError):
            MaF(number, **kwargs)


def test_maf6_known_degenerate_arc_is_not_a_certified_complete_reference():
    p = MaF(6)
    arc_start = np.full(17, .5)
    arc_start[0] = 0.
    witness = np.ones(17)
    witness[0] = 0.
    f_arc = p.evaluate(arc_start, return_values_of=["F"])
    f_witness = p.evaluate(witness, return_values_of=["F"])
    assert f_arc[7] == f_witness[7] == 0.
    assert np.isclose(f_arc[0], 1 / 8)
    assert f_witness[0] < f_arc[0]
    # On the whole g=0 arc, f8<=0 forces x1=0. Thus no point on that
    # proposed reference arc dominates this valid witness. No complete-PF claim.
    assert np.all(witness >= p.xl) and np.all(witness <= p.xu)


def test_maf13_only_first_three_linked_objectives_lie_on_unit_sphere():
    p = MaF(13)
    f = p.evaluate(np.zeros(5), return_values_of=["F"])
    assert np.isclose(np.linalg.norm(f[:3]), 1)
    assert np.isclose(np.linalg.norm(f), np.sqrt(6))


def test_maf9_large_coordinates_against_80_digit_radical_oracle():
    p = MaF(9)
    for x in ([-3827.6878770414887, -9238.441771722277], [10000., -10000.], [.1, -.2]):
        exact = np.array([float(v) for v in octagon_decimal_distances(x)])
        actual = p.evaluate(np.array(x), return_values_of=["F"])
        bound = 5e-12 + 64 * np.finfo(float).eps * max(1., np.linalg.norm(x))
        assert np.max(np.abs(actual - exact)) <= bound


def test_maf9_objective_distances_inside_octagon_are_twice_decision_distances():
    p = MaF(9)
    # Convex combinations of adjacent vertices lie inside the original polygon.
    x = .3 * p.vertices + .2 * np.roll(p.vertices, -1, axis=0)
    f = p.evaluate(x, return_values_of=["F"])
    assert not p.invalid_mask(x).any()
    np.testing.assert_allclose(np.linalg.norm(f - f[0], axis=1),
                               2 * np.linalg.norm(x - x[0], axis=1), atol=2e-15)


def test_maf9_nearly_horizontal_edges_preserve_ray_crossing_parity():
    p = MaF(9)
    tiny = np.finfo(float).eps
    # An exterior point's ray crosses the left and almost-horizontal bottom
    # edges. Discarding a rise below 1e-15 loses one crossing, making it invalid.
    p.polygons = [np.array([[2., 0.], [4., tiny], [4., 1.], [2., 1.]])]
    np.testing.assert_equal(p.invalid_mask([[-3., tiny / 2], [3., .5]]), [False, True])
