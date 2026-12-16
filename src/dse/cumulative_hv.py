"""Bounded exact-HV stage ported from history-protocol comparison, no search inputs."""

import json
import multiprocessing
from pathlib import Path
import subprocess
import traceback
from time import perf_counter, process_time
import numpy as np
from moocore import hypervolume
from .checkpoint import atomic_json
from .cumulative_pilot import REPORT, settings
from .cumulative_analysis import PROTOCOLS
from .diagnostic_hv import ExactWFG
from .environment import ROOT
from .resources import peak_rss_bytes


def hv_worker(connection):
    engine = None
    while True:
        job = connection.recv()
        if job is None:
            break
        start, ct = perf_counter(), process_time()
        target = Path(job["target"])
        prior = json.loads(target.read_text()) if target.exists() else {}
        record = dict(
            available=prior.get("available", job["cached"] is not None),
            hypervolume=prior.get("hypervolume", job["cached"]),
            engines=prior.get(
                "engines", {"moocore": job["cached"]} if job["cached"] is not None else {}
            ),
            independent_verified=False,
            status="running",
            failure=None,
            model_queries=0,
        )
        atomic_json(target, record)
        try:
            with np.load(ROOT / job["archive"], allow_pickle=False) as data:
                f = data[job["protocol"] + "_F"]
            from dse.metrics import normalize

            z = normalize(f, job["ideal"], job["nadir"])
            ref = np.asarray(job["hv_reference"])
            z = z[np.all(z < ref, axis=1)]
            record["contributing_points"] = len(z)
            if not len(z):
                if job["cached"] is not None and job["cached"] != 0:
                    raise ValueError("Cached HV disagrees with empty contributing boxes")
                record.update(
                    available=True,
                    hypervolume=0.0,
                    engines={"moocore": 0.0, "independent_empty_box_proof": 0.0},
                    independent_verified=True,
                    status="completed",
                )
            else:
                order = ("moocore", "WFG") if len(z) <= 700 else ("WFG", "moocore")
                for which in order:
                    if which in record["engines"]:
                        continue
                    if which == "WFG":
                        if engine is None:
                            engine = ExactWFG()
                            engine.start()
                            proof = json.loads(
                                (
                                    ROOT
                                    / "reports/validation/evolutionary_performance/exact_hv_equivalence.json"
                                ).read_text()
                            )
                            assert (
                                engine.provenance()["jar_sha256"] == proof["engine"]["jar_sha256"]
                            )
                            assert (
                                engine.provenance()["helper_source_sha256"]
                                == proof["engine"]["helper_source_sha256"]
                            )
                        value = engine(z, ref=ref)
                    else:
                        value = float(hypervolume(z, ref=ref))
                    record["engines"][which] = value
                    if record["hypervolume"] is None:
                        record.update(hypervolume=value, available=True)
                    record.update(
                        wall_seconds=perf_counter() - start, python_cpu_seconds=process_time() - ct
                    )
                    atomic_json(target, record)
                a, b = record["engines"]["moocore"], record["engines"]["WFG"]
                if abs(a - b) > 1e-12 + 1e-10 * max(abs(a), abs(b)):
                    raise ValueError("Independent exact hypervolumes differ")
                record.update(independent_verified=True, status="completed")
            record.update(
                wall_seconds=perf_counter() - start,
                python_cpu_seconds=process_time() - ct,
                peak_rss_bytes=peak_rss_bytes(),
            )
        except Exception as exc:
            record.update(
                status="verification_divergence",
                failure=f"{type(exc).__name__}: {exc}",
                traceback=traceback.format_exc(),
            )
        atomic_json(target, record)
        connection.send(dict(status=record["status"]))
    if engine:
        engine.close()
    connection.close()


def run_hv(retry=False):
    allocation = REPORT / "hv_allocation.json"
    if allocation.exists() and not retry:
        return
    count = json.loads(allocation.read_text())["allocations"] if allocation.exists() else 0
    atomic_json(
        allocation,
        dict(
            allocations=count + 1,
            stage_seconds=settings()["hv_stage_seconds"],
            case_seconds=settings()["hv_case_seconds"],
            reserved=True,
            interrupted_allocation_not_automatically_repeated=True,
        ),
    )
    jobs = []
    for path in sorted((REPORT / "cases").glob("*.json")):
        r = json.loads(path.read_text())
        if r["failure"]:
            continue
        for protocol in PROTOCOLS:
            largest = max(c["protocols"][protocol]["cardinality"] for c in r["conditions"].values())
            for condition, c in r["conditions"].items():
                key = f"{path.stem}-{condition}-{protocol}"
                jobs.append(
                    dict(
                        key=key,
                        target=str(REPORT / "hv" / f"{key}.json"),
                        archive=c["archive_file"],
                        protocol=protocol,
                        ideal=r["metric_normalization"]["ideal"],
                        nadir=r["metric_normalization"]["nadir"],
                        hv_reference=r["metric_normalization"]["hv_reference_normalized"],
                        cached=c["protocols"][protocol]["hypervolume"],
                        pair_cardinality=largest,
                    )
                )
    jobs.sort(
        key=lambda j: (
            {"conventional": 0, "history_equal": 1, "history_nd": 2}[j["protocol"]],
            j["pair_cardinality"],
            j["key"],
        )
    )
    start = perf_counter()
    worker = None
    connection = None
    attempts = 0
    try:
        for job in jobs:
            if perf_counter() - start >= settings()["hv_stage_seconds"]:
                break
            target = Path(job["target"])
            if target.exists() and json.loads(target.read_text()).get("independent_verified"):
                continue
            if worker is None:
                connection, child = multiprocessing.get_context("spawn").Pipe()
                worker = multiprocessing.get_context("spawn").Process(
                    target=hv_worker, args=(child,)
                )
                worker.start()
                child.close()
            attempts += 1
            clock = perf_counter()
            connection.send(job)
            limit = min(
                settings()["hv_case_seconds"], settings()["hv_stage_seconds"] - (clock - start)
            )
            while perf_counter() - clock < limit and not connection.poll(0.1):
                if not worker.is_alive():
                    break
            if connection.poll():
                connection.recv()
            else:
                subprocess.run(
                    ["taskkill", "/PID", str(worker.pid), "/T", "/F"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                )
                worker.join(2)
                connection.close()
                worker = None
                connection = None
                prior = (
                    json.loads(target.read_text())
                    if target.exists()
                    else dict(
                        hypervolume=job["cached"],
                        available=job["cached"] is not None,
                        independent_verified=False,
                        engines={"moocore": job["cached"]} if job["cached"] is not None else {},
                        failure=None,
                    )
                )
                prior.update(
                    status="completed"
                    if prior.get("independent_verified")
                    else "pending_after_time_limit",
                    wall_seconds=perf_counter() - clock,
                    interrupted_cpu_seconds=None,
                    limit_seconds=limit,
                )
                atomic_json(target, prior)
    finally:
        if worker:
            connection.send(None)
            worker.join(10)
            if worker.is_alive():
                subprocess.run(
                    ["taskkill", "/PID", str(worker.pid), "/T", "/F"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                )
            connection.close()
    evidence = [json.loads(p.read_text()) for p in (REPORT / "hv").glob("*.json")]
    atomic_json(
        REPORT / "hv_status.json",
        dict(
            attempted=attempts,
            total_protocol_archives=384,
            independent_verified=sum(r.get("independent_verified", False) for r in evidence),
            time_limited=sum(r["status"] == "pending_after_time_limit" for r in evidence),
            failures=sum(bool(r.get("failure")) for r in evidence),
            stage_wall_seconds=perf_counter() - start,
            stage_limit_seconds=settings()["hv_stage_seconds"],
            case_limit_seconds=settings()["hv_case_seconds"],
            model_queries=0,
        ),
    )
