"""Consolidate existing protocol diagnostics; no models, optimizers or plots."""

import csv
import json
from itertools import combinations
from statistics import median

from dse.checkpoint import atomic_json
from dse.environment import ROOT
from dse.evolutionary_analysis import relative_gain

REPORT = ROOT / "reports/validation/history_protocol_comparison"
PROTOCOLS = ("conventional", "history_nd", "history_equal")
PROBLEMS = ("dtlz5", "wfg3", "maf8", "maf9", "maf13")
ALGORITHMS = ("NSGA-II", "NSGA-III", "MOEA/D", "MOLA")


def write_csv(name, rows):
    fields = list(dict.fromkeys(k for r in rows for k in r)) if rows else ["status"]
    with (REPORT / name).open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(
            {k: json.dumps(v) if isinstance(v, (list, dict)) else v for k, v in r.items()}
            for r in rows
        )


records = [
    (p, json.loads(p.read_text(encoding="utf-8")))
    for p in sorted((REPORT / "cases").glob("*.json"))
]
failures = [dict(pair=p.stem, failure=r["failure"]) for p, r in records if r["failure"]]
rows = []
integrity = []
selection = []
costs = []
for path, r in records:
    if r["failure"]:
        continue
    meta = {k: r[k] for k in ("problem", "algorithm", "seed")}
    selection.append(dict(**meta, **r["selection"]))
    costs.append(
        dict(
            **meta,
            wall_seconds=r["wall_seconds"],
            python_cpu_seconds=r["python_cpu_seconds"],
            peak_rss_bytes=r["peak_rss_bytes"],
        )
    )
    for condition, c in r["conditions"].items():
        integrity.append(
            dict(
                **meta,
                condition=condition,
                source=c["source_output"],
                origin=c["origin"],
                **c["integrity"],
            )
        )
        for protocol, p in c["protocols"].items():
            hv_path = REPORT / "hv" / f"{path.stem}-{condition}-{protocol}.json"
            hv = json.loads(hv_path.read_text()) if hv_path.exists() else None
            value = hv.get("hypervolume") if hv else p["hypervolume"]
            row = dict(
                **meta,
                condition=condition,
                protocol=protocol,
                cardinality=p["cardinality"],
                igd_plus=p["igd_plus"],
                independent_igd_plus=p["independent_igd_plus"],
                igd_absolute_difference=p["igd_absolute_difference"],
                hypervolume=value,
                hv_status=(
                    "completed_before_delivery_timeout"
                    if hv
                    and hv.get("independent_verified")
                    and hv["status"] == "pending_after_time_limit"
                    else hv["status"]
                )
                if hv
                else p["hv_status"],
                hv_independent_verified=bool(hv and hv.get("independent_verified")),
                source=c["source_output"],
                origin=c["origin"],
                archive_file=c["archive_file"],
                reference_record=r["reference_record"],
                metric_normalization=r["metric_normalization"],
            )
            rows.append(row)
            if hv and hv.get("failure"):
                failures.append(
                    dict(
                        pair=path.stem,
                        condition=condition,
                        protocol=protocol,
                        failure=hv["failure"],
                    )
                )
assert len(rows) == 360 and len(integrity) == 120
assert sum(r["origin"] == "previous96" for r in integrity) == 96
assert sum(r["origin"] == "new24" for r in integrity) == 24
medians = []
gains = []
paired = []
for protocol in PROTOCOLS:
    for problem in PROBLEMS:
        for algorithm in ALGORITHMS:
            common = dict(problem=problem, algorithm=algorithm, protocol=protocol)
            by = {}
            for condition in ("Full", "DSC"):
                cohort = [
                    r
                    for r in rows
                    if (r["problem"], r["algorithm"], r["protocol"], r["condition"])
                    == (problem, algorithm, protocol, condition)
                ]
                assert len(cohort) == 3
                hv = [r["hypervolume"] for r in cohort if r["hypervolume"] is not None]
                value = dict(
                    **common,
                    condition=condition,
                    n=3,
                    igd_plus=median(r["igd_plus"] for r in cohort),
                    cardinality=median(r["cardinality"] for r in cohort),
                    hypervolume=median(hv) if len(hv) == 3 else None,
                    hv_available_seeds=len(hv),
                    hv_independent_verified_seeds=sum(r["hv_independent_verified"] for r in cohort),
                )
                by[condition] = value
                medians.append(value)
            comparison = dict(**common)
            for metric in ("igd_plus", "hypervolume"):
                f, d = (by[c][metric] for c in ("Full", "DSC"))
                gain = relative_gain(f, d, minimize=metric == "igd_plus")
                comparison.update(
                    {
                        f"{metric}_Full": f,
                        f"{metric}_DSC": d,
                        **{
                            f"{metric}_{key}": gain[key]
                            for key in ("percent", "classification", "baseline_zero")
                        },
                    }
                )
            comparison.update(
                cardinality_Full=by["Full"]["cardinality"],
                cardinality_DSC=by["DSC"]["cardinality"],
                hv_verified_seeds_Full=by["Full"]["hv_independent_verified_seeds"],
                hv_verified_seeds_DSC=by["DSC"]["hv_independent_verified_seeds"],
            )
            gains.append(comparison)
            for seed in (202612151, 202612152, 202612153):
                cohort = {
                    r["condition"]: r
                    for r in rows
                    if (r["problem"], r["algorithm"], r["protocol"], r["seed"])
                    == (problem, algorithm, protocol, seed)
                }
                item = dict(**common, seed=seed)
                for metric in ("igd_plus", "hypervolume"):
                    f, d = (cohort[c][metric] for c in ("Full", "DSC"))
                    gain = relative_gain(f, d, minimize=metric == "igd_plus")
                    item.update(
                        {
                            f"{metric}_Full": f,
                            f"{metric}_DSC": d,
                            **{
                                f"{metric}_{key}": gain[key]
                                for key in ("percent", "classification", "baseline_zero")
                            },
                        }
                    )
                item.update(
                    cardinality_Full=cohort["Full"]["cardinality"],
                    cardinality_DSC=cohort["DSC"]["cardinality"],
                )
                if protocol == "history_equal":
                    assert item["cardinality_Full"] == item["cardinality_DSC"]
                paired.append(item)
divergences = []
for problem in PROBLEMS:
    for algorithm in ALGORITHMS:
        selected = {
            r["protocol"]: r
            for r in gains
            if (r["problem"], r["algorithm"]) == (problem, algorithm)
        }
        for metric in ("igd_plus", "hypervolume"):
            for first, second in combinations(PROTOCOLS, 2):
                a, b = (selected[p][f"{metric}_classification"] for p in (first, second))
                if a != b and "unavailable" not in (a, b):
                    divergences.append(
                        dict(
                            problem=problem,
                            algorithm=algorithm,
                            metric=metric,
                            first_protocol=first,
                            second_protocol=second,
                            first_classification=a,
                            second_classification=b,
                            first_gain_percent=selected[first][f"{metric}_percent"],
                            second_gain_percent=selected[second][f"{metric}_percent"],
                        )
                    )
changes = []
for problem in PROBLEMS:
    for algorithm in ALGORITHMS:
        for condition in ("Full", "DSC"):
            lookup = {
                r["protocol"]: r
                for r in medians
                if (r["problem"], r["algorithm"], r["condition"]) == (problem, algorithm, condition)
            }
            changes.append(
                dict(
                    problem=problem,
                    algorithm=algorithm,
                    condition=condition,
                    **{f"igd_{p}": lookup[p]["igd_plus"] for p in PROTOCOLS},
                    **{f"cardinality_{p}": lookup[p]["cardinality"] for p in PROTOCOLS},
                    history_vs_final_igd_gain_percent=relative_gain(
                        lookup["conventional"]["igd_plus"],
                        lookup["history_nd"]["igd_plus"],
                        minimize=True,
                    )["percent"],
                )
            )
for name, data in (
    ("results.csv", rows),
    ("medians.csv", medians),
    ("gains.csv", gains),
    ("paired_gains.csv", paired),
    ("comparative_divergences.csv", divergences),
    ("verification_divergences.csv", failures),
    ("integrity.csv", integrity),
    ("selection.csv", selection),
    ("costs.csv", costs),
    ("archive_changes.csv", changes),
):
    write_csv(name, data)
counts = {
    p: {
        metric: {
            label: sum(r[f"{metric}_classification"] == label for r in gains if r["protocol"] == p)
            for label in ("improves", "worsens", "ties", "unavailable")
        }
        for metric in ("igd_plus", "hypervolume")
    }
    for p in PROTOCOLS
}
coverage = {
    p: dict(
        igd_complete=sum(r["protocol"] == p for r in rows),
        hv_available=sum(r["protocol"] == p and r["hypervolume"] is not None for r in rows),
        hv_independent_verified=sum(
            r["protocol"] == p and r["hv_independent_verified"] for r in rows
        ),
    )
    for p in PROTOCOLS
}
manifest = dict(
    base_commit="26ac8f3f926f2a350849aaaab5eecf71b53d93de",
    valid_previous_runs=96,
    newer_coverage_runs=24,
    total_source_runs=120,
    consolidated_protocol_rows=360,
    new_optimizations=0,
    model_queries=0,
    obsolete_A_maf8_maf9_runs_included=0,
    new_graphs=0,
    counts=counts,
    coverage=coverage,
    verification_divergences=failures,
    comparative_divergences=len(divergences),
    maximum_igd_independent_absolute_difference=max(r["igd_absolute_difference"] for r in rows),
    total_history_vectors=sum(r["history_rows"] for r in integrity),
    equal_cardinality_pairs=len(selection),
    equal_cardinality_range=[
        min(r["cardinality"] for r in selection),
        max(r["cardinality"] for r in selection),
    ],
    hv_stage_limits="2s per archive, 60s total; missing independent checks and missing HV remain explicit",
    campaign_enabled=False,
    automatic_main_merge=False,
)
atomic_json(REPORT / "manifest.json", manifest)
text = "# Full × DSC de máxima cobertura: três protocolos\n\n120 execuções reutilizadas (96 anteriores + 24 B); 6.000.000 vetores de otimização já pagos; zero novas otimizações e zero consultas ao modelo. DSC A de MaF8/MaF9 foi excluído. Não foram incluídos DTLZ1/2/WFG4, que não possuem pilotos integrais de 50k neste conjunto.\n\n"
text += "| Protocolo | IGD+ melhora/piora/empata (20 comparações) | HV melhora/piora/empata/indisponível | HV disponível/verificado (120 arquivos) |\n|---|---|---|---|\n"
for p in PROTOCOLS:
    i, h = counts[p]["igd_plus"], counts[p]["hypervolume"]
    c = coverage[p]
    text += f"| {p} | {i['improves']}/{i['worsens']}/{i['ties']} | {h['improves']}/{h['worsens']}/{h['ties']}/{h['unavailable']} | {c['hv_available']}/{c['hv_independent_verified']} |\n"
text += "\nAs comparações usam medianas das três sementes e ganhos relativos DSC frente a Full. HV de coortes incompletas não recebe mediana: valores ausentes ficam nulos. Um valor exato disponível e sua verificação independente têm estados separados. [Resultados individuais](results.csv), [medianas](medians.csv), [ganhos](gains.csv), [pares por semente](paired_gains.csv).\n\n"
text += "## Tabelas completas\n\n"
for p in PROTOCOLS:
    text += f"### {p}\n\n| Benchmark | Algoritmo | IGD+ Full | IGD+ DSC | Ganho (%) | HV Full | HV DSC | Ganho HV (%) | Cardinalidade Full/DSC |\n|---|---|---:|---:|---:|---:|---:|---:|---|\n"

    def fmt(v):
        return "pendente/indefinido" if v is None else f"{v:.6g}"

    for r in gains:
        if r["protocol"] == p:
            text += f"| {r['problem'].upper()} | {r['algorithm']} | {fmt(r['igd_plus_Full'])} | {fmt(r['igd_plus_DSC'])} | {fmt(r['igd_plus_percent'])} | {fmt(r['hypervolume_Full'])} | {fmt(r['hypervolume_DSC'])} | {fmt(r['hypervolume_percent'])} | {fmt(r['cardinality_Full'])}/{fmt(r['cardinality_DSC'])} |\n"
    text += "\n"
text += f"## Divergências e conclusões\n\nHá {len(failures)} divergências de verificação e {len(divergences)} mudanças de classificação entre protocolos/indicadores. Estas últimas são sensibilidade ao arquivo, não erros de cálculo. [Mudanças de classificação](comparative_divergences.csv), [verificações](verification_divergences.csv), [efeito final→histórico](archive_changes.csv).\n\n"
text += f"Todos os 360 IGD+ foram conferidos por implementação Java independente, usando toda a referência congelada; diferença absoluta máxima {manifest['maximum_igd_independent_absolute_difference']:.6g}. A mesma implementação certifica antichain dos arquivos e, no histórico completo, que todo vetor viável excluído é dominado ou duplicado em objetivos. Hashes originais, associação X/F/G/H, duplicatas de decisões e normalização foram conferidos. [Integridade](integrity.csv).\n\n"
text += "O protocolo convencional conserva o arquivo final original. O histórico ND utiliza exclusivamente as 50.000 avaliações de otimização, incluindo inicialização, com não dominância global nos oito objetivos; verificações operacionais das âncoras são excluídas. O terceiro protocolo usa o mesmo k em cada par Full/DSC: min(48, ND Full, ND DSC) nos evolutivos e min(100, ND Full, ND DSC) no MOLA. Não há preenchimento com duplicatas.\n\n"
text += "A diversidade é uma seleção gulosa determinística farthest-first, com escala dos intervalos observados no par de históricos ND e semente mais afastada do centro dessa caixa; empates têm regra lexicográfica fixa. Essa escala serve somente à seleção: IGD+/HV mantêm ideal, nadir e referências originais, sem clipping. A seleção ocorre antes de carregar a frente de referência. [Cardinalidades e escalas observadas](selection.csv).\n\n"
text += "O histórico ND oferece mais informação que o arquivo final, mas também pode ter cardinalidade muito maior. O protocolo de cardinalidade igual controla esse fator dentro de cada par, sem isolar todas as diferenças de busca ou provar superioridade de uma seleção por diversidade. A conclusão sobre DSC deve ser específica ao protocolo; três sementes não sustentam inferência confirmatória. DTLZ5/WFG3 continuam avaliados contra referências empíricas congeladas, sem certificação da frente completa. HV acumulado tem orçamento limitado, com pendências explícitas; não se usa aproximação nem substituição por zero. Não há gráficos.\n"
(REPORT / "summary.md").write_text(text, encoding="utf-8", newline="\n")
print(
    json.dumps(
        dict(
            counts=counts,
            coverage=coverage,
            verification_divergences=len(failures),
            comparative_divergences=len(divergences),
        ),
        indent=2,
    )
)
