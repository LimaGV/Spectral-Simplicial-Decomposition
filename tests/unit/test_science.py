import itertools

import numpy as np
import pytest
import yaml
from moocore import igd_plus
from pymoo.indicators.igd_plus import IGDPlus

from dse.budget import BudgetExhausted, Ledger
from dse.environment import ROOT
from dse.geometry import (CoverSearch, best_cover, build_geometry, full_dimensional,
                          intersection_fraction, select_cover)
from dse.metrics import gain_entropy, indicators, nondominated, spacing, topsis
from dse.nbi import chim, solve
from dse.problems import anchor_decisions, make_problem
from dse.spectral import decompose, orient, payoff_from_decisions


def instance(name="dtlz2"):
    spec = yaml.safe_load((ROOT / f"configs/problems/{name}.yaml").read_text())
    return make_problem(spec)


def test_orientation_and_payoff_accounting():
    np.testing.assert_equal(orient([[1., 2.]], ["min", "max"]), [[1., -2.]])
    with pytest.raises(ValueError):
        orient([1.], ["other"])
    p = instance()
    ledger = Ledger(16)
    x, payoff, _ = anchor_decisions("dtlz2", p, ledger)
    np.testing.assert_allclose(payoff_from_decisions(p, x, ledger), payoff)
    assert ledger.evaluations == 16 and ledger.individual_functions == 128
    assert ledger.phases == {"payoff": 16}
    with pytest.raises(BudgetExhausted):
        ledger.evaluate(p, x[:1])
    assert ledger.evaluations == 16


def test_zscore_constant_columns_and_svd():
    p = np.array([[1., 9., 2.], [3., 9., 4.], [2., 9., 8.]])
    s = decompose(p)
    assert s.constant.tolist() == [False, True, False]
    np.testing.assert_allclose(s.normalized.mean(axis=0), 0., atol=1e-15)
    np.testing.assert_allclose(s.normalized[:, [0, 2]].std(axis=0), 1.)
    np.testing.assert_allclose(s.normalized[:, 1], 0.)
    assert 1 <= s.dimensions["ceil"] <= s.rank <= 2
    np.testing.assert_allclose(s.basis.T @ s.basis, np.eye(s.rank), atol=1e-12)
    assert np.isclose(s.energy.sum(), 1)
    z = decompose(np.ones((8, 8)))
    assert z.rank == 0 and z.effective_rank == 0 and z.dimensions == {}
    with pytest.raises(ValueError):
        decompose(np.full((8, 8), np.nan))


def test_canonical_dtlz2_dimension_and_no_effective_decomposition():
    p = instance()
    x, payoff, _ = anchor_decisions("dtlz2", p, Ledger(8))
    np.testing.assert_allclose(payoff.diagonal(), 0., atol=1e-14)
    s = decompose(payoff)
    assert s.dimensions["ceil"] == 7 and np.isclose(s.effective_rank, 7)
    groups, _ = select_cover(s.project(7))
    assert groups == (tuple(range(8)),)


def test_canonical_dtlz5_coincident_anchors_and_minimum_overlap():
    p = instance("dtlz5")
    x, payoff, _ = anchor_decisions("dtlz5", p, Ledger(8))
    np.testing.assert_array_equal(x[:7], np.tile(x[0], (7, 1)))
    s = decompose(payoff)
    assert s.rank == 1 and s.effective_rank == 1 and s.dimensions["ceil"] == 1
    points = s.project(1)
    g = build_geometry(points)
    assert not CoverSearch(g).minimum()
    groups, overlaps = select_cover(points)
    assert len(groups) == 7 and max(overlaps) == 1
    assert set().union(*map(set, groups)) == set(range(8))


@pytest.mark.parametrize("dimension", [1, 2, 3])
def test_simplex_generation_independence_and_intersection(dimension):
    simplex = np.vstack((np.zeros((1, dimension)), np.eye(dimension)))
    assert full_dimensional(simplex)
    assert np.isclose(intersection_fraction(simplex, simplex), 1.)
    assert intersection_fraction(simplex, simplex + 4) == 0
    inner = simplex * .25 + .1 / dimension
    assert np.isclose(intersection_fraction(simplex, inner), 1.)
    degenerate = simplex.copy()
    degenerate[-1] = degenerate[0]
    assert not full_dimensional(degenerate)


def test_lexicographic_selection_against_independent_exhaustion():
    points = np.array([[0., 0.], [2., 0.], [0., 2.], [2., 2.], [.6, .9]])
    geometry = build_geometry(points)
    winner = None
    expected = None
    for q in range(1, len(points) + 1):
        for ids in itertools.combinations(range(len(geometry.subsets)), q):
            groups = tuple(geometry.subsets[i] for i in ids)
            if set().union(*map(set, groups)) != set(range(len(points))):
                continue
            overlaps = [intersection_fraction(points[list(a)], points[list(b)])
                        for a, b in itertools.combinations(groups, 2)]
            worst = max(overlaps, default=0.)
            if worst <= 1e-8:
                worst = 0.
            edges = geometry.edges[list(ids)]
            key = (worst, q, -round(float(edges.min()), 12), -round(float(edges.sum()), 12), ids)
            if winner is None or key < winner:
                winner, expected = key, groups
    groups, _ = select_cover(points)
    assert groups == expected
    # Last two tie-breakers have independent direct fixtures.
    assert best_cover([(0, 1), (2, 3)], np.array([1., 2., 1., 3.])) == (2, 3)
    assert best_cover([(0, 1), (2, 3)], np.ones(4)) == (0, 1)


def test_global_archive_uses_all_objectives_and_constraints():
    x = np.array([[0.], [1.], [2.], [3.], [0.]])
    f = np.array([[0., 3.], [1., 2.], [2., 3.], [0., 0.], [0., 3.]])
    g = np.array([[-1.], [-1.], [-1.], [1.], [-1.]])
    nd_x, nd_f = nondominated(x, f, g)
    np.testing.assert_equal(nd_x[:, 0], [0., 1.])
    np.testing.assert_equal(nd_f, [[0., 3.], [1., 2.]])


def test_metrics_against_hand_values_and_independent_igd():
    f, reference = np.array([[.2, .5], [.5, .2]]), np.array([[.2, .4], [.4, .2]])
    values = indicators(f, reference, np.zeros(2), np.ones(2), np.ones(2))
    assert np.isclose(values["hypervolume"], .55)
    assert np.isclose(values["igd_plus"], IGDPlus(reference)(f))
    assert np.isclose(igd_plus(f, ref=reference), .1)
    assert np.isclose(spacing(np.array([[0., 0.], [1., 0.], [3., 0.]])), np.sqrt(1 / 3))
    assert spacing(np.array([[0., 0.]])) is None
    np.testing.assert_allclose(gain_entropy([[.5, .5], [1., 1.], [0., 1.]], [0., 0.], [1., 1.]),
                               [1., 0., 0.])
    assert gain_entropy(np.array([4., 4.]), [4., 4.], [4., 4.]) == 0


def test_historical_topsis_definition():
    f = np.array([[.2, .5], [.5, .2]])
    np.testing.assert_allclose(topsis([[0., 0.], [.5, .5], [1., 1.]], [0., 0.], [1., 1.],
                                     problem="turning"), [1., .5, 0.])
    with pytest.raises(ValueError):
        topsis(f, [0., 0.], [1., 1.], problem="dtlz2")


def test_nbi_counts_all_model_and_finite_difference_queries():
    p = instance("dtlz5")
    original_evaluate = p._evaluate
    calls = [0]

    def counted(x, out, *args, **kwargs):
        calls[0] += len(x)
        original_evaluate(x, out, *args, **kwargs)

    p._evaluate = counted
    ledger = Ledger(1000)
    ax, payoff, _ = anchor_decisions("dtlz5", p, ledger)
    decision, status = solve(p, (0, 7), ax, payoff, [.5, .5], ledger, maxiter=30)
    assert ledger.evaluations == calls[0] <= 1000
    assert ledger.gradients > 0 and ledger.solver_calls == 1
    assert decision is not None and status["status"] == "accepted"
    assert status["equality_residual"] <= 1e-7
    with pytest.raises(ValueError, match="CHIM"):
        chim(np.ones((2, 2)))
    exhausted = Ledger(8)
    ax, payoff, _ = anchor_decisions("dtlz5", p, exhausted)
    decision, status = solve(p, (0, 7), ax, payoff, [.5, .5], exhausted)
    assert decision is None and status["status"] == "budget_exhausted"
    assert exhausted.evaluations == 8
