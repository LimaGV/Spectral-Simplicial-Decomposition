"""Diagnose already completed searches with an independently checked exact HV."""

import argparse
import importlib.util
import json
import multiprocessing
import os
import sys
import time
import traceback
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from pathlib import Path
from unittest.mock import patch

for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[name] = "1"

import yaml  # noqa: E402
from dse.checkpoint import atomic_json  # noqa: E402
from dse.environment import ROOT  # noqa: E402
from dse.evolutionary_analysis import ALGORITHMS, analyze_run  # noqa: E402
from dse.reference_store import load_reference  # noqa: E402

try:
    from dse.diagnostic_hv import ExactWFG
except ImportError:
    source = Path(__file__).resolve().parents[1] / "src/dse/diagnostic_hv.py"
    spec = importlib.util.spec_from_file_location("dse.diagnostic_hv", source)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    ExactWFG = module.ExactWFG

REPORT = ROOT / "reports/validation/evolutionary_performance"


def diagnose(search_path, report):
    search_path, report = Path(search_path), Path(report)
    item = json.loads(search_path.read_text(encoding="utf-8"))
    r = item["result"]
    assert r["algorithm"] in ALGORITHMS and item["phase"] == "search_completed"
    output = report / "raw/pilots" / search_path.stem
    target = report / "cases/pilots" / search_path.name
    if target.is_file():
        prior = json.loads(target.read_text(encoding="utf-8"))
        if (
            prior.get("phase") == "completed"
            and prior["result"]["identity"] == r["identity"]
            and not prior["analysis"]["violations"]
        ):
            return dict(case=search_path.stem, failure=None, reused=True)
    engine = ExactWFG()
    try:
        reference_spec = yaml.safe_load(
            (ROOT / f"configs/problems/{r['problem']}.yaml").read_text()
        )
        reference, path = load_reference(r["problem"], reference_spec)
        payoff = json.loads(
            (
                ROOT
                / f"reports/validation/benchmark_extension/frozen_benchmarks/{r['problem']}.json"
            ).read_text()
        )
        cpu_by_budget = {}

        def progress(value):
            engine.current_budget = value["budget"]
            atomic_json(
                output / "analysis_progress.json", value | {"backend": "exact:MOEAFramework-WFG5.1"}
            )

        def hv(points, *, ref):
            before = engine.cpu_seconds
            value = engine(points, ref=ref)
            budget = getattr(engine, "current_budget", None)
            cpu_by_budget[budget] = cpu_by_budget.get(budget, 0.0) + engine.cpu_seconds - before
            return value

        with patch("dse.metrics.hypervolume", side_effect=hv):
            analysis = analyze_run(output, reference, path, payoff, progress=progress)
        assert not analysis["violations"], analysis["violations"]
        assert analysis["archive_comparison"]["a_decision_fitness_associations_correct"]
        for row in analysis["convergence"]:
            row["hv_estimator"] = "exact:MOEAFramework-WFG5.1"
            if row["available"]:
                row["metric_cpu_seconds"] += cpu_by_budget.get(row["budget"], 0.0)
        analysis["archive_comparison"]["metric_cost"]["cpu_seconds"] += engine.cpu_seconds
        analysis["analysis_cpu_seconds"] += engine.cpu_seconds
        analysis["diagnostic_indicator_peak_rss_bytes"] = engine.peak_rss_bytes
        analysis["diagnostic_peak_rss_sum_upper_bound_bytes"] = (
            analysis["diagnostic_peak_rss_bytes"] + engine.peak_rss_bytes
        )
        analysis["exact_hv_engine"] = engine.provenance()
        item.update(
            analysis=analysis,
            phase="completed",
            failure=None,
            new_model_queries_this_invocation=0,
            analysis_source="analyze_evolutionary_histories.py plus frozen metric definitions; exact backend equivalence recorded",
        )
        atomic_json(target, item)
        c = analysis["archive_comparison"]
        print(
            f"DIAGNOSED {search_path.stem} A={c['a_count']} B={c['b_count']} "
            f"wall={analysis['analysis_wall_seconds']:.3f} java_cpu={engine.cpu_seconds:.3f}",
            flush=True,
        )
        return dict(case=search_path.stem, failure=None, reused=False)
    except Exception as exc:
        item.update(
            phase="history_analysis",
            failure=f"{type(exc).__name__}: {exc}",
            traceback=traceback.format_exc(),
            diagnostic_failed_engine_cost=engine.provenance(),
        )
        atomic_json(target, item)
        return dict(case=search_path.stem, failure=item["failure"], reused=False)
    finally:
        engine.close()


def run(report, workers):
    equivalence = json.loads((report / "exact_hv_equivalence.json").read_text())
    assert equivalence["validated"] and equivalence["comparisons"] >= 196
    active, submitted, rows = {}, set(), []
    with ProcessPoolExecutor(
        max_workers=workers, mp_context=multiprocessing.get_context("spawn"), max_tasks_per_child=1
    ) as pool:
        while True:
            paths = sorted((report / "cases/search").glob("*.json"))
            stop = (report / "STOP_DIAGNOSTIC_QUEUE").exists()
            for path in paths:
                if len(active) >= workers or stop:
                    break
                if path.stem not in submitted:
                    active[pool.submit(diagnose, str(path), str(report))] = path.stem
                    submitted.add(path.stem)
            if active:
                done, _ = wait(active, timeout=1, return_when=FIRST_COMPLETED)
                for future in done:
                    row = future.result()
                    rows.append(row)
                    active.pop(future)
                    atomic_json(
                        report / "analysis_status.json",
                        dict(
                            completed=len(rows),
                            failed=sum(bool(r["failure"]) for r in rows),
                            cases=rows,
                        ),
                    )
                    print(f"ANALYSIS {len(rows)}/180 {row}", flush=True)
            else:
                time.sleep(1)
            if (len(rows) == 180 or stop) and not active:
                break
    if any(r["failure"] for r in rows):
        raise RuntimeError("History analysis failures are retained for investigation")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, default=REPORT)
    parser.add_argument("--workers", type=int, choices=[1, 2], default=2)
    args = parser.parse_args()
    run(args.report.resolve(), args.workers)
