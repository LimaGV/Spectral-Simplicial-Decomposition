# Extensão DTLZ7/WFG4 — resultados executados

Onze instâncias de oito objetivos estão configuradas e têm exatamente uma payoff ativa no novo estudo. As nove seleções anteriores foram migradas sem repetir buscas e sem mudar qualquer decomposição.

## Validação independente

| Instância | Decisões distintas | Erro máximo vs MOEA | Erro máximo vs oráculo | Divergências fora da tolerância |
|---|---:|---:|---:|---:|
| dtlz7 | 1359 | 2.84217e-14 | 2.13163e-14 | 0 |
| wfg4 | 2365 | 3.55271e-15 | 7.10543e-15 | 0 |

## Seleções novas

| Instância nova | Combinações | Payoffs distintas | Geometrias válidas distintas | Inconclusivas | Consultas |
|---|---:|---:|---:|---:|---:|
| dtlz7 | 24 | 24 | 13 | 11 | 58 |
| wfg4 | 24 | 22 | 22 | 0 | 42 |

DTLZ7 selecionou shared_zero_faces: d=1, sete grupos e Ω=1. WFG4 selecionou axis_recombination_k2: d=1, quatro grupos e Ω=1. A precedência da dimensão sobre a sobreposição é a política v2 já existente.

## Onze instâncias

| Instância | Origem | r efetivo | d | Grupos | Ω máxima | L mínima | Consultas originais | ID |
|---|---|---:|---:|---:|---:|---:|---:|---|
| dtlz2 | migrada | 1 | 1 | 4 | 1 | 2.82842712475 | 34 | ce56cecb6837 |
| dtlz5 | migrada | 1 | 1 | 7 | 1 | 8.5523597412 | 16 | 51a9ea86a98f |
| dtlz6 | migrada | 1 | 1 | 7 | 1 | 8.5523597412 | 16 | 410a5cfba8f8 |
| wfg3 | migrada | 1 | 1 | 7 | 1 | 8.5523597412 | 48 | 701f9284165b |
| maf6 | migrada | 1 | 1 | 4 | 0 | 5.3452247073e-09 | 50 | d7451e065a38 |
| maf8 | migrada | 2.74266683993 | 3 | 2 | 0 | 2.1796945758 | 16 | ed206cb7cc27 |
| maf9 | migrada | 1.98993252248 | 2 | 3 | 0 | 2.33051210427 | 64 | 1b9549068636 |
| maf13 | migrada | 1 | 1 | 6 | 1 | 6.53197264742 | 30 | d43e96b912d0 |
| turning | migrada | 1.39324145355 | 2 | 3 | 0 | 0.593308041188 | 16 | 0e60afed82b6 |
| dtlz7 | nova | 1 | 1 | 7 | 1 | 8.5523597412 | 58 | 43c7753bf195 |
| wfg4 | nova | 1 | 1 | 4 | 1 | 2.82842712475 | 42 | 473be0845c75 |

IDs completos, hashes, posto numérico, grupos, custos e proveniência estão em eleven_instances.csv. As matrizes matemáticas e certificados completos constam nos dez snapshots públicos; os dados industriais continuam privados.

Referências candidatas: DTLZ7 tem 16.393 pontos cobrindo as 128 regiões; WFG4 tem 16.392 pontos na hiperesfera escalada, incluindo todos os eixos. Não houve alteração da normalização global.

Testes locais: 225 aprovados, 0 falhos, 0 erros e 0 ignorados. Os testes novos incluem migração sem seleção, corrupção, certificados, dominância em g=1, cobertura, fixtures Java portáveis e dezesseis execuções pequenas dos quatro algoritmos em Full/DSE, com métricas desativadas. A CI Windows/Ubuntu é conferida após o push.

Manifesto: 2.002 execuções desativadas — 1.980 estocásticas e 22 NBI determinísticas. Permanecem as 30 sementes originais, orçamento 50.000, algoritmos, condições, MOLA excluído e ausência de ablações. campaign_enabled=false, results/final vazio e main sem merge automático.

Pendências preservadas: alocação dos custos compartilhados; revisão global das referências/normalização; cobertura, degenerescência, viabilidade e política orçamentária NBI. Onze candidatas geométricas de DTLZ7 ficaram inconclusivas e foram excluídas, com diagnósticos explícitos. Os resultados não demonstram desempenho dos otimizadores nem ótimo sobre famílias infinitas de payoffs. As auditorias históricas/geométricas concluídas não foram repetidas.

Relatórios: [validação numérica](numerical_validation.md), [certificados](anchor_certification.md), [migração](migration.md), [referências](reference_candidates.md), [orçamento](evaluation_budget_audit.md).
