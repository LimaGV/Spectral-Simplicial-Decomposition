# DSC adaptativo — relatório consolidado de preparação

Revisão de 15/12/2026, posterior aos 115 pilotos concluídos no commit `566da00`. Esta etapa não executa pilotos de desempenho nem campanha definitiva. As métricas desses pilotos não entram na seleção das payoffs.

| Benchmark | Distância mínima original | Distintas | d | Grupos | Sobreposição | Menor aresta projetada |
|---|---:|---:|---:|---:|---:|---:|
| [DTLZ1](benchmarks/dtlz1.md) | 1.41421356 | 8 | 7 | 1 | 0 | 4.27617987 |
| [DTLZ2](benchmarks/dtlz2.md) | 1.41421356 | 8 | 7 | 1 | 0 | 4.27617987 |
| [DTLZ5](benchmarks/dtlz5.md) | 0 | 2 | 1 | 7 | 1 | 8.55235974 |
| [WFG3](benchmarks/wfg3.md) | 0 | 2 | 1 | 7 | 1 | 8.55235974 |
| [WFG4](benchmarks/wfg4.md) | 1.41421356 | 8 | 7 | 1 | 0 | 4.27617987 |
| [MAF8](benchmarks/maf8.md) | 0.780361288 | 8 | 3 | 2 | 0 | 2.17969458 |
| [MAF9](benchmarks/maf9.md) | 0.828427125 | 8 | 2 | 3 | 0 | 2.1647844 |
| [MAF13](benchmarks/maf13.md) | 0 | 3 | 2 | 6 | 1 | 4.27617987 |

A payoff é escolhida pela distância mínima entre âncoras nos oito objetivos com escalas fixas, antes de Z-score/SVD. Dimensão, sobreposição e indicadores de otimizadores não decidem a payoff. Distância original zero pode coexistir com arestas positivas nos grupos: rótulos coincidentes ficam em grupos diferentes, sem deslocamento dos pontos.

DTLZ5 e WFG3 têm sete ótimos eficientes coincidentes. MaF13 tem cinco objetivos idênticos e um ótimo compartilhado único; o desempate documentado produz três vetores distintos e mantém a coincidência adicional do primeiro objetivo. A auditoria de alternativas inclui uma payoff com quatro vetores distintos; ambas têm valor maximin zero. Nenhuma preferência por d menor foi aplicada. MaF9 é ótimo na família canônica de mínimos sobre as arestas Pareto; esse alcance é explícito.

DTLZ1: 163 casos funcionais, 16812 pontos independentes, referência analítica simplex, oracle escalar e MOEA Framework 5.1, normalização fixa [0,1/2]. IGD+ e HV conferidos contra identidades analíticas. [Recibo](dtlz1_validation.json).

Planejamento: **1.440 execuções desativadas e 72.000.000 avaliações de otimização**, 30 sementes preservadas, Full × DSC, três algoritmos, população 48. [Manifesto](campaign_plan.csv). Preparação e pós-processamento têm custos separados.

DTLZ5 e WFG3 continuam com referências empíricas de completude/nadir não certificadas. A seleção de âncoras eficientes não remove esses bloqueios métricos. `campaign_enabled: false`; nenhum merge na main; resultados históricos preservados. [Método e desempate](../../../docs/adaptive_dsc.md), [detalhes completos](benchmark_details.json), [candidatas](candidate_audit.csv).

## Validação final

330 testes aprovados, 59 excluídos conforme escopo, zero falhas. Os nove pares de identidade Full/DSC passaram com população 48, 96 consultas por condição e métricas desativadas: DTLZ1/2 e WFG4 × NSGA-II/III e MOEA/D. [Recibos e hashes](trajectory_identity.json).

Os 8207 arquivos históricos protegidos mantiveram os mesmos hashes; `results/final` continua vazio. As 30 sementes definitivas foram preservadas na mesma ordem. [Preservação](preservation.json).

As payoffs aceitas custaram 760 consultas; a referência/validação DTLZ1 aceita, 16975. Duas tentativas de desenvolvimento interrompidas consumiram mais 17255 consultas, registradas separadamente. Total de preparação científica no modelo original: 34990; oracle externo: 163 consultas. Esses totais não incluem as consultas dos testes de software. CPU indisponível não foi substituído por zero. [Custos e escopos](preparation_costs.json), [tentativas](preparation_attempts.json).

A inclusão do DTLZ1 altera a identidade do módulo de registro, sem modificar os problemas anteriores. Artefatos antigos continuam intactos: o carregamento estrito rejeita sua identidade antiga; uma migração explícita com hashes fixados cria cópias para validação histórica, sem selecionar novamente nem mudar matrizes, grupos ou custos. [Manifesto](validation_manifest.json).
