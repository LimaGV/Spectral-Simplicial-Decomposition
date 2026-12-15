# Resultados parciais — execução interrompida por solicitação

As filas foram encerradas. **115 das 180 buscas planejadas foram concluídas**, todas com 50.000 avaliações de otimização e oito verificações adicionais. Há **13 diagnósticos completos do histórico**; 102 buscas concluídas têm diagnóstico B pendente. Não se apresenta a matriz de 180 como concluída.

Cobertura: `{"dtlz2": 18, "dtlz5": 18, "dtlz6": 18, "dtlz7": 18, "maf6": 7, "wfg3": 18, "wfg4": 18}`. DTLZ2/5/6/7 e WFG3/4 têm os 18 casos de cada benchmark; MaF6 ficou parcial. MaF8, MaF9 e MaF13 não receberam pilotos integrais nesta etapa, embora estivessem nas verificações reduzidas. As duas buscas que já estavam em andamento ao pedido terminaram e salvaram seus dados; nenhuma busca nova foi iniciada depois da parada das filas.

Os pilotos concluídos somam 5750000 consultas de otimização e 5750920 consultas físicas, sem repetir custos históricos das payoffs. As 60 verificações reduzidas e os 17 testes focais passaram antes da interrupção. MOLA, NBI, torneamento e campanha definitiva não foram executados. Não houve novos testes experimentais após o pedido de parada.

## Comparações parciais do procedimento atual A

Somente 19 pares benchmark/algoritmo têm três sementes concluídas em ambas as condições. Contagens descritivas: `{"igd_plus": {"improves": 8, "worsens": 11}, "hypervolume": {"improves": 8, "worsens": 11}}`. Valores positivos são favoráveis à DSE. Percentual com Full zero e DSE não zero fica indefinido, mantendo direção nos CSV. Três sementes não permitem significância estatística definitiva.

| Benchmark | Algoritmo | IGD+ Full | IGD+ DSE | Ganho IGD+ % | HV Full | HV DSE | Ganho HV % |
|---|---|---:|---:|---:|---:|---:|---:|
| dtlz2 | NSGA-II | 0.817938 | 0.580404 | 29.0405 | 0.000291351 | 0.345124 | 118356 |
| dtlz2 | NSGA-III | 0.217915 | 0.490572 | -125.121 | 1.89396 | 0.472914 | -75.0304 |
| dtlz2 | MOEA/D | 0.464686 | 0.56718 | -22.0567 | 0.679587 | 0.349145 | -48.6239 |
| dtlz5 | NSGA-II | 0.271989 | 0.0634464 | 76.6732 | 0.670387 | 1.43089 | 113.442 |
| dtlz5 | NSGA-III | 0.115294 | 0.0697431 | 39.5084 | 1.0751 | 1.40953 | 31.1062 |
| dtlz5 | MOEA/D | 0.118669 | 0.10412 | 12.2597 | 1.00665 | 1.11378 | 10.6429 |
| dtlz6 | NSGA-II | 0.44868 | 0.360904 | 19.563 | 0.621047 | 0.880446 | 41.7679 |
| dtlz6 | NSGA-III | 0.310023 | 0.31723 | -2.32481 | 1.38445 | 1.0792 | -22.0487 |
| dtlz6 | MOEA/D | 0.332525 | 0.599946 | -80.4212 | 0.926097 | 0.31819 | -65.6418 |
| dtlz7 | NSGA-II | 0.519568 | 1.18716 | -128.49 | 0.00580779 | 3.29305e-05 | -99.433 |
| dtlz7 | NSGA-III | 0.181565 | 1.22317 | -573.682 | 0.401308 | 2.00985e-05 | -99.995 |
| dtlz7 | MOEA/D | 0.645781 | 0.913672 | -41.4833 | 0.00725529 | 0.000456894 | -93.7026 |
| wfg3 | NSGA-II | 0.0763831 | 0.057348 | 24.9205 | 1.45998 | 1.54198 | 5.61642 |
| wfg3 | NSGA-III | 0.110515 | 0.0607808 | 45.0024 | 1.30165 | 1.53042 | 17.5751 |
| wfg3 | MOEA/D | 0.128533 | 0.167141 | -30.0371 | 1.24013 | 1.12783 | -9.05545 |
| wfg4 | NSGA-II | 0.305195 | 0.486719 | -59.478 | 1.07602 | 0.524331 | -51.2711 |
| wfg4 | NSGA-III | 0.225581 | 0.451059 | -99.9547 | 1.80849 | 0.587768 | -67.4995 |
| wfg4 | MOEA/D | 0.441266 | 0.531953 | -20.5516 | 0.72314 | 0.409028 | -43.4372 |
| maf6 | NSGA-II | 0.0327908 | 0.0174 | 46.9365 | 1.2893 | 1.44344 | 11.9555 |

Os registros aproximados de DTLZ5/6, WFG3 e MaF6 continuam sem aprovação de completude. As interpretações respectivas permanecem condicionais à referência congelada. Não houve modificação de payoffs, grupos, normalização, métricas ou hiperparâmetros.

## Arquivo final e histórico completo

A é a população final do procedimento atual, filtrada globalmente. B é o histórico viável não dominado nos oito objetivos, sem truncamento. A análise de B usa apenas F/G/H armazenados, com zero consultas adicionais. [archive_comparison.csv](archive_comparison.csv) contém somente os 13 casos com diagnóstico completo; os demais são pendentes, não zeros. Em 65 marcos concluídos não se observou violação de IGD+ não crescente/HV não decrescente além da tolerância.

Exemplo DTLZ2/NSGA-II Full, semente 202612151: A tem 48 pontos, IGD+ 0,992315 e HV 0,000133103; B tem 7.417 pontos, IGD+ 0,506425 e HV 0,412208. Isso revela perda de pontos globalmente relevantes na seleção final, mas a maior cardinalidade de B também é um fator de confusão. B permanece diagnóstico, sem substituição automática de A.

O HV exato do histórico em oito dimensões foi o principal gargalo diagnóstico. Um segundo algoritmo exato, WFG do MOEA Framework 5.1 já instalado, foi conferido em 196 comparações com diferença máxima 2,11e-14. A definição, a normalização e os pontos de referência são os mesmos; o backend e seu CPU/memória estão registrados. [Equivalência](exact_hv_equivalence.json). Os custos das tentativas interrompidas estão preservados separadamente.

Arquivos: [resultados individuais A](results.csv), [medianas e número de sementes](medians.csv), [ganhos e pendências](relative_gains.csv), [convergência parcial](convergence.csv), [custos dos indicadores](metric_costs.csv), [estado completo da interrupção](partial_status.json). Gráficos: [IGD+](figures/partial_heatmap_igd_plus.png), [HV](figures/partial_heatmap_hypervolume.png), [convergência DTLZ2](figures/partial_convergence_dtlz2.png).

`campaign_enabled: false`, bloqueios científicos mantidos e `results/final` vazio. Resultados anteriores e checkpoints estão preservados. A suíte completa e a CI final não foram executadas após o pedido de parada.
