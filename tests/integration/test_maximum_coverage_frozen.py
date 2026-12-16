import json

import numpy as np
import pytest

from dse.adaptive_dsc import DEFAULT_STORE
from dse.coverage_decision import maf8_local_union, maf9_original_polygon_coverage
from dse.coverage_selection import candidate_complex, select_maximum_coverage
from dse.environment import ROOT


@pytest.fixture(scope="module")
def designs():
    results = {}
    for name in ("dtlz1", "dtlz2", "dtlz5", "wfg3", "wfg4", "maf8", "maf9", "maf13"):
        store = ROOT / DEFAULT_STORE / name
        active = json.loads((store / "active.json").read_text(encoding="utf-8"))
        record = json.loads(
            (store / f"selected-{active['record_sha256']}.json").read_text(encoding="utf-8")
        )
        p = np.array(record["selected"]["geometry"]["projection"])
        geometry, c = candidate_complex(p)
        b = select_maximum_coverage(p, prepared=(geometry, c))
        a = record["selected"]["geometry"]["groups"]
        before = c.selected([geometry.subsets.index(tuple(g)) for g in a])
        results[name] = (record, p, geometry, c, b, before)
    return results


@pytest.mark.parametrize(
    "name,dimension,old,new",
    [
        ("dtlz1", 7, 1, 1),
        ("dtlz2", 7, 1, 1),
        ("dtlz5", 1, 7, 7),
        ("wfg3", 1, 7, 7),
        ("wfg4", 7, 1, 1),
        ("maf8", 3, 2, 6),
        ("maf9", 2, 3, 6),
        ("maf13", 2, 6, 6),
    ],
)
def test_eight_frozen_benchmarks_all_labels_full_dimension_full_coverage(
    designs, name, dimension, old, new
):
    record, p, geometry, c, b, a = designs[name]
    assert p.shape == (8, dimension)
    assert len(record["selected"]["geometry"]["groups"]) == old
    assert len(b["groups"]) == new
    assert b["coverage"] == pytest.approx(1)
    assert b["certification"] == "OPTIMAL_DISCRETE_WITH_NUMERICAL_GEOMETRY"
    assert set().union(*map(set, b["groups"])) == set(range(8))
    assert all(len(g) == dimension + 1 and len(set(g)) == dimension + 1 for g in b["groups"])
    assert len(geometry.subsets) + len(geometry.degenerate) in (1, 28, 56, 70)
    assert not b["global_exact_rational_certificate"]


def test_old_maf8_and_maf9_spectral_gaps_and_diagnostic_example(designs):
    *_, b, a = designs["maf8"]
    assert a["coverage"] == pytest.approx(1.5 - np.sqrt(2))
    assert a["maximum_overlap"] == 0
    _, p, geometry, c, _, _ = designs["maf8"]
    example = [[0, 1, 2, 3], [0, 3, 4, 5], [0, 5, 6, 7]]
    r = c.selected([geometry.subsets.index(tuple(g)) for g in example])
    assert r["coverage"] == pytest.approx(1 - 1 / np.sqrt(2))
    assert r["maximum_overlap"] == 0
    assert maf8_local_union(example)[0]["coverage"] == pytest.approx(1)
    assert maf8_local_union(b["groups"])[0]["coverage"] == pytest.approx(1)
    assert designs["maf9"][-1]["coverage"] == pytest.approx(0.75 - 1 / (2 * np.sqrt(2)))


def test_maf9_spectral_full_coverage_does_not_imply_local_ps_interior_coverage(designs):
    record, _, _, _, b, _ = designs["maf9"]
    assert maf9_original_polygon_coverage(record["selected"]["geometry"]["groups"])["coverage"] == 0
    assert maf9_original_polygon_coverage(b["groups"])["coverage"] == 0
    assert maf9_original_polygon_coverage([[0, 3, 5]])["coverage"] == 1


@pytest.mark.parametrize("name", ["dtlz5", "wfg3", "maf13"])
def test_coincident_anchors_force_overlap_without_losing_labels(designs, name):
    record, p, _, _, b, _ = designs[name]
    assert len(np.unique(p, axis=0)) in (2, 3)
    assert b["maximum_overlap"] == pytest.approx(1)
    assert b["groups"] == record["selected"]["geometry"]["groups"]
