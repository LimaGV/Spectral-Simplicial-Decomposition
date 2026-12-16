"""Bind the already-selected policy B to the narrowly authorized pilot scope.

No group selection, reference-front inspection, optimizer or metric is called.
The immutable adaptive payoff/normalization remains policy A's original record;
the independently frozen B family has its own pinned provenance.
"""

from copy import deepcopy
import hashlib
import json

import numpy as np

from .environment import ROOT
from .geometry import full_dimensional

BASE = "7a8855817a2609149d442260816a1a252fa597c5"
SEEDS = (202612151, 202612152, 202612153)
DESIGNS = {
    "maf8": "aed00824973b19df24fec83e4be9e32677201e58cc2990cbfbdb6e87e47d02f9",
    "maf9": "50468ba4f0d3989f2176f6f67f0e913d4ee3d14aa587f8246416803f4b3326d7",
}


def validate_configuration(config):
    if config.get("coverage_design") is None:
        return
    if (
        config["coverage_design"] != "B"
        or config.get("mode") != "pilot"
        or config.get("condition") != "DSC"
        or config.get("problem") not in DESIGNS
        or config.get("seed") not in SEEDS
        or config.get("budget") != 50000
        or config.get("population") != 48
        or config.get("algorithm") not in {"NSGA-II", "NSGA-III", "MOEA/D", "MOLA"}
        or config.get("coverage_design_sha256") != DESIGNS.get(config.get("problem"))
    ):
        raise ValueError("Policy B is restricted to the authorized 24 frozen MaF8/MaF9 pilots")


def load_design(config, payoff):
    if config.get("coverage_design") is None:
        return None
    validate_configuration(config)
    path = ROOT / f"reports/validation/maximum_geometric_coverage/cases/{config['problem']}-B.json"
    content = path.read_bytes()
    if hashlib.sha256(content).hexdigest() != config["coverage_design_sha256"]:
        raise ValueError("Frozen B design differs from commit 7a88558")
    design = json.loads(content)
    if (
        design["policy"] != "B"
        or design["payoff_record"] != payoff["record_sha256"]
        or design["problem"] != config["problem"]
        or design["n_groups"] != 6
        or design["certification"] != "OPTIMAL_DISCRETE_WITH_NUMERICAL_GEOMETRY"
    ):
        raise ValueError("B design/payoff binding differs")
    return design


def bind(design, payoff, points):
    points = np.asarray(points)
    if (
        design["payoff_record"] != payoff["record_sha256"]
        or hashlib.sha256(points.tobytes()).hexdigest() != design["projection_sha256"]
    ):
        raise ValueError("B design must use exactly the frozen payoff/projection")
    groups = tuple(tuple(g) for g in design["groups"])
    if (
        len(groups) != 6
        or set().union(*map(set, groups)) != set(range(8))
        or any(
            len(g) != points.shape[1] + 1
            or len(set(g)) != len(g)
            or not full_dimensional(points[list(g)])
            for g in groups
        )
    ):
        raise ValueError("Invalid frozen B groups")
    return groups, tuple(design["pair_overlaps"])


def audit_view(payoff, design):
    """Expected runtime groups for the existing X/F/budget audit, not a registry."""
    view = deepcopy(payoff)
    view["selected"]["geometry"]["groups"] = design["groups"]
    return view
