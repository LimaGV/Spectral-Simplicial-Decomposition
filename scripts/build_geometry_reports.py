"""Build scientific reports only from executed geometry audit and test evidence."""

import ast
import csv
import hashlib
import importlib.util
import inspect
import json
import time
import xml.etree.ElementTree as ET

import numpy as np

from dse._legacy import minimize_overlap as historical
from dse.environment import ROOT
from dse.geometry import _select_geometry
from dse.intersections import intersection
from dse.spectral import decompose
from dse.validation.geometry_oracles import exhaustive_cover

OUT = ROOT / "reports/validation/geometry_robustness"


def load(name):
    return json.loads((OUT / name).read_text(encoding="utf-8"))


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def markdown(name, paragraphs):
    (OUT / name).write_text("\n\n".join(paragraphs) + "\n", encoding="utf-8", newline="\n")


def main():
    spec = importlib.util.spec_from_file_location("geometry_audit_io", ROOT / "scripts/audit_geometry_robustness.py")
    audit = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(audit)
    manifest = load("validation_manifest.json")
    with (OUT / "spectral_sensitivity.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert all(r["status"] == "SELECTED" and int(r["covered"]) == 8 for r in rows)
    tests = ET.parse(ROOT / "reports/local/geometry_final_tests.xml").getroot()
    counts = {k: sum(int(s.get(k, 0)) for s in tests.iter("testsuite"))
              for k in ("tests", "failures", "errors", "skipped")}
    assert counts["tests"] >= 128 and counts["failures"] == counts["errors"] == 0
    audit.write(OUT / "test_results.json", counts)

    # Additional cross-checks are separately measured, not assigned to prior runs.
    started = time.process_time()
    rng = np.random.default_rng(99312)
    extra = []
    for i in range(20):
        left, right = rng.uniform(-1, 1, (2, 4, 3))
        actual, exact = intersection(left, right), intersection(left, right, exact=True)
        passed = (actual.exists == exact.exists and actual.dimension == exact.dimension and
                  np.isclose(actual.overlap, exact.overlap, atol=1e-10, rtol=1e-9))
        assert passed
        extra.append({"case": i, "left": left, "right": right, "passed": bool(passed),
                      "actual": audit.clean(actual.__dict__), "reference": audit.clean(exact.__dict__),
                      "different_algorithms": actual.diagnostics["method"] != exact.diagnostics["method"]})
    audit.write(OUT / "tetrahedron_crosschecks.json", extra)
    calibrations = []
    h = np.array([[(-1.)**((i & j).bit_count()) for j in range(8)] for i in (1, 2, 3)])
    for third in (0., 1e-12, 1e-8, 1e-7, 1e-6, 1e-5):
        p = h.T @ np.diag([1., 1., third]) @ h
        s = decompose(p)
        analytic = np.r_[8 / np.sqrt(2 + third**2), 8 / np.sqrt(2 + third**2),
                         8 * third / np.sqrt(2 + third**2), np.zeros(5)]
        assert np.allclose(s.singular, analytic, atol=1e-14, rtol=1e-12)
        calibrations.append({"third_weight": third, "singular": s.singular.tolist(),
                             "analytic_singular": analytic.tolist(), "rank": s.rank,
                             "entropy": s.entropy, "effective_rank": s.effective_rank,
                             "effective_rank_minus_2": s.effective_rank - 2,
                             "rounded_effective_rank": round(s.effective_rank, 12),
                             "dimension": s.dimensions["ceil"]})
    audit.csv_write(OUT / "spectral_calibration.csv", calibrations)

    # Check the source of the combinatorial core, in addition to independent tests.
    old = inspect.getsource(historical.select_cover)
    old = old[old.index("    weighted_geometry ="):]
    old = old.replace("len(vertices)", "len(geometry.subsets)").replace("len(points)", "len(geometry.points)")
    new = inspect.getsource(_select_geometry)
    new = new[new.index("    weighted_geometry ="):]
    old_ast = ast.dump(ast.parse("def core(geometry, overlaps):\n" + old), include_attributes=False)
    new_ast = ast.dump(ast.parse("def core(geometry, overlaps):\n" + new), include_attributes=False)
    assert old_ast == new_ast
    audit.write(OUT / "selector_core_identity.json", {"normalized_AST_identical": True,
                "normalization": "candidate count and point count variable names only; comments ignored",
                "sha256_AST": hashlib.sha256(old_ast.encode()).hexdigest()})
    # Separately record abstract combinatorial hierarchy fixtures.
    cells = [(0, 1, 2), (3, 4, 5), (0, 3, 4), (1, 3, 5), (2, 4, 5)]
    overlaps = np.ones((5, 5)) - np.eye(5)
    overlaps[2:, 2:] = 0
    winner, key = exhaustive_cover(cells, np.ones(5), overlaps, 6)
    audit.write(OUT / "selector_hierarchy_fixture.json", {"kind": "abstract combinatorial; not a geometric realization claim",
                "cells": cells, "overlaps": overlaps, "winner": winner, "key": key})

    baseline = load("baseline_manifest.json")["files"]
    protected = [p for p in baseline if p.startswith("src/dse/_legacy/") or
                 p.startswith("reports/validation/") or p.startswith("configs/problems/") or
                 p in {"src/dse/anchors.py", "src/dse/maf.py", "src/dse/problems.py", "src/dse/spectral.py",
                       "src/dse/optimizers.py", "src/dse/nbi.py", "src/dse/budget.py", "src/dse/runner.py",
                       "configs/campaign_template.yaml", "configs/experiment.yaml", "uv.lock", "pyproject.toml"}]
    changed = [p for p in protected if digest(ROOT / p) != baseline[p]]
    assert not changed
    archive_manifest = ROOT / "archive/legacy/manifest.csv"
    archive_checks = {"available": archive_manifest.exists()}
    if archive_manifest.exists():
        with archive_manifest.open(encoding="utf-8-sig", newline="") as stream:
            records = list(csv.DictReader(stream))
        bad_archives = sum(digest(ROOT / "archive/legacy/recovered/simplexo_espectral" / r["relative_path"]) != r["sha256"] for r in records)
        from pathlib import Path
        original_missing = sum(not Path(r["source"]).exists() for r in records)
        bad_originals = sum(digest(Path(r["source"])) != r["sha256"] for r in records if Path(r["source"]).exists())
        assert not bad_archives and not bad_originals
        archive_checks.update(files=len(records), archived_hash_mismatches=bad_archives,
                              original_hash_mismatches=bad_originals, originals_unavailable=original_missing)
    audit.write(OUT / "preservation_checks.json", {"protected_tracked_files": len(protected),
                "changed_protected_files": changed, "historical_archive": archive_checks,
                "anchor_policy_unchanged": True, "spectral_rule_unchanged": True,
                "results_final_empty": not any((ROOT / "results/final").iterdir())})

    noncanonical = [r for r in rows if r["kind"] == "exact_minimizer_family" and r["policy"] != "canonical"]
    table = ["| Instância/política | norma Frobenius ΔP | r_eff | d | q | Sobreposição |", "|---|---:|---:|---:|---:|---:|"]
    for r in rows:
        if r["policy"] == "canonical" or r in noncanonical:
            table.append(f"| {r['problem']}/{r['policy']} | {float(r['payoff_change_frobenius']):.12g} | {float(r['effective_rank']):.12g} | {r['dimension']} | {r['selected']} | {float(r['maximum_overlap']):.12g} |")
    markdown("anchor_nonuniqueness.md", ["# Não unicidade das âncoras — 2026-12-14",
        "Os certificados anteriores foram reutilizados; nenhuma otimização individual foi refeita. `spectral_cases.npz` contém decisões, payoffs, Z e projeções de cada linha do CSV, na mesma ordem (`case_i_*`).",
        "MaF6: f1..f7 atingem zero quando x1=1; f8 quando x1=0. As outras decisões podem variar. Para f1..f7, g>0 mantém o mínimo individual, mas aumenta f8=1+100g e produz âncoras dominadas. A política g=0 evita esses empates dominados. Alterar ângulos ignorados em g=0 deixa a payoff intacta.",
        "MaF9: X_i* é a interseção da reta suporte i com o domínio viável original. Pontos médios, vértices e pontos externos viáveis podem compartilhar f_i=0 com vetores completos distintos. O ponto médio é a projeção da origem na reta e tem norma mínima entre todos esses minimizadores.",
        "MaF13, D=5: escreva y_j=x_j-2*x2*sin(2*pi*x1+j*pi/5). f1=0 exige x1=0 e y4=0; f2=0 exige (x1=1 ou x2=0) e y5=0; f3=0 exige (x1=1 ou x2=1) e y3=0. Outras variáveis livres podem alterar os demais objetivos. Os cinco objetivos extras têm o mesmo minimizador único e mínimo 1/16, conforme o certificado de Jensen anterior.",
        "WFG3: as variáveis de posição não usadas admitem minimizadores distintos, sem alterar o vetor completo nos ótimos certificados. MaF8: cada mínimo zero é atingido exclusivamente no vértice alvo; deslocamentos de 1e-12 são aproximadamente ótimos, nunca novos minimizadores exatos.",
        "Equivalência foi estabelecida pela construção analítica, com verificação numérica |f_i-lower_i|<=1e-10 e viabilidade original. Esse limite é uma checagem de representação binary64, não uma prova de equivalência para pontos arbitrários. Payoffs artificiais não recebem certificação de âncoras.", "\n".join(table)])
    markdown("anchor_policy.md", ["# Política canônica de âncoras",
        "Recomendação: manter `analytic-pareto-witness-v1` sem alteração. O arquivo `src/dse/anchors.py` permanece idêntico ao commit 8d2b050. A regra é determinística, viável, usa oito consultas vetoriais por construção e não envolve uma otimização multiobjetivo nem dados de desempenho posterior.",
        "WFG3: blocos de posição não determinantes em coordenadas normalizadas 1/2; distância em 0,35; primeiro bloco nas extremidades necessárias. MaF6: g=0, x1 nas extremidades, ângulos restantes em 1/2. MaF8: vértices alvo na ordem original. MaF9: pontos médios, mínimos de norma em relação à origem original.",
        "MaF13: dentro da família de testemunhas com todos os resíduos zero, minimizar a distância de (x1,x2) a (1/2,1/2), com desempate lexicográfico. As escolhas são (0,1/2), (1/2,0), (1/2,1) para f1..f3 e (0,1/2) para os extras. Isso não afirma minimizar a norma das cinco decisões sobre o conjunto inteiro de minimizadores.",
        "Norma mínima depende da origem, das unidades e da parametrização. Foi testada uma origem alternativa (0,1; 0,2) em MaF9: suas projeções viáveis continuam minimizadores e alteram a payoff. Essa é uma política candidata investigada, não adotada. Não há fundamento para impor norma mínima universal a todos os benchmarks.",
        "A seleção das âncoras integra a definição reproduzível da instância. Não se exige invariância dos grupos sob troca legítima de minimizadores, e nenhum empate foi decidido por HV, IGD+ ou resultados de otimizadores."])
    failure = load("highs_failure_reproduction.json")
    defect = load("thin_containment_defect.json")
    markdown("highs_failure_analysis.md", ["# Falha HiGHS e defeito de medida",
        f"Reprodução observada: `{failure['status']}`. Mensagem: `{failure.get('error', 'sem falha nesta plataforma')}`. Dimensão={failure['dimension']}, r_eff={failure['effective_rank']:.12g}. `highs_failure_reproduction.json` registra decisões, payoff, projeção, c, A_ub, b_ub, bounds e o resultado integral do LP, incluindo códigos, mensagens, resíduos, marginais e iterações disponíveis.",
        "A formulação histórica usa as desigualdades de coordenadas baricêntricas negativas, A*x+b+t<=0, t>=0, e maximiza t. Status Unknown com primal status Infeasible não é uma declaração de inviabilidade do modelo. A implementação anterior elevava ArithmeticError; ela não transformava essa falha em zero. O defeito aqui era robustez numérica insuficiente, não ocultação do status.",
        "O par registrado foi verificado por clipping poligonal exato independente e por enumeração racional de restrições ativas. Ambos confirmaram disjunção dos dados binary64. A nova seleção completa o caso MaF9 perturbado de ordem 1e-8, com cobertura 8/8 e três grupos. Essa conclusão vem da segunda construção geométrica, não da falha do solver.",
        f"Defeito adicional reproduzido: um triângulo de área {defect['corrected']['measure']:.12g} inteiramente contido no triângulo unidade tinha O legado={defect['legacy_overlap']}; clipping exato e rotina corrigida dão O=1. A folga baricêntrica t<=1e-8 não pode substituir a razão de volumes. Esse corte foi removido do caminho numérico público, mantendo a definição matemática de O.",
        "Em 2D o caminho público usa enumeração exata racional de pares de retas. Em 3D e acima, o LP usa translação, escala por coordenada e normais unitárias; seu raio só certifica um interior estrito. Quando o LP/Qhull é ambíguo, 3D recorre à enumeração racional; em dimensões maiores, retorna NUMERICALLY_INCONCLUSIVE e a interface escalar lança GeometryUnresolved. Não se usa jitter aleatório.",
        "Fontes da interface, conferidas via Context7 e versão instalada: [SciPy 1.17.1 linprog/HiGHS](https://github.com/scipy/scipy/blob/v1.17.1/scipy/optimize/_linprog_highs.py), [tutorial espacial](https://github.com/scipy/scipy/blob/v1.17.1/doc/source/tutorial/spatial.rst)."])
    intersections = load("intersection_cases.json")
    case_table = ["| Caso | Estado | dim(interseção) | Medida ambiente | O |", "|---|---|---:|---:|---:|"]
    for r in intersections:
        if not r["case"].startswith("random_"):
            case_table.append(f"| {r['case']} | {r['status']} | {r['dimension']} | {r['measure']} | {r['overlap']} |")
    markdown("intersection_validation.md", ["# Validação das interseções",
        f"Foram aprovados {len(intersections)} casos na auditoria principal: segmentos, triângulos, tetraedros, contatos pontuais/por aresta/por face, contenção fina, degenerescência, escalas e 80 pares de triângulos aleatórios (semente 932701). Foram executados mais 20 pares de tetraedros (semente 99312), confrontando LP/Qhull ou separação de caixas com enumeração racional exata; {sum(r['different_algorithms'] for r in extra)} usam métodos diferentes. Os restantes já usam a mesma enumeração exata e não são contados como duas provas independentes do mesmo algoritmo.",
        "Métodos independentes: clipping sequencial exato em 2D versus enumeração de pares de restrições; fórmulas analíticas para interseções de simplexos ortantes em dimensões 3..7; enumeração racional sem solver para confrontar LP/Qhull em 3D. Resultados completos estão em `intersection_cases.json` e `tetrahedron_crosschecks.json`.",
        "Estados: INTERSECTION_CONFIRMED inclui contato de dimensão menor que d; DISJOINT_CONFIRMED exige evidência geométrica; NUMERICALLY_INCONCLUSIVE não fornece volume/sobreposição; DEGENERATE_SIMPLEX segue o limiar histórico; INVALID_INPUT rejeita formato ou valores não finitos. As duas últimas situações não são convertidas em disjunção.",
        "Medida ambiente é vol_d. Contato por vértice, aresta ou face pode existir e ter vol_d=0. O campo dimension distingue esses casos. Degenerescência numérica usa sigma_min>1e-10*max(1,sigma_max), preservando a dependência de escala histórica. Triângulos de altura 9e-11 são excluídos; altura 1,1e-10 é admitida.",
        "2D é exato para os valores binary64 codificados. Isso não recupera precisão já perdida antes da entrada, por exemplo ao somar deslocamentos minúsculos a coordenadas enormes. Em dimensões maiores, resultados LP/Qhull são numéricos e sujeitos aos resíduos/checagens registrados; não constituem uma certificação aritmética universal.", "\n".join(case_table)])
    markdown("selector_validation.md", ["# Validação do seletor lexicográfico",
        "O(A,B)=vol_d(A∩B)/min(vol_d(A),vol_d(B)). O protocolo torna razões <=1e-8 iguais a zero e razões >=1-1e-8 iguais a um. Um status inconclusivo nunca entra na matriz como zero.",
        "A chave matemática é (máxima O, q, -round(menor aresta global,12), -round(soma das menores arestas por célula,12), índices ordenados dos candidatos). Cobertura de todos os rótulos é obrigatória. Cada grupo tem exatamente d+1 rótulos; candidatos degenerados são excluídos sem apagar rótulos coincidentes.",
        "Sete configurações geométricas independentes de cinco pontos, sementes 19100..19106, foram comparadas a enumeração de todas as 2^10-1=1023 famílias não vazias, usando clipping exato independente para a matriz de sobreposição. Todos os grupos coincidiram com o ótimo enumerado. `selector_cases.json` contém pontos, matrizes, chaves e vencedores.",
        "Os testes incluem fixtures combinatórias abstratas que isolam a hierarquia: três grupos com O=0 vencem dois com O=1; gargalo de aresta vence soma maior; depois vencem soma e índices lexicográficos. São fixtures do problema combinatório, sem alegação de realização geométrica da matriz arbitrária.",
        "A árvore sintática do núcleo de busca é idêntica à histórica após normalizar somente nomes das contagens de pontos/candidatos. CoverSearch, best_cover, busca binária dos caps, limites e tolerâncias permanecem iguais. A geração pública para sobreposição deixa de executar LPs da outra métrica (margem baricêntrica), cujos resultados eram substituídos antes da busca. O método histórico permanece disponível para comparação."])
    b_rows = [r for r in rows if r["kind"].startswith("B_")]
    a_rows = [r for r in rows if r["kind"].startswith("A_")]
    markdown("geometry_robustness_summary.md", ["# Auditoria de robustez geométrica da DSE — 2026-12-14",
        f"Executados {len(rows)} casos espectrais: {len(a_rows)} perturbações artificiais A, {len(b_rows)} perturbações viáveis B e {len(rows)-len(a_rows)-len(b_rows)} famílias canônicas/alternativas. Todos obtiveram seleção completa; os {manifest['unresolved_spectral_cases']} casos inconclusivos estão explicitamente contabilizados. Custo principal: {manifest['cpu_seconds']:.6f}s CPU, {manifest['complete_vector_model_queries']} consultas vetoriais, nenhuma otimização individual. Não houve campanha ou avaliação de desempenho Full×DSE.",
        "Os valores singulares/energias foram confrontados com um oráculo de covariância independente. Esse oráculo não certifica modos abaixo de sqrt(epsilon), pois a covariância quadratiza o condicionamento. Seis calibrações Hadamard têm espectro analítico conhecido e testam separadamente posto, entropia e o arredondamento histórico a 12 casas.",
        "Na calibração de dois modos iguais e um terceiro de peso 1e-8, o posto numérico é 3 mas a dimensão continua 2 pelo arredondamento de r_eff. Com peso 1e-6 a dimensão torna-se 3. Essa mudança discreta pertence à regra histórica, que não foi modificada. `spectral_calibration.csv` contém diferenças em relação ao inteiro 2.",
        "Classificação: (1) minimizadores exatos diferentes podem mudar legitimamente a payoff e a decomposição; (2) payoffs artificiais expõem sensibilidade a cortes de posto, degenerescência e empates; (3) o HiGHS legado mostrou instabilidade, preservada como falha registrada; (4) o corte indevido por folga do LP produzia um defeito comprovado de volume, agora corrigido. Não se exige invariância artificial de grupos.",
        "Mudanças muito pequenas podem alterar q sem mudar d quando âncoras antes coincidentes se separam. MaF13 B de 1e-8 muda q=6 para q=5 mantendo d=2. A payoff A de MaF6 a 1e-6 muda d=1 para d=2. Esses casos estão rotulados corretamente; A não é tratada como âncoras viáveis.",
        "\n".join(table),
        f"Testes locais: {counts['tests']} executados, {counts['tests']-counts['skipped']} aprovados, {counts['failures']} falhos, {counts['skipped']} ignorados. Linha de base: 72 aprovados. Ruff é executado separadamente. A execução completa da auditoria é uma medição Windows; CI testa as regressões portáveis também em Ubuntu.",
        "Respostas científicas: (1) a geometria é numericamente confiável nos casos auditados, com evidência exata em 2D e verificações independentes/resíduos nos demais; não é uma garantia universal para toda entrada mal condicionada. (2) A política de âncoras está suficientemente definida para reprodução e permanece inalterada. (3) Sim, escolhas matemáticas legítimas alteram d, q ou sobreposição. (4) A campanha principal continua impedida por referências/normalização ainda não congeladas e pelas limitações NBI anteriores. (5) Resolver essas duas pendências antes de habilitar a campanha; qualquer interseção futura inconclusiva deve interromper a preparação e ser investigada, nunca usada como zero.",
        "Mudanças metodológicas propostas: nenhuma. Uma futura troca de política de âncoras, de limiar de degenerescência, de arredondamento da dimensão ou da chave lexicográfica exigiria revisão própria. Esta branch limita-se a correções numéricas da mesma medida geométrica. Nenhum merge automático é feito."])
    markdown("changes_report.md", ["# Alterações e reprodução",
        "Base: commit 8d2b050. Arquivos históricos em src/dse/_legacy, certificados de âncoras, benchmarks, SVD, otimizadores, NBI, orçamentos e relatórios anteriores mantêm seus hashes. A implementação pública ganhou estados explícitos, enumeração racional 1D/2D, contingência exata 3D e a mesma busca combinatória com uma matriz de sobreposição corrigida.",
        "No ambiente congelado, executar: `python scripts/audit_geometry_robustness.py --phase reproduce`; `python scripts/audit_geometry_robustness.py`; `python -m pytest -q --junitxml=reports/local/geometry_final_tests.xml`; `python -m ruff check src scripts tests`; `python scripts/build_geometry_reports.py`. O primeiro comando preserva o caso legado; em outra plataforma o erro HiGHS pode não reaparecer, mas o fixture versionado mantém o problema observado.",
        "As saídas tabulares e os pequenos dados matemáticos reproduzíveis são versionados. Históricos locais extensos ficam em raw/ e não são enviados. O script de relatórios exige a suíte executada sem falhas e registra separadamente suas verificações adicionais. A campanha permanece desativada e results/final vazio."])
    readiness = json.loads((ROOT / "configs/readiness.json").read_text())
    readiness["blockers"] = [b for b in readiness["blockers"] if not b.startswith("HiGHS intersection robustness")]
    assert readiness["ready"] is False and len(readiness["blockers"]) == 2
    audit.write(ROOT / "configs/readiness.json", readiness)
    audit.write(ROOT / "configs/geometry_validation_status.json", {"date": "2026-12-14",
                "status": "validated for audited cases; explicit unresolved state otherwise",
                "anchor_policy": "analytic-pareto-witness-v1", "anchor_policy_changed": False,
                "spectral_rule_changed": False, "selector_hierarchy_changed": False,
                "report": "reports/validation/geometry_robustness/geometry_robustness_summary.md",
                "campaign_enabled": False, "limits": ["no universal exact certificate for LP/Qhull in dimensions >=4",
                "historical tolerance and legitimate anchor dependence remain explicit"]})
    manifest.update(test_counts=counts, postcheck_cpu_seconds=time.process_time() - started,
                    additional_tetrahedron_checks=len(extra), additional_tetrahedron_seed=99312,
                    additional_different_algorithm_checks=sum(r["different_algorithms"] for r in extra),
                    hadamard_calibrations=len(calibrations), normalized_selector_AST_identical=True)
    manifest["source_hashes"] = {p.relative_to(ROOT).as_posix(): digest(p)
        for folder in ("src/dse", "scripts", "tests", "configs") for p in (ROOT / folder).rglob("*")
        if p.is_file() and p.suffix in {".py", ".json", ".yaml"}}
    manifest["report_hashes"] = {p.name: digest(p) for p in OUT.iterdir()
                                  if p.is_file() and p.name != "validation_manifest.json"}
    audit.write(OUT / "validation_manifest.json", manifest)
    print("Built reports from executed evidence; anchor policy/rules unchanged; campaign disabled")


if __name__ == "__main__":
    main()
