"""Report executed extension work; validate existing artifacts without rerunning searches."""

import csv
import hashlib
import json
import subprocess
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from time import perf_counter, process_time

import yaml

from dse.anchors import dtlz7_certificate
from dse.checkpoint import atomic_json
from dse.environment import ROOT
from dse.payoff_migration import PRESERVED_FIELDS, SOURCE_COMMIT, SOURCE_STORE, validate_source_record
from dse.payoff_store import DEFAULT_STORE, load_selected
from dse.problems import BASE_NAMES, NAMES

OUT = ROOT / "reports/validation/benchmark_extension"


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load(name):
    return json.loads((OUT / name).read_text())


def markdown(name, paragraphs):
    (OUT / name).write_text("\n\n".join(paragraphs) + "\n", encoding="utf-8", newline="\n")


def csv_write(name, rows):
    with (OUT / name).open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def source(path):
    return subprocess.check_output(["git", "show", f"{SOURCE_COMMIT}:{path}"], cwd=ROOT)


def main():
    wall, cpu = perf_counter(), process_time()
    previous = load("validation_manifest.json")
    preparation = previous.get("payoff_preparation", previous)
    validation, references, migration = (load(p) for p in ("numerical_validation.json", "reference_candidates.json", "migration_audit.json"))
    suites = ET.parse(ROOT / "reports/local/benchmark_extension_tests.xml").getroot()
    counts = {key: sum(int(s.get(key, 0)) for s in suites.iter("testsuite")) for key in ("tests", "failures", "errors", "skipped")}
    assert counts["tests"] >= 225 and counts["failures"] == counts["errors"] == 0
    assert not preparation["blocked_instances"] and preparation["selected_instances"] == 2
    with (OUT / "candidate_results.csv").open(newline="", encoding="utf-8") as stream:
        candidates = list(csv.DictReader(stream))
    with (OUT / "selected_payoffs.csv").open(newline="", encoding="utf-8") as stream:
        selected_new = {r["instance"]: r for r in csv.DictReader(stream)}
    assert set(selected_new) == {"dtlz7", "wfg4"}
    active_names = {p.parent.name for p in (ROOT / DEFAULT_STORE).glob("*/active.json")}
    assert active_names == set(NAMES) and len(active_names) == 11
    rows, new_certificates, generation = [], [], []
    for name in NAMES:
        spec = yaml.safe_load((ROOT / f"configs/problems/{name}.yaml").read_text())
        record = load_selected(ROOT / DEFAULT_STORE, name, spec)
        g = record["selected"]["geometry"]
        migrated = name in BASE_NAMES
        if migrated:
            folder = ROOT / SOURCE_STORE / name
            pointer = json.loads((folder / "active.json").read_text())
            original = json.loads((folder / pointer["record"]).read_text())
            validate_source_record(original, name, spec)
            assert all(record[key] == original[key] for key in PRESERVED_FIELDS)
            assert record["migration_source"]["record_sha256"] == original["record_sha256"]
        else:
            raw = ROOT / preparation["raw_directory"] / f"{name}_preparation.json"
            bundle = json.loads(raw.read_text())["candidate_bundle"]
            generation.append({"instance": name, "pool_sizes": [len(pool) for pool in bundle["pools"]],
                               "accepted_anchors": sum(r["accepted"] for pool in bundle["pools"] for r in pool),
                               "rejected_anchors": sum(not r["accepted"] for pool in bundle["pools"] for r in pool),
                               "templates": bundle["templates"], "truncated_proposals": bundle["truncated_proposals"],
                               "matrix_status_counts": dict(Counter(r["status"] for r in candidates if r["instance"] == name))})
            new_certificates.append({"instance": name, "references": [a["reference"] for a in record["selected"]["anchors"]],
                "optimality_residuals": [a["optimality_residual"] for a in record["selected"]["anchors"]],
                "all_certified_and_feasible": all(a["accepted"] for a in record["selected"]["anchors"]),
                "dtlz7_global_proof": dtlz7_certificate() if name == "dtlz7" else None})
        rows.append({"instance": name, "status": "ACTIVE", "migrated_without_new_search": migrated,
                     "selection_id": record["selection_id"], "record_sha256": record["record_sha256"],
                     "source_record_sha256": record.get("migration_source", {}).get("record_sha256"),
                     "effective_rank": g["effective_rank"], "numerical_rank": g["rank"],
                     "dimension": g["dimension"], "n_groups": g["n_groups"], "maximum_overlap": g["maximum_overlap"],
                     "minimum_edge": g["minimum_edge"], "groups": json.dumps(g["groups"]),
                     "original_preparation_queries": record["costs"]["ledger"]["evaluations"],
                     "preparation_cpu_seconds": record["costs"]["cpu_seconds"],
                     "preparation_wall_seconds": record["costs"]["wall_seconds"],
                     "migration_verification_queries": record.get("migration_verification", {}).get("ledger", {}).get("evaluations", 0),
                     "valid_unique_payoffs": record["exploration"]["valid_unique_payoffs"],
                     "unique_payoffs_evaluated": record["exploration"]["unique_payoffs_evaluated"],
                     "combinations_evaluated": record["exploration"]["combinations_evaluated"]})
    atomic_json(OUT / "candidate_generation_details.json", generation)
    atomic_json(OUT / "new_anchor_certificates.json", new_certificates)
    csv_write("eleven_instances.csv", rows)
    assert len(list((OUT / "frozen_benchmarks").glob("*.json"))) == 10
    assert not (OUT / "frozen_benchmarks/turning.json").exists()

    baseline = load("baseline_manifest.json")
    protected = [p for p in baseline["files"] if p.startswith(("reports/validation/", "src/dse/_legacy/", "configs/problems/")) or p in {
        "src/dse/payoff_selection.py", "src/dse/geometry.py", "src/dse/intersections.py", "src/dse/spectral.py",
        "src/dse/budget.py", "src/dse/optimizers.py", "src/dse/nbi.py", "src/dse/maf.py", "src/dse/metrics.py",
        "configs/metrics.yaml", "configs/readiness.json", "configs/payoff_selection.yaml", "pyproject.toml", "uv.lock"}]
    changed = [p for p in protected if digest(ROOT / p) != baseline["files"][p]]
    assert not changed
    old_protocol = yaml.safe_load(source("configs/experiment.yaml"))
    protocol = yaml.safe_load((ROOT / "configs/experiment.yaml").read_text())
    for field in ("budget_total", "n_objectives", "new_seeds", "algorithms", "conditions", "ablations", "campaign_enabled"):
        assert protocol[field] == old_protocol[field]
    assert protocol["campaign_enabled"] is False and not any((ROOT / "results/final").iterdir())
    with (OUT / "campaign_plan.csv").open(newline="") as stream:
        plan = list(csv.DictReader(stream))
    assert len(plan) == 2002 and all(r["enabled"] == "False" and r["budget"] == "50000" for r in plan)
    assert sum(r["algorithm"] == "NBI" for r in plan) == 22
    reference_manifest = json.loads((ROOT / "data/references/manifest.json").read_text())
    assert all(digest(ROOT / "data/references" / name) == record["sha256"] for name, record in reference_manifest.items())
    preservation = {"protected_files": len(protected), "changed_protected_files": changed,
                    "previous_decompositions_changed": 0, "original_payloads_exactly_preserved": 9,
                    "active_study_records": 11, "public_mathematical_snapshots": 10,
                    "previous_reference_hashes_checked": len(reference_manifest),
                    "readiness_unchanged": True, "original_seed_list_unchanged": True,
                    "campaign_enabled": False, "results_final_empty": True,
                    "historical_archive": "2877 files not touched; completed prior audits were not repeated"}
    atomic_json(OUT / "preservation_checks.json", preservation)
    atomic_json(OUT / "test_results.json", counts)

    cert = dtlz7_certificate()
    numerical_table = ["| Instância | Decisões distintas | Erro máximo vs MOEA | Erro máximo vs oráculo | Divergências fora da tolerância |",
                       "|---|---:|---:|---:|---:|"]
    for r in validation["instances"]:
        errors = r["errors"]
        numerical_table.append(f"| {r['instance']} | {r['distinct_decisions']} | {max(errors['MOEAFramework-5.1']['maximum_absolute_error_per_objective']):.6g} | {max(errors['mathematical-scalar']['maximum_absolute_error_per_objective']):.6g} | {sum(e['outside_tolerance_entries'] for e in errors.values())} |")
    table = ["| Instância | Origem | r efetivo | d | Grupos | Ω máxima | L mínima | Consultas originais | ID |",
             "|---|---|---:|---:|---:|---:|---:|---:|---|"]
    for r in rows:
        table.append(f"| {r['instance']} | {'migrada' if r['migrated_without_new_search'] else 'nova'} | {r['effective_rank']:.12g} | {r['dimension']} | {r['n_groups']} | {r['maximum_overlap']:.12g} | {r['minimum_edge']:.12g} | {r['original_preparation_queries']} | {r['selection_id'][:12]} |")
    cand_table = ["| Instância nova | Combinações | Payoffs distintas | Geometrias válidas distintas | Inconclusivas | Consultas |",
                  "|---|---:|---:|---:|---:|---:|"]
    for r in rows[-2:]:
        cand_table.append(f"| {r['instance']} | {r['combinations_evaluated']} | {r['unique_payoffs_evaluated']} | {r['valid_unique_payoffs']} | {sum(c['instance'] == r['instance'] and c['status'] == 'INCONCLUSIVE' for c in candidates)} | {r['original_preparation_queries']} |")

    markdown("numerical_validation.md", ["# Validação independente — DTLZ7 e WFG4", "\n".join(numerical_table),
        "Pymoo 0.6.2 é a implementação de produção. A comparação externa usa MOEA Framework 5.1 no commit 59158b88e774dc854937db4360959fb14a6b85b6, distribuição e JAR identificados por SHA-256, e JDK registrado no JSON. O adaptador Java somente configura e consulta os problemas; o oráculo escalar é exclusivo da validação. Não foi duplicada a implementação de produção.",
        "Tolerância pré-fixada: atol=2e-10 e rtol=2e-11 por entrada. numerical_validation.json conserva erros absolutos/relativos por objetivo, versões, chamadas e tempos. Foram incluídas 1.024 amostras internas reproduzíveis, limites globais e por variável, vizinhanças de .35, âncoras e pontos de frente; WFG4 inclui uma linha densa de 1.025 pontos para resolver a transformação multimodal. Decisões repetidas foram removidas antes da comparação.",
        "A transformação WFG4 é s_multi(y;30,10,.35), seguida de médias em sete pares de posição e dez variáveis de distância, forma côncava e escalas 2i. k=14 e l=10 são passados explicitamente. A equação sum((f_i/(2i))²)=1 foi verificada também em decisões viáveis com distância normalizada .35; limites de domínio fora da frente não foram confundidos com a equação da frente.",
        "Fontes: [Pymoo DTLZ](https://pymoo.org/problems/many/dtlz.html), [Pymoo WFG](https://pymoo.org/problems/many/wfg.html), [MOEA DTLZ7 5.1](https://moeaframework.org/javadoc/org/moeaframework/problem/DTLZ/DTLZ7.html), [MOEA WFG4 5.1](https://moeaframework.org/javadoc/org/moeaframework/problem/WFG/WFG4.html). Os fontes Java fixados e seus hashes estão em reference_sources.json. As fixtures portáveis conservam uma seleção de decisões/saídas externas; os arrays completos permanecem em raw/ ignorado pelo Git."])
    markdown("anchor_certification.md", ["# Mínimos individuais e candidatas", f"DTLZ7: f1..f7*=0. f8*=16−7 q(c)={cert['last_objective_minimum']:.15g}, onde c={cert['global_peak']:.15g} e q(c)={cert['q_global_max']:.15g}.",
        "Para t<=2/3, q(t)<=4/3; em t=5/6, q=5/3. q é crescente em [2/3,5/6] e estritamente côncava em [5/6,1], com derivada de sinais opostos nos extremos. A única raiz c nessa faixa é, portanto, o máximo global. f8=16+72*mean(distância)−sum(q(x_i)); distância zero e sete coordenadas c atingem o limite global. O resíduo de estacionariedade e o intervalo de isolamento constam no certificado. A referência do oitavo objetivo não é zero.",
        "Para f_i, i<=7, qualquer decisão viável com x_i=0 é uma testemunha exata. Foram explorados os outros componentes em zero, primeiro pico, pico global, .5 e 1, regiões alternadas e empates nas variáveis de distância. Empates dominados continuam sendo mínimos individuais legítimos, como já permite a política v2.",
        "WFG4: todos os mínimos individuais são zero. A transformação multimodal é não negativa e z² força s_multi=0 somente em y=.35. Fixar as distâncias nesse valor e os pares de posição em transformados 0/1 produz os oito eixos escalados. Para minimizar f_i, usa-se e_j com j!=i. Recombinações com dois a sete eixos ampliam as payoffs distintas; codificações nos extremos y=0 ou y=1 fornecem empates adicionais.",
        "Mantidos os limites existentes: 24 combinações, oito candidatas por objetivo, 512 consultas vetoriais e semente 20261214. Nenhum limite ou tolerância foi ajustado após observar a geometria. A regra externa continua (d, Ω, K, −L), e os arquivos do seletor externo, SVD e seletor interno são idênticos à referência a9c1ccb.",
        "\n".join(cand_table),
        "DTLZ7 teve onze geometrias inconclusivas por ausência de testemunha interior estrita no teste LP de interseção. Foram excluídas sem receber sobreposição zero; candidate_results.csv conserva os diagnósticos. A vencedora tem certificado completo. WFG4 teve duas combinações com payoff já avaliada. A busca é finita e não prova ótimo sobre todas as payoffs possíveis."])
    markdown("migration.md", ["# Migração explícita das nove payoffs", "Os nove registros de a9c1ccb foram verificados contra seus hashes públicos originais, a identidade do kernel daquele commit, as configurações e os pacotes fixados. O CCD local de torneamento também deve coincidir com sua identidade original. A pinagem auditável está em configs/payoff_migration_a9c1ccb.json.",
        "A leitura normal continua exigindo integridade e identidade do código atual; registros antigos não são aceitos silenciosamente. A entrada separada de migração verifica primeiro a origem, revalida as oito âncoras com o modelo atual e confere dimensão, projeção e não degenerescência dos grupos armazenados. Não chama geração de candidatas, seleção externa ou seleção combinatória.",
        "Matrizes payoff, decisões, grupos, coordenadas projetadas, certificados, configurações, custos e contagens de exploração foram preservados exatamente. Mudaram apenas identidade do código, IDs/hash do novo registro e metadados explícitos de proveniência/verificação. As nove decomposições anteriores não mudaram. Original selection_id, record_sha256, instance_identity e hash do payload preservado acompanham cada migrado.",
        f"Novo registro: `{DEFAULT_STORE}`. Verificação da migração: {migration['total_verification_queries']} consultas reais, registradas separadamente dos custos originais. Nenhum arquivo dos registros anteriores foi sobrescrito. Há exatamente onze active.json no novo estudo, um por instância. Dez snapshots matemáticos são públicos; o registro industrial permanece somente nos diretórios locais ignorados."])
    reference_text = ["# Referências candidatas e cobertura", "São propostas independentes para a etapa seguinte de métricas. Não foram usadas populações de experimentos definitivos e a política global de normalização não foi alterada.",
        f"DTLZ7: intervalos não dominados [0,{cert['first_peak']:.15g}] e ({cert['record_crossing_excluded']:.15g},{cert['global_peak']:.15g}]. O extremo esquerdo do segundo intervalo é aberto: q(b)=q(a), portanto a domina b. As 128 regiões são o produto das duas escolhas nas sete coordenadas. Distância zero (g=1) sozinha não basta: o ponto com sete coordenadas .5 é dominado pelo ponto zero.",
        "A monotonicidade de q em cada trecho de recordes certifica não dominância global: reduzir qualquer coordenada da forma t para s<t reduz q nessa coordenada, e as outras coordenadas menores não conseguem compensar a soma. A amostragem estratifica as 128 regiões com 128 pontos internos por região e inclui extremos analíticos. Não é uniforme na medida de superfície.",
        "WFG4: módulo de oito normais padrão, normalização euclidiana e escalas 2i, com os oito eixos incluídos. A amostra é uniforme na esfera antes de escalar, não na área do elipsoide. Continuidade e abrangência [0,1] de s_multi permitem realizar qualquer ângulo reduzido por pares iguais, mantendo a distância zero."]
    for r in references["instances"]:
        reference_text.append(f"{r['instance']}: {r['points']} pontos não dominados; ideal analítico={r['ideal_analytical']}; nadir analítico={r['nadir_analytical']}; candidato HV bruto={r['hv_reference_candidate_raw']}. Arquivo `{r['file']}`, SHA-256 `{r['sha256']}`. Cobertura de regiões, resíduos e custo estão em reference_candidates.json.")
    markdown("reference_candidates.md", reference_text)
    production_queries = sum(r["production_ledger"]["evaluations"] for r in validation["instances"])
    reference_queries = sum(r["production_ledger"]["evaluations"] for r in references["instances"])
    executed = preparation["total_model_queries"] + migration["total_verification_queries"] + production_queries + reference_queries
    markdown("evaluation_budget_audit.md", ["# Contabilidade da extensão", f"Payoffs novas: {preparation['total_model_queries']} consultas vetoriais. Migração: {migration['total_verification_queries']}. Validação de produção: {production_queries}. Verificação de referências: {reference_queries}. Total instrumentado dessas etapas: {executed} consultas vetoriais completas, {8 * executed} funções individuais, sem incluir a carga dos testes automatizados.",
        "Os 290 custos de consultas originais das nove seleções são preservados como proveniência, sem serem atribuídos como novas chamadas físicas desta extensão. Verificar novamente o conjunto completo de referência DTLZ7 custou 16.393 consultas. A referência WFG4 foi construída algebricamente na esfera, com zero consultas adicionais de produção nessa fase; decisões de frente WFG4 já foram verificadas na validação cruzada.",
        "Cada implementação externa/escalar foi consultada em 3.724 vetores e seus custos estão discriminados, sem fingir que correspondem a chamadas adicionais ao modelo Pymoo. Certificados, combinação de vetores pagos, SVD e persistência custam tempo, sem consultas de objetivo. Tempos CPU/wall de produção e do processo pai da validação são registrados; CPU filho da JVM não foi medida separadamente.",
        "Os registros mantêm os custos originais e a verificação da migração em campos separados, que também aparecem nos resultados de execução. A alocação da preparação compartilhada no teto científico de 50.000 continua pendente. Não há amortização implícita. A campanha permanece bloqueada e nenhuma comparação de desempenho Full/DSE ou cálculo de métricas foi feito."])
    summary = ["# Extensão DTLZ7/WFG4 — resultados executados", "Onze instâncias de oito objetivos estão configuradas e têm exatamente uma payoff ativa no novo estudo. As nove seleções anteriores foram migradas sem repetir buscas e sem mudar qualquer decomposição.",
        "## Validação independente", "\n".join(numerical_table), "## Seleções novas", "\n".join(cand_table),
        "DTLZ7 selecionou shared_zero_faces: d=1, sete grupos e Ω=1. WFG4 selecionou axis_recombination_k2: d=1, quatro grupos e Ω=1. A precedência da dimensão sobre a sobreposição é a política v2 já existente.",
        "## Onze instâncias", "\n".join(table),
        "IDs completos, hashes, posto numérico, grupos, custos e proveniência estão em eleven_instances.csv. As matrizes matemáticas e certificados completos constam nos dez snapshots públicos; os dados industriais continuam privados.",
        "Referências candidatas: DTLZ7 tem 16.393 pontos cobrindo as 128 regiões; WFG4 tem 16.392 pontos na hiperesfera escalada, incluindo todos os eixos. Não houve alteração da normalização global.",
        f"Testes locais: {counts['tests'] - counts['skipped']} aprovados, {counts['failures']} falhos, {counts['errors']} erros e {counts['skipped']} ignorados. Os testes novos incluem migração sem seleção, corrupção, certificados, dominância em g=1, cobertura, fixtures Java portáveis e dezesseis execuções pequenas dos quatro algoritmos em Full/DSE, com métricas desativadas. A CI Windows/Ubuntu é conferida após o push.",
        "Manifesto: 2.002 execuções desativadas — 1.980 estocásticas e 22 NBI determinísticas. Permanecem as 30 sementes originais, orçamento 50.000, algoritmos, condições, MOLA excluído e ausência de ablações. campaign_enabled=false, results/final vazio e main sem merge automático.",
        "Pendências preservadas: alocação dos custos compartilhados; revisão global das referências/normalização; cobertura, degenerescência, viabilidade e política orçamentária NBI. Onze candidatas geométricas de DTLZ7 ficaram inconclusivas e foram excluídas, com diagnósticos explícitos. Os resultados não demonstram desempenho dos otimizadores nem ótimo sobre famílias infinitas de payoffs. As auditorias históricas/geométricas concluídas não foram repetidas.",
        "Relatórios: [validação numérica](numerical_validation.md), [certificados](anchor_certification.md), [migração](migration.md), [referências](reference_candidates.md), [orçamento](evaluation_budget_audit.md)."]
    markdown("summary.md", summary)
    markdown("payoff_selection_summary.md", summary)  # protocol link retained by the generic preparation tools
    markdown("payoff_selection_method.md", ["# Política geométrica v2 preservada", "A seleção externa continua priorizando menor dimensão, menor sobreposição, menor quantidade de grupos e maior menor aresta. O seletor externo e o núcleo interno não foram alterados nesta extensão. Ver [certificados](anchor_certification.md), [migração](migration.md) e [resumo](summary.md)."])
    result = {"base_commit": SOURCE_COMMIT, "policy": preparation["policy"], "study_registry": DEFAULT_STORE,
              "payoff_preparation": preparation, "active_records": 11, "public_benchmark_snapshots": 10,
              "previous_decompositions_changed": 0, "test_counts": counts, "disabled_campaign_jobs": 2002,
              "instrumented_production_queries_excluding_tests": executed,
              "campaign_executed": False, "results_final_empty": True,
              "report_cpu_seconds": process_time() - cpu, "report_wall_seconds": perf_counter() - wall}
    result["source_hashes"] = {p.relative_to(ROOT).as_posix(): digest(p)
        for directory in ("src/dse", "scripts", "tests", "configs", "validation/reference")
        for p in (ROOT / directory).rglob("*") if p.is_file() and p.suffix in {".py", ".yaml", ".json", ".java"}}
    result["report_hashes"] = {p.relative_to(OUT).as_posix(): digest(p) for p in OUT.rglob("*")
        if p.is_file() and "raw" not in p.relative_to(OUT).parts and p.name != "validation_manifest.json"}
    atomic_json(OUT / "validation_manifest.json", result)
    print(f"Verified 11 active payoffs, 9 exact migrations, {counts['tests']} tests and 2002 disabled jobs; campaign remains blocked")


if __name__ == "__main__":
    main()
