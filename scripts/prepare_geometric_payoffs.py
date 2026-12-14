"""Prepare and freeze exactly one payoff per configured instance, before any run."""

import argparse
import csv
import hashlib
import json
import os
import subprocess
from datetime import datetime, timezone
from time import perf_counter, process_time

for _variable in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[_variable] = "1"

import yaml  # noqa: E402

from dse.checkpoint import atomic_json  # noqa: E402
from dse.environment import ROOT, capture  # noqa: E402
from dse.payoff_candidates import POLICY, Settings  # noqa: E402
from dse.payoff_selection import prepare_selection  # noqa: E402
from dse.payoff_store import DEFAULT_STORE, _check_record, freeze_selection  # noqa: E402
from dse.problems import NAMES, make_problem  # noqa: E402

BASE = "a9c1ccbecda1f480ac2d896ee2162bc8e2689ba3"


def csv_write(path, rows):
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows({k: json.dumps(v) if isinstance(v, (list, dict, tuple)) else v
                          for k, v in row.items()} for row in rows)


def import_snapshot(store, name, spec, record):
    """Activate an existing trusted artifact using the same immutable store API.

    No model is instantiated or evaluated. The original preparation cost and
    exact artifact hashes are retained; runtime still charges its eight checks.
    """
    _check_record(record, name, spec)
    result = {"status": "SELECTED", "problem": name, "winner": record["selected"],
              "settings": record["settings"], "costs": record["costs"],
              "candidate_bundle": {"canonical_x": record["canonical_x"],
                                   "canonical_payoff": record["canonical_payoff"]}, **record["exploration"]}
    for key in ("migration_source", "migration_verification"):
        if key in record:
            result[key] = record[key]
    restored = freeze_selection(store, name, spec, result)
    if restored["selection_id"] != record["selection_id"] or restored["record_sha256"] != record["record_sha256"]:
        raise ValueError("Imported snapshot identity differs")
    return restored


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="configs/payoff_selection.yaml")
    parser.add_argument("--store", default=DEFAULT_STORE)
    parser.add_argument("--reports", default="reports/validation/benchmark_extension")
    parser.add_argument("--only", nargs="+", choices=NAMES)
    parser.add_argument("--import-snapshots", action="store_true")
    parser.add_argument("--snapshots", default="reports/validation/benchmark_extension/frozen_benchmarks")
    args = parser.parse_args()
    if args.import_snapshots:
        started, cpu = perf_counter(), process_time()
        snapshots = ROOT / args.snapshots
        names = args.only or [n for n in NAMES if (snapshots / f"{n}.json").exists()]
        if not names:
            raise FileNotFoundError("No frozen snapshots available")
        imported = []
        for name in names:
            spec = yaml.safe_load((ROOT / f"configs/problems/{name}.yaml").read_text())
            record = import_snapshot(ROOT / args.store, name, spec,
                                     json.loads((snapshots / f"{name}.json").read_text()))
            imported.append({"instance": name, "selection_id": record["selection_id"],
                             "shared_preparation_queries_retained": record["costs"]["ledger"]["evaluations"]})
        print(json.dumps({"imported": imported, "actual_model_queries_this_import": 0,
                          "cpu_seconds": process_time() - cpu, "wall_seconds": perf_counter() - started}, indent=2))
        return
    config = yaml.safe_load((ROOT / args.config).read_text())
    if config.pop("policy") != POLICY:
        raise ValueError("Unknown preparation policy")
    settings = Settings(**config)
    store, out = ROOT / args.store, ROOT / args.reports
    out.mkdir(parents=True, exist_ok=True)
    raw = out / "raw" / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    raw.mkdir(parents=True)
    baseline = out / "baseline_manifest.json"
    if not baseline.exists():
        files = subprocess.check_output(["git", "ls-tree", "-r", "--name-only", BASE], cwd=ROOT, text=True).splitlines()
        atomic_json(baseline, {"commit": BASE, "files": {p: hashlib.sha256(subprocess.check_output(
            ["git", "show", f"{BASE}:{p}"], cwd=ROOT)).hexdigest() for p in files}})
    selected, candidates, failures = [], [], []
    started, cpu = perf_counter(), process_time()
    for name in args.only or NAMES:
        if (store / name / "active.json").exists():
            raise FileExistsError(f"{name} is already frozen; use the stored payoff or an explicitly new study registry")
        spec = yaml.safe_load((ROOT / f"configs/problems/{name}.yaml").read_text())
        wall_start, cpu_start = perf_counter(), process_time()
        try:
            problem = make_problem(spec)
        except FileNotFoundError:
            failures.append({"instance": name, "status": "BLOCKED", "reason": "private local input unavailable"})
            continue
        setup_cpu, setup_wall = process_time() - cpu_start, perf_counter() - wall_start
        result = prepare_selection(name, problem, settings)
        result["costs"]["other_preparation_cpu_seconds"] = setup_cpu
        result["costs"]["other_preparation_wall_seconds"] = setup_wall
        result["costs"]["cpu_seconds"] += setup_cpu
        result["costs"]["wall_seconds"] += setup_wall
        atomic_json(raw / f"{name}_preparation.json", result)
        if result["status"] != "SELECTED":
            failures.append({"instance": name, "status": "BLOCKED", "reason": result.get("reason"),
                             "model_queries": result["costs"]["ledger"]["evaluations"], "costs": result["costs"]})
            continue
        record = freeze_selection(store, name, spec, result)
        if name != "turning":
            # Public mathematical audit snapshots; industrial responses stay local.
            atomic_json(out / "frozen_benchmarks" / f"{name}.json", record)
        elapsed_cpu, elapsed_wall = process_time() - cpu_start, perf_counter() - wall_start
        geometry = record["selected"]["geometry"]
        old = result["historical_geometry"]
        ledger = result["costs"]["ledger"]
        old_cpu = setup_cpu + result["candidate_bundle"]["canonical_times"]["cpu_seconds"] + old["cpu_seconds"]
        selected.append({"instance": name, "status": "SELECTED", "selection_id": record["selection_id"],
                         "record_sha256": record["record_sha256"], "matrix_id": record["selected"]["id"],
                         "candidate_origin": record["selected"]["origin"],
                         "valid_unique_payoffs": result["valid_unique_payoffs"],
                         "unique_payoffs_evaluated": result["unique_payoffs_evaluated"],
                         "combinations_evaluated": result["combinations_evaluated"],
                         "dimension": geometry["dimension"], "n_groups": geometry["n_groups"],
                         "maximum_overlap": geometry["maximum_overlap"], "minimum_edge": geometry["minimum_edge"],
                         "groups": geometry["groups"], "model_queries": ledger["evaluations"],
                         "individual_functions": ledger["individual_functions"],
                         "anchor_search_queries": ledger["phases"].get("anchor_search", 0),
                         "verification_queries": ledger["phases"].get("candidate_verification", 0),
                         "cpu_seconds": elapsed_cpu, "wall_seconds": elapsed_wall,
                         "canonical_dimension": old["dimension"], "canonical_groups": old["n_groups"],
                         "canonical_overlap": old["maximum_overlap"], "canonical_minimum_edge": old["minimum_edge"],
                         "canonical_queries_included_in_new_cost": 8, "canonical_component_cpu": old_cpu,
                         "certification": "NUMERICAL_GLOBAL_CERTIFICATE" if name == "turning" else "ANALYTICAL_MINIMA_VALIDATED_GEOMETRY",
                         "private_selected_record": name == "turning", "store": args.store + "/" + name})
        for matrix in result["matrices"]:
            g = matrix["geometry"]
            candidates.append({"instance": name, "matrix_id": matrix["id"], "ordinal": matrix["ordinal"],
                               "origin": matrix["origin"], "choices": matrix["choices"],
                               "duplicate_of": matrix["duplicate_of"], "status": g["status"],
                               "dimension": g.get("dimension"), "n_groups": g.get("n_groups"),
                               "maximum_overlap": g.get("maximum_overlap"), "minimum_edge": g.get("minimum_edge"),
                               "geometry_cpu_increment": matrix.get("geometry_cpu_increment", 0.),
                               "reason": g.get("reason"), "selected": matrix["id"] == record["selected"]["id"]})
        csv_write(out / "selected_payoffs.csv", selected)
        csv_write(out / "candidate_results.csv", candidates)
        print(f"{name}: {result['valid_unique_payoffs']} valid payoffs, d={geometry['dimension']}, K={geometry['n_groups']}, overlap={geometry['maximum_overlap']:.12g}, Lmin={geometry['minimum_edge']:.12g}, queries={ledger['evaluations']}", flush=True)
    env = capture()
    env.pop("interpreter", None)
    preflight = ROOT / "reports/local/benchmark_extension_preflight.json"
    atomic_json(out / "validation_manifest.json", {"date": "2026-12-14", "base_commit": BASE,
                "policy": POLICY, "settings": config, "environment": env,
                "selected_instances": len(selected), "blocked_instances": failures,
                "raw_directory": raw.relative_to(ROOT).as_posix(), "store": args.store,
                "total_model_queries": sum(r["model_queries"] for r in selected) + sum(r.get("model_queries", 0) for r in failures),
                "total_individual_functions": sum(r["individual_functions"] for r in selected) + 8 * sum(r.get("model_queries", 0) for r in failures),
                "cpu_seconds_including_reporting": process_time() - cpu,
                "wall_seconds_including_reporting": perf_counter() - started,
                "campaign_executed": False, "results_final_empty": not any((ROOT / "results/final").iterdir()),
                "shared_preparation_allocation": "unresolved; all costs retained, campaign remains blocked",
                "preflight_overhead": json.loads(preflight.read_text()) if preflight.exists() else None})
    if failures:
        print("Blocked:", failures, flush=True)


if __name__ == "__main__":
    main()
