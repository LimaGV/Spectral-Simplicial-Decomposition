"""Choose a full objective cover that minimizes its worst pairwise overlap."""

import argparse
import csv
import json
from dataclasses import replace
from itertools import combinations
from math import factorial
from pathlib import Path
from time import perf_counter, process_time

from .experiment import split_budget, write_csv

import numpy as np
from scipy.optimize import linprog
from scipy.spatial import ConvexHull, HalfspaceIntersection

from .desc import CoverSearch, best_cover, build_geometry
from .desc_experiment import labels, model
from .problems import anchors
from .spectral import decompose
from .turning import turning_anchors

OVERLAP_TOLERANCE = 1e-8


def intersection_fraction(left, right):
    """Return intersection measure divided by the smaller simplex measure."""
    left_bounds = np.array([left.min(axis=0), left.max(axis=0)])
    right_bounds = np.array([right.min(axis=0), right.max(axis=0)])
    extents = np.minimum(left_bounds[1], right_bounds[1]) - np.maximum(
        left_bounds[0], right_bounds[0])
    if np.any(extents <= 0):
        return 0.0
    d = left.shape[1]
    if d == 1:
        return float(extents[0] / np.minimum(np.ptp(left), np.ptp(right)))

    joined = np.vstack((left, right))
    center, scale = joined.mean(axis=0), np.ptp(joined, axis=0)
    a, b = (left - center) / scale, (right - center) / scale
    # The negative barycentric coordinates are the joint halfspace inequalities.
    inequalities = np.vstack([
        -np.linalg.inv(np.vstack([vertices.T, np.ones(d + 1)]))
        for vertices in (a, b)
    ])
    body, offset = inequalities[:, :-1], inequalities[:, -1]
    interior = linprog(
        np.r_[np.zeros(d), -1],
        A_ub=np.column_stack((body, np.ones(len(body)))), b_ub=-offset,
        bounds=[(None, None)] * d + [(0, None)], method="highs",
    )
    if interior.status == 2:
        return 0.0
    if not interior.success:
        raise ArithmeticError(f"Intersection interior search failed: {interior.message}")
    if interior.x[-1] <= OVERLAP_TOLERANCE:
        return 0.0

    vertices = HalfspaceIntersection(inequalities, interior.x[:-1]).intersections
    intersection = ConvexHull(vertices).volume
    smaller = min(abs(np.linalg.det(s[1:] - s[0])) for s in (a, b)) / factorial(d)
    ratio = intersection / smaller
    if ratio > 1 + OVERLAP_TOLERANCE:
        raise ArithmeticError(f"Intersection exceeds the smaller simplex: {ratio}")
    return 1.0 if ratio >= 1 - OVERLAP_TOLERANCE else ratio


def select_cover(points):
    """Rank covers by worst overlap, cell count, bottleneck edge and edge sum."""
    geometry = build_geometry(points)
    overlaps = np.zeros_like(geometry.margins)
    vertices = [geometry.points[list(cell)] for cell in geometry.subsets]
    for i, j in combinations(range(len(vertices)), 2):
        fraction = intersection_fraction(vertices[i], vertices[j])
        overlaps[i, j] = overlaps[j, i] = 0.0 if fraction <= OVERLAP_TOLERANCE else fraction
    weighted_geometry = replace(geometry, margins=overlaps)

    # At a fixed overlap cap, the existing search returns all minimum-size covers.
    # Feasibility is monotone in the cap, so the earliest feasible cap is optimal.
    caps = np.unique(np.r_[0.0, overlaps[np.triu_indices(len(vertices), k=1)]])
    lower, upper = 0, len(caps)
    feasible = []
    while lower < upper:
        middle = (lower + upper) // 2
        covers = CoverSearch(weighted_geometry, tolerance=caps[middle]).minimum()
        if covers:
            upper, feasible = middle, covers
        else:
            lower = middle + 1
    selected = best_cover(feasible, geometry.edges)
    cells = tuple(geometry.subsets[i] for i in selected)
    if not cells:
        return cells, ()
    if set().union(*map(set, cells)) != set(range(len(points))):
        raise ArithmeticError("Search did not cover all objective labels")
    fractions = tuple(float(overlaps[i, j]) for i, j in combinations(selected, 2))
    if max(fractions, default=0.0) != caps[lower]:
        raise ArithmeticError("Winning cover does not attain the minimum overlap cap")
    return cells, fractions


def prepare_cover(name, config, dimension, points):
    """Time payoff, SVD and geometry together, with the configured model loaded."""
    problem = model(name, config)
    times = []
    for _ in range(3):
        wall, cpu = perf_counter(), process_time()
        anchor_result = turning_anchors(problem, "canonical") if name == "turning" else anchors(name, problem)
        spectrum = decompose(anchor_result[1])
        projected = spectrum.project(dimension)
        cells, ratios = select_cover(projected)
        times.append((perf_counter() - wall, process_time() - cpu))
        np.testing.assert_allclose(projected, points, rtol=0, atol=1e-12)
    return cells, ratios, np.median(times, axis=0)


def measurement(row, exact_hv):
    key = tuple(row[k] for k in ("algorithm", "arm", "d", "seed"))
    return (float(row["igd_plus"]), exact_hv.get(key, float(row["hv"])),
            float(row["cpu_s"]), float(row["wall_s"]), float(row["metrics_wall_s"]))


def run_study(path):
    metadata = json.loads((path / "environment.json").read_text(encoding="utf-8"))
    config = metadata["identity"]["config"]
    with (path / "runs.csv").open(encoding="utf-8", newline="") as stream:
        runs = list(csv.DictReader(stream))
    exact_turning_hv = {}
    exact_path = path / "turning_hv_exact.csv"
    if exact_path.exists():
        with exact_path.open(encoding="utf-8", newline="") as stream:
            exact_turning_hv = {tuple(r[k] for k in ("algorithm", "arm", "d", "seed")): float(r["hv_exact"])
                                for r in csv.DictReader(stream)}
    outcomes = []
    for name, original_arm in (("turning", "C"), ("dtlz5-m5", "D"), ("dtlz5-m8", "D")):
        dimension = metadata["geometry"][name]["main"]
        with np.load(path / "payoff_matrices" / f"{name}_canonical.npz") as data:
            points = data[f"Z_{dimension}"]
        cells, ratios, (setup_wall, setup_cpu) = prepare_cover(name, config, dimension, points)
        names = labels(name, len(points))
        subsets = " | ".join(",".join(names[i] for i in cell) for cell in cells)
        overlap = max(ratios, default=0.0)
        if not cells:
            raise AssertionError(f"Expected a full cover for {name}")
        budget = config["main_budget"]
        shares = ",".join(map(str, split_budget(budget, len(cells))))
        print(f"{name} | d={dimension} | q={len(cells)} | sobreposição máxima {overlap:.2%} | {subsets}",
              flush=True)

        for algorithm in config["algorithms"]:
            available = [r for r in runs if r["problem"] == name and r["algorithm"] == algorithm
                         and int(r["d"]) == dimension and int(r["evaluated"]) == budget]
            baseline = {r["seed"]: r for r in available if r["arm"] == "A"}
            reused = {r["seed"]: r for r in available if r["arm"] == original_arm
                      and r["subsets"] == subsets and r["sub_budgets"] == shares}
            if not baseline or baseline.keys() != reused.keys():
                raise AssertionError(f"Could not match all archived runs for {name} {algorithm}")
            seeds = sorted(baseline)
            exact = {}
            if name == "turning" and all((algorithm, arm, str(dimension), s) in exact_turning_hv
                                         for arm in ("A", original_arm) for s in seeds):
                exact = exact_turning_hv
            old = np.array([measurement(baseline[s], exact) for s in seeds])
            new = np.array([measurement(reused[s], exact) for s in seeds])
            both = int(np.count_nonzero((new[:, 0] < old[:, 0]) & (new[:, 1] > old[:, 1])))
            igd_a, hv_a, cpu_a, wall_a, audit_a = old.mean(axis=0)
            igd_c, hv_c, cpu_c, wall_c, audit_c = new.mean(axis=0)
            outcomes.append(dict(problem=name, d=dimension, q=len(cells), labels_covered=len(names),
                                 overlap_max=overlap, overlap_mean=float(np.mean(ratios)) if ratios else 0.0,
                                 subsets=subsets, sub_budgets=shares, budget=budget, algorithm=algorithm,
                                 n=len(seeds), source_arm=original_arm, igd_plus_full=igd_a,
                                 igd_plus_cover=igd_c, hv_full=hv_a, hv_cover=hv_c, both_better=both,
                                 hv_kind="exact" if exact or len(names) <= 5 else "estimated",
                                 evolution_cpu_full_s=cpu_a, evolution_cpu_cover_s=cpu_c,
                                 evolution_wall_full_s=wall_a, evolution_wall_cover_s=wall_c,
                                 setup_wall_s=setup_wall, setup_cpu_s=setup_cpu,
                                 first_wall_full_s=wall_a + audit_a,
                                 first_wall_cover_s=setup_wall + wall_c + audit_c))

    result = path / "minimum_overlap_check.csv"
    write_csv(result, outcomes)
    print(result.resolve())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=Path(__file__).parent / "results" / "desc_final")
    run_study(parser.parse_args().results)
