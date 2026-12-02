"""Generate audit tables, paired statistical tests, figures and the DESC report."""

import argparse
import csv
import json
from collections import defaultdict
from itertools import combinations
from pathlib import Path
from time import perf_counter, process_time

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from moocore import hypervolume
from scipy.linalg import qr
from scipy.stats import rankdata, wilcoxon

from .analysis import holm, percentile_ci, summarize
from .desc import CoverSearch, best_cover, build_geometry
from .desc_experiment import labels, model, plan
from .experiment import collect, split_budget, write_csv
from .spectral import decompose
from .turning import Turning, turning_anchors

PRIMARY = ("igd_plus", "hv_fraction")
ARM_ORDER = ("A", "B", "C", "D", "E", "F", "G", "Q", "C-cost")
ARM_COLORS = ("#525f72", "#d17828", "#176f60", "#8856a7", "#6688c0", "#c15369",
              "#527171", "#ac8642", "#247a8a")


def read_csv(file):
    with file.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def comparisons(groups, main):
    baseline = ("A", main)
    for arm, d in sorted(groups):
        if arm == "B" and d == main:
            yield (arm, d), baseline, "simplexo único"
        if arm == "C-cost":
            yield (arm, d), baseline, "custo total igual"
        if arm != "C":
            continue
        for control, question in (("A", "otimização completa"), ("B", "cobertura completa"),
                                  ("D", "interiores disjuntos"), ("E", "agrupamento aleatório"),
                                  ("F", "max-min vs. equilíbrio"), ("G", "distâncias projetadas"),
                                  ("Q", "um simplexo a mais"), ("H", "projeção por colunas originais")):
            comparator = (control, d)
            treatment = (arm, d)
            if control == "D" and ("D-q", d) in groups:
                comparator = ("D-q", d)
            if control == "A":
                comparator = baseline
            if comparator in groups:
                yield treatment, comparator, question
        if d != main and ("C", main) in groups:
            yield ("C", main), (arm, d), "dimensão da DESC"


def paired(rows, bootstrap, config, phase):
    cases = defaultdict(lambda: defaultdict(dict))
    for row in rows:
        cases[row["problem"], row["algorithm"]][row["arm"], row["d"]][row["seed"]] = row
    tests = []
    for (name, algorithm), groups in sorted(cases.items()):
        main = next(d for arm, d in groups if arm == "A")
        family = []
        for treatment, comparator, question in comparisons(groups, main):
            left, right = groups[treatment], groups[comparator]
            seeds = sorted(set(left) & set(right))
            n = len(seeds)
            if not n:
                continue
            confirmatory = phase == "final" and n >= 20 and comparator[0] != "H"
            same = all(left[s]["subsets"] == right[s]["subsets"]
                       and left[s]["evaluated"] == right[s]["evaluated"] for s in seeds)
            for metric in PRIMARY:
                gains = np.array([left[s][metric] - right[s][metric] for s in seeds])
                gains = np.round(-gains if metric == "igd_plus" else gains, 12)
                nonzero = gains[gains != 0]
                p, effect = 1., 0.
                if len(nonzero):
                    p = float(wilcoxon(nonzero, method="auto").pvalue)
                    ranks = rankdata(abs(nonzero))
                    effect = float(sum(ranks * np.sign(nonzero)) / sum(ranks))
                lo, hi = percentile_ci(gains, bootstrap[n])
                family.append(dict(problem=name, algorithm=algorithm, question=question,
                                   arm=treatment[0], d=treatment[1], control=comparator[0],
                                   control_d=comparator[1], metric=metric, n=n,
                                   confirmatory=confirmatory, identical_search=same,
                                   mean_gain=float(gains.mean()), median_gain=float(np.median(gains)),
                                   ci_mean_low=lo, ci_mean_high=hi, rank_biserial=effect, p=p))
        for row, adjusted in zip(family, holm([row["p"] for row in family])):
            row["p_holm"] = adjusted
            row["direction"] = ("favorece braço" if row["rank_biserial"] > 0 else "favorece controle"
                                ) if row["confirmatory"] and adjusted < config["statistics"]["alpha"] else ""
        tests.extend(family)
    return tests


def triangle_area(left, right):
    """Area of the intersection polygon, using clipping independent of the LP."""
    def cross(a, b):
        return a[0] * b[1] - a[1] * b[0]

    poly = list(left)
    if cross(right[1] - right[0], right[2] - right[0]) < 0:
        right = right[::-1]
    for a, b in zip(right, np.roll(right, -1, axis=0)):
        next_poly = []
        if not poly:
            break
        for start, end in zip(poly, poly[1:] + poly[:1]):
            u, v = cross(b - a, start - a), cross(b - a, end - a)
            if (u >= 0) != (v >= 0):
                next_poly.append(start + (end - start) * u / (u - v))
            if v >= 0:
                next_poly.append(end)
        poly = next_poly
    if len(poly) < 3:
        return 0.
    centered = np.asarray(poly) - poly[0]
    return abs(sum(cross(a, b) for a, b in zip(centered, np.roll(centered, -1, axis=0)))) / 2


def geometry_plot(output, selections, audit):
    for name in sorted({row["problem"] for row in selections}):
        chosen = [row for row in selections if row["problem"] == name and row["policy"] == "canonical"
                  and row["d"] == "2" and row["arm"] == "C"]
        if not chosen:
            continue
        with np.load(output / "payoff_matrices" / f"{name}_canonical.npz") as data:
            z, cells = data["Z_2"], data["candidates_2"]
        selected = [cells[int(row["candidate"])] for row in chosen]
        for (i, a), (j, b) in combinations(enumerate(selected, 1), 2):
            area = triangle_area(z[a], z[b])
            if area > 1e-10 * max(1., np.ptp(z, axis=0).prod()):
                raise ArithmeticError(f"{name}: positive intersection area {area}")
            audit.append(dict(problem=name, simplex_i=i, simplex_j=j, intersection_area=area))
        fig, ax = plt.subplots(figsize=(8.4, 4.3), constrained_layout=True)
        names = labels(name, len(z))
        counts = np.bincount(np.concatenate(selected), minlength=len(z))
        for i, cell in enumerate(selected):
            color = ("#176f60", "#b25349", "#3b63a2", "#9e713c")[i % 4]
            ax.fill(*z[cell].T, color=color, alpha=.18)
            ax.plot(*z[np.r_[cell, cell[0]]].T, color=color, lw=1.45,
                    label=f"{' · '.join(names[j] for j in cell)}   |   {float(chosen[i]['min_edge']):.3f}")
        ax.scatter(*z.T, c="#213042", s=29, zorder=3)
        shared = counts > 1
        if shared.any():
            ax.scatter(*z[shared].T, facecolors="none", edgecolors="#213042", lw=1.2, s=95,
                       zorder=4, label="Âncora compartilhada")
        offsets = [(9, -14), (-12, 5), (10, -16), (13, -13), (13, 9), (-10, 9),
                   (8, -10), (-12, -9)]
        for i, (label, point) in enumerate(zip(names, z)):
            offset = offsets[i] if name == "turning" else (6, 6)
            arrows = dict(arrowstyle="-", lw=.6, color="#53627a") if name == "turning" else None
            ax.annotate(label, point, xytext=offset, textcoords="offset points",
                        ha="left" if offset[0] > 0 else "right", va="center",
                        arrowprops=arrows, weight="semibold")
        ax.set_title("Torneamento · cobertura ótima em 2D" if name == "turning" else f"{name.upper()} · DESC em 2D",
                     loc="left", weight="bold")
        ax.set(xlabel="Componente espectral 1", ylabel="Componente espectral 2", aspect="equal")
        ax.margins(.18)
        ax.grid(alpha=.16)
        ax.legend(loc="upper center", bbox_to_anchor=(.5, -.15), ncols=2, frameon=False, fontsize=9)
        fig.savefig(output / "figures" / f"{name}_simplexes.png", dpi=180)
        plt.close(fig)


def verify_turning_optimum(output):
    """Check all triangles independently using intersection area, then enumerate triples."""
    with np.load(output / "payoff_matrices" / "turning_canonical.npz") as p:
        coordinates, cells, dist = p["Z_2"], p["candidates_2"], p["D_2"]
    tolerance = 1e-10 * max(1., np.ptp(coordinates, axis=0).prod())
    invalid = set()
    for i, j in combinations(range(len(cells)), 2):
        if triangle_area(coordinates[cells[i]], coordinates[cells[j]]) > tolerance:
            invalid.add((i, j))
    edges = [min(dist[a, b] for a, b in combinations(cell, 2)) for cell in cells]
    feasible = []
    for ids in combinations(range(len(cells)), 3):
        if len(np.unique(cells[list(ids)])) == len(coordinates) and invalid.isdisjoint(combinations(ids, 2)):
            feasible.append(ids)
    if not feasible:
        raise ArithmeticError("Independent 2D enumeration found no turning cover")
    winner = min(feasible, key=lambda ids: (-round(min(edges[i] for i in ids), 12),
                                            -round(sum(edges[i] for i in ids), 12), ids))
    write_csv(output / "turning_exhaustive_check.csv", [
        dict(triangle_pairs=len(cells) * (len(cells) - 1) // 2, positive_area_pairs=len(invalid),
             feasible_triples=len(feasible), objective_coverage=len(coordinates),
             area_tolerance=tolerance, min_edge=min(edges[i] for i in winner),
             sum_min_edges=sum(edges[i] for i in winner),
             subsets=" | ".join(",".join(labels("turning", len(coordinates))[j] for j in cells[i])
                                for i in winner)),
    ])
    return winner, len(feasible)


def metric_plot(output, rows, main):
    for name in sorted({row["problem"] for row in rows}):
        dataset = [row for row in rows if row["problem"] == name and row["d"] == main[name]]
        algorithms = sorted({row["algorithm"] for row in dataset})
        fig, axes = plt.subplots(2, len(algorithms), figsize=(4.15 * len(algorithms), 6),
                                 squeeze=False, constrained_layout=True)
        for col, algorithm in enumerate(algorithms):
            group = [row for row in dataset if row["algorithm"] == algorithm]
            arms = [arm for arm in ARM_ORDER if any(row["arm"] == arm for row in group)]
            for i, metric in enumerate(PRIMARY):
                ax = axes[i, col]
                rng = np.random.default_rng(673)
                for j, arm in enumerate(arms):
                    color = ARM_COLORS[ARM_ORDER.index(arm)]
                    v = np.array([row[metric] for row in group if row["arm"] == arm])
                    ax.scatter(j + rng.uniform(-.15, .15, len(v)), v, color=color, alpha=.39, s=13)
                    ax.plot([j - .22, j + .22], [v.mean()] * 2, color=color, lw=2.6)
                ax.set_xticks(range(len(arms)), arms, rotation=30)
                ax.grid(axis="y", alpha=.2)
                if i == 0:
                    ax.set_title(f"{algorithm} · {len({r['seed'] for r in group})} sementes", loc="left")
                if col == 0:
                    ax.set_ylabel("IGD+ normalizado ↓" if i == 0 else "Fração de hipervolume ↑")
        title = "Torneamento" if name == "turning" else name.upper()
        fig.suptitle(f"{title} · d={main[name]} · médias e resultados por semente",
                     x=.03, ha="left", weight="bold")
        fig.savefig(output / "figures" / f"{name}_metrics.png", dpi=155)
        plt.close(fig)


def validate_hv(output, rows, config):
    audit, seen = [], set()
    for row in rows:
        key = row["problem"], row["algorithm"], row["arm"]
        if (key in seen or row["problem"] not in ("turning", "dtlz2-m8", "dtlz5-m8")
                or row["arm"] not in ("A", "C") or not row["main_dimension"]):
            continue
        seen.add(key)
        with np.load(output / row["archive"]) as arch:
            f = arch[f"{row['array_prefix']}_F"][arch[f"{row['array_prefix']}_nd"]]
        with np.load(output / "reference_sets" / f"{row['problem']}.npz") as ref:
            normalized = (f - ref["ideal"]) / (ref["nadir"] - ref["ideal"])
        point = np.full(f.shape[1], config["hv_reference"])
        exact = float(hypervolume(normalized[np.all(normalized < point, axis=1)], ref=point))
        audit.append(dict(problem=row["problem"], algorithm=row["algorithm"], arm=row["arm"],
                          seed=row["seed"], exact=exact, estimated=row["hv"],
                          abs_error_fraction=abs(exact - row["hv"]) / point.prod()))
    write_csv(output / "hv_validation.csv", audit)


def exact_turning_hv(output, rows, config, bootstrap, phase):
    candidates = [r for r in rows if r["problem"] == "turning"]
    if not candidates:
        return []
    with np.load(output / "reference_sets" / "turning.npz") as ref:
        ideal = ref["ideal"]
        scale = ref["nadir"] - ideal
    point = np.full(len(ideal), config["hv_reference"])
    cube = point.prod()
    path = output / "turning_hv_exact.csv"
    fields = ("algorithm", "arm", "d", "seed")
    cache = {tuple(row[k] for k in fields): row for row in read_csv(path)} if path.exists() else {}
    exact_rows, checks = [], []
    for row in candidates:
        cached = cache.get(tuple(str(row[k]) for k in fields))
        if cached and float(cached["hv_estimated"]) == row["hv"]:
            hv = float(cached["hv_exact"])
        else:
            prefix = row["array_prefix"]
            with np.load(output / row["archive"]) as f:
                normalized = (f[f"{prefix}_F"][f[f"{prefix}_nd"]] - ideal) / scale
            hv = float(hypervolume(normalized[np.all(normalized < point, axis=1)], ref=point))
        exact_rows.append(dict(row, hv=hv, hv_fraction=hv / cube))
        checks.append(dict(algorithm=row["algorithm"], arm=row["arm"], d=row["d"], seed=row["seed"],
                           hv_exact=hv, hv_estimated=row["hv"],
                           fraction_error=(hv - row["hv"]) / cube))
    write_csv(path, checks)
    tests = [row for row in paired(exact_rows, bootstrap, config, phase) if row["metric"] == "hv_fraction"]
    write_csv(output / "turning_hv_exact_tests.csv", tests)
    return tests


def validate_archives(output, rows, config):
    cohorts = defaultdict(list)
    for row in rows:
        cohorts[row["archive"]].append(row)
    problems = {name: model(name, config) for name in {row["problem"] for row in rows}}
    audit = []
    for file, scenarios in cohorts.items():
        problem = problems[scenarios[0]["problem"]]
        baseline = next(row for row in scenarios if row["arm"] == "A")
        max_error = 0.
        with np.load(output / file) as archive:
            for row in scenarios:
                arm = row["arm"]
                prefix = row["array_prefix"]
                x, f, nd = (archive[f"{prefix}_{array}"] for array in ("X", "F", "nd"))
                expected = problem.evaluate(x, return_as_dictionary=True)
                np.testing.assert_allclose(expected["F"], f, rtol=1e-13, atol=1e-13)
                max_error = max(max_error, float(np.max(abs(f - expected["F"]))))
                assert np.all(x >= problem.xl - 1e-12) and np.all(x <= problem.xu + 1e-12), file
                if problem.has_constraints():
                    assert np.all(expected["G"] <= 1e-12), file
                _, indices = np.unique(f, axis=0, return_index=True)
                unique = f[indices]
                dominates = ((unique[:, None, :] <= unique).all(axis=2)
                             & (unique[:, None, :] < unique).any(axis=2))
                assert np.array_equal(f[nd][np.lexsort(f[nd].T[::-1])],
                                      unique[~dominates.any(axis=0)]), file
                assert tuple(map(int, row["sub_budgets"].split(","))) == split_budget(
                    row["evaluated"], row["q"]), file
                assert row["total_evals"] == row["evaluated"] + row["payoff_evals"] + len(x), file
                if arm == "C-cost":
                    assert row["total_evals"] == baseline["total_evals"], file
                else:
                    assert row["evaluated"] == config["main_budget"], file
                if arm != "B":
                    assert row["covered"] == problem.n_obj, file
        audit.append(dict(archive=file, scenarios=len(scenarios), max_objective_error=max_error))
    write_csv(output / "archive_validation.csv", audit)


def summary_lines(tests, question):
    groups = defaultdict(list)
    for row in tests:
        if row["question"] == question and row["confirmatory"] and not row["identical_search"]:
            key = tuple(row[x] for x in ("problem", "algorithm", "arm", "control", "d", "control_d"))
            groups[key].append(row["direction"])
    if not groups:
        return "Sem contrastes confirmatórios com buscas distintas."
    gains = sum(directions == ["favorece braço"] * 2 for directions in groups.values())
    losses = sum(directions == ["favorece controle"] * 2 for directions in groups.values())
    return (f"Em {len(groups)} contrastes confirmatórios distintos, as duas métricas favoreceram "
            f"o braço em {gains} e o controle em {losses} após Holm.")


def projection_audit(output, names):
    """Replace the spectral projection with original standardized coordinates."""
    records = []
    for name in names:
        with np.load(output / "payoff_matrices" / f"{name}_canonical.npz") as f:
            if "Z_2" not in f:
                continue
            normalized, projected = f["P_z"], f["Z_2"]
        _, _, pivots = qr(normalized, pivoting=True, mode="economic")
        obj = labels(name, len(projected))
        for transform, points in (("SVD", projected), ("original_columns", normalized[:, pivots[:2]])):
            geometry = build_geometry(points)
            covers = CoverSearch(geometry).minimum()
            selected = best_cover(covers, geometry.edges)
            records.append(dict(
                problem=name, transform=transform,
                columns=",".join(obj[i] for i in pivots[:2]) if transform == "original_columns" else "PC1,PC2",
                nondegenerate=len(geometry.subsets), q=len(selected) or "",
                minimum_covers=len(covers), min_edge=min(geometry.edges[list(selected)]) if selected else "",
                subsets=" | ".join(",".join(obj[j] for j in geometry.subsets[i]) for i in selected),
            ))
    write_csv(output / "projection_audit.csv", records)
    return records


def export_payoff(output, problem, objective_names):
    with np.load(output / "payoff_matrices" / f"{problem}_canonical.npz") as p:
        for array, suffix in (("P", "min"), ("P_physical", "physical")):
            if array in p:
                write_csv(output / "payoff_matrices" / f"{problem}_{suffix}.csv", [
                    dict(anchor=name, **dict(zip(objective_names, row)))
                    for name, row in zip(objective_names, p[array])])


def dtlz5_anchor_sensitivity(output, names, config):
    records = []
    for name in names:
        if not name.startswith("dtlz5-"):
            continue
        problem = model(name, config)
        m = problem.n_obj
        x = np.full((m, problem.n_var), .5)
        x[:-1, 0], x[-1, 0] = 1, 0
        # At x1=1, the first m-1 responses vanish for any g.
        x[:-1, m - 1:] += np.linspace(0, .5, m - 1)[:, None]
        payoff = problem.evaluate(x)
        np.testing.assert_allclose(payoff.diagonal(), 0, atol=1e-10)
        spec = decompose(payoff)
        d = spec.dimensions["ceil"]
        z = spec.project(d)
        geom = build_geometry(z)
        search = CoverSearch(geom)
        pool = search.minimum()
        cells = best_cover(pool, geom.edges)
        records.append(dict(problem=name, rank=spec.rank, effective_rank=spec.effective_rank, d=d,
                            candidates=len(geom.subsets), q_min=geom.lower_bound, q=len(cells) or "",
                            evaluations=len(x), status="optimal" if cells else "infeasible"))
        np.savez_compressed(output / "payoff_matrices" / f"{name}_nonpareto_ties.npz",
                            X=x, P=payoff, P_z=spec.normalized, Z=z, singular=spec.singular,
                            energy=spec.energy, candidates=np.asarray(geom.subsets),
                            selected=np.asarray([geom.subsets[i] for i in cells]), margins=geom.margins)
    if records:
        write_csv(output / "dtlz5_anchor_sensitivity.csv", records)
    return records


def turning_contrasts(tests):
    groups = defaultdict(dict)
    for record in tests:
        if record["problem"] == "turning" and record["d"] == 2 and record["arm"] in {"C", "C-cost"}:
            control = record["control"]
            if record["arm"] == "C" and control == "C":
                control = f"C em d={record['control_d']}"
            groups[record["algorithm"], record["arm"], control][record["metric"]] = record
    if not groups:
        return []
    table = ["### Diferenças emparelhadas no torneamento", "",
             "O sinal positivo indica ganho do braço da esquerda. Os valores entre colchetes são ICs "
             "bootstrap de 95%. O asterisco indica p ajustado < 0,05 na fase confirmatória.",
             "", "| Algoritmo | Braço vs. controle | n | Ganho IGD+ | Ganho fração HV |",
             "|---|---|---:|---:|---:|"]
    for (algorithm, treatment, control), entries in sorted(groups.items()):
        if control == "G":
            continue
        mid = []
        for metric in PRIMARY:
            row = entries[metric]
            mid.append(f"{row['mean_gain']:+.4f} [{row['ci_mean_low']:+.4f}, {row['ci_mean_high']:+.4f}]"
                       + (" *" if row["direction"] else ""))
        table.append(f"| {algorithm} | {treatment} vs. {control} | {row['n']} | {mid[0]} | {mid[1]} |")
    return [*table, ""]


def turning_quality(output, rows, tests, algorithms):
    """Summarize like-for-like results at the top of the report."""
    pairs = defaultdict(dict)
    for row in rows:
        if row["problem"] == "turning" and row["main_dimension"] and row["arm"] in {"A", "C-cost"}:
            pairs[row["algorithm"], row["seed"]][row["arm"]] = row
    pairs = {key: values for key, values in pairs.items() if len(values) == 2}
    if not pairs:
        return []

    exact_path = output / "turning_hv_exact.csv"
    exact = {(r["algorithm"], int(r["seed"]), r["arm"], int(r["d"])): float(r["hv_exact"])
             for r in read_csv(exact_path)} if exact_path.exists() else {}
    use_exact = all((algorithm, seed, arm, row["d"]) in exact
                    for (algorithm, seed), group in pairs.items() for arm, row in group.items())

    dimensions = {algorithm: group["C-cost"]["d"] for (algorithm, _), group in pairs.items()}
    stats = {(r["algorithm"], r["metric"]): r for r in tests
             if r["problem"] == "turning" and r["arm"] == "C-cost" and r["control"] == "A"
             and r["d"] == dimensions.get(r["algorithm"])}
    confirmed = all(stats.get((algorithm, metric), {}).get("direction") == "favorece braço"
                    for algorithm in algorithms for metric in PRIMARY)
    heading = ("A DESC melhora os três otimizadores no torneamento" if confirmed else
               "Ganho de qualidade no torneamento")
    lines = [f"## {heading}", "",
             "A comparação usa o mesmo número total de avaliações por semente, incluindo payoff e "
             "reavaliação dos arquivos. As setas indicam a passagem da otimização completa para a DESC. "
             "O IGD+ avalia a aproximação em relação à frente de referência. O hipervolume mede "
             "a região dominada no espaço dos oito objetivos originais.", "",
             f"| Algoritmo | IGD+ médio ↓ | {'HV exato' if use_exact else 'HV estimado'} médio ↑ | "
             "Sementes com ganho nas duas métricas |",
             "|---|---:|---:|---:|"]
    for algorithm in algorithms:
        scores = []
        for (algo, seed), group in sorted(pairs.items()):
            if algo == algorithm:
                a, c = group["A"], group["C-cost"]
                if a["total_evals"] != c["total_evals"]:
                    raise ArithmeticError("Unequal evaluation counts in the headline contrast")
                hv_a = exact[algo, seed, "A", a["d"]] if use_exact else a["hv"]
                hv_c = exact[algo, seed, "C-cost", c["d"]] if use_exact else c["hv"]
                scores.append([a["igd_plus"], c["igd_plus"], hv_a, hv_c])
        if scores:
            a_igd, c_igd, a_hv, c_hv = np.asarray(scores).T
            wins = int(np.count_nonzero((c_igd < a_igd) & (c_hv > a_hv)))
            lines.append(f"| {algorithm} | {a_igd.mean():.5f} → {c_igd.mean():.5f} | "
                         f"{a_hv.mean():.5f} → {c_hv.mean():.5f} | {wins}/{len(scores)} |")
    if confirmed:
        upper_p = max(r["p_holm"] for r in stats.values())
        lines += ["", f"Os seis contrastes confirmatórios favoreceram a DESC "
                  f"(Wilcoxon emparelhado, p ajustado por Holm ≤ {upper_p:.2g}). "
                  "O ganho também foi encontrado no protocolo de orçamento evolutivo fixo, "
                  "com 42.624 avaliações de evolução por método."]
    return [*lines, ""]


def measure_turning_setup(output):
    path = output / "turning_setup_time.csv"
    if path.exists():
        return read_csv(path)
    p = Turning()
    observations = []
    for trial in range(1, 4):
        start, cpu = perf_counter(), process_time()
        _, f, _, count, *_ = turning_anchors(p, "canonical")
        spec = decompose(f)
        end_svd = process_time()
        geometry = build_geometry(spec.project(spec.dimensions["ceil"]))
        chosen = best_cover(CoverSearch(geometry).minimum(), geometry.edges)
        stop_cpu, stop_wall = process_time(), perf_counter()
        if len(chosen) != 3:
            raise ArithmeticError("Turning setup timed a different selection")
        observations.append(dict(repeat=trial, evaluations=count, payoff_svd_cpu_s=end_svd - cpu,
                                 geometry_cpu_s=stop_cpu - end_svd, total_cpu_s=stop_cpu - cpu,
                                 elapsed_s=stop_wall - start))
    write_csv(path, observations)
    return observations


def turning_times(rows, setup):
    if not setup:
        return []
    before = float(np.median([float(r["total_cpu_s"]) for r in setup]))
    stages = defaultdict(dict)
    for row in rows:
        if row["problem"] == "turning" and row["main_dimension"] and row["arm"] in ("A", "C"):
            stages[row["algorithm"], row["seed"]][row["arm"]] = row
    grouped = defaultdict(list)
    for (algorithm, _), pair in stages.items():
        if len(pair) == 2:
            grouped[algorithm].append([pair[arm]["cpu_s"] for arm in ("A", "C")])
    result = ["## Custo computacional no torneamento", "",
              f"A preparação da DESC principal levou **{before:.3f} s** de CPU na mediana de três "
              "medições dedicadas. Inclui as âncoras, a SVD e a seleção exata. A coluna com preparação "
              "soma esse custo a uma primeira execução da DESC. A mesma seleção serve para outras "
              "sementes e algoritmos. Os tempos cobrem a preparação e a evolução.",
              "", "| Algoritmo | n | Evolução A (s) | Evolução C (s) | Primeira C com preparação (s) |",
              "|---|---:|---:|---:|---:|"]
    for algo, batch in sorted(grouped.items()):
        base, desc = np.mean(batch, axis=0)
        result.append(f"| {algo} | {len(batch)} | {base:.3f} | {desc:.3f} | {desc + before:.3f} |")
    return [*result, ""]


def write_report(output, rows, tests, selections, certificates, projection, setup, sensitivity, exact_hv,
                 metadata, expected):
    phase = metadata["identity"]["phase"]
    config = metadata["identity"]["config"]
    expected_cohorts = len(metadata["geometry"]) * len(metadata["identity"]["seeds"]) * len(config["algorithms"])
    actual = len({(r["problem"], r["algorithm"], r["seed"]) for r in rows})
    stage = "piloto exploratório" if phase == "pilot" else "fase final"
    lines = [
        "# Decomposição Espectral por Simplexos com Cobertura Completa",
        "",
        f"**{stage.capitalize()}**. {actual}/{expected_cohorts} blocos problema–algoritmo–semente "
        f"e {len(rows):,}/{expected:,} registros. Orçamento evolutivo nominal de {config['main_budget']:,} "
        "avaliações por método e semente.",
        "",
        *turning_quality(output, rows, tests, config["algorithms"]),
        "## Torneamento",
        "",
        "Os modelos são os quadráticos completos por OLS nos 19 ensaios codificados da aba Plan1 de "
        "`VRF_artigo.xlsx`. A bola experimental tem raio `2^(3/4)`. T, MTTF, ROI e OEE entram "
        "na minimização com sinal invertido. As soluções individuais satisfazem o certificado global "
        "quadrático de região de confiança. O custo registrado é de oito avaliações por payoff e "
        "a segunda política verifica empates de âncoras. [Estudo de Pereira et al.](https://doi.org/10.1016/j.engappai.2025.112510)",
        "",
    ]
    turning = next((r for r in certificates if r["problem"] == "turning" and r["d"] == "2"
                    and r["policy"] == "canonical"), None)
    if turning:
        chosen = [r for r in selections if r["problem"] == "turning" and r["policy"] == "canonical"
                  and r["d"] == "2" and r["arm"] == "C"]
        with np.load(output / "payoff_matrices" / "turning_canonical.npz") as data:
            energy = data["energy"]
        effective = np.exp(-np.sum(energy[energy > 0] * np.log(energy[energy > 0])))
        lines += [
            f"Posto efetivo de **{effective:.6f}**. As duas primeiras componentes retêm "
            f"**{100 * energy[:2].sum():.4f}%** da energia. O limite inferior de três triângulos foi atingido. "
            f"A busca enumerou {turning['disjoint_minimum_covers']} coberturas disjuntas de tamanho mínimo "
            f"entre {turning['candidates']} candidatos afim-independentes. A solução coincide com a "
            "referência preliminar, com Kp compartilhado. O mesmo ótimo foi obtido para as tolerâncias "
            "baricêntricas de 1e−9 a 1e−6. A interseção de cada par foi verificada também por recorte poligonal.",
            "",
            "| Objetivos | Menor aresta |",
            "|---|---:|",
            *[f"| {r['objectives'].replace(',', ', ')} | {float(r['min_edge']):.6f} |" for r in chosen],
            "",
            "![Âncoras e triângulos do torneamento](figures/turning_simplexes.png)",
            "",
        ]
    lines += ["### Métricas do torneamento na dimensão principal", "",
              "A tabela usa médias por semente. HV e a fração da caixa de HV são registrados separadamente.", "",
              "| Algoritmo | Braço | n | IGD+ | HV | Fração de HV |",
              "|---|---|---:|---:|---:|---:|"]
    groups = defaultdict(list)
    for row in rows:
        if row["problem"] == "turning" and row["main_dimension"]:
            groups[row["algorithm"], row["arm"]].append(row)
    for (algorithm, arm), group in sorted(groups.items()):
        metrics = [np.mean([r[k] for r in group]) for k in ("igd_plus", "hv", "hv_fraction")]
        lines.append(f"| {algorithm} | {arm} | {len(group)} | {metrics[0]:.5f} | "
                     f"{metrics[1]:.5f} | {metrics[2]:.5f} |")
    lines += [
        "",
        "Os valores preliminares fornecidos no pedido usaram outra implementação. A comparação numérica "
        "direta depende do conjunto de referência, da normalização, da medição de HV, da geração de direções "
        "e do tratamento da bola. Neste protocolo, essas escolhas são fixadas entre os braços.",
        "O PBI de MOEA/D recebe as respostas nas escalas físicas orientadas. A sensibilidade do "
        "PBI à escala é uma possível fonte de divergência em relação à implementação preliminar.",
        "",
        *turning_contrasts(tests),
        "## Geometria dos DTLZ",
        "",
        "| Instância | d pelo teto | q nesse d | d=2 |",
        "|---|---:|---:|---|",
    ]
    if exact_hv:
        pairs = {tuple(r[k] for k in ("algorithm", "arm", "d", "control", "control_d")): r
                 for r in tests if r["problem"] == "turning" and r["metric"] == "hv_fraction"}
        changed = [r for r in exact_hv if r["direction"] != pairs[
            tuple(r[k] for k in ("algorithm", "arm", "d", "control", "control_d"))]["direction"]]
        lines.insert(lines.index("## Geometria dos DTLZ"),
                     f"O HV exato foi recalculado para todos os arquivos do protocolo principal do torneamento. "
                     f"O contraste de HV mudou de interpretação confirmatória em {len(changed)} "
                     f"de {len(exact_hv)} comparações. Os detalhes constam de "
                     "`turning_hv_exact_tests.csv`.\n")
    for name, geo in sorted(metadata["geometry"].items()):
        if name == "turning":
            continue
        details = {int(r["d"]): r for r in certificates if r["problem"] == name and r["policy"] == "canonical"}
        desc = details[geo["main"]]["q_optimal"] or "inviável"
        alternative = details[2].get("q_optimal")
        if not alternative:
            alternative = "fora do posto" if details[2]["status"] == "rank_insufficient" else "inviável"
        lines.append(f"| {name.upper()} | {geo['main']} | {desc} | {alternative} |")
    lines += [
        "",
        "DTLZ1–4 têm payoff canônica simétrica. Os valores singulares repetidos tornam a orientação "
        "das projeções truncadas dependente da base Fourier e da ordem dos objetivos. "
        "O teto em d=m−1 gera um único simplexo com o mesmo conjunto de objetivos que A. "
        "No DTLZ5 canônico, as âncoras dos primeiros objetivos têm a mesma imagem e uma cobertura "
        "com segmentos de interiores disjuntos pode ser inviável. As duas políticas de âncoras dos DTLZ "
        "atingem o mínimo analítico; as tabelas registram casos em que a troca de política muda a geometria.",
        "",
    ]
    if sensitivity:
        outcomes = ", ".join(f"{r['problem'].upper()} com d={r['d']} e q={r['q'] or 'inviável'}"
                             for r in sensitivity)
        lines += [
            "Uma terceira política do DTLZ5 escolhe valores diferentes de g entre os minimizadores "
            f"individuais empatados. Com ela, o resultado foi {outcomes}. Parte dessas âncoras é "
            "dominada no espaço completo. Essa sensibilidade geométrica registra o efeito da "
            "não unicidade na payoff. As evoluções usam as âncoras canônicas.",
            "",
        ]
    lines += [
        "## Perguntas científicas",
        "",
    ]
    questions = [
        ("Cobertura completa", "cobertura completa", "C e B diferem também na alocação do orçamento por subproblema."),
        ("Interiores disjuntos", "interiores disjuntos", "Usa D com q igualado quando o mínimo irrestrito difere."),
        ("Max-min global", "agrupamento aleatório", "E sorteia uma cobertura admissível com o mesmo q de C. "
         "Na ausência de C, sorteia entre as coberturas irrestritas mínimas."),
        ("Quantidade de simplexos", "um simplexo a mais", "Q maximiza o mesmo critério entre coberturas disjuntas "
         "com q+1 células. O contraste envolve a alocação e a composição dos grupos."),
        ("Efeito das distâncias espectrais", "distâncias projetadas", "G usa a distância da payoff Z-score "
         "sem truncamento, com a compatibilidade ainda imposta na projeção. No torneamento d=2, C e G "
         "escolhem os mesmos grupos. Esse contraste isola a ordenação das arestas."),
        ("Dimensão espectral", "dimensão da DESC", "As métricas em d=1, 2 e 3 no torneamento complementam "
         "os certificados geométricos. Os DTLZ2 M5/M8 e DTLZ7 M8 também incluem ablações em d=2."),
        ("Custo total", "custo total igual", "C-cost iguala A inclusive nas reavaliações. "
         "Com q=3, a DESC em 42.624 usa 14.208 por simplexo e C-cost usa 42.520 na evolução."),
    ]
    for number, (title, question, detail) in enumerate(questions, 1):
        lines.append(f"{number}. **{title}.** {summary_lines(tests, question)} {detail}")
    if projection:
        lines += ["", "### Projeção por colunas originais", "",
                  "A auditoria sem SVD retém duas colunas padronizadas escolhidas por QR com pivoteamento. "
                  "Compara a viabilidade e as seleções geométricas. O braço G mede outra intervenção, na "
                  "qual apenas o escore de aresta muda durante a otimização.",
                  "", "| Instância | Projeção | Eixos | q | Coberturas mínimas |",
                  "|---|---|---|---:|---:|"]
        for row in projection:
            lines.append(f"| {row['problem']} | {row['transform']} | {row['columns']} | "
                         f"{row['q'] or 'inviável'} | {row['minimum_covers']} |")
        trial = [r for r in tests if r["control"] == "H"]
        if trial:
            lines += [
                "",
                "O controle H também foi executado no torneamento com o mesmo orçamento, d e q de C. "
                "Esse contraste foi acrescentado após o piloto e é exploratório. A tabela de diferenças "
                "emparelhadas mostra a variação em qualidade ao trocar a projeção.",
            ]
    lines += [
        "",
        *turning_times(rows, setup),
        "## Protocolo e limites",
        "",
        "- O Z-score usa desvio populacional e zera colunas constantes. A SVD usa somente a payoff. "
        "Entropia, energia acumulada, piso, arredondamento e teto constam de `spectral_analysis.csv`.",
        "- A busca enumera simplexos afim-independentes, resolve um LP baricêntrico por par candidato "
        "com caixas sobrepostas e testa q em ordem crescente. Dentro de q, R=q(d+1)−m é constante. "
        "Trocar a prioridade de R e do max-min após minimizar q produz o mesmo problema. "
        "Empates numéricos nas arestas são arredondados a 12 casas e desempatados pela soma e pelos índices. "
        "F minimiza a amplitude das menores arestas. O método escalável usa uma amostra limitada com "
        "células de triangulação e orçamento de nós. O CSV registra o incumbente e limites.",
        "- NSGA-II, NSGA-III e MOEA/D em lote usam população 48 por subproblema, sementes emparelhadas "
        "e direções Riesz por cardinalidade. No torneamento, uma projeção radial dos candidatos "
        "preserva a bola para os três algoritmos e cada arquivo final é checado pela restrição original. "
        "O avaliador vetorizado calcula todas as respostas a cada vetor de decisão e entrega ao algoritmo "
        "só as colunas do braço. A contagem mede vetores avaliados, com o custo de referência separado.",
        "- As métricas usam apenas as decisões distintas e os vetores globalmente não dominados nos objetivos "
        "originais. O HV usa referência comum 1,1 após normalização ideal–nadir, valor exato em 5D e "
        "estimador DZ2019-HW em 8D. A validação amostral do estimador está em `hv_validation.csv` quando "
        "gerada. A frente do torneamento é empírica, por Sobol na bola e na esfera. No DTLZ5, o IGD+ "
        "inclui o arco analítico e pontos empíricos candidatos à parte não degenerada. "
        "[Ishibuchi et al.](https://ci-labo-omu.github.io/assets/paper/pdf_file/multiobjective/IEEE_TEVC_Accepted_Paper_IMN.pdf)",
        "- ICs descritivos de 95% por bootstrap de sementes emparelhadas, teste bilateral de Wilcoxon "
        "e efeito bisserial por postos. Ganhos positivos favorecem o braço para ambas as métricas. Holm "
        "corrige por instância e algoritmo. Contrastes precisam de 20 pares para interpretação confirmatória. "
        "Diferenças de tempo de parede refletem também a concorrência da máquina.",
        "",
        "## Artefatos",
        "",
        "- `runs.csv`, `metrics_summary.csv` e `statistical_tests.csv` registram resultados, estimativas e contrastes.",
        "- `payoff_matrices/*.npz`, `anchors.csv`, `candidates.csv`, `selected_subsets.csv` e "
        "`geometry_certificate.csv` documentam a geometria. `intersection_areas.csv` valida as interseções 2D. "
        "`projection_audit.csv` registra o controle por colunas.",
        "- `solutions/*.npz` guarda decisões, valores originais, índices dos subproblemas e a máscara Pareto "
        "global identificada pelas colunas `archive` e `array_prefix`.",
        "- `reference_sets/*.npz`, `environment.json` e `scalable_comparison.csv` guardam referências, "
        "versões, parâmetros, sementes e a comparação com a busca limitada.",
    ]
    temporary = output / "report.tmp"
    temporary.write_text("\n".join(lines) + "\n", encoding="utf-8")
    temporary.replace(output / "report.md")


def analyze(output, check_hv, check_archives=False):
    with (output / "environment.json").open(encoding="utf-8") as stream:
        metadata = json.load(stream)
    config = metadata["identity"]["config"]
    phase = metadata["identity"]["phase"]
    rows = collect(output)
    geometry = metadata["geometry"]
    seeds = metadata["identity"]["seeds"]
    expected = sum(len(list(plan(seed, g, config))) for seed in seeds for g in geometry.values()
                   ) * len(config["algorithms"])
    rng = np.random.default_rng(config["statistics"]["bootstrap_seed"])
    boot = {n: rng.integers(n, size=(config["statistics"]["bootstrap_resamples"], n))
            for n in range(1, len(seeds) + 1)}
    summary, tests = summarize(rows, boot), paired(rows, boot, config, phase)
    extra_metrics = ("hv", "coverage_over_A", "coverage_by_A", "reference_evals", "geometry_wall_s",
                     "payoff_wall_s")
    # Reuse the established bootstrap summary for auxiliary indicators.
    metric_groups = defaultdict(list)
    for row in rows:
        key = tuple(row[k] for k in ("problem", "algorithm", "budget", "arm", "d", "q"))
        metric_groups[key].append(row)
    for (problem, algo, budget, arm, d, q), group in sorted(metric_groups.items()):
        for metric in extra_metrics:
            v = np.array([r[metric] for r in group])
            lo, hi = percentile_ci(v, boot[len(v)])
            summary.append(dict(problem=problem, algorithm=algo, budget=budget, arm=arm, d=d, q=q,
                                main_dimension=group[0]["main_dimension"], metric=metric, n=len(v),
                                mean=float(v.mean()), median=float(np.median(v)),
                                sd=float(v.std(ddof=1)) if len(v) > 1 else "",
                                mean_ci_low=lo, mean_ci_high=hi))
    write_csv(output / "metrics_summary.csv", summary)
    write_csv(output / "statistical_tests.csv", tests)
    control_path = output / "projection_control"
    if (control_path / "runs.csv").exists():
        control_runs = collect(control_path)
        main_rows = [r for r in rows if r["problem"] == "turning" and r["main_dimension"]
                     and r["arm"] in {"A", "C"}]
        control_tests = [r for r in paired(main_rows + [r for r in control_runs if r["arm"] == "H"],
                                           boot, config, phase)
                         if r["control"] == "H"]
        write_csv(control_path / "paired.csv", control_tests)
        tests.extend(control_tests)
        if check_archives:
            validate_archives(control_path, control_runs, config)
    selections = read_csv(output / "selected_subsets.csv")
    certificates = read_csv(output / "geometry_certificate.csv")
    (output / "figures").mkdir(exist_ok=True)
    audit = []
    geometry_plot(output, selections, audit)
    write_csv(output / "intersection_areas.csv", audit)
    if "turning" in geometry:
        ids, n = verify_turning_optimum(output)
        selected = [int(row["candidate"]) for row in selections if row["problem"] == "turning"
                    and row["policy"] == "canonical" and row["arm"] == "C" and row["d"] == "2"]
        certificate = next(row for row in certificates if row["problem"] == "turning"
                           and row["policy"] == "canonical" and row["d"] == "2")
        if list(ids) != selected or n != int(certificate["disjoint_minimum_covers"]):
            raise ArithmeticError("Independent area search disagrees with the LP certificate")
    for name, geo in geometry.items():
        export_payoff(output, name, labels(name, geo["m"]))
    projection = projection_audit(
        output, [name for name, geo in geometry.items() if "2" in geo["designs"]])
    setup = measure_turning_setup(output) if "turning" in geometry else []
    sensitivity = dtlz5_anchor_sensitivity(output, geometry, config)
    metric_plot(output, rows, {name: geo["main"] for name, geo in geometry.items()})
    if check_hv:
        validate_hv(output, rows, config)
    exact_hv = exact_turning_hv(output, rows, config, boot, phase) if check_hv else []
    if check_archives:
        validate_archives(output, rows, config)
    write_report(output, rows, tests, selections, certificates, projection, setup, sensitivity, exact_hv,
                 metadata, expected)
    print(f"{len(rows)} resultados de {expected}, {len(tests)} testes emparelhados", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--validate-hv", action="store_true")
    parser.add_argument("--validate-archives", action="store_true")
    args = parser.parse_args()
    analyze(args.output, args.validate_hv, args.validate_archives)
