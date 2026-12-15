# Orçamento exclusivo de otimização

A política `optimization-only-v1` está implementada reutilizando o Ledger original em escopos separados. Full e DSE têm 50.000 consultas vetoriais completas disponíveis exclusivamente para busca, incluindo população inicial, consultas de restrições e novas diferenças finitas. Cada consulta calcula os oito objetivos. Preparação, verificação e reavaliação final não reduzem essa capacidade.

Foram executados 12 exemplos reduzidos: NSGA-II, NSGA-III e MOEA/D × Full/DSE × DTLZ2/DTLZ5. Todos consumiram 67 avaliações de otimização e 75 consultas físicas, sendo oito de verificação; 600 funções objetivo individuais. Nenhuma consulta de preparação compartilhada foi repetida. Os custos originais das payoffs permanecem iguais, e as decisões e grupos são os congelados. [Dados completos e tempos por etapa](reduced_examples.json), [CSV](reduced_examples.csv).

Os testes específicos de contabilidade passaram: 24 aprovados e dois de NBI omitidos. A exclusão de NBI foi explicitamente solicitada na tarefa subsequente de integração MOLA e se aplica também à CI desta entrega. Os testes e a instrumentação de NBI foram preservados para validação autorizada posterior; não se afirma aprovação científica ou execução de NBI. Suas equações e opções de solver não foram alteradas.

## Capacidade de 50.000 e divisão dinâmica

Os testes verificam os dez registros congelados, capacidade integral após preparação/verificação, soma das cotas e diferença máxima de um entre grupos. A tabela é calculada dos grupos carregados, sem codificar alocações na implementação. Esta tabela é planejamento verificado; não representa campanha executada.

| Instância | Grupos | Full disponível | Alocações DSE |
|---|---:|---:|---|
| dtlz2 | 4 | 50000 | [12500, 12500, 12500, 12500] |
| dtlz5 | 7 | 50000 | [7143, 7143, 7143, 7143, 7143, 7143, 7142] |
| dtlz6 | 7 | 50000 | [7143, 7143, 7143, 7143, 7143, 7143, 7142] |
| dtlz7 | 7 | 50000 | [7143, 7143, 7143, 7143, 7143, 7143, 7142] |
| maf13 | 6 | 50000 | [8334, 8334, 8333, 8333, 8333, 8333] |
| maf6 | 4 | 50000 | [12500, 12500, 12500, 12500] |
| maf8 | 2 | 50000 | [25000, 25000] |
| maf9 | 3 | 50000 | [16667, 16667, 16666] |
| wfg3 | 7 | 50000 | [7143, 7143, 7143, 7143, 7143, 7143, 7142] |
| wfg4 | 4 | 50000 | [12500, 12500, 12500, 12500] |

Com cota 67, DTLZ2 DSE recebe [17, 17, 17, 16]; DTLZ5 recebe [10, 10, 10, 10, 9, 9, 9]. O consumo por grupo e a sobra explícita ficam em `optimization_by_group`. Términos antecipados não causam preenchimento artificial nem redistribuição da sobra. NSGA-II/III e MOEA/D mantêm seus operadores anteriores; a alteração de execução registra inicialização e paradas antecipadas e mantém o teto em lotes parciais.

## Campos e interpretação

- `budget`, `budget_total`, `optimization_budget`: capacidade exclusiva de otimização.
- `evaluations_consumed`, `optimization_evaluations`, `counters`: consumo da busca; o escopo do alias antigo é declarado no resultado.
- `physical_accounting.scopes`: preparação específica, verificação das âncoras, otimização e reavaliação global final, cada qual com funções individuais, fases, CPU e consultas.
- `physical_evaluations_this_run`: soma dos quatro escopos efetivamente incorridos. Custos históricos compartilhados não são novas consultas dessa execução.
- `shared_preparation`: custo original imutável e referência à payoff; [uma entrada por instância](shared_costs_once_per_instance.json), sem amortização.
- `standalone_application_evaluations_estimate` e tempo análogo: cenário hipotético de aplicação isolada que precisasse refazer toda a preparação, claramente distinto do custo físico observado.
- `phase_times`: CPU e wall de preparação específica, verificação, espectral/simplicial, otimização, checkpoints, pós-processamento, métricas e execução completa. O estágio espectral da restauração inclui os testes de integridade após a consulta. Subtempos históricos não registrados originalmente não são fabricados.

A reavaliação final só é permitida com a busca fechada. Vetores completos conhecidos são recuperados sem nova cobrança. Um teste força decisões ausentes do cache após sete grupos: paga uma única consulta final para a decisão repetida, preservando as 67 avaliações disponíveis e impedindo nova busca. Outro testa o cache de F/G/H com duplicatas, teto por lote e consultas já conhecidas mesmo com saldo zero. Chamadas físicas que falham permanecem cobradas.

Os testes de retomada comparam decisões, histórico, grupos, contadores e estados de solver com execução contínua. Um recibo preserva tempos dos segmentos interrompidos; a infraestrutura recusa uma retomada que apagaria consultas posteriores ao último checkpoint durável. O teste repete a tentativa insegura e confirma que o recibo não é sobrescrito. A memória não é tratada como avaliação de objetivo.

Full e DSE são comparados sob o mesmo orçamento de 50.000 avaliações vetoriais destinadas exclusivamente à otimização. Os custos de preparação e pós-processamento são registrados separadamente, permitindo avaliar o custo operacional adicional da decomposição sem reduzir a capacidade de busca dos algoritmos. Não se declara igualdade de custo computacional total.

## Readiness e preservação

Retirou-se exclusivamente o bloqueio da alocação compartilhada; `ready: false` foi mantido, assim como as duas outras strings de bloqueio e os demais campos. [Verificação](readiness_check.json). A aprovação de referências aproximadas de DTLZ5/6, WFG3 e MaF6 e a validação científica de NBI continuam pendentes.

`budget.py`, benchmarks, payoffs, grupos, dimensões e definições/referências das métricas não foram modificados. Não se executou campanha definitiva, torneamento ou ablações. `campaign_enabled: false` e `results/final` vazio. A CI da branch executa a suíte permitida e Ruff em Windows/Ubuntu, sem merge na main. A validação posterior de MOLA reutiliza esta política na branch dependente `feature/mola-integration`.
