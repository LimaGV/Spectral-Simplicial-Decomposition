import itertools
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pytest

from dse.intersections import (DEGENERATE_SIMPLEX, DISJOINT_CONFIRMED, INTERSECTION_CONFIRMED,
                               INVALID_INPUT, NUMERICALLY_INCONCLUSIVE, GeometryUnresolved,
                               intersection, intersection_fraction)
from dse.validation.geometry_oracles import orthant_simplex_intersection, polygon_clip


@pytest.mark.parametrize("shift,exists,dimension,ratio", [(2., False, -1, 0.),
                         (0., True, 1, 1.), (1., True, 0, 0.), (.5, True, 1, .5)])
def test_segment_contacts_and_ambient_measure(shift, exists, dimension, ratio):
    s = np.array([[0.], [1.]])
    result = intersection(s, s + shift)
    assert result.exists == exists and result.dimension == dimension
    assert result.overlap == ratio and result.measure == ratio


@pytest.mark.parametrize("kind,expected_dimension,ratio", [("separate", -1, 0.),
                         ("vertex", 0, 0.), ("edge", 1, 0.), ("partial", 2, .5625),
                         ("identical", 2, 1.)])
def test_triangle_active_sets_against_independent_exact_clipping(kind, expected_dimension, ratio):
    a = np.array([[0., 0.], [1., 0.], [0., 1.]])
    b = {"separate": a + 2, "vertex": a + [1, 0], "edge": a * [1, -1],
         "partial": a + [.25, 0], "identical": a}[kind]
    expected, result = polygon_clip(a, b), intersection(a, b)
    assert result.dimension == expected_dimension == expected["dimension"]
    assert result.exists == expected["exists"]
    assert result.measure == expected["measure"] and result.overlap == expected["overlap"] == ratio


def test_thin_containment_has_full_overlap_despite_tiny_lp_margin():
    outer = np.array([[0., 0.], [1., 0.], [0., 1.]])
    inner = np.array([[.1, 1e-10], [.2, 1e-10], [.1, 1e-9]])
    result = intersection(outer, inner)
    assert result.status == INTERSECTION_CONFIRMED and result.dimension == 2
    assert result.overlap == 1. and np.isclose(result.measure, 4.5e-11, rtol=1e-14, atol=0)


@pytest.mark.parametrize("kind,dimension,overlap", [("separate", -1, 0.),
                         ("partial", 3, .421875), ("vertex", 0, 0.),
                         ("edge", 1, 0.), ("face", 2, 0.), ("identical", 3, 1.)])
def test_tetrahedra_distinguish_contact_dimension_from_volume(kind, dimension, overlap):
    a = np.vstack((np.zeros(3), np.eye(3)))
    b = {"separate": a + 2, "partial": a + [.25, 0, 0], "vertex": a + [1, 0, 0],
         "edge": a * [-1, -1, 1], "face": a * [1, 1, -1], "identical": a}[kind]
    result = intersection(a, b)
    assert result.dimension == dimension
    assert np.isclose(result.overlap, overlap, atol=1e-12)
    assert result.exists == (dimension >= 0)
    assert np.isclose(result.measure, overlap / 6, atol=1e-12)


@pytest.mark.parametrize("dimension", [4, 5, 6, 7])
def test_high_dimension_positive_volume_against_closed_form(dimension):
    a = np.vstack((np.zeros(dimension), np.eye(dimension)))
    offset = np.r_[.25, np.zeros(dimension - 1)]
    expected = orthant_simplex_intersection(np.zeros(dimension), 1, offset, 1)
    actual = intersection(a, a + offset)
    assert actual.status == INTERSECTION_CONFIRMED and actual.dimension == dimension
    assert np.isclose(actual.measure, expected["measure"], rtol=1e-10)
    assert np.isclose(actual.overlap, expected["overlap"], rtol=1e-10)


@pytest.mark.parametrize("height,status", [(0., DEGENERATE_SIMPLEX), (1e-12, DEGENERATE_SIMPLEX),
                         (9e-11, DEGENERATE_SIMPLEX), (1.1e-10, INTERSECTION_CONFIRMED)])
def test_degeneracy_is_explicit_and_preserves_historical_threshold(height, status):
    a = np.array([[0., 0.], [1., 0.], [0., height]])
    result = intersection(a, a)
    assert result.status == status
    if status == DEGENERATE_SIMPLEX:
        assert result.overlap is None
        with pytest.raises(GeometryUnresolved):
            intersection_fraction(a, a)


@pytest.mark.parametrize("left,right", [([[0, 0], [1, 1]], [[0, 0], [1, 1]]),
                         ([[0.], [np.nan]], [[0.], [1.]]), ("not numeric", [])])
def test_invalid_input_has_no_invented_geometric_answer(left, right):
    result = intersection(left, right)
    assert result.status == INVALID_INPUT and result.exists is None and result.overlap is None


def test_vertex_order_swap_and_translation_leave_exact_overlap_consistent():
    a = np.array([[0., 0.], [1., 0.], [0., 1.]])
    b = a + [.25, 0]
    for order in itertools.permutations(range(3)):
        for scale in (1e-6, 1., 1e6):
            left, right = a[list(order)] * scale + [1e4, -1e4], b * scale + [1e4, -1e4]
            expected = polygon_clip(left, right)
            assert intersection(left, right).overlap == expected["overlap"]
            assert intersection(right, left).overlap == expected["overlap"]


def test_unknown_highs_status_is_resolved_independently_in_3d():
    a = np.vstack((np.zeros(3), np.eye(3)))
    failed = SimpleNamespace(success=False, status=4, message="Unknown; primal status infeasible", x=None)
    with patch("dse.intersections.linprog", return_value=failed):
        result = intersection(a, a + [.25, 0, 0])
    assert result.status == INTERSECTION_CONFIRMED and result.overlap == .421875
    assert result.diagnostics["lp_status"] == 4
    assert result.diagnostics["method"] == "exact rational active-set enumeration"


def test_unresolved_high_dimension_never_becomes_zero_overlap():
    a = np.vstack((np.zeros(4), np.eye(4)))
    failed = SimpleNamespace(success=False, status=4, message="Unknown", x=None)
    with patch("dse.intersections.linprog", return_value=failed):
        result = intersection(a, a + [.25, 0, 0, 0])
        assert result.status == NUMERICALLY_INCONCLUSIVE and result.overlap is None
        with pytest.raises(GeometryUnresolved):
            intersection_fraction(a, a + [.25, 0, 0, 0])


def test_disjoint_status_is_positive_evidence_not_a_solver_failure():
    a = np.array([[0., 0.], [1., 0.], [0., 1.]])
    result = intersection(a, a + 3)
    assert result.status == DISJOINT_CONFIRMED and not result.exists
