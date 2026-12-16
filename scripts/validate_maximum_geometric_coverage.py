"""Validate only geometry of eight frozen payoffs; zero optimization/model queries."""
# ruff: noqa: E402

import os

for variable in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[variable] = "1"

import argparse
import csv
import hashlib
import json
import multiprocessing
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations
from pathlib import Path
from time import perf_counter, process_time

import numpy as np
import yaml

from dse.adaptive_dsc import DEFAULT_STORE
from dse.checkpoint import atomic_json, fingerprint
from dse.coverage_geometry import VOLUME_RTOL, PLANE_TOL, VERTEX_TOL
from dse.coverage_selection import candidate_complex, select_maximum_coverage, coverage_frontier
from dse.coverage_decision import maf8_local_union, maf9_original_polygon_coverage, polygon_vertices
from dse.environment import ROOT
from dse.geometry import select_cover
from dse.intersections import intersection_fraction
from dse.resources import peak_rss_bytes

REPORT = ROOT / "reports/validation/maximum_geometric_coverage"
BENCHMARKS = ("dtlz1", "dtlz2", "dtlz5", "wfg3", "wfg4", "maf8", "maf9", "maf13")


def frozen(name):
    store = ROOT / DEFAULT_STORE / name
    active = json.loads((store / "active.json").read_text(encoding="utf-8"))
    path = store / f"selected-{active['record_sha256']}.json"
    record = json.loads(path.read_text(encoding="utf-8"))
    assert record["record_sha256"] == active["record_sha256"]
    assert record["problem"] == name
    return record, path


def case(name, policy, report):
    report = Path(report)
    record, path = frozen(name)
    points = np.asarray(record["selected"]["geometry"]["projection"])
    kernels = {
        name: hashlib.sha256((ROOT / "src/dse" / name).read_bytes()).hexdigest()
        for name in ("coverage_geometry.py", "coverage_selection.py", "coverage_decision.py")
    }
    identity = fingerprint(
        dict(problem=name, policy=policy, frozen=record["record_sha256"], kernels=kernels)
    )
    target = report / "cases" / f"{name}-{policy}.json"
    if target.exists():
        previous = json.loads(target.read_text(encoding="utf-8"))
        if previous.get("identity") == identity and previous.get("status") == "completed":
            print(f"REUSED {name} {policy}", flush=True)
            return previous
    start, cpu = perf_counter(), process_time()
    times = {}
    old_groups = record["selected"]["geometry"]["groups"]
    if policy == "A":
        tick, ct = perf_counter(), process_time()
        chosen = (tuple(range(8)),) if points.shape[1] == 7 else select_cover(points)[0]
        groups = list(map(list, chosen))
        assert groups == old_groups, (name, groups, old_groups)
        times["selection"] = dict(
            wall_seconds=perf_counter() - tick,
            cpu_seconds=process_time() - ct,
            peak_rss_bytes=peak_rss_bytes(),
        )
    tick, ct = perf_counter(), process_time()
    geometry, complex_ = candidate_complex(points)
    times["coverage_arrangement"] = dict(
        wall_seconds=perf_counter() - tick,
        cpu_seconds=process_time() - ct,
        peak_rss_bytes=peak_rss_bytes(),
    )
    if policy == "B":
        tick, ct = perf_counter(), process_time()
        selected = select_maximum_coverage(points, prepared=(geometry, complex_))
        groups = selected["groups"]
        times["selection"] = dict(
            wall_seconds=perf_counter() - tick,
            cpu_seconds=process_time() - ct,
            peak_rss_bytes=peak_rss_bytes(),
        )
    else:
        selected = dict(
            certification="HISTORICAL_MINIMUM_OVERLAP_REPLAYED",
            stages=[],
            coverage_lower_bound=None,
            coverage_upper_bound=1.0,
            coverage_gap=None,
            interruption_reason=None,
        )
    indices = [geometry.subsets.index(tuple(g)) for g in groups]
    metrics = complex_.selected(indices)
    independent = []
    for i, j in combinations(range(len(groups)), 2):
        old = intersection_fraction(points[groups[i]], points[groups[j]])
        new = metrics["pair_overlaps"][len(independent)]
        assert abs(old - new) <= VOLUME_RTOL, (name, policy, i, j, old, new)
        independent.append(dict(groups=[i, j], existing_overlap=old, atom_overlap=new))
    fields = dict(
        problem=name,
        policy=policy,
        identity=identity,
        status="completed",
        kernels=kernels,
        frozen_record=path.relative_to(ROOT).as_posix(),
        payoff_record=record["record_sha256"],
        projection_sha256=hashlib.sha256(points.tobytes()).hexdigest(),
        dimension=geometry.dimension,
        objective_count=8,
        groups=groups,
        n_groups=len(groups),
        objectives_per_group=[len(g) for g in groups],
        participation=[sum(j in g for g in groups) for j in range(8)],
        optimization_budget_by_group=[
            50000 // len(groups) + int(i < 50000 % len(groups)) for i in range(len(groups))
        ],
        candidate_count=len(geometry.subsets) + len(geometry.degenerate),
        admissible_count=len(geometry.subsets),
        degenerate_count=len(geometry.degenerate),
        minimum_edge=float(min(geometry.edges[indices])),
        sum_minimum_edges=float(sum(geometry.edges[indices])),
        minimum_edge_singular_value=float(
            min(np.linalg.svd(points[g][1:] - points[g][0], compute_uv=False)[-1] for g in groups)
        ),
        **metrics,
        certification=selected["certification"],
        coverage_lower_bound=metrics["coverage"],
        coverage_upper_bound=1.0,
        coverage_gap=max(0.0, 1.0 - metrics["coverage"]) if policy == "B" else None,
        interruption_reason=selected.get("interruption_reason"),
        lexicographic_stages=selected["stages"],
        arrangement=complex_.diagnostics,
        pairwise_independent_checks=independent,
        times=times,
        model_queries=0,
        optimization_runs=0,
        campaign_enabled=False,
        default_operational_policy="A",
        coordinate_perturbations=False,
    )
    if policy == "B":
        tick, ct = perf_counter(), process_time()
        fields["coverage_group_frontier"] = coverage_frontier(
            geometry, complex_, max_groups=max(len(groups), 3)
        )
        fields["frontier_cost"] = dict(
            wall_seconds=perf_counter() - tick, cpu_seconds=process_time() - ct
        )
        offsets = np.r_[0, np.cumsum([len(c) for c in complex_.cells])]
        folder = report / "geometry"
        folder.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(
            folder / f"{name}.npz",
            points=points,
            candidates=np.asarray(geometry.subsets),
            cells=np.vstack(complex_.cells),
            offsets=offsets,
            volumes=complex_.volumes,
            membership=complex_.membership,
        )
    if name == "maf8":
        fields["decision_space"], _ = maf8_local_union(groups)
        # A numerically verified affine map transfers spectral hull covers to
        # target-vertex hull covers; it does not make the converse true.
        affine = np.column_stack((points, np.ones(8)))
        transform = np.linalg.lstsq(affine, polygon_vertices(), rcond=None)[0]
        fields["spectral_to_decision_affine_map"] = transform.tolist()
        fields["affine_map_max_residual"] = float(
            abs(affine @ transform - polygon_vertices()).max()
        )
        if policy == "B":
            example = [[0, 1, 2, 3], [0, 3, 4, 5], [0, 5, 6, 7]]
            fields["diagnostic_example"] = dict(
                groups=example,
                spectral=complex_.selected([geometry.subsets.index(tuple(g)) for g in example]),
                decision=maf8_local_union(example)[0],
                privileged_in_selection=False,
            )
    if name == "maf9":
        fields["decision_space"] = maf9_original_polygon_coverage(groups)
        fields["balanced_triple_diagnostic"] = maf9_original_polygon_coverage([[0, 3, 5]])
    fields["cpu_seconds"] = process_time() - cpu
    fields["wall_seconds"] = perf_counter() - start
    fields["peak_rss_bytes"] = peak_rss_bytes()
    fields["resource_scope"] = (
        "fresh process per benchmark/policy; CPU/wall inside task; RSS includes interpreter/imports; diagnostics and phase costs separated"
    )
    atomic_json(target, fields)
    print(
        f"{name} {policy}: C={metrics['coverage']:.12f} K={len(groups)} "
        f"overlap={metrics['maximum_overlap']:.6g} {fields['certification']}",
        flush=True,
    )
    return fields


def write_csv(path, rows):
    fields = list(dict.fromkeys(k for row in rows for k in row))
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(
            {k: json.dumps(v) if isinstance(v, (list, dict)) else v for k, v in r.items()}
            for r in rows
        )


def consolidate(report):
    results = [
        json.loads((report / "cases" / f"{p}-{a}.json").read_text(encoding="utf-8"))
        for p in BENCHMARKS
        for a in ("A", "B")
    ]
    table = []
    for name in BENCHMARKS:
        a, b = [r for r in results if r["problem"] == name]
        assert a["projection_sha256"] == b["projection_sha256"]
        assert a["payoff_record"] == b["payoff_record"]
        table.append(
            dict(
                problem=name,
                dimension=a["dimension"],
                previous_coverage=a["coverage"],
                new_coverage=b["coverage"],
                previous_groups=a["n_groups"],
                new_groups=b["n_groups"],
                previous_overlap=a["maximum_overlap"],
                new_overlap=b["maximum_overlap"],
                previous_allocation=a["optimization_budget_by_group"],
                new_allocation=b["optimization_budget_by_group"],
                a_selector_cpu=a["times"]["selection"]["cpu_seconds"],
                a_selector_wall=a["times"]["selection"]["wall_seconds"],
                b_selector_cpu=b["times"]["selection"]["cpu_seconds"],
                b_selector_wall=b["times"]["selection"]["wall_seconds"],
                b_arrangement_wall=b["times"]["coverage_arrangement"]["wall_seconds"],
                a_peak_rss_bytes=a["peak_rss_bytes"],
                b_peak_rss_bytes=b["peak_rss_bytes"],
                certification=b["certification"],
            )
        )
    write_csv(report / "comparison.csv", table)
    write_csv(report / "diagnostics.csv", results)
    front = [
        dict(problem=r["problem"], **f)
        for r in results
        if r["policy"] == "B"
        for f in r["coverage_group_frontier"]
    ]
    write_csv(report / "coverage_group_frontier.csv", front)
    manifest = dict(
        base_commit="64021e6cf3ef81f4cf52989da9efbf226e6ee935",
        branch="feature/maximum-geometric-coverage",
        benchmarks=list(BENCHMARKS),
        compared_cases=len(results),
        optimization_runs=0,
        model_queries=0,
        mola_executed=False,
        nbi_executed=False,
        campaign_enabled=False,
        default_operational_policy="A",
        alternative_policy_enabled=False,
        tolerances=dict(
            plane=PLANE_TOL,
            vertex=VERTEX_TOL,
            volume_relative=VOLUME_RTOL,
            overlap_zero=1e-8,
            edge_rounding_decimals=12,
            sum_floor=1e-9,
        ),
        all_b_full_coverage=all(
            r["coverage"] >= 1 - VOLUME_RTOL for r in results if r["policy"] == "B"
        ),
        all_discrete_lexicographic_optima_verified=all(
            r["certification"] == "OPTIMAL_DISCRETE_WITH_NUMERICAL_GEOMETRY"
            for r in results
            if r["policy"] == "B"
        ),
        exact_rational_volume_certification=False,
        geometry_status="NUMERICAL_WITH_CONSERVATION_AND_INDEPENDENT_PAIR_ORACLES",
    )
    atomic_json(report / "manifest.json", manifest)
    print(json.dumps(manifest, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, default=REPORT)
    parser.add_argument("--consolidate-only", action="store_true")
    args = parser.parse_args()
    settings = yaml.safe_load((ROOT / "configs/maximum_geometric_coverage.yaml").read_text())
    assert settings["benchmarks"] == list(BENCHMARKS)
    assert settings["n_objectives"] == 8 and settings["new_optimization_runs"] == 0
    assert settings["algorithms_executed"] == []
    assert not settings["mola_enabled"] and not settings["nbi_enabled"]
    assert settings["operational_policy"] == "A" and not settings["alternative_policy_enabled"]
    assert (
        yaml.safe_load((ROOT / "configs/experiment.yaml").read_text())["campaign_enabled"] is False
    )
    args.report.mkdir(parents=True, exist_ok=True)
    if not args.consolidate_only:
        with ProcessPoolExecutor(
            max_workers=1, mp_context=multiprocessing.get_context("spawn"), max_tasks_per_child=1
        ) as pool:
            for name in BENCHMARKS:
                for policy in ("A", "B"):
                    pool.submit(case, name, policy, str(args.report)).result()
    consolidate(args.report)


if __name__ == "__main__":
    main()
