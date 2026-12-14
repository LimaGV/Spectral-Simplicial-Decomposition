"""Executable geometry audit. No optimization campaign or performance metrics."""

import argparse
import csv
import hashlib
import json
import os
import subprocess
import time
from dataclasses import asdict
from itertools import combinations
from math import comb

for _variable in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[_variable] = "1"

import numpy as np  # noqa: E402
import yaml  # noqa: E402

from dse._legacy import minimize_overlap as historical  # noqa: E402
from dse.anchors import ANCHOR_POLICY, analytic_anchors, maf13_link  # noqa: E402
from dse.environment import ROOT, capture  # noqa: E402
from dse.geometry import overlap_geometry, select_cover  # noqa: E402
from dse.intersections import intersection  # noqa: E402
from dse.problems import make_problem  # noqa: E402
from dse.spectral import decompose  # noqa: E402
from dse.validation.geometry_oracles import (exhaustive_cover, orthant_simplex_intersection,  # noqa: E402
                                            polygon_clip, spectral_from_covariance)

OUT = ROOT / "reports/validation/geometry_robustness"
BASE = "8d2b0507b8530b6a2a0c1b4bc79da4594fc0f2c2"
MODEL_QUERIES = 0


def evaluate(p, x):
    global MODEL_QUERIES
    MODEL_QUERIES += len(np.atleast_2d(x))
    return p.evaluate(x, return_values_of=["F"])


def clean(value):
    if isinstance(value, dict):
        return {str(k): clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(v) for v in value]
    if isinstance(value, np.ndarray):
        return clean(value.tolist())
    if isinstance(value, np.generic):
        return clean(value.item())
    if isinstance(value, float) and not np.isfinite(value):
        return None
    return value


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(clean(value), indent=2, allow_nan=False) + "\n", encoding="utf-8", newline="\n")


def csv_write(path, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, list(dict.fromkeys(k for r in rows for k in r)), lineterminator="\n")
        writer.writeheader()
        writer.writerows({k: json.dumps(clean(v)) if isinstance(v, (list, tuple, dict)) else v
                          for k, v in row.items()} for row in rows)


def problem(name):
    return make_problem(yaml.safe_load((ROOT / f"configs/problems/{name}.yaml").read_text()))


def reproduce():
    OUT.mkdir(parents=True, exist_ok=True)
    paths = subprocess.check_output(["git", "ls-tree", "-r", "--name-only", BASE], cwd=ROOT, text=True).splitlines()
    baseline = {"commit": BASE, "files": {p: hashlib.sha256(subprocess.check_output(
        ["git", "show", f"{BASE}:{p}"], cwd=ROOT)).hexdigest() for p in paths}}
    write(OUT / "baseline_manifest.json", baseline)
    p = problem("maf9")
    x, _, _ = analytic_anchors("maf9", p)
    tangent = np.roll(p.vertices, -1, axis=0) - p.vertices
    tangent /= np.linalg.norm(tangent, axis=1, keepdims=True)
    x += np.arange(1, 9)[:, None] * 1e-8 * tangent
    payoff = evaluate(p, x)
    s = decompose(payoff)
    points = s.project(s.dimensions["ceil"])
    original_lp, original_fraction = historical.linprog, historical.intersection_fraction
    trace, current = [], {}
    def observed_lp(*args, **kwargs):
        result = original_lp(*args, **kwargs)
        if not result.success:
            trace.append({**current, "c": args[0], "arguments": kwargs,
                          "result": dict(result)})
        return result
    def observed_fraction(a, b):
        current.update(left=a.copy(), right=b.copy())
        return original_fraction(a, b)
    historical.linprog, historical.intersection_fraction = observed_lp, observed_fraction
    started = time.process_time()
    try:
        groups, overlaps = historical.select_cover(points)
        outcome = {"status": "completed", "groups": groups, "overlaps": overlaps}
    except ArithmeticError as error:
        outcome = {"status": "numerical_failure", "error": str(error)}
    finally:
        historical.linprog, historical.intersection_fraction = original_lp, original_fraction
    outcome.update(cpu_seconds=time.process_time() - started, X=x, P=payoff, points=points,
                   dimension=s.dimensions["ceil"], effective_rank=s.effective_rank,
                   failed_LPs=trace, new_backend_groups=select_cover(points)[0])
    write(OUT / "highs_failure_reproduction.json", outcome)
    if trace:
        fixture = {"source_commit": BASE, "points": points, "left": trace[0]["left"],
                   "right": trace[0]["right"], "legacy_lp": trace[0],
                   "independent_polygon_clip": polygon_clip(trace[0]["left"], trace[0]["right"])}
        write(ROOT / "tests/fixtures/geometry_highs_maf9.json", fixture)
    a = np.array([[0., 0.], [1., 0.], [0., 1.]])
    b = np.array([[.1, 1e-10], [.2, 1e-10], [.1, 1e-9]])
    write(OUT / "thin_containment_defect.json", {"left": a, "right": b,
          "legacy_overlap": original_fraction(a, b), "independent": polygon_clip(a, b),
          "corrected": asdict(intersection(a, b))})
    print("Recorded baseline, actual HiGHS status and thin containment defect", flush=True)


def analytic_cases():
    s = np.array([[0.], [1.]])
    t = np.array([[0., 0.], [1., 0.], [0., 1.]])
    u = np.vstack((np.zeros(3), np.eye(3)))
    cases = [("segments_separated", s, s + 2, False, -1, 0., 0.),
             ("segments_coincident", s, s, True, 1, 1., 1.),
             ("segments_point_contact", s, s + 1, True, 0, 0., 0.),
             ("segments_partial", s, s + .5, True, 1, .5, .5),
             ("triangles_disjoint", t, t + 2, False, -1, 0., 0.),
             ("triangles_vertex", t, t + [1, 0], True, 0, 0., 0.),
             ("triangles_edge", t, t * [1, -1], True, 1, 0., 0.),
             ("triangles_partial", t, t + [.25, 0], True, 2, .28125, .5625),
             ("triangles_coincident", t, t, True, 2, .5, 1.),
             ("triangles_thin_contained", t, np.array([[.1, 1e-10], [.2, 1e-10], [.1, 1e-9]]), True, 2, 4.5e-11, 1.),
             ("tetrahedra_separated", u, u + 2, False, -1, 0., 0.),
             ("tetrahedra_coincident", u, u, True, 3, 1 / 6, 1.),
             ("tetrahedra_partial", u, u + [.25, 0, 0], True, 3, .0703125, .421875),
             ("tetrahedra_vertex", u, u + [1, 0, 0], True, 0, 0., 0.),
             ("tetrahedra_edge", u, u * [-1, -1, 1], True, 1, 0., 0.),
             ("tetrahedra_face", u, u * [1, 1, -1], True, 2, 0., 0.)]
    for d in range(4, 8):
        simplex = np.vstack((np.zeros(d), np.eye(d)))
        ref = orthant_simplex_intersection([0] * d, 1, [.25] + [0] * (d - 1), 1)
        cases.append((f"dimension_{d}_partial", simplex, simplex + np.r_[.25, np.zeros(d - 1)],
                      True, d, ref["measure"], ref["overlap"]))
    return cases


def intersection_audit():
    rows = []
    for name, a, b, exists, d, measure, overlap in analytic_cases():
        result = intersection(a, b)
        passed = (result.exists == exists and result.dimension == d and
                  np.isclose(result.measure, measure, rtol=2e-8, atol=1e-14) and
                  np.isclose(result.overlap, overlap, rtol=2e-8, atol=1e-12))
        rows.append({"case": name, "reference": "analytical closed form", "passed": bool(passed),
                     "left": a, "right": b, "expected_dimension": d,
                     "expected_measure": measure, "expected_overlap": overlap, **asdict(result)})
    rng = np.random.default_rng(932701)
    for i in range(80):
        a, b = rng.uniform(-2, 2, (2, 3, 2))
        result, expected = intersection(a, b), polygon_clip(a, b)
        passed = (result.exists == expected["exists"] and result.dimension == expected["dimension"] and
                  np.isclose(result.overlap, expected["overlap"], rtol=1e-12, atol=1e-14))
        rows.append({"case": f"random_triangles_{i}", "reference": "independent exact polygon clipping",
                     "passed": bool(passed), "left": a, "right": b, "expected": expected, **asdict(result)})
    a = np.array([[0., 0.], [1., 0.], [0., 1.]])
    for height in (0., 1e-12, 9e-11, 1.1e-10, 1e-8):
        b = a * [1., height]
        result = intersection(b, b)
        expected = "DEGENERATE_SIMPLEX" if height <= 1e-10 else "INTERSECTION_CONFIRMED"
        rows.append({"case": f"degeneracy_height_{height}", "passed": result.status == expected,
                     "reference": "historical singular threshold and exact nonzero area", **asdict(result)})
    for scale in (1e-6, 1., 1e6):
        angle = .37
        rotation = np.array([[np.cos(angle), -np.sin(angle)], [np.sin(angle), np.cos(angle)]])
        b = a + [.25, 0]
        left, right = scale * a @ rotation + [1e4, -1e4], scale * b @ rotation + [1e4, -1e4]
        result, expected = intersection(left, right), polygon_clip(left, right)
        rows.append({"case": f"affine_binary64_scale_{scale}", "passed": result.overlap == expected["overlap"],
                     "reference": "exact clipping of the actual encoded transformed inputs", **asdict(result)})
    write(OUT / "intersection_cases.json", rows)
    assert all(r["passed"] for r in rows), [r["case"] for r in rows if not r["passed"]]
    print(f"Validated {len(rows)} independent/analytical intersection cases", flush=True)
    return rows


def cases():
    records = []
    def add(name, label, x=None, payoff=None, kind="exact_minimizer_family", magnitude=0., proof="analytic certificate"):
        p = problem(name)
        canonical, lower, _ = analytic_anchors(name, p)
        original = evaluate(p, canonical)
        if payoff is None:
            payoff = evaluate(p, x)
        feasible = bool(np.all(x >= p.xl) and np.all(x <= p.xu) and
                        (name != "maf9" or not p.invalid_mask(x).any())) if x is not None else None
        gap = float(np.max(np.abs(payoff.diagonal() - lower))) if x is not None else None
        if x is not None:
            assert feasible and gap <= 1e-10
        records.append({"problem": name, "policy": label, "X": x, "P": payoff, "kind": kind,
                        "magnitude": magnitude, "feasible": feasible, "minimum_gap": gap,
                        "equivalence": "exact analytically; binary64 residual checked" if x is not None else "artificial payoff; no anchor claim",
                        "proof": proof, "canonical_P": original})
    for name in ("wfg3", "maf6", "maf8", "maf9", "maf13"):
        p = problem(name)
        x, _, _ = analytic_anchors(name, p)
        add(name, "canonical", x.copy())
        if name == "maf6":
            y = x.copy()
            for i in range(7):
                y[i, 7:] += .01 * i
            add(name, "distance_ties", y)
        if name == "maf9":
            add(name, "vertices", p.vertices.copy())
            add(name, "alternating_vertices", p.vertices[(np.arange(8) + np.arange(8) % 2) % 8])
            tangent = np.roll(p.vertices, -1, axis=0) - p.vertices
            tangent /= np.linalg.norm(tangent, axis=1, keepdims=True)
            add(name, "far_line_ties", x + 100 * tangent)
            origin = np.array([.1, .2])
            add(name, "minimum_norm_shifted_origin", x + (tangent @ origin)[:, None] * tangent,
                proof="orthogonal projection of shifted origin; feasible line minimizers; not adopted")
        if name == "maf13":
            y = x.copy()
            y[0], y[1], y[2] = maf13_link(0., 0.), maf13_link(1., .5), maf13_link(0., 1.)
            add(name, "endpoint_ties", y)
            y = x.copy()
            y[0], y[1], y[2] = maf13_link(0., .25), maf13_link(.25, 0.), maf13_link(.25, 1.)
            add(name, "interior_ties", y)
        rng = np.random.default_rng(731000 + p.n_var)
        noise = rng.normal(size=(8, 8))
        noise /= np.linalg.norm(noise)
        original = evaluate(p, x)
        for delta in (1e-12, 1e-10, 1e-8, 1e-6):
            add(name, f"A_payoff_{delta}", payoff=original + delta * max(1., np.linalg.norm(original)) * noise,
                kind="A_artificial_payoff", magnitude=delta, proof="controlled Frobenius-relative perturbation; not physical anchors")
            if name == "maf9":
                add(name, f"B_tangent_{delta}", x + np.arange(1, 9)[:, None] * delta * tangent,
                    kind="B_feasible_exact_minimizers", magnitude=delta)
            elif name == "maf6":
                y = x.copy()
                y[:, 1:7] += delta
                add(name, f"B_unused_angles_{delta}", y, kind="B_feasible_exact_minimizers", magnitude=delta)
                y = x.copy()
                y[:7, 7:] += np.arange(1, 8)[:, None] * delta
                add(name, f"B_distance_ties_{delta}", y, kind="B_feasible_exact_minimizers", magnitude=delta)
            elif name == "maf13":
                y = x.copy()
                y[0], y[1], y[2] = maf13_link(0., .5 + delta), maf13_link(.5 + delta, 0.), maf13_link(.5 + delta, 1.)
                add(name, f"B_linked_{delta}", y, kind="B_feasible_exact_minimizers", magnitude=delta)
            elif name == "wfg3":
                y = x.copy()
                y[:, 2:14] += delta * p.xu[2:14]
                add(name, f"B_unused_positions_{delta}", y, kind="B_feasible_exact_minimizers", magnitude=delta)
    return records


def spectral_audit(raw):
    rows, matrices = [], {}
    inputs = cases()
    for index, case in enumerate(inputs):
        start = time.process_time()
        s = decompose(case["P"])
        reference = spectral_from_covariance(case["P"])
        assert np.allclose(s.normalized, reference["Z"], atol=2e-13)
        assert abs(s.effective_rank - reference["effective_rank"]) < 2e-10
        points = s.project(s.dimensions["ceil"])
        geo = overlap_geometry(points)
        old = decompose(case["canonical_P"])
        try:
            groups, overlaps = select_cover(points)
            status, error = "SELECTED", None
        except ArithmeticError as exc:
            groups, overlaps, status, error = (), (), "NUMERICALLY_INCONCLUSIVE", str(exc)
        row = {k: case[k] for k in ("problem", "policy", "kind", "magnitude", "feasible", "minimum_gap", "equivalence")}
        row.update(rank=s.rank, singular=s.singular.tolist(), energy=s.energy.tolist(),
                   cumulative_energy=np.cumsum(s.energy).tolist(), entropy=s.entropy,
                   effective_rank=s.effective_rank, dimension=s.dimensions["ceil"],
                   delta_singular=float(np.linalg.norm(s.singular - old.singular)),
                   delta_effective_rank=s.effective_rank - old.effective_rank,
                   delta_dimension=s.dimensions["ceil"] - old.dimensions["ceil"],
                   covariance_oracle_effective_rank=reference["effective_rank"],
                   possible_cells=comb(8, s.dimensions["ceil"] + 1), candidates=len(geo.subsets),
                   degenerate=len(geo.degenerate), groups=groups, selected=len(groups),
                   maximum_overlap=max(overlaps, default=0.) if status == "SELECTED" else None,
                   covered=len(set().union(*map(set, groups))) if groups else 0,
                   status=status, error=error, cpu_seconds=time.process_time() - start)
        row["payoff_change_frobenius"] = float(np.linalg.norm(case["P"] - case["canonical_P"]))
        row["subspace_projector_change"] = float(np.linalg.norm(
            s.basis[:, :s.dimensions["ceil"]] @ s.basis[:, :s.dimensions["ceil"]].T -
            old.basis[:, :old.dimensions["ceil"]] @ old.basis[:, :old.dimensions["ceil"]].T))
        row["difference_classification"] = ("2: artificial conditioning/tolerance sensitivity"
            if case["kind"] == "A_artificial_payoff" else
            "1: legitimate dependence on exact minimizer choice" if row["payoff_change_frobenius"] > 1e-12 else
            "same payoff within floating representation tolerance")
        if status != "SELECTED":
            row["difference_classification"] += "; 3: numerically inconclusive backend"
        rows.append(row)
        for key, value in (("X", case["X"]), ("P", case["P"]), ("Z", s.normalized),
                           ("projection", points), ("basis", s.basis)):
            if value is not None:
                matrices[f"case_{index}_{key}"] = value
        print(f"{case['problem']}/{case['policy']}: rank={s.rank} reff={s.effective_rank:.12g} d={s.dimensions['ceil']} q={len(groups)} {status}", flush=True)
        csv_write(OUT / "spectral_sensitivity.csv", rows)
    np.savez_compressed(OUT / "spectral_cases.npz", **matrices)
    write(raw / "spectral_case_definitions.json", inputs)
    return rows


def selector_audit():
    records = []
    for seed in range(7):
        points = np.random.default_rng(19100 + seed).uniform(-1, 1, (5, 2))
        geo = overlap_geometry(points)
        overlaps = np.zeros_like(geo.margins)
        for i, j in combinations(range(len(geo.subsets)), 2):
            ratio = polygon_clip(points[list(geo.subsets[i])], points[list(geo.subsets[j])])["overlap"]
            ratio = 1. if ratio >= 1 - 1e-8 else 0. if ratio <= 1e-8 else ratio
            overlaps[i, j] = overlaps[j, i] = ratio
        ids, key = exhaustive_cover(geo.subsets, geo.edges, overlaps, len(points))
        expected = tuple(geo.subsets[i] for i in ids)
        actual, fractions = select_cover(points)
        assert actual == expected
        records.append({"seed": 19100 + seed, "points": points, "candidates": geo.subsets,
                        "overlaps_independent": overlaps, "key": key, "expected": expected,
                        "actual": actual, "max_overlap": max(fractions, default=0.), "passed": True})
    write(OUT / "selector_cases.json", records)
    print(f"Compared selector against full enumeration on {len(records)} independent geometries", flush=True)
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=("reproduce", "full"), default="full")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if args.phase == "reproduce":
        reproduce()
        return
    raw = OUT / "raw" / time.strftime("%Y%m%dT%H%M%S")
    raw.mkdir(parents=True, exist_ok=False)
    started, cpu = time.perf_counter(), time.process_time()
    intersections = intersection_audit()
    selectors = selector_audit()
    spectral = spectral_audit(raw)
    env = capture()
    env.pop("interpreter", None)
    write(OUT / "validation_manifest.json", {"date": "2026-12-14", "baseline_commit": BASE,
          "environment": env, "anchor_policy": ANCHOR_POLICY, "intersection_cases": len(intersections),
          "intersection_passed": sum(r["passed"] for r in intersections), "selector_cases": len(selectors),
          "spectral_cases": len(spectral), "unresolved_spectral_cases": sum(r["status"] != "SELECTED" for r in spectral),
          "cpu_seconds": time.process_time() - cpu, "wall_seconds": time.perf_counter() - started,
          "complete_vector_model_queries": MODEL_QUERIES, "individual_function_computations": 8 * MODEL_QUERIES,
          "individual_optimization_solver_calls": 0,
          "raw_directory": raw.relative_to(ROOT).as_posix(), "campaign_executed": False,
          "results_final_empty": not any((ROOT / "results/final").iterdir()),
          "covariance_oracle_limit": "does not independently certify tiny singular values/rank below sqrt(machine epsilon)",
          "noise_seed": "731000+n_var", "intersection_seed": 932701, "selector_seeds": list(range(19100, 19107)),
          "perturbations": [1e-12, 1e-10, 1e-8, 1e-6]})
    print("Geometry audit executed; final campaign remains disabled", flush=True)


if __name__ == "__main__":
    main()
