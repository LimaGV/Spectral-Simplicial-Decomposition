"""Write numerical diagnostics from published CSVs; never evaluate models."""

import csv
import json
from statistics import median

from dse.environment import ROOT
from dse.evolutionary_analysis import relative_gain

REPORT = ROOT / "reports/validation/adaptive_dsc_performance"


def read(name):
    with (REPORT / name).open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def num(value):
    return float(value) if value not in (None, "") else None


def med(values):
    values = [v for v in values if v is not None]
    return median(values) if values else None


def main():
    results = read("results.csv")
    medians = read("medians.csv")
    gains = read("relative_gains.csv")
    curves = read("convergence.csv")
    archives = read("archive_comparison.csv")
    assert len(results) == 120 and len(archives) == 120, (
        "Complete the searches and synchronized histories before this final review"
    )
    assert all(r["complete_three_seeds"] == "True" for r in medians)
    diagnostics = {}
    for algorithm in ("NSGA-II", "NSGA-III", "MOEA/D", "MOLA"):
        selected = [r for r in gains if r["algorithm"] == algorithm]
        diagnostics[algorithm] = {
            metric: {
                c: sum(r[f"{metric}_classification"] == c for r in selected)
                for c in ("improves", "worsens", "ties", "unavailable")
            }
            for metric in ("igd_plus", "hypervolume")
        }
    text = "# Diagnóstico dos pilotos adaptativos\n\nOs números abaixo são descritivos, com três sementes por combinação; nenhuma inferência confirmatória ou ajuste metodológico é feito.\n\n"
    text += "| Algoritmo | IGD+ melhora/piora/empata | HV melhora/piora/empata |\n|---|---:|---:|\n"
    for a, values in diagnostics.items():
        first = values["igd_plus"]
        second = values["hypervolume"]
        text += f"| {a} | {first['improves']}/{first['worsens']}/{first['ties']} | {second['improves']}/{second['worsens']}/{second['ties']} |\n"
    lookup = {
        (r["problem"], r["algorithm"], r["condition"], r["seed"], int(r["budget"])): r
        for r in curves
        if r["available"] == "True"
    }
    terminal = []
    for r in results:
        key = tuple(r[k] for k in ("problem", "algorithm", "condition", "seed"))
        earlier = lookup.get((*key, 25000))
        later = lookup.get((*key, 50000))
        if earlier and later:
            gain = relative_gain(num(earlier["igd_plus"]), num(later["igd_plus"]), minimize=True)
            terminal.append(
                dict(
                    problem=r["problem"],
                    algorithm=r["algorithm"],
                    condition=r["condition"],
                    seed=r["seed"],
                    igd_25000=num(earlier["igd_plus"]),
                    igd_50000=num(later["igd_plus"]),
                    **gain,
                )
            )
    ties = sum(r["classification"] == "ties" for r in terminal)
    text += f"\nConvergência tardia: {ties} de {len(terminal)} históricos não tiveram redução de IGD+ entre 25k e 50k além da tolerância numérica previamente fixada (1e-10 + 1e-9 relativa). Isso identifica igualdade numérica nesse intervalo, sem declarar convergência global.\n\n"
    text += "| Algoritmo/condição | Redução mediana de IGD+ 25k→50k (%) |\n|---|---:|\n"
    for a in diagnostics:
        for c in ("Full", "DSC"):
            value = med(
                [r["percent"] for r in terminal if r["algorithm"] == a and r["condition"] == c]
            )
            text += (
                f"| {a} {c} | {value:.6g} |\n"
                if value is not None
                else f"| {a} {c} | indefinido |\n"
            )
    excluded = [
        r
        for r in results
        if num(r["nondominated_count"])
        and num(r["hv_excluded_points"]) == num(r["nondominated_count"])
    ]
    single = [r for r in results if num(r["nondominated_count"]) == 1]
    text += f"\nEm {len(excluded)} arquivos finais, todos os pontos ND ficaram fora da caixa de referência do HV, produzindo HV exatamente zero; esses pontos continuam em IGD+. Houve {len(single)} arquivos com apenas um ponto ND, para os quais spacing é indefinido. Não se substitui uma métrica ausente por zero.\n\n"
    losses = []
    for r in archives:
        change = relative_gain(num(r["a_igd_plus"]), num(r["b_igd_plus"]), minimize=True)
        if change["percent"] is not None:
            losses.append((change["percent"], r))
    losses.sort(key=lambda r: r[0], reverse=True)
    text += "| Exemplo de perda do arquivo final A | IGD+ A | IGD+ B | Redução usando B (%) | Pontos A/B |\n|---|---:|---:|---:|---:|\n"
    for change, r in losses[:5]:
        text += f"| {r['problem']} {r['algorithm']} {r['condition']} s={r['seed']} | {num(r['a_igd_plus']):.6g} | {num(r['b_igd_plus']):.6g} | {change:.6g} | {r['a_count']}/{r['b_count']} |\n"
    text += "\nB reúne mais consultas pagas e pode ter cardinalidade muito maior. A diferença A/B mostra informação não preservada no arquivo final, mas não isola a seleção ambiental da quantidade de pontos. B permanece exclusivamente diagnóstico.\n\n"
    text += "| Algoritmo/condição | Mediana de pontos finais ND | Mediana de pontos históricos ND | Retenção mediana de decisões de B em A |\n|---|---:|---:|---:|\n"
    for a in diagnostics:
        for c in ("Full", "DSC"):
            selected = [r for r in archives if r["algorithm"] == a and r["condition"] == c]
            ac = med([num(r["a_count"]) for r in selected])
            bc = med([num(r["b_count"]) for r in selected])
            ret = med([num(r["b_decision_retention_fraction"]) for r in selected])
            if ac is not None and bc is not None and ret is not None:
                text += f"| {a} {c} | {ac:.6g} | {bc:.6g} | {100 * ret:.6g}% |\n"
    text += "\nSobreposição: DTLZ5 e WFG3 repetem o objetivo 8 em todos os sete grupos (50.000 exposições, contra cerca de 7.143 para cada outro objetivo); MaF13 repete os objetivos 2/3 nos seis grupos. Essa assimetria de exposição é consequência dos grupos congelados, não uma alocação ajustada nesta etapa. MaF8/MaF9 têm sobreposição geométrica zero; as etiquetas repetidas em MaF9 continuam documentadas.\n\n"
    text += "Os CSV de grupos e extremos permitem inspecionar prejuízo nos objetivos omitidos. O arrependimento é relativo ao melhor valor observado no próprio histórico, sem usar novos modelos e sem interpretação causal isolada. Spacing baixo pode coexistir com pouca cobertura; entropia dos ganhos mede equilíbrio entre objetivos e não diversidade espacial. IGD+/HV e curvas são avaliados em conjunto.\n\n"
    text += "CPU/wall e RSS por caso incluem o núcleo do executor; o campo worker_resources acrescenta custo do trabalhador e auditoria. Históricos e HV possuem custos independentes. A reserva de memória e o número de trabalhadores estão em search_resources.json. As referências DTLZ5/WFG3 são empíricas congeladas e limitam as interpretações de convergência e ganhos.\n"
    (REPORT / "diagnostics.md").write_text(text, encoding="utf-8", newline="\n")
    with (REPORT / "terminal_convergence.csv").open("w", encoding="utf-8", newline="") as stream:
        if terminal:
            writer = csv.DictWriter(stream, list(terminal[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(terminal)
    summary = json.loads((REPORT / "validation_manifest.json").read_text(encoding="utf-8"))
    summary["diagnostic_counts"] = dict(
        numerical_late_stagnation_cases=ties,
        all_final_points_excluded_from_hv=len(excluded),
        single_point_final_archives=len(single),
    )
    summary["algorithm_gain_counts"] = diagnostics
    (REPORT / "validation_manifest.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    mola = [r for r in results if r["algorithm"] == "MOLA"]
    fullcomparisons = []
    for p in ("dtlz5", "wfg3", "maf8", "maf9", "maf13"):
        m = next(
            r
            for r in medians
            if r["problem"] == p and r["algorithm"] == "MOLA" and r["condition"] == "Full"
        )
        for a in ("NSGA-II", "NSGA-III", "MOEA/D"):
            b = next(
                r
                for r in medians
                if r["problem"] == p and r["algorithm"] == a and r["condition"] == "Full"
            )
            fullcomparisons.append(
                {
                    metric: relative_gain(
                        num(b[metric]), num(m[metric]), minimize=metric == "igd_plus"
                    )["classification"]
                    for metric in ("igd_plus", "hypervolume")
                }
            )
    counts = {
        metric: {
            c: sum(r[metric] == c for r in fullcomparisons)
            for c in ("improves", "worsens", "ties", "unavailable")
        }
        for metric in ("igd_plus", "hypervolume")
    }
    adequacy = REPORT / "mola_adequacy.md"
    body = adequacy.read_text(encoding="utf-8").split("\n## Evidência numérica\n")[0]
    body += "\n## Evidência numérica\n\n"
    body += f"MOLA Full frente a Full dos outros três algoritmos (15 comparações de medianas): `{json.dumps(counts, ensure_ascii=False)}`. Essa avaliação absoluta é separada das vitórias DSC e continua descritiva; as capacidades 100 e 48 diferem.\n\n"
    for c in ("Full", "DSC"):
        values = [r for r in mola if r["condition"] == c]
        if values:
            cpu = med([num(r["cpu_time"]) for r in values])
            wall = med([num(r["wall_time"]) for r in values])
            rss = max(num(r["memory_peak_rss_bytes"]) for r in values)
            body += f"MOLA {c}: {len(values)} buscas, CPU mediana {cpu:.6g}s, wall mediana {wall:.6g}s, pico máximo {rss / 1024**2:.6g}MiB. Todas as buscas concluídas passaram domínio, viabilidade, associação das respostas e orçamento completo, conforme o controlador.\n\n"
    body += "O perfil de custos, os arquivos por grupo e a cobertura de apenas cinco benchmarks integrais impedem transformar este piloto em aprovação automática para a campanha. Os dados sustentam uma revisão metodológica explícita do arquivo final e do protocolo futuro; nenhuma decisão nesta etapa depende exclusivamente de vitórias DSC.\n"
    adequacy.write_text(body, encoding="utf-8", newline="\n")
    summary_file = REPORT / "summary.md"
    body = summary_file.read_text(encoding="utf-8").split("\n## Diagnóstico numérico\n")[0]
    body += "\n## Diagnóstico numérico\n\n[Diagnóstico quantitativo](diagnostics.md): convergência tardia, arquivos fora da caixa HV, perdas A/B, retenção, cardinalidade e consumo computacional. [Adequação futura do MOLA](mola_adequacy.md), avaliada separadamente das vitórias DSC.\n"
    summary_file.write_text(body, encoding="utf-8", newline="\n")
    print(
        json.dumps(
            dict(algorithm_gain_counts=diagnostics, mola_full_counts=counts),
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
