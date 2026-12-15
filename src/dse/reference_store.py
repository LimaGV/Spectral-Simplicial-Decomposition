"""Immutable common synthetic references and metric parameters, independent of runs."""

import hashlib
import importlib.metadata
import json
import os
import shutil
from pathlib import Path

import numpy as np
from moocore import is_nondominated

from .checkpoint import atomic_json, fingerprint
from .environment import ROOT
from .metrics import normalize
from .problems import NAMES

POLICY = "frozen-synthetic-reference-v1"
DEFAULT_REFERENCE_STORE = "data/references/frozen/reference-metrics-v1"
PUBLIC = ROOT / "reports/validation/references_and_metrics/frozen"
SYNTHETIC_NAMES = tuple(n for n in NAMES if n != "turning")


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def definition_identity():
    return fingerprint({p: sha256(ROOT / p) for p in ("src/dse/metrics.py", "configs/metrics.yaml")})


def versions():
    return {name: importlib.metadata.version(name) for name in ("numpy", "scipy", "pymoo", "moocore")}


def check_record(record, name, spec):
    if name not in SYNTHETIC_NAMES or record.get("schema") != 1 or record.get("policy") != POLICY or record.get("problem") != name:
        raise ValueError("Invalid synthetic metric reference schema/policy/instance")
    if fingerprint({k: v for k, v in record.items() if k != "record_sha256"}) != record.get("record_sha256"):
        raise ValueError("Corrupt frozen reference record")
    if record["spec_sha256"] != fingerprint(spec) or record["metric_definition"] != definition_identity() or record["versions"] != versions():
        raise ValueError("Frozen metric definition, instance or dependencies differ")
    for field in ("ideal", "nadir", "FU", "FN", "hv_reference_normalized", "hv_reference_raw"):
        a = np.asarray(record[field], dtype=float)
        if a.shape != (8,) or not np.isfinite(a).all():
            raise ValueError("Malformed frozen eight-objective metric parameters")
    normalize(np.empty((0, 8)), record["ideal"], record["nadir"])
    if not np.array_equal(record["FU"], record["ideal"]) or not np.array_equal(record["FN"], record["nadir"]):
        raise ValueError("Minimization gain extremes must match the frozen ideal/nadir")
    if record["data_file"] != f"reference-{record['data_sha256']}.npz":
        raise ValueError("Invalid content-addressed dataset filename")
    return record


def check_data(record, path):
    if sha256(path) != record["data_sha256"]:
        raise ValueError("Corrupt frozen reference dataset")
    with np.load(path, allow_pickle=False) as data:
        f = data["F"]
        if f.shape != (record["points"], 8) or not len(f) or not np.isfinite(f).all():
            raise ValueError("Malformed frozen reference objective matrix")
    return path


def activate(store, name, spec, record, source):
    check_record(record, name, spec)
    check_data(record, source)
    store = Path(store)
    directory = store / name
    directory.mkdir(parents=True, exist_ok=True)
    pointer = directory / "active.json"
    lock = directory / "FREEZE.lock"
    descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    os.close(descriptor)
    try:
        if pointer.exists():
            existing, _ = load_reference(name, spec, store)
            if existing["record_sha256"] != record["record_sha256"]:
                raise FileExistsError("An immutable reference is already active; use a new study registry")
            return existing
        dataset = directory / record["data_file"]
        if not dataset.exists():
            shutil.copyfile(source, dataset)
        check_data(record, dataset)
        filename = f"record-{record['record_sha256']}.json"
        atomic_json(directory / filename, record)
        atomic_json(pointer, {"record": filename, "record_sha256": record["record_sha256"], "reference_id": record["reference_id"]})
        return record
    finally:
        lock.unlink(missing_ok=True)


def freeze(store, name, spec, dataset, parameters, evidence, costs):
    data_hash = sha256(dataset)
    with np.load(dataset, allow_pickle=False) as arrays:
        f = arrays["F"]
        if f.ndim != 2 or f.shape[1] != 8 or not len(f) or not np.isfinite(f).all():
            raise ValueError("A finite nonempty eight-objective reference is required")
        if len(np.unique(f, axis=0)) != len(f) or not is_nondominated(f, keep_weakly=False).all():
            raise ValueError("Reference must be unique and internally nondominated")
        count = len(f)
    stable = {"schema": 1, "policy": POLICY, "problem": name, "points": count,
              "spec_sha256": fingerprint(spec), "metric_definition": definition_identity(),
              "versions": versions(), "data_sha256": data_hash, "data_file": f"reference-{data_hash}.npz",
              **parameters, "evidence": evidence}
    record = {**stable, "reference_id": fingerprint(stable), "preparation_costs": costs}
    record["record_sha256"] = fingerprint(record)
    return activate(store, name, spec, record, dataset)


def load_reference(name, spec, store=DEFAULT_REFERENCE_STORE):
    store = Path(store)
    if not store.is_absolute():
        store = ROOT / store
    directory = store / name
    pointer = directory / "active.json"
    if pointer.exists():
        active = json.loads(pointer.read_text())
        if active["record"] != f"record-{active['record_sha256']}.json":
            raise ValueError("Invalid frozen metric pointer")
        record = check_record(json.loads((directory / active["record"]).read_text()), name, spec)
        if record["record_sha256"] != active["record_sha256"] or record["reference_id"] != active["reference_id"]:
            raise ValueError("Frozen metric pointer identity differs")
    else:
        # Read-only public copies are the exact same artifacts, never regenerated.
        directory = (ROOT / "reports/validation/adaptive_dsc/frozen_references" if name == "dtlz1" else PUBLIC) / name
        record = check_record(json.loads((directory / "record.json").read_text()), name, spec)
    return record, check_data(record, directory / record["data_file"])
