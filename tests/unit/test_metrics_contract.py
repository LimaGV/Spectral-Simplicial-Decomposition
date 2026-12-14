from itertools import combinations

import numpy as np
import pytest
from scipy.spatial.distance import cdist

from dse.metrics import gain_entropy, indicators, normalize, spacing


def test_fixed_normalization_has_no_clipping_and_does_not_infer_population_extremes():
    ideal, nadir = np.arange(8.), np.arange(8.) + 2
    f = np.vstack((ideal - 2, nadir + 2, ideal + 1))
    np.testing.assert_allclose(normalize(f, ideal, nadir), [[-1] * 8, [2] * 8, [.5] * 8])
    np.testing.assert_array_equal(normalize(f[:1], ideal, nadir), normalize(f, ideal, nadir)[:1])


@pytest.mark.parametrize("bad_range", [0., -1., 1e-14])
def test_undefined_normalization_ranges_are_explicitly_rejected(bad_range):
    with pytest.raises(ValueError, match="range"):
        normalize(np.zeros((1, 8)), np.zeros(8), np.full(8, bad_range))


def test_igd_plus_direction_and_average_match_independent_eight_objective_formula():
    rng = np.random.default_rng(781)
    f, r = rng.random((3, 8)), rng.random((7, 8))
    expected = np.sqrt(np.sum(np.maximum(f[None, :, :] - r[:, None, :], 0.)**2, axis=2)).min(axis=1).mean()
    actual = indicators(f, r, np.zeros(8), np.ones(8), np.full(8, 1.1))
    assert actual["igd_plus"] == pytest.approx(expected)
    assert indicators(np.zeros((1, 8)), r, np.zeros(8), np.ones(8), np.full(8, 1.1))["igd_plus"] == 0.
    value = indicators(np.full((1, 8), .3), np.full((1, 8), .2), np.zeros(8), np.ones(8), np.full(8, 1.1))["igd_plus"]
    assert value == pytest.approx(np.sqrt(8) * .1)


def test_exact_hv_matches_inclusion_exclusion_and_ignores_only_zero_volume_boxes():
    f = np.array([[.1] * 8, [0., .2, .2, .2, .2, .2, .2, .2], [.3, 0., .3, .3, .3, .3, .3, .3]])
    point = np.full(8, 1.1)
    expected = 0.
    for size in range(1, 4):
        for indices in combinations(range(3), size):
            expected += (-1)**(size + 1) * np.prod(point - f[list(indices)].max(axis=0))
    outside = np.array([[1.2] * 8, [1.1] * 8])
    values = indicators(np.vstack((f, outside)), f, np.zeros(8), np.ones(8), point)
    assert values["hypervolume"] == pytest.approx(expected)
    assert values["hv_excluded_points"] == 2
    below_ideal = np.zeros((1, 8))
    below_ideal[0, 0] = -.2
    assert indicators(below_ideal, f, np.zeros(8), np.ones(8), point)["hypervolume"] == pytest.approx(1.3 * 1.1**7)


def test_spacing_preserves_l1_duplicates_and_sample_standard_deviation():
    f = np.vstack((np.zeros((2, 8)), np.eye(8), np.ones((1, 8))))
    distances = cdist(f, f, metric="cityblock")
    np.fill_diagonal(distances, np.inf)
    expected = np.std(distances.min(axis=1), ddof=1)
    assert spacing(f) == pytest.approx(expected)
    assert spacing([]) is None and spacing(np.empty((0, 8))) is None
    assert spacing(np.zeros((1, 8))) is None
    assert spacing(np.zeros((2, 8))) == 0.


def test_gain_entropy_is_balance_with_log_eight_and_explicit_zero_cases():
    y = np.ones((4, 8))
    y[0] = .5
    y[1, :2] = 0.
    y[2, 0] = 0.
    np.testing.assert_allclose(gain_entropy(y, np.zeros(8), np.ones(8)), [1., 1 / 3, 0., 0.], atol=1e-15)
    assert gain_entropy(np.ones(8), np.ones(8), np.ones(8)) == 0.
    equal = np.ones(8)
    equal[0] = 0.
    assert gain_entropy(np.zeros(8), np.zeros(8), equal) == pytest.approx(np.log(7) / np.log(8))


def test_empty_population_metrics_are_explicit():
    result = indicators([], np.zeros((1, 8)), np.zeros(8), np.ones(8), np.full(8, 1.1))
    assert result["igd_plus"] is result["spacing"] is result["gain_entropy"] is None
    assert result["hypervolume"] == 0.


@pytest.mark.parametrize("bad", [np.full((1, 8), np.nan), np.full((1, 8), np.inf), np.zeros((1, 7)), [1.] * 8])
def test_invalid_metric_inputs_are_rejected_before_library_calls(bad):
    with pytest.raises(ValueError):
        indicators(bad, np.zeros((1, 8)), np.zeros(8), np.ones(8), np.full(8, 1.1))


def test_invalid_reference_hv_point_and_gain_shapes_are_rejected():
    with pytest.raises(ValueError):
        indicators(np.zeros((1, 8)), [], np.zeros(8), np.ones(8), np.full(8, 1.1))
    with pytest.raises(ValueError):
        indicators(np.zeros((1, 8)), np.zeros((1, 8)), np.zeros(8), np.ones(8), [1.] * 7)
    with pytest.raises(ValueError):
        gain_entropy(np.zeros(8), np.zeros(7), np.ones(8))
