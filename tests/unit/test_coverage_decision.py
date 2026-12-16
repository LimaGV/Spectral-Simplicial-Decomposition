import numpy as np
import pytest

from dse.coverage_decision import (
    maf8_local_union,
    maf9_interior_certificate,
    maf9_original_polygon_coverage,
    polygon_vertices,
)
from dse.maf import MaF


def test_maf8_original_half_and_diagnostic_full_area_have_analytic_values():
    a, _ = maf8_local_union([[0, 1, 2, 3], [4, 5, 6, 7]])
    example, _ = maf8_local_union([[0, 1, 2, 3], [0, 3, 4, 5], [0, 5, 6, 7]])
    assert a["hull_volume"] == pytest.approx(2 * np.sqrt(2))
    assert a["union_volume"] == pytest.approx(np.sqrt(2))
    assert a["coverage"] == pytest.approx(0.5)
    assert example["coverage"] == pytest.approx(1)
    assert example["maximum_overlap"] == pytest.approx(0, abs=1e-10)


@pytest.mark.parametrize(
    "group,full",
    [
        ([0, 1, 2], False),
        ([0, 3, 4], False),
        ([0, 2, 4], False),
        ([0, 3, 5], True),
        ([1, 4, 6], True),
    ],
)
def test_maf9_global_interior_efficiency_or_common_feasible_descent(group, full):
    r = maf9_interior_certificate(group)
    assert r["covers_entire_original_polygon"] == full
    normals = np.array(r["inward_normals"])
    if full:
        weights = np.array(r["positive_weights"])
        assert min(weights) > 0
        np.testing.assert_allclose(weights @ normals, 0, atol=1e-12)
    else:
        direction = np.array(r["descent_direction"])
        derivatives = normals @ direction
        assert max(derivatives) <= 1e-10 and min(derivatives) < -1e-8
        # A small step from the origin stays inside P, hence is feasible under
        # all excluded-domain restrictions. No benchmark response query is used.
        assert not MaF(9).invalid_mask([direction * 0.01])[0]


def test_maf9_anchor_hull_is_not_local_pareto_set():
    a = maf9_original_polygon_coverage([[0, 1, 2], [0, 3, 4], [5, 6, 7]])
    assert a["coverage"] == 0 and not a["local_ps_is_anchor_hull"]
    assert not a["full_feasible_domain_ps_characterized"]
    assert maf9_original_polygon_coverage([[0, 3, 5]])["coverage"] == 1


def test_original_polygon_and_edge_midpoints_remain_feasible_without_objective_calls(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Geometry validation cannot evaluate optimization responses")

    monkeypatch.setattr(MaF, "_evaluate", forbidden)
    p = MaF(9)
    v = polygon_vertices()
    samples = np.vstack((v, (v + np.roll(v, -1, axis=0)) / 2, v * 0.5, [[0, 0]]))
    assert not p.invalid_mask(samples).any()
    maf8_local_union([[0, 1, 2, 3], [4, 5, 6, 7]])
    maf9_original_polygon_coverage([[0, 3, 5]])
