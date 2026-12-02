"""Independent hand-checkable special cases; not a full cross-language certification."""

import numpy as np
import pytest

from dse.maf import MaF


def test_maf8_vertex_distances_and_center():
    p = MaF(8, n_obj=8)
    np.testing.assert_allclose(p.evaluate([[0., 0.]]), np.ones((1, 8)))
    np.testing.assert_allclose(np.diag(p.evaluate(p.vertices)), 0., atol=1e-14)
    np.testing.assert_allclose(p.evaluate([p.vertices[0]])[0, 1], np.sqrt(2 - np.sqrt(2)))


def test_maf9_line_distances_and_original_invalid_regions():
    p = MaF(9, n_obj=8)
    np.testing.assert_allclose(p.evaluate([[0., 0.]], return_values_of=["F"]),
                               np.full((1, 8), np.cos(np.pi / 8)))
    assert not p.invalid_mask(p.vertices).any()
    assert not p.invalid_mask([[0., 0.]])[0]
    assert len(p.polygons) == 16
    # Every reflected polygon has an excluded point outside the original polygon.
    examples = [np.mean(polygon, axis=0) for polygon in p.polygons]
    assert p.invalid_mask(np.asarray(examples)).all()


def test_maf6_spherical_front_and_100_g_scaling():
    p = MaF(6, n_obj=8)
    x = np.full((1, p.n_var), .5)
    f = p.evaluate(x)
    assert np.isclose(np.linalg.norm(f), 1.)
    x[:, 7:] = 0.
    f = p.evaluate(x)
    assert np.isclose(np.linalg.norm(f), 1 + 100 * 10 * .25)


def test_maf13_exact_zero_and_repeated_objectives():
    p = MaF(13, n_obj=8, n_var=5)
    f = p.evaluate([[0., 0., 0., 0., 0.]])[0]
    np.testing.assert_allclose(f, [0., 0., 1., 1., 1., 1., 1., 1.])
    with pytest.raises(ValueError):
        MaF(7)
