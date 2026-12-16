"""Run only the authorized adaptive DSC integration checks and 120 pilots."""
# ruff: noqa: E402

import os

for variable in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[variable] = "1"

import argparse
import ast
import hashlib
import json
import multiprocessing
import traceback
import warnings
from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED
from pathlib import Path
from time import perf_counter, process_time
from unittest.mock import patch

import numpy as np
import yaml

from dse.adaptive_dsc import ACTIVE, DEFAULT_STORE, load as load_payoff
from dse.adaptive_performance import ALGORITHMS, audit_output
from dse.budget import Ledger
from dse.checkpoint import atomic_json
from dse.environment import ROOT, code_hash
from dse import optimizers
from dse.problems import make_problem
from dse.runner import run
from dse.resources import peak_rss_bytes

REPORT = ROOT / "reports/validation/adaptive_dsc_performance"
CONFIG = ROOT / "configs/adaptive_dsc_performance.yaml"


def key(config):
    return f"{config['problem']}-{config['algorithm'].replace('/', '')}-{config['condition']}-{config['seed']}"


def memory_status():
    import ctypes

    class Status(ctypes.Structure):
        _fields_ = [
            ("length", ctypes.c_ulong),
            ("load", ctypes.c_ulong),
            *[
                (n, ctypes.c_ulonglong)
                for n in (
                    "total",
                    "available",
                    "page",
                    "page_available",
                    "virtual",
                    "virtual_available",
                    "extended",
                )
            ],
        ]

    value = Status()
    value.length = ctypes.sizeof(value)
    if os.name == "nt" and ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(value)):
        return dict(total_bytes=int(value.total), available_bytes=int(value.available))
    return dict(total_bytes=None, available_bytes=None)


def configured_jobs(phase, report):
    settings = yaml.safe_load(CONFIG.read_text())
    problems = (
        settings["preflight_instances"] if phase == "preflight" else settings["pilot_instances"]
    )
    seeds = settings["seeds"][:1] if phase == "preflight" else settings["seeds"]
    jobs = []
    for seed in seeds:
        for name in problems:
            for algorithm in settings["algorithms"]:
                for condition in settings["conditions"]:
                    cfg = dict(
                        schema=1,
                        mode="pilot",
                        problem=name,
                        algorithm=algorithm,
                        condition=condition,
                        seed=seed,
                        budget=settings["reduced_budget"]
                        if phase == "preflight"
                        else settings["pilot_budget"],
                        population=48,
                        payoff_policy=settings["payoff_policy"],
                        payoff_store=settings["payoff_store"],
                        budget_policy="optimization-only-v1",
                        compute_metrics=True,
                        checkpoint_interval_evaluations=settings["checkpoint_interval_evaluations"],
                    )
                    if algorithm == "MOLA":
                        cfg["mola_parameters"] = dict(settings["mola_parameters"])
                    name_key = key(cfg)
                    config = report / f"raw/configs/{phase}/{name_key}.yaml"
                    config.parent.mkdir(parents=True, exist_ok=True)
                    text = yaml.safe_dump(cfg, sort_keys=False)
                    if config.exists() and config.read_text() != text:
                        raise ValueError(
                            "A case configuration is immutable; choose a new report directory"
                        )
                    if not config.exists():
                        config.write_text(text, encoding="utf-8", newline="\n")
                    jobs.append(
                        dict(
                            config=str(config),
                            output=str(report / f"raw/{phase}/{name_key}"),
                            evidence=str(report / f"cases/{phase}/{name_key}.json"),
                            preflight=phase == "preflight",
                        )
                    )
    return jobs


def execute_case(job):
    entered = perf_counter()
    cfg = yaml.safe_load(Path(job["config"]).read_text())
    if cfg["algorithm"] not in ALGORITHMS or cfg["mode"] != "pilot":
        raise ValueError("Only authorized pilot algorithms can execute")
    output, evidence_path = Path(job["output"]), Path(job["evidence"])
    evidence = {
        k: cfg[k] for k in ("problem", "algorithm", "condition", "seed", "budget", "population")
    }
    evidence.update(
        phase="setup",
        failure=None,
        output=output.relative_to(ROOT).as_posix() if output.is_relative_to(ROOT) else str(output),
    )
    if evidence_path.exists():
        old = json.loads(evidence_path.read_text())
        if old.get("phase") == "completed" and not old.get("failure"):
            return dict(case=key(cfg), phase="completed", failure=None, reused=True)
    try:
        spec = yaml.safe_load((ROOT / f"configs/problems/{cfg['problem']}.yaml").read_text())
        payoff = load_payoff(ROOT / DEFAULT_STORE, cfg["problem"], spec)
        receipt = output / "search_receipt.json"
        if (output / "result.json").exists():
            result = json.loads((output / "result.json").read_text())
            search = json.loads(receipt.read_text())
            new_queries = 0
        else:
            model = make_problem(spec)
            model_class = type(model)
            original = model_class._evaluate
            calls = [0]

            def counted(self, x, out, *args, **kwargs):
                calls[0] += len(x)
                return original(self, x, out, *args, **kwargs)

            prior = 0
            resume = (output / "checkpoint.json").exists()
            if resume:
                timing = output / "timing_receipt.json"
                if not timing.exists():
                    raise RuntimeError(
                        "Checkpoint lacks a verified interruption receipt; unsafe physical-query rollback refused"
                    )
                prior = json.loads(timing.read_text())["physical_accounting"][
                    "physical_evaluations_this_run"
                ]
            evidence["phase"] = "optimization"
            atomic_json(evidence_path, evidence)
            with (
                warnings.catch_warnings(record=True) as caught,
                patch.object(model_class, "_evaluate", counted),
                patch("dse.runner.make_problem", return_value=model),
            ):
                warnings.simplefilter("always")
                result = run(job["config"], output, resume=resume, stop_after=job.get("stop_after"))
                assert prior + calls[0] == result["physical_evaluations_this_run"]
                assert result["optimization_evaluations"] == cfg["budget"]
                assert (
                    result["frozen_verification_queries"] == 8
                    and result["run_preparation_queries"] == 0
                )
                assert (
                    result["individual_functions_this_run"]
                    == 8 * result["physical_evaluations_this_run"]
                )
                physical = calls[0]
                validation_queries = 0
                if job["preflight"]:
                    with np.load(output / "history.npz", allow_pickle=False) as data:
                        ids = np.linspace(0, len(data["X"]) - 1, 16, dtype=int)
                        ledger = Ledger(16)
                        f, g, h = ledger.evaluate(
                            model, data["X"][ids], "separate_preflight_global_response_check"
                        )
                        for k, a in (("F", f), ("G", g), ("H", h)):
                            np.testing.assert_allclose(a, data[k][ids], atol=1e-10, rtol=1e-10)
                    validation_queries = calls[0] - physical
                    assert validation_queries == 16
            new_queries = physical + validation_queries
            search = dict(
                observed_physical_queries_this_invocation=physical,
                previous_physical_queries=prior,
                cumulative_physical_queries_verified=prior + physical,
                model_counter_verified=True,
                separate_validation_model_queries=validation_queries,
                source_code_sha256=code_hash(),
                optimizer_source_sha256=hashlib.sha256(
                    (ROOT / "src/dse/optimizers.py").read_bytes()
                ).hexdigest(),
                mola_source_sha256=hashlib.sha256(
                    (ROOT / "src/dse/mola.py").read_bytes()
                ).hexdigest(),
                warnings=sorted({f"{w.category.__name__}: {w.message}" for w in caught}),
            )
            atomic_json(receipt, search)
        audit = audit_output(output, result, spec, payoff)
        evidence.update(
            phase="completed",
            result=result,
            search=search,
            audit=audit,
            new_model_queries_this_invocation=new_queries,
            worker_resources=dict(
                process_cpu_seconds=process_time(),
                task_wall_seconds=perf_counter() - entered,
                peak_rss_bytes=peak_rss_bytes(),
                scope="fresh-worker process CPU includes imports; task wall excludes spawning; core run phases are reported separately",
            ),
        )
        atomic_json(evidence_path, evidence)
        print(
            f"DONE {key(cfg)} opt={result['optimization_evaluations']} ND={result['nondominated_count']} wall={result['wall_time']:.2f}",
            flush=True,
        )
        return dict(case=key(cfg), phase="completed", failure=None, reused=False)
    except InterruptedError as exc:
        evidence.update(phase="paused_at_checkpoint", failure=None, interruption=str(exc))
    except Exception as exc:
        evidence.update(failure=f"{type(exc).__name__}: {exc}", traceback=traceback.format_exc())
    atomic_json(evidence_path, evidence)
    return dict(case=key(cfg), phase=evidence["phase"], failure=evidence["failure"], reused=False)


def nsgaii_parity(report, *, one=False):
    source = json.loads((REPORT / "baseline_nsgaii_factory.json").read_text())
    text = source["factory_source"]
    assert hashlib.sha256(text.encode()).hexdigest() == source["factory_sha256"]
    namespace = dict(vars(optimizers))
    exec(compile(ast.parse(text), "<pinned-2fcca50-factory>", "exec"), namespace)
    old = namespace["make_optimizer"]
    rows = []
    for name in ACTIVE:
        spec = yaml.safe_load((ROOT / f"configs/problems/{name}.yaml").read_text())
        payoff = load_payoff(ROOT / DEFAULT_STORE, name, spec)
        subsets = [tuple(range(8)), *map(tuple, payoff["selected"]["geometry"]["groups"])]
        for i, subset in enumerate(dict.fromkeys(subsets)):
            ledgers = []
            for factory in (old, optimizers.make_optimizer):
                ledger = Ledger(241)
                p = make_problem(spec)
                if factory is old:
                    algorithm = factory("NSGA-II", p, subset, ledger, 48, 202612151 + i)
                else:
                    with patch(
                        "dse.optimizers.get_reference_directions",
                        side_effect=AssertionError("NSGA-II must not construct unused directions"),
                    ):
                        algorithm = factory("NSGA-II", p, subset, ledger, 48, 202612151 + i)
                optimizers.evolve(algorithm, 241)
                ledgers.append(ledger)
            for left, right in zip(ledgers[0].history, ledgers[1].history, strict=True):
                for a, b in zip(left[:4], right[:4], strict=True):
                    np.testing.assert_array_equal(a, b)
            rows.append(
                dict(
                    problem=name,
                    objectives=list(subset),
                    seed=202612151 + i,
                    budget=241,
                    population=48,
                    trajectories_identical=True,
                    new_reference_direction_calls=0,
                    history_xf_sha256=hashlib.sha256(
                        b"".join(r[0].tobytes() + r[1].tobytes() for r in ledgers[1].history)
                    ).hexdigest(),
                )
            )
            if one:
                return rows
    atomic_json(
        report / "nsgaii_trajectory_parity.json",
        dict(
            base_commit=source["commit"],
            comparisons=rows,
            passed=len(rows),
            validation_model_queries=2 * 241 * len(rows),
            performance_pilots=0,
        ),
    )
    print(f"NSGA-II parity passed in {len(rows)} benchmark/subset cases", flush=True)
    return rows


def preflight_identity(report):
    rows = []
    for name in ("dtlz1", "dtlz2", "wfg4"):
        dirs = [report / f"raw/preflight/{name}-MOLA-{c}-202612151" for c in ("Full", "DSC")]
        for file in ("history.npz", "solutions.npz"):
            with (
                np.load(dirs[0] / file, allow_pickle=False) as a,
                np.load(dirs[1] / file, allow_pickle=False) as b,
            ):
                assert a.files == b.files
                for k in a.files:
                    np.testing.assert_array_equal(a[k], b[k])
        rows.append(
            dict(
                problem=name,
                algorithm="MOLA",
                population=48,
                budget=997,
                seed=202612151,
                arrays_identical=True,
            )
        )
    atomic_json(report / "mola_full_dsc_identity.json", dict(pairs=rows, performance_claim=False))


def run_phase(phase, report, workers):
    report.mkdir(parents=True, exist_ok=True)
    jobs = configured_jobs(phase, report)
    if phase == "search":
        assert json.loads((report / "preflight_status.json").read_text())["completed"] == 64
        assert json.loads((report / "nsgaii_trajectory_parity.json").read_text())["passed"] >= 8
    memory = memory_status()
    available = memory["available_bytes"]
    safe = 2 if available is not None and available >= 5 * 1024**3 else 1
    projected_worker_bytes = None
    reserve_bytes = 2 * 1024**3
    if phase == "search" and available is not None:
        peaks = [
            json.loads(p.read_text())["result"]["memory_peak_rss_bytes"]
            for p in (report / "cases/preflight").glob("*.json")
        ]
        projected_worker_bytes = int(max(peaks) * 1.25)
        safe = max(1, min(2, (available - reserve_bytes) // projected_worker_bytes))
    workers = min(workers, safe, 2)
    atomic_json(
        report / f"{phase}_resources.json",
        dict(
            workers=workers,
            memory_before=memory,
            blas_threads=1,
            fresh_process_per_case=True,
            projected_worker_bytes=projected_worker_bytes,
            reserve_bytes=reserve_bytes,
            method="preflight uses 5 GiB threshold; searches use observed preflight peak plus 25 percent per worker and 2 GiB reserve, with live memory backoff",
        ),
    )
    rows = []
    active = {}
    iterator = iter(jobs)
    stopped = False
    with ProcessPoolExecutor(
        max_workers=workers, mp_context=multiprocessing.get_context("spawn"), max_tasks_per_child=1
    ) as pool:
        while True:
            stopped = (report / "STOP_NEW_SEARCHES").exists()
            while len(active) < workers and not stopped:
                if active and projected_worker_bytes is not None:
                    now = memory_status()["available_bytes"]
                    if now is not None and now < reserve_bytes + projected_worker_bytes:
                        break
                job = next(iterator, None)
                if job is None:
                    break
                active[pool.submit(execute_case, job)] = job
            if not active:
                break
            done, _ = wait(active, timeout=1, return_when=FIRST_COMPLETED)
            for future in done:
                value = future.result()
                active.pop(future)
                rows.append(value)
                completed = sum(r["phase"] == "completed" and not r["failure"] for r in rows)
                atomic_json(
                    report / f"{phase}_status.json",
                    dict(
                        completed=completed,
                        total=len(jobs),
                        failed=sum(bool(r["failure"]) for r in rows),
                        stopped=stopped,
                        cases=rows,
                    ),
                )
                print(f"{phase.upper()} {completed}/{len(jobs)} {value}", flush=True)
    if any(r["failure"] for r in rows):
        raise RuntimeError(
            "Failed cases remain preserved with checkpoints; investigate before resuming"
        )
    if phase == "preflight" and len(rows) == 64:
        preflight_identity(report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=["parity", "preflight", "search"], required=True)
    parser.add_argument("--report", type=Path, default=REPORT)
    parser.add_argument("--workers", type=int, choices=[1, 2], default=2)
    args = parser.parse_args()
    if args.phase == "parity":
        nsgaii_parity(args.report.resolve())
    else:
        run_phase(args.phase, args.report.resolve(), args.workers)
