"""Reports from executed payoff preparation, frozen records and the full test suite."""

import csv
import hashlib
import json
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
from time import process_time

import numpy as np
import yaml

from dse.checkpoint import atomic_json
from dse.environment import ROOT
from dse.nbi import chim
from dse.payoff_candidates import POLICY
from dse.payoff_store import load_selected
from dse.problems import NAMES

OUT = ROOT / "reports/validation/payoff_selection_v2"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def markdown(name, paragraphs):
    (OUT / name).write_text("\n\n".join(paragraphs) + "\n", encoding="utf-8", newline="\n")


def main():
    started = process_time()
    manifest = json.loads((OUT / "validation_manifest.json").read_text())
    assert manifest["policy"] == POLICY
    with (OUT / "selected_payoffs.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    with (OUT / "candidate_results.csv").open(encoding="utf-8", newline="") as stream:
        candidates = list(csv.DictReader(stream))
    assert len(rows) == 9 and {r["instance"] for r in rows} == set(NAMES) and not manifest["blocked_instances"]
    assert all(sum(c["instance"] == name and c["selected"] == "True" for c in candidates) == 1 for name in NAMES)
    suites = ET.parse(ROOT / "reports/local/payoff_selection_v2_final.xml").getroot()
    counts = {k: sum(int(s.get(k, 0)) for s in suites.iter("testsuite")) for k in ("tests", "failures", "errors", "skipped")}
    assert counts["tests"] >= 191 and counts["failures"] == counts["errors"] == 0
    atomic_json(OUT / "test_results.json", counts)
    private_raw = ROOT / manifest["raw_directory"]
    snapshots = OUT / "frozen_benchmarks"
    snapshots.mkdir(exist_ok=True)
    constraints, nbi, generations = [], [], []
    for row in rows:
        name = row["instance"]
        spec = yaml.safe_load((ROOT / f"configs/problems/{name}.yaml").read_text())
        record = load_selected(ROOT / manifest["store"], name, spec)
        assert record["selection_id"] == row["selection_id"]
        assert len(list((ROOT / manifest["store"] / name).glob("active.json"))) == 1
        if name != "turning":
            atomic_json(snapshots / f"{name}.json", record)  # audit snapshots, never active optimizer pointers
        preparation = json.loads((private_raw / f"{name}_preparation.json").read_text())
        bundle = preparation["candidate_bundle"]
        generations.append({"instance": name, "pool_sizes": [len(pool) for pool in bundle["pools"]],
                            "accepted_anchors": sum(r["accepted"] for pool in bundle["pools"] for r in pool),
                            "rejected_anchors": sum(not r["accepted"] for pool in bundle["pools"] for r in pool),
                            "truncated_proposals": bundle["truncated_proposals"],
                            "templates": [t["label"] for t in bundle["templates"]],
                            "combinations": [m["choices"] for m in preparation["matrices"]],
                            "turning_uniqueness_verified": all(c["unique"] for c in bundle["turning_uniqueness"]) if name == "turning" else None})
        for anchor in record["selected"]["anchors"]:
            # Industrial coordinates, responses and model coefficients stay private.
            constraints.append({"instance": name, "objective": anchor["objective"], "accepted": anchor["accepted"],
                                "certification": anchor["certification"],
                                "optimality_residual": anchor["optimality_residual"] if name != "turning" else None,
                                "inequality_residual": anchor["inequality_residual"] if name != "turning" else None})
        payoff = np.asarray(record["selected"]["payoff"])
        for label, group in [("Full", list(range(8))), *[(f"DSE_{i}", g) for i, g in enumerate(record["selected"]["geometry"]["groups"])]]:
            try:
                chim(payoff[np.ix_(group, group)])
                status, reason = "ALGEBRAIC_CHIM_VALID", "solver feasibility not assessed here"
            except ValueError as error:
                status, reason = "DEGENERATE_CHIM", str(error)
            nbi.append({"instance": name, "context": label, "group": group, "status": status, "reason": reason})
    atomic_json(OUT / "candidate_generation_details.json", generations)
    atomic_json(OUT / "selected_anchor_certification.json", constraints)
    atomic_json(OUT / "nbi_geometry_compatibility.json", nbi)

    baseline = json.loads((OUT / "baseline_manifest.json").read_text())
    protected = [p for p in baseline["files"] if p.startswith("src/dse/_legacy/") or
                 p.startswith("reports/validation/") or p.startswith("configs/problems/") or
                 p in {"src/dse/anchors.py", "src/dse/geometry.py", "src/dse/intersections.py", "src/dse/spectral.py",
                       "src/dse/maf.py", "src/dse/problems.py", "src/dse/optimizers.py", "src/dse/nbi.py",
                       "src/dse/budget.py", "src/dse/metrics.py", "configs/metrics.yaml", "uv.lock", "pyproject.toml"}]
    changed = [p for p in protected if digest(ROOT / p) != baseline["files"][p]]
    assert not changed
    prior_experiment = yaml.safe_load(subprocess.check_output(["git", "show", f"{baseline['commit']}:configs/experiment.yaml"], cwd=ROOT, text=True))
    experiment = yaml.safe_load((ROOT / "configs/experiment.yaml").read_text())
    for field in ("budget_total", "new_seeds", "n_objectives", "algorithms", "conditions", "ablations"):
        assert experiment[field] == prior_experiment[field]
    assert experiment["campaign_enabled"] is False
    archived = ROOT / "archive/legacy/manifest.csv"
    preservation = {"protected_files": len(protected), "changed_protected_files": changed,
                    "budget_and_seeds_unchanged": True, "campaign_disabled": True}
    references = ROOT / "data/references/manifest.json"
    if references.exists():
        source_references = json.loads(references.read_text())
        mismatches = [name for name, entry in source_references.items()
                      if digest(references.parent / name) != entry["sha256"]]
        assert not mismatches
        preservation.update(reference_files_checked=len(source_references), reference_hash_mismatches=mismatches)
    if archived.exists():
        with archived.open(encoding="utf-8-sig", newline="") as stream:
            history = list(csv.DictReader(stream))
        bad_archive = sum(digest(ROOT / "archive/legacy/recovered/simplexo_espectral" / r["relative_path"]) != r["sha256"] for r in history)
        missing = sum(not Path(r["source"]).exists() for r in history)
        bad_source = sum(digest(Path(r["source"])) != r["sha256"] for r in history if Path(r["source"]).exists())
        assert not bad_archive and not bad_source
        preservation.update(archived_files=len(history), archive_hash_mismatches=bad_archive,
                            original_hash_mismatches=bad_source, originals_unavailable=missing)
    assert not any((ROOT / "results/final").iterdir())
    preservation["results_final_empty"] = True
    atomic_json(OUT / "preservation_checks.json", preservation)

    table = ["| Instância | Payoffs válidas únicas | ID selecionado | d | K | Ω máxima | L mínima | Consultas | Certificação |",
             "|---|---:|---|---:|---:|---:|---:|---:|---|"]
    comparison = ["| Instância | Antiga d/K/Ω | Nova d/K/Ω | L antiga → nova | Consultas antigas → nova |",
                  "|---|---|---|---|---|"]
    for r in rows:
        table.append(f"| {r['instance']} | {r['valid_unique_payoffs']} | {r['selection_id'][:12]} | {r['dimension']} | {r['n_groups']} | {float(r['maximum_overlap']):.12g} | {float(r['minimum_edge']):.12g} | {r['model_queries']} | {r['certification']} |")
        comparison.append(f"| {r['instance']} | {r['canonical_dimension']}/{r['canonical_groups']}/{float(r['canonical_overlap']):.12g} | {r['dimension']}/{r['n_groups']}/{float(r['maximum_overlap']):.12g} | {float(r['canonical_minimum_edge']):.12g} → {float(r['minimum_edge']):.12g} | 8 → {r['model_queries']} |")
    with (ROOT / "reports/validation/payoff_selection/selected_payoffs.csv").open(encoding="utf-8", newline="") as stream:
        previous = {r["instance"]: r for r in csv.DictReader(stream)}
    # Preserve each private/local v1 artifact without loading it as a v2 record.
    for name, old in previous.items():
        directory = ROOT / "data/payoffs/geometric-payoff-selection-v1" / name
        pointer = json.loads((directory / "active.json").read_text())
        assert pointer["selection_id"] == old["selection_id"]
        assert pointer["record_sha256"] == old["record_sha256"]
        stored = json.loads((directory / pointer["record"]).read_text())
        from dse.checkpoint import fingerprint
        assert fingerprint({k: v for k, v in stored.items() if k != "record_sha256"}) == old["record_sha256"]
    preservation["v1_frozen_records_unchanged"] = len(previous)
    atomic_json(OUT / "preservation_checks.json", preservation)
    priority_changes = []
    priority_table = ["| Instância | v1 d/K/Ω | v2 d/K/Ω | Mesmas candidatas? |",
                      "|---|---|---|---|"]
    for r in rows:
        old = previous[r["instance"]]
        change = {"instance": r["instance"], "v1_dimension": int(old["dimension"]),
                  "v2_dimension": int(r["dimension"]), "v1_groups": int(old["n_groups"]),
                  "v2_groups": int(r["n_groups"]), "v1_overlap": float(old["maximum_overlap"]),
                  "v2_overlap": float(r["maximum_overlap"]),
                  "candidate_family_expanded": r["instance"] == "dtlz2"}
        priority_changes.append(change)
        same = "não: eixos certificados adicionados" if change["candidate_family_expanded"] else "sim"
        priority_table.append(f"| {r['instance']} | {old['dimension']}/{old['n_groups']}/{float(old['maximum_overlap']):.12g} | {r['dimension']}/{r['n_groups']}/{float(r['maximum_overlap']):.12g} | {same} |")
    with (OUT / "priority_change_comparison.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(priority_changes[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(priority_changes)
    degenerate = sum(r["status"] == "DEGENERATE_CHIM" for r in nbi)
    markdown("payoff_selection_method.md", ["# Seleção geométrica de payoff — geometric-payoff-selection-v2",
        "A camada externa compara (d, Ω máxima, K, -L mínima), sem pesos. Cada payoff usa exatamente um minimizador validado por objetivo. A camada interna de Z-score, SVD, entropia, posto efetivo, arredondamento da dimensão, cardinalidade d+1, interseções e seleção combinatória é reutilizada sem mudanças.",
        "Primeiro minimizar d inteiro; apenas nessa dimensão manter candidatas com Ω<=menor Ω nessa dimensão+1e-8; depois minimizar K inteiro; por último maximizar round(L,12). O desempate final usa a ordem determinística de geração, depois o identificador. A filtragem por níveis evita a não transitividade de comparadores epsilon par a par. O limiar do seletor interno permanece 1e-8 e sua hierarquia permanece intacta.",
        "Os limiares internos também são preservados: coluna constante quando std<=1e-10*max(1,max|P|); posto quando sigma>1e-10*sigma1; posto efetivo arredondado a 12 casas antes do teto; simplexo admissível quando sigma_min>1e-10*max(1,sigma_max) das arestas. Os arquivos usam índices de objetivos/grupos com base zero.",
        "Somente decomposições completas com cobertura dos oito rótulos são válidas. Posto zero, ausência de cobertura e resultados inconclusivos são excluídos sem receber Ω=0. Se nenhuma candidata passar, a instância fica BLOCKED, sem fallback fabricado.",
        "A solução é a melhor no conjunto finito avaliado, não uma prova de ótimo sobre todas as payoffs matematicamente possíveis. A política analítica histórica continua disponível como analytic-pareto-witness-v1. Os relatórios e artefatos da seleção geométrica v1 foram preservados sem alteração em seu diretório anterior; v2 tem um registro novo e separado.",
        "O congelamento mantém um active.json por instância e um registro imutável endereçado pelo hash de integridade. Uma seleção diferente não substitui o registro ativo. ID da seleção exclui tempos medidos; o hash do registro inclui custos. Alterações de fonte, dados, configuração ou pacotes são verificadas no carregamento. O hash detecta corrupção de JSON local confiável, não autentica alterações maliciosas.",
        "Para transportar o mesmo artefato entre ambientes, `python scripts/prepare_geometric_payoffs.py --import-snapshots` ativa os snapshots acadêmicos sem repetir a busca ou consultar funções. O custo original permanece anexado. Os oito checks reais do runtime continuam obrigatórios. O dado industrial exige uma transferência privada autorizada e o mesmo CCD.",
        "Na execução, carregam-se a mesma matriz, decisões e grupos para todos os algoritmos e sementes. O seletor externo não roda no pipeline de otimização. São feitas oito verificações vetoriais cobradas, a matriz armazenada é preservada e a dimensão é conferida. O arquivo de registro integra a identidade de retomada."])
    markdown("candidate_generation.md", ["# Geração e certificação de candidatas",
        "Limites padrão pré-fixados: 24 combinações de payoff, até oito candidatas por objetivo, teto de 512 consultas vetoriais por preparação e semente de geração 20261214. Templates analíticos vêm primeiro; o restante usa uma travessia de período completo por índices de produto misto com deslocamento/passo coprimos determinados pela semente e pelo nome da instância. Nenhuma resposta de otimizadores orienta a geração.",
        "MaF6: x1 nas extremidades certifica o mínimo individual; os blocos de distância exploram gradações 1e-6, 1e-4, 0,01 e 0,03, além do extremo superior. A regra nova admite empates dominados porque eles pertencem ao argmin individual; não impõe a antiga preferência Pareto como um quinto critério oculto.",
        "MaF9: pontos médios, vértices, quartos de lados, projeções da origem deslocada e representantes externos a 100 unidades na tangente. Esses externos entram somente como template completo, limitando misturas de alto posto. Toda decisão passa pelo domínio original. MaF13: testemunhas de resíduos zero em uma grade de quartos e no polo comum x1=1, que minimiza simultaneamente f2 e f3; os cinco objetivos extras conservam seu minimizador único.",
        "WFG3: variar apenas os blocos de posição que não alteram os mínimos certificados; payoffs idênticas codificadas são deduplicadas para álgebra, mantendo as combinações exploradas na auditoria. MaF8 tem minimizadores únicos. DTLZ5/6 usam somente a payoff canônica atualmente certificada nesta implementação; isso não afirma unicidade matemática de seus minimizadores. DTLZ2 adiciona templates com k=2..7 e mantém a canônica k=8: na linha i usa o eixo j=(i+1) mod k, sempre j!=i. O representante é uma decisão canônica de g=0 no eixo e_j. A não negatividade e j!=i provam o mínimo f_i=0 antes da consulta de verificação. Cada template recebe a dimensão calculada pelo mesmo SVD; não se força d. A geração dessas alternativas é uma ampliação explícita do conjunto de candidatas da v2.",
        "Torneamento: os oito certificados globais de região de confiança foram verificados via estacionariedade, semidefinição positiva, complementaridade e limite dual. Foi confirmada unicidade numérica nas oito funções; nenhuma família foi presumida. Dados, decisões e respostas industriais permanecem nos registros locais ignorados pelo Git.",
        "Tolerâncias v2, idênticas às da v1: ótimo 1e-10+1e-10*|referência|; desigualdades/igualdades 1e-8; caixa 1e-10; representação de testemunhas 2e-14; equivalência de sobreposição 1e-8; arestas arredondadas a 12 casas. A pertinência à família analítica é verificada antes da consulta. Um valor apenas próximo do ótimo sem essa evidência é rejeitado. Esses limites numéricos não tornam uma amostra arbitrária um ótimo global.",
        "Cada registro individual conserva objetivo, decisões, oito funções, referência, resíduos, origem, testemunha, tipo de certificado e tolerâncias. Os registros completos e todas as combinações estão em raw/; candidate_generation_details.json documenta tamanhos, templates e índices de combinação sem expor dados industriais."])
    markdown("evaluation_budget_audit.md", ["# Contabilidade da preparação compartilhada",
        f"Preparação formal das nove instâncias: {manifest['total_model_queries']} consultas vetoriais e {manifest['total_individual_functions']} funções individuais. CPU total incluindo relatório inicial={manifest['cpu_seconds_including_reporting']:.6f}s; tempo decorrido={manifest['wall_seconds_including_reporting']:.6f}s. Os CSVs discriminam cada instância e o custo de congelamento.",
        "A construção canônica usa oito consultas classificadas como anchor_search. Toda candidata individual distinta por objetivo é verificada com uma consulta candidate_verification. Os vetores completos já pagos são combinados nas payoffs; construção, SVD, seleção, certificados algébricos e persistência custam tempo, sem novas consultas de objetivo. Falhas de chamadas continuam cobradas pelo Ledger. Cache de geometria não duplica CPU incremental nos registros repetidos.",
        "As oito consultas canônicas da comparação antiga são um componente efetivamente executado da preparação nova; não são somadas outra vez como se fossem uma execução separada. O custo histórico de solver de torneamento é registrado, embora os passos de certificado/secular não consultem o modelo de funções.",
        "Cada execução posterior cobra oito consultas reais frozen_payoff_verification. Retomadas usam o estado salvo e não repetem essa fase. Os resultados expõem o custo compartilhado integral, as consultas reais da execução e a soma hipotética se todo o custo compartilhado fosse debitado a cada execução. Essa soma é identificada como cenário de contabilização, sem fingir que corresponde a novas chamadas físicas.",
        "A alocação justa da preparação compartilhada entre Full/DSE, algoritmos e sementes ainda exige decisão de protocolo. Ela não é amortizada automaticamente nem descontada silenciosamente. A campanha nova é bloqueada explicitamente mesmo se gates gerais forem alterados. Os 50.000 continuam sendo o orçamento científico previsto; nenhuma execução desse tamanho foi feita.",
        "Os testes de software são uma carga de validação separada dos custos de geração congelados. As 32 consultas exploratórias da v1 permanecem documentadas no manifesto histórico e não são atribuídas novamente à v2. A tabela exploratória anterior de DTLZ2 reutilizou apenas valores congelados, com zero consultas novas. A preparação formal v2 faz e cobra suas próprias verificações; não reutiliza os custos medidos da v1."])
    markdown("payoff_selection_validation.md", ["# Validação executada",
        f"Suíte local: {counts}. Linha de base anterior à correção: 191 aprovados. Foram testados os quatro níveis lexicográficos, equivalência relativa ao mínimo de sobreposição na menor dimensão, empates, limites inválidos, candidatos sem certificado, inviabilidade, geometrias inconclusivas, ausência de cobertura, orçamento insuficiente, integridade, registro ativo único e congelamento idempotente.",
        "Os casos conhecidos de DTLZ2, MaF6, MaF9, MaF13, MaF8 e WFG3 foram recalculados usando o núcleo geométrico do commit 347b3e9. Oito execuções pequenas de integração cobriram Full/DSE e os quatro algoritmos, com exatamente o mesmo ID/hash de payoff. Elas verificam interface e contadores; métricas foram desativadas e nenhum desempenho foi comparado. A retomada também foi comparada à execução ininterrupta.",
        "A fonte de seleção interna, SVD, interseções, benchmarks, política histórica, otimizadores e NBI permanece idêntica à base. Os nove registros ativos foram carregados novamente e verificados contra suas identidades. Oito snapshots matemáticos públicos acompanham os relatórios; são cópias inativas de auditoria. O registro industrial é exclusivamente local.",
        f"Foi examinada também a compatibilidade algébrica de {len(nbi)} CHIMs sem executar NBI: {degenerate} contextos Full/grupo DSE apresentam degenerescência. Em MaF6, o Full e três dos quatro grupos DSE são degenerados. Isso é registrado em nbi_geometry_compatibility.json e não é usado como critério extra de seleção. Uma geometria vencedora não garante sucesso ou melhoria dos otimizadores."])
    markdown("payoff_selection_summary.md", ["# Seleção geométrica de payoff — resultados executados",
        "Existe exatamente um registro ativo v2 selecionado para cada uma das nove instâncias. A mesma seleção será reutilizada por todos os algoritmos e sementes da instância. A correção da regra externa foi autorizada nesta tarefa; as regras matemáticas internas permanecem inalteradas. Os nove registros v1 continuam preservados no diretório próprio.",
        "\n".join(table), "## Comparação exclusivamente geométrica e de custo", "\n".join(comparison),
        "## Comparação com a política geométrica v1 preservada", "\n".join(priority_table),
        "DTLZ2 passa de d=7, K=1 e Ω=0 para d=1, K=4 e Ω=1 entre as candidatas avaliadas. Há dois fatores explícitos: inclusão das recombinações de eixos certificadas discutidas com o usuário e precedência da dimensão. Aplicar a regra v1 a esse conjunto ampliado ainda escolheria a canônica d=7, Ω=0. O resultado não é uma afirmação sobre todas as payoffs possíveis de DTLZ2.",
        "A ordem corrigida é decisiva: dimensão vem primeiro; sobreposição vem depois; em seguida número de grupos e separação. Por isso uma candidata pode vencer com aresta muito curta ou com mais grupos. Nenhum limiar foi ajustado para evitar ou favorecer esse resultado. Consultar candidate_results.csv para todas as alternativas, inclusive duplicatas e exclusões.",
        f"A checagem algébrica NBI encontrou {degenerate} CHIMs degenerados em {len(nbi)} contextos. Em MaF6 isso inclui três dos quatro grupos escolhidos e o Full. Esses diagnósticos não alteraram os critérios geométricos nem acionaram outro método de otimização.",
        "MaF13 conserva cinco linhas coincidentes obrigatórias, pois f4..f8 têm um único minimizador comum. Como restam só três outras linhas, há no máximo quatro posições distintas e d<=3. Um simplexo não degenerado contém no máximo uma dessas cinco etiquetas; há no máximo C(3,d)<=3 geometrias de células que contêm essa posição. Cobrir as cinco etiquetas força uma repetição geométrica e Ω máxima=1. O polo comum de f2/f3 permite d=1, caso analítico adicional validado.",
        f"Testes: {counts['tests']} executados, {counts['tests']-counts['skipped']} aprovados, {counts['failures']} falhos e {counts['skipped']} ignorados. A CI portável é verificada após o envio da branch; a preparação completa registrada foi executada no Windows com os dados locais.",
        "Pendências: decidir e revisar a alocação da preparação compartilhada no orçamento por execução; congelar referências/normalização; resolver as pendências NBI. A busca é finita e não prova otimalidade sobre todas as payoffs admissíveis. O critério geométrico não garante qualidade dos otimizadores, e famílias sensíveis a arredondamentos exigem o uso do registro congelado. A campanha permanece desativada, results/final vazio e main sem merge automático."])
    manifest.update(test_counts=counts, public_frozen_benchmark_snapshots=8,
                    report_postcheck_cpu_seconds=process_time() - started,
                    nbi_degenerate_contexts=degenerate, active_payoff_records=9,
                    candidate_combinations_reported=len(candidates))
    manifest["source_hashes"] = {p.relative_to(ROOT).as_posix(): digest(p)
        for directory in ("src/dse", "scripts", "tests", "configs") for p in (ROOT / directory).rglob("*")
        if p.is_file() and p.suffix in {".py", ".yaml", ".json"}}
    manifest["report_hashes"] = {p.relative_to(OUT).as_posix(): digest(p) for p in OUT.rglob("*")
        if p.is_file() and "raw" not in p.relative_to(OUT).parts and p.name != "validation_manifest.json"}
    atomic_json(OUT / "validation_manifest.json", manifest)
    print("Built payoff selection reports; nine active records verified; campaign remains blocked")


if __name__ == "__main__":
    main()
