"""Describe benchmark-specific findings from the completed pilot CSVs."""

import csv
from statistics import median

from dse.environment import ROOT

REPORT = ROOT / "reports/validation/adaptive_dsc_performance"


def read(name):
    with (REPORT / name).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def main():
    medians = read("medians.csv")
    archives = read("archive_comparison.csv")
    groups = read("group_diagnostics.csv")
    results = read("results.csv")
    assert len(results) == len(archives) == 120

    def value(problem, algorithm, condition, metric):
        return float(
            next(
                r[metric]
                for r in medians
                if (r["problem"], r["algorithm"], r["condition"]) == (problem, algorithm, condition)
            )
        )

    def historical(problem, algorithm, condition):
        return median(
            float(r["b_igd_plus"])
            for r in archives
            if (r["problem"], r["algorithm"], r["condition"]) == (problem, algorithm, condition)
        )

    text = "# Interpretação por benchmark\n\nTodos os valores citados são medianas das três sementes, salvo indicação explícita. As diferenças são descritivas e não demonstram causalidade isolada da decomposição, pois os arquivos finais têm capacidades diferentes. Nenhum resultado motivou ajuste de payoff, referência, grupos, hiperparâmetros ou indicador.\n\n"
    text += "## DTLZ5 e WFG3\n\nEm DTLZ5, os quatro algoritmos melhoraram IGD+ e HV com DSC. Em WFG3, NSGA-II, NSGA-III e MOLA melhoraram ambos, enquanto MOEA/D piorou ambos. A divisão em sete grupos mantém cerca de 7.143 consultas por grupo e repete o objetivo 8 em todos eles. Esses efeitos de exposição e alocação estão congelados e não foram ajustados. As referências empíricas congeladas não certificam a frente completa, o nadir ou convergência global.\n\n"
    text += "## MaF8\n\n"
    af = value("maf8", "MOLA", "Full", "igd_plus")
    ad = value("maf8", "MOLA", "DSC", "igd_plus")
    nf = value("maf8", "MOLA", "Full", "nondominated_count")
    nd = value("maf8", "MOLA", "DSC", "nondominated_count")
    bf, bd = (historical("maf8", "MOLA", c) for c in ("Full", "DSC"))
    text += f"MOLA piorou IGD+ ({af:.6g} → {ad:.6g}) e HV; a cardinalidade final ND mediana caiu de {nf:g} para {nd:g}. Seus arquivos ficaram abaixo da capacidade 100 por grupo. O IGD+ mediano do histórico também piorou ({bf:.6g} → {bd:.6g}), portanto a perda de qualidade não se explica somente pela retenção no arquivo final. A pequena quantidade de soluções e a variação entre sementes indicam dificuldades de cobertura e progresso com os parâmetros mantidos. NSGA-II melhorou ambos os indicadores; NSGA-III melhorou IGD+ e piorou HV; MOEA/D piorou ambos.\n\n"
    text += "## MaF9\n\n"
    igd = [value("maf9", "NSGA-II", c, "igd_plus") for c in ("Full", "DSC")]
    m = [value("maf9", "MOLA", c, "igd_plus") for c in ("Full", "DSC")]
    b = [historical("maf9", "MOLA", c) for c in ("Full", "DSC")]
    text += f"NSGA-II Full apresentou HV zero nas três sementes e IGD+ mediano {igd[0]:.6g}; DSC reduziu o IGD+ para {igd[1]:.6g}. NSGA-III e MOEA/D pioraram IGD+/HV com DSC. MOLA teve HV zero em ambas as condições nas três sementes, embora IGD+ final tenha caído de {m[0]:.6g} para {m[1]:.6g}. A comparação dos históricos MOLA é menos favorável à magnitude desse ganho: {b[0]:.6g} Full e {b[1]:.6g} DSC.\n\n"
    pair = next(
        r
        for r in archives
        if (r["problem"], r["algorithm"], r["condition"], r["seed"])
        == ("maf9", "MOLA", "Full", "202612152")
    )
    text += f"Na semente 202612152, MOLA Full retornou A com IGD+ {float(pair['a_igd_plus']):.6g}, enquanto B contém soluções pagas com IGD+ {float(pair['b_igd_plus']):.6g}. Isso evidencia perda de informação relevante na seleção do arquivo final. A/B também diferem em cardinalidade; B não substitui A no resultado principal. HV zero decorre da caixa de referência fixa, não de ausência de soluções viáveis, e pontos fora dessa caixa continuam participando do IGD+.\n\n"
    text += "## MaF13\n\nNSGA-II e NSGA-III melhoraram os dois indicadores principais. MOEA/D e MOLA melhoraram IGD+ e pioraram HV, portanto as conclusões dependem do aspecto da aproximação observado. O grupo de seis arquivos, a repetição dos objetivos 2/3 e os pontos coincidentes preservam a geometria anterior; não houve separação artificial. Os indicadores complementares e os extremos por objetivo ajudam a descrever regularidade e cobertura, sem atribuir a divergência a uma única causa.\n\n"
    text += "## Objetivos omitidos e viabilidade\n\nO quadro usa o diagnóstico já calculado: arrependimento médio normalizado em relação ao melhor valor observado no próprio histórico viável. Para cada benchmark, mostra o algoritmo com maior diferença entre a mediana dos arrependimentos omitidos e incluídos, agregando seus grupos/sementes DSC. Índices de objetivo nos CSVs começam em zero. Essa diferença é um sinal descritivo, não uma métrica adicional de ranking nem uma comparação causal entre conjuntos de objetivos.\n\n"
    text += "| Benchmark | Algoritmo | Arrependimento incluídos | Arrependimento omitidos |\n|---|---|---:|---:|\n"
    for problem in ("dtlz5", "wfg3", "maf8", "maf9", "maf13"):
        options = []
        for algorithm in ("NSGA-II", "NSGA-III", "MOEA/D", "MOLA"):
            selected = [
                r
                for r in groups
                if (r["problem"], r["algorithm"], r["condition"]) == (problem, algorithm, "DSC")
                and r["omitted_regret_mean"]
            ]
            inc = median(float(r["included_regret_mean"]) for r in selected)
            omit = median(float(r["omitted_regret_mean"]) for r in selected)
            options.append((omit - inc, algorithm, inc, omit))
        _, algorithm, inc, omit = max(options)
        text += f"| {problem.upper()} | {algorithm} | {inc:.6g} | {omit:.6g} |\n"
    text += "\nTodos os 6.000.000 vetores de otimização passaram os limites de domínio, viabilidade G/H e verificação de associação das respostas. A conferência independente de respostas foi feita nos testes reduzidos; os arquivos finais das buscas integrais foram associados exatamente aos vetores pagos e filtrados globalmente em oito objetivos. Falhas de qualidade descritas acima não são classificadas como inviabilidade.\n\n"
    text += "## Consumo computacional e decisão sobre MOLA\n\n"
    for condition in ("Full", "DSC"):
        selected = [r for r in results if r["condition"] == condition]
        for algorithm in ("NSGA-II", "NSGA-III", "MOEA/D", "MOLA"):
            cohort = [r for r in selected if r["algorithm"] == algorithm]
            cpu = median(float(r["cpu_time"]) for r in cohort)
            wall = median(float(r["wall_time"]) for r in cohort)
            rss = max(float(r["memory_peak_rss_bytes"]) for r in cohort) / 1024**2
            text += f"{algorithm} {condition}: CPU mediana {cpu:.6g}s, wall mediana {wall:.6g}s e maior RSS observado {rss:.6g}MiB.\n\n"
    text += "Tempos referem-se ao executor e incluem suas fases registradas; diagnóstico de histórico e auditoria adicional têm custos separados. Dois trabalhadores foram usados conforme memória disponível, com BLAS em uma thread; wall não representa execução isolada na máquina. MOLA permanece somente nos pilotos: integração e retomada passaram, mas o custo, a baixa cobertura em MaF8, a perda A/B em MaF9 e a diferença de capacidades exigem revisão explícita de sua adequação futura. Vitórias DSC não constituem critério automático de inclusão.\n"
    (REPORT / "interpretation.md").write_text(text, encoding="utf-8", newline="\n")
    summary = REPORT / "summary.md"
    body = summary.read_text(encoding="utf-8").split("\n## Interpretação por benchmark\n")[0]
    body += "\n## Interpretação por benchmark\n\n[Interpretação dos resultados](interpretation.md): conflitos IGD+/HV, MaF8/MOLA, retenção em MaF9, objetivos omitidos, viabilidade e custos.\n"
    summary.write_text(body, encoding="utf-8", newline="\n")
    print("Benchmark interpretation written from the 120 completed cases; model queries: 0")


if __name__ == "__main__":
    main()
