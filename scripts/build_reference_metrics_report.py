"""Consolidate executed reference evidence; never generate payoffs or run optimizers."""

import csv
import hashlib
import json
import subprocess
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from time import perf_counter, process_time

import numpy as np
import yaml

from dse.checkpoint import atomic_json, fingerprint
from dse.environment import ROOT, capture
from dse.payoff_store import DEFAULT_STORE, KERNEL_FILES
from dse.reference_store import DEFAULT_REFERENCE_STORE, SYNTHETIC_NAMES, load_reference

OUT = ROOT / "reports/validation/references_and_metrics"
BASE = "c31029421a78a429cefbd271224e4eb471ecb968"


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def source(path):
    return subprocess.check_output(["git", "show", f"{BASE}:{path}"], cwd=ROOT)


def markdown(name, paragraphs):
    (OUT / name).write_text("\n\n".join(paragraphs) + "\n", encoding="utf-8", newline="\n")


def write_csv(name, rows):
    with (OUT / name).open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def all_costs(costs):
    previous = costs.get("prior_exploratory_preparation")
    return [costs, *(all_costs(previous) if previous else [])]


def vector(values):
    if len(set(values)) == 1:
        return f"[{values[0]:.9g}]×8"
    return "[" + ", ".join(f"{v:.7g}" for v in values) + "]"


def main():
    started, cpu = perf_counter(), process_time()
    root_xml = ET.parse(ROOT / "reports/local/references_metrics_tests.xml").getroot()
    counts = {key: sum(int(s.get(key, 0)) for s in root_xml.iter("testsuite")) for key in ("tests", "failures", "errors", "skipped")}
    assert counts["tests"] >= 254 and counts["failures"] == counts["errors"] == 0
    protocol = yaml.safe_load((ROOT / "configs/experiment.yaml").read_text())
    old_protocol = yaml.safe_load(source("configs/experiment.yaml"))
    for field in ("new_seeds", "budget_total", "n_objectives", "algorithms", "conditions", "ablations", "campaign_enabled"):
        assert protocol[field] == old_protocol[field]
    assert set(protocol["active_instances"]) == set(SYNTHETIC_NAMES)
    assert "turning" not in protocol["active_instances"] and protocol["campaign_enabled"] is False
    with (OUT / "campaign_plan.csv").open(newline="") as stream:
        jobs = list(csv.DictReader(stream))
    assert len(jobs) == 1820 and all(r["enabled"] == "False" and r["budget"] == "50000" for r in jobs)
    campaign_counts = Counter((r["algorithm"], r["condition"]) for r in jobs)
    assert all(campaign_counts[(algorithm, condition)] == (10 if algorithm == "NBI" else 300)
        for algorithm in protocol["algorithms"] for condition in protocol["conditions"])
    assert "turning" not in {r["problem"] for r in jobs}
    assert not any((ROOT / "results/final").iterdir())

    # Preservation checks only; completed benchmark/geometric audits are not rerun.
    protected = ["src/dse/" + p for p in KERNEL_FILES] + ["src/dse/optimizers.py", "src/dse/nbi.py", "configs/readiness.json"]
    protected += [f"configs/problems/{name}.yaml" for name in (*SYNTHETIC_NAMES, "turning")]
    changed = [p for p in protected if hashlib.sha256(source(p)).hexdigest() != digest(ROOT / p)]
    assert not changed
    with (ROOT / "reports/validation/benchmark_extension/eleven_instances.csv").open(newline="") as stream:
        previous_payoffs = list(csv.DictReader(stream))
    for old in previous_payoffs:
        folder = ROOT / DEFAULT_STORE / old["instance"]
        pointer = json.loads((folder / "active.json").read_text())
        record = json.loads((folder / pointer["record"]).read_text())
        assert pointer["record_sha256"] == old["record_sha256"] == record["record_sha256"]
        assert fingerprint({k: v for k, v in record.items() if k != "record_sha256"}) == record["record_sha256"]
    legacy_references = json.loads((ROOT / "data/references/manifest.json").read_text())
    assert all(digest(ROOT / "data/references" / name) == record["sha256"] for name, record in legacy_references.items())
    assert digest(ROOT / "configs/readiness.json") == hashlib.sha256(source("configs/readiness.json")).hexdigest()
    preservation = {"benchmark_and_payoff_kernel_files_unchanged": True, "changed_protected_files": changed,
        "synthetic_payoffs_exactly_preserved": 10, "inactive_industrial_payoff_exactly_preserved": True,
        "legacy_reference_files_preserved": len(legacy_references), "readiness_unchanged": True,
        "industrial_model_queries": 0, "TOPSIS_executed": False, "campaign_executed": False,
        "results_final_empty": True, "historical_archive": "2877 historical files not touched; no previous audits repeated"}
    atomic_json(OUT / "preservation_checks.json", preservation)

    rows, costs, sensitivity, evidence = [], [], [], []
    table = ["| Instância | Fonte | Pontos | Tipo | Ideal | Nadir | HV ref. normalizada | Estado |",
             "|---|---|---:|---|---|---|---|---|"]
    sensitivity_table = ["| Instância | Resoluções efetivas | IGD+ A=128 por resolução | Variação relativa entre as duas últimas |",
                         "|---|---|---|---:|"]
    for name in SYNTHETIC_NAMES:
        spec = yaml.safe_load((ROOT / f"configs/problems/{name}.yaml").read_text())
        record, path = load_reference(name, spec)
        draft = json.loads((OUT / f"raw/preparation/{name}/draft.json").read_text())
        info = record["evidence"]
        approximate = not info["analytic_front_description_complete"]
        stages = all_costs(record["preparation_costs"])
        queries = sum(c["ledger"]["evaluations"] for c in stages)
        state = "CONGELADA; aproximação limitada" if approximate else "CONGELADA; frente analítica conhecida"
        origin = "imagem relevante parametrizada + filtro finito" if approximate else "referência analítica amostrada"
        row = {"instance": name, "source": origin, "points": record["points"], "type": info["reference_type"],
            "ideal": json.dumps(record["ideal"]), "nadir": json.dumps(record["nadir"]), "nadir_status": info["nadir_status"],
            "hv_reference_normalized": json.dumps(record["hv_reference_normalized"]), "hv_reference_raw": json.dumps(record["hv_reference_raw"]),
            "FU": json.dumps(record["FU"]), "FN": json.dumps(record["FN"]), "state": state,
            "reference_id": record["reference_id"], "record_sha256": record["record_sha256"], "data_sha256": record["data_sha256"],
            "preparation_queries_including_exploration": queries, "limitations": info["limitations"]}
        rows.append(row)
        costs.append({"instance": name, "model_queries": queries, "individual_functions": 8 * queries,
            "preparation_stages": len(stages), "cpu_seconds": sum(c["cpu_seconds"] for c in stages),
            "wall_seconds": sum(c["wall_seconds"] for c in stages), "objective_gradients": 0, "model_optimizers": 0})
        evidence.append({"instance": name, "evidence": info, "parameters": {k: record[k] for k in ("ideal", "nadir", "FU", "FN", "hv_reference_normalized", "hv_reference_raw")}})
        for entry in draft["sensitivity"]:
            sensitivity.append({"instance": name, **entry})
        values = [r for r in draft["sensitivity"] if r["test_points"] == 128]
        last, before = values[-1]["igd_plus"], values[-2]["igd_plus"]
        relative = abs(last - before) / max(abs(last), 1e-15)
        resolutions_text = ", ".join(str(r["reference_points"]) for r in values)
        values_text = ", ".join(format(r["igd_plus"], ".9g") for r in values)
        sensitivity_table.append(f"| {name} | {resolutions_text} | {values_text} | {relative:.6g} |")
        table.append(f"| {name} | {origin} | {record['points']} | {'empírica' if approximate else 'amostra analítica'} | {vector(record['ideal'])} | {vector(record['nadir'])} | [1.1]×8 | {state} |")
        with np.load(path, allow_pickle=False) as data:
            if name in {"dtlz7", "wfg4"}:
                assert digest(ROOT / f"data/references/candidates/{name}.npz") == record["data_sha256"]
            assert data["F"].shape == (record["points"], 8)
    write_csv("references.csv", rows)
    write_csv("preparation_costs.csv", costs)
    write_csv("igd_resolution_sensitivity.csv", sensitivity)
    atomic_json(OUT / "quality_evidence.json", evidence)
    atomic_json(OUT / "test_results.json", counts)
    queries = sum(r["model_queries"] for r in costs)
    markdown("references.md", ["# Referências congeladas dos dez benchmarks sintéticos", "\n".join(table),
        "Congelamento significa um único conjunto fixo e auditável para todos os algoritmos e sementes; não transforma uma aproximação empírica em frente exata. Há seis descrições de frente analítica e quatro aproximações explicitamente limitadas. references.csv contém parâmetros e hashes completos. Os dez registros/datasets públicos estão em frozen/; o registro ativo local está em data/references/frozen/reference-metrics-v1.",
        "DTLZ2: esfera unitária no ortante positivo, normais absolutas normalizadas e os oito eixos, com decisões inversas realizáveis. O arquivo anterior de 256 pontos é preservado como smoke-only. DTLZ7 e WFG4: reutilizados exatamente os 16.393/16.392 pontos e os mesmos hashes da extensão anterior; DTLZ7 cobre as 128 regiões e WFG4 mantém as escalas 2i.",
        "MaF8: todos os pontos do octógono são Pareto ótimos; fora de seu fecho convexo, a projeção reduz as distâncias aos vértices. Usam-se estratos triangulares de área igual, arestas, vértices e centro. MaF9: região Pareto poligonal da formulação canônica com o domínio já validado; a referência foi avaliada com as mesmas restrições, sem reparar ou alterar decisões. Nadir MaF8=2; MaF9=2*cos(pi/8), por simetria de vértices/retas opostas.",
        "MaF13: substituir os três resíduos por zero reduz ou mantém os oito objetivos. A frente dos três primeiros é S² no ortante positivo; os cinco últimos repetem u²+v^10+w^10. Sua faixa é [1/16,1], atingida em (0,1/sqrt(2),1/sqrt(2)) e nos eixos. Os oito objetivos são preservados, incluindo todas as cinco colunas repetidas.",
        "As referências são verificadas quanto a oito colunas finitas, decisões viáveis quando disponíveis, não dominância no conjunto finito, duplicatas, extremos, estratos de cobertura e distâncias L1 entre vizinhos. Estatísticas, resíduos e proveniência estão em quality_evidence.json. Igualdade de cosseno no polo e coordenada f8 prescrita são representadas pelo seu valor matemático exato na referência, com resíduo de realizabilidade medido contra o modelo numérico inalterado. Isso não é clipping da normalização."])
    markdown("completeness_limits.md", ["# Limitações de completude e decisões científicas",
        "Para oito objetivos, DTLZ5/6 e WFG3 não podem ser reduzidos à curva/linha pretendida. Isso é documentado por [Ishibuchi, Masuda e Nojima, 2016](https://ci-labo-omu.github.io/assets/paper/pdf_file/multiobjective/IEEE_TEVC_Accepted_Paper_IMN.pdf) e pela [documentação MOEA de DTLZ6](https://moeaframework.org/javadoc/org/moeaframework/problem/DTLZ/DTLZ6.html). A ressalva MaF6 além do arco já constava na validação anterior e não foi repetida como auditoria de benchmark.",
        "Foram avaliadas testemunhas construtivas nas formulações adotadas. Em DTLZ5/6/MaF6, f8=0 força o extremo do arco g=0, onde f1=1/8; as testemunhas viáveis têm f1 menor. Em WFG3, uma solução na linha com f8<=y precisa ter f7>=7*(1-y/16); uma decisão viável com distância transformada .1 viola esse limite. Nenhuma testemunha precisa ser alegada como globalmente não dominada para refutar a completude da referência restrita: em domínio compacto, algum dominador Pareto também fica fora da componente.",
        "As quatro aproximações amostram parâmetros construtivos da imagem relevante, estratos de cantos/limites, grade de distância e a componente degenerada certificada; depois removem dominadas e duplicatas no arquivo finito. Para as três formas trigonométricas, o polo (0,...,0,1) elimina a região f8>1: parametriza-se diretamente o intervalo restante. MaF6 também recebe um estrato raro obtido da desigualdade analítica de melhoria de um dos três primeiros objetivos, com interpolação angular e bisseção escalar, sem otimização do modelo.",
        "Não dominância interna é verificada; não dominância global de cada amostra, completude global e nadir verdadeiro dessas quatro frentes não estão certificados. Nadirs são estimativas independentes obtidas do arquivo de maior resolução, nunca de payoffs ou resultados de algoritmos. Os limites globais viáveis e o método estão registrados. A densidade sobre a frente não é uniforme nem recebe essa alegação. MaF6 possui menos de 16.384 pontos após a filtragem; nenhum ponto dominado foi retido para cumprir uma contagem arbitrária.",
        "Por essas razões, o bloqueio de referências/normalização de configs/readiness.json foi preservado byte a byte. As seis referências analíticas têm parâmetros fixos utilizáveis; o estudo global permanece impedido de executar até a revisão das quatro aproximações, além dos bloqueios de custo compartilhado e NBI."])
    markdown("normalization_and_metrics.md", ["# Normalização comum e contratos das métricas",
        "z=(f−ideal)/(nadir−ideal) nos oito objetivos originais, com extremos fixos por instância. Full/DSE, algoritmos e sementes usam o mesmo record_sha256. Não há inferência por população ou clipping em IGD+, HV ou Spacing. Faixa não positiva ou <=1e-12*max(1,|ideal|,|nadir|) é rejeitada explicitamente; nenhuma dimensão é descartada. FU=ideal e FN=nadir para as dez instâncias de minimização.",
        "IGD+ mantém a implementação moocore: média em R da menor norma de max(a−r,0), com p=1. A direção e a média foram verificadas por fórmula NumPy independente e casos de oito objetivos. É sempre calculado no espaço normalizado de oito dimensões.",
        "HV é exato, via moocore, com r=[1.1]*8 fixo. O ponto domina estritamente todos os vetores de cada referência congelada após normalização. Para as quatro estimativas de nadir isso não prova adequação ao nadir verdadeiro. Soluções com alguma coordenada >=r não geram volume positivo e são excluídas somente da chamada HV; continuam em IGD+, Spacing e entropia. Nenhum vetor é projetado/clippado para o cubo. Caixas de pontos abaixo do ideal mantêm seu volume correto. Casos analíticos de inclusão-exclusão verificam o resultado.",
        "Spacing preserva distâncias L1 até o vizinho mais próximo e desvio padrão amostral ddof=1. Duplicatas de objetivos são retidas e podem ter distância zero; população vazia/unitária retorna None. Uma árvore de vizinhos exata substitui a matriz quadrática de distâncias, preservando a definição e evitando a alocação n×n. O resultado foi comparado à definição por matriz de distâncias.",
        "Entropia preserva G=clip((y−FN)/(FU−FN),0,1), normalização dos ganhos e divisão por ln(8). Ganhos totais nulos retornam zero; extremos coincidentes contribuem zero mantendo ln(8). Ela mede equilíbrio dos ganhos de cada solução, não dispersão espacial da população. Entradas não finitas e dimensões incompatíveis são rejeitadas. TOPSIS não foi executado nesta etapa.",
        "As alterações de implementação se limitam à validação comprovadamente necessária de entradas/faixas, ao tratamento explícito de contribuição HV e à redução de memória de Spacing. Modelos, otimizadores, regras DSE, payoffs e grupos ficaram inalterados. [Documentação moocore](https://multi-objective.github.io/moocore/python/reference/functions.metrics.html) e [HV](https://multi-objective.github.io/moocore/python/reference/generated/moocore.hypervolume.html); a versão efetivamente fixada é 0.3.2, não a versão de desenvolvimento do site."])
    markdown("resolution_sensitivity.md", ["# Sensibilidade de IGD+ à resolução", "\n".join(sensitivity_table),
        "A=32 e A=128 são conjuntos viáveis independentes, gerados com sementes próprias e sem campanhas ou metaheurísticas. As referências em cada resolução são subconjuntos com extremos preservados do arquivo de maior resolução. O estudo mede a discretização dentro desse arquivo; não demonstra convergência global das quatro aproximações empíricas. Para arquivos menores, usam-se aproximadamente 1/4, 1/2 e todos os pontos, em vez de comparar três vezes o mesmo conjunto.",
        "igd_resolution_sensitivity.csv contém todos os valores e contagens efetivas. Não foi escolhido um limiar após observar os resultados e nenhuma família foi ajustada para melhorar desempenho de algoritmos. DTLZ7 mantém cobertura de 128 regiões na referência final original. Os custos das etapas de refinamento de amostragem permanecem na contabilidade."])
    markdown("preparation_and_preservation.md", ["# Custos, congelamento e preservação",
        f"Total instrumentado de preparação de referências: {queries} consultas vetoriais de produção, {8 * queries} funções individuais. preparation_costs.csv discrimina cada instância, CPU/wall e rascunhos exploratórios preservados. Esses valores excluem a carga dos testes automatizados. Custo de geração/verificação prévio de DTLZ7/WFG4 permanece como proveniência, sem ser cobrado novamente como chamadas físicas antigas.",
        "Foram preservados os rascunhos iniciais e seus custos. O refinamento mudou coordenadas de amostragem para respeitar uma região necessária de Pareto e cobrir setores raros, sem otimização de modelos nem dados de campanha. O custo de persistência/congelamento, com zero consultas, está em freezing_manifest.json. O arquivo WFG4 é algébrico e não exigiu chamadas adicionais ao modelo nesta preparação.",
        "Os dez registros são imutáveis e endereçados por conteúdo; hashes de arquivo e registro, identidade das métricas, instância e versões são verificados. A leitura de snapshots públicos usa exatamente os mesmos arquivos/IDs, permitindo CI e reprodução sem regeneração. Importar artefatos preserva os custos originais e não consulta modelos. Corrupção e substituição de registro ativo são recusadas.",
        "Dez payoffs sintéticas e a payoff industrial inativa foram preservadas com os mesmos hashes. Todas as especificações de problemas, kernel DSE, otimizadores e arquivos industriais continuam intactos. Nenhuma busca de payoffs foi chamada. O modelo de torneamento não executou; testes industriais e TOPSIS foram suspensos explicitamente conforme a exclusão temporária. O manifesto ativo tem dez benchmarks, mas o cadastro geral mantém onze para futura reintegração.",
        "O plano contém 1.820 jobs desativados: 600 NSGA-II, 600 NSGA-III, 600 MOEA/D e 20 NBI; 910 por condição. Sementes, orçamento 50.000, MOLA excluído, sem ablações, campaign_enabled=false e results/final vazio. Os 2.877 arquivos históricos não foram tocados e auditorias concluídas não foram repetidas."])
    markdown("summary.md", ["# Referências de Pareto e métricas — consolidação executada",
        "Dez referências e conjuntos de parâmetros foram congelados. Seis usam descrições analíticas conhecidas; DTLZ5/6, WFG3 e MaF6 são aproximações independentes explicitamente limitadas. O bloqueio científico global de referências/normalização permanece, além dos bloqueios de preparação compartilhada e NBI.",
        "\n".join(table),
        "DTLZ7 e WFG4 preservam exatamente os arquivos preparados na etapa anterior. MaF13 mantém a representação completa em oito objetivos, com cinco respostas repetidas. As referências incompletas de curva/linha não foram adotadas como frentes completas das instâncias de oito objetivos.",
        f"Testes locais: {counts['tests'] - counts['skipped']} aprovados, {counts['skipped']} ignorados explicitamente, {counts['failures']} falhos e {counts['errors']} erros. Incluem contratos analíticos, integridade, realizabilidade, cobertura e consistência de referências/normalização entre Full e DSE. Ruff passou; a CI Windows/Ubuntu é conferida após o push.",
        f"Preparação instrumentada: {queries} consultas vetoriais, com rascunhos e custos preservados. Nenhuma execução de torneamento, TOPSIS, metaheurística de construção de referência ou campanha definitiva. Payoffs/grupos e otimizadores foram preservados. Manifesto ativo: exatamente 1.820 jobs desativados.",
        "Relatórios: [referências](references.md), [limites de completude](completeness_limits.md), [métricas](normalization_and_metrics.md), [sensibilidade](resolution_sensitivity.md), [custos e preservação](preparation_and_preservation.md). Dados, parâmetros completos e hashes: references.csv e frozen/. A normalização é fixa por instância e compartilhada por todos os algoritmos e sementes."])
    environment = capture()
    environment.pop("interpreter", None)
    manifest = {"base_commit": BASE, "policy": "frozen-synthetic-reference-v1", "registry": DEFAULT_REFERENCE_STORE,
        "active_synthetic_references": 10, "analytic_front_descriptions": 6, "empirical_approximations": 4,
        "preparation_model_queries_including_exploration": queries, "test_counts": counts,
        "industrial_model_queries": 0, "topsis_executed": False, "payoff_search_executed": False,
        "campaign_executed": False, "disabled_campaign_jobs": 1820, "readiness_unchanged": True,
        "report_cpu_seconds": process_time() - cpu, "report_wall_seconds": perf_counter() - started, "environment": environment}
    manifest["source_hashes"] = {p.relative_to(ROOT).as_posix(): digest(p) for directory in ("src/dse", "scripts", "tests", "configs")
        for p in (ROOT / directory).rglob("*") if p.is_file() and p.suffix in {".py", ".yaml", ".json"}}
    manifest["report_hashes"] = {p.relative_to(OUT).as_posix(): digest(p) for p in OUT.rglob("*")
        if p.is_file() and "raw" not in p.relative_to(OUT).parts and p.name != "validation_manifest.json"}
    atomic_json(OUT / "validation_manifest.json", manifest)
    print(f"Built reference/metric reports: 10 frozen references, {queries} queries, 1820 disabled jobs; readiness remains blocked")


if __name__ == "__main__":
    main()
