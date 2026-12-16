# DSC adaptativo — validação experimental de pilotos

120 de 120 buscas concluídas; 6,000,000 avaliações exclusivas de otimização. Quatro algoritmos, cinco benchmarks, Full × DSC, três sementes e população 48. Não houve ajuste de hiperparâmetros ou alteração de payoffs, âncoras, normalização, referências, SVD, dimensão e grupos.

| Benchmark | Algoritmo | IGD+ Full | IGD+ DSC | Ganho IGD+ % | HV Full | HV DSC | Ganho HV % |
|---|---|---:|---:|---:|---:|---:|---:|
| DTLZ5 | NSGA-II | 0.271989 | 0.0634464 | 76.6732 | 0.670387 | 1.43089 | 113.442 |
| DTLZ5 | NSGA-III | 0.115294 | 0.0697431 | 39.5084 | 1.0751 | 1.40953 | 31.1062 |
| DTLZ5 | MOEA/D | 0.118669 | 0.10412 | 12.2597 | 1.00665 | 1.11378 | 10.6429 |
| DTLZ5 | MOLA | 0.239448 | 0.184631 | 22.8932 | 0.80221 | 1.07192 | 33.6211 |
| WFG3 | NSGA-II | 0.0763831 | 0.057348 | 24.9205 | 1.45998 | 1.54198 | 5.61642 |
| WFG3 | NSGA-III | 0.110515 | 0.0607808 | 45.0024 | 1.30165 | 1.53042 | 17.5751 |
| WFG3 | MOEA/D | 0.128533 | 0.167141 | -30.0371 | 1.24013 | 1.12783 | -9.05545 |
| WFG3 | MOLA | 0.117356 | 0.0940737 | 19.8392 | 1.27391 | 1.3095 | 2.79376 |
| MAF8 | NSGA-II | 0.111829 | 0.0959106 | 14.2347 | 0.0402244 | 0.0453158 | 12.6573 |
| MAF8 | NSGA-III | 0.133346 | 0.118382 | 11.2222 | 0.0429168 | 0.0401443 | -6.46006 |
| MAF8 | MOEA/D | 0.0802841 | 0.169068 | -110.587 | 0.0527497 | 0.0324484 | -38.4861 |
| MAF8 | MOLA | 0.299062 | 0.443904 | -48.4319 | 0.014741 | 0.00446241 | -69.7279 |
| MAF9 | NSGA-II | 21.0018 | 0.599292 | 97.1465 | 0 | 0.0116229 | pendente/indefinido |
| MAF9 | NSGA-III | 0.337715 | 0.661673 | -95.9265 | 0.0272839 | 0.00787374 | -71.1415 |
| MAF9 | MOEA/D | 0.121888 | 0.453946 | -272.429 | 0.0649049 | 0.0161304 | -75.1476 |
| MAF9 | MOLA | 26.0236 | 2.51317 | 90.3427 | 0 | 0 | 0 |
| MAF13 | NSGA-II | 0.33186 | 0.0812624 | 75.5131 | 0.280007 | 0.432382 | 54.4182 |
| MAF13 | NSGA-III | 0.444169 | 0.0896957 | 79.8059 | 0.0213355 | 0.393884 | 1746.15 |
| MAF13 | MOEA/D | 0.204362 | 0.158847 | 22.2717 | 0.389861 | 0.216722 | -44.4104 |
| MAF13 | MOLA | 0.454486 | 0.242415 | 46.6617 | 0.171217 | 0.071582 | -58.1922 |

Contagens descritivas nas medianas: `{"igd_plus": {"improves": 15, "worsens": 5, "ties": 0, "unavailable": 0}, "hypervolume": {"improves": 11, "worsens": 8, "ties": 1, "unavailable": 0}}`. Ganhos positivos favorecem DSC. Comparações pareadas por semente estão em [paired_seeds.csv](paired_seeds.csv). Não se realiza inferência estatística confirmatória com n=3. DTLZ5 e WFG3 são interpretados relativamente às referências empíricas congeladas, cuja completude continua não certificada.

IGD+ do histórico viável ND global: 120 casos, 600 marcos sincronizados. O HV exato dos históricos tem fila independente, 12 casos concluídos e 108 pendentes. Pendências são nulas, nunca zeros. CPU/memória dos diagnósticos não entram no custo da busca. [Curvas](convergence.csv), [custos](diagnostic_costs.csv), [comparação final/histórico](archive_comparison.csv).

O arquivo A é a população/arquivo retornado pelo algoritmo, seguido da filtragem global ND já estabelecida. B acumula somente o histórico viável pago e serve ao diagnóstico: não substitui A. Uma melhora de B também pode refletir sua maior cardinalidade, sem isolar causalmente a política de seleção. [Cardinalidades](figures/final_archive_cardinality.png).

No MOLA, o limite 100 vale por problema/grupo: Full retorna no máximo 100 e DSC pode retornar até 100×K antes da filtragem global. Nos três algoritmos evolutivos, os limites correspondentes são 48 e 48×K. Os arquivos finais não têm cardinalidade fixada igual entre condições; os gráficos e CSV expõem esse fator de confusão, sem truncamento adicional ou ajuste do algoritmo.

DTLZ5/WFG3 têm d=1, sete grupos e sobreposição geométrica 1; MaF13 tem d=2, seis grupos e sobreposição 1. MaF8 e MaF9 têm sobreposição zero, com dois e três grupos. Sobreposição geométrica difere da repetição de rótulos: o CSV [contexto congelado](frozen_geometry_context.csv) informa ambas e as exposições de avaliação por objetivo. Os [diagnósticos de grupos](group_diagnostics.csv) mostram arrependimento normalizado nos objetivos incluídos/omitidos e [extremos](objective_extremes.csv), como sinais descritivos de diversidade e objetivos negligenciados.

Spacing mede regularidade de vizinhança; entropia dos ganhos mede equilíbrio entre objetivos, não cobertura espacial da frente. Elas complementam IGD+/HV. Custos de preparação compartilhados foram realizados historicamente uma vez por benchmark e não são recontados como consultas físicas desta validação. [Resultados individuais](results.csv), [medianas](medians.csv), [ganhos](relative_gains.csv).

## Diagnóstico numérico

[Diagnóstico quantitativo](diagnostics.md): convergência tardia, arquivos fora da caixa HV, perdas A/B, retenção, cardinalidade e consumo computacional. [Adequação futura do MOLA](mola_adequacy.md), avaliada separadamente das vitórias DSC.

## Interpretação por benchmark

[Interpretação dos resultados](interpretation.md): conflitos IGD+/HV, MaF8/MOLA, retenção em MaF9, objetivos omitidos, viabilidade e custos.

## Verificações e preservação

12 testes locais focais, 33 comparações de trajetória NSGA-II e 64 casos reduzidos passaram. MOLA Full/DSC foi idêntico em DTLZ1/2/WFG4; a retomada preservou trajetória e contagem física. Na CI, Windows e Ubuntu passaram 50 testes, com dois testes NBI excluídos em cada plataforma. [Recibos](validation_checks.json), [CI](ci_validation.json).

As 120 buscas consumiram exatamente 6.000.000 consultas de otimização e 960 verificações adicionais de âncoras. Custos dos testes e diagnósticos são separados em [validation_costs.json](validation_costs.json). Os 8399 arquivos históricos protegidos conservaram seus hashes e `results/final` está vazio. A campanha e o merge na main não foram executados.

[Galeria de mapas de calor e curvas](figures.md). A fonte de execução foi idêntica nas 120 buscas; as matrizes, referências e escalas têm a mesma identidade em todos os algoritmos e condições de cada benchmark. O script de revisão em analysis_tools lê somente os CSVs publicados.

## Evidências locais e retomada

Os 120 históricos completos e checkpoints foram preservados localmente. [Armazenamento e retomada](storage_and_resume.md), [índice SHA-256](local_artifacts.csv). Arquivos binários de raw/cases não foram enviados ao GitHub; os relatórios consolidados são versionados.
