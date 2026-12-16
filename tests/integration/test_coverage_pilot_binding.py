"""Only the new configuration/binding integration; no optimization/model calls."""

import hashlib
import json

import numpy as np
import pytest
import yaml

from dse.adaptive_dsc import DEFAULT_STORE, POLICY
from dse.coverage_pilot import DESIGNS, bind, load_design
from dse.environment import ROOT
from dse.maf import MaF
from dse.runner import read_config

pytestmark = pytest.mark.adaptive_mola_pilot


@pytest.mark.parametrize("algorithm", ["NSGA-II", "NSGA-III", "MOEA/D", "MOLA"])
def test_frozen_b_binding_for_authorized_algorithms_without_model_queries(
    tmp_path, monkeypatch, algorithm
):
    def forbidden(*a, **kw):
        raise AssertionError("Binding integration must not run a benchmark")

    monkeypatch.setattr(MaF, "_evaluate", forbidden)
    for name in ("maf8", "maf9"):
        cfg = dict(
            schema=1,
            mode="pilot",
            problem=name,
            algorithm=algorithm,
            condition="DSC",
            seed=202612151,
            budget=50000,
            population=48,
            payoff_policy=POLICY,
            coverage_design="B",
            coverage_design_sha256=DESIGNS[name],
        )
        path = tmp_path / f"{name}.yaml"
        path.write_text(yaml.safe_dump(cfg))
        configured, _ = read_config(path)
        store = ROOT / DEFAULT_STORE / name
        digest = json.loads((store / "active.json").read_text())["record_sha256"]
        payoff = json.loads((store / f"selected-{digest}.json").read_text())
        before = hashlib.sha256(json.dumps(payoff, sort_keys=True).encode()).hexdigest()
        design = load_design(configured, payoff)
        points = np.array(payoff["selected"]["geometry"]["projection"])
        groups, overlaps = bind(design, payoff, points)
        assert list(map(list, groups)) == design["groups"] and len(groups) == 6
        assert max(overlaps) == 0
        assert before == hashlib.sha256(json.dumps(payoff, sort_keys=True).encode()).hexdigest()
        if algorithm == "MOLA":
            assert configured["mola_parameters"] == dict(
                refinement=0.4, grids=30, archive_size=100, checkpoint_interval=1000
            )


def test_b_binding_rejects_unapproved_scope_and_changed_projection(tmp_path):
    cfg = dict(
        schema=1,
        mode="campaign",
        problem="maf8",
        algorithm="NSGA-II",
        condition="DSC",
        seed=202612151,
        budget=50000,
        population=48,
        payoff_policy=POLICY,
        coverage_design="B",
        coverage_design_sha256=DESIGNS["maf8"],
    )
    path = tmp_path / "invalid.yaml"
    path.write_text(yaml.safe_dump(cfg))
    with pytest.raises(ValueError):
        read_config(path)
    store = ROOT / DEFAULT_STORE / "maf8"
    digest = json.loads((store / "active.json").read_text())["record_sha256"]
    payoff = json.loads((store / f"selected-{digest}.json").read_text())
    cfg["mode"] = "pilot"
    design = load_design(cfg, payoff)
    points = np.array(payoff["selected"]["geometry"]["projection"])
    with pytest.raises(ValueError, match="projection"):
        bind(design, payoff, points + 1e-5)
