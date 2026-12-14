from itertools import combinations
from unittest.mock import patch

import numpy as np
import pytest

from dse._legacy.desc import Geometry
from dse.geometry import _select_geometry, overlap_geometry, select_cover
from dse.intersections import NUMERICALLY_INCONCLUSIVE, GeometryUnresolved, IntersectionResult
from dse.validation.geometry_oracles import exhaustive_cover, polygon_clip


@pytest.mark.parametrize("seed", [19100, 19101, 19102])
def test_selector_with_independent_polygon_measure_and_all_candidate_families(seed):
    points = np.random.default_rng(seed).uniform(-1, 1, (5, 2))
    geo = overlap_geometry(points)
    overlaps = np.zeros_like(geo.margins)
    for i, j in combinations(range(len(geo.subsets)), 2):
        o = polygon_clip(points[list(geo.subsets[i])], points[list(geo.subsets[j])])["overlap"]
        o = 1. if o >= 1 - 1e-8 else 0. if o <= 1e-8 else o
        overlaps[i, j] = overlaps[j, i] = o
    winner, _ = exhaustive_cover(geo.subsets, geo.edges, overlaps, 5)
    expected = tuple(geo.subsets[i] for i in winner)
    actual, _ = select_cover(points)
    assert actual == expected
    assert set().union(*map(set, actual)) == set(range(5))
    assert all(len(group) == 3 for group in actual)


def test_worst_overlap_precedes_group_count():
    # Abstract combinatorial fixture; no claim that the supplied weight matrix
    # is a realizable simplex geometry. It isolates the selector's hierarchy.
    cells = [(0, 1, 2), (3, 4, 5), (0, 3, 4), (1, 3, 5), (2, 4, 5)]
    overlaps = np.ones((5, 5)) - np.eye(5)
    overlaps[2:, 2:] = 0.
    geo = Geometry(np.zeros((6, 2)), cells, np.ones(5), [], overlaps, True)
    winner, key = exhaustive_cover(cells, geo.edges, overlaps, 6)
    actual, ratios = _select_geometry(geo, overlaps)
    assert winner == (2, 3, 4) and key[:2] == (0., 3)
    assert actual == tuple(cells[i] for i in winner) and max(ratios) == 0.


@pytest.mark.parametrize("edges,expected", [([2, 2, 1, 8], (0, 1)),
                         ([2, 2, 2, 3], (2, 3)), ([1, 1, 1, 1], (0, 1))])
def test_bottleneck_then_sum_then_indices(edges, expected):
    cells = [(0, 1), (2, 3), (0, 2), (1, 3)]
    overlaps = np.zeros((4, 4))
    geo = Geometry(np.zeros((4, 1)), cells, np.array(edges, dtype=float), [], overlaps, True)
    oracle, _ = exhaustive_cover(cells, edges, overlaps, 4)
    actual, _ = _select_geometry(geo, overlaps)
    assert oracle == expected and actual == tuple(cells[i] for i in expected)


def test_selector_propagates_inconclusive_pair_instead_of_fabricating_cover():
    result = IntersectionResult(NUMERICALLY_INCONCLUSIVE, None, None, None, None, {"test": "forced"})
    with patch("dse.geometry.intersection_fraction", side_effect=GeometryUnresolved(result)):
        with pytest.raises(GeometryUnresolved):
            select_cover(np.array([[0., 0.], [1., 0.], [0., 1.], [1., 1.]]))


def test_degenerate_candidates_are_excluded_with_all_labels_retained():
    points = np.array([[0., 0.], [1., 0.], [0., 1.], [0., 0.]])
    geo = overlap_geometry(points)
    assert len(geo.degenerate) == 2 and len(geo.subsets) == 2
    groups, overlaps = select_cover(points)
    assert set().union(*map(set, groups)) == set(range(4))
    assert len(groups) == 2 and max(overlaps) == 1.
