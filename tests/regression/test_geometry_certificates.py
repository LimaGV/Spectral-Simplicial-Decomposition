import json

import numpy as np
import pytest

from dse.environment import ROOT
from dse.geometry import intersection, select_cover
from dse.spectral import decompose
from dse.validation.geometry_oracles import polygon_clip, spectral_from_covariance


def test_recorded_maf9_highs_failure_resolved_with_independent_predicates():
    fixture = json.loads((ROOT / "tests/fixtures/geometry_highs_maf9.json").read_text())
    result = intersection(fixture["left"], fixture["right"])
    oracle = polygon_clip(fixture["left"], fixture["right"])
    assert result.exists == oracle["exists"] and result.overlap == oracle["overlap"]
    groups, overlaps = select_cover(np.array(fixture["points"]))
    assert len(groups) == 3 and max(overlaps) <= 1e-8
    assert set().union(*map(set, groups)) == set(range(8))


@pytest.mark.parametrize("third,rank,dimension", [(0., 2, 2), (1e-12, 2, 2),
                         (1e-8, 3, 2), (1e-6, 3, 3)])
def test_analytic_hadamard_spectrum_and_historical_rounding(third, rank, dimension):
    h = np.array([[(-1.)**((i & j).bit_count()) for j in range(8)] for i in (1, 2, 3)])
    payoff = h.T @ np.diag([1., 1., third]) @ h
    actual = decompose(payoff)
    expected = np.r_[8 / np.sqrt(2 + third**2), 8 / np.sqrt(2 + third**2),
                     8 * third / np.sqrt(2 + third**2), np.zeros(5)]
    np.testing.assert_allclose(actual.singular, expected, atol=1e-14)
    assert actual.rank == rank and actual.dimensions["ceil"] == dimension
    assert np.isclose(actual.entropy, np.log(actual.effective_rank), atol=1e-15)


@pytest.mark.parametrize("name,dimension,q", [("wfg3", 1, 7), ("maf6", 1, 7),
                         ("maf8", 3, 2), ("maf9", 2, 3), ("maf13", 2, 6)])
def test_canonical_geometry_with_independent_spectral_energy(name, dimension, q):
    with np.load(ROOT / "reports/validation/payoff_matrices.npz") as arrays:
        payoff = arrays[f"{name}_P"]
    actual, oracle = decompose(payoff), spectral_from_covariance(payoff)
    np.testing.assert_allclose(actual.normalized, oracle["Z"], atol=2e-13)
    np.testing.assert_allclose(actual.energy, oracle["energy"], atol=2e-13)
    assert abs(actual.effective_rank - oracle["effective_rank"]) < 2e-12
    groups, _ = select_cover(actual.project(dimension))
    assert actual.dimensions["ceil"] == dimension and len(groups) == q
    assert set().union(*map(set, groups)) == set(range(8))


def test_repeated_singular_space_orthonormality_and_full_projection_distances():
    s = decompose(np.eye(8))
    np.testing.assert_allclose(s.basis.T @ s.basis, np.eye(7), atol=1e-13)
    projected = s.project(7)
    np.testing.assert_allclose(projected @ projected.T, s.normalized @ s.normalized.T, atol=1e-12)
    zero = decompose(np.ones((8, 8)))
    assert zero.rank == 0 and zero.dimensions == {}
