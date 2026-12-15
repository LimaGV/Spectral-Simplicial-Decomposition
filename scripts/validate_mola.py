"""Run the conditional MOLA validation, never the disabled final campaign."""

import argparse
import csv
import importlib.util
import json
import multiprocessing
import os
import sys
import warnings
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from unittest.mock import patch

import numpy as np
import yaml
from moocore import is_nondominated

from dse.budget import Ledger
from dse.checkpoint import atomic_json
from dse.environment import ROOT, code_hash
from dse.mola import PATCH_POLICY
from dse.payoff_candidates import POLICY
from dse.problems import make_problem
from dse.runner import run

REPORT = ROOT / "reports/validation/mola"
FIELDS = ("problem", "condition", "seed", "budget", "optimization_evaluations", "physical_evaluations_this_run",
          "individual_functions_this_run", "verification_queries", "output_reevaluations", "validation_queries",
          "archive_decisions", "feasible_decisions", "nondominated_count", "igd_plus", "hypervolume", "spacing",
          "gain_entropy", "cpu_time", "wall_time", "memory_peak_rss_bytes", "warnings", "failure",
          "selected_payoff_id", "metric_reference_record", "reference_limitation", "allocations")


def execute_case(job):
    # Fresh OS process per case: RNG and OS peak memory cannot leak across runs.
    for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[name] = "1"
    config_path, output, evidence_path = map(Path, job)
    cfg = yaml.safe_load(config_path.read_text())
    evidence = dict(problem=cfg["problem"], condition=cfg["condition"], seed=cfg["seed"],
                    budget=cfg["budget"], failure=None, warnings=[])
    try:
        spec = yaml.safe_load((ROOT / f"configs/problems/{cfg['problem']}.yaml").read_text())
        model = make_problem(spec)
        original, calls = model._evaluate, [0]

        def counted(x, out, *args, **kwargs):
            calls[0] += len(x)
            return original(x, out, *args, **kwargs)

        model._evaluate = counted
        if (output / "result.json").exists():
            result = json.loads((output / "result.json").read_text())
            prior = json.loads(evidence_path.read_text())
            assert prior["physical_counter_matched"]
            evidence["physical_counter_matched"] = True
        else:
            with warnings.catch_warnings(record=True) as captured, patch("dse.runner.make_problem", return_value=model):
                warnings.simplefilter("always")
                result = run(config_path, output)
            evidence["warnings"] = sorted(set(f"{w.category.__name__}: {w.message}" for w in captured))
            evidence["physical_counter_matched"] = calls[0] == result["physical_evaluations_this_run"]
            assert evidence["physical_counter_matched"]
        assert result["optimization_evaluations"] == cfg["budget"]
        assert result["physical_evaluations_this_run"] == cfg["budget"] + 8
        assert all(g["consumed"] == g["allocated"] for g in result["optimization_by_group"])
        assert all(g["archive_count"] <= g["archive_limit"] == 100 for g in result["mola"])
        audit = Ledger(sys.maxsize)
        with np.load(output / "solutions.npz", allow_pickle=False) as arrays:
            x, f, nd_f = arrays["X"], arrays["F"], arrays["nd_F"]
            actual_f, g, h = audit.evaluate(model, x, "independent_validation_output_audit")
            np.testing.assert_array_equal(actual_f, f)
            feasible = ((g <= 1e-8).all(axis=1) & (np.abs(h) <= 1e-8).all(axis=1) &
                        (x >= model.xl).all(axis=1) & (x <= model.xu).all(axis=1))
            assert feasible.all() and len(nd_f) > 0 and is_nondominated(nd_f).all()
            if cfg["problem"] == "maf9":
                assert not model.invalid_mask(x).any()
            evidence.update(archive_decisions=len(x), feasible_decisions=int(feasible.sum()))
        for key in ("optimization_evaluations", "physical_evaluations_this_run", "individual_functions_this_run",
                    "nondominated_count", "igd_plus", "hypervolume", "spacing", "gain_entropy", "cpu_time", "wall_time",
                    "memory_peak_rss_bytes", "selected_payoff_id", "metric_reference_record"):
            evidence[key] = result[key]
        assert all(np.isfinite(evidence[k]) for k in ("igd_plus", "hypervolume", "gain_entropy"))
        evidence.update(verification_queries=result["frozen_verification_queries"],
                        run_identity=result["identity"], runtime_code_sha256=code_hash(),
                        output_reevaluations=result["additional_output_reevaluations"], validation_queries=audit.evaluations,
                        validation_individual_functions=audit.individual_functions, validation_cpu_seconds=audit.cpu_seconds,
                        allocations=result["optimization_allocations"], optimization_by_group=result["optimization_by_group"],
                        physical_accounting=result["physical_accounting"], phase_times=result["phase_times"],
                        mola=result["mola"], shared_preparation=result["shared_preparation"],
                        shared_preparation_reference=result["shared_preparation_reference"],
                        standalone_application_evaluations_estimate=result["standalone_application_evaluations_estimate"],
                        reference_limitation="independent empirical approximation; completeness not approved" if cfg["problem"] in {"dtlz5", "dtlz6", "wfg3", "maf6"} else "finite sample of known analytic reference",
                        memory_convention="OS process peak RSS, including interpreter/libraries; one fresh process per case")
    except Exception as exc:
        evidence["failure"] = f"{type(exc).__name__}: {exc}"
    atomic_json(evidence_path, evidence)
    return evidence


def run_phase(phase, report, workers):
    settings = yaml.safe_load((ROOT / "configs/mola_validation.yaml").read_text())
    protocol = yaml.safe_load((ROOT / "configs/experiment.yaml").read_text())
    assert protocol["campaign_enabled"] is False
    assert len(settings["validation_seeds"]) == len(set(settings["validation_seeds"])) == 3
    assert not set(settings["validation_seeds"]) & set(protocol["new_seeds"])
    if phase in {"pilot", "remaining"}:
        required = "reduced" if phase == "pilot" else "pilot"
        previous = json.loads((report / f"{required}.json").read_text())
        assert len(previous) == 36 and all(not r["failure"] for r in previous), "Earlier validation phase must pass"
        assert all(r["mola"][0]["provenance"]["patch_policy"] == PATCH_POLICY for r in previous)
    source = importlib.util.spec_from_file_location("mola_payoff_import", ROOT / "scripts/prepare_geometric_payoffs.py")
    driver = importlib.util.module_from_spec(source)
    source.loader.exec_module(driver)
    names = settings["remaining_instances"] if phase == "remaining" else settings["pilot_instances"]
    budget = settings["pilot_budget"] if phase == "pilot" else settings["reduced_budget"]
    label = f"{phase}-{budget}-{PATCH_POLICY}"
    raw, cases = report / "raw" / label, report / "cases" / label
    cases.mkdir(parents=True, exist_ok=True)
    jobs = []
    for name in names:
        record = json.loads((ROOT / f"reports/validation/benchmark_extension/frozen_benchmarks/{name}.json").read_text())
        spec = yaml.safe_load((ROOT / f"configs/problems/{name}.yaml").read_text())
        store = raw / "payoffs"
        driver.import_snapshot(store, name, spec, record)
        for condition in settings["conditions"]:
            for seed in settings["validation_seeds"]:
                label = f"{name}-{condition}-{seed}"
                config = dict(schema=1, mode="pilot" if phase == "pilot" else "smoke", problem=name,
                              algorithm="MOLA", condition=condition, seed=seed, budget=budget,
                              population=settings["population"], payoff_policy=POLICY, payoff_store=str(store.resolve()),
                              compute_metrics=True, budget_policy=settings["budget_policy"],
                              mola_parameters=settings["mola_parameters"])
                config_path = raw / f"{label}.yaml"
                config_path.write_text(yaml.safe_dump(config), encoding="utf-8", newline="\n")
                jobs.append((str(config_path), str(raw / label), str(cases / f"{label}.json")))
    rows = []
    with ProcessPoolExecutor(max_workers=workers, mp_context=multiprocessing.get_context("spawn"),
                             max_tasks_per_child=1) as pool:
        futures = [pool.submit(execute_case, job) for job in jobs]
        for future in as_completed(futures):
            row = future.result()
            rows.append(row)
            print(f"{phase}: {len(rows)}/{len(jobs)} {row['problem']} {row['condition']} seed={row['seed']} "
                  f"queries={row.get('optimization_evaluations')} wall={row.get('wall_time')} failure={row['failure']}", flush=True)
    rows.sort(key=lambda r: (r["problem"], r["condition"], r["seed"]))
    atomic_json(report / f"{phase}.json", rows)
    with (report / f"{phase}.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    if any(row["failure"] for row in rows):
        raise RuntimeError("MOLA phase failed; no subsequent larger phase is authorized by the validation gate")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=["reduced", "pilot", "remaining"], required=True)
    parser.add_argument("--report", type=Path, default=REPORT)
    parser.add_argument("--workers", type=int, choices=[1, 2], default=2)
    arguments = parser.parse_args()
    run_phase(arguments.phase, arguments.report.resolve(), arguments.workers)
