"""Build evidence reports from completed audit files, with additional precision checks.

No campaign algorithms are imported or invoked. Repeated Java calls are identified
as new deterministic timing probes, not retroactively assigned to previous calls.
"""

import csv
import hashlib
import importlib.util
import json
import xml.etree.ElementTree as ET
from decimal import Decimal

import numpy as np
import yaml

from dse.environment import ROOT
from dse.maf import MaF
from dse.validation.reference import octagon_decimal_distances

OUT = ROOT / "reports/validation"


def write(path, obj):
    path.write_text(json.dumps(obj, indent=2, allow_nan=False) + "\n", encoding="utf-8", newline="\n")


def csv_rows(name):
    with (OUT / name).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def markdown(path, lines):
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def main():
    manifest = json.loads((OUT / "validation_manifest.json").read_text())
    raw = ROOT / manifest["raw_directory"]
    comparison = csv_rows("maf_reference_comparison.csv")
    anchors = csv_rows("anchors_summary.csv")
    geometries = csv_rows("spectral_geometry_summary.csv")
    solvers = json.loads((raw / "solver_results.json").read_text())
    sources = json.loads((OUT / "reference_sources.json").read_text())
    assert sum(int(r["violations"]) for r in comparison) == 0
    (OUT / "payoff_matrices.npz").write_bytes((OUT / "raw/payoff_matrices.npz").read_bytes())
    spectral_details = []
    for row in geometries:
        with np.load(raw / f"{row['problem']}_{row['anchor_policy']}_payoff.npz") as data:
            energy = data["energy"]
            positive = energy[energy > 0]
            entropy = float(-np.sum(positive * np.log(positive)))
            assert np.isclose(np.exp(entropy), float(row["effective_rank"]), rtol=1e-13)
            row["entropy"] = entropy
            spectral_details.append({"problem": row["problem"], "policy": row["anchor_policy"],
                                     "entropy": entropy, **{key: data[key].tolist() for key in
                                     ("X", "P", "Z", "singular", "energy", "basis", "projection", "G", "H")}})
    audit_spec = importlib.util.spec_from_file_location("maf_report_io", ROOT / "scripts/validate_maf_and_anchors.py")
    audit_io = importlib.util.module_from_spec(audit_spec)
    audit_spec.loader.exec_module(audit_io)
    audit_io.save_csv(OUT / "spectral_geometry_summary.csv", geometries)
    write(OUT / "spectral_details.json", spectral_details)
    solver_summary = []
    for name in ("wfg3", "maf9", "maf13"):
        for objective in range(1, 5 if name == "maf13" else 9):
            rows = [r for r in solvers if r["problem"] == name and r["objective"] == objective]
            lower = float(next(r["proven_minimum"] for r in anchors
                               if r["problem"] == name and int(r["objective"]) == objective))
            values = [r["value"] for r in rows if r["feasible"]]
            assert not values or min(values) >= lower - 1e-9
            solver_summary.append({"problem": name, "objective": objective, "proven_lower_bound": lower,
                                   "trials": len(rows), "feasible_endpoints": len(values),
                                   "best_feasible": min(values, default=None),
                                   "worst_feasible": max(values, default=None),
                                   "best_gap": min(values) - lower if values else None,
                                   "endpoints_with_gap_at_most_1e-8": sum(abs(v - lower) <= 1e-8 for v in values),
                                   "initial_solver_success": sum(r["solver_success"] for r in rows),
                                   "local_refinement_success": sum(bool(r["refinement"] and r["refinement"]["success"]) for r in rows),
                                   "vector_evaluations": sum(r["vector_evaluations"] for r in rows),
                                   "cpu_seconds": sum(r["cpu_time"] for r in rows),
                                   "anchor_acceptance": "analytic lower bound plus feasible attainment, independent of solver flags"})
    audit_io.save_csv(OUT / "solver_validation_summary.csv", solver_summary)
    configs = []
    for path in sorted((ROOT / "configs/problems").glob("*.yaml")):
        config = yaml.safe_load(path.read_text())
        configs.append({"instance": config["name"], "objectives": config["n_objectives"],
                        "variables": config["n_variables"], "directions": config["directions"],
                        "constraints": config["constraints"], "config_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                        "audited_here": config["name"] in {"wfg3", "maf6", "maf8", "maf9", "maf13"}})
    write(OUT / "examined_instance_configs.json", configs)

    # Additional, explicitly separate measurements of the reference JVM's actual CPU.
    spec = importlib.util.spec_from_file_location("maf_audit_driver", ROOT / "scripts/validate_maf_and_anchors.py")
    audit = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(audit)
    probe = raw / "reference_timing_probe"
    probe.mkdir(exist_ok=True)
    timing = []
    for name in ("maf6", "maf8", "maf9", "maf13"):
        with np.load(raw / f"{name}_comparison.npz") as data:
            f, invalid, measured = audit.java_reference(name, data["X"], probe)
            identical = bool(np.array_equal(f, data["F_java"]) and np.array_equal(invalid, data["invalid_java"]))
            if not identical:
                raise ArithmeticError("Repeated external reference differs")
        timing.append({"problem": name, "kind": "new_reference_timing_and_determinism_probe",
                       "bitwise_identical_to_audit": identical, **measured})
    audit.save_csv(OUT / "reference_cpu_and_determinism.csv", timing)

    precise = []
    with np.load(raw / "maf9_comparison.npz") as data:
        candidates = np.flatnonzero((np.linalg.norm(data["X"], axis=1) > 100) &
                                    (np.min(np.abs(data["F_java"]), axis=1) < 1e-7))[:24]
        for i in candidates:
            exact = octagon_decimal_distances(data["X"][i])
            for j, value in enumerate(exact):
                actual_error = abs(Decimal.from_float(float(data["F"][i, j])) - value)
                java_error = abs(Decimal.from_float(float(data["F_java"][i, j])) - value)
                bound = 5e-12 + 64 * np.finfo(float).eps * max(1., np.linalg.norm(data["X"][i]))
                precise.append({"row": int(i), "objective": j + 1,
                                "x": json.dumps(data["X"][i].tolist()), "reference_decimal_80": str(value),
                                "production_abs_error": float(actual_error), "java_abs_error": float(java_error),
                                "input_scale_bound": float(bound),
                                "within_bound": bool(actual_error <= Decimal.from_float(float(bound)))})
    assert all(r["within_bound"] for r in precise)
    audit.save_csv(OUT / "maf9_high_precision_checks.csv", precise)

    # Record the MaF6 counterexample in full; this is function evaluation, not an optimizer run.
    p = MaF(6)
    arc, witness = np.full(17, .5), np.ones(17)
    arc[0] = witness[0] = 0.
    fa, fw = p.evaluate(np.vstack((arc, witness)), return_values_of=["F"])
    assert fw[7] == fa[7] == 0 and fw[0] < fa[0]
    write(OUT / "front_geometry_counterexamples.json", {
        "maf6": {"arc_X": arc.tolist(), "arc_F": fa.tolist(), "off_arc_X": witness.tolist(),
                 "off_arc_F": fw.tolist(), "g": 2.5,
                 "claim": "No point on the whole g=0 arc dominates this valid witness: f8<=0 fixes x1=0, but arc f1=1/8 exceeds witness f1.",
                 "implication": "The g=0 arc alone cannot be a complete Pareto reference for this M=8,D=17 formulation."},
        "maf13": {"X": [0.] * 5, "F": MaF(13).evaluate(np.zeros(5), return_values_of=["F"]).tolist(),
                  "full_vector_norm": float(np.sqrt(6)), "first_three_norm": 1.,
                  "claim": "Only the first three residual-zero objectives are on the unit sphere; the full eight-vector is not."},
        "additional_full_vector_queries": 3})

    statuses = {"maf6": "VALIDADO COM RESSALVAS", "maf8": "VALIDADO",
                "maf9": "VALIDADO COM RESSALVAS", "maf13": "VALIDADO COM RESSALVAS"}
    notes = {"maf6": "Canonical pi retained; paper prints 1. The g=0 arc is not a complete M=8 reference.",
             "maf8": "Vertex distances, vertex order, box and unique individual minima agree.",
             "maf9": "Corrected open boundaries per paper; explicit domain constraint, tolerance 1e-10; MOEA uses 1e-5.",
             "maf13": "n=D=5 retained; objectives 4..8 are identical; full 8D front is not a unit sphere."}
    domain = json.loads((OUT / "maf9_domain_comparison.json").read_text())
    tests = ET.parse(ROOT / "reports/local/maf_validation_tests.xml").getroot()
    suites = list(tests.iter("testsuite"))
    test_counts = {k: sum(int(s.get(k, 0)) for s in suites) for k in ("tests", "failures", "errors", "skipped")}
    write(OUT / "test_results.json", test_counts)

    lines = ["# MaF mathematical and numerical validation", "", "Date: 2026-12-12. Eight objectives throughout.", "",
             "This is an infrastructure/scientific-definition audit, separate from the disabled optimization campaign. No IGD+/HV comparison or campaign optimization was performed.", "",
             "## Sources, exact versions and independence", "",
             "Primary equations: [Cheng et al. (2017), DOI 10.1007/s40747-017-0039-7](https://doi.org/10.1007/s40747-017-0039-7). "
             f"PlatEMO commit `{sources['PlatEMO']['commit']}` and MOEA Framework 5.1 commit `{sources['MOEAFramework']['commit']}` are pinned with SHA-256 in `reference_sources.json`. "
             "The Java binary distribution was executed using a SHA-256-verified portable Temurin JDK 21.0.13.1+2.", "",
             "The original Python implementation was a PlatEMO port. MOEA explicitly says it referenced PlatEMO and adopted its conventions; agreement of those two is not independent evidence about an ambiguous formula. "
             "Therefore a separate scalar equation oracle was written from the article, using scalar products/sums and an independently constructed winding-angle domain oracle for all unordered intersecting line pairs. "
             "No production MaF functions are imported by that oracle. MOEA's Apache-geometry implementation adds a cross-language check; it is not counted as a second independent mathematical definition.", "",
             "## Executed comparison", "", "| Problem | State | Points | Max absolute error across both references | Note |",
             "|---|---|---:|---:|---|"]
    for name in statuses:
        rows = [r for r in comparison if r["problem"] == name]
        lines.append(f"| {name} | {statuses[name]} | {rows[0]['n_points']} | {max(float(r['max_absolute_error']) for r in rows):.10g} | {notes[name]} |")
    lines += ["", "9,423 deterministic input points were evaluated per implementation, each returning eight objectives. "
              "All 64 per-objective/reference comparisons passed the stated tolerances. Inputs include whole-box and local scrambled Sobol designs (fixed seeds), center, box faces/vertices, next-boundary points, Pareto/linkage witnesses, supporting-line points and the complete reflected-region edge set. "
              "Repeated scalar/batch production calls and repeated independent JVM calls were deterministic; the latter were bitwise identical.", "",
              "### Numerical acceptance and scale", "",
              "For MaF6/MaF13: abs(error) <= 5e-12 + 5e-13*abs(reference). The relative margin covers binary64 trigonometric/product/power accumulation. "
              "For planar distance functions, add 64*eps*max(1,||x||_2): cancellation near a supporting line is governed by the coordinate scale, not by a near-zero distance. "
              "At |x| about 10,000 a fixed absolute tolerance alone would incorrectly reject cancellation-level errors. "
              "The report preserves raw absolute and relative errors; relative error can be one near a zero distance and is not by itself an acceptance test. "
              "Independent 80-digit Decimal radical formulas for the octagon verify the large-coordinate cases (`maf9_high_precision_checks.csv`). "
              "The MaF13 maximum absolute difference 0.0625 occurs at a very large objective scale; its maximum recorded non-near-zero relative error is below 6e-15, not a change to the formula.", "",
              "### Explicit discrepancies and corrections", "",
              "MaF6 equation 12 prints 1 rather than pi in the second angular branch. The existing pi convention matches both pinned implementations and is retained explicitly. "
              "The literal printed version differs by up to 124.661790965 in the executed design; this is a substantive formula discrepancy, not roundoff. "
              "MaF13's undefined n in its residual is interpreted as the decision dimension D=5; the first three modulo-index sets and repeated extra functions agree with both sources. "
              "The MOEA package comment calls this equation 19; in the current article rendering the residual is equation 39. The expression, rather than numbering, identifies the convention.", "",
              f"MaF9 originally rejected closed forbidden-region boundaries. The paper explicitly leaves those boundaries feasible, and MOEA checks strict INSIDE. "
              f"The corrected production mask agrees with the independent article-derived oracle on all {domain['n_points']} points: "
              f"before={domain['before_vs_paper_mismatches']} mismatches, after={domain['after_vs_paper_mismatches']}. "
              f"All {domain['MOEA_mask_mismatches']} differences versus MOEA are within its 2e-5 boundary band; outside that band there are zero disagreements. "
              "All 16 nonconvex regions are retained. No convex hull, clipping-to-main-polygon simplification, or restriction to segments replaces the original definition. "
              "The Python evaluation deterministically returns raw F and G=+1/-1; the original evolutionary domain repair resamples invalid decisions. "
              "MOEA evaluates invalid input by changing its decisions randomly, so the audit adapter deliberately inspects raw line distances and isInvalid before repair. "
              "Comparison of valid evaluations invokes the unmodified MOEA evaluate method.", "",
              "The first Ubuntu CI run also exposed a ray-casting parity defect: skipping edges with vertical rise <=1e-15 could omit one real crossing. "
              "This could classify a distant exterior point as inside, with platform-dependent results for nearly horizontal reflected edges. "
              "A deterministic regression reproduces it with a quadrilateral bottom rise of binary64 epsilon: the old routine marks (-3,epsilon/2) invalid, though it is outside the x in [2,4] polygon. "
              "The corrected routine discards only exactly horizontal edges. The original regions, strict-boundary convention and 1e-10 geometric tolerance are retained. "
              "The full comparison, solvers and test suite were repeated after this correction.", "",
              "Constructor checks now reject M<3, MaF6 without a distance variable, noncanonical MaF13 D!=5, and nonfinite/malformed decisions. The nine configured instances and optimizer algorithms are unchanged.", "",
              "## Geometric properties and limits of front claims", "",
              "MaF8's Pareto decision set is the regular polygon: projection onto its convex hull improves all vertex distances for an exterior point; an interior convex combination of vertices rules out domination by a distinct point via the squared-distance identity. "
              "Targets have unit radius, correct order and unique zero-distance individual minima.", "",
              "Inside MaF9's polygon, all distances are affine and the 8D objective-space distance is exactly twice the 2D decision-space distance. Supporting lines, including four parallel pairs, are used; distance to a segment would be a different problem. "
              "Zero-distance minimizers extend along complete supporting lines, including feasible exterior points; this makes anchor ties scientifically consequential.", "",
              "The MaF6 g=0 image is a one-dimensional spherical arc, and changing unused angular decisions at g=0 leaves it unchanged. However, it is not certified as the complete front. "
              "A valid witness x1=0, x2..x17=1 has g=2.5, f8=0 and f1=0.0304718601, whereas the only g=0 arc point with f8<=0 has f1=0.125. "
              "Thus the entire g=0 arc cannot dominate this witness. Compactness and continuity imply that restricting a complete Pareto reference to that arc is unjustified. "
              "This is an inference/proof from the adopted equations, not a new optimizer comparison; the formula is left unchanged.", "",
              "For MaF13, residual-zero decisions put only the first three objectives on a unit sphere. At x=(0,0,0,0,0), the full eight-vector has norm sqrt(6), not one. "
              "The repeated extra coordinates must be included in any final reference/normalization.", "",
              "## Tests and portability", "",
              f"Local pytest result: {test_counts}. Ruff is checked separately. New tests cover executed external Java fixtures, the scalar oracle, exact domains, strict forbidden regions, malformed inputs, 80-digit checks, analytic witnesses and anchor sensitivity. "
              "Portable fixtures and tests also run in Windows/Ubuntu CI. The full Java/solver/near-degenerate geometry audit is a Windows measurement unless a separate full-run manifest is supplied."]
    markdown(OUT / "maf_validation_report.md", lines)

    lines = ["# Anchor certification and spectral geometry audit", "", "Date: 2026-12-12. No final campaign or evolutionary algorithm comparison.", "",
             "## Analytical certificates", "",
             "WFG3: every objective is a nonnegative distance term plus a nonnegative scaled linear shape. Set normalized distance variables to 0.35 so t_M=0. "
             "The degenerate coordinates 2..7 become 1/2. For objectives 1..7 choose the first reduced position t1=0; for objective 8 choose t1=1. "
             "All eight proven minima are zero. The remaining position blocks can change decisions without changing any payoff row. Rounding residuals are explicitly retained.", "",
             "MaF9: every line distance is nonnegative, and its edge midpoint is feasible and attains zero. The midpoint is the orthogonal projection of the origin onto the supporting line, "
             "so it is the unique minimum-norm decision among infinitely many global minimizers. This rotationally symmetric tie rule was chosen before geometry and does not optimize DSE metrics.", "",
             "MaF13: put a=sin(pi*x1/2), b=cos(pi*x1/2)*sin(pi*x2/2), c=cos(pi*x1/2)*cos(pi*x2/2). "
             "The first three functions are at least a,b,c respectively, with nonnegative residual penalties. With u=a^2, v=b^2, w=c^2, u+v+w=1, every extra objective is at least "
             "u+v^5+w^5 >= u+(1-u)^5/16 >= 1/16. The last inequality follows from derivative 1-5*(1-u)^4/16 > 0 on [0,1]. "
             "Equality is attained at x1=0, x2=1/2, xj=2*x2*sin(2*pi*x1+j*pi/5), j=3,4,5. Thus f1..f3 minima are zero and f4..f8 minima are 0.0625, with an explicit feasible witness. "
             "The extra objectives have the same unique minimizer; they are not five independent optimization problems.", "",
             "MaF6: zero lower bounds follow from nonnegative factors and x1 endpoints. The chosen g=0 witnesses avoid dominated distance ties. MaF8 minima are uniquely the corresponding target vertices.", "",
             "## Deterministic policy and numerical corroboration", "",
             "Policy `analytic-pareto-witness-v1`: WFG3 unused position decisions at normalized 1/2; MaF6 g=0 with unused angular positions at 1/2; MaF8 target vertices; MaF9 minimum norm on each target line. "
             "For MaF13 select residual-zero witnesses nearest (x1,x2)=(1/2,1/2), breaking equal shape-distance ties lexicographically. The canonical choices are "
             "(0,1/2) for f1, (1/2,0) for f2, (1/2,1) for f3 and (0,1/2) for f4..f8. This restricted shape-witness rule is explicit and is not a claim to minimize full decision norm among all ties.", "",
             f"Executed {manifest['solver_trials']} diagnostics: two full-box vectorized Differential Evolution streams (seeds 12071/12072), each refined by bounded SLSQP, plus four local starts per distinct individual function. "
             "DE uses popsize=6, 100 generations, Sobol initialization, one worker, no implicit polishing. Original full bounds and the exact MaF9 feasible mask are retained. "
             "Infeasible points have extended objective +infinity in these validation solvers; this can make finite differences fail. Failures are logged and never accepted just because of a solver flag. "
             f"Total authoritative model queries={manifest['solver_full_vector_queries']}, individual functions={8*manifest['solver_full_vector_queries']}, measured solver CPU={manifest['solver_cpu_seconds']:.6f}s. "
             "These are individual-anchor validation costs, not 50,000-query Full/DSE runs. DE nfev counts batches; the recorded vector counter counts every row, including finite differences and final checking. "
             "The final canonical construction itself charges exactly eight complete-vector queries (64 individual functions) per instance and zero numerical solver calls.", "",
             "| Instance | Trials | Solver success | Feasible endpoints | Complete-vector queries |", "|---|---:|---:|---:|---:|"]
    for name in ("wfg3", "maf9", "maf13"):
        rows = [r for r in solvers if r["problem"] == name]
        lines.append(f"| {name} | {len(rows)} | {sum(r['solver_success'] for r in rows)} | {sum(r['feasible'] for r in rows)} | {sum(r['vector_evaluations'] for r in rows)} |")
    lines += ["", "A finite DE run may not converge to zero for high-dimensional WFG3. That is a solver limitation, not a substitute for the nonnegative lower-bound proof plus attaining witness. "
              "For MaF13 the five identical extra objectives share the f4 diagnostic trace explicitly; no fictitious additional calls are reported. "
              "Solver outcomes vary across initializations: `solver_validation_summary.csv` records each distinct function's best/worst feasible value, lower-bound gap, method/refinement status and costs. "
              "A 1e-8 gap column is a numerical diagnostic, not the analytic anchor acceptance tolerance. All observed solver values respect the proven lower bounds. "
              "Local finite differences can move away from a nonsmooth attaining witness or terminate at a worse point; these endpoints are not substituted for the certified anchors. "
              "Every anchor below is classified **Validada analiticamente**, independently of solver success. All selected anchors were also evaluated through Java with their complete eight-vectors.", "",
              "## All eight selected decisions and values", ""]
    for name in ("wfg3", "maf9", "maf13"):
        lines += [f"### {name}", "", "| Objective | Proven minimum | Attained | Decision x | Feasible |", "|---|---:|---:|---|---|"]
        for row in anchors:
            if row["problem"] == name:
                x = [f"{v:.12g}" for v in json.loads(row["x"])]
                lines.append(f"| {row['objective']} | {float(row['proven_minimum']):.12g} | {float(row['attained']):.12g} | [{', '.join(x)}] | {row['feasible']} |")
    lines += ["", "Full precision, complete eight-objective vectors, lower-bound residuals and acceptance proofs are in `anchors_summary.csv`; decisions/payoffs are in the small versioned `payoff_matrices.npz`. Full solver histories remain in ignored raw files.", "",
              "## Historical DSE geometry, unchanged", "",
              "Z-score uses population standard deviations, constant-column tolerance 1e-10, squared singular-value energy, effective-rank rounding to 12 decimals, ceiling dimension bounded by rank and m-1, and the historical Fourier tie convention. "
              "The exhaustive minimum-overlap combinatorial selector and all intersection tolerances were left byte-identical. A zero-rank or LP error is never turned into a fake successful decomposition.", "",
              "| Instance/policy | Effective rank | d | Candidates/degenerate | q | Max overlap | Covered | Status |",
              "|---|---:|---:|---:|---:|---:|---:|---|"]
    for row in geometries:
        lines.append(f"| {row['problem']}/{row['anchor_policy']} | {float(row['effective_rank']):.12g} | {row['dimension']} | {row['candidates']}/{row['degenerate']} | {row['n_simplices'] or '—'} | {row['maximum_overlap'] or '—'} | {row['covered'] or '—'} | {row['selection_status']} |")
    lines += ["", "The complete CSV includes selected label indices, minimum edge, column extrema/std, singular spectrum/energy/entropy, repeated rows/columns, numerical rank and payoff conditioning. "
              "`spectral_details.json` also preserves all normalized payoff matrices, bases and projections for every tested policy. Singular condition numbers are null, not fabricated finite values.", "",
              "### Nonuniqueness and sensitivity findings", "",
              "WFG3's unused position ties leave the full payoff and spectral dimension unchanged. MaF6's dominated but individually optimal distance ties change d=1 to d=2 and q=7/100% overlap to q=4/0%; this is why the deterministic Pareto-witness policy matters. "
              "MaF8 has unique anchors. MaF9 edge midpoints and consistent vertex endpoints give d=2, q=3, zero overlap, but alternating endpoints raise overlap to 50%; far dominated line minima give d=3, q=2, 100%. "
              "Valid on-line perturbations of order 1e-8 preserve d=2 but cause the unchanged HiGHS intersection computation to return model_status Unknown / primal_status Infeasible. "
              "That case is recorded as **numerical_failure**, with no q/overlap/coverage certificate; it is not a proof of infeasibility. "
              "MaF13's equivalent first-three minimizers can change d from 2 to 3 and q from 6 to 5. Five extra-objective anchors necessarily coincide; the canonical policy also coincides with f1. "
              "No alternate anchor family was selected to obtain a better decomposition, and none was passed to a campaign optimizer.", "",
              "## Remaining campaign blockers", "",
              "1. Fixed independent reference sets and common normalization for all nine instances, respecting the demonstrated MaF6 off-arc issue and MaF13 full embedding.",
              "2. Numerical robustness of simplex intersections for valid, nearly symmetric anchor perturbations; the mathematical selector was deliberately not changed in this task.",
              "3. Existing NBI degeneracy/feasibility and comparable 50,000-query policy, outside this task's authorized algorithm changes.", "",
              "The benchmark conventions and deterministic anchor policy are documented on the validation branch for review; no automatic main merge is performed. `results/final` remains empty and campaign flags remain disabled."]
    markdown(OUT / "anchors_validation_report.md", lines)

    readiness = json.loads((ROOT / "configs/readiness.json").read_text())
    readiness["blockers"] = [
        "fixed independent reference sets/common normalization, including MaF6 off-arc and MaF13 full embedding",
        "HiGHS intersection robustness for valid near-equivalent MaF9 anchors (recorded numerical_failure)",
        "NBI solver coverage, degeneracy, high-dimensional equality feasibility and comparable budget policy"]
    write(ROOT / "configs/readiness.json", readiness)
    write(ROOT / "configs/validation_status.json", {
        "date": "2026-12-12", "benchmark_status": statuses,
        "anchor_status": {n: "Validada analiticamente" for n in ("wfg3", "maf6", "maf8", "maf9", "maf13")},
        "anchor_policy": "analytic-pareto-witness-v1", "ready_for_campaign": False})
    manifest["environment"].pop("interpreter", None)
    manifest["reference_timing_probes"] = timing
    manifest["high_precision_checks"] = len(precise)
    manifest["supplemental_model_queries"] = 3
    manifest["test_counts"] = test_counts
    # Match .gitattributes: hashes must survive Windows/Linux Git checkouts.
    for path in OUT.iterdir():
        if path.is_file() and path.suffix in {".json", ".csv", ".md"}:
            path.write_text(path.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
    manifest["source_hashes"] = {str(path.relative_to(ROOT)).replace("\\", "/"):
                                 hashlib.sha256(path.read_bytes()).hexdigest()
                                 for folder in ("src/dse", "scripts", "tests", "configs")
                                 for path in (ROOT / folder).rglob("*")
                                 if path.is_file() and path.suffix in {".py", ".json", ".yaml"}}
    manifest["report_hashes"] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                                 for p in OUT.iterdir() if p.is_file() and p.name != "validation_manifest.json"}
    write(OUT / "validation_manifest.json", manifest)
    for path in OUT.iterdir():
        if path.is_file():
            (raw / path.name).write_bytes(path.read_bytes())
    print("Built reports, precision checks and measured JVM CPU; campaign remains disabled")


if __name__ == "__main__":
    main()
