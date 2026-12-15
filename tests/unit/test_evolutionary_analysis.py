import json

import numpy as np
import pytest

from dse.environment import ROOT
from dse.evolutionary_analysis import (MILESTONES, geometric_context, monotonic_violations,
                                       prefix_indices, proportional_prefixes, relative_gain)
from dse.metrics import indicators, nondominated


@pytest.mark.parametrize("groups", [1, 2, 3, 4, 6, 7])
def test_balanced_prefixes_include_all_groups_and_are_nested(groups):
    q, r = divmod(50000, groups)
    quotas = [q + (i < r) for i in range(groups)]
    previous = np.zeros(groups, dtype=int)
    labels = np.repeat(np.arange(groups), quotas)
    for budget in MILESTONES:
        counts = proportional_prefixes(budget, quotas)
        assert counts.sum() == budget and np.all(counts >= previous)
        assert counts.min() > 0 and counts.max() - counts.min() <= 1
        selected = prefix_indices(labels, counts)
        assert len(selected) == budget
        assert np.array_equal(np.bincount(labels[selected], minlength=groups), counts)
        previous = counts
    np.testing.assert_array_equal(previous, quotas)


def test_nonuniform_proportional_prefix_and_early_stop():
    np.testing.assert_array_equal(proportional_prefixes(10, [60, 30, 10]), [6, 3, 1])
    with pytest.raises(ValueError, match="stopped"):
        prefix_indices(np.array([0, 0, 1]), [2, 2])
    with pytest.raises(ValueError):
        proportional_prefixes(101, [60, 30, 10])


def test_gain_orientation_zero_baseline_and_numeric_ties():
    assert relative_gain(10., 8., minimize=True)["percent"] == 20.
    assert relative_gain(10., 12., minimize=False)["percent"] == 20.
    assert relative_gain(0., 1., minimize=False) == dict(percent=None, classification="improves", baseline_zero=True)
    assert relative_gain(0., 0., minimize=False)["classification"] == "ties"
    assert relative_gain(1., 1 + 1e-12, minimize=True)["classification"] == "ties"


def test_monotonicity_detects_both_directions_and_uses_tolerance():
    good = [dict(budget=1, igd_plus=.5, hypervolume=.2), dict(budget=2, igd_plus=.4, hypervolume=.3)]
    assert not monotonic_violations(good)
    bad = [good[0], dict(budget=2, igd_plus=.6, hypervolume=.1)]
    assert {r["metric"] for r in monotonic_violations(bad)} == {"igd_plus", "hypervolume"}


def test_history_archive_can_recover_globally_lost_point_with_constraints():
    f = np.array([[.1, .8], [.8, .1], [.5, .5], [0., 0.]])
    x = np.arange(4)[:, None]
    g = np.array([[-1.], [-1.], [-1.], [1.]])
    _, b = nondominated(x, f, g)
    a = b[:1]
    args = (np.array([[.1, .8], [.8, .1]]), np.zeros(2), np.ones(2), np.ones(2))
    av, bv = indicators(a, *args), indicators(b, *args)
    assert bv["igd_plus"] < av["igd_plus"] and bv["hypervolume"] > av["hypervolume"]
    assert not np.any(np.all(b == [0., 0.], axis=1))


def test_maf6_tiny_edge_and_objective_overlap_are_read_from_frozen_metadata():
    r = json.loads((ROOT / "reports/validation/benchmark_extension/frozen_benchmarks/maf6.json").read_text())
    g = geometric_context(r)
    assert g["spectral_dimension"] == 1 and g["groups"] == 4
    assert g["minimum_projected_edge"] < 1e-8
    assert g["maximum_geometric_overlap"] == g["mean_objective_jaccard"] == 0
