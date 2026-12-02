import hashlib
import json

import numpy as np
import pytest
import yaml

from dse._legacy.turning import DATA
from dse.budget import Ledger
from dse.environment import ROOT
from dse.geometry import select_cover
from dse.problems import anchor_decisions, make_problem
from dse.spectral import decompose

OLD = ROOT / "archive/legacy/recovered/simplexo_espectral"


@pytest.mark.parametrize("name", ["dtlz2", "dtlz5"])
def test_fresh_canonical_payoff_matches_preserved_original(name):
    archived = OLD / f"results/pilot/payoff_matrices/{name}-m8_canonical.npz"
    if not archived.exists():
        pytest.skip("Original historical NPZ is local-only")
    spec = yaml.safe_load((ROOT / f"configs/problems/{name}.yaml").read_text())
    p = make_problem(spec)
    x, payoff, _ = anchor_decisions(name, p, Ledger(8))
    with np.load(archived, allow_pickle=False) as old:
        np.testing.assert_allclose(payoff, old["P"], atol=1e-12)
        s = decompose(old["P"])
        assert s.dimensions["ceil"] == (7 if name == "dtlz2" else 1)


@pytest.mark.local_data
@pytest.mark.skipif(not DATA.exists(), reason="Recovered industrial data unavailable")
def test_turning_three_historical_triangles_and_full_label_cover():
    spec = yaml.safe_load((ROOT / "configs/problems/turning.yaml").read_text())
    p = make_problem(spec)
    ledger = Ledger(8)
    x, payoff, diagnostics = anchor_decisions("turning", p, ledger)
    s = decompose(payoff)
    groups, overlaps = select_cover(s.project(s.dimensions["ceil"]))
    assert s.dimensions["ceil"] == 2 and np.isclose(s.effective_rank, 1.393241, atol=1e-6)
    assert groups == ((0, 3, 5), (1, 4, 7), (2, 5, 6))
    assert set().union(*map(set, groups)) == set(range(8))
    assert max(overlaps) == 0 and ledger.evaluations == 8
    assert all(d["global_certificate"] for d in diagnostics)


def test_namespaced_port_sources_match_archived_hashes():
    if not OLD.exists():
        pytest.skip("Original historical snapshot unavailable")
    records = json.loads((ROOT / "docs/legacy_port_manifest.json").read_text())
    for row in records:
        original = OLD / row["source"].split("/", 1)[1]
        assert hashlib.sha256(original.read_bytes()).hexdigest() == row["source_sha256"]
        assert hashlib.sha256((ROOT / row["port"]).read_bytes()).hexdigest() == row["port_sha256"]
