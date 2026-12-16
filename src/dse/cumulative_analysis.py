"""Fresh-study global archives; the 903c independent oracle and diversity rule."""

import csv
import json
from pathlib import Path
from time import perf_counter, process_time

import numpy as np
import yaml
from moocore import igd_plus

from .checkpoint import atomic_json, fingerprint
from .cumulative_pilot import REPORT, plan, settings
from .environment import ROOT, code_hash
from .history_protocols import (
    IndependentOracle,
    equal_cardinality,
    history_archive,
    normalization_check,
    sha256,
)
from .metrics import gain_entropy, spacing
from .reference_store import load_reference
from .resources import peak_rss_bytes

PROTOCOLS = ("history_nd", "history_equal")


def pairs():
    """No historical output directory or result is admitted as a study input."""
    grouped = {}
    for job in plan():
        cfg = job["config"]
        source = json.loads((REPORT / "cases/search" / f"{job['key']}.json").read_text())
        if source["status"] != "completed" or source["config"] != cfg:
            raise ValueError("All 192 fresh searches must complete before analysis")
        output = ROOT / source["output"]
        if output.resolve() != Path(job["output"]).resolve():
            raise ValueError("Analysis input escaped the fresh study")
        for name, digest in source["artifact_hashes"].items():
            if sha256(output / name) != digest:
                raise ValueError("Fresh input integrity differs")
        key = (cfg["problem"], cfg["algorithm"], cfg["seed"])
        pair = grouped.setdefault(key, dict(problem=key[0], algorithm=key[1], seed=key[2]))
        pair[cfg["condition"]] = source
    if len(grouped) != 96 or any(not {"Full", "DSC"} <= p.keys() for p in grouped.values()):
        raise ValueError("Expected 96 matched pairs")
    return list(grouped.values())


def analyze_pair(pair):
    key = f"{pair['problem']}-{pair['algorithm'].replace('/', '')}-{pair['seed']}"
    target = REPORT / "cases" / f"{key}.json"
    identity = fingerprint(
        dict(code=code_hash(), oracle=sha256(ROOT / "scripts/java/HistoryOracle.java"), inputs=pair)
    )
    if target.exists():
        old = json.loads(target.read_text())
        if old.get("identity") == identity and not old.get("failure"):
            for c in old["conditions"].values():
                if sha256(ROOT / c["archive_file"]) != c["archive_sha256"]:
                    raise ValueError("Derived archive changed")
            return dict(pair=key, failure=None, reused=True)
    entered, cpu = perf_counter(), process_time()
    record = dict(
        problem=pair["problem"],
        algorithm=pair["algorithm"],
        seed=pair["seed"],
        identity=identity,
        failure=None,
        conditions={},
        model_queries=0,
    )
    oracle = None
    try:
        spec = yaml.safe_load((ROOT / f"configs/problems/{pair['problem']}.yaml").read_text())
        prepared = {}
        for condition in ("Full", "DSC"):
            src = pair[condition]
            history, final, nx, nf, audit = history_archive(
                ROOT / src["output"], spec, src["artifact_hashes"]
            )
            result = src["result"]
            if (
                np.bincount(history["group"], minlength=len(result["objective_groups"])).tolist()
                != result["optimization_allocations"]
            ):
                raise ValueError("History group budget differs")
            if not set(history["phase"]) <= {"optimization", "optimization_initialization"}:
                raise ValueError("Unpaid/operational rows entered the optimization archive")
            if not len(nf):
                raise ValueError("No feasible global nondominated solution")
            prepared[condition] = dict(history=history, final=final, nx=nx, nf=nf, audit=audit)
        # No reference front or fixed metric scales exist in scope before selection.
        full_ids, dsc_ids, selection = equal_cardinality(
            prepared["Full"]["nf"],
            prepared["DSC"]["nf"],
            100 if pair["algorithm"] == "MOLA" else 48,
        )
        record["selection"] = selection
        if pair["problem"] in {"dtlz1", "dtlz2", "wfg4"}:
            same = all(
                np.array_equal(prepared["Full"]["history"][k], prepared["DSC"]["history"][k])
                for k in ("X", "F", "G", "H", "phase", "group")
            )
            record["no_decomposition_history_identical"] = same
            if not same:
                raise ValueError("Full/DSC trajectories differ without decomposition")
        reference, path = load_reference(pair["problem"], spec)
        frozen = json.loads((REPORT / "preparation.json").read_text())["frozen_inputs"][
            pair["problem"]
        ]
        if reference["record_sha256"] != frozen["normalization_reference_record"]:
            raise ValueError("Metric reference differs from preparation/frozen payoff")
        with np.load(path, allow_pickle=False) as data:
            ref = data["F"].copy()
        zr, ref_check = normalization_check(ref, reference)
        record.update(
            reference_record=reference["record_sha256"],
            reference_sha256=reference["data_sha256"],
            reference_normalization_check=ref_check,
            metric_normalization={
                k: reference[k] for k in ("ideal", "nadir", "hv_reference_normalized")
            },
        )
        scale = np.asarray(reference["nadir"]) - reference["ideal"]
        oracle = IndependentOracle()
        for condition, ids in (("Full", full_ids), ("DSC", dsc_ids)):
            item = prepared[condition]
            arrays = dict(
                history_nd_X=item["nx"],
                history_nd_F=item["nf"],
                history_equal_X=item["nx"][ids],
                history_equal_F=item["nf"][ids],
            )
            path = REPORT / "raw/archives" / f"{key}-{condition}.npz"
            path.parent.mkdir(parents=True, exist_ok=True)
            np.savez_compressed(path, **arrays)
            output = dict(
                source_output=pair[condition]["output"],
                input_hashes=pair[condition]["artifact_hashes"],
                integrity=item["audit"],
                archive_file=path.relative_to(ROOT).as_posix(),
                archive_sha256=sha256(path),
                protocols={},
            )
            hist = item["history"]
            feasible = (hist["G"] <= 1e-8).all(axis=1) & (abs(hist["H"]) <= 1e-8).all(axis=1)
            for protocol in PROTOCOLS:
                f = arrays[f"{protocol}_F"]
                z, check_norm = normalization_check(f, reference)
                tick = perf_counter()
                value = float(igd_plus(z, ref=zr))
                check = oracle.measure(
                    f, ref, scale, queries=hist["F"][feasible] if protocol == "history_nd" else None
                )
                if (
                    check["dominated_archive_rows"]
                    or check["unique_objectives"] != len(f)
                    or (protocol == "history_nd" and check["unrepresented_nd_source_rows"])
                ):
                    raise ValueError("Independent global nondominance/completeness failed")
                if abs(value - check["igd_plus"]) > 1e-10 + 1e-9 * max(
                    abs(value), abs(check["igd_plus"])
                ):
                    raise ValueError("Independent IGD+ differs")
                output["protocols"][protocol] = dict(
                    cardinality=len(f),
                    igd_plus=value,
                    spacing=spacing(z),
                    gain_entropy=float(
                        np.mean(gain_entropy(f, reference["ideal"], reference["nadir"]))
                    ),
                    independent_igd_plus=check["igd_plus"],
                    independent_pareto_check=check,
                    normalization_check=check_norm,
                    hypervolume=None,
                    hv_status="pending",
                    indicator_wall_seconds=perf_counter() - tick,
                )
            if (
                output["protocols"]["history_nd"]["igd_plus"]
                > output["protocols"]["history_equal"]["igd_plus"] + 1e-9
            ):
                raise ValueError("Subset IGD+ monotonicity differs")
            if output["protocols"]["history_equal"]["cardinality"] != selection["cardinality"]:
                raise ValueError("Equivalent cardinalities differ")
            record["conditions"][condition] = output
        record.update(
            wall_seconds=perf_counter() - entered,
            python_cpu_seconds=process_time() - cpu,
            peak_rss_bytes=peak_rss_bytes(),
        )
    except Exception as exc:
        record["failure"] = f"{type(exc).__name__}: {exc}"
    finally:
        if oracle:
            oracle.close()
    atomic_json(target, record)
    return dict(pair=key, failure=record["failure"], reused=False)


def relative_gain(full, dsc, maximize=False):
    if full is None or dsc is None or full == 0:
        return None
    return float(100 * ((dsc - full) if maximize else (full - dsc)) / abs(full))


def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def consolidate():
    inputs = pairs()
    rows, gains, records = [], [], []
    metrics = ("igd_plus", "hypervolume", "spacing", "gain_entropy", "cardinality")
    for pair in inputs:
        key = f"{pair['problem']}-{pair['algorithm'].replace('/', '')}-{pair['seed']}"
        r = json.loads((REPORT / "cases" / f"{key}.json").read_text())
        if r["failure"]:
            raise ValueError("Unresolved analysis failure")
        records.append(r)
        for protocol in PROTOCOLS:
            matched = {}
            for condition in ("Full", "DSC"):
                c = r["conditions"][condition]
                m = c["protocols"][protocol].copy()
                hp = REPORT / "hv" / f"{key}-{condition}-{protocol}.json"
                hv = (
                    json.loads(hp.read_text())
                    if hp.exists()
                    else dict(
                        available=False,
                        hypervolume=None,
                        status="pending_stage_limit",
                        independent_verified=False,
                        failure=None,
                    )
                )
                if hv.get("failure"):
                    raise ValueError(f"HV verification failure: {hp.name}: {hv['failure']}")
                result = pair[condition]["result"]
                row = dict(
                    problem=r["problem"],
                    algorithm=r["algorithm"],
                    seed=r["seed"],
                    protocol=protocol,
                    condition=condition,
                    **{k: m[k] for k in metrics if k != "hypervolume"},
                    hypervolume=hv["hypervolume"],
                    hv_status=hv["status"],
                    hv_independent_verified=hv["independent_verified"],
                    natural_archive_cardinality=c["integrity"]["conventional_count"],
                    feasible_evaluations=c["integrity"]["feasible_rows"],
                    infeasible_evaluations=c["integrity"]["infeasible_rows"],
                    optimization_evaluations=result["optimization_evaluations"],
                    physical_evaluations=result["physical_evaluations_this_run"],
                    search_wall_seconds=result["wall_time"],
                    search_cpu_seconds=result["cpu_time"],
                    preparation_wall_seconds=result["preparation_time"],
                    preparation_cpu_seconds=result["preparation_cpu"],
                    postprocessing_wall_seconds=result["phase_times"]["postprocessing"][
                        "wall_seconds"
                    ],
                    search_peak_rss_bytes=result["memory_peak_rss_bytes"],
                    analysis_pair_wall_seconds=r["wall_seconds"],
                    held_out_boundary_compliant=False,
                )
                rows.append(row)
                matched[condition] = row
            gains.append(
                dict(
                    problem=r["problem"],
                    algorithm=r["algorithm"],
                    seed=r["seed"],
                    protocol=protocol,
                    **{
                        f"{k}_gain_pct": relative_gain(
                            matched["Full"][k],
                            matched["DSC"][k],
                            k in ("hypervolume", "gain_entropy", "cardinality"),
                        )
                        for k in metrics
                    },
                    hv_pair_independent_verified=all(
                        v["hv_independent_verified"] for v in matched.values()
                    ),
                )
            )
    medians = []
    for problem in settings()["benchmarks"]:
        for algorithm in settings()["algorithms"]:
            for protocol in PROTOCOLS:
                cohort = [
                    r
                    for r in rows
                    if (r["problem"], r["algorithm"], r["protocol"])
                    == (problem, algorithm, protocol)
                ]
                summary = dict(problem=problem, algorithm=algorithm, protocol=protocol, seeds=3)
                for metric in metrics:
                    values = {
                        c: [r[metric] for r in cohort if r["condition"] == c]
                        for c in ("Full", "DSC")
                    }
                    for c, v in values.items():
                        summary[f"{c}_{metric}_median"] = (
                            float(np.median(v)) if all(x is not None for x in v) else None
                        )
                    summary[f"{metric}_gain_pct"] = relative_gain(
                        summary[f"Full_{metric}_median"],
                        summary[f"DSC_{metric}_median"],
                        metric in ("hypervolume", "gain_entropy", "cardinality"),
                    )
                summary["hv_verified_pairs"] = sum(
                    g["hv_pair_independent_verified"]
                    for g in gains
                    if (g["problem"], g["algorithm"], g["protocol"])
                    == (problem, algorithm, protocol)
                )
                medians.append(summary)
    write_csv(REPORT / "individual.csv", rows)
    write_csv(REPORT / "paired_gains.csv", gains)
    write_csv(REPORT / "summary.csv", medians)
    status = dict(
        validated=True,
        searches=192,
        independent_pairs=96,
        protocol_archives=len(rows),
        optimization_evaluations=sum(
            p[c]["result"]["optimization_evaluations"] for p in inputs for c in ("Full", "DSC")
        ),
        physical_evaluations=sum(
            p[c]["result"]["physical_evaluations_this_run"] for p in inputs for c in ("Full", "DSC")
        ),
        hv_verified=sum(r["hv_independent_verified"] for r in rows),
        hv_value_missing=sum(r["hypervolume"] is None for r in rows),
        hv_pending_independent=sum(not r["hv_independent_verified"] for r in rows),
        no_decomposition_identical_pairs=sum(
            r.get("no_decomposition_history_identical", False) for r in records
        ),
        held_out_boundary_compliant=False,
        campaign_enabled=False,
        confirmatory_statistical_inference=False,
        limitations=[
            "Known frozen payoff reference-scale dependency; explicit execution exception required",
            "DTLZ5/WFG3 use frozen empirical references, not complete-front certificates",
            "Three seeds: descriptive comparisons only; HV pending values/status remain explicit",
            "Cardinality and entropy gains are descriptive, not standalone performance rankings",
        ],
    )
    if (
        status["optimization_evaluations"] != 9600000
        or status["physical_evaluations"] != 9601536
        or status["no_decomposition_identical_pairs"] != 36
        or len(rows) != 384
    ):
        raise ValueError("Final counts/identity verification differs")
    atomic_json(REPORT / "validation.json", status)
    return status
