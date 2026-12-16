import numpy as np
import pytest
from moocore import igd_plus

from dse.history_protocols import IndependentOracle, equal_cardinality


def test_equal_cardinality_diversity_is_reference_blind_permutation_invariant():
    f = np.column_stack((np.arange(7.0), 6 - np.arange(7.0), np.zeros((7, 6))))
    d = f[[0, 2, 4, 6]]
    a, b, info = equal_cardinality(f, d, 48)
    assert len(a) == len(b) == 4 and not info["reference_data_used"]
    perm = [4, 2, 0, 6, 3, 1, 5]
    c, _, _ = equal_cardinality(f[perm], d[::-1], 48)
    np.testing.assert_array_equal(f[a], f[perm][c])
    _, _, small = equal_cardinality(f, d, 2)
    assert small["cardinality"] == 2


def test_duplicate_objectives_are_not_used_to_pad_cardinality():
    f = np.array([[0.0, 1.0] + [0.0] * 6, [1.0, 0.0] + [0.0] * 6])
    a, b, info = equal_cardinality(np.repeat(f, 3, axis=0), f, 100)
    assert info["cardinality"] == 2 and len(a) == len(b) == 2


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_independent_java_global_dominance_and_igd_against_bruteforce(seed):
    rng = np.random.default_rng(seed)
    f = rng.uniform(-2, 3, (73, 8))
    ref = rng.uniform(-1, 2, (29, 8))
    expected = np.array([not any(np.all(q <= p) and np.any(q < p) for q in f) for p in f])
    nd = f[expected]
    oracle = IndependentOracle()
    try:
        result = oracle.measure(nd, ref, np.ones(8), queries=f)
    finally:
        oracle.close()
    naive = np.minimum.reduce([np.linalg.norm(np.maximum(p - ref, 0), axis=1) for p in nd]).mean()
    assert result["dominated_archive_rows"] == result["unrepresented_nd_source_rows"] == 0
    assert result["dominated_source_rows"] == np.count_nonzero(~expected)
    assert result["igd_plus"] == pytest.approx(naive, abs=1e-12)
    assert result["igd_plus"] == pytest.approx(igd_plus(nd, ref=ref), abs=1e-12)


def test_oracle_exposes_a_missing_nondominated_point_and_dominated_archive_member():
    f = np.array([[0.0, 1.0] + [0.0] * 6, [1.0, 0.0] + [0.0] * 6, [2.0, 2.0] + [0.0] * 6])
    oracle = IndependentOracle()
    try:
        missing = oracle.measure(f[:1], f[:1], np.ones(8), queries=f)
        bad = oracle.measure(f, f[:1], np.ones(8), queries=f)
    finally:
        oracle.close()
    assert missing["unrepresented_nd_source_rows"] == 1
    assert bad["dominated_archive_rows"] == 1


def test_known_two_dimensional_distance_in_eight_objectives():
    points = np.array([[1.0, 1.0] + [0.0] * 6])
    ref = np.array([[0.0, 0.0] + [0.0] * 6, [2.0, 2.0] + [0.0] * 6])
    oracle = IndependentOracle()
    try:
        result = oracle.measure(points, ref, np.ones(8))
    finally:
        oracle.close()
    assert result["igd_plus"] == pytest.approx(np.sqrt(2) / 2)
