from itertools import combinations
from math import factorial

import numpy as np
import pytest

from dse.coverage_geometry import partition, CoverageUnresolved
from dse.coverage_selection import candidate_complex, select_maximum_coverage
from dse.intersections import intersection


@pytest.mark.parametrize("d", [1, 2, 3, 4, 7])
def test_identical_and_three_way_intersections_have_one_volume(d):
    simplex = np.vstack((np.zeros(d), np.eye(d)))
    c = partition([simplex, simplex.copy(), simplex.copy()])
    r = c.selected([0, 1, 2])
    assert r["union_volume"] == pytest.approx(1 / factorial(d))
    assert r["coverage"] == pytest.approx(1)
    assert r["volumetric_redundancy"] == pytest.approx(2 / factorial(d))
    assert r["maximum_overlap"] == pytest.approx(1)


@pytest.mark.parametrize("d", [1, 2, 3, 4])
@pytest.mark.parametrize("kind", ["disjoint", "face", "partial", "contained"])
def test_union_against_closed_form_orthant_simplex_intersection(d, kind):
    a = np.vstack((np.zeros(d), np.eye(d)))
    b = {
        "disjoint": a + 3,
        "face": a * np.r_[-1.0, np.ones(d - 1)],
        "partial": a + np.r_[0.25, np.zeros(d - 1)],
        "contained": a / 2,
    }[kind]
    expected_intersection = {
        "disjoint": 0.0,
        "face": 0.0,
        "partial": 0.75**d / factorial(d),
        "contained": 0.5**d / factorial(d),
    }[kind]
    r = partition([a, b]).selected([0, 1])
    va, vb = 1 / factorial(d), (0.5**d if kind == "contained" else 1) / factorial(d)
    assert r["union_volume"] == pytest.approx(va + vb - expected_intersection, abs=1e-10)
    assert r["maximum_overlap"] == pytest.approx(expected_intersection / min(va, vb))


def test_nontrivial_triple_interval_union():
    c = partition([np.array([[0.0], [2.0]]), np.array([[1.0], [3.0]]), np.array([[1.5], [4.0]])])
    assert c.selected([0, 1, 2])["union_volume"] == pytest.approx(4.0)
    assert c.selected([0, 2])["union_volume"] == pytest.approx(4.0)
    assert c.selected([])["coverage"] == 0


def test_two_triangles_sharing_a_face_cover_square():
    a = np.array([[0.0, 0.0], [1.0, 0.0], [1.0, 1.0]])
    b = np.array([[0.0, 0.0], [1.0, 1.0], [0.0, 1.0]])
    r = partition([a, b]).selected([0, 1])
    assert r["coverage"] == pytest.approx(1)
    assert r["maximum_overlap"] == 0
    assert r["volumetric_redundancy"] == pytest.approx(0, abs=1e-12)


def test_union_matches_independent_exact_rational_pair_oracle():
    a = np.array([[0.0, 0.0], [1.0, 0.0], [0.0, 1.0]])
    b = a + [0.25, 0.0]
    exact = intersection(a, b, exact=True)
    assert exact.diagnostics["method"] == "exact rational active-set enumeration"
    c = partition([a, b])
    assert c.selected([0, 1])["union_volume"] == pytest.approx(1 - exact.measure)
    assert c.selected([0])["coverage"] < 1


@pytest.mark.parametrize("d", [2, 3])
def test_translation_rotation_uniform_scale_invariance(d):
    a = np.vstack((np.zeros(d), np.eye(d)))
    b = a + np.r_[0.25, np.zeros(d - 1)]
    q, _ = np.linalg.qr(np.arange(1.0, d * d + 1).reshape(d, d) + np.eye(d))
    before = partition([a, b]).selected([0, 1])
    after = partition([(s @ q) * 7.3 + np.arange(d) * 11 for s in (a, b)]).selected([0, 1])
    assert after["coverage"] == pytest.approx(before["coverage"])
    assert after["maximum_overlap"] == pytest.approx(before["maximum_overlap"])
    assert after["union_volume"] == pytest.approx(before["union_volume"] * 7.3**d)


def test_degenerate_and_resource_failure_do_not_become_coverage_zero():
    with pytest.raises(CoverageUnresolved, match="Degenerate"):
        partition([np.array([[0.0, 0.0], [1.0, 0.0], [2.0, 0.0]])])
    a = np.array([[0.0, 0.0], [1.0, 0.0], [0.0, 1.0]])
    with pytest.raises(CoverageUnresolved, match="time limit"):
        partition([a, a + [0.25, 0]], time_limit=0)
    with pytest.raises(CoverageUnresolved, match="cell limit"):
        partition([a, a + [0.25, 0]], max_cells=1)


def test_coincident_anchors_keep_all_original_labels():
    points = np.array([[0.0, 0.0], [1.0, 0.0], [0.0, 1.0], [0.0, 0.0]])
    geometry, c = candidate_complex(points)
    assert len(geometry.subsets) == 2 and len(geometry.degenerate) == 2
    r = select_maximum_coverage(points, prepared=(geometry, c))
    assert r["groups"] == [[0, 1, 2], [1, 2, 3]]
    assert r["maximum_overlap"] == 1 and r["coverage"] == pytest.approx(1)


def test_lexicographic_selection_against_all_square_families_analytic_oracle():
    points = np.array([[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]])
    result = select_maximum_coverage(points)
    # Independent four-sector oracle: each triangle covers two quarter-square
    # sectors. Enumerate all 15 families, not the implementation's cells/MILP.
    candidates = list(combinations(range(4), 3))
    sectors = [set((0, 1)), set((0, 3)), set((2, 3)), set((1, 2))]
    # Candidate order is 012,013,023,123: each missing-corner triangle uses
    # the two sectors incident to its right-angle corner.
    winners = []
    for bits in range(1, 16):
        ids = [i for i in range(4) if bits & (1 << i)]
        if set().union(*(set(candidates[i]) for i in ids)) != set(range(4)):
            continue
        area = len(set().union(*(sectors[i] for i in ids))) / 4
        overlap = max(
            (len(sectors[i] & sectors[j]) / 2 for i, j in combinations(ids, 2)), default=0
        )
        winners.append(((-area, overlap, len(ids), -1.0, -len(ids), tuple(ids)), ids))
    best = min(winners)[1]
    assert result["groups"] == [list(candidates[i]) for i in best]
    assert result["groups"] == [[0, 1, 2], [0, 2, 3]]
    assert result["coverage"] == pytest.approx(1)


def test_label_permutation_preserves_criteria_but_can_change_index_tie():
    points = np.array([[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]])
    a = select_maximum_coverage(points)
    permutation = [0, 1, 3, 2]
    b = select_maximum_coverage(points[permutation])
    for k in ("coverage", "maximum_overlap", "minimum_edge", "sum_minimum_edges"):
        assert a[k] == pytest.approx(b[k])
    assert len(a["groups"]) == len(b["groups"])
    mapped = {tuple(sorted(permutation[i] for i in group)) for group in b["groups"]}
    assert mapped != {tuple(g) for g in a["groups"]}


def test_milp_timeout_keeps_feasible_incumbent_without_claiming_lex_optimum(monkeypatch):
    from types import SimpleNamespace
    import dse.coverage_selection as module

    monkeypatch.setattr(
        module,
        "milp",
        lambda *a, **k: SimpleNamespace(status=1, message="time limit", fun=None, x=None),
    )
    r = select_maximum_coverage(np.array([[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]]))
    assert r["coverage"] == pytest.approx(1)
    assert "UNRESOLVED" in r["certification"]
    assert r["interruption_reason"] and r["coverage_gap"] < 1e-8
    assert not r["global_exact_rational_certificate"]


def test_thin_positive_admissible_region_is_not_silently_lost():
    outer = np.array([[0.0, 0.0], [1.0, 0.0], [0.0, 1.0]])
    thin = np.array([[0.1, 1e-10], [0.2, 1e-10], [0.1, 1e-9]])
    from dse.geometry import full_dimensional

    assert full_dimensional(thin)
    with pytest.raises(CoverageUnresolved, match="positive simplex volumes"):
        partition([outer, thin])
