"""Reproducible, resumable DTLZ experiments. Run this file as a script."""

import argparse
import csv
import hashlib
import json
import os
import platform
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from copy import deepcopy
from importlib.metadata import version
from pathlib import Path
from time import perf_counter, process_time

for variable in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[variable] = "1"

import numpy as np
import yaml
from moocore import hv_approx, hypervolume, igd_plus, is_nondominated
from pymoo.algorithms.moo.moead import ParallelMOEAD
from pymoo.algorithms.moo.nsga2 import NSGA2
from pymoo.algorithms.moo.nsga3 import NSGA3
from pymoo.core.problem import Problem
from pymoo.decomposition.pbi import PBI
from pymoo.operators.crossover.sbx import SBX
from pymoo.operators.mutation.pm import PM
from pymoo.util.ref_dirs import get_reference_directions

from .problems import anchors, problem_for, reference
from .spectral import best_subset, decompose, sequential_simplexes, simplex_scores
from .turning import BallRepair

HERE = Path(__file__).resolve().parent
CONFIG = HERE / "experiment_config.yaml"


class SelectedProblem(Problem):
    def __init__(self, problem, subset):
        if problem.has_constraints() and not hasattr(problem, "radius"):
            raise ValueError("This DTLZ runner cannot discard original constraints")
        super().__init__(n_var=problem.n_var, n_obj=len(subset), xl=problem.xl, xu=problem.xu)
        self.original = problem
        self.subset = subset

    def _evaluate(self, x, out, *args, **kwargs):
        if self.original.has_constraints() and np.any(
                np.linalg.norm(x, axis=1) > self.original.radius + 1e-12):
            raise ArithmeticError("The trial population violated the original ball")
        out["F"] = self.original.evaluate(x, return_values_of=["F"])[:, self.subset]


def dump_json(path, value):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    temp.replace(path)


def write_csv(path, rows):
    fields = list(dict.fromkeys(key for row in rows for key in row))
    temporary = path.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8", newline="") as stream:
        if fields:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
    temporary.replace(path)


def prefs(name, config):
    problem = problem_for(name, config)
    payoff_policies = {}
    for policy in ("canonical", "shared"):
        x, payoff, ideal, evals, wall, cpu = anchors(name, problem, policy)
        payoff_policies[policy] = (decompose(payoff), x, payoff, ideal, evals, wall, cpu)
    return payoff_policies


def geometry(name, config, output):
    policies = prefs(name, config)
    spectra, selections, designs = [], [], {}
    for policy, (spec, x, payoff, ideal, evals, wall, cpu) in policies.items():
        path = output / "payoff_matrices" / f"{name}_{policy}.npz"
        arrays = dict(X=x, P=payoff, P_z=spec.normalized, V=spec.basis, ideal=ideal,
                      singular=spec.singular, energy=spec.energy, constant=spec.constant)
        for i, sigma in enumerate(spec.singular):
            spectra.append(dict(problem=name, policy=policy, component=i + 1, sigma=sigma,
                                energy=spec.energy[i], cumulative=float(spec.energy[:i+1].sum()),
                                entropy=spec.entropy, effective_rank=spec.effective_rank,
                                rank=spec.rank, d_ceil=spec.dimensions.get("ceil"),
                                d_floor=spec.dimensions.get("floor"),
                                d_nearest=spec.dimensions.get("nearest"),
                                payoff_evals=evals, payoff_wall_s=wall, payoff_cpu_s=cpu,
                                near_constant=objective_labels(np.flatnonzero(spec.constant))))
        if spec.rank:
            main = spec.dimensions["ceil"]
            dimensions = sorted(set(config["fixed_dimensions"] + list(spec.dimensions.values())
                                    + [len(payoff) - 1]))
            for d in dimensions:
                if d > spec.rank:
                    selections.append(dict(problem=name, policy=policy, d=d,
                                           status="dimensão acima do posto da payoff"))
                    continue
                points = spec.project(d)
                distance, scores = simplex_scores(points, d + 1)
                no_svd_d, no_svd_scores = simplex_scores(spec.normalized, d + 1)
                sequence, status = sequential_simplexes(points, scores, config["max_simplexes"])
                arrays.update({f"Z_{d}": points, f"D_{d}": distance, "D_normalized": no_svd_d})
                direct = best_subset(no_svd_scores)
                if policy == "canonical":
                    designs[d] = (sequence, direct)
                for i, subset in enumerate(sequence, 1):
                    selections.append(selection(name, policy, d, main, "spectral", i, subset,
                                                distance, scores[subset], status))
                selections.append(selection(name, policy, d, main, "payoff", 1, direct,
                                            no_svd_d, no_svd_scores[direct], ""))
        else:
            selections.append(dict(problem=name, policy=policy, status="espectro nulo"))
        np.savez_compressed(path, **arrays)
    spec, _, _, _, evals, wall, cpu = policies["canonical"]
    return (spec.dimensions["ceil"], designs, (evals, wall, cpu)), spectra, selections


def objective_labels(indices):
    return ",".join(f"f{i + 1}" for i in indices)


def selection(name, policy, d, main, space, index, subset, distances, score, status):
    return dict(problem=name, policy=policy, d=d, main_dimension=d == main, space=space,
                sequence=index, objectives=objective_labels(subset), min_edge=score,
                pair_distances=json.dumps(distances[np.ix_(subset, subset)].tolist()),
                status=status)


def split_budget(budget, count):
    share, remainder = divmod(budget, count)
    return tuple(share + (i < remainder) for i in range(count))


def make_plan(name, phase, seed, config, geometry_data):
    main, designs, _ = geometry_data
    full = tuple(range(int(name.split("-m")[1])))
    main_budget = config["main_budget"]
    budgets = [main_budget] if phase == "pilot" else [
        int(main_budget * factor) for factor in config["budget_factors"]
    ]
    rng = np.random.default_rng(np.random.SeedSequence([seed, 10913]))
    rows = []
    for budget in budgets:
        rows.append((budget, "A", main, (full,)))
    for d, (sequence, direct) in designs.items():
        if phase == "pilot" and d not in {main, 2}:
            continue
        random = tuple(sorted(map(int, rng.choice(full, size=d + 1, replace=False))))
        for budget in budgets:
            rows.extend([(budget, "B", d, sequence[:1]), (budget, "D", d, (random,))])
            if phase != "pilot":
                rows.append((budget, "E", d, (direct,)))
            for q in range(2, min(len(sequence), 2 if phase == "pilot" else len(sequence)) + 1):
                rows.append((budget, "C", d, sequence[:q]))
    return rows


def make_optimizer(algorithm, config, directions, n_var, repair=None):
    population = config["population"]
    eta_cross = {"NSGA-II": 15, "NSGA-III": 30, "MOEA/D": 20}[algorithm]
    operators = dict(crossover=SBX(prob=0.9 if algorithm == "NSGA-II" else 1, eta=eta_cross),
                     mutation=PM(prob=1.0, prob_var=1 / n_var, eta=20))
    if repair is not None:
        operators["repair"] = repair
    if algorithm == "NSGA-II":
        return NSGA2(pop_size=population, **operators)
    if algorithm == "NSGA-III":
        return NSGA3(ref_dirs=directions, pop_size=population, **operators)
    return ParallelMOEAD(ref_dirs=directions, n_neighbors=min(15, population),
                         prob_neighbor_mating=0.9, decomposition=PBI(theta=5), **operators)


def optimize(problem, subset, algorithm, budgets, seed, config, directions):
    """One trajectory per subset; a partial last generation is forked at a checkpoint."""
    selected = SelectedProblem(problem, subset)
    repair = BallRepair() if hasattr(problem, "radius") else None
    optimizer = make_optimizer(algorithm, config, directions[len(subset)], problem.n_var, repair)
    optimizer.setup(selected, termination=("n_eval", max(budgets)), seed=seed, verbose=False)
    if min(budgets) < optimizer.pop_size:
        raise ValueError("Each subproblem budget must cover at least one initial population")
    outputs = {}
    wall, cpu = perf_counter(), process_time()
    excluded_wall, excluded_cpu = 0., 0.
    while len(outputs) < len(budgets):
        previous = optimizer.evaluator.n_eval
        infills = optimizer.ask()
        if infills is None or len(infills) == 0:
            raise RuntimeError("Evolution stopped before consuming the requested budget")
        end = previous + len(infills)
        if end <= max(budgets):
            optimizer.evaluator.eval(selected, infills)
        for checkpoint in sorted(b for b in budgets if previous < b < end):
            branch_wall, branch_cpu = perf_counter(), process_time()
            fork = deepcopy(optimizer)
            count = checkpoint - previous
            partial = deepcopy(infills[:count])
            if end <= max(budgets):
                fork.evaluator.n_eval = checkpoint
            else:
                fork.evaluator.eval(selected, partial)
            if isinstance(fork, ParallelMOEAD):
                fork.indices = fork.indices[:count]
            fork.tell(infills=partial)
            elapsed_wall, elapsed_cpu = perf_counter() - wall, process_time() - cpu
            outputs[checkpoint] = (fork.pop.get("X"), elapsed_wall - excluded_wall,
                                   elapsed_cpu - excluded_cpu)
            excluded_wall += perf_counter() - branch_wall
            excluded_cpu += process_time() - branch_cpu
        if end > max(budgets):
            break
        if optimizer.evaluator.n_eval != end:
            raise ArithmeticError("Unexpected objective evaluation count")
        optimizer.tell(infills=infills)
        if end in budgets:
            outputs[end] = (optimizer.pop.get("X"), perf_counter() - wall - excluded_wall,
                            process_time() - cpu - excluded_cpu)
    if set(outputs) != set(budgets):
        raise ArithmeticError("Missing requested checkpoints")
    return outputs


def coverage(left, right):
    dominated = (left[:, None, :] <= right).all(axis=2) & (left[:, None, :] < right).any(axis=2)
    return float(dominated.any(axis=0).mean())


def quality(f, ref, config):
    scale = ref["nadir"] - ref["ideal"]
    normalized = (f - ref["ideal"]) / scale
    target = (ref["F"] - ref["ideal"]) / scale
    point = np.full(f.shape[1], config["hv_reference"])
    clipped = normalized[np.all(normalized < point, axis=1)]
    hv = 0. if not len(clipped) else (
        hypervolume(clipped, ref=point) if f.shape[1] <= 5 else
        hv_approx(clipped, ref=point, nsamples=config["hv_samples_8d"], method="DZ2019-HW")
    )
    result = dict(igd_plus=igd_plus(normalized, ref=target), hv=float(hv),
                  hv_fraction=float(hv / np.prod(point)), n_nondominated=len(f),
                  nadir_regret=json.dumps(normalized.min(axis=0).tolist()))
    if len(ref["arc"]):
        result["igd_arc"] = igd_plus(normalized, ref=(ref["arc"] - ref["ideal"]) / scale)
        result["igd_off_arc"] = igd_plus(normalized, ref=target[len(target)//2:])
    return result


def cohort(task):
    name, algorithm, seed, phase, config, geo, target, checkpoint_priorities = task
    key = f"{name}_{algorithm.replace('/', '')}_{seed}"
    target = Path(target)
    manifest = target / "checkpoints" / f"{key}.json"
    archive = target / "solutions" / f"{key}.npz"
    if manifest.exists() and archive.exists():
        return key, None
    problem = problem_for(name, config)
    with np.load(target / "reference_sets" / f"{name}.npz") as data:
        ref = dict(data)
    with np.load(target / "reference_sets" / "directions.npz") as data:
        directions = {int(key): value for key, value in data.items()}
    plan = make_plan(name, phase, seed, config, geo)
    if checkpoint_priorities:
        plan = [row for row in plan if row[0] in checkpoint_priorities]
    main, _, (payoff_evals, payoff_wall, payoff_cpu) = geo
    requests = {}
    for budget, _, _, subproblems in plan:
        for subset, share in zip(subproblems, split_budget(budget, len(subproblems))):
            requests.setdefault(subset, set()).add(share)
    solutions = {subset: optimize(problem, subset, algorithm, budgets, seed, config, directions)
                 for subset, budgets in requests.items()}
    rows, arrays, nondominated = [], {}, []
    for index, (budget, arm, d, subsets) in enumerate(plan):
        metric_wall, metric_cpu = perf_counter(), process_time()
        q = len(subsets)
        shares = split_budget(budget, q)
        components = [solutions[subset][share] for subset, share in zip(subsets, shares)]
        x = np.vstack([component[0] for component in components])
        if not ((x >= problem.xl - 1e-12).all() and (x <= problem.xu + 1e-12).all()):
            raise ArithmeticError(f"{key} has decisions outside the original box")
        f = problem.evaluate(x)
        if not np.isfinite(f).all():
            raise ArithmeticError(f"{key} has invalid objective values")
        nd = is_nondominated(f)
        nondominated.append(f[nd])
        metrics = quality(f[nd], ref, config)
        output_key = f"r{index:03d}"
        arrays.update({f"{output_key}_X": x, f"{output_key}_F": f, f"{output_key}_nd": nd,
                       f"{output_key}_component": np.repeat(np.arange(q), [len(c[0]) for c in components])})
        wall = sum(component[1] for component in components)
        cpu = sum(component[2] for component in components)
        overhead = payoff_evals if arm in {"B", "C", "E"} else 0
        analysis_evals = len(x)
        rows.append(dict(problem=name, algorithm=algorithm, seed=seed, phase=phase, arm=arm,
                         d=d, main_dimension=d == main, q=q, budget=budget,
                         evaluated=budget, payoff_evals=overhead, verification_evals=analysis_evals,
                         optimization_total_evals=budget + overhead,
                         total_evals=budget + overhead + analysis_evals,
                         reference_evals=int(ref["evaluations"]),
                         subsets=" | ".join(objective_labels(subset) for subset in subsets),
                         sub_budgets=",".join(map(str, shares)), wall_s=wall, cpu_s=cpu,
                         payoff_wall_s=payoff_wall if overhead else 0,
                         payoff_cpu_s=payoff_cpu if overhead else 0,
                         metrics_wall_s=perf_counter() - metric_wall,
                         metrics_cpu_s=process_time() - metric_cpu,
                         search_total_cpu_s=cpu + (payoff_cpu if overhead else 0),
                         archive=f"solutions/{key}.npz", array_prefix=output_key, **metrics))
    lookup = {(row["budget"], row["d"]): pos for pos, row in enumerate(rows) if row["arm"] == "B"}
    for row, f in zip(rows, nondominated):
        other_pos = lookup.get((row["budget"], row["d"]))
        if row["arm"] != "B" and other_pos is not None:
            other = nondominated[other_pos]
            row.update(coverage_over_B=coverage(f, other), coverage_by_B=coverage(other, f))
    temporary = archive.with_name(archive.stem + ".tmp.npz")
    np.savez_compressed(temporary, **arrays)
    temporary.replace(archive)
    dump_json(manifest, rows)
    return key, len(rows)


def prepare(config, names, output, metadata):
    output.mkdir(parents=True, exist_ok=True)
    for directory in ("payoff_matrices", "reference_sets", "solutions", "checkpoints"):
        (output / directory).mkdir(exist_ok=True)
    metadata_path = output / "environment.json"
    if metadata_path.exists():
        previous = json.loads(metadata_path.read_text(encoding="utf-8"))
        if previous["identity"] != metadata["identity"]:
            raise ValueError("Configuration/code changed. Use another output directory.")
        return {name: (v[0], {int(d): (tuple(map(tuple, seq)), tuple(direct))
                             for d, (seq, direct) in v[1].items()}, tuple(v[2]))
                for name, v in previous["geometry"].items()}
    spectra, selections, geometries = [], [], {}
    for name in names:
        geo, spec, subsets = geometry(name, config, output)
        geometries[name] = geo
        spectra.extend(spec)
        selections.extend(subsets)
        ref = reference(name, problem_for(name, config), config)
        np.savez_compressed(output / "reference_sets" / f"{name}.npz", **ref)
        print(f"prepared {name}: d={geo[0]}, q by d={ {d: len(v[0]) for d, v in geo[1].items()} }", flush=True)
    dirs = {str(d): get_reference_directions("energy", d, config["population"],
                                             seed=config["direction_seed"], n_max_iter=250)
            for d in range(2, max(config["objectives"]) + 1)}
    if any(len(v) != config["population"] for v in dirs.values()):
        raise ArithmeticError("A reference direction set has the wrong size")
    np.savez_compressed(output / "reference_sets" / "directions.npz", **dirs)
    write_csv(output / "spectral_analysis.csv", spectra)
    write_csv(output / "selected_subsets.csv", selections)
    (output / "experiment_config.yaml").write_bytes(CONFIG.read_bytes())
    metadata["geometry"] = geometries
    dump_json(metadata_path, metadata)
    return geometries


def collect(output):
    rows = []
    for record in sorted((output / "checkpoints").glob("*.json")):
        rows.extend(json.loads(record.read_text(encoding="utf-8")))
    if rows:
        write_csv(output / "runs.csv", rows)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=["pilot", "final"])
    parser.add_argument("--output", type=Path)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--problems", nargs="+")
    parser.add_argument("--budgets", nargs="+", type=int)
    parser.add_argument("--prepare-only", action="store_true")
    args = parser.parse_args()
    config = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    output = (args.output or HERE / "results" / args.phase).resolve()
    candidates = [f"{family}-m{m}" for family in config["dtlz"] for m in config["objectives"]]
    names = args.problems or (config["pilot_problems"] if args.phase == "pilot" else candidates)
    if not set(names) <= set(candidates):
        parser.error("Invalid DTLZ problem")
    if args.budgets and (args.phase == "pilot" or not set(args.budgets) <= {
        int(config["main_budget"] * factor) for factor in config["budget_factors"]
    }):
        parser.error("Use configured budgets in the final phase")
    identity = dict(phase=args.phase, problems=names, budgets=args.budgets,
                    config=hashlib.sha256(CONFIG.read_bytes()).hexdigest(),
                    source={file: hashlib.sha256((HERE / file).read_bytes()).hexdigest()
                            for file in ("experiment.py", "spectral.py", "problems.py")})
    metadata = dict(identity=identity, python=sys.version, platform=platform.platform(),
                    cpu=os.environ.get("PROCESSOR_IDENTIFIER", platform.processor()),
                    logical_processors=os.cpu_count(), workers=args.workers,
                    versions={lib: version(lib) for lib in ("pymoo", "numpy", "scipy", "moocore",
                                                            "PyYAML", "matplotlib")})
    geometry_data = prepare(config, names, output, metadata)
    if args.prepare_only:
        return
    tasks = [(name, algorithm, seed, args.phase, config, geometry_data[name], output, args.budgets)
             for name in names for seed in config[f"{args.phase}_seeds"] for algorithm in config["algorithms"]]
    print(f"{len(tasks)} cohorts planned", flush=True)
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        jobs = [pool.submit(cohort, task) for task in tasks]
        for i, job in enumerate(as_completed(jobs), 1):
            key, count = job.result()
            print(f"{i}/{len(tasks)} {key}: {count if count is not None else 'cached'}", flush=True)
    print(f"{len(collect(output))} run records written", flush=True)


if __name__ == "__main__":
    main()
