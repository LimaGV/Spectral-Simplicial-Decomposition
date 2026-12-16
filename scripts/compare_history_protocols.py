"""Read-only comparison of 120 existing runs under three archive protocols."""

# ruff: noqa: E402
import os

for variable in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[variable] = "1"

import argparse
import csv
import json
import multiprocessing
import subprocess
import traceback
from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED
from pathlib import Path
from time import perf_counter, process_time

import numpy as np
import yaml
from moocore import igd_plus, hypervolume

from dse.checkpoint import atomic_json, fingerprint
from dse.diagnostic_hv import ExactWFG
from dse.environment import ROOT
from dse.history_protocols import (
    IndependentOracle,
    equal_cardinality,
    history_archive,
    normalization_check,
    sha256,
)
from dse.reference_store import load_reference
from dse.resources import peak_rss_bytes

REPORT = ROOT / "reports/validation/history_protocol_comparison"
OLD = ROOT / "reports/validation/adaptive_dsc_performance"
NEW = ROOT / "reports/validation/coverage_performance"
BASE = "26ac8f3f926f2a350849aaaab5eecf71b53d93de"
PROBLEMS = ("dtlz5", "wfg3", "maf8", "maf9", "maf13")
ALGORITHMS = ("NSGA-II", "NSGA-III", "MOEA/D", "MOLA")
SEEDS = (202612151, 202612152, 202612153)
PROTOCOLS = ("conventional", "history_nd", "history_equal")


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def method_identity():
    return fingerprint(
        {
            p: sha256(ROOT / p)
            for p in (
                "src/dse/history_protocols.py",
                "scripts/java/HistoryOracle.java",
                "scripts/compare_history_protocols.py",
                "configs/history_protocol_comparison.yaml",
            )
        }
    )


def inputs():
    for relative in (
        "reports/validation/adaptive_dsc_performance/local_artifacts.csv",
        "reports/validation/coverage_performance/local_artifacts.csv",
    ):
        before = subprocess.run(
            ["git", "show", f"{BASE}:{relative}"], cwd=ROOT, capture_output=True, check=True
        ).stdout
        if (ROOT / relative).read_bytes() != before:
            raise ValueError("Published source inventory differs")
    old_index = {r["path"]: r["sha256"] for r in read_csv(OLD / "local_artifacts.csv")}
    new_index = {r["path"]: r["sha256"] for r in read_csv(NEW / "local_artifacts.csv")}
    pairs = []
    old_count = 0
    new_count = 0
    for problem in PROBLEMS:
        for algorithm in ALGORITHMS:
            for seed in SEEDS:
                pair = dict(problem=problem, algorithm=algorithm, seed=seed)
                for condition in ("Full", "DSC"):
                    newer = condition == "DSC" and problem in ("maf8", "maf9")
                    folder = NEW if newer else OLD
                    source_condition = "B" if newer else condition
                    key = f"{problem}-{algorithm.replace('/', '')}-{source_condition}-{seed}"
                    output = folder / "raw/search" / key
                    expected = {
                        name: (
                            new_index[(output / name).relative_to(ROOT).as_posix()]
                            if newer
                            else old_index[(output / name).relative_to(OLD).as_posix()]
                        )
                        for name in ("history.npz", "solutions.npz", "result.json")
                    }
                    if sha256(output / "result.json") != expected["result.json"]:
                        raise ValueError("Original result receipt differs")
                    result = json.loads((output / "result.json").read_text(encoding="utf-8"))
                    design = json.loads(
                        (
                            ROOT
                            / f"reports/validation/maximum_geometric_coverage/cases/{problem}-B.json"
                        ).read_text()
                    )
                    expected_groups = [list(range(8))] if condition == "Full" else design["groups"]
                    assert result["objective_groups"] == expected_groups
                    pair[condition] = dict(
                        key=key,
                        output=output.relative_to(ROOT).as_posix(),
                        result=result,
                        expected_hashes=expected,
                        origin="new24" if newer else "previous96",
                    )
                    new_count += int(newer)
                    old_count += int(not newer)
                pairs.append(pair)
    assert len(pairs) == 60 and (old_count, new_count) == (96, 24)
    return pairs


def analyze_pair(pair):
    key = f"{pair['problem']}-{pair['algorithm'].replace('/', '')}-{pair['seed']}"
    target = REPORT / "cases" / f"{key}.json"
    identity = fingerprint(dict(method=method_identity(), inputs=pair))
    if target.exists():
        existing = json.loads(target.read_text())
        if existing.get("identity") == identity and not existing.get("failure"):
            return dict(pair=key, failure=None, reused=True)
    entered, ct = perf_counter(), process_time()
    record = dict(
        problem=pair["problem"],
        algorithm=pair["algorithm"],
        seed=pair["seed"],
        identity=identity,
        method_identity=method_identity(),
        failure=None,
        conditions={},
    )
    oracle = None
    try:
        spec = yaml.safe_load((ROOT / f"configs/problems/{pair['problem']}.yaml").read_text())
        prepared = {}
        for condition in ("Full", "DSC"):
            src = pair[condition]
            history, final, nx, nf, audit = history_archive(
                ROOT / src["output"], spec, src["expected_hashes"]
            )
            result = src["result"]
            counts = np.bincount(history["group"], minlength=len(result["objective_groups"]))
            assert counts.tolist() == result["optimization_allocations"]
            assert set(history["phase"]) <= {"optimization", "optimization_initialization"}
            prepared[condition] = dict(
                source=src, history=history, final=final, nx=nx, nf=nf, audit=audit
            )
        # Deliberately select BEFORE loading the reference front/metric normalization.
        capacity = 100 if pair["algorithm"] == "MOLA" else 48
        full_ids, dsc_ids, selection = equal_cardinality(
            prepared["Full"]["nf"], prepared["DSC"]["nf"], capacity
        )
        record["selection"] = selection
        reference, path = load_reference(pair["problem"], spec)
        with np.load(path, allow_pickle=False) as data:
            ref = data["F"].copy()
        zr, ref_check = normalization_check(ref, reference)
        record.update(
            reference_record=reference["record_sha256"],
            reference_sha256=reference["data_sha256"],
            metric_normalization={
                k: reference[k] for k in ("ideal", "nadir", "hv_reference_normalized")
            },
            reference_normalization_check=ref_check,
        )
        scale = np.asarray(reference["nadir"]) - np.asarray(reference["ideal"])
        oracle = IndependentOracle()
        for condition, ids in (("Full", full_ids), ("DSC", dsc_ids)):
            item = prepared[condition]
            result = item["source"]["result"]
            hist = item["history"]
            assert result["metric_reference_record"] == reference["record_sha256"]
            assert result["metric_normalization"] == record["metric_normalization"]
            arrays = dict(
                conventional_X=item["final"]["nd_X"],
                conventional_F=item["final"]["nd_F"],
                history_nd_X=item["nx"],
                history_nd_F=item["nf"],
                history_equal_X=item["nx"][ids],
                history_equal_F=item["nf"][ids],
            )
            archive_path = REPORT / "raw/archives" / f"{key}-{condition}.npz"
            archive_path.parent.mkdir(parents=True, exist_ok=True)
            np.savez_compressed(archive_path, **arrays)
            output = dict(
                source_output=item["source"]["output"],
                origin=item["source"]["origin"],
                input_hashes=item["source"]["expected_hashes"],
                integrity=item["audit"],
                archive_file=archive_path.relative_to(ROOT).as_posix(),
                protocols={},
            )
            for protocol in PROTOCOLS:
                f = arrays[f"{protocol}_F"]
                z, norm_check = normalization_check(f, reference)
                tick = perf_counter()
                cached = None
                if protocol == "conventional":
                    cached = result["igd_plus"]
                elif protocol == "history_nd" and item["source"]["origin"] == "previous96":
                    old_case = OLD / "cases/igd" / f"{item['source']['key']}.json"
                    previous = json.loads(old_case.read_text())
                    old_archive = ROOT / item["source"]["output"] / "history_nd_archive.npz"
                    with np.load(old_archive, allow_pickle=False) as old:
                        assert np.array_equal(old["F"], f)
                    assert previous["result_identity"] == result["identity"]
                    cached = previous["analysis"]["archive_comparison"]["b_igd_plus"]
                value = float(igd_plus(z, ref=zr)) if cached is None else float(cached)
                feasible = (hist["G"] <= 1e-8).all(axis=1) & (abs(hist["H"]) <= 1e-8).all(axis=1)
                check = oracle.measure(
                    f, ref, scale, queries=hist["F"][feasible] if protocol == "history_nd" else None
                )
                assert check["dominated_archive_rows"] == 0
                assert check["unique_objectives"] == len(f)
                assert protocol != "history_nd" or check["unrepresented_nd_source_rows"] == 0
                if abs(value - check["igd_plus"]) > 1e-10 + 1e-9 * max(
                    abs(value), abs(check["igd_plus"])
                ):
                    raise ValueError("Independent IGD+ oracle differs")
                if protocol == "conventional":
                    assert abs(value - result["igd_plus"]) <= 1e-10 + 1e-9 * abs(value)
                output["protocols"][protocol] = dict(
                    cardinality=len(f),
                    igd_plus=value,
                    independent_igd_plus=check["igd_plus"],
                    igd_absolute_difference=abs(value - check["igd_plus"]),
                    independent_pareto_check=check,
                    normalization_check=norm_check,
                    hypervolume=result["hypervolume"] if protocol == "conventional" else None,
                    hv_status="cached_conventional_pending_independent_check"
                    if protocol == "conventional"
                    else "pending",
                    indicator_wall_seconds=perf_counter() - tick,
                )
            p = output["protocols"]
            assert p["history_nd"]["igd_plus"] <= p["conventional"]["igd_plus"] + 1e-9
            assert p["history_nd"]["igd_plus"] <= p["history_equal"]["igd_plus"] + 1e-9
            assert p["history_equal"]["cardinality"] == selection["cardinality"]
            record["conditions"][condition] = output
        record.update(
            wall_seconds=perf_counter() - entered,
            python_cpu_seconds=process_time() - ct,
            peak_rss_bytes=peak_rss_bytes(),
            model_queries=0,
            new_optimizations=0,
        )
    except Exception as exc:
        record.update(failure=f"{type(exc).__name__}: {exc}", traceback=traceback.format_exc())
    finally:
        if oracle:
            oracle.close()
    atomic_json(target, record)
    return dict(pair=key, failure=record["failure"], reused=False)


def run_igd():
    pairs = inputs()
    completed = []
    with ProcessPoolExecutor(
        max_workers=2, mp_context=multiprocessing.get_context("spawn"), max_tasks_per_child=1
    ) as pool:
        active = {}
        queue = list(pairs)
        while active or queue:
            while queue and len(active) < 2:
                p = queue.pop(0)
                active[pool.submit(analyze_pair, p)] = p
            done, _ = wait(active, timeout=1, return_when=FIRST_COMPLETED)
            for future in done:
                completed.append(future.result())
                active.pop(future)
                atomic_json(
                    REPORT / "igd_status.json",
                    dict(
                        completed=len(completed),
                        total_pairs=60,
                        failures=[r for r in completed if r["failure"]],
                        cases=completed,
                    ),
                )
                if len(completed) % 10 == 0 or completed[-1]["failure"]:
                    print(
                        f"IGD pairs {len(completed)}/60; failures={sum(bool(r['failure']) for r in completed)}",
                        flush=True,
                    )
    if any(r["failure"] for r in completed):
        raise RuntimeError("Independent validation divergences retained in cases/")


def hv_worker(connection):
    engine = None
    while True:
        job = connection.recv()
        if job is None:
            break
        start, ct = perf_counter(), process_time()
        target = Path(job["target"])
        record = dict(
            available=job["cached"] is not None,
            hypervolume=job["cached"],
            engines={"moocore": job["cached"]} if job["cached"] is not None else {},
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


def run_hv():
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
            if perf_counter() - start >= 60:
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
            limit = min(2.0, 60 - (clock - start))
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
                    status="pending_after_time_limit",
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
            total_protocol_archives=360,
            independent_verified=sum(r.get("independent_verified", False) for r in evidence),
            time_limited=sum(r["status"] == "pending_after_time_limit" for r in evidence),
            failures=sum(bool(r.get("failure")) for r in evidence),
            stage_wall_seconds=perf_counter() - start,
            stage_limit_seconds=60,
            case_limit_seconds=2,
            model_queries=0,
        ),
    )
    print(json.dumps(json.loads((REPORT / "hv_status.json").read_text()), indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=("igd", "hv"), required=True)
    args = parser.parse_args()
    REPORT.mkdir(parents=True, exist_ok=True)
    if args.phase == "igd":
        run_igd()
    else:
        run_hv()
