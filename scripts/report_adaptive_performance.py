"""Consolidate adaptive DSC pilots from stored artifacts; no model queries."""
# ruff: noqa: E402

import argparse
import csv
import json
from pathlib import Path
from statistics import median

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import yaml

from dse.adaptive_dsc import DEFAULT_STORE, load as load_payoff
from dse.adaptive_performance import ALGORITHMS, PILOTS, MILESTONES
from dse.checkpoint import atomic_json
from dse.environment import ROOT
from dse.evolutionary_analysis import relative_gain, geometric_context

REPORT = ROOT / "reports/validation/adaptive_dsc_performance"
SEEDS = (202612151, 202612152, 202612153)
METRICS = (
    "igd_plus",
    "hypervolume",
    "spacing",
    "gain_entropy",
    "nondominated_count",
    "cpu_time",
    "wall_time",
    "memory_peak_rss_bytes",
)


def write_csv(path, rows):
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fields = list(dict.fromkeys(k for r in rows for k in r))
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(
            {k: json.dumps(v) if isinstance(v, (list, dict)) else v for k, v in row.items()}
            for row in rows
        )


def identity(r):
    return tuple(r[k] for k in ("problem", "algorithm", "condition", "seed"))


def collect(report, partial):
    items = []
    failed = []
    for path in sorted((report / "cases/search").glob("*.json")):
        item = json.loads(path.read_text())
        if item.get("phase") == "completed" and not item.get("failure"):
            items.append((path, item))
        else:
            failed.append(
                {
                    k: item.get(k)
                    for k in ("problem", "algorithm", "condition", "seed", "phase", "failure")
                }
            )
    expected = {
        (p, a, c, s) for p in PILOTS for a in ALGORITHMS for c in ("Full", "DSC") for s in SEEDS
    }
    assert len({identity(i) for _, i in items}) == len(items)
    if not partial:
        assert {identity(i) for _, i in items} == expected, (len(items), len(expected))
    rows = []
    curves = []
    archives = []
    groups = []
    extremes = []
    metric_costs = []
    for path, item in items:
        result = item["result"]
        meta = {k: item[k] for k in ("problem", "algorithm", "condition", "seed")}
        row = {
            **meta,
            **{k: result.get(k) for k in METRICS},
            "returned_final_count": item["audit"]["final_returned"],
            "optimization_evaluations": result["optimization_evaluations"],
            "physical_evaluations_this_run": result["physical_evaluations_this_run"],
            "anchor_verification_queries": result["frozen_verification_queries"],
            "additional_output_reevaluations": result["additional_output_reevaluations"],
            "optimization_allocations": result["optimization_allocations"],
            "selected_payoff_record": result["selected_payoff_record"],
            "metric_reference_record": result["metric_reference_record"],
            "metric_normalization": result["metric_normalization"],
            "phase_times": result["phase_times"],
            "hv_excluded_points": result.get("hv_excluded_points"),
            "warnings": item["search"]["warnings"],
            "worker_resources": item.get("worker_resources"),
            "reference_approximate": item["problem"] in {"dtlz5", "wfg3"},
            "mola_archives": result.get("mola"),
            "history_igd_status": "pending",
            "history_hv_status": "pending",
            "history_hv": None,
        }
        ipath = report / "cases/igd" / path.name
        if ipath.exists():
            diag = json.loads(ipath.read_text())
            if not diag.get("failure"):
                a = diag["analysis"]
                assert not a["violations"], a["violations"]
                row["history_igd_status"] = "completed"
                row["history_igd_plus"] = a["archive_comparison"]["b_igd_plus"]
                row["history_nd_count"] = a["archive_comparison"]["b_count"]
                row["history_decision_retention_fraction"] = a["archive_comparison"][
                    "b_decision_retention_fraction"
                ]
                curves.extend({**meta, **c} for c in a["convergence"])
                comparison = {**meta, **a["archive_comparison"]}
                hpath = report / "cases/hv" / path.name
                hv = (
                    json.loads(hpath.read_text())
                    if hpath.exists()
                    else dict(available=False, status="pending", hypervolume=None)
                )
                comparison.update(b_hypervolume=hv["hypervolume"], b_hv_status=hv["status"])
                row.update(history_hv_status=hv["status"], history_hv=hv["hypervolume"])
                if hv.get("available"):
                    assert (
                        relative_gain(result["hypervolume"], hv["hypervolume"], minimize=False)[
                            "classification"
                        ]
                        != "worsens"
                    )
                archives.append(comparison)
                groups.extend({**meta, **g} for g in a["groups"])
                extremes.extend({**meta, **e} for e in a["extrema"])
                metric_costs.append(
                    {
                        **meta,
                        "igd_analysis_cpu_seconds": a["analysis_cpu_seconds"],
                        "igd_analysis_wall_seconds": a["analysis_wall_seconds"],
                        "igd_analysis_peak_rss_bytes": a["analysis_peak_rss_bytes"],
                        "history_hv_status": hv["status"],
                        "history_hv_cpu_seconds": hv.get("cpu_seconds"),
                        "history_hv_wall_seconds": hv.get("wall_seconds"),
                        "model_queries": 0,
                    }
                )
        rows.append(row)
    return rows, curves, archives, groups, extremes, metric_costs, failed, expected


def aggregates(rows):
    medians = []
    gains = []
    pairs = []
    for problem in PILOTS:
        for algorithm in ALGORITHMS:
            by = {}
            for condition in ("Full", "DSC"):
                cohort = [
                    r
                    for r in rows
                    if (r["problem"], r["algorithm"], r["condition"])
                    == (problem, algorithm, condition)
                ]
                value = dict(
                    problem=problem,
                    algorithm=algorithm,
                    condition=condition,
                    n=len(cohort),
                    complete_three_seeds=len(cohort) == 3,
                )
                for metric in (
                    *METRICS,
                    "returned_final_count",
                    "history_nd_count",
                    "history_igd_plus",
                ):
                    found = [r[metric] for r in cohort if r.get(metric) is not None]
                    value[metric] = median(found) if found else None
                    value[f"{metric}_n"] = len(found)
                medians.append(value)
                by[condition] = value
            full, dsc = by["Full"], by["DSC"]
            value = dict(problem=problem, algorithm=algorithm, available=full["n"] == dsc["n"] == 3)
            for metric in (
                "igd_plus",
                "hypervolume",
                "spacing",
                "gain_entropy",
                "cpu_time",
                "wall_time",
                "memory_peak_rss_bytes",
            ):
                available = value["available"] and full[f"{metric}_n"] == dsc[f"{metric}_n"] == 3
                gain = relative_gain(
                    full[metric] if available else None,
                    dsc[metric] if available else None,
                    minimize=metric not in {"hypervolume", "gain_entropy"},
                )
                value.update(
                    {
                        f"{metric}_full": full[metric],
                        f"{metric}_dsc": dsc[metric],
                        f"{metric}_gain_percent": gain["percent"],
                        f"{metric}_classification": gain["classification"],
                        f"{metric}_baseline_zero": gain["baseline_zero"],
                    }
                )
            gains.append(value)
            for seed in SEEDS:
                cohort = {
                    r["condition"]: r
                    for r in rows
                    if (r["problem"], r["algorithm"], r["seed"]) == (problem, algorithm, seed)
                }
                pair = dict(
                    problem=problem,
                    algorithm=algorithm,
                    seed=seed,
                    available=set(cohort) == {"Full", "DSC"},
                )
                for metric in METRICS:
                    f = cohort.get("Full", {}).get(metric)
                    d = cohort.get("DSC", {}).get(metric)
                    pair.update({f"{metric}_full": f, f"{metric}_dsc": d})
                    if metric != "nondominated_count":
                        gain = relative_gain(
                            f, d, minimize=metric not in {"hypervolume", "gain_entropy"}
                        )
                        pair[f"{metric}_gain_percent"] = gain["percent"]
                        pair[f"{metric}_classification"] = gain["classification"]
                pairs.append(pair)
    return medians, gains, pairs


def plots(report, curves, gains, medians):
    figures = report / "figures"
    figures.mkdir(exist_ok=True)
    for metric, title in (("igd_plus", "IGD+"), ("hypervolume", "HV"), ("cpu_time", "CPU")):
        data = np.full((len(PILOTS), len(ALGORITHMS)), np.nan)
        for r in gains:
            value = r[f"{metric}_gain_percent"]
            if value is not None:
                data[PILOTS.index(r["problem"]), ALGORITHMS.index(r["algorithm"])] = value
        finite = np.abs(data[np.isfinite(data)])
        limit = max(1, float(finite.max())) if len(finite) else 1
        fig, ax = plt.subplots(figsize=(8, 5))
        image = ax.imshow(np.ma.masked_invalid(data), cmap="RdYlGn", vmin=-limit, vmax=limit)
        ax.set(
            xticks=range(4),
            xticklabels=ALGORITHMS,
            yticks=range(5),
            yticklabels=[p.upper() for p in PILOTS],
        )
        for i, p in enumerate(PILOTS):
            for j, a in enumerate(ALGORITHMS):
                r = next(r for r in gains if r["problem"] == p and r["algorithm"] == a)
                label = (
                    f"{data[i, j]:+.1f}%"
                    if np.isfinite(data[i, j])
                    else "base zero"
                    if r.get(f"{metric}_baseline_zero") and r["available"]
                    else "pendente"
                )
                ax.text(j, i, label, ha="center", va="center", fontsize=9)
        ax.set_title(f"Ganho relativo DSC × Full · {title} · medianas de três sementes")
        fig.colorbar(
            image, ax=ax, label="% positivo favorece DSC; valores indefinidos não viram zero"
        )
        fig.tight_layout()
        fig.savefig(figures / f"heatmap_{metric}.png", dpi=150)
        plt.close(fig)
    for problem in PILOTS:
        fig, ax = plt.subplots(figsize=(9, 5))
        positive = True
        plotted = False
        for i, algorithm in enumerate(ALGORITHMS):
            for condition, style in (("Full", "--"), ("DSC", "-")):
                found = []
                lower = []
                upper = []
                for budget in MILESTONES:
                    values = [
                        r["igd_plus"]
                        for r in curves
                        if r["problem"] == problem
                        and r["algorithm"] == algorithm
                        and r["condition"] == condition
                        and r["budget"] == budget
                        and r.get("available")
                        and r.get("igd_plus") is not None
                    ]
                    found.append(median(values) if values else np.nan)
                    lower.append(min(values) if values else np.nan)
                    upper.append(max(values) if values else np.nan)
                    positive = positive and all(v > 0 for v in values)
                if np.isfinite(found).any():
                    plotted = True
                    ax.plot(
                        MILESTONES, found, style, color=f"C{i}", label=f"{algorithm} {condition}"
                    )
                    ax.fill_between(MILESTONES, lower, upper, color=f"C{i}", alpha=0.08)
        if positive and plotted:
            ax.set_yscale("log")
        suffix = " · referência empírica congelada" if problem in {"dtlz5", "wfg3"} else ""
        ax.set(
            title=f"{problem.upper()} · IGD+ do histórico viável ND global{suffix}",
            xlabel="Avaliações sincronizadas (prefixos proporcionais no DSC)",
            ylabel="IGD+",
        )
        ax.grid(alpha=0.2)
        ax.legend(fontsize=8, ncol=2)
        fig.text(
            0.5,
            0.01,
            "Linhas: medianas; sombras: mínimo/máximo das três sementes, sem intervalo inferencial",
            ha="center",
            fontsize=8,
        )
        fig.tight_layout(rect=(0, 0.03, 1, 1))
        fig.savefig(figures / f"convergence_{problem}.png", dpi=150)
        plt.close(fig)
    fig, axes = plt.subplots(1, 2, figsize=(15, 5))
    labels = [f"{p.upper()}\n{a}" for p in PILOTS for a in ALGORITHMS]
    x = np.arange(len(labels))
    for ax, metric, title in zip(
        axes,
        ("returned_final_count", "nondominated_count"),
        ("Arquivo retornado pelos grupos", "Arquivo final ND nos oito objetivos"),
        strict=True,
    ):
        for c, shift in (("Full", -0.18), ("DSC", 0.18)):
            values = [
                next(
                    r
                    for r in medians
                    if r["problem"] == p and r["algorithm"] == a and r["condition"] == c
                )[metric]
                for p in PILOTS
                for a in ALGORITHMS
            ]
            ax.bar(x + shift, [np.nan if v is None else v for v in values], 0.36, label=c)
        ax.set(title=title, xticks=x, xticklabels=labels, ylabel="Mediana de pontos")
        ax.tick_params(axis="x", labelsize=6, rotation=90)
        ax.legend()
    fig.tight_layout()
    fig.savefig(figures / "final_archive_cardinality.png", dpi=150)
    plt.close(fig)


def report_results(report, partial=False):
    rows, curves, archives, groups, extremes, costs, failures, expected = collect(report, partial)
    medians, gains, pairs = aggregates(rows)
    for name, values in (
        ("results", rows),
        ("medians", medians),
        ("relative_gains", gains),
        ("paired_seeds", pairs),
        ("convergence", curves),
        ("archive_comparison", archives),
        ("group_diagnostics", groups),
        ("objective_extremes", extremes),
        ("diagnostic_costs", costs),
        ("failures", failures),
    ):
        write_csv(report / f"{name}.csv", values)
    geometry = []
    for problem in PILOTS:
        spec = yaml.safe_load((ROOT / f"configs/problems/{problem}.yaml").read_text())
        payoff = load_payoff(ROOT / DEFAULT_STORE, problem, spec)
        g = payoff["selected"]["geometry"]
        allocations = [
            50000 // len(g["groups"]) + int(i < 50000 % len(g["groups"]))
            for i in range(len(g["groups"]))
        ]
        geometry.append(
            dict(
                problem=problem,
                **geometric_context(payoff),
                groups_labels=g["groups"],
                allocations=allocations,
                objective_evaluation_exposure=[
                    sum(a for a, group in zip(allocations, g["groups"], strict=True) if j in group)
                    for j in range(8)
                ],
                shared_preparation_costs=payoff["costs"],
                new_shared_preparation_queries=0,
            )
        )
    write_csv(report / "frozen_geometry_context.csv", geometry)
    plots(report, curves, gains, medians)
    counts = {
        m: {
            c: sum(g[f"{m}_classification"] == c for g in gains)
            for c in ("improves", "worsens", "ties", "unavailable")
        }
        for m in ("igd_plus", "hypervolume")
    }
    hv_complete = sum(a["b_hv_status"] == "completed" for a in archives)
    manifest = dict(
        status="COMPLETE_SEARCHES" if len(rows) == 120 else "PARTIAL",
        base_commit="2fcca501427f002a0b3380ef47b5927799540202",
        date="2026-12-16",
        expected_runs=120,
        completed_runs=len(rows),
        failed_or_incomplete=failures,
        optimization_queries=sum(r["optimization_evaluations"] for r in rows),
        physical_queries_completed_searches=sum(r["physical_evaluations_this_run"] for r in rows),
        synchronized_igd_histories=len(archives),
        convergence_records=len(curves),
        history_hv_completed=hv_complete,
        history_hv_pending=len(rows) - hv_complete,
        performance_counts=counts,
        campaign_enabled=False,
        definitive_campaign_runs=0,
        payoff_selection_queries=0,
        posthoc_history_model_queries=0,
        source_implementation_mola="unchanged pinned author adapter",
        mola_campaign_inclusion=False,
    )
    atomic_json(report / "validation_manifest.json", manifest)
    summary = f"# DSC adaptativo — validação experimental de pilotos\n\n{len(rows)} de 120 buscas concluídas; {manifest['optimization_queries']:,} avaliações exclusivas de otimização. Quatro algoritmos, cinco benchmarks, Full × DSC, três sementes e população 48. Não houve ajuste de hiperparâmetros ou alteração de payoffs, âncoras, normalização, referências, SVD, dimensão e grupos.\n\n"
    summary += "| Benchmark | Algoritmo | IGD+ Full | IGD+ DSC | Ganho IGD+ % | HV Full | HV DSC | Ganho HV % |\n|---|---|---:|---:|---:|---:|---:|---:|\n"

    def fmt(v):
        return "pendente/indefinido" if v is None else f"{v:.6g}"

    for g in gains:
        summary += f"| {g['problem'].upper()} | {g['algorithm']} | {fmt(g['igd_plus_full'])} | {fmt(g['igd_plus_dsc'])} | {fmt(g['igd_plus_gain_percent'])} | {fmt(g['hypervolume_full'])} | {fmt(g['hypervolume_dsc'])} | {fmt(g['hypervolume_gain_percent'])} |\n"
    summary += f"\nContagens descritivas nas medianas: `{json.dumps(counts, ensure_ascii=False)}`. Ganhos positivos favorecem DSC. Comparações pareadas por semente estão em [paired_seeds.csv](paired_seeds.csv). Não se realiza inferência estatística confirmatória com n=3. DTLZ5 e WFG3 são interpretados relativamente às referências empíricas congeladas, cuja completude continua não certificada.\n\n"
    summary += f"IGD+ do histórico viável ND global: {len(archives)} casos, {len(curves)} marcos sincronizados. O HV exato dos históricos tem fila independente, {hv_complete} casos concluídos e {len(rows) - hv_complete} pendentes. Pendências são nulas, nunca zeros. CPU/memória dos diagnósticos não entram no custo da busca. [Curvas](convergence.csv), [custos](diagnostic_costs.csv), [comparação final/histórico](archive_comparison.csv).\n\n"
    summary += "O arquivo A é a população/arquivo retornado pelo algoritmo, seguido da filtragem global ND já estabelecida. B acumula somente o histórico viável pago e serve ao diagnóstico: não substitui A. Uma melhora de B também pode refletir sua maior cardinalidade, sem isolar causalmente a política de seleção. [Cardinalidades](figures/final_archive_cardinality.png).\n\n"
    summary += "No MOLA, o limite 100 vale por problema/grupo: Full retorna no máximo 100 e DSC pode retornar até 100×K antes da filtragem global. Nos três algoritmos evolutivos, os limites correspondentes são 48 e 48×K. Os arquivos finais não têm cardinalidade fixada igual entre condições; os gráficos e CSV expõem esse fator de confusão, sem truncamento adicional ou ajuste do algoritmo.\n\n"
    summary += "DTLZ5/WFG3 têm d=1, sete grupos e sobreposição geométrica 1; MaF13 tem d=2, seis grupos e sobreposição 1. MaF8 e MaF9 têm sobreposição zero, com dois e três grupos. Sobreposição geométrica difere da repetição de rótulos: o CSV [contexto congelado](frozen_geometry_context.csv) informa ambas e as exposições de avaliação por objetivo. Os [diagnósticos de grupos](group_diagnostics.csv) mostram arrependimento normalizado nos objetivos incluídos/omitidos e [extremos](objective_extremes.csv), como sinais descritivos de diversidade e objetivos negligenciados.\n\n"
    summary += "Spacing mede regularidade de vizinhança; entropia dos ganhos mede equilíbrio entre objetivos, não cobertura espacial da frente. Elas complementam IGD+/HV. Custos de preparação compartilhados foram realizados historicamente uma vez por benchmark e não são recontados como consultas físicas desta validação. [Resultados individuais](results.csv), [medianas](medians.csv), [ganhos](relative_gains.csv).\n"
    (report / "summary.md").write_text(summary, encoding="utf-8", newline="\n")
    mola_rows = [r for r in rows if r["algorithm"] == "MOLA"]
    comparisons = []
    for problem in PILOTS:
        mola = next(
            r
            for r in medians
            if r["problem"] == problem and r["algorithm"] == "MOLA" and r["condition"] == "Full"
        )
        for algorithm in ALGORITHMS[:-1]:
            other = next(
                r
                for r in medians
                if r["problem"] == problem
                and r["algorithm"] == algorithm
                and r["condition"] == "Full"
            )
            comparisons.append(
                dict(
                    problem=problem,
                    baseline=algorithm,
                    mola_full_igd_plus=mola["igd_plus"],
                    baseline_full_igd_plus=other["igd_plus"],
                    mola_full_hv=mola["hypervolume"],
                    baseline_full_hv=other["hypervolume"],
                    final_archive_capacity_comparable=False,
                    interpretation="descriptive; MOLA cap100 versus population48; three seeds only",
                )
            )
    write_csv(report / "mola_full_comparisons.csv", comparisons)
    adequacy = f"# Adequação do MOLA à campanha futura\n\n{len(mola_rows)} de 30 pilotos MOLA concluídos neste recorte. Implementação e parâmetros previamente validados foram mantidos: população 48, refinement 0.4, grids 30, arquivo 100. Nenhum ajuste foi feito por vitórias do DSC.\n\n"
    adequacy += "A avaliação considera integração, domínio/viabilidade, associação X/F, orçamento físico, retomada, identidade Full/DSC sem decomposição, CPU/memória e comportamento Full absoluto frente aos outros algoritmos. [Comparações Full](mola_full_comparisons.csv). Capacidades finais 100 versus 48 e múltiplos arquivos no DSC são limitações de comparabilidade, explicitadas em todos os resultados.\n\n"
    adequacy += "Decisão: MOLA permanece condicional para revisão futura do protocolo. Este recorte tem três sementes e apenas cinco benchmarks com desempenho integral; DTLZ1/2/WFG4 recebem testes reduzidos de identidade. Não há inclusão automática na campanha nem seleção por quantidade de vitórias DSC. A inclusão exigirá uma decisão metodológica própria sobre arquivo final, cobertura do escopo e plano confirmatório. NBI permanece desativado.\n"
    (report / "mola_adequacy.md").write_text(adequacy, encoding="utf-8", newline="\n")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, default=REPORT)
    parser.add_argument("--partial", action="store_true")
    args = parser.parse_args()
    report_results(args.report.resolve(), args.partial)
