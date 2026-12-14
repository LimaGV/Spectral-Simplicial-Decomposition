"""One immutable active payoff per instance; shared costs remain explicit.

SHA-256 protects integrity of trusted local JSON, not against malicious rewrites.
Runtime never reruns payoff selection and never chooses by optimizer or run seed.
"""

import hashlib
import importlib.metadata
import json
import os
from pathlib import Path

import numpy as np

from ._legacy.turning import DATA
from .checkpoint import atomic_json, fingerprint
from .environment import ROOT
from .geometry import full_dimensional
from .payoff_candidates import CRITERIA_ORDER, POLICY, Settings, witness_membership
from .problems import NAMES
from .spectral import decompose

DEFAULT_STORE = "data/payoffs/geometric-payoff-selection-v2-dtlz7-wfg4"
KERNEL_FILES = ("anchors.py", "problems.py", "maf.py", "geometry.py", "intersections.py",
                "spectral.py", "payoff_candidates.py", "payoff_selection.py", "payoff_store.py",
                "budget.py", "_legacy/problems.py", "_legacy/spectral.py", "_legacy/desc.py", "_legacy/turning.py")


def instance_identity(name, spec):
    if name not in NAMES or spec["name"] != name or spec["n_objectives"] != 8:
        raise ValueError("Wrong configured instance")
    kernel = {p: hashlib.sha256((ROOT / "src/dse" / p).read_bytes()).hexdigest() for p in KERNEL_FILES}
    data = hashlib.sha256(DATA.read_bytes()).hexdigest() if name == "turning" else None
    return {"spec_sha256": fingerprint(spec), "kernel_sha256": fingerprint(kernel), "data_sha256": data,
            "packages": {k: importlib.metadata.version(k) for k in ("numpy", "scipy", "pymoo")}}


def _unsigned(record):
    return {k: v for k, v in record.items() if k != "record_sha256"}


def _check_payload(record, name, spec):
    if record.get("schema") != 1 or record.get("policy") != POLICY or record.get("problem") != name:
        raise ValueError("Invalid frozen payoff schema/policy/instance")
    if fingerprint(_unsigned(record)) != record.get("record_sha256"):
        raise ValueError("Corrupt frozen payoff record")
    winner = record["selected"]
    if winner.get("criterion_order") != list(CRITERIA_ORDER):
        raise ValueError("Frozen payoff criterion order differs")
    p, x = np.asarray(winner["payoff"]), np.asarray(winner["anchor_x"])
    if p.shape != (8, 8) or x.shape != (8, spec["n_variables"]) or not np.isfinite(p).all() or not np.isfinite(x).all():
        raise ValueError("Malformed frozen decisions/payoff")
    g = winner["geometry"]
    groups = g["groups"]
    if (g["status"] != "VALID" or not 1 <= g["dimension"] <= 7 or not groups or
            any(len(group) != g["dimension"] + 1 or len(set(group)) != len(group) for group in groups) or
            set().union(*map(set, groups)) != set(range(8)) or len(groups) != g["n_groups"] or
            len(winner["anchors"]) != 8 or not all(r["accepted"] for r in winner["anchors"])):
        raise ValueError("Frozen payoff lacks certified anchors/full objective coverage")
    return record


def _check_record(record, name, spec):
    _check_payload(record, name, spec)
    if record["instance_identity"] != instance_identity(name, spec):
        raise ValueError("Frozen payoff source, instance, packages or data differ")
    return record


def load_selected(store, name, spec):
    if name not in NAMES:
        raise ValueError("Unknown instance")
    directory = Path(store) / name
    pointer = json.loads((directory / "active.json").read_text(encoding="utf-8"))
    filename = pointer["record"]
    if Path(filename).name != filename or filename != f"selected-{pointer['record_sha256']}.json":
        raise ValueError("Invalid active payoff pointer")
    record = _check_record(json.loads((directory / filename).read_text(encoding="utf-8")), name, spec)
    if record["record_sha256"] != pointer["record_sha256"] or record["selection_id"] != pointer["selection_id"]:
        raise ValueError("Active payoff identity differs")
    return record


def freeze_selection(store, name, spec, result):
    if result.get("status") != "SELECTED" or result.get("problem") != name or result.get("winner") is None:
        raise ValueError("Cannot freeze a blocked or wrong-instance selection")
    winner = result["winner"]
    geometry = {k: v for k, v in winner["geometry"].items() if k not in {"cpu_seconds", "wall_seconds"}}
    selected = {k: winner[k] for k in ("id", "ordinal", "origin", "choices", "anchors", "anchor_x", "payoff", "criterion_order", "lexicographic_criteria")}
    selected["geometry"] = geometry
    identity = instance_identity(name, spec)
    stable = {"policy": POLICY, "problem": name, "settings": result["settings"],
              "instance_identity": identity, "selected": selected}
    if "migration_source" in result:
        stable["migration_source"] = result["migration_source"]
    record = {"schema": 1, **stable, "selection_id": fingerprint(stable),
              "canonical_x": result["candidate_bundle"]["canonical_x"],
              "canonical_payoff": result["candidate_bundle"]["canonical_payoff"],
              "costs": result["costs"],
              "exploration": {k: result[k] for k in ("unique_payoffs_evaluated", "valid_unique_payoffs", "combinations_evaluated")}}
    if "migration_verification" in result:
        record["migration_verification"] = result["migration_verification"]
    record["record_sha256"] = fingerprint(record)
    _check_record(record, name, spec)
    directory = Path(store) / name
    directory.mkdir(parents=True, exist_ok=True)
    lock = directory / "FREEZE.lock"
    descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    os.close(descriptor)
    try:
        if (directory / "active.json").exists():
            existing = load_selected(store, name, spec)
            if existing["selection_id"] != record["selection_id"]:
                raise FileExistsError("An active payoff already exists; use an explicitly new study registry")
            return existing
        filename = f"selected-{record['record_sha256']}.json"
        path = directory / filename
        if not path.exists():
            atomic_json(path, record)
        atomic_json(directory / "active.json", {"record": filename, "record_sha256": record["record_sha256"],
                                               "selection_id": record["selection_id"]})
        return load_selected(store, name, spec)
    finally:
        lock.unlink(missing_ok=True)


def restore_for_run(record, problem, ledger):
    """Eight actual verification queries; keep the stored payoff and groups frozen."""
    settings = Settings(**record["settings"])
    selected = record["selected"]
    x, payoff = np.asarray(selected["anchor_x"]), np.asarray(selected["payoff"])
    canonical = np.asarray(record["canonical_x"])
    for i, row in enumerate(selected["anchors"]):
        if not witness_membership(record["problem"], problem, i, x[i], row["witness"], canonical, settings):
            raise ValueError("Frozen anchor is outside its certified family")
    f, g, h = ledger.evaluate(problem, x, "frozen_payoff_verification")
    if (not np.allclose(f, payoff, atol=settings.optimality_atol, rtol=settings.optimality_rtol) or
            (g.size and np.any(g > settings.feasibility_atol)) or
            (h.size and np.any(np.abs(h) > settings.feasibility_atol)) or
            np.any(x < problem.xl - settings.box_atol) or np.any(x > problem.xu + settings.box_atol)):
        raise ArithmeticError("Frozen payoff objective/domain verification failed")
    references = np.array([r["reference"] for r in selected["anchors"]])
    if np.any(np.abs(f.diagonal() - references) > settings.optimality_atol + settings.optimality_rtol * abs(references)):
        raise ArithmeticError("Frozen individual optima no longer attain certified bounds")
    spectrum = decompose(payoff)
    geometry = selected["geometry"]
    if spectrum.dimensions.get("ceil") != geometry["dimension"]:
        raise ArithmeticError("Frozen spectral dimension differs on this platform")
    points = np.asarray(geometry["projection"])
    groups = tuple(tuple(g) for g in geometry["groups"])
    if points.shape != (8, geometry["dimension"]) or not all(full_dimensional(points[list(g)]) for g in groups):
        raise ValueError("Malformed/degenerate frozen simplex")
    return x, payoff, spectrum, points, groups, tuple(geometry["overlaps"]), selected["anchors"]
