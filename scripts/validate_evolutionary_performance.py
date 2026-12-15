"""180 authorized pilots and read-only history diagnostics; no final campaign."""

# ruff: noqa: E402
import os
for variable in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[variable] = "1"

import argparse
import hashlib
import importlib.util
import json
import multiprocessing
import traceback
import warnings
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from unittest.mock import patch

import numpy as np
import yaml
from pymoo.decomposition.tchebicheff import Tchebicheff

from dse.checkpoint import atomic_json
from dse.environment import ROOT, code_hash
from dse.evolutionary_analysis import ALGORITHMS, MILESTONES, analyze_run
from dse.payoff_candidates import POLICY
from dse.problems import make_problem
from dse.reference_store import load_reference
from dse.runner import make_optimizer, run

REPORT = ROOT / "reports/validation/evolutionary_performance"


def key(config):
    return f"{config['problem']}-{config['algorithm'].replace('/', '')}-{config['condition']}-{config['seed']}"


def execute_case(job):
    config_path, output, evidence_path, milestones, *options = job
    search_only = bool(options and options[0])
    config_path, output, evidence_path = map(Path, (config_path, output, evidence_path))
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    if config["algorithm"] not in ALGORITHMS:
        raise ValueError("MOLA/NBI/other algorithms must not execute")
    evidence = {k: config[k] for k in ("problem", "algorithm", "condition", "seed", "budget", "population")}
    evidence.update(failure=None, warnings=[], phase="setup")
    if evidence_path.is_file():
        previous = json.loads(evidence_path.read_text(encoding="utf-8"))
        if ((search_only and previous.get("phase") == "search_completed") or
                (previous.get("phase") == "completed" and previous.get("analysis_source_code_sha256") == code_hash())):
            return {k: previous[k] for k in ("problem", "algorithm", "condition", "seed", "failure", "phase")}
    try:
        spec = yaml.safe_load((ROOT / f"configs/problems/{config['problem']}.yaml").read_text())
        payoff = json.loads((ROOT / f"reports/validation/benchmark_extension/frozen_benchmarks/{config['problem']}.json").read_text())
        receipt = output / "search_receipt.json"
        if (output / "result.json").is_file():
            result = json.loads((output / "result.json").read_text())
            search = json.loads(receipt.read_text())
            evidence["new_model_queries_this_invocation"] = 0
        else:
            calls, audit = [0], []
            model = make_problem(spec)
            original = model._evaluate

            def counted(x, out, *args, **kwargs):
                calls[0] += len(x)
                return original(x, out, *args, **kwargs)

            model._evaluate = counted

            def optimizer(name, problem, subset, ledger, population, seed):
                algorithm = make_optimizer(name, problem, subset, ledger, population, seed)
                assert problem.n_obj == 8 and algorithm.problem.n_var == spec["n_variables"]
                assert algorithm.problem.original is problem and algorithm.problem.subset == tuple(subset)
                record = dict(group=len(audit), selected_objectives=list(subset), n_variables=problem.n_var,
                              n_original_objectives=8, original_inequalities=problem.n_ieq_constr,
                              original_equalities=problem.n_eq_constr, seed=seed)
                if name in {"NSGA-III", "MOEA/D"}:
                    directions = algorithm.ref_dirs
                    assert directions.shape == (population, len(subset))
                    assert np.isfinite(directions).all() and np.all(directions >= -1e-12)
                    assert np.allclose(directions.sum(axis=1), 1., atol=1e-12)
                    assert len(np.unique(directions, axis=0)) == population
                    record.update(reference_directions_shape=list(directions.shape),
                                  reference_directions_sha256=hashlib.sha256(directions.tobytes()).hexdigest(),
                                  reference_direction_sum_max_residual=float(np.max(abs(directions.sum(axis=1) - 1))))
                if name == "MOEA/D":
                    assert isinstance(algorithm.decomposition, Tchebicheff)
                    record.update(decomposition="Tchebicheff", decomposition_eps=algorithm.decomposition.eps,
                                  n_neighbors=algorithm.n_neighbors, constraints="existing original-domain repair and full-vector feasibility guard")
                audit.append(record)
                return algorithm

            evidence["phase"] = "optimization"
            search_hash = code_hash()
            with warnings.catch_warnings(record=True) as captured, \
                    patch("dse.runner.make_problem", return_value=model), \
                    patch("dse.runner.make_optimizer", side_effect=optimizer):
                warnings.simplefilter("always")
                result = run(config_path, output)
            assert calls[0] == result["physical_evaluations_this_run"]
            assert result["optimization_evaluations"] <= config["budget"]
            assert result["individual_functions_this_run"] == 8 * calls[0]
            assert result["frozen_verification_queries"] == 8
            assert result["shared_preparation"] == payoff["costs"]
            search = dict(model_counter_verified=True, observed_physical_model_queries=calls[0],
                          optimizer_audit=audit, search_source_code_sha256=search_hash,
                          warnings=sorted(set(f"{w.category.__name__}: {w.message}" for w in captured)))
            atomic_json(receipt, search)
            evidence["new_model_queries_this_invocation"] = calls[0]
            print(f"SEARCH {key(config)} optimization={result['optimization_evaluations']} physical={calls[0]} "
                  f"cpu={result['cpu_time']:.3f} wall={result['wall_time']:.3f}", flush=True)
        with np.load(output / "history.npz", allow_pickle=False) as data:
            assert np.all(data["X"] >= np.asarray(spec["lower_bounds"]) - 1e-10)
            assert np.all(data["X"] <= np.asarray(spec["upper_bounds"]) + 1e-10)
            assert (data["G"] <= 1e-8).all() and (np.abs(data["H"]) <= 1e-8).all()
            assert len(data["F"]) == result["optimization_evaluations"]
        if search_only:
            evidence.update(result=result, search=search, warnings=search["warnings"], phase="search_completed")
            atomic_json(evidence_path, evidence)
            return {k: evidence[k] for k in ("problem", "algorithm", "condition", "seed", "failure", "phase")}
        evidence["phase"] = "history_analysis"
        record, reference = load_reference(config["problem"], spec)
        analysis = analyze_run(output, record, reference, payoff, milestones=milestones,
                               progress=lambda value: atomic_json(output / "analysis_progress.json", value))
        assert not analysis["violations"], analysis["violations"]
        assert analysis["archive_comparison"]["a_decision_fitness_associations_correct"]
        evidence.update(result=result, analysis=analysis, search=search, warnings=search["warnings"], phase="completed",
                        analysis_source_code_sha256=code_hash())
        print(f"ANALYSIS {key(config)} A={analysis['archive_comparison']['a_count']} "
              f"B={analysis['archive_comparison']['b_count']} wall={analysis['analysis_wall_seconds']:.3f}", flush=True)
    except Exception as exc:
        evidence.update(failure=f"{type(exc).__name__}: {exc}", traceback=traceback.format_exc())
    atomic_json(evidence_path, evidence)
    return {k: evidence.get(k) for k in ("problem", "algorithm", "condition", "seed", "failure", "phase")}


def run_phase(phase, report, workers, *, limit=None):
    settings = yaml.safe_load((ROOT / "configs/evolutionary_performance.yaml").read_text())
    protocol = yaml.safe_load((ROOT / "configs/experiment.yaml").read_text())
    assert not protocol["campaign_enabled"]
    assert not set(settings["validation_seeds"]) & set(protocol["new_seeds"])
    if phase in {"pilots", "search"}:
        preflight = json.loads((report / "preflight_status.json").read_text())
        assert preflight["completed"] == 60 and preflight["failed"] == 0
    source = importlib.util.spec_from_file_location("evolutionary_payoff_import", ROOT / "scripts/prepare_geometric_payoffs.py")
    driver = importlib.util.module_from_spec(source)
    source.loader.exec_module(driver)
    budget = settings["preflight_budget"] if phase == "preflight" else settings["optimization_budget"]
    seeds = settings["validation_seeds"][:1] if phase == "preflight" else settings["validation_seeds"]
    raw, cases = report / "raw" / ("pilots" if phase == "search" else phase), report / "cases" / phase
    cases.mkdir(parents=True, exist_ok=True)
    jobs = []
    for name in settings["instances"]:
        record = json.loads((ROOT / f"reports/validation/benchmark_extension/frozen_benchmarks/{name}.json").read_text())
        spec = yaml.safe_load((ROOT / f"configs/problems/{name}.yaml").read_text())
        store = raw / "payoffs"
        driver.import_snapshot(store, name, spec, record)
        for algorithm in settings["algorithms"]:
            assert algorithm in ALGORITHMS
            for condition in settings["conditions"]:
                for seed in seeds:
                    config = dict(schema=1, mode="smoke" if phase == "preflight" else "pilot", problem=name,
                        algorithm=algorithm, condition=condition, seed=seed, population=settings["population"],
                        budget=budget, payoff_policy=POLICY, payoff_store=str(store.resolve()), compute_metrics=True,
                        checkpoint_interval_evaluations=settings["checkpoint_interval_evaluations"])
                    path = raw / f"{key(config)}.yaml"
                    path.write_text(yaml.safe_dump(config), encoding="utf-8", newline="\n")
                    milestones = (100, 500, budget) if phase == "preflight" else MILESTONES
                    jobs.append((str(path), str(raw / key(config)), str(cases / f"{key(config)}.json"), milestones, phase == "search"))
    jobs = jobs[:limit] if limit else jobs
    rows = []
    with ProcessPoolExecutor(max_workers=workers, mp_context=multiprocessing.get_context("spawn"),
                             max_tasks_per_child=1) as pool:
        futures = [pool.submit(execute_case, job) for job in jobs]
        for future in as_completed(futures):
            value = future.result()
            rows.append(value)
            atomic_json(report / f"{phase}_status.json", dict(completed=len(rows), total=len(jobs),
                failed=sum(bool(row["failure"]) for row in rows), cases=rows))
            print(f"{phase}: {len(rows)}/{len(jobs)} {value}", flush=True)
    if any(row["failure"] for row in rows):
        raise RuntimeError("Pilot/preflight failures require investigation; original results retained")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=["preflight", "search", "pilots"], required=True)
    parser.add_argument("--report", type=Path, default=REPORT)
    parser.add_argument("--workers", type=int, choices=[1, 2], default=2)
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    run_phase(args.phase, args.report.resolve(), args.workers, limit=args.limit)
