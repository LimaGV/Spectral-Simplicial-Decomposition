"""Prepare only DTLZ7/WFG4 and explicitly migrate pinned prior payoff artifacts."""

import argparse
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path
from time import perf_counter, process_time

for _variable in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[_variable] = "1"

import numpy as np  # noqa: E402
import yaml  # noqa: E402
from moocore import is_nondominated  # noqa: E402

from dse.anchors import analytic_anchors, dtlz7_certificate  # noqa: E402
from dse.budget import Ledger  # noqa: E402
from dse.checkpoint import atomic_json  # noqa: E402
from dse.environment import ROOT, capture  # noqa: E402
from dse.payoff_migration import SOURCE_STORE, migrate_record, validate_source_record  # noqa: E402
from dse.payoff_store import DEFAULT_STORE, load_selected  # noqa: E402
from dse.problems import BASE_NAMES, make_problem  # noqa: E402
from dse.reference_candidates import dtlz7_front_mask, dtlz7_reference, wfg4_reference  # noqa: E402

OUT = ROOT / "reports/validation/benchmark_extension"
CACHE = ROOT / ".cache/maf-validation"
NEW_NAMES = ("dtlz7", "wfg4")
MOEA_COMMIT = "59158b88e774dc854937db4360959fb14a6b85b6"
ATOL, RTOL = 2e-10, 2e-11


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def spec(name):
    return yaml.safe_load((ROOT / f"configs/problems/{name}.yaml").read_text())


def snapshot(name, record):
    if name != "turning":
        atomic_json(OUT / "frozen_benchmarks" / f"{name}.json", record)


def migrate():
    wall, cpu = perf_counter(), process_time()
    destination = ROOT / DEFAULT_STORE
    rows = []
    for name in BASE_NAMES:
        config = spec(name)
        directory = ROOT / SOURCE_STORE / name
        pointer = json.loads((directory / "active.json").read_text())
        original = json.loads((directory / pointer["record"]).read_text())
        validate_source_record(original, name, config)
        if (destination / name / "active.json").exists():
            record = load_selected(destination, name, config)
            if record.get("migration_source", {}).get("record_sha256") != original["record_sha256"]:
                raise FileExistsError("Different migration already active")
        else:
            record = migrate_record(original, name, config, make_problem(config), destination)
        snapshot(name, record)
        rows.append({"instance": name, "source_record_sha256": original["record_sha256"],
                     "source_selection_id": original["selection_id"], "record_sha256": record["record_sha256"],
                     "selection_id": record["selection_id"], "scientific_payload_unchanged": True,
                     "original_preparation_costs_unchanged": record["costs"] == original["costs"],
                     "migration_verification": record["migration_verification"]})
        print(f"Migrated {name}: exact payload retained, eight verification queries; no search", flush=True)
    atomic_json(OUT / "migration_audit.json", {"instances": rows,
        "total_verification_queries": sum(r["migration_verification"]["ledger"]["evaluations"] for r in rows),
        "new_registry": DEFAULT_STORE, "old_registry_preserved": SOURCE_STORE,
        "cpu_seconds_including_persistence": process_time() - cpu,
        "wall_seconds_including_persistence": perf_counter() - wall})


def prepare():
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    subprocess.run([sys.executable, str(ROOT / "scripts/prepare_geometric_payoffs.py"),
                    "--only", *NEW_NAMES, "--reports", "reports/validation/benchmark_extension"],
                   cwd=ROOT, check=True, **flags)


def load_oracle():
    module_spec = importlib.util.spec_from_file_location("extension_oracle", ROOT / "validation/reference/benchmark_oracles.py")
    module = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(module)
    return module


def validation_decisions(name, problem):
    rng = np.random.default_rng(20261214 if name == "dtlz7" else 20261215)
    width = problem.n_var
    parts = [rng.random((1024, width)), np.zeros((1, width)), np.ones((1, width))]
    for level in (0., .1, .25, .35, .5, .75, 1., .35 - 1e-12, .35 + 1e-12):
        parts.append(np.full((1, width), level))
    boundaries = np.full((2 * width, width), .5)
    boundaries[np.arange(2 * width), np.repeat(np.arange(width), 2)] = np.tile([0., 1.], width)
    parts.append(boundaries)
    anchors, _, _ = analytic_anchors(name, problem)
    if name == "dtlz7":
        front = dtlz7_reference(per_region=2)["X"]
        parts.append(front)
        dominated = np.zeros((1, width))
        dominated[0, :7] = .5
        parts.append(dominated)
    else:
        front = rng.random((256, width))
        front[:, problem.k:] = .35
        parts.append(front)
        # Dense line resolves the oscillatory transformation, not only endpoints.
        parts.append(np.tile(np.linspace(0., 1., 1025)[:, None], (1, width)))
    x = np.vstack([np.vstack(parts) * problem.xu, anchors])
    return np.unique(x, axis=0)


def java_tools():
    if os.name == "nt":
        java = next((CACHE / "jdk").rglob("java.exe"))
        javac = next((CACHE / "jdk").rglob("javac.exe"))
    else:
        java, javac = shutil.which("java"), shutil.which("javac")
        if not java or not javac:
            raise RuntimeError("Provide JDK 21+ or run the existing pinned reference preparation")
    return str(java), str(javac)


def prepare_java():
    pinned = json.loads((ROOT / "reports/validation/reference_sources.json").read_text())
    binary = next(r for r in pinned["downloads"] if r["file"] == "moea-binary.tar.gz")
    if digest(CACHE / binary["file"]) != binary["sha256"]:
        raise ArithmeticError("MOEA Framework 5.1 distribution hash differs")
    java, javac = java_tools()
    classes = ROOT / ".cache/benchmark_extension/classes"
    classes.mkdir(parents=True, exist_ok=True)
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    subprocess.run([javac, "-cp", str(CACHE / "MOEAFramework-5.1/lib/*"), "-d", str(classes),
                    str(ROOT / "validation/reference/BenchmarkOracle.java")], check=True, **flags)
    # Also pin the extracted external jar and the adapter, without bundling either.
    provenance = {"version": "5.1", "commit": MOEA_COMMIT, "distribution_sha256": binary["sha256"],
                  "jar_sha256": digest(CACHE / "MOEAFramework-5.1/lib/MOEAFramework-5.1.jar"),
                  "adapter_sha256": digest(ROOT / "validation/reference/BenchmarkOracle.java"),
                  "jdk_version": subprocess.check_output([java, "-version"], stderr=subprocess.STDOUT, text=True, **flags).strip()}
    return java, classes, provenance


def java_evaluate(java, classes, name, x, raw):
    input_path, output_path = raw / f"{name}_input.csv", raw / f"{name}_moea.csv"
    np.savetxt(input_path, x, delimiter=",", fmt="%.17g")
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    wall, cpu = perf_counter(), process_time()
    # Parent CPU and JVM wall are distinguished; no child CPU is invented.
    subprocess.run([java, "-cp", f"{classes}{os.pathsep}{CACHE / 'MOEAFramework-5.1/lib/*'}",
                    "dse.validation.BenchmarkOracle", name, str(input_path), str(output_path)],
                   check=True, **flags)
    return np.loadtxt(output_path, delimiter=","), {"vector_evaluations": len(x),
        "wall_seconds": perf_counter() - wall, "parent_cpu_seconds": process_time() - cpu,
        "child_cpu_seconds": None, "child_cpu_note": "not instrumented separately in this extension"}


def fetch_primary_sources():
    folder = ROOT / ".cache/benchmark_extension/sources"
    folder.mkdir(parents=True, exist_ok=True)
    sources = []
    for family, name in (("DTLZ", "DTLZ7"), ("WFG", "WFG4")):
        url = f"https://raw.githubusercontent.com/MOEAFramework/MOEAFramework/{MOEA_COMMIT}/src/org/moeaframework/problem/{family}/{name}.java"
        target = folder / f"{name}.java"
        if not target.exists():
            with urllib.request.urlopen(url, timeout=30) as response:
                target.write_bytes(response.read())
        sources.append({"url": url, "sha256": digest(target)})
    sources += [{"url": "https://pymoo.org/problems/many/dtlz.html"},
                {"url": "https://pymoo.org/problems/many/wfg.html"},
                {"url": "https://moeaframework.org/javadoc/org/moeaframework/problem/DTLZ/DTLZ7.html"},
                {"url": "https://moeaframework.org/javadoc/org/moeaframework/problem/WFG/WFG4.html"}]
    atomic_json(OUT / "reference_sources.json", sources)


def validate():
    total_wall, total_cpu = perf_counter(), process_time()
    raw = OUT / "raw/validation"
    raw.mkdir(parents=True, exist_ok=True)
    oracle = load_oracle()
    java, classes, provenance = prepare_java()
    fetch_primary_sources()
    rows, fixtures = [], {}
    for name in NEW_NAMES:
        problem = make_problem(spec(name))
        x = validation_decisions(name, problem)
        assert len(x) >= 1000 and len(np.unique(x, axis=0)) == len(x)
        ledger = Ledger(len(x))
        wall, cpu = perf_counter(), process_time()
        f = ledger.evaluate(problem, x, "independent_benchmark_validation")[0]
        math_f = np.array([getattr(oracle, name)(point.tolist()) for point in x])
        external_f, java_cost = java_evaluate(java, classes, name, x, raw)
        errors = {}
        for label, target in (("MOEAFramework-5.1", external_f), ("mathematical-scalar", math_f)):
            absolute = np.abs(f - target)
            errors[label] = {"maximum_absolute_error_per_objective": absolute.max(axis=0).tolist(),
                "maximum_relative_error_per_objective": (absolute / np.maximum(1., np.abs(target))).max(axis=0).tolist(),
                "outside_tolerance_entries": int(np.count_nonzero(absolute > ATOL + RTOL * np.abs(target)))}
            if not np.allclose(f, target, atol=ATOL, rtol=RTOL):
                atomic_json(OUT / f"{name}_divergences.json", errors)
                raise ArithmeticError(f"Independent numerical divergence for {name}/{label}")
        np.savez_compressed(raw / f"{name}_comparison.npz", X=x, F=f, F_moea=external_f, F_math=math_f)
        chosen = np.unique(np.r_[np.arange(min(8, len(x))), np.linspace(0, len(x) - 1, 64, dtype=int)])
        fixtures[name] = {"X": x[chosen].tolist(), "F_moea": external_f[chosen].tolist(),
                          "full_input_sha256": digest(raw / f"{name}_input.csv"), "full_distinct_decisions": len(x)}
        extra = {}
        if name == "wfg4":
            front = np.all(np.abs(x[:, 14:] / problem.xu[14:] - .35) < 1e-15, axis=1)
            sphere = np.sum((f[front] / (2 * np.arange(1, 9)))**2, axis=1)
            extra = {"feasible_front_decisions_checked": int(front.sum()),
                     "maximum_front_equation_residual": float(np.max(np.abs(sphere - 1.)))}
            if not np.allclose(sphere, 1., atol=1e-12, rtol=0.):
                raise ArithmeticError("WFG4 front equation failed")
        rows.append({"instance": name, "distinct_decisions": len(x), "atol": ATOL, "rtol": RTOL,
                     "errors": errors, "production_ledger": ledger.summary(), "java_cost": java_cost,
                     "cpu_seconds": process_time() - cpu, "wall_seconds": perf_counter() - wall, **extra})
        print(f"Validated {name}: {len(x)} distinct decisions, both independent comparisons passed", flush=True)
    fixture = {"MOEAFramework": provenance, "atol": ATOL, "rtol": RTOL, "instances": fixtures}
    atomic_json(ROOT / "tests/fixtures/benchmark_extension_moea_5_1.json", fixture)
    env = capture()
    env.pop("interpreter", None)
    atomic_json(OUT / "numerical_validation.json", {"instances": rows, "external_reference": provenance,
        "environment": env, "dtlz7_global_certificate": dtlz7_certificate(),
        "scalar_oracle_sha256": digest(ROOT / "validation/reference/benchmark_oracles.py"),
        "total_cpu_seconds_including_setup": process_time() - total_cpu,
        "total_wall_seconds_including_setup": perf_counter() - total_wall,
        "independence": "external Java implementation and a scalar equation oracle; neither production benchmark is reimplemented"})


def references():
    directory = ROOT / "data/references/candidates"
    directory.mkdir(parents=True, exist_ok=True)
    rows = []
    for name, factory in (("dtlz7", dtlz7_reference), ("wfg4", wfg4_reference)):
        wall, cpu = perf_counter(), process_time()
        data = factory()
        target = directory / f"{name}.npz"
        if target.exists():
            raise FileExistsError("Candidate reference already exists; preserve its provenance")
        f = data["F"]
        nd = is_nondominated(f)
        if not nd.all():
            raise ArithmeticError("Candidate reference contains dominated points")
        ledger = Ledger(len(f))
        info = {"instance": name, "points": len(f), "dominated_points": int((~nd).sum()),
                "sampling_seed": 20261214, "candidate_only": True, "global_normalization_changed": False,
                "ideal_analytical": data["ideal"].tolist(), "nadir_analytical": data["nadir"].tolist(),
                "hv_reference_candidate_raw": data["hv_reference_candidate_raw"].tolist()}
        if name == "dtlz7":
            counts = np.bincount(data["region"], minlength=128)
            actual = ledger.evaluate(make_problem(spec(name)), data["X"], "candidate_reference_verification")[0]
            assert dtlz7_front_mask(data["X"]).all() and np.allclose(f, actual, atol=2e-13, rtol=1e-13)
            info.update(regions_covered=int(np.count_nonzero(counts)), region_counts=counts.tolist(),
                        maximum_model_verification_residual=float(np.max(abs(f - actual))),
                        sampling="128 region-stratified independent uniform interior samples per region plus analytical extrema; not uniform surface measure",
                        certificate=dtlz7_certificate())
        else:
            residual = np.abs(np.sum((f / data["nadir"])**2, axis=1) - 1.)
            assert np.max(residual) < 1e-12
            info.update(maximum_sphere_residual=float(residual.max()),
                        sampling="absolute standard normals normalized to the sphere, plus all 8 axes; uniform sphere measure before scaled mapping",
                        feasibility_proof="s_multi is continuous onto [0,1]; equal position pairs realize each reduced angle; distance y=.35 realizes t_M=0")
        np.savez_compressed(target, **data)
        info.update(file=target.relative_to(ROOT).as_posix(), sha256=digest(target),
                    production_ledger=ledger.summary(), cpu_seconds=process_time() - cpu,
                    wall_seconds=perf_counter() - wall)
        rows.append(info)
        print(f"Prepared candidate reference {name}: {len(f)} nondominated points", flush=True)
    atomic_json(OUT / "reference_candidates.json", {"instances": rows,
        "existing_references_unchanged": True, "global_metric_policy_unchanged": True})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("migrate", "prepare", "validate", "references"))
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    {"migrate": migrate, "prepare": prepare, "validate": validate, "references": references}[args.phase]()


if __name__ == "__main__":
    main()
