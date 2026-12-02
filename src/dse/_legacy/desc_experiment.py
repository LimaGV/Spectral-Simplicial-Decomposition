"""Run the DESC protocol, preserving prior exploratory outputs."""

import argparse
import hashlib
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from importlib.metadata import version
from itertools import combinations
from pathlib import Path
from time import perf_counter, process_time

from .experiment import (CONFIG, HERE, collect, coverage, dump_json, optimize, quality,
                        split_budget, write_csv)

import numpy as np
import yaml
from moocore import is_nondominated
from pymoo.util.ref_dirs import get_reference_directions
from scipy.spatial.distance import cdist

from .desc import CoverSearch, best_cover, build_geometry, design, scalable_cover
from .problems import anchors, problem_for, reference
from .spectral import decompose
from .turning import DATA, LABELS, SIGN, TERMS, Turning, turning_anchors, turning_reference

REFERENCE_TRIANGLES = ((0, 3, 5), (1, 4, 7), (2, 5, 6))
TOLERANCES = (1e-9, 1e-8, 1e-7, 1e-6)


def model(name, config):
    return Turning() if name == "turning" else problem_for(name, config)


def labels(name, count):
    return LABELS if name == "turning" else tuple(f"f{i + 1}" for i in range(count))


def prepare_case(name, config, target):
    p = model(name, config)
    names = labels(name, p.n_obj)
    specs, candidates, selections, certificates, anchor_rows, designs = [], [], [], [], [], {}
    for policy in ("canonical", "shared"):
        wall, cpu = perf_counter(), process_time()
        if name == "turning":
            x, payoff, ideal, evaluations, _, _, trust = turning_anchors(p, policy)
        else:
            x, payoff, ideal, evaluations, *_ = anchors(name, p, policy)
            trust = [(None, None, None, True)] * p.n_obj
        spec = decompose(payoff)
        payoff_cost = (evaluations, perf_counter() - wall, process_time() - cpu)
        if policy == "canonical":
            main = spec.dimensions.get("ceil")
            cost = payoff_cost
        for i, label in enumerate(names):
            anchor_rows.append(dict(problem=name, policy=policy, objective=label,
                                    X=json.dumps(x[i].tolist()), optimum=ideal[i],
                                    nonunique=trust[i][3], multiplier=trust[i][1],
                                    stationarity_residual=trust[i][2]))
        for i, sigma in enumerate(spec.singular):
            specs.append(dict(problem=name, policy=policy, component=i + 1, sigma=sigma,
                              energy=spec.energy[i], cumulative=float(spec.energy[:i+1].sum()),
                              entropy=spec.entropy, effective_rank=spec.effective_rank,
                              rank=spec.rank, constant=",".join(np.asarray(names)[spec.constant]),
                              payoff_evals=evaluations, **spec.dimensions))
        arrays = dict(X=x, P=payoff, P_z=spec.normalized, V=spec.basis, ideal=ideal,
                      singular=spec.singular, energy=spec.energy, constant=spec.constant)
        if name == "turning":
            arrays["P_physical"] = payoff * SIGN
            if policy == "canonical":
                write_csv(target / "turning_coefficients.csv", [
                    dict(term=term, **dict(zip(names, row))) for term, row in zip(TERMS, p.coeff)])
        dimensions = set(config["fixed_dimensions"]) | set(spec.dimensions.values())
        if name == "turning":
            dimensions.update(range(1, spec.rank + 1))
        for d in sorted(dimensions):
            context = dict(problem=name, policy=policy, d=d)
            if d > spec.rank:
                certificates.append(dict(**context, status="rank_insufficient"))
                continue
            started, started_cpu = perf_counter(), process_time()
            points = spec.project(d)
            geo = build_geometry(points)
            arms, random_pool, cert = design(geo, spec.normalized)
            geom_time = (perf_counter() - started, process_time() - started_cpu)
            arrays.update({f"Z_{d}": points, f"D_{d}": cdist(points, points),
                           f"margins_{d}": geo.margins,
                           f"candidates_{d}": np.asarray(geo.subsets, dtype=int).reshape(-1, d + 1)})
            for i, subset in enumerate(geo.subsets):
                candidates.append(dict(**context, index=i, objectives=",".join(names[j] for j in subset),
                                       min_edge=float(geo.edges[i]), degenerate=False))
            for subset in geo.degenerate:
                candidates.append(dict(**context, objectives=",".join(names[j] for j in subset),
                                       degenerate=True))
            for arm, cover in arms.items():
                for i in cover:
                    selections.append(dict(**context, arm=arm, q=len(cover), candidate=i,
                                           objectives=",".join(names[j] for j in geo.subsets[i]),
                                           min_edge=float(geo.edges[i])))
            cert.update(**context, rank=spec.rank, candidates=len(geo.subsets),
                        degenerate=len(geo.degenerate), full_coverage=bool(arms["C"]),
                        geometry_wall_s=geom_time[0], geometry_cpu_s=geom_time[1],
                        compatibility_pairs=int(np.count_nonzero(np.triu(geo.margins <= 1e-8, 1))),
                        max_min=float(min(geo.edges[list(arms["C"])])) if arms["C"] else None,
                        sum_min_edges=float(sum(geo.edges[list(arms["C"])])) if arms["C"] else None,
                        selected_pair_margins=json.dumps([
                            float(geo.margins[i, j]) for i, j in combinations(arms["C"], 2)]))
            for tolerance in TOLERANCES:
                chosen = (arms["C"] if tolerance == 1e-8 else
                          best_cover(CoverSearch(geo, tolerance).minimum(), geo.edges))
                cert[f"q_at_{tolerance:g}"] = len(chosen) or None
                cert[f"max_min_at_{tolerance:g}"] = min(geo.edges[list(chosen)]) if chosen else None
            if name == "turning" and d == 2 and policy == "canonical":
                if all(cell in geo.subsets for cell in REFERENCE_TRIANGLES):
                    ids = [geo.subsets.index(cell) for cell in REFERENCE_TRIANGLES]
                    cert["preliminary_pair_margins"] = json.dumps([
                        float(geo.margins[i, j]) for i, j in zip(ids, [ids[1], ids[2], ids[0]])])
                    cert["preliminary_min_edges"] = json.dumps(geo.edges[ids].tolist())
                for i, cell in enumerate(REFERENCE_TRIANGLES, 1):
                    selections.append(dict(**context, arm="preliminary", q=3, candidate=i,
                                           objectives=",".join(names[j] for j in cell),
                                           min_edge=min(np.linalg.norm(points[a] - points[b])
                                                        for a, b in combinations(cell, 2)),
                                           note="Referência fornecida no pedido"))
            if policy == "canonical":
                all_arms = d == main or (d == 2 and name in config["desc_alternative_ablation_problems"])
                dimension_only = name == "turning" and d in {1, 3}
                if all_arms or dimension_only:
                    designs[d] = dict(arms={arm: [geo.subsets[i] for i in cover]
                                            for arm, cover in arms.items()
                                            if cover and (all_arms or arm == "C")},
                                      random=[[geo.subsets[i] for i in cover] for cover in random_pool]
                                      if all_arms else [],
                                      cost_matched=all_arms, geometry_cost=geom_time)
            certificates.append(cert)
        np.savez_compressed(target / "payoff_matrices" / f"{name}_{policy}.npz", **arrays)
    if name == "turning":
        ref = turning_reference(p, config["reference_seed"], 15, 2**config["reference_power"])
    else:
        ref = reference(name, p, config)
    np.savez_compressed(target / "reference_sets" / f"{name}.npz", **ref)
    return name, dict(main=main, designs=designs, payoff_cost=cost, m=p.n_obj), (
        specs, candidates, selections, certificates, anchor_rows)


def plan(seed, geo, config):
    full = [tuple(range(geo["m"]))]
    budget = config["main_budget"]
    population = config["population"]
    yield "A", geo["main"], budget, full
    for dimension, variants in sorted(geo["designs"].items(), key=lambda item: int(item[0])):
        d = int(dimension)
        arms = variants["arms"]
        for arm, cover in arms.items():
            yield arm, d, budget, list(map(tuple, cover))
        if variants["random"]:
            rng = np.random.default_rng(np.random.SeedSequence([seed, 506539, d]))
            pool = variants["random"]
            yield "E", d, budget, list(map(tuple, pool[rng.integers(len(pool))]))
        if "C" in arms and variants.get("cost_matched", True):
            cover = list(map(tuple, arms["C"]))
            # Reevaluate p decisions per component in both methods. This arm
            # matches baseline A's total count including payoff and verification.
            adjusted = budget - geo["payoff_cost"][0] - (len(cover) - 1) * population
            yield "C-cost", d, adjusted, cover


def cohort(name, algorithm, seed, config, geo, target):
    key = f"{name}_{algorithm.replace('/', '')}_{seed}"
    manifest = target / "checkpoints" / f"{key}.json"
    archive = target / "solutions" / f"{key}.npz"
    if manifest.exists() and archive.exists():
        return key, None
    p = model(name, config)
    names = labels(name, p.n_obj)
    with np.load(target / "reference_sets" / f"{name}.npz") as data:
        ref = dict(data)
    with np.load(target / "reference_sets" / "directions.npz") as data:
        directions = {int(k): v for k, v in data.items()}
    scenarios = list(plan(seed, geo, config))
    requests = {}
    for _, _, budget, cells in scenarios:
        for subset, share in zip(cells, split_budget(budget, len(cells))):
            requests.setdefault(subset, set()).add(share)
    solutions = {subset: optimize(p, subset, algorithm, budgets, seed, config, directions)
                 for subset, budgets in requests.items()}
    results, arrays, fronts = [], {}, {}
    for i, (arm, d, budget, cells) in enumerate(scenarios):
        started = perf_counter()
        q = len(cells)
        shares = split_budget(budget, q)
        components = [solutions[cell][share] for cell, share in zip(cells, shares)]
        x = np.vstack([component[0] for component in components])
        evaluated = p.evaluate(x, return_as_dictionary=True)
        if not (np.all(x >= p.xl - 1e-12) and np.all(x <= p.xu + 1e-12)
                and (not p.has_constraints() or np.all(evaluated["G"] <= 1e-12))):
            raise ArithmeticError(f"{key}: archive includes infeasible decisions")
        f = evaluated["F"]
        if not np.isfinite(f).all():
            raise ArithmeticError(f"{key}: objective vector includes invalid values")
        _, unique_x = np.unique(x, axis=0, return_index=True)
        _, unique_f = np.unique(f[unique_x], axis=0, return_index=True)
        candidates = unique_x[unique_f]
        nd = np.zeros(len(x), dtype=bool)
        nd[candidates] = is_nondominated(f[candidates], keep_weakly=False)
        fronts[arm, d] = f[nd]
        prefix = f"r{i:03d}"
        arrays.update({f"{prefix}_X": x, f"{prefix}_F": f, f"{prefix}_nd": nd,
                       f"{prefix}_unique_X": np.sort(unique_x),
                       f"{prefix}_component": np.repeat(np.arange(q), [len(c[0]) for c in components])})
        if name == "turning":
            arrays[f"{prefix}_F_physical"] = f * SIGN
        metrics = quality(f[nd], ref, config)
        payoff_n, payoff_wall, payoff_cpu = geo["payoff_cost"] if arm != "A" else (0, 0., 0.)
        geom_wall, geom_cpu = geo["designs"][str(d)]["geometry_cost"] if arm != "A" else (0., 0.)
        verification = len(x)
        if verification != q * config["population"]:
            raise ArithmeticError("Cost matching requires the configured final population")
        results.append(dict(problem=name, algorithm=algorithm, seed=seed, arm=arm, d=d, q=q,
                            main_dimension=d == geo["main"], budget=config["main_budget"],
                            evaluated=budget, payoff_evals=payoff_n, verification_evals=verification,
                            reference_evals=int(ref["evaluations"]),
                            total_evals=budget + payoff_n + verification,
                            payoff_wall_s=payoff_wall, payoff_cpu_s=payoff_cpu,
                            geometry_wall_s=geom_wall, geometry_cpu_s=geom_cpu,
                            wall_s=sum(c[1] for c in components), cpu_s=sum(c[2] for c in components),
                            metrics_wall_s=perf_counter() - started,
                            covered=len(set().union(*map(set, cells))),
                            subsets=" | ".join(",".join(names[j] for j in cell) for cell in cells),
                            sub_budgets=",".join(map(str, shares)), archive=f"solutions/{key}.npz",
                            array_prefix=prefix, **metrics))
    baseline = results[0]
    for row in results:
        if row["arm"] == "C-cost" and row["total_evals"] != baseline["total_evals"]:
            raise ArithmeticError("Total-cost control did not match baseline A")
        front = fronts[row["arm"], row["d"]]
        base_front = fronts["A", baseline["d"]]
        row.update(coverage_over_A=coverage(front, base_front), coverage_by_A=coverage(base_front, front))
    temporary = archive.with_suffix(".tmp.npz")
    np.savez_compressed(temporary, **arrays)
    temporary.replace(archive)
    dump_json(manifest, results)
    return key, len(results)


def run(args):
    config = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    if args.budget is not None:
        config["main_budget"] = args.budget
    candidates = ["turning"] + [f"{family}-m{m}" for family in config["dtlz"]
                                for m in config["objectives"]]
    names = args.problems or (["turning", *config["pilot_problems"]]
                             if args.phase == "pilot" else candidates)
    if not set(names) <= set(candidates) or len(names) != len(set(names)):
        raise ValueError("Expected unique names from turning and dtlz{1,2,3,4,5,7}-m{5,8}")
    seeds = config[f"{args.phase}_seeds"]
    output = (args.output or HERE / "results" / f"desc_{args.phase}").resolve()
    for directory in ("payoff_matrices", "reference_sets", "solutions", "checkpoints"):
        (output / directory).mkdir(parents=True, exist_ok=True)
    sources = (CONFIG, DATA, HERE / "problems.py", HERE / "desc.py", HERE / "spectral.py",
               HERE / "turning.py", HERE / "experiment.py", Path(__file__))
    identity = dict(phase=args.phase, problems=names, seeds=seeds, config=config,
                    files={path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in sources},
                    python=sys.version, versions={package: version(package) for package in (
                        "pymoo", "numpy", "scipy", "moocore", "matplotlib", "PyYAML")})
    metadata_path = output / "environment.json"
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        if metadata_path.exists():
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            if metadata["identity"] != identity:
                raise ValueError("Configuração ou código alterado. Use outro diretório de saída.")
        else:
            tasks = [pool.submit(prepare_case, name, config, output) for name in names]
            geometry, tables = {}, [[], [], [], [], []]
            for task in as_completed(tasks):
                name, geo, rows = task.result()
                geometry[name] = geo
                for table, entries in zip(tables, rows):
                    table.extend(entries)
                print(f"Geometria pronta | {name} | d={geo['main']}", flush=True)
            for table, file in zip(tables, ("spectral_analysis", "candidates", "selected_subsets",
                                             "geometry_certificate", "anchors")):
                write_csv(output / f"{file}.csv", sorted(table, key=lambda row: (row["problem"], row["policy"])))
            dirs = {str(k): get_reference_directions("energy", k, config["population"],
                                                     seed=config["direction_seed"], n_max_iter=250)
                    for k in range(2, 9)}
            np.savez_compressed(output / "reference_sets" / "directions.npz", **dirs)
            metadata = dict(identity=identity, geometry=geometry, workers=args.workers,
                            logical_processors=os.cpu_count())
            dump_json(metadata_path, metadata)
            write_scaling_comparison(output, config["direction_seed"])
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        if args.prepare_only:
            return
        tasks = [pool.submit(cohort, name, algorithm, seed, config, metadata["geometry"][name], output)
                 for name in names for seed in seeds for algorithm in config["algorithms"]]
        for i, task in enumerate(as_completed(tasks), 1):
            key, count = task.result()
            print(f"{i}/{len(tasks)} {key} | {count if count is not None else 'já gravado'}", flush=True)
    print(f"{len(collect(output))} resultados gravados", flush=True)


def write_scaling_comparison(output, seed):
    rows = []
    for name in sorted((output / "payoff_matrices").glob("*_canonical.npz")):
        with np.load(name) as data:
            if "Z_2" not in data:
                continue
            z = data["Z_2"]
            exact_geo = build_geometry(z)
            exact = best_cover(CoverSearch(exact_geo).minimum(), exact_geo.edges)
        start = perf_counter()
        approximate = scalable_cover(z, candidate_limit=24, seed=seed)
        rows.append(dict(problem=name.stem.removesuffix("_canonical"), d=2,
                         exact_q=len(exact) or None,
                         exact_min_edge=min(exact_geo.edges[list(exact)]) if exact else None,
                         wall_s=perf_counter() - start, **approximate))
    rng = np.random.default_rng(seed)
    angles = np.sort(rng.uniform(0, 2 * np.pi, 24))
    z = np.column_stack((np.cos(angles), np.sin(angles)))
    start = perf_counter()
    approximate = scalable_cover(z, candidate_limit=112, seed=seed)
    rows.append(dict(problem="synthetic-24", d=2, wall_s=perf_counter() - start, **approximate))
    write_csv(output / "scalable_comparison.csv", rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=["pilot", "final"])
    parser.add_argument("--output", type=Path)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--problems", nargs="+")
    parser.add_argument("--budget", type=int, help="Orçamento alternativo para uma validação rápida")
    parser.add_argument("--prepare-only", action="store_true")
    run(parser.parse_args())
