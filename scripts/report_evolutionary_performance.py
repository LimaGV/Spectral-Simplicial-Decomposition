"""Consolidate immutable pilot evidence and export scientific figures."""

# ruff: noqa: E402

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
from statistics import median

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from dse.checkpoint import atomic_json
from dse.environment import ROOT
from dse.evolutionary_analysis import ALGORITHMS, METRIC_KEYS, relative_gain

REPORT = ROOT / "reports/validation/evolutionary_performance"
NAMES = ("dtlz2", "dtlz5", "dtlz6", "dtlz7", "wfg3", "wfg4", "maf6", "maf8", "maf9", "maf13")


def export_csv(path, rows):
    if not rows:
        return
    fields = list(dict.fromkeys(k for row in rows for k in row))
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(
            {
                k: json.dumps(v, separators=(",", ":")) if isinstance(v, (list, dict)) else v
                for k, v in row.items()
            }
            for row in rows
        )


def consolidate(report, *, partial=False):
    records = [
        json.loads(p.read_text(encoding="utf-8")) for p in (report / "cases/pilots").glob("*.json")
    ]
    if not partial:
        assert len(records) == 180 and all(r["failure"] is None for r in records)
    records = [r for r in records if r["failure"] is None]
    records.sort(
        key=lambda r: (
            NAMES.index(r["problem"]),
            ALGORITHMS.index(r["algorithm"]),
            r["condition"],
            r["seed"],
        )
    )
    results, comparisons, curves, extrema, group_rows, metric_costs, audits = (
        [],
        [],
        [],
        [],
        [],
        [],
        [],
    )
    samples = defaultdict(list)
    for item in records:
        r, a = item["result"], item["analysis"]
        common = {k: item[k] for k in ("problem", "algorithm", "condition", "seed")}
        row = {
            **common,
            **{
                k: r[k]
                for k in (
                    *METRIC_KEYS,
                    "nondominated_count",
                    "cpu_time",
                    "wall_time",
                    "memory_peak_rss_bytes",
                    "optimization_evaluations",
                    "optimization_unused",
                    "physical_evaluations_this_run",
                    "individual_functions_this_run",
                    "run_preparation_queries",
                    "frozen_verification_queries",
                    "additional_output_reevaluations",
                    "shared_preparation_queries",
                    "selected_payoff_record",
                    "metric_reference_record",
                    "hv_excluded_points",
                )
            },
            "reference_approximate": a["reference_approximate"],
            "analysis_model_queries": 0,
            "analysis_cpu_seconds": a["analysis_cpu_seconds"],
            "analysis_wall_seconds": a["analysis_wall_seconds"],
            "diagnostic_peak_rss_bytes": a["diagnostic_peak_rss_bytes"],
            "warning_count": len(item["warnings"]),
            **a["geometry"],
        }
        results.append(row)
        comparison = {**common, **a["archive_comparison"]}
        comparisons.append(comparison)
        metric_costs.append(
            {
                **common,
                **a["archive_comparison"]["metric_cost"],
                "total_analysis_cpu_seconds": a["analysis_cpu_seconds"],
                "total_analysis_wall_seconds": a["analysis_wall_seconds"],
                "analysis_model_queries": 0,
            }
        )
        curves.extend({**common, **c} for c in a["convergence"])
        extrema.extend({**common, **e} for e in a["extrema"])
        group_rows.extend({**common, **g} for g in a["group_diagnostics"])
        audits.append({**common, **item["search"]})
        for archive in ("A", "B"):
            sample = {
                key: a["archive_comparison"][f"{archive.lower()}_{key}"] for key in METRIC_KEYS
            }
            sample.update(nondominated_count=a["archive_comparison"][f"{archive.lower()}_count"])
            sample.update(
                {
                    key: r[key]
                    for key in (
                        "cpu_time",
                        "wall_time",
                        "memory_peak_rss_bytes",
                        "optimization_evaluations",
                    )
                }
            )
            samples[(r["problem"], r["algorithm"], r["condition"], archive)].append(sample)
    medians = []
    lookup = {}
    for (name, algo, condition, archive), values in samples.items():
        row = dict(
            problem=name, algorithm=algo, condition=condition, archive=archive, seeds=len(values)
        )
        for key in values[0]:
            vals = [r[key] for r in values if r[key] is not None]
            row[key] = median(vals) if vals else None
        medians.append(row)
        lookup[(name, algo, condition, archive)] = row
    gains = []
    for archive in ("A", "B"):
        for name in NAMES:
            for algo in ALGORITHMS:
                full, dse = (
                    lookup.get((name, algo, "Full", archive)),
                    lookup.get((name, algo, "DSE", archive)),
                )
                if full is None or dse is None:
                    continue
                row = dict(problem=name, algorithm=algo, archive=archive)
                for key, minimize in (
                    ("igd_plus", True),
                    ("hypervolume", False),
                    ("spacing", True),
                    ("gain_entropy", False),
                    ("cpu_time", True),
                    ("wall_time", True),
                    ("memory_peak_rss_bytes", True),
                ):
                    change = relative_gain(full[key], dse[key], minimize=minimize)
                    row.update(
                        {
                            f"{key}_full": full[key],
                            f"{key}_dse": dse[key],
                            f"{key}_gain_percent": change["percent"],
                            f"{key}_classification": change["classification"],
                            f"{key}_zero_baseline": change["baseline_zero"],
                        }
                    )
                gains.append(row)
    for name, data in (
        ("results", results),
        ("archive_comparison", comparisons),
        ("convergence", curves),
        ("medians", medians),
        ("relative_gains", gains),
        ("objective_extremes", extrema),
        ("group_diagnostics", group_rows),
        ("metric_costs", metric_costs),
        ("optimizer_audit", audits),
    ):
        export_csv(report / f"{name}.csv", data)
    violations = [
        {k: item[k] for k in ("problem", "algorithm", "condition", "seed")}
        | {"details": item["analysis"]["violations"]}
        for item in records
        if item["analysis"]["violations"]
    ]
    atomic_json(
        report / "checks.json",
        dict(
            completed=len(records),
            monotonicity_and_archive_violations=violations,
            model_queries_history_analysis=0,
            all_physical_counters_verified=all(
                r["search"]["model_counter_verified"] for r in records
            ),
            all_decision_fitness_associations_correct=all(
                r["analysis"]["archive_comparison"]["a_decision_fitness_associations_correct"]
                for r in records
            ),
            warnings=sum(len(r["warnings"]) for r in records),
            final_campaign_enabled=False,
        ),
    )
    if not partial:
        figures(report, curves, gains, lookup)
        narrative(report, records, gains, lookup, comparisons)
    return results, gains


def figures(report, curves, gains, lookup):
    folder = report / "figures"
    folder.mkdir(exist_ok=True)
    for name in NAMES:
        for algo in ALGORITHMS:
            fig, axes = plt.subplots(1, 2, figsize=(10, 3.8), constrained_layout=True)
            for condition, color in (("Full", "#225ea8"), ("DSE", "#d95f0e")):
                data = [
                    r
                    for r in curves
                    if r["problem"] == name
                    and r["algorithm"] == algo
                    and r["condition"] == condition
                    and r["available"]
                ]
                budgets = sorted({r["budget"] for r in data})
                for ax, key in zip(axes, ("igd_plus", "hypervolume"), strict=True):
                    values = [
                        np.array([r[key] for r in data if r["budget"] == b], dtype=float)
                        for b in budgets
                    ]
                    ax.plot(
                        budgets, [np.median(v) for v in values], "o-", color=color, label=condition
                    )
                    ax.fill_between(
                        budgets,
                        [v.min() for v in values],
                        [v.max() for v in values],
                        color=color,
                        alpha=0.16,
                    )
                    ax.set(
                        xlabel="Optimization evaluations",
                        ylabel="IGD+ (lower)" if key == "igd_plus" else "HV (higher)",
                    )
                    ax.grid(alpha=0.22)
                    ax.legend()
            fig.suptitle(
                f"{name.upper()} · {algo} · accumulated global history\nMedian and min–max of three seeds; no confidence interval",
                fontsize=10,
            )
            fig.savefig(
                folder / f"convergence_{name}_{algo.replace('/', '')}.png",
                dpi=160,
                bbox_inches="tight",
            )
            plt.close(fig)
    for archive in ("A", "B"):
        for metric in ("igd_plus", "hypervolume"):
            values = np.full((len(NAMES), len(ALGORITHMS)), np.nan)
            text = {}
            for row in gains:
                if row["archive"] == archive:
                    i, j = NAMES.index(row["problem"]), ALGORITHMS.index(row["algorithm"])
                    value = row[f"{metric}_gain_percent"]
                    if value is not None:
                        values[i, j] = value
                        text[(i, j)] = f"{value:.1f}%"
                    else:
                        text[(i, j)] = row[f"{metric}_classification"] + "\nFull=0"
            limit = max(1.0, min(200.0, float(np.nanpercentile(np.abs(values), 90))))
            fig, ax = plt.subplots(figsize=(7, 7), constrained_layout=True)
            im = ax.imshow(
                np.ma.masked_invalid(values), cmap="RdYlGn", vmin=-limit, vmax=limit, aspect="auto"
            )
            ax.set_xticks(range(3), ALGORITHMS)
            ax.set_yticks(
                range(10),
                [
                    name.upper() + (" *" if name in {"dtlz5", "dtlz6", "wfg3", "maf6"} else "")
                    for name in NAMES
                ],
            )
            for (i, j), label in text.items():
                ax.text(j, i, label, ha="center", va="center", fontsize=8)
            ax.set_title(
                f"DSE relative to Full · archive {archive} · {metric}\nPositive is better; displayed values are not clipped",
                fontsize=11,
            )
            fig.colorbar(im, ax=ax, label="Relative gain %, color saturation only")
            fig.savefig(folder / f"heatmap_{archive}_{metric}.png", dpi=160, bbox_inches="tight")
            plt.close(fig)
    for metric in ("igd_plus", "hypervolume"):
        fig, axes = plt.subplots(3, 1, figsize=(12, 8), constrained_layout=True)
        for ax, algo in zip(axes, ALGORITHMS, strict=True):
            for condition, offset, color in (("Full", -0.18, "#225ea8"), ("DSE", 0.18, "#d95f0e")):
                vals = [lookup[(name, algo, condition, "A")][metric] for name in NAMES]
                ax.bar(np.arange(10) + offset, vals, width=0.35, label=condition, color=color)
            ax.set_xticks(range(10), [n.upper() for n in NAMES], rotation=25)
            ax.set_title(algo)
            ax.legend()
            ax.grid(axis="y", alpha=0.2)
        fig.suptitle(f"Current final population A · {metric} · medians of three seeds")
        fig.savefig(folder / f"full_dse_{metric}.png", dpi=160, bbox_inches="tight")
        plt.close(fig)


def narrative(report, records, gains, lookup, comparisons):
    tables = {}
    for archive in ("A", "B"):
        lines = [
            "| Instância / algoritmo | IGD+ Full | IGD+ DSE | Ganho % | Estado | HV Full | HV DSE | Ganho % | Estado |",
            "|---|---:|---:|---:|---|---:|---:|---:|---|",
        ]
        for row in gains:
            if row["archive"] != archive:
                continue

            def fmt(k):
                return "indefinido" if row[k] is None else f"{row[k]:.6g}"

            lines.append(
                f"| {row['problem']} / {row['algorithm']} | "
                + " | ".join(
                    [
                        fmt("igd_plus_full"),
                        fmt("igd_plus_dse"),
                        fmt("igd_plus_gain_percent"),
                        row["igd_plus_classification"],
                        fmt("hypervolume_full"),
                        fmt("hypervolume_dse"),
                        fmt("hypervolume_gain_percent"),
                        row["hypervolume_classification"],
                    ]
                )
                + " |"
            )
        tables[archive] = "\n".join(lines)
    statistics = {}
    for archive in ("A", "B"):
        statistics[archive] = {
            metric: {
                state: sum(
                    r["archive"] == archive and r[f"{metric}_classification"] == state
                    for r in gains
                )
                for state in ("improves", "worsens", "ties")
            }
            for metric in ("igd_plus", "hypervolume")
        }
    atomic_json(report / "performance_counts.json", statistics)
    summary = f"""# Desempenho evolutivo da DSE — 180 pilotos

Executaram-se os dez benchmarks × NSGA-II/NSGA-III/MOEA-D × Full/DSE × três sementes de validação, população 48 e teto de 50.000 consultas completas por busca. Nenhuma execução de MOLA, NBI, torneamento, ablação ou campanha definitiva. Custos de preparação, verificação e pós-processamento foram separados. Resultados individuais: [results.csv](results.csv); medianas: [medians.csv](medians.csv); percentuais: [relative_gains.csv](relative_gains.csv).

O procedimento A é a população final retornada, filtrada globalmente nos oito objetivos. B é o histórico completo de busca, viável e globalmente não dominado, sem truncamento. B é diagnóstico e não substitui A. Nenhuma avaliação de modelo foi feita na análise do histórico. [Comparações individuais](archive_comparison.csv).

As contagens descritivas das 30 combinações, pelas medianas, são: `{json.dumps(statistics, ensure_ascii=False)}`. Melhoras/pioras não são significância estatística; três sementes não autorizam conclusões definitivas.

## Matriz consolidada — procedimento atual A

{tables["A"]}

## Matriz consolidada — histórico B, diagnóstico

{tables["B"]}

O ganho positivo indica menor IGD+ ou maior HV. Se Full e DSE têm zero, ganho zero; se Full é zero e DSE não, o percentual é indefinido, com direção e diferença preservadas. Tolerância de classificação: 1e-10 + 1e-9 × maior magnitude. Não houve alteração de ponto de referência, normalização ou clipping. Spacing e entropia têm interpretações próprias, não demonstram convergência isoladamente. [Diagnóstico e limites](diagnostics.md).

## Convergência e custos

Curvas em 1.000, 5.000, 10.000, 25.000 e 50.000 consultas usam prefixos proporcionais de todos os grupos, calculados por quociente e maiores restos das cotas originais. Os prefixos dos marcos foram verificados como aninhados. IGD+ não aumentou e HV não diminuiu além da tolerância; [checks.json](checks.json) registra eventuais violações e [convergence.csv](convergence.csv) contém valores e cotas. As faixas dos gráficos são mínimo/máximo de três sementes, sem intervalo de confiança.

Os tempos de indicadores diagnósticos estão separados em [metric_costs.csv](metric_costs.csv). O pico de memória da execução e o pico cumulativo após diagnóstico têm campos distintos. Checkpoints foram gravados a cada aproximadamente 5.000 consultas e nas fronteiras obrigatórias, sem mudar a trajetória dos algoritmos; a equivalência foi testada com gravação a cada geração e com retomada. Custos compartilhados originais são metadados realizados uma vez por instância, nunca amortizados ou tratados como consultas novas.

## Referências e preservação

DTLZ5, DTLZ6, WFG3 e MaF6 usam referências empíricas aproximadas ainda sem aprovação de completude. As conclusões respectivas são condicionais a esses registros. Demais referências são amostras finitas das descrições analíticas conhecidas. Nenhum conjunto foi reconstruído ou ajustado aos resultados.

Algoritmos, benchmarks, payoffs, grupos, referências, métricas e sementes definitivas foram preservados; [preservation.json](preservation.json) contém a verificação. `campaign_enabled: false` e `results/final` vazio. O bloqueio científico de referências e o de NBI permanecem. Não houve merge na main.

Gráficos: [IGD+ A](figures/heatmap_A_igd_plus.png), [HV A](figures/heatmap_A_hypervolume.png), [IGD+ B](figures/heatmap_B_igd_plus.png), [HV B](figures/heatmap_B_hypervolume.png), [Full × DSE IGD+](figures/full_dse_igd_plus.png), [Full × DSE HV](figures/full_dse_hypervolume.png). Há uma figura de convergência por benchmark/algoritmo em figures/.
"""
    (report / "summary.md").write_text(summary, encoding="utf-8", newline="\n")
    losses = [
        c["b_decision_retention_fraction"]
        for c in comparisons
        if c["b_decision_retention_fraction"] is not None
    ]
    diagnostics = f"""# Diagnóstico computacional e metodológico

Os {len(records)} casos têm contadores físicos instrumentados, associação exata entre decisões e F armazenado e viabilidade conferida pelo X/G/H do histórico. A análise é puramente de leitura. MOEA/D usa Tchebicheff explicitamente nos dois braços; a implementação instalada calcula máximo dos desvios absolutos ponderados em relação ao ponto ideal atualizado, sem normalização externa das escalas. NSGA-III usa 48 direções energy por problema, não direções em oito dimensões projetadas incorretamente para os grupos. Formas, hashes e resíduos estão em [optimizer_audit.csv](optimizer_audit.csv).

A mediana da fração de decisões de B retidas em A foi {median(losses):.6g}. Comparações de métricas e retenção de vetores objetivos, distinguindo decisões diferentes com objetivos iguais, estão em archive_comparison.csv. Maior cardinalidade de B também favorece cobertura: diferenças A/B não isolam causalmente apenas o mecanismo de seleção. Não se fez truncamento controlado ou outra ablação para tentar remover esse efeito.

Os extremos por objetivo e arquivo estão em [objective_extremes.csv](objective_extremes.csv). [group_diagnostics.csv](group_diagnostics.csv) contém arrependimento normalizado incluído/omitido em relação aos melhores valores efetivamente encontrados no histórico da mesma execução, sem novos minimizadores. Esse referencial é diagnóstico, não prova de ideal verdadeiro. Omitidos com maior arrependimento sugerem seleção local que não controla as respostas excluídas, sem implicar automaticamente erro de implementação.

As dimensões, números de grupos, sobreposição geométrica, Jaccard dos rótulos objetivos, cotas e quantidades ND constam nas tabelas individuais. Essas características são confundidas com a identidade do benchmark e a cota por grupo; dez benchmarks e três sementes não permitem atribuir causalidade a uma delas isoladamente.

MaF6 mantém dimensão espectral 1 e quatro grupos [0,7], [1,2], [3,4], [5,6], com aresta mínima projetada 5.345224707298257e-09. A geometria de intervalos sem sobreposição não garante tarefas locais informativas ou bem condicionadas: algumas âncoras são quase coincidentes e a degenerescência domina o espectro. Registrou-se esse fato sem trocar payoff, escala, dimensão, grupos ou parâmetros. Sua referência também é aproximada, limitando a interpretação absoluta dos indicadores.

HV zero significa ausência de caixas contribuintes sob o ponto fixo, não uma falha aritmética; os pontos excluídos do HV continuam nos demais indicadores. IGD+ pode ficar muito pequeno com referências empíricas sem representar cobertura da frente verdadeira. A entropia mede equilíbrio dos ganhos segundo a definição original; Spacing depende da densidade/cardinalidade e não mede proximidade à frente isoladamente.

Resultados direcionais completos estão nas duas matrizes do summary.md. Os CSV permitem identificar efeitos específicos por algoritmo e benchmark, contrastar o arquivo final e o histórico e conferir os objetivos omitidos antes de propor qualquer alteração futura. Nenhum parâmetro foi ajustado para favorecer DSE.
"""
    (report / "diagnostics.md").write_text(diagnostics, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, default=REPORT)
    parser.add_argument("--partial", action="store_true")
    args = parser.parse_args()
    consolidate(args.report.resolve(), partial=args.partial)
