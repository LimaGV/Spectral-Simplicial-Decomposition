"""Separate, model-free IGD+ histories and bounded exact-HV diagnostics."""
# ruff: noqa: E402

import os

for variable in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[variable] = "1"

import argparse
import hashlib
import json
import multiprocessing
import signal
import subprocess
import time
import traceback
from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED
from pathlib import Path
from time import perf_counter, process_time

import numpy as np
import yaml

from dse.adaptive_dsc import DEFAULT_STORE, load as load_payoff
from dse.adaptive_performance import diagnose_igd, PILOTS, ALGORITHMS
from dse.checkpoint import atomic_json
from dse.diagnostic_hv import ExactWFG, child_peak_rss
from dse.environment import ROOT
from dse.metrics import normalize
from dse.reference_store import load_reference
from dse.resources import peak_rss_bytes

REPORT = ROOT / "reports/validation/adaptive_dsc_performance"


def analyze_case(path, report):
    path, report = Path(path), Path(report)
    item = json.loads(path.read_text())
    target = report / "cases/igd" / path.name
    if target.exists():
        prior = json.loads(target.read_text())
        if prior.get("result_identity") == item["result"]["identity"] and not prior.get("failure"):
            return dict(case=path.stem, failure=None, reused=True)
    start = perf_counter()
    try:
        output = ROOT / item["output"]
        spec = yaml.safe_load((ROOT / f"configs/problems/{item['problem']}.yaml").read_text())
        reference, file = load_reference(item["problem"], spec)
        payoff = load_payoff(ROOT / DEFAULT_STORE, item["problem"], spec)
        analysis = diagnose_igd(output, reference, file, payoff)
        x = analysis.pop("history_archive_x")
        f = analysis.pop("history_archive_f")
        np.savez_compressed(output / "history_nd_archive.npz", X=x, F=f)
        assert not analysis["violations"], analysis["violations"]
        record = dict(
            problem=item["problem"],
            algorithm=item["algorithm"],
            condition=item["condition"],
            seed=item["seed"],
            result_identity=item["result"]["identity"],
            output=item["output"],
            analysis=analysis,
            failure=None,
            analysis_source_sha256=hashlib.sha256(
                (ROOT / "src/dse/adaptive_performance.py").read_bytes()
            ).hexdigest(),
            model_queries=0,
        )
        atomic_json(target, record)
        print(
            f"IGD {path.stem} A={analysis['archive_comparison']['a_count']} B={len(f)} wall={perf_counter() - start:.2f}",
            flush=True,
        )
        return dict(case=path.stem, failure=None, reused=False)
    except Exception as exc:
        atomic_json(
            target,
            dict(
                failure=f"{type(exc).__name__}: {exc}",
                traceback=traceback.format_exc(),
                model_queries=0,
            ),
        )
        return dict(case=path.stem, failure=str(exc), reused=False)


def run_igd(report, watch):
    submitted = set()
    active = {}
    rows = []
    with ProcessPoolExecutor(
        max_workers=1, mp_context=multiprocessing.get_context("spawn"), max_tasks_per_child=1
    ) as pool:
        while True:
            paths = sorted((report / "cases/search").glob("*.json"))
            paths = [p for p in paths if json.loads(p.read_text()).get("phase") == "completed"]
            for p in paths:
                if len(active) >= 1:
                    break
                if p.stem not in submitted:
                    active[pool.submit(analyze_case, str(p), str(report))] = p.stem
                    submitted.add(p.stem)
            if active:
                done, _ = wait(active, timeout=1, return_when=FIRST_COMPLETED)
                for future in done:
                    rows.append(future.result())
                    active.pop(future)
                    atomic_json(
                        report / "igd_status.json",
                        dict(
                            completed=sum(not r["failure"] for r in rows),
                            failed=sum(bool(r["failure"]) for r in rows),
                            total=120,
                            cases=rows,
                            history_hv="separate_pending",
                            model_queries=0,
                        ),
                    )
            else:
                state = (
                    json.loads((report / "search_status.json").read_text())
                    if (report / "search_status.json").exists()
                    else {}
                )
                stopped = (report / "STOP_NEW_SEARCHES").exists()
                if (
                    not watch
                    or len(submitted) >= 120
                    or state.get("completed") == 120
                    or state.get("failed")
                    or stopped
                ):
                    break
                time.sleep(1)
    if any(r["failure"] for r in rows):
        raise RuntimeError("Read-only history analysis failures retained for investigation")


def hv_case(path, report):
    path, report = Path(path), Path(report)
    item = json.loads(path.read_text())
    output = ROOT / item["output"]
    target = report / "cases/hv" / path.name
    start, cpu = perf_counter(), process_time()
    engine = None
    try:
        reference, _ = load_reference(
            item["problem"],
            yaml.safe_load((ROOT / f"configs/problems/{item['problem']}.yaml").read_text()),
        )
        with np.load(output / "history_nd_archive.npz", allow_pickle=False) as data:
            f = data["F"]
        z = normalize(f, reference["ideal"], reference["nadir"])
        ref = np.asarray(reference["hv_reference_normalized"])
        z = z[np.all(z < ref, axis=1)]
        if len(z):
            evidence = json.loads(
                (
                    ROOT / "reports/validation/evolutionary_performance/exact_hv_equivalence.json"
                ).read_text()
            )
            assert evidence["validated"] and evidence["comparisons"] >= 196
            engine = ExactWFG()
            assert engine.provenance()["jar_sha256"] == evidence["engine"]["jar_sha256"]
            assert (
                engine.provenance()["helper_source_sha256"]
                == evidence["engine"]["helper_source_sha256"]
            )
            engine.start()
            atomic_json(
                report / "raw/hv_progress.json",
                dict(
                    case=path.stem,
                    python_pid=os.getpid(),
                    java_pid=engine.process.pid,
                    contributing_points=len(z),
                    history_points=len(f),
                    status="running",
                ),
            )
            value = engine(z, ref=ref)
        else:
            value = 0.0
        record = dict(
            available=True,
            status="completed",
            hypervolume=value,
            history_nd_count=len(f),
            contributing_points=len(z),
            model_queries=0,
            cpu_seconds=process_time() - cpu + (engine.cpu_seconds if engine else 0.0),
            wall_seconds=perf_counter() - start,
            python_peak_rss_bytes=peak_rss_bytes(),
            engine=engine.provenance()
            if engine
            else dict(engine="exact_zero_no_contributing_boxes", model_queries=0),
        )
        atomic_json(target, record)
    except Exception as exc:
        atomic_json(
            target,
            dict(
                available=False,
                status="failed",
                hypervolume=None,
                model_queries=0,
                failure=f"{type(exc).__name__}: {exc}",
                wall_seconds=perf_counter() - start,
                cpu_seconds=None,
                traceback=traceback.format_exc(),
            ),
        )
    finally:
        if engine:
            engine.close()


def run_hv(report, case_seconds, stage_seconds):
    paths = [
        p
        for p in (report / "cases/igd").glob("*.json")
        if not json.loads(p.read_text()).get("failure")
    ]

    def order(p):
        r = json.loads(p.read_text())
        return (
            r.get("seed", 0),
            ALGORITHMS.index(r["algorithm"]),
            PILOTS.index(r["problem"]),
            r["condition"],
        )

    paths.sort(key=order)
    start = perf_counter()
    rows = []
    for path in paths:
        if perf_counter() - start >= stage_seconds:
            break
        target = report / "cases/hv" / path.name
        if target.exists() and json.loads(target.read_text()).get("available"):
            rows.append(dict(case=path.stem, status="completed", reused=True))
            continue
        elapsed = perf_counter()
        limit = min(case_seconds, stage_seconds - (elapsed - start))
        child = multiprocessing.get_context("spawn").Process(
            target=hv_case, args=(str(path), str(report))
        )
        child.start()
        python_peak, java_peak = 0, 0
        while child.is_alive() and perf_counter() - elapsed < limit:
            for pid, kind in ((child.pid, "python"),):
                try:
                    python_peak = max(python_peak, child_peak_rss(pid) or 0)
                except OSError:
                    pass
            progress = report / "raw/hv_progress.json"
            if progress.exists():
                current = json.loads(progress.read_text())
                if current.get("case") == path.stem:
                    try:
                        java_peak = max(java_peak, child_peak_rss(current["java_pid"]) or 0)
                    except OSError:
                        pass
            child.join(0.25)
        if child.is_alive():
            if os.name == "nt":
                subprocess.run(
                    ["taskkill", "/PID", str(child.pid), "/T", "/F"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                )
            else:
                progress = report / "raw/hv_progress.json"
                if progress.exists():
                    current = json.loads(progress.read_text())
                    if current.get("case") == path.stem:
                        try:
                            os.kill(current["java_pid"], signal.SIGTERM)
                        except ProcessLookupError:
                            pass
                child.terminate()
            child.join(2)
            atomic_json(
                target,
                dict(
                    available=False,
                    status="pending_after_diagnostic_timeout",
                    hypervolume=None,
                    model_queries=0,
                    wall_seconds=perf_counter() - elapsed,
                    cpu_seconds=None,
                    observed_python_peak_rss_bytes=python_peak or None,
                    observed_java_peak_rss_bytes=java_peak or None,
                    memory_scope="observed peaks; CPU unavailable for interrupted computation, not zero",
                ),
            )
        elif not target.exists():
            atomic_json(
                target,
                dict(
                    available=False,
                    status="failed_process",
                    hypervolume=None,
                    model_queries=0,
                    wall_seconds=perf_counter() - elapsed,
                    cpu_seconds=None,
                    exitcode=child.exitcode,
                ),
            )
        status = json.loads(target.read_text())["status"]
        rows.append(dict(case=path.stem, status=status, reused=False))
        print(f"HISTORY HV {path.stem}: {status}", flush=True)
        atomic_json(
            report / "hv_status.json",
            dict(
                attempted=len(rows),
                completed=sum(r["status"] == "completed" for r in rows),
                total=120,
                stage_wall_seconds=perf_counter() - start,
                case_wall_limit_seconds=case_seconds,
                stage_wall_limit_seconds=stage_seconds,
                model_queries=0,
                cases=rows,
            ),
        )
    atomic_json(
        report / "hv_status.json",
        dict(
            attempted=len(rows),
            completed=sum(r["status"] == "completed" for r in rows),
            total=120,
            pending=120 - sum(r["status"] == "completed" for r in rows),
            stage_wall_seconds=perf_counter() - start,
            case_wall_limit_seconds=case_seconds,
            stage_wall_limit_seconds=stage_seconds,
            model_queries=0,
            cases=rows,
        ),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=["igd", "hv"], required=True)
    parser.add_argument("--report", type=Path, default=REPORT)
    parser.add_argument("--watch", action="store_true")
    parser.add_argument("--hv-case-seconds", type=float, default=30.0)
    parser.add_argument("--hv-stage-seconds", type=float, default=300.0)
    args = parser.parse_args()
    if args.phase == "igd":
        run_igd(args.report.resolve(), args.watch)
    else:
        run_hv(args.report.resolve(), args.hv_case_seconds, args.hv_stage_seconds)
