"""Write the authorized protocol and independent per-instance specifications."""

import csv
import hashlib
import json
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[1]


def write_yaml(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(obj, sort_keys=False, allow_unicode=True), encoding="utf-8")


def main():
    configurations = ROOT / "configs"
    for folder in ("tests/unit", "tests/integration", "tests/regression", "data/processed",
                   "data/references", "results/pilot", "results/final", "results/historical",
                   "manuscript/figures", "manuscript/tables", "manuscript/notes", "reports/local"):
        (ROOT / folder).mkdir(parents=True, exist_ok=True)
    old = ROOT / "archive/legacy/recovered/simplexo_espectral"
    used_seeds = set()
    for path in old.rglob("*.csv"):
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            if not reader.fieldnames:
                continue
            seed_columns = [c for c in reader.fieldnames if "seed" in c.lower()]
            if seed_columns:
                for row in reader:
                    for col in seed_columns:
                        try:
                            used_seeds.add(int(row[col]))
                        except (ValueError, TypeError):
                            pass
    old_config = yaml.safe_load((old / "experiment_config.yaml").read_text())
    used_seeds.update(old_config["pilot_seeds"] + old_config["final_seeds"])
    rng = np.random.default_rng(20261202)
    fresh = []
    while len(fresh) < 30:
        candidate = int(rng.integers(1_000_000, 2_000_000_000))
        if candidate not in used_seeds and candidate not in fresh:
            fresh.append(candidate)
    protocol = dict(schema=1, campaign_enabled=False, n_objectives=8, budget_total=50000,
                    unit="one complete eight-objective vector query", new_seeds=fresh,
                    seed_generation="numpy.default_rng(20261202), integers [1000000,2000000000)",
                    seed_audit="all seed-named CSV columns and historical configuration",
                    historical_seed_count=len(used_seeds), conditions=["Full", "DSE"],
                    algorithms=["NSGA-II", "NSGA-III", "MOEA/D", "NBI"],
                    ablations=False, workers_default=1, workers_maximum=2,
                    fresh_decomposition_per_run=True, references_outside_run_budget=True)
    write_yaml(configurations / "experiment.yaml", protocol)
    (ROOT / "reports/local/seed_audit.json").write_text(json.dumps({
        "historical_seeds": sorted(used_seeds), "new_seeds": fresh,
        "disjoint": not bool(set(fresh) & used_seeds)}, indent=2))
    write_yaml(configurations / "algorithms.yaml", {
        "NSGA-II": {"population": 48, "status": "infrastructure_validation"},
        "NSGA-III": {"population": 48, "reference_directions": "energy", "status": "infrastructure_validation"},
        "MOEA/D": {"population": 48, "decomposition": "Tchebicheff", "conditions": ["Full", "DSE"],
                   "status": "infrastructure_validation"},
        "NBI": {"direction": "Das-Dennis quasi-normal -Phi*ones", "partitions": 1,
                "status": "implemented_pending_campaign_validation"},
        "MOLA": {"enabled": False, "status": "not_implemented", "source":
                 "https://www.mathworks.com/matlabcentral/fileexchange/99689-multi-objective-lichtenberg-algorithm-mola"}})
    specifications = [("dtlz2", 17, 0., 1.), ("dtlz5", 17, 0., 1.),
                      ("dtlz6", 17, 0., 1.), ("wfg3", 24, 0., None),
                      ("maf6", 17, 0., 1.), ("maf8", 2, -10000., 10000.),
                      ("maf9", 2, -10000., 10000.), ("maf13", 5, None, None),
                      ("turning", 3, -2**.75, 2**.75)]
    for name, dimension, low, high in specifications:
        lower = [low] * dimension if low is not None else [0., 0., -2., -2., -2.]
        upper = [high] * dimension if high is not None else (
            list(map(float, range(2, 2 * dimension + 1, 2))) if name == "wfg3" else
            [1., 1., 2., 2., 2.])
        spec = dict(name=name, n_objectives=8, n_variables=dimension, lower_bounds=lower,
                    upper_bounds=upper, directions=["min"] * 8,
                    constraints="none", reference_file=f"data/references/{name}.npz",
                    reference_status="not_frozen_for_final_campaign")
        if name == "turning":
            spec.update(directions=["max", "max", "min", "min", "min", "min", "max", "max"],
                        labels=["T", "MTTF", "WR", "Ra", "Rt", "Kp", "ROI", "OEE"],
                        constraints="sum(coded_x**2) <= 2**1.5",
                        data_file="data/raw/turning_ccd.csv", model="historical quadratic OLS, 19 CCD observations",
                        distribution_status="local_only_not_cleared")
        if name == "wfg3":
            spec["k"] = 14
        if name == "maf9":
            spec["constraints"] = "exclude original MaF9 invalid polygons outside the regular polygon"
        write_yaml(configurations / f"problems/{name}.yaml", spec)
    write_yaml(configurations / "benchmarks.yaml", {
        "instances": [n for n, *_ in specifications], "objectives": 8,
        "other_problems_allowed": False, "dimensions_status": "explicit preparation defaults; see per-instance files"})
    write_yaml(configurations / "metrics.yaml", {
        "primary": ["igd_plus", "hypervolume"], "diagnostics": ["spacing", "gain_entropy"],
        "normalization": "fixed ideal/nadir per instance, shared by all runs",
        "hypervolume": {"estimator": "exact:moocore", "reference": [1.1] * 8},
        "gain_entropy": {"zero_total_gain": 0, "coincident_extremes_gain": 0},
        "topsis": {"problems": ["turning"], "weights": [1 / 8] * 8,
                   "normalization": "fixed utopia/nadir range; no run-dependent vector norm"}})
    smoke = dict(schema=1, mode="smoke", problem="dtlz2", algorithm="NSGA-II",
                 condition="Full", seed=2026120201, budget=96, population=12)
    write_yaml(configurations / "smoke_test.yaml", smoke)
    write_yaml(configurations / "smoke_dse.yaml", dict(smoke, problem="turning", condition="DSE", budget=104))
    for algorithm in ("NSGA-III", "MOEA/D"):
        write_yaml(configurations / f"smoke_{algorithm.lower().replace('/', '').replace('-', '')}.yaml",
                   dict(smoke, algorithm=algorithm, budget=95))
    write_yaml(configurations / "smoke_nbi.yaml", dict(smoke, algorithm="NBI", budget=500,
                                                       nbi_partitions=1, nbi_maxiter=8))
    readiness = {"ready": False, "blockers": [
        "independent MaF6/8/9/13 numerical validation and MaF9 invalid-domain agreement",
        "certified/robust payoff anchors for WFG3, MaF9 and MaF13",
        "fixed independent reference sets and common normalization for every instance",
        "NBI solver coverage, degeneracy, high-dimensional equality feasibility and comparable budget policy"],
        "not_a_blocker": ["MOLA is conditional and excluded", "license selection affects redistribution only",
                          "industrial data are local; distribution clearance affects remote reproduction only"]}
    (configurations / "readiness.json").write_text(json.dumps(readiness, indent=2) + "\n")
    # Only smoke references: canonical DTLZ2 plus a preserved independent historical turning reference.
    refdir = ROOT / "data/references"
    dirs = rng.dirichlet(np.ones(8), size=256)
    front = dirs / np.linalg.norm(dirs, axis=1, keepdims=True)
    np.savez_compressed(refdir / "dtlz2.npz", F=front, ideal=np.zeros(8), nadir=np.ones(8))
    candidates = list((old / "results/desc_final/reference_sets").glob("*turning*.npz"))
    if candidates:
        (refdir / "turning.npz").write_bytes(candidates[0].read_bytes())
    (refdir / "manifest.json").write_text(json.dumps({
        p.name: {"sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
                 "use": "smoke_only_not_final", "origin": "historical independent reference" if p.stem == "turning"
                 else "analytic DTLZ2 sphere, fixed preparation RNG"}
        for p in refdir.glob("*.npz")}, indent=2))
    print(f"Prepared nine instances, four mandatory optimizers, {len(fresh)} disjoint fresh seeds")


if __name__ == "__main__":
    main()
