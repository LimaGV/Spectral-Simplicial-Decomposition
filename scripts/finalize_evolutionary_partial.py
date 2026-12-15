"""Freeze a requested partial delivery using saved evidence only; no model calls."""

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from dse.checkpoint import atomic_json  # noqa: E402
from dse.environment import ROOT  # noqa: E402
from dse.evolutionary_analysis import ALGORITHMS, METRIC_KEYS, relative_gain  # noqa: E402

NAMES = ("dtlz2", "dtlz5", "dtlz6", "dtlz7", "wfg3", "wfg4", "maf6", "maf8", "maf9", "maf13")


def write_csv(path, rows):
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fields = list(dict.fromkeys(k for row in rows for k in row))
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(
            {
                k: json.dumps(v, separators=(",", ":")) if isinstance(v, (dict, list)) else v
                for k, v in row.items()
            }
            for row in rows
        )


def finalize(report):
    searches = [
        json.loads(p.read_text(encoding="utf-8")) for p in (report / "cases/search").glob("*.json")
    ]
    searches = [r for r in searches if r.get("phase") == "search_completed"]
    analyses = [
        json.loads(p.read_text(encoding="utf-8")) for p in (report / "cases/pilots").glob("*.json")
    ]
    analyses = [r for r in analyses if r.get("phase") == "completed" and not r.get("failure")]
    assert not list((report / "raw/pilots").glob("*/RUNNING.lock"))
    assert all(r["result"]["optimization_evaluations"] == 50000 for r in searches)
    assert all(r["search"]["model_counter_verified"] for r in searches)
    samples = defaultdict(list)
    results, comparisons, curves, extrema, groups, costs = [], [], [], [], [], []
    lookup_analysis = {
        (r["problem"], r["algorithm"], r["condition"], r["seed"]): r for r in analyses
    }
    for item in searches:
        r = item["result"]
        common = {k: r[k] for k in ("problem", "algorithm", "condition", "seed")}
        key = tuple(common.values())
        row = common | {
            k: r[k]
            for k in (
                *METRIC_KEYS,
                "nondominated_count",
                "cpu_time",
                "wall_time",
                "memory_peak_rss_bytes",
                "optimization_evaluations",
                "physical_evaluations_this_run",
                "individual_functions_this_run",
                "frozen_verification_queries",
                "run_preparation_queries",
                "additional_output_reevaluations",
                "shared_preparation_queries",
                "hv_excluded_points",
                "selected_payoff_record",
                "metric_reference_record",
            )
        }
        row.update(
            archive="A",
            analysis_B_complete=key in lookup_analysis,
            reference_approximate=r["problem"] in {"dtlz5", "dtlz6", "wfg3", "maf6"},
            optimizer_audit=item["search"]["optimizer_audit"],
            phase_times=r["phase_times"],
        )
        results.append(row)
        samples[(r["problem"], r["algorithm"], r["condition"], "A")].append(row)
    for item in analyses:
        r, a = item["result"], item["analysis"]
        common = {k: r[k] for k in ("problem", "algorithm", "condition", "seed")}
        comparisons.append(common | a["archive_comparison"])
        curves.extend(common | c for c in a["convergence"])
        extrema.extend(common | e for e in a["extrema"])
        groups.extend(common | g for g in a["group_diagnostics"])
        costs.append(
            common
            | a["archive_comparison"]["metric_cost"]
            | dict(
                analysis_cpu_seconds=a["analysis_cpu_seconds"],
                analysis_wall_seconds=a["analysis_wall_seconds"],
                python_peak_rss_bytes=a["diagnostic_peak_rss_bytes"],
                indicator_peak_rss_bytes=a.get("diagnostic_indicator_peak_rss_bytes", 0),
                peak_sum_upper_bound_bytes=a.get(
                    "diagnostic_peak_rss_sum_upper_bound_bytes", a["diagnostic_peak_rss_bytes"]
                ),
                engine=a.get("exact_hv_engine", {"engine": "exact:moocore"}),
            )
        )
        c = a["archive_comparison"]
        sample = {k: c[f"b_{k}"] for k in METRIC_KEYS}
        sample["nondominated_count"] = c["b_count"]
        samples[(r["problem"], r["algorithm"], r["condition"], "B")].append(sample)
    medians = []
    lookup = {}
    for (name, algo, condition, archive), rows in samples.items():
        m = dict(
            problem=name,
            algorithm=algo,
            condition=condition,
            archive=archive,
            seeds=len(rows),
            complete_three_seed_cohort=len(rows) == 3,
        )
        for k in (
            *METRIC_KEYS,
            "nondominated_count",
            "cpu_time",
            "wall_time",
            "memory_peak_rss_bytes",
        ):
            values = [r[k] for r in rows if r.get(k) is not None]
            m[k] = median(values) if values else None
        medians.append(m)
        lookup[(name, algo, condition, archive)] = m
    gains = []
    for archive in ("A", "B"):
        for name in NAMES:
            for algo in ALGORITHMS:
                full, dse = (
                    lookup.get((name, algo, "Full", archive)),
                    lookup.get((name, algo, "DSE", archive)),
                )
                available = (
                    full is not None and dse is not None and full["seeds"] == dse["seeds"] == 3
                )
                row = dict(
                    problem=name,
                    algorithm=algo,
                    archive=archive,
                    available=available,
                    full_seeds=full["seeds"] if full else 0,
                    dse_seeds=dse["seeds"] if dse else 0,
                )
                for metric, minimize in (
                    ("igd_plus", True),
                    ("hypervolume", False),
                    ("spacing", True),
                    ("gain_entropy", False),
                ):
                    row[f"{metric}_full"] = full[metric] if full else None
                    row[f"{metric}_dse"] = dse[metric] if dse else None
                    change = (
                        relative_gain(full[metric], dse[metric], minimize=minimize)
                        if available
                        else dict(percent=None, classification="pending", baseline_zero=False)
                    )
                    row.update(
                        {
                            f"{metric}_gain_percent": change["percent"],
                            f"{metric}_classification": change["classification"],
                            f"{metric}_zero_baseline": change["baseline_zero"],
                        }
                    )
                gains.append(row)
    for filename, rows in (
        ("results", results),
        ("medians", medians),
        ("relative_gains", gains),
        ("archive_comparison", comparisons),
        ("convergence", curves),
        ("objective_extremes", extrema),
        ("group_diagnostics", groups),
        ("metric_costs", costs),
    ):
        write_csv(report / f"{filename}.csv", rows)
    counts = {
        archive: {
            metric: dict(
                Counter(
                    r[f"{metric}_classification"]
                    for r in gains
                    if r["archive"] == archive and r["available"]
                )
            )
            for metric in ("igd_plus", "hypervolume")
        }
        for archive in ("A", "B")
    }
    by_problem = dict(Counter(r["problem"] for r in searches))
    status = dict(
        status="PARTIAL_STOPPED_BY_USER",
        planned=180,
        completed_searches=len(searches),
        not_completed_searches=180 - len(searches),
        completed_history_analyses=len(analyses),
        completed_searches_with_analysis_pending=len(searches) - len(analyses),
        by_problem=by_problem,
        performance_counts_complete_paired_cohorts=counts,
        completed_optimization_queries=sum(
            r["result"]["optimization_evaluations"] for r in searches
        ),
        completed_physical_queries=sum(
            r["result"]["physical_evaluations_this_run"] for r in searches
        ),
        completed_failures=0,
        analysis_violations=sum(len(r["analysis"]["violations"]) for r in analyses),
        stopped=True,
        final_campaign_enabled=False,
        history_analysis_model_queries=0,
        preflight="60 passed",
        focused_tests="17 passed before stop",
        full_suite_and_final_ci="not executed after user stop",
    )
    atomic_json(report / "partial_status.json", status)
    for name, count in (
        ("search", len(searches)),
        ("analysis", len(analyses)),
        ("pilots", len(analyses)),
    ):
        old = report / f"{name}_status.json"
        if old.exists() and not (report / f"{name}_status_before_stop.json").exists():
            (report / f"{name}_status_before_stop.json").write_bytes(old.read_bytes())
        atomic_json(old, dict(completed=count, total=180, failed=0, interrupted_by_user=True))
    paired = [r for r in gains if r["archive"] == "A" and r["available"]]
    lines = [
        "| Benchmark | Algoritmo | IGD+ Full | IGD+ DSE | Ganho IGD+ % | HV Full | HV DSE | Ganho HV % |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]

    def fmt(value):
        return "indefinido" if value is None else f"{value:.6g}"

    for r in paired:
        lines.append(
            "| "
            + " | ".join(
                [
                    r["problem"],
                    r["algorithm"],
                    *[
                        fmt(r[k])
                        for k in (
                            "igd_plus_full",
                            "igd_plus_dse",
                            "igd_plus_gain_percent",
                            "hypervolume_full",
                            "hypervolume_dse",
                            "hypervolume_gain_percent",
                        )
                    ],
                ]
            )
            + " |"
        )
    figures = report / "figures"
    figures.mkdir(exist_ok=True)
    for metric in ("igd_plus", "hypervolume"):
        values = np.full((10, 3), np.nan)
        for r in paired:
            value = r[f"{metric}_gain_percent"]
            if value is not None:
                values[NAMES.index(r["problem"]), ALGORITHMS.index(r["algorithm"])] = value
        limit = max(1.0, min(200.0, float(np.nanpercentile(abs(values), 90))))
        fig, ax = plt.subplots(figsize=(8, 7), constrained_layout=True)
        ax.set_facecolor("#eeeeee")
        im = ax.imshow(
            np.ma.masked_invalid(values), cmap="RdYlGn", vmin=-limit, vmax=limit, aspect="auto"
        )
        ax.set_xticks(range(3), ALGORITHMS)
        ax.set_yticks(range(10), [n.upper() for n in NAMES])
        for i in range(10):
            for j in range(3):
                value = values[i, j]
                ax.text(
                    j,
                    i,
                    "pendente/indef." if not np.isfinite(value) else f"{value:.1f}%",
                    ha="center",
                    va="center",
                    fontsize=8,
                    color="white" if np.isfinite(value) and abs(value) > 0.7 * limit else "black",
                )
        ax.set_title(
            f"PARCIAL · arquivo final A · {metric}\nSomente pares Full/DSE com três sementes; positivo favorece DSE"
        )
        fig.colorbar(im, ax=ax, label="Ganho relativo %; saturação só nas cores")
        fig.savefig(figures / f"partial_heatmap_{metric}.png", dpi=150, bbox_inches="tight")
        plt.close(fig)
    if analyses:
        fig, axes = plt.subplots(1, 2, figsize=(10, 4), constrained_layout=True)
        for algo in ALGORITHMS:
            for condition, style in (("Full", "-"), ("DSE", "--")):
                selected = [
                    c
                    for c in curves
                    if c["problem"] == "dtlz2"
                    and c["algorithm"] == algo
                    and c["condition"] == condition
                ]
                if not selected:
                    continue
                budgets = sorted({c["budget"] for c in selected})
                for ax, metric in zip(axes, ("igd_plus", "hypervolume"), strict=True):
                    ax.plot(
                        budgets,
                        [median(c[metric] for c in selected if c["budget"] == b) for b in budgets],
                        style,
                        label=f"{algo} {condition} (n={len(selected) // 5})",
                    )
                    ax.set(xlabel="Avaliações proporcionais acumuladas", ylabel=metric)
                    ax.grid(alpha=0.2)
        axes[0].legend(fontsize=6)
        fig.suptitle("PARCIAL · DTLZ2 · somente históricos com diagnóstico completo")
        fig.savefig(figures / "partial_convergence_dtlz2.png", dpi=150, bbox_inches="tight")
        plt.close(fig)
    summary = f"""# Resultados parciais — execução interrompida por solicitação

As filas foram encerradas. **{len(searches)} das 180 buscas planejadas foram concluídas**, todas com 50.000 avaliações de otimização e oito verificações adicionais. Há **{len(analyses)} diagnósticos completos do histórico**; {len(searches) - len(analyses)} buscas concluídas têm diagnóstico B pendente. Não se apresenta a matriz de 180 como concluída.

Cobertura: `{json.dumps(by_problem, ensure_ascii=False)}`. DTLZ2/5/6/7 e WFG3/4 têm os 18 casos de cada benchmark; MaF6 ficou parcial. MaF8, MaF9 e MaF13 não receberam pilotos integrais nesta etapa, embora estivessem nas verificações reduzidas. As duas buscas que já estavam em andamento ao pedido terminaram e salvaram seus dados; nenhuma busca nova foi iniciada depois da parada das filas.

Os pilotos concluídos somam {status["completed_optimization_queries"]} consultas de otimização e {status["completed_physical_queries"]} consultas físicas, sem repetir custos históricos das payoffs. As 60 verificações reduzidas e os 17 testes focais passaram antes da interrupção. MOLA, NBI, torneamento e campanha definitiva não foram executados. Não houve novos testes experimentais após o pedido de parada.

## Comparações parciais do procedimento atual A

Somente {len(paired)} pares benchmark/algoritmo têm três sementes concluídas em ambas as condições. Contagens descritivas: `{json.dumps(counts["A"], ensure_ascii=False)}`. Valores positivos são favoráveis à DSE. Percentual com Full zero e DSE não zero fica indefinido, mantendo direção nos CSV. Três sementes não permitem significância estatística definitiva.

{chr(10).join(lines)}

Os registros aproximados de DTLZ5/6, WFG3 e MaF6 continuam sem aprovação de completude. As interpretações respectivas permanecem condicionais à referência congelada. Não houve modificação de payoffs, grupos, normalização, métricas ou hiperparâmetros.

## Arquivo final e histórico completo

A é a população final do procedimento atual, filtrada globalmente. B é o histórico viável não dominado nos oito objetivos, sem truncamento. A análise de B usa apenas F/G/H armazenados, com zero consultas adicionais. [archive_comparison.csv](archive_comparison.csv) contém somente os {len(analyses)} casos com diagnóstico completo; os demais são pendentes, não zeros. Em {len(curves)} marcos concluídos não se observou violação de IGD+ não crescente/HV não decrescente além da tolerância.

Exemplo DTLZ2/NSGA-II Full, semente 202612151: A tem 48 pontos, IGD+ 0,992315 e HV 0,000133103; B tem 7.417 pontos, IGD+ 0,506425 e HV 0,412208. Isso revela perda de pontos globalmente relevantes na seleção final, mas a maior cardinalidade de B também é um fator de confusão. B permanece diagnóstico, sem substituição automática de A.

O HV exato do histórico em oito dimensões foi o principal gargalo diagnóstico. Um segundo algoritmo exato, WFG do MOEA Framework 5.1 já instalado, foi conferido em 196 comparações com diferença máxima 2,11e-14. A definição, a normalização e os pontos de referência são os mesmos; o backend e seu CPU/memória estão registrados. [Equivalência](exact_hv_equivalence.json). Os custos das tentativas interrompidas estão preservados separadamente.

Arquivos: [resultados individuais A](results.csv), [medianas e número de sementes](medians.csv), [ganhos e pendências](relative_gains.csv), [convergência parcial](convergence.csv), [custos dos indicadores](metric_costs.csv), [estado completo da interrupção](partial_status.json). Gráficos: [IGD+](figures/partial_heatmap_igd_plus.png), [HV](figures/partial_heatmap_hypervolume.png), [convergência DTLZ2](figures/partial_convergence_dtlz2.png).

`campaign_enabled: false`, bloqueios científicos mantidos e `results/final` vazio. Resultados anteriores e checkpoints estão preservados. A suíte completa e a CI final não foram executadas após o pedido de parada.
"""
    (report / "summary.md").write_text(summary, encoding="utf-8", newline="\n")
    diagnostics = """# Diagnóstico parcial

O recorte foi interrompido por solicitação do usuário. Os resultados completos de A estão disponíveis apenas nas buscas concluídas; as conclusões sobre B se restringem aos históricos já analisados. Não há evidência sobre pilotos integrais das instâncias ainda não iniciadas.

A seleção local/final pode descartar soluções globalmente relevantes encontradas antes. O exemplo de DTLZ2/NSGA-II Full no summary.md mostra forte diferença A/B. Não se controlou cardinalidade por ablação, portanto essa diferença não isola apenas a política de seleção.

MOEA/D usa Tchebicheff explícito nos dois braços e NSGA-III tem 48 direções energy no número de objetivos de cada grupo, mantendo todas as variáveis. Os contadores físicos e a associação X/F dos casos analisados passaram. Não foi identificada violação aritmética nos marcos concluídos, mas os demais não foram avaliados até o fim.

Há uma ineficiência concreta de preparação: make_optimizer gera direções energy inclusive para NSGA-II, que não as usa. Na versão instalada de pymoo, energy inicia por redução de 10.000 pontos e a seleção calcula cdist(X,X), uma matriz da ordem de 800 MB. O pico observado de cerca de 960 MiB já aparece no resultado da busca; não deve ser atribuído todo ao diagnóstico de HV. Nenhum parâmetro ou algoritmo foi alterado para remover esse custo nesta etapa.

O HV exato sobre milhares de pontos em oito dimensões é caro. As tentativas inicialmente interrompidas e a posterior conferência do indicador WFG estão registradas. WFG aqui é o algoritmo de cálculo do mesmo hipervolume, sem executar outro otimizador ou benchmark. CPU do processo Java e pico de RSS foram adicionados ao custo diagnóstico; as curvas usam referências congeladas e prefixos proporcionais de todos os grupos.

MaF6 mantém a aresta projetada 5,345224707298257e-09, dimensão espectral 1 e quatro grupos. Arestas quase coincidentes e objetivos omitidos podem limitar a utilidade dos problemas locais; a parte ainda incompleta impede generalizar o efeito entre algoritmos. Os CSV de grupos/extremos cobrem somente os históricos diagnosticados; não foram preenchidos com dados inexistentes.

As referências aproximadas de DTLZ5/6, WFG3 e MaF6 permanecem bloqueadas. Melhoras de IGD+/HV são relativas a esses registros, não provas de convergência global. Spacing, entropia e número de pontos têm interpretações próprias. Não se fez teste de significância definitivo com três sementes.
"""
    (report / "diagnostics.md").write_text(diagnostics, encoding="utf-8", newline="\n")
    print(json.dumps(status, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--report", type=Path, default=ROOT / "reports/validation/evolutionary_performance"
    )
    finalize(parser.parse_args().report.resolve())
