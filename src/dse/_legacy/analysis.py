"""Summarize completed checkpoints and render the experimental report."""

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import yaml
from moocore import hypervolume
from scipy.stats import binomtest, rankdata, wilcoxon

from .experiment import collect, make_plan, write_csv

METRICS = ("igd_plus", "hv_fraction", "igd_arc", "igd_off_arc", "n_nondominated",
           "coverage_over_B", "coverage_by_B", "wall_s", "cpu_s", "search_total_cpu_s",
           "metrics_cpu_s", "evaluated", "payoff_evals", "verification_evals",
           "optimization_total_evals", "total_evals")
PRIMARY = METRICS[:2]


def percentile_ci(values, indices):
    return np.quantile(values[indices].mean(axis=1), [0.025, 0.975])


def holm(pvalues):
    pvalues = np.asarray(pvalues)
    order = np.argsort(pvalues, kind="stable")
    result = np.empty_like(pvalues)
    result[order] = np.minimum(1, np.maximum.accumulate(pvalues[order] * np.arange(len(order), 0, -1)))
    return result


def summarize(rows, bootstrap):
    groups = defaultdict(list)
    for row in rows:
        key = tuple(row[k] for k in ("problem", "algorithm", "budget", "arm", "d", "q"))
        groups[key].append(row)
    summary = []
    for (problem, algo, budget, arm, d, q), group in sorted(groups.items()):
        for metric in METRICS:
            values = np.array([row[metric] for row in group if metric in row])
            if not len(values):
                continue
            low, high = percentile_ci(values, bootstrap[len(values)])
            summary.append(dict(problem=problem, algorithm=algo, budget=budget, arm=arm, d=d, q=q,
                                main_dimension=group[0]["main_dimension"], metric=metric, n=len(values),
                                mean=values.mean(), median=np.median(values),
                                sd=values.std(ddof=1) if len(values) > 1 else "",
                                mean_ci_low=low if len(values) > 1 else "",
                                mean_ci_high=high if len(values) > 1 else ""))
    return summary


def paired(rows, bootstrap, config, phase):
    metric_margins = config["statistics"]["margins"]
    groups = defaultdict(lambda: defaultdict(dict))
    for row in rows:
        key = tuple(row[k] for k in ("problem", "algorithm", "budget"))
        groups[key][row["arm"], row["d"], row["q"]][row["seed"]] = row
    records = []
    for (problem, algo, budget), arms in sorted(groups.items()):
        main_d = next((d for arm, d, _ in arms if arm == "A"), None)
        table = []
        for treatment, runs in sorted(arms.items()):
            arm, d, q = treatment
            if arm == "A":
                comparisons = [("B", fixed, 1) for typ, fixed, _ in arms if typ == "B"]
            elif arm == "B" and d != main_d:
                comparisons = [("B", main_d, 1)]
            elif arm in {"C", "D", "E"}:
                comparisons = [("B", d, 1)]
            else:
                continue
            for spec in comparisons:
                if spec not in arms:
                    continue
                reference = arms[spec]
                seeds = sorted(runs.keys() & reference.keys())
                if not seeds:
                    continue
                confirmatory = phase == "final" and len(seeds) >= len(config["final_seeds"])
                for metric in PRIMARY:
                    losses = np.array([reference[s][metric] - runs[s][metric] for s in seeds])
                    if metric == "hv_fraction":
                        losses *= -1
                    losses = np.round(losses, decimals=12)
                    margin = metric_margins[metric]
                    nonzero = losses != 0
                    p_difference, effect = 1., 0.
                    if nonzero.any():
                        p_difference = float(wilcoxon(losses[nonzero], alternative="two-sided",
                                                      method="auto").pvalue)
                        ranks = rankdata(abs(losses[nonzero]))
                        effect = np.dot(ranks, np.sign(losses[nonzero])) / ranks.sum()
                    p_ni = binomtest(int(np.count_nonzero(losses < margin)), len(losses),
                                     .5, alternative="greater").pvalue
                    low, high = percentile_ci(losses, bootstrap[len(losses)])
                    table.append(dict(problem=problem, algorithm=algo, budget=budget,
                                      B_d=spec[1], comparator=arm, comparator_d=d, comparator_q=q,
                                      metric=metric, n=len(losses), confirmatory=confirmatory,
                                      mean_loss=losses.mean(), median_loss=np.median(losses),
                                      ci_mean_low=low, ci_mean_high=high, rank_biserial_loss=effect,
                                      margin=margin, p_difference=p_difference, p_noninferiority=p_ni))
        if table:
            # A single family per instance, algorithm and budget, across outcomes and tests.
            pvals = holm([row[key] for row in table for key in ("p_difference", "p_noninferiority")])
            alpha = config["statistics"]["alpha"]
            for row, p_diff, p_ni in zip(table, pvals[::2], pvals[1::2]):
                row.update(p_difference_holm=p_diff, p_noninferiority_holm=p_ni,
                           result_difference=("B melhor" if row["rank_biserial_loss"] < 0 else
                                              "Comparador melhor") if p_diff < alpha else "inconclusivo",
                           noninferior_B=bool(p_ni < alpha and row["confirmatory"]))
        records.extend(table)
    return records


def med(rows, metric):
    return float(np.median([row[metric] for row in rows]))


def geometry_figures(output, names, directory):
    ncols = min(4, len(names))
    nrows = (len(names) + ncols - 1) // ncols
    fig, plots = plt.subplots(nrows, ncols, figsize=(3.6 * ncols, 2.75 * nrows), squeeze=False,
                              layout="constrained")
    for i, (ax, name) in enumerate(zip(plots.flat, names)):
        with np.load(output / "payoff_matrices" / f"{name}_canonical.npz") as payoff:
            sigma, energy = payoff["singular"], payoff["energy"]
            x = np.arange(1, len(sigma) + 1)
            ax.bar(x, sigma, width=.55, color="#16677a")
            other = ax.twinx()
            other.plot(x, energy.cumsum(), "o-", mfc="white", color="#bb4b3d", ms=3)
            other.set_ylim(0, 1.05)
            ax.set(title=name.upper(), xticks=x, xlabel="Componente", ylabel="Valor singular")
            if i % ncols == ncols - 1:
                other.set_ylabel("Energia acumulada")
    for ax in list(plots.flat)[len(names):]:
        ax.axis("off")
    fig.savefig(directory / "espectro.png", dpi=165)
    plt.close(fig)

    with (output / "selected_subsets.csv").open(encoding="utf-8") as stream:
        selected = defaultdict(list)
        for row in csv.DictReader(stream):
            if row["policy"] == "canonical" and row["space"] == "spectral" and row["d"] == "2":
                selected[row["problem"]].append((int(row["sequence"]),
                                                [int(i[1:]) - 1 for i in row["objectives"].split(",")]))
    for name in selected:
        with np.load(output / "payoff_matrices" / f"{name}_canonical.npz") as payoff:
            points = payoff["Z_2"]
        fig, ax = plt.subplots(figsize=(5.5, 4.6), layout="constrained")
        colors = ("#1c7288", "#c34f42", "#496843", "#895f97")
        for index, subset in selected[name]:
            polygon = points[subset + subset[:1]]
            ax.fill(*polygon.T, alpha=.12, color=colors[index - 1])
            ax.plot(*polygon.T, label=f"Simplexo {index}", color=colors[index - 1])
        ax.scatter(*points.T, c="#152d36", zorder=4)
        for i, point in enumerate(points):
            ax.annotate(f"f{i+1}", point, xytext=(4, 4), textcoords="offset points",
                        fontsize=9)
        ax.set(title=name.upper(), xlabel="Componente 1", ylabel="Componente 2", aspect="equal")
        ax.legend(loc="best", fontsize=8)
        fig.savefig(directory / f"ancoras_{name}.png", dpi=165)
        plt.close(fig)


def experiment_figures(rows, config, directory):
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["problem"]].append(row)
    styles = {"A": ("#26333d", "o"), "B": ("#227184", "o"), "C": ("#d27544", "s"),
              "D": ("#726095", "^"), "E": ("#48814f", "D")}
    for problem, group in grouped.items():
        main_d = next(row["d"] for row in group if row["arm"] == "A")
        target_d = 2 if any(row["d"] == 2 for row in group) else main_d
        main_budget = config["main_budget"]
        for kind, xlabel in (("avaliacoes", "Avaliações evolutivas"), ("simplexos", "Simplexos (q)"),
                             ("tempo", "Tempo de CPU com payoff (s)")):
            fig, plots = plt.subplots(2, 3, figsize=(11, 6.1), squeeze=False, layout="constrained")
            fig.suptitle(f"{problem.upper()}  |  d={target_d} nos braços reduzidos")
            for i, metric in enumerate(PRIMARY):
                for j, algo in enumerate(config["algorithms"]):
                    ax = plots[i, j]
                    data = [r for r in group if r["algorithm"] == algo and
                            (r["d"] == target_d or r["arm"] == "A")]
                    if kind == "simplexos":
                        data = [r for r in data if r["arm"] in {"B", "C"} and r["budget"] == main_budget]
                    lines = defaultdict(lambda: defaultdict(list))
                    for row in data:
                        label = "B/C" if kind == "simplexos" else (
                            f"C q={row['q']}" if row["arm"] == "C" else row["arm"])
                        lines[label][row["q"] if kind == "simplexos" else row["budget"]].append(row)
                    for label, buckets in sorted(lines.items()):
                        x, y = [], []
                        for position, bucket in sorted(buckets.items()):
                            x.append(med(bucket, "search_total_cpu_s") if kind == "tempo" else position)
                            y.append(med(bucket, metric))
                        color, marker = styles[label[0]]
                        ax.plot(x, y, marker=marker, color=color, label=label, lw=1.3, ms=4,
                                alpha=.85 if label != "C q=4" else .55)
                    if data:
                        ax.legend(fontsize=7, frameon=False, ncol=2)
                    ax.set(title=algo if i == 0 else "", xlabel=xlabel,
                           ylabel=("IGD+" if i == 0 else "HV / volume de referência") if j == 0 else "")
                    ax.grid(alpha=.15)
            if kind == "simplexos" and not any(r["arm"] == "C" for r in group):
                plt.close(fig)
                continue
            fig.savefig(directory / f"{kind}_{problem}.png", dpi=155)
            plt.close(fig)


def hv_validation(rows, output, config):
    errors = []
    reference_point = config["hv_reference"]
    for row in rows:
        if not row["problem"].endswith("-m8"):
            continue
        with np.load(output / row["archive"]) as archive, np.load(
            output / "reference_sets" / f"{row['problem']}.npz"
        ) as ref:
            key = row["array_prefix"]
            f = archive[f"{key}_F"][archive[f"{key}_nd"]]
            f = (f - ref["ideal"]) / (ref["nadir"] - ref["ideal"])
            exact = hypervolume(f[np.all(f < reference_point, axis=1)], ref=reference_point)
        errors.append(abs(exact / reference_point**8 - row["hv_fraction"]))
    return errors


def scenario_table(rows, config):
    result = []
    groups = defaultdict(list)
    for row in rows:
        if row["budget"] == config["main_budget"]:
            groups[row["problem"], row["algorithm"]].append(row)
    for (problem, algorithm), group in sorted(groups.items()):
        full = [r for r in group if r["arm"] == "A"]
        if not full:
            continue
        d = 2 if any(r["d"] == 2 for r in group) else full[0]["d"]
        choices = {label: [r for r in group if r["arm"] == label and r["d"] == d]
                   for label in ("B", "D", "E")}
        choices["A"] = full
        for q in sorted({r["q"] for r in group if r["arm"] == "C" and r["d"] == d}):
            choices[f"C{q}"] = [r for r in group if r["arm"] == "C" and r["q"] == q and r["d"] == d]
        def cell(arm):
            arm_rows = choices.get(arm, [])
            return (f"{med(arm_rows, 'igd_plus'):.4f} / {med(arm_rows, 'hv_fraction'):.4f}"
                    if arm_rows else "—")
        result.append(f"| {problem.upper()} | {algorithm} | {d} | {len(full)} | "
                      + " | ".join(cell(arm) for arm in ("A", "B", "C2", "C3", "C4", "D", "E")) + " |")
    return result


def expected_rows(metadata, config):
    options = metadata["identity"]
    phase = options["phase"]
    budgets = options["budgets"]
    count = 0
    for name, (d, geometry, costs) in metadata["geometry"].items():
        geo = (d, {int(dim): selection for dim, selection in geometry.items()}, costs)
        plan = make_plan(name, phase, config[f"{phase}_seeds"][0], config, geo)
        count += sum(budgets is None or b in budgets for b, *_ in plan)
    return count * len(config["algorithms"]) * len(config[f"{phase}_seeds"])


def significant_cases(tests, config):
    main_budget = config["main_budget"]
    selected = [row for row in tests if row["budget"] == main_budget and row["confirmatory"]]
    groups = defaultdict(dict)
    for row in selected:
        key = tuple(row[k] for k in ("problem", "algorithm", "B_d", "comparator",
                                      "comparator_d", "comparator_q"))
        groups[key][row["metric"]] = row
    lines = []
    for key, cells in sorted(groups.items()):
        if not all(metric in cells for metric in PRIMARY):
            continue
        igd, hv = (cells[metric] for metric in PRIMARY)
        if key[3] == "A" and key[2] < int(key[0].split("-m")[1]) - 1 and all(
            cell["noninferior_B"] for cell in cells.values()
        ):
            status = "B superior nas duas métricas" if all(
                c["result_difference"] == "B melhor" for c in cells.values()
            ) else "B não inferior nas duas métricas"
        elif all(c["result_difference"] == "Comparador melhor" for c in cells.values()):
            status = "comparador superior nas duas métricas"
        elif all(c["result_difference"] == "B melhor" for c in cells.values()):
            status = "B superior nas duas métricas"
        else:
            continue
        problem, algorithm, d, arm, alt_d, q = key
        lines.append(f"| {problem.upper()} | {algorithm} | {d} | {arm}, d={alt_d}, q={q} | "
                     f"{status} | {igd['median_loss']:+.4f} | {hv['median_loss']:+.4f} |")
    return lines


def ablation_table(tests):
    pairs = defaultdict(dict)
    for row in tests:
        if row["confirmatory"]:
            key = tuple(row[key] for key in ("problem", "algorithm", "budget", "B_d",
                                             "comparator", "comparator_d", "comparator_q"))
            pairs[key][row["metric"]] = row
    results = defaultdict(lambda: np.zeros(4, dtype=int))
    for (problem, _, budget, d, comparator, alt_d, q), metrics in pairs.items():
        if len(metrics) != 2:
            continue
        m = int(problem.split("-m")[1])
        if comparator == "A" and d == m - 1:
            continue
        if comparator in {"D", "E"} and d == m - 1:
            continue
        cells = tuple(metrics.values())
        name = {"A": "Completo (A)", "B": "Outra dimensão de B", "C": f"Múltiplos (q={q})",
                "D": "Aleatório (D)", "E": "Sem projeção (E)"}[comparator]
        if comparator == "B":
            name += f", d={alt_d}"
        results[(budget, name)] += [1, all(c["result_difference"] == "B melhor" for c in cells),
                                    all(c["result_difference"] == "Comparador melhor" for c in cells),
                                    all(c["noninferior_B"] for c in cells)]
    return [f"| {budget} | {name} | {n} | {b} | {other} | {ni} |"
            for (budget, name), (n, b, other, ni) in sorted(results.items())]


def budget_sensitivity(tests):
    records = defaultdict(dict)
    for row in tests:
        if row["confirmatory"] and row["comparator"] == "C":
            key = tuple(row[item] for item in ("problem", "algorithm", "B_d", "comparator_q", "metric"))
            records[key][row["budget"]] = row["median_loss"]
    grouped = defaultdict(list)
    for (_, _, d, q, metric), budgets in records.items():
        if len(budgets) < 2:
            continue
        low, high = min(budgets), max(budgets)
        grouped[d, q, metric, low, high].append((budgets[low], budgets[high]))
    result = []
    for (d, q, metric, low, high), cells in sorted(grouped.items()):
        values = np.array(cells)
        grows = np.count_nonzero(values[:, 0] < values[:, 1] - 1e-10)
        changes = np.median(values[:, 0] - values[:, 1])
        result.append(f"| {d} | {q} | {metric} | {low} → {high} | {len(cells)} | "
                      f"{grows} | {changes:+.4f} |")
    return result


def main_conclusion(tests, metadata, config):
    match = defaultdict(dict)
    for row in tests:
        if row["confirmatory"] and row["budget"] == config["main_budget"]:
            key = tuple(row[col] for col in ("problem", "algorithm", "B_d", "comparator", "comparator_q"))
            match[key][row["metric"]] = row
    h1, h2 = defaultdict(list), []
    for (name, algorithm, d, arm, q), cells in match.items():
        if len(cells) != 2:
            continue
        metrics = tuple(cells.values())
        if arm == "A" and d < int(name.split("-m")[1]) - 1:
            mid = metadata["geometry"][name][0]
            method = "regra de teto" if d == mid else "dimensões reduzidas de sensibilidade"
            h1[method].append((name.upper(), algorithm, d, all(r["noninferior_B"] for r in metrics),
                               all(r["result_difference"] == "Comparador melhor" for r in metrics)))
        if arm == "C":
            h2.append((name.upper(), algorithm, d, q,
                       all(r["noninferior_B"] for r in metrics),
                       all(r["result_difference"] == "Comparador melhor" for r in metrics),
                       all(r["result_difference"] == "Comparador melhor" and
                           r["median_loss"] >= r["margin"] for r in metrics)))
    conclusion = []
    for method, comparisons in h1.items():
        ni = [f"{name} / {algo} / d={d}" for name, algo, d, viable, _ in comparisons if viable]
        failures = sum(fail for *_, fail in comparisons)
        text = f"Em {method}, B foi não inferior a A nas duas métricas em {len(ni)} de {len(comparisons)} "
        text += f"contrastes com redução efetiva. A foi superior nas duas em {failures}."
        if ni and len(ni) <= 10:
            text += " Cenários com não inferioridade incluem " + ", ".join(ni) + "."
        conclusion.append(text)
    if h2:
        simultaneously_ni = sum(ni for *_, ni, better, practical in h2)
        simultaneously_better = sum(better for *_, better, practical in h2)
        practical_cases = [f"{name} / {algo} / d={d} / q={q}"
                           for name, algo, d, q, ni, better, practical in h2 if practical]
        conclusion.append(f"Ao repartir as avaliações, C foi superior a B nas duas métricas em "
                          f"{simultaneously_better} de {len(h2)} contrastes geométricos. "
                          f"A diferença mediana atingiu ambas as margens predefinidas em "
                          f"{len(practical_cases)} contrastes. B foi não inferior em {simultaneously_ni}.")
        if practical_cases and len(practical_cases) <= 10:
            conclusion.append("Ganhos de magnitude igual ou superior às margens ocorreram em "
                              + ", ".join(practical_cases) + ".")
    return conclusion


def omitted_extremes(rows, main_budget):
    groups = defaultdict(dict)
    for row in rows:
        if row["budget"] == main_budget and (row["arm"] == "A" or
                                             (row["arm"] == "B" and row["d"] in {1, 2})):
            groups[row["problem"], row["algorithm"], row["seed"]][row["arm"], row["d"]] = row
    comparisons = defaultdict(list)
    for (problem, algorithm, _), group in groups.items():
        a = next((r for (arm, _), r in group.items() if arm == "A"), None)
        b = group.get(("B", 2), group.get(("B", 1)))
        if a is None or b is None:
            continue
        selected = {int(i[1:]) - 1 for i in b["subsets"].split(",")}
        a_min, b_min = (np.array(json.loads(r["nadir_regret"])) for r in (a, b))
        delta = b_min - a_min
        missing = list(set(range(len(delta))) - selected)
        if missing:
            comparisons[problem, algorithm].append([delta[list(selected)].mean(), delta[missing].mean()])
    return [f"| {problem.upper()} | {algorithm} | {len(values)} | {kept:+.4f} | {lost:+.4f} |"
            for (problem, algorithm), values in sorted(comparisons.items())
            for kept, lost in [np.median(np.asarray(values), axis=0)]]


def report(output, config, metadata, rows, tests, errors):
    phase = metadata["identity"]["phase"]
    expected = expected_rows(metadata, config)
    complete = len(rows) == expected
    stage = ("Piloto concluído" if complete else "Piloto em execução") if phase == "pilot" else (
        "Experimento final concluído" if complete else "Resultados parciais do experimento final")
    names = list(metadata["geometry"])
    rows_main = [r for r in rows if r["budget"] == config["main_budget"]]
    d5 = [r for r in rows_main if r["problem"].startswith("dtlz5") and r["arm"] in {"A", "B"}]
    planned_cohorts = len(names) * len(config["algorithms"]) * len(config[f"{phase}_seeds"])
    content = [
        "# Validação do simplexo espectral max-min", "",
        f"**{stage}.** {len(rows):,} de {expected:,} registros e "
        f"{len(set(r['archive'] for r in rows))} de {planned_cohorts} blocos "
        "problema–algoritmo–semente, com estatísticas calculadas a partir dos artefatos gravados.", "",
        "## Disponibilidade do torneamento", "",
        "A revisão local `.docx_review_1607/review.pdf`, pp. 54–55 (57–58 do PDF), "
        "identifica as respostas e o domínio codificado `xᵀx ≤ (2^(3/4))²`. "
        "T, MTTF, ROI e OEE são maximizadas. WR, Ra, Rt e Kp são minimizadas. "
        "Faltam o arquivo original com os dez coeficientes por resposta (80 no total) "
        "e a tabela CCD de Pereira et al. com as oito respostas por ensaio. Também faltam "
        "o código do ajuste, a tabela de âncoras e os arquivos de referência prévia da revisão "
        "para reproduzir os resultados internos. A publicação fornece no resumo um ponto físico "
        "de verificação com oito respostas. A tese de Campos documenta o delineamento de origem. "
        "O torneamento ficou bloqueado pelos insumos do modelo. "
        "[Pereira et al.](https://doi.org/10.1016/j.engappai.2025.112510) · "
        "[Campos](https://repositorio.unifei.edu.br/jspui/bitstream/123456789/127/1/tese_campos_2015.pdf)", "",
        "## Protocolo", "",
        "- DTLZ1/2/3/4/5/7 originais do pymoo, com 5 e 8 objetivos. "
        "As caudas têm respectivamente 5, 10, 10, 10, 10 e 20 variáveis e DTLZ4 usa α=100. "
        "As âncoras analíticas foram avaliadas no mesmo código do benchmark e checadas "
        "contra os mínimos individuais. Nenhuma amostra da frente entrou na SVD. "
        "[Deb et al.](https://sop.tik.ee.ethz.ch/pisa/variators/dtlz/index.html)", "",
        "- Z-score populacional, tolerância relativa `1e-10` com piso de escala 1 para colunas "
        "constantes, novo centramento e truncamento numérico de valores singulares menores que "
        "`1e-10 × σ₁`. Dimensão principal por teto do posto efetivo, com sensibilidades por "
        "piso, inteiro mais próximo e dimensões fixas 1, 2, 3 e m−1, onde o posto permite. "
        "Em subespaços singulares repetidos, a base fixa é obtida projetando cossenos e senos "
        "discretos na ordem dos objetivos e ortonormalizando. Projeções truncadas nesses "
        "subespaços dependem dessa convenção e da ordem dos objetivos.", "",
        "- Max-min exaustivo, empate lexicográfico com tolerância de `1e-10 × max(1, aresta)`. "
        "Braço C usa os mesmos escores e adiciona candidatos em ordem decrescente, com "
        "exclusão por interseção estrita de interiores via programação linear baricêntrica. "
        "Interseções de fronteira podem ocorrer. O limite predefinido foi q=4. "
        "Dimensões inviáveis e sequência admissível constam da tabela de subconjuntos.", "",
        "- População 48, inicialização uniforme na caixa, SBX com η=15, 30 e 20 para "
        "NSGA-II, NSGA-III e MOEA/D, respectivamente. Probabilidade de cruzamento 0,9 no "
        "NSGA-II e 1 nos demais. Mutação polinomial η=20 e probabilidade por variável 1/n. "
        "NSGA-III e a implementação oficial em lote `ParallelMOEAD` usam 48 direções "
        "Riesz por cardinalidade. MOEA/D usa PBI com θ=5, 15 vizinhos e probabilidade 0,9 "
        "de seleção local. A semente inicial é emparelhada entre braços e subproblemas. "
        "O sorteio do braço D deriva de um fluxo independente por semente. "
        "[pymoo](https://pymoo.org/misc/reference_directions.html) · "
        "[MOEA/D em lote](https://github.com/anyoptimization/pymoo/blob/main/pymoo/algorithms/moo/moead.py)", "",
        "- Uma avaliação corresponde a um vetor de decisão. O avaliador original calcula "
        "o vetor completo DTLZ e o otimizador recebe as colunas escolhidas. Assim, a economia "
        "medida é de busca e seleção. A payoff custa m avaliações por aplicação de B/C/E, "
        "com tempo analítico medido em separado. A e D dispensam essa construção. "
        "Divisão inteira uniforme, com resto nos primeiros subconjuntos. Orçamentos que "
        "interrompem uma geração usam o prefixo dos filhos e a sobrevivência daquele prefixo. "
        "Trajetórias idênticas são reutilizadas. Cada orçamento tem sua população final "
        "reavaliada no espaço completo. As métricas usam os vetores não dominados distintos, "
        "e a referência tem seu próprio contador de preparação.", "",
        "- IGD+ com normalização fixa ideal–nadir e HV com referência 1,1 em cada objetivo. "
        "A fração HV normaliza pelo volume da caixa de referência. HV exato em cinco "
        "objetivos e estimador determinístico DZ2019-HW com 4.096 amostras em oito. A "
        "cobertura por dominância estrita usa B da mesma dimensão e semente. Referências "
        "independentes por Sobol no simplexo DTLZ1, ortante esférico DTLZ2/3/4 e todas as "
        "regiões desconectadas DTLZ7. DTLZ5 combina o arco analítico com uma amostra "
        "empírica fora do arco, obtida pela imagem de g e dos ângulos e filtrada por "
        "dominância. O peso de cada parte no IGD+ é de 50%. As métricas separadas permitem "
        "verificar a sensibilidade a essa escolha. "
        "[Componentes de DTLZ7](https://sop.tik.ee.ethz.ch/download/supplementary/testproblems/dtlz7/index.html) · "
        "[Parte não degenerada do DTLZ5](https://ci-labo-omu.github.io/assets/paper/pdf_file/multiobjective/IEEE_TEVC_Accepted_Paper_IMN.pdf)", "",
        "- No protocolo final, IC de 95% bootstrap para médias e diferenças emparelhadas. "
        "Wilcoxon para diferença bilateral, efeito bisserial por postos, e teste exato "
        "de sinais para não inferioridade da perda mediana. A margem foi 0,01 no IGD+ "
        "normalizado e 0,01 da caixa de HV, fixada antes das execuções. Holm abrange "
        "comparações e métricas em cada problema × algoritmo × orçamento. Um ganho de "
        "qualidade depende de seu tamanho, sinal e consistência nas duas métricas. Os "
        "ICs descritivos são marginais. A confirmação exige as 20 sementes finais.", "",
        f"Ambiente registrado em `environment.json`. Python {metadata['python'].split()[0]}, "
        f"pymoo {metadata['versions']['pymoo']}, moocore {metadata['versions']['moocore']}, "
        f"{metadata['logical_processors']} processadores lógicos. O host é um Intel Core i5-12400F "
        "com 6 núcleos e 16 GB de RAM. Os tempos de CPU são por trajetória. O tempo de parede "
        "por método é a soma dos trechos de busca e sofre influência da execução concorrente.", "",
        "## Diagnóstico espectral e significado das ablações", "",
        "| Instância | d principal | q permitido por d |", "|---|---:|---|",
    ]
    conclusion = main_conclusion(tests, metadata, config)
    if conclusion:
        content[4:4] = ["## Conclusão em 42.624 avaliações", "",
                        *[text for paragraph in conclusion for text in (paragraph, "")]]
    for name, (d, geometry, _) in metadata["geometry"].items():
        q = ", ".join(f"{dim} → {len(sequence)}" for dim, (sequence, _) in geometry.items())
        content.append(f"| {name.upper()} | {d} | {q} |")
    content += [
        "", "Para DTLZ1–4, as âncoras canônicas nos eixos produzem espectro isotrópico "
        "e posto m−1. Em DTLZ7 as âncoras associadas a cada mínimo também mantêm o posto m−1 "
        "sob o teto. Em ambos os casos, d=m−1 implica que A, B, D e E usam os mesmos m "
        "objetivos e a mesma trajetória por semente. Portanto, só as dimensões fixas e "
        "alternativas de arredondamento testam redução real nesses casos.", "",
        "DTLZ5 tem duas âncoras distintas para m objetivos, pois minimizar qualquer "
        "um dos primeiros m−1 permite alcançar o mesmo extremo. O max-min é definido "
        "com d=1, e o maior segmento contém as outras âncoras. Isso inviabiliza q>1 e d=2 "
        "pela geometria da payoff. A referência empírica fora do arco testa a extrapolação "
        "de uma escolha que reconhece apenas dois extremos.", "",
        "Os ótimos individuais de DTLZ1–4 e DTLZ7 têm realizações múltiplas. A política "
        "alternativa de compartilhar ótimos válidos preserva a diagonal ótima e reduz "
        "o posto a um. As duas matrizes permitem reproduzir esse teste. Assim, o posto "
        "efetivo mede o espectro das âncoras escolhidas e depende da regra que escolhe "
        "entre ótimos individuais empatados.", "",
        "Uma projeção de posto completo preserva todas as distâncias da payoff normalizada. "
        "Comparar B e E nesse regime é um controle de identidade. Reduzir d produz uma "
        "comparação informativa quando as duas regras escolhem subconjuntos diferentes.", "",
        "## Orçamento principal", "",
        "Cada célula é a mediana de IGD+ / fração de HV em 42.624 avaliações. Para comparar "
        "reduções reais, a tabela usa d=2 onde viável e d=1 em DTLZ5. O controle A sempre "
        "otimiza todos os objetivos.", "",
        "| Instância | Algoritmo | d | n | A | B | C q=2 | C q=3 | C q=4 | D | E |",
        "|---|---|---:|---:|---|---|---|---|---|---|---|",
        *scenario_table(rows, config), "",
    ]
    if errors:
        content += [f"No piloto de oito objetivos, a diferença absoluta entre HV exato e "
                    f"aproximado teve mediana {np.median(errors):.5f} e máximo {max(errors):.5f} "
                    "da caixa de referência.", ""]
    if d5:
        content += ["## Sensibilidade à referência do DTLZ5", "",
                    "| Instância | Algoritmo | A arco | B arco | A fora do arco | B fora do arco |",
                    "|---|---|---:|---:|---:|---:|"]
        for name in sorted({r["problem"] for r in d5}):
            for algo in config["algorithms"]:
                a, b = ([r for r in d5 if r["problem"] == name and r["algorithm"] == algo and r["arm"] == arm]
                        for arm in ("A", "B"))
                if a and b:
                    vals = [med(p, m) for m in ("igd_arc", "igd_off_arc") for p in (a, b)]
                    content.append(f"| {name.upper()} | {algo} | " + " | ".join(f"{v:.5f}" for v in vals) + " |")
        content += [""]
    cases = significant_cases(tests, config)
    content += ["## Comparações estatísticas", ""]
    if cases:
        content += ["Comparações confirmatórias prioritárias em 42.624 avaliações. "
                    "A perda é positiva quando B piora. Os contrastes completos, incluídos os "
                    "casos discordantes entre métricas, estão em `statistical_tests.csv`.", "",
                    "| Instância | Algoritmo | d de B | Comparador | Resultado | Perda IGD+ | Perda HV |",
                    "|---|---|---:|---|---|---:|---:|", *cases, ""]
    else:
        content += ["Sem contrastes confirmatórios de redução que satisfaçam os critérios "
                    "de ambas as métricas nesta extração. O arquivo de testes inclui as "
                    "estimativas exploratórias por configuração.", ""]
    ablations = ablation_table(tests)
    if ablations:
        content += ["## Síntese das ablações por orçamento", "",
                    "Contagem de contrastes com 20 sementes. Cada coluna de resultado exige "
                    "concordância das duas métricas. As contagens de não inferioridade incluem "
                    "casos de superioridade. A comparação com outra dimensão usa a dimensão "
                    "principal como B. Foram removidos os controles que usam todos os objetivos "
                    "nos contrastes A, D e E.", "",
                    "| Avaliações | Comparador | Contrastes | B superior | Comparador superior | B não inferior |",
                    "|---:|---|---:|---:|---:|---:|", *ablations, ""]
    sensitivity = budget_sensitivity(tests)
    if sensitivity:
        content += ["## Efeito da divisão sob orçamento menor", "",
                    "Para cada d, q e métrica, a tabela conta quantas perdas medianas de B "
                    "diminuíram quando o orçamento foi reduzido. A última coluna traz a "
                    "mediana da diferença da perda entre orçamento menor e maior.", "",
                    "| d | q | Métrica | Orçamentos | Contrastes | Perda de B diminuiu | Diferença |",
                    "|---:|---:|---|---|---:|---:|---:|", *sensitivity, ""]
    extreme = omitted_extremes(rows, config["main_budget"])
    if extreme:
        content += ["## Perda de extremos", "",
                    "Diferença B menos A nos mínimos normalizados por objetivo. A tabela "
                    "traz a mediana das médias por grupo de objetivos selecionados ou omitidos, "
                    "em d=2 onde viável e d=1 no DTLZ5. Valores positivos indicam que B "
                    "chegou menos perto do mínimo individual naquela categoria.", "",
                    "| Instância | Algoritmo | n | Selecionados | Omitidos |",
                    "|---|---|---:|---:|---:|", *extreme, ""]
    content += [
        "## Orçamento total e limites da inferência", "",
        "Para oito objetivos, A e B com 48 soluções consomem 42.672 e 42.680 avaliações "
        "no orçamento principal quando se inclui a reavaliação final. C com q=2 consome "
        "42.728 avaliações. Antes da verificação, B e C consomem 42.632. Em cinco objetivos, "
        "o acréscimo de payoff é cinco. A tabela de execuções contabiliza também a "
        "referência comum. Os valores em `search_total_cpu_s` incluem a payoff. O "
        "número de soluções disponíveis para C antes da não dominância cresce com q, "
        "o que pode aumentar a cobertura sem significar maior convergência de cada "
        "subproblema. A normalização preserva as escalas entre braços.", "",
        "A hipótese de competitividade de uma redução depende dos contrastes de B "
        "com A nas duas métricas e das margens pré-especificadas. A identidade no posto "
        "completo oferece um limite de verificação. A hipótese sobre dividir o orçamento "
        "usa C contra B com a mesma dimensão, incluindo as curvas de 10.656 a 85.248 "
        "avaliações quando disponíveis. As perdas e extremos normalizados por objetivo "
        "em `runs.csv` ajudam a localizar os compromissos ausentes. A parte fora do arco "
        "de DTLZ5 é empírica e sua cobertura depende da amostragem. A generalização ao "
        "torneamento fica condicionada aos modelos originais e sua validação.", "",
        "Em DTLZ1–4, uma redução estrita pode zerar todos os objetivos retidos em um "
        "eixo omitido. Isso transforma uma frente extensa em um ótimo simultâneo no "
        "espaço reduzido, mesmo que os objetivos omitidos sejam altos. Quando a geometria "
        "angular já zera os objetivos retidos, a penalização de convergência da cauda "
        "também perde influência sobre a seleção. Em DTLZ7, se fₘ é omitido, a busca "
        "pelos primeiros objetivos ignora a penalização da cauda. Quando fₘ é retido, "
        "a busca favorece os máximos de h das coordenadas omitidas e pode deixar "
        "componentes desconectados sem representação. Em DTLZ5, o posto da payoff "
        "reflete os dois extremos e pode deixar de representar diferenças entre os "
        "primeiros m−1 objetivos na parte fora do arco.", "",
        "## Arquivos", "",
        "- [Execuções](runs.csv), [resumos](metrics_summary.csv) e [testes](statistical_tests.csv).",
        "- [Espectro](spectral_analysis.csv), [subconjuntos e arestas](selected_subsets.csv), "
        "[matrizes e âncoras](payoff_matrices/) e [figuras](figures/).",
        "- As colunas `archive` e `array_prefix` identificam cada arquivo NPZ e suas "
        "matrizes `_X`, `_F`, máscara `_nd` e rótulos de componente `_component`.",
    ]
    temporary = output / "report.tmp"
    temporary.write_text("\n".join(content) + "\n", encoding="utf-8")
    temporary.replace(output / "report.md")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--skip-figures", action="store_true")
    parser.add_argument("--validate-hv", action="store_true")
    args = parser.parse_args()
    output = args.output.resolve()
    config = yaml.safe_load((output / "experiment_config.yaml").read_text(encoding="utf-8"))
    metadata = json.loads((output / "environment.json").read_text(encoding="utf-8"))
    rows = collect(output)
    if not rows:
        raise SystemExit("No completed cohorts to analyze")
    for row in rows:
        if not sum(map(int, row["sub_budgets"].split(","))) == row["evaluated"] == row["budget"]:
            raise ArithmeticError(f"Invalid evaluation count in {row['archive']}")
    nmax = len(config[f"{metadata['identity']['phase']}_seeds"])
    rng = np.random.default_rng(config["statistics"]["bootstrap_seed"])
    bootstrap = {n: rng.integers(0, n, size=(config["statistics"]["bootstrap_resamples"], n))
                 for n in range(1, nmax + 1)}
    summary = summarize(rows, bootstrap)
    tests = paired(rows, bootstrap, config, metadata["identity"]["phase"])
    write_csv(output / "metrics_summary.csv", summary)
    write_csv(output / "statistical_tests.csv", tests)
    if not args.skip_figures:
        figures = output / "figures"
        figures.mkdir(exist_ok=True)
        geometry_figures(output, list(metadata["geometry"]), figures)
        experiment_figures(rows, config, figures)
    errors = hv_validation(rows, output, config) if args.validate_hv else []
    report(output, config, metadata, rows, tests, errors)
    print(f"{len(rows)} runs, {len(summary)} summary rows, {len(tests)} comparisons")


if __name__ == "__main__":
    main()
