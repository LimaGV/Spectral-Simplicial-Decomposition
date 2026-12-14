"""Independent mathematical reference preparation, freezing and exact artifact import."""

import argparse
import json
import os
import shutil
from time import perf_counter, process_time

for _name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[_name] = "1"

import numpy as np  # noqa: E402
import yaml  # noqa: E402
from moocore import igd_plus, is_nondominated  # noqa: E402
from scipy.spatial import cKDTree  # noqa: E402

from dse.budget import Ledger  # noqa: E402
from dse.checkpoint import atomic_json  # noqa: E402
from dse.environment import ROOT  # noqa: E402
from dse.metrics import normalize  # noqa: E402
from dse.problems import make_problem  # noqa: E402
from dse.reference_sampling import EMPIRICAL, SEED, analytic_sample, collapsed_sample, exact_reference_endpoints, maf6_off_arc_stratum  # noqa: E402
from dse.reference_store import DEFAULT_REFERENCE_STORE, PUBLIC, SYNTHETIC_NAMES, activate, freeze, sha256  # noqa: E402

OUT = ROOT / "reports/validation/references_and_metrics"
DRAFT = OUT / "raw/preparation"


def spec(name):
    return yaml.safe_load((ROOT / f"configs/problems/{name}.yaml").read_text())


def unique_feasible(x, f):
    _, indices = np.unique(f, axis=0, return_index=True)
    indices = np.sort(indices)
    nd = is_nondominated(f[indices], keep_weakly=False)
    indices = indices[nd]
    return None if x is None else x[indices], f[indices]


def thinning(f, size, seed):
    # Preserve all empirical component extremes and sample the remaining points.
    mandatory = np.unique(np.r_[np.argmin(f, axis=0), np.argmax(f, axis=0)])
    rng = np.random.default_rng(seed)
    other = np.setdiff1d(np.arange(len(f)), mandatory)
    chosen = rng.permutation(other)[:max(0, min(size, len(f)) - len(mandatory))]
    return np.r_[mandatory, chosen]


def counterexample(name, problem, ledger):
    x = np.ones(problem.n_var)
    if name == "wfg3":
        x *= problem.xu
        x[14:] = .4475 * problem.xu[14:]  # s_linear=.15; equal-pair r_nonsep=.1
    else:
        x[0] = 0.
    f = ledger.evaluate(problem, x, "reference_coverage_counterexample")[0][0]
    if name == "wfg3":
        lower = 7 * (1 - f[7] / 16)
        proven = bool(f[6] < lower)
        argument = "g=0 line with f8<=witness_f8 requires f7>=7*(1-witness_f8/16), violated by witness"
    else:
        lower = .125
        proven = bool(f[7] == 0. and f[0] < lower)
        argument = "f8=0 forces theta1=0 on g=0 arc, where f1=1/8, larger than witness f1"
    if not proven:
        raise ArithmeticError("Collapsed-reference incompleteness witness failed")
    return {"X": x.tolist(), "F": f.tolist(), "degenerate_component_lower_bound": float(lower),
            "rules_out_degenerate_component_completeness": True, "argument": argument,
            "witness_global_nondominance_claimed": False}


def sample(name, problem, exponent, seed, ledger, phase):
    if name in EMPIRICAL:
        x, last_target = collapsed_sample(name, problem, exponent, seed, return_last_target=True)
        if name == "maf6":
            rare, rare_target = maf6_off_arc_stratum(exponent, seed + 71)
            x = np.vstack((x, rare))
            last_target = np.r_[last_target, rare_target]
        actual = ledger.evaluate(problem, x, phase)[0]
        f = exact_reference_endpoints(name, x, actual, last_target)
        return {"X": x, "F": f, "maximum_realizability_residual": float(np.max(abs(f - actual)))}
    result = analytic_sample(name, problem, exponent, seed)
    if "X" in result:
        actual, g, h = ledger.evaluate(problem, result["X"], phase)
        if g.size and g.max() > 0. or h.size and abs(h).max() > 1e-10:
            raise ArithmeticError("Reference decisions violate original constraints")
        if "F" not in result:
            result["F"] = actual
        residual = float(np.max(abs(result["F"] - actual)))
        if residual > 2e-10:
            raise ArithmeticError("Analytic reference is not realizable by the production model")
        result["maximum_realizability_residual"] = residual
    return result


def prepare(names=None):
    DRAFT.mkdir(parents=True, exist_ok=True)
    for name in names or SYNTHETIC_NAMES:
        index = SYNTHETIC_NAMES.index(name)
        target = DRAFT / name
        if (target / "draft.json").exists():
            raise FileExistsError(f"Complete draft already prepared: {name}; do not silently regenerate")
        target.mkdir(exist_ok=True)
        problem = make_problem(spec(name))
        ledger = Ledger(1000000)
        wall, cpu = perf_counter(), process_time()
        reused = name in {"dtlz7", "wfg4"}
        evidence = {"sampling_seed": SEED, "resolution_exponents": [12, 14, 16],
                    "independent_of_campaign": True, "optimizers_executed": False,
                    "reference_points_are_eight_original_objectives": True}
        # High-resolution samples also supply independent, fixed calibration bounds.
        high = sample(name, problem, 16, SEED, ledger, "reference_high_resolution_verification")
        x_high, f_high = unique_feasible(high.get("X"), high["F"])
        if name in EMPIRICAL:
            ideal = np.zeros(8)
            nadir = f_high.max(axis=0)
            evidence.update(reference_type="independent_empirical_front_approximation",
                sampling="scrambled Sobol attainable-image parameters restricted to f8<=1 for trigonometric cases by certified-pole domination, angular corners, distance-boundary strata, 33-level grid and 1025-point certified degenerate component; finite nondominance filter",
                limitations="finite archive is internally nondominated; global nondominance/completeness and true nadir are not certified",
                nadir_status="independent_empirical_estimate", analytic_front_description_complete=False,
                coverage_counterexample=counterexample(name, problem, ledger),
                feasible_global_upper_bounds=([11.] * 8 if name == "dtlz6" else [3.5] * 8 if name == "dtlz5" else [251.] * 8 if name == "maf6" else list(1 + np.arange(2., 17., 2.))),
                high_resolution_feasible_points=len(high["F"]), high_resolution_nondominated_points=len(f_high),
                exact_mathematical_endpoint_encoding="cos(pi/2)=0 at poles and the prescribed f8 construction target; verified against unchanged production within recorded residual")
            selected = thinning(f_high, 16384, SEED + index)
            data = {"F": f_high[selected], "X": x_high[selected]}
        else:
            ideal, nadir = high["ideal"], high["nadir"]
            evidence.update(reference_type="sample_of_known_analytic_front", nadir_status="analytic",
                            analytic_front_description_complete=True,
                            limitations="finite discretization of the known front, not an enumeration of a continuum")
            if reused:
                original = ROOT / f"data/references/candidates/{name}.npz"
                old = json.loads((ROOT / "reports/validation/benchmark_extension/reference_candidates.json").read_text())
                provenance = next(r for r in old["instances"] if r["instance"] == name)
                if sha256(original) != provenance["sha256"]:
                    raise ArithmeticError("Previously validated candidate reference changed")
                shutil.copyfile(original, target / "reference.npz")
                with np.load(original, allow_pickle=False) as arrays:
                    data = {k: arrays[k] for k in arrays.files}
                evidence.update(reused_dataset_sha256=provenance["sha256"],
                                previous_validation="reports/validation/benchmark_extension/reference_candidates.json",
                                original_preparation_costs_retained_as_provenance=provenance)
            else:
                middle = sample(name, problem, 14, SEED, ledger, "reference_selected_resolution_verification")
                x_mid, f_mid = unique_feasible(middle.get("X"), middle["F"])
                data = {"F": f_mid}
                if x_mid is not None:
                    data["X"] = x_mid
            evidence["sampling"] = ("uniform sphere direction by normalized absolute standard normals plus analytical extrema" if name in {"dtlz2", "wfg4", "maf13"} else
                                    "equal-area triangle strata over the regular octagon, explicit edges and vertices" if name in {"maf8", "maf9"} else
                                    "128 disconnected coordinate-region strata, strict second-interval lower bound, all analytical extrema")
        if not reused:
            np.savez_compressed(target / "reference.npz", **data)
        f = data["F"]
        if f.ndim != 2 or f.shape[1] != 8 or not is_nondominated(f, keep_weakly=False).all() or len(np.unique(f, axis=0)) != len(f):
            raise ArithmeticError("Frozen candidate must be finite, unique and internally nondominated")
        parameters = {"ideal": ideal.tolist(), "nadir": nadir.tolist(), "FU": ideal.tolist(), "FN": nadir.tolist(),
                      "hv_reference_normalized": [1.1] * 8,
                      "hv_reference_raw": (ideal + 1.1 * (nadir - ideal)).tolist()}
        z = normalize(f, ideal, nadir)
        nearest = cKDTree(z).query(z, k=2, p=1, eps=0.)[0][:, 1]
        evidence.update(points=len(f), maximum_realizability_residual=high.get("maximum_realizability_residual", 0.),
                        duplicates=0, finite_sample_dominated_points=0,
                        nearest_L1_minimum=float(nearest.min()), nearest_L1_median=float(np.median(nearest)), nearest_L1_maximum=float(nearest.max()),
                        hv_reference_strictly_dominated_by_all_reference_points=bool(np.all(z < 1.1)))
        if name == "dtlz7":
            counts = np.bincount(data["region"], minlength=128)
            evidence.update(regions_covered=int(np.count_nonzero(counts)), region_counts=counts.tolist())
        if name == "maf13":
            evidence["embedding_proof"] = "residual-zero replacement dominates all residual-positive decisions; first three coordinates fill S²_+ and last five equal u²+v^10+w^10; ideal extras=1/16, nadir extras=1"
        if name == "maf6":
            evidence["off_arc_stratum"] = "additional scrambled Sobol samples constructed by monotone angular interpolation toward the first three objective-minimizing corners; scalar bisection enforces b_j < a_j*sqrt(1-y²)/sqrt(r²-y²); no model optimization or completeness claim"
        if name == "maf9":
            evidence["pareto_region_source"] = "canonical MaF9 polygon with the already-validated infeasible-region semantics; no domain modification"
        # Independent feasible test sets, not any algorithm's campaign population.
        tests = sample(name, problem, 10, SEED + 100 + index, ledger, "reference_sensitivity_test_set")
        _, test_f = unique_feasible(tests.get("X"), tests["F"])
        order = np.random.default_rng(SEED + 500 + index).permutation(len(test_f))
        sensitivity = []
        sizes = [4096, 16384, 65536] if len(f_high) >= 16384 else [max(16, len(f_high) // 4), max(32, len(f_high) // 2), len(f_high)]
        for size in sizes:
            ref_indices = thinning(f_high, size, SEED + index)
            reference_z = normalize(f_high[ref_indices], ideal, nadir)
            for count in (32, 128):
                a = normalize(test_f[order[:count]], ideal, nadir)
                sensitivity.append({"reference_points": len(ref_indices), "test_points": len(a),
                                    "igd_plus": float(igd_plus(a, ref=reference_z))})
        evidence["resolution_sensitivity_scope"] = "reference discretization within the fixed high-resolution archive; does not prove global convergence of the four empirical approximations"
        costs = {"ledger": ledger.summary(), "cpu_seconds": process_time() - cpu, "wall_seconds": perf_counter() - wall,
                 "tests_and_statistics": "includes production verification and independent feasible sensitivity sets; no optimizers"}
        prior = OUT / "raw/initial_preparation" / name / "draft.json"
        second = OUT / "raw/second_preparation" / name / "draft.json"
        if second.exists():
            prior = second
        if prior.exists():
            costs["prior_exploratory_preparation"] = json.loads(prior.read_text())["preparation_costs"]
        atomic_json(target / "draft.json", {"problem": name, "parameters": parameters, "evidence": evidence,
            "preparation_costs": costs, "sensitivity": sensitivity, "data_sha256": sha256(target / "reference.npz")})
        print(f"Prepared {name}: {len(f)} points, {evidence['reference_type']}, queries={ledger.evaluations}", flush=True)


def freeze_all():
    total_wall, total_cpu = perf_counter(), process_time()
    rows = []
    for name in SYNTHETIC_NAMES:
        wall, cpu = perf_counter(), process_time()
        folder = DRAFT / name
        draft = json.loads((folder / "draft.json").read_text())
        dataset = folder / "reference.npz"
        if sha256(dataset) != draft["data_sha256"]:
            raise ArithmeticError("Draft dataset changed before freezing")
        record = freeze(ROOT / DEFAULT_REFERENCE_STORE, name, spec(name), dataset,
                        draft["parameters"], draft["evidence"], draft["preparation_costs"])
        public = PUBLIC / name
        public.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(dataset, public / record["data_file"])
        atomic_json(public / "record.json", record)
        rows.append({"instance": name, "reference_id": record["reference_id"], "model_queries": 0,
                     "cpu_seconds": process_time() - cpu, "wall_seconds": perf_counter() - wall})
        print(f"Frozen {name}: {record['reference_id'][:12]}, data {record['data_sha256'][:12]}", flush=True)
    atomic_json(OUT / "freezing_manifest.json", {"instances": rows, "model_queries": 0,
                "cpu_seconds": process_time() - total_cpu, "wall_seconds": perf_counter() - total_wall})


def import_all():
    for name in SYNTHETIC_NAMES:
        directory = PUBLIC / name
        record = json.loads((directory / "record.json").read_text())
        activate(ROOT / DEFAULT_REFERENCE_STORE, name, spec(name), record, directory / record["data_file"])
    print("Activated ten exact frozen reference records; zero model queries")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("prepare", "freeze", "import"))
    parser.add_argument("--only", nargs="+", choices=SYNTHETIC_NAMES)
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if args.phase == "prepare":
        prepare(args.only)
    else:
        {"freeze": freeze_all, "import": import_all}[args.phase]()


if __name__ == "__main__":
    main()
