"""Execute only the mathematical/anchor audit; never invoke campaign optimizers.

The independent scalar oracle follows the article; the pinned external Java
framework adds cross-language verification and exposes its shared PlatEMO lineage.
Full inputs, outputs and solver histories stay in reports/validation/raw.
"""

import argparse
import csv
import importlib.util
import json
import os
import shutil
import subprocess
import time
from datetime import datetime, timezone
from itertools import combinations

for _variable in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[_variable] = "1"

import numpy as np  # noqa: E402
import yaml  # noqa: E402
from scipy.optimize import differential_evolution, minimize  # noqa: E402
from scipy.stats.qmc import Sobol  # noqa: E402

from dse.anchors import analytic_anchors, maf13_link  # noqa: E402
from dse.budget import Ledger  # noqa: E402
from dse.environment import ROOT, capture  # noqa: E402
from dse.geometry import build_geometry, select_cover  # noqa: E402
from dse.problems import anchor_decisions, make_problem  # noqa: E402
from dse.spectral import decompose  # noqa: E402
from dse.validation.reference import (boundary_distance, paper_invalid,  # noqa: E402
                                      scalar_objectives)

ATOL, RTOL = 5e-12, 5e-13
OUT = ROOT / "reports/validation"
CACHE = ROOT / ".cache/maf-validation"


def save_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8", newline="\n")


def save_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("none\n", encoding="utf-8")
        return
    fields = list(dict.fromkeys(k for row in rows for k in row))
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def problem_for(name):
    return make_problem(yaml.safe_load((ROOT / f"configs/problems/{name}.yaml").read_text()))


def cases(name, problem):
    d = problem.n_var
    lower, upper = problem.xl, problem.xu
    mid = (lower + upper) / 2
    points = [mid, lower, upper]
    for j in range(d):
        for fraction in (0., 1e-12, 1 - 1e-12, 1.):
            x = mid.copy()
            x[j] = lower[j] + fraction * (upper[j] - lower[j])
            points.append(x)
    sobol = Sobol(d, scramble=True, seed=740000 + int(name[3:])).random_base2(10)
    points.extend(lower + sobol * (upper - lower))
    ax, _, _ = analytic_anchors(name, problem)
    points.extend(ax)
    if name == "maf6":
        for a in np.linspace(0, 1, 41):
            x = np.full(d, .5)
            x[0] = a
            points.append(x)
        for gscale in (1e-8, 1e-6, .01, .1, .5):
            x = np.full(d, .5)
            x[d - 10:] += gscale
            points.append(x)
    elif name in {"maf8", "maf9"}:
        points.extend(-3 + 6 * Sobol(2, scramble=True, seed=84113).random_base2(11))
        points.extend(problem.vertices)
        points.extend((problem.vertices + np.roll(problem.vertices, -1, axis=0)) / 2)
        for a, b in zip(problem.vertices, np.roll(problem.vertices, -1, axis=0), strict=True):
            unit = (b - a) / np.linalg.norm(b - a)
            for parameter in (-10000., -10., -3., -1., 0., 1., 3., 10., 10000.):
                points.append((a + b) / 2 + parameter * unit)
        if name == "maf9":
            for polygon in problem.polygons:
                points.append(polygon.mean(axis=0))
                points.extend(polygon)
                for a, b in zip(polygon, np.roll(polygon, -1, axis=0), strict=True):
                    center = (a + b) / 2
                    normal = np.array([-(b - a)[1], (b - a)[0]])
                    normal /= np.linalg.norm(normal)
                    for delta in (0., 1e-11, 1e-8, 1e-6, 1e-3):
                        points.extend([center + delta * normal, center - delta * normal])
    else:
        for a in np.linspace(0, 1, 17):
            for b in np.linspace(0, 1, 17):
                points.append(maf13_link(a, b))
    points = np.asarray(points)
    points = points[np.all((points >= lower) & (points <= upper), axis=1)]
    return np.unique(points, axis=0)


def java_reference(name, x, directory):
    java = next((CACHE / "jdk").rglob("java.exe"), None) if os.name == "nt" else None
    if java is None:
        java = shutil.which("java")
    if not java:
        raise RuntimeError("External Java reference runtime unavailable")
    classes = CACHE / "classes"
    jars = CACHE / "MOEAFramework-5.1/lib/*"
    input_path, output_path = directory / f"{name}_input.csv", directory / f"{name}_java.csv"
    np.savetxt(input_path, x, delimiter=",", fmt="%.17g")
    start, cpu = time.perf_counter(), time.process_time()
    if os.name != "nt":
        import resource
        usage = resource.getrusage(resource.RUSAGE_CHILDREN)
        child_before = usage.ru_utime + usage.ru_stime
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    with subprocess.Popen([str(java), "-cp", f"{classes}{os.pathsep}{jars}",
                           "org.moeaframework.problem.MaF.MaFOracle", name,
                           str(input_path), str(output_path)],
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, **flags) as process:
        stdout, stderr = process.communicate()
        if process.returncode:
            raise RuntimeError(f"Java reference failed: {stderr}")
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes
            created, exited, kernel, user = (wintypes.FILETIME() for _ in range(4))
            api = ctypes.WinDLL("kernel32", use_last_error=True)
            api.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
            if not api.GetProcessTimes(wintypes.HANDLE(int(process._handle)), ctypes.byref(created),
                                       ctypes.byref(exited), ctypes.byref(kernel), ctypes.byref(user)):
                raise OSError(ctypes.get_last_error(), "Could not measure Java child CPU")
            child_cpu = sum((v.dwHighDateTime << 32) + v.dwLowDateTime for v in (kernel, user)) / 1e7
        else:
            usage = resource.getrusage(resource.RUSAGE_CHILDREN)
            child_cpu = usage.ru_utime + usage.ru_stime - child_before
    result = np.loadtxt(output_path, delimiter=",")
    return result[:, 1:], result[:, 0].astype(bool), {
        "vector_evaluations": len(x), "wall_time": time.perf_counter() - start,
        "parent_cpu_time": time.process_time() - cpu,
        "child_cpu_time": child_cpu, "child_cpu_note": "measured kernel+user time of reference JVM"}


def numerical_trials(name, problem, anchors, directory):
    """Two DE streams and four local starts per distinct individual function."""
    indices = range(4) if name == "maf13" else range(8)
    records, candidate_rows = [], []
    bounds = list(zip(problem.xl, problem.xu, strict=True))
    starts = (problem.xl + Sobol(problem.n_var, scramble=True, seed=35012).random_base2(1) *
              (problem.xu - problem.xl))
    for objective in indices:
        for strategy, seed in [("DE", 12071), ("DE", 12072),
                               ("SLSQP", 0), ("SLSQP", 1), ("SLSQP", 2), ("SLSQP", 3)]:
            counters = {"vector_evaluations": 0, "constraint_checks": 0}
            progress = []
            wall, cpu = time.perf_counter(), time.process_time()

            def evaluate(x):
                x = np.atleast_2d(x)
                counters["vector_evaluations"] += len(x)
                f = problem.evaluate(x, return_values_of=["F"])
                value = f[:, objective].copy()
                if name == "maf9":
                    counters["constraint_checks"] += len(x)
                    value[problem.invalid_mask(x)] = np.inf
                return value

            if strategy == "DE":
                def vector_function(x):
                    return evaluate(x.T)
                def callback(intermediate_result):
                    value = float(intermediate_result.fun)
                    progress.append({"generation": len(progress) + 1,
                                     "best": value if np.isfinite(value) else None,
                                     **counters})
                result = differential_evolution(vector_function, bounds, rng=np.random.default_rng(seed),
                                                popsize=6, maxiter=100, tol=1e-9, atol=1e-10,
                                                init="sobol", polish=False, vectorized=True,
                                                updating="deferred", workers=1, callback=callback)
                # Every global candidate receives an explicitly accounted local refinement.
                before_local = dict(counters)
                refined = minimize(lambda z: evaluate(z)[0], result.x, method="SLSQP", bounds=bounds,
                                   options={"maxiter": 150, "ftol": 1e-12})
                refinement = {"success": bool(refined.success), "message": str(refined.message),
                              "before": float(result.fun),
                              "after": float(refined.fun) if np.isfinite(refined.fun) else None,
                              "evaluations": counters["vector_evaluations"] - before_local["vector_evaluations"]}
                if np.isfinite(refined.fun) and refined.fun < result.fun:
                    selected = refined.x
                else:
                    selected = result.x
            else:
                x0 = [anchors[objective], (problem.xl + problem.xu) / 2, starts[0], starts[1]][seed]
                result = minimize(lambda z: evaluate(z)[0], x0, method="SLSQP", bounds=bounds,
                                  options={"maxiter": 200, "ftol": 1e-12})
                selected, refinement = result.x, None
            finite = bool(np.isfinite(selected).all())
            counters["vector_evaluations"] += int(finite)
            full = problem.evaluate(np.atleast_2d(selected), return_values_of=["F"])[0] if finite else None
            feasible = bool(finite and np.all(selected >= problem.xl - 1e-9) and np.all(selected <= problem.xu + 1e-9)
                            and (name != "maf9" or not problem.invalid_mask(selected)[0]))
            record = {"problem": name, "objective": objective + 1, "strategy": strategy, "seed": seed,
                      "value": float(full[objective]) if full is not None else None, "feasible": feasible,
                      "solver_success": bool(result.success), "message": str(result.message),
                      "iterations": int(result.nit), "reported_nfev": int(result.nfev),
                      "reported_njev": int(getattr(result, "njev", 0)),
                      "cpu_time": time.process_time() - cpu, "wall_time": time.perf_counter() - wall,
                      **counters, "individual_function_computations": counters["vector_evaluations"] * 8,
                      "refinement": refinement, "x": selected.tolist() if finite else None,
                      "F": full.tolist() if full is not None else None,
                      "progress": progress}
            records.append(record)
            if feasible:
                candidate_rows.append((objective, selected.copy(), full.copy()))
        print(f"Anchor diagnostics {name} f{objective + 1}: six independent-start trials recorded", flush=True)
    save_json(directory / f"{name}_solver_history.json", records)
    return records, candidate_rows


def geometry(name, label, problem, x, directory):
    ledger = Ledger(8)
    payoff, g, h = ledger.evaluate(problem, x, "payoff")
    spec = decompose(payoff)
    selected, overlaps, candidates, degenerate = (), (), 0, 0
    status, error = "selected", None
    wall, cpu = time.perf_counter(), time.process_time()
    dimension = spec.dimensions.get("ceil")
    if dimension:
        points = spec.project(dimension)
        geo = build_geometry(points)
        candidates, degenerate = len(geo.subsets), len(geo.degenerate)
        try:
            selected, overlaps = select_cover(points)
        except ArithmeticError as exc:
            # Numerical failure is not a certificate of infeasibility. Preserve the
            # mathematical selector and report the actual solver status, never a fallback.
            status, error = "numerical_failure", str(exc)
        min_edge = min((np.linalg.norm(points[i] - points[j])
                        for group in selected for i, j in combinations(group, 2)), default=None)
    else:
        points, min_edge = np.empty((8, 0)), None
    singular = np.linalg.svd(payoff, compute_uv=False)
    scale = payoff.std(axis=0)
    duplicate_rows = [(i, j) for i, j in combinations(range(8), 2)
                      if np.allclose(payoff[i], payoff[j], atol=1e-10, rtol=1e-12)]
    duplicate_cols = [(i, j) for i, j in combinations(range(8), 2)
                      if np.allclose(payoff[:, i], payoff[:, j], atol=1e-10, rtol=1e-12)]
    np.savez_compressed(directory / f"{name}_{label}_payoff.npz", X=x, P=payoff, Z=spec.normalized,
                        singular=spec.singular, energy=spec.energy, basis=spec.basis, projection=points,
                        G=g, H=h, lower=payoff.min(axis=0), upper=payoff.max(axis=0), std=scale)
    return {"problem": name, "anchor_policy": label, "effective_rank": spec.effective_rank,
            "dimension": dimension, "numerical_rank": spec.rank,
            "payoff_numerical_rank": int(np.linalg.matrix_rank(payoff, tol=1e-10)),
            "condition_number": float(singular[0] / singular[-1]) if singular[-1] > 1e-12 else None,
            "singular": spec.singular.tolist(), "energy": spec.energy.tolist(),
            "candidates": candidates, "degenerate": degenerate,
            "selection_status": status, "selection_error": error,
            "n_simplices": len(selected) if status == "selected" else None,
            "groups": [list(v) for v in selected],
            "maximum_overlap": max(overlaps, default=0.) if status == "selected" else None,
            "covered": (len(set().union(*map(set, selected))) if selected else 0) if status == "selected" else None,
            "minimum_edge": min_edge, "duplicate_rows": duplicate_rows, "duplicate_columns": duplicate_cols,
            "column_min": payoff.min(axis=0).tolist(), "column_max": payoff.max(axis=0).tolist(),
            "column_std": scale.tolist(), "cpu_time": time.process_time() - cpu,
            "wall_time": time.perf_counter() - wall, "vector_evaluations": 8}


def variants(name, problem, canonical):
    result = {"canonical": canonical}
    if name == "wfg3":
        other = canonical.copy()
        width = problem.k // 7
        other[:, width:problem.k] = (problem.xu[width:problem.k] *
                                     Sobol(problem.k - width, scramble=True, seed=212).random_base2(3))
        result["equivalent_unused_positions"] = other
    elif name == "maf9":
        result["next_vertex"] = problem.vertices.copy()
        result["alternating_endpoints"] = problem.vertices[(np.arange(8) + np.arange(8) % 2) % 8]
        tangent = np.roll(problem.vertices, -1, axis=0) - problem.vertices
        tangent /= np.linalg.norm(tangent, axis=1, keepdims=True)
        result["far_dominated_line_minima"] = canonical + 100 * tangent
        result["equivalent_tangent_1e-8"] = canonical + np.arange(1, 9)[:, None] * 1e-8 * tangent
    elif name == "maf13":
        other = canonical.copy()
        other[0], other[1], other[2] = maf13_link(0., 0.), maf13_link(1., .5), maf13_link(0., 1.)
        result["equivalent_endpoints"] = other
        other = canonical.copy()
        other[0], other[1], other[2] = maf13_link(0., .25), maf13_link(.25, 0.), maf13_link(.25, 1.)
        result["equivalent_interior_shape"] = other
    elif name == "maf6":
        other = canonical.copy()
        for i in range(7):
            other[i, 7:] += .01 * i
        result["equivalent_but_dominated_distance_ties"] = other
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skip-solvers", action="store_true")
    args = parser.parse_args()
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    raw = OUT / "raw" / run_id
    raw.mkdir(parents=True)
    environment = capture()
    save_json(raw / "environment.json", environment)
    before_path = CACHE / "before/src/dse/maf.py"
    if not before_path.exists():
        baseline = json.loads((OUT / "baseline_manifest.json").read_text())["commit"]
        before_path = raw / "maf_before_validation.py"
        before_path.write_bytes(subprocess.check_output(
            ["git", "show", f"{baseline}:src/dse/maf.py"], cwd=ROOT))
    old_spec = importlib.util.spec_from_file_location("maf_before_validation", before_path)
    old = importlib.util.module_from_spec(old_spec)
    old_spec.loader.exec_module(old)
    comparison, discrepancies, datasets, fixtures = [], [], {}, {}
    for name in ("maf6", "maf8", "maf9", "maf13"):
        start_cpu, start_wall = time.process_time(), time.perf_counter()
        p = problem_for(name)
        x = cases(name, p)
        number = int(name[3:])
        ours = p.evaluate(x, return_values_of=["F"])
        reference, java_invalid, timing = java_reference(name, x, raw)
        paper = np.asarray([scalar_objectives(number, row) for row in x])
        for source, target in (("MOEA-5.1-Java", reference), ("paper-derived-scalar", paper)):
            errors = np.abs(ours - target)
            forward_bound = (64 * np.finfo(float).eps * np.maximum(1., np.linalg.norm(x, axis=1))
                             if number in {8, 9} else np.zeros(len(x)))
            passed = errors <= ATOL + forward_bound[:, None] + RTOL * np.abs(target)
            for objective in range(8):
                nonzero = np.abs(target[:, objective]) > ATOL
                relative = np.divide(errors[:, objective], np.abs(target[:, objective]),
                                     out=np.zeros(len(x)), where=nonzero)
                comparison.append({"problem": name, "reference": source, "objective": objective + 1,
                                   "n_points": len(x), "max_absolute_error": float(errors[:, objective].max()),
                                   "max_relative_error_nonzero": float(relative.max()),
                                   "near_zero_references": int((~nonzero).sum()),
                                   "atol": ATOL, "rtol": RTOL,
                                   "input_scale_atol_max": float(forward_bound.max()),
                                   "violations": int((~passed[:, objective]).sum())})
            for row, col in np.argwhere(~passed)[:20]:
                discrepancies.append({"problem": name, "kind": "objective_value", "reference": source,
                                      "row": int(row), "objective": int(col + 1), "x": json.dumps(x[row].tolist()),
                                      "observed": float(ours[row, col]), "expected": float(target[row, col])})
        if not np.isfinite(ours).all():
            raise ArithmeticError("Nonfinite valid objective values")
        invalid = p.invalid_mask(x) if name == "maf9" else np.zeros(len(x), dtype=bool)
        if name == "maf9":
            independent_invalid = paper_invalid(x)
            distance = boundary_distance(x)
            before = old.MaF(9).invalid_mask(x)
            outside_band = distance > 5e-10
            domain = {"n_points": len(x), "before_vs_paper_mismatches": int(np.count_nonzero(before != independent_invalid)),
                      "after_vs_paper_mismatches": int(np.count_nonzero(invalid != independent_invalid)),
                      "outside_5e-10_band_mismatches": int(np.count_nonzero((invalid != independent_invalid) & outside_band)),
                      "MOEA_mask_mismatches": int(np.count_nonzero(invalid != java_invalid)),
                      "MOEA_outside_2e-5_band_mismatches": int(np.count_nonzero((invalid != java_invalid) & (distance > 2e-5))),
                      "invalid_count": int(invalid.sum()), "forbidden_polygons": len(p.polygons)}
            save_json(OUT / "maf9_domain_comparison.json", domain)
            for row in np.flatnonzero(before != independent_invalid)[:24]:
                discrepancies.append({"problem": name, "kind": "corrected_open_boundary", "row": int(row),
                                      "x": json.dumps(x[row].tolist()), "before_invalid": bool(before[row]),
                                      "after_invalid": bool(invalid[row]), "paper_invalid": bool(independent_invalid[row])})
        if name == "maf6":
            literal = np.asarray([scalar_objectives(6, row, literal_paper_maf6=True) for row in x])
            discrepancies.append({"problem": name, "kind": "article_1_vs_canonical_pi",
                                  "max_absolute_difference": float(np.abs(literal - ours).max()),
                                  "status": "documented formulation discrepancy; canonical pi retained"})
        np.savez_compressed(raw / f"{name}_comparison.npz", X=x, F=ours, F_java=reference,
                            F_paper=paper, invalid=invalid, invalid_java=java_invalid)
        indices = np.unique(np.r_[np.arange(min(20, len(x))),
                                  np.linspace(0, len(x) - 1, 40, dtype=int)])
        fixtures[name] = {"X": x[indices].tolist(), "F_java": reference[indices].tolist(),
                          "invalid_paper": paper_invalid(x[indices]).tolist() if name == "maf9" else [False] * len(indices)}
        datasets[name] = {"n_points": len(x), "vector_evaluations": {"production": len(x), "paper_oracle": len(x)},
                          "MOEA": timing, "cpu_time": time.process_time() - start_cpu,
                          "wall_time": time.perf_counter() - start_wall,
                          "validity": "whole box, local Sobol, faces, vertices, lines, Pareto witnesses and forbidden-region boundaries"}
        print(f"Compared {name}: {len(x)} deterministic points against Java and equation oracle", flush=True)
    save_csv(OUT / "maf_reference_comparison.csv", comparison)
    save_csv(OUT / "maf_numerical_discrepancies.csv", discrepancies)
    save_json(ROOT / "tests/fixtures/maf_moea_5_1.json", {
        "source": "MOEAFramework 5.1", "commit": "59158b88e774dc854937db4360959fb14a6b85b6",
        "atol": ATOL, "rtol": RTOL, "points": fixtures})
    anchor_rows, geometry_rows, solver_records = [], [], []
    matrices = {}
    for name in ("wfg3", "maf6", "maf8", "maf9", "maf13"):
        p = problem_for(name)
        ledger = Ledger(8)
        x, payoff, diagnostics = anchor_decisions(name, p, ledger)
        _, lower, _ = analytic_anchors(name, p)
        java, _, _ = java_reference(name, x, raw)
        if not np.allclose(payoff, java, rtol=RTOL, atol=ATOL):
            raise ArithmeticError(f"Anchor full vectors differ from Java: {name}")
        matrices[f"{name}_X"], matrices[f"{name}_P"] = x, payoff
        trials, candidates = ([], []) if args.skip_solvers or name in {"maf6", "maf8"} else numerical_trials(name, p, x, raw)
        solver_records.extend(trials)
        for objective in range(8):
            relevant = [r for r in trials if r["objective"] == objective + 1 and r["feasible"]]
            if name == "maf13" and objective >= 4:
                relevant = [r for r in trials if r["objective"] == 4 and r["feasible"]]
            anchor_rows.append({"problem": name, "objective": objective + 1, "x": json.dumps(x[objective].tolist()),
                                "F": json.dumps(payoff[objective].tolist()), "proven_minimum": float(lower[objective]),
                                "attained": float(payoff[objective, objective]),
                                "residual": diagnostics[objective]["lower_bound_residual"],
                                "feasible": diagnostics[objective]["feasible"],
                                "certificate": diagnostics[objective]["proof"],
                                "tie_policy": diagnostics[objective]["tie_policy"],
                                "best_numerical": min((r["value"] for r in relevant), default=None),
                                "n_numerical_trials": len(relevant),
                                "payoff_vector_evaluations_total": ledger.evaluations})
        for label, decisions in variants(name, p, x).items():
            row = geometry(name, label, p, decisions, raw)
            f = p.evaluate(decisions, return_values_of=["F"])
            row["max_individual_lower_bound_residual"] = float(np.max(np.abs(f.diagonal() - lower)))
            geometry_rows.append(row)
            print(f"Geometry {name}/{label}: d={row['dimension']}, q={row['n_simplices']}, overlap={row['maximum_overlap']}", flush=True)
    np.savez_compressed(OUT / "raw/payoff_matrices.npz", **matrices)
    np.savez_compressed(OUT / "payoff_matrices.npz", **matrices)
    save_csv(OUT / "anchors_summary.csv", anchor_rows)
    save_csv(OUT / "spectral_geometry_summary.csv", [{k: json.dumps(v) if isinstance(v, (list, dict)) else v
                                                   for k, v in row.items()} for row in geometry_rows])
    save_json(raw / "geometry.json", geometry_rows)
    save_json(raw / "solver_results.json", solver_records)
    save_json(OUT / "validation_manifest.json", {
        "run_id": run_id, "baseline_commit": json.loads((OUT / "baseline_manifest.json").read_text())["commit"],
        "environment": {k: v for k, v in environment.items() if k != "interpreter"},
        "interpreter_location": ".venv (exact local path retained in ignored raw environment.json)",
        "datasets": datasets, "raw_directory": raw.relative_to(ROOT).as_posix(),
        "anchor_policy": "analytic-pareto-witness-v1", "atol": ATOL, "rtol": RTOL,
        "boundary_tolerance": 1e-10, "de_seeds": [12071, 12072],
        "de_config": {"popsize": 6, "maxiter": 100, "init": "sobol", "vectorized": True, "workers": 1},
        "solver_trials": len(solver_records),
        "solver_full_vector_queries": sum(r["vector_evaluations"] for r in solver_records),
        "solver_cpu_seconds": sum(r["cpu_time"] for r in solver_records),
        "final_campaign_executed": False,
        "final_directory_empty": not any((ROOT / "results/final").iterdir()),
        "independence": "equation oracle written from article; MOEA explicitly references PlatEMO and is not counted as a second independent mathematical definition"})
    for path in OUT.glob("*.json"):
        shutil.copy2(path, raw / path.name)
    for path in OUT.glob("*.csv"):
        shutil.copy2(path, raw / path.name)
    print("Audit outputs:", OUT, flush=True)


if __name__ == "__main__":
    main()
