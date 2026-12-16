# Diagnóstico dos pilotos adaptativos

Os números abaixo são descritivos, com três sementes por combinação; nenhuma inferência confirmatória ou ajuste metodológico é feito.

| Algoritmo | IGD+ melhora/piora/empata | HV melhora/piora/empata |
|---|---:|---:|
| NSGA-II | 5/0/0 | 5/0/0 |
| NSGA-III | 4/1/0 | 3/2/0 |
| MOEA/D | 2/3/0 | 1/4/0 |
| MOLA | 4/1/0 | 2/2/1 |

Convergência tardia: 4 de 120 históricos não tiveram redução de IGD+ entre 25k e 50k além da tolerância numérica previamente fixada (1e-10 + 1e-9 relativa). Isso identifica igualdade numérica nesse intervalo, sem declarar convergência global.

| Algoritmo/condição | Redução mediana de IGD+ 25k→50k (%) |
|---|---:|
| NSGA-II Full | 23.2915 |
| NSGA-II DSC | 18.2252 |
| NSGA-III Full | 12.3133 |
| NSGA-III DSC | 24.9222 |
| MOEA/D Full | 31.5041 |
| MOEA/D DSC | 32.2204 |
| MOLA Full | 7.7724 |
| MOLA DSC | 13.4206 |

Em 12 arquivos finais, todos os pontos ND ficaram fora da caixa de referência do HV, produzindo HV exatamente zero; esses pontos continuam em IGD+. Houve 0 arquivos com apenas um ponto ND, para os quais spacing é indefinido. Não se substitui uma métrica ausente por zero.

| Exemplo de perda do arquivo final A | IGD+ A | IGD+ B | Redução usando B (%) | Pontos A/B |
|---|---:|---:|---:|---:|
| maf9 MOLA Full s=202612152 | 19.0624 | 0.52447 | 97.2487 | 100/185 |
| maf9 NSGA-II Full s=202612153 | 120.837 | 12.0151 | 90.0568 | 48/767 |
| dtlz5 NSGA-II Full s=202612153 | 0.271989 | 0.0322113 | 88.1571 | 48/16501 |
| maf8 NSGA-II Full s=202612153 | 0.132824 | 0.0157703 | 88.1269 | 48/5123 |
| wfg3 NSGA-II Full s=202612153 | 0.076674 | 0.0102486 | 86.6336 | 48/39265 |

B reúne mais consultas pagas e pode ter cardinalidade muito maior. A diferença A/B mostra informação não preservada no arquivo final, mas não isola a seleção ambiental da quantidade de pontos. B permanece exclusivamente diagnóstico.

| Algoritmo/condição | Mediana de pontos finais ND | Mediana de pontos históricos ND | Retenção mediana de decisões de B em A |
|---|---:|---:|---:|
| NSGA-II Full | 48 | 4779 | 0.711446% |
| NSGA-II DSC | 219 | 5770 | 1.64923% |
| NSGA-III Full | 48 | 7789 | 0.370077% |
| NSGA-III DSC | 250 | 5317 | 1.83611% |
| MOEA/D Full | 43 | 6982 | 0.320908% |
| MOEA/D DSC | 146 | 4473 | 1.61953% |
| MOLA Full | 100 | 1018 | 3.83104% |
| MOLA DSC | 320 | 1323 | 20.6349% |

Sobreposição: DTLZ5 e WFG3 repetem o objetivo 8 em todos os sete grupos (50.000 exposições, contra cerca de 7.143 para cada outro objetivo); MaF13 repete os objetivos 2/3 nos seis grupos. Essa assimetria de exposição é consequência dos grupos congelados, não uma alocação ajustada nesta etapa. MaF8/MaF9 têm sobreposição geométrica zero; as etiquetas repetidas em MaF9 continuam documentadas.

Os CSV de grupos e extremos permitem inspecionar prejuízo nos objetivos omitidos. O arrependimento é relativo ao melhor valor observado no próprio histórico, sem usar novos modelos e sem interpretação causal isolada. Spacing baixo pode coexistir com pouca cobertura; entropia dos ganhos mede equilíbrio entre objetivos e não diversidade espacial. IGD+/HV e curvas são avaliados em conjunto.

CPU/wall e RSS por caso incluem o núcleo do executor; o campo worker_resources acrescenta custo do trabalhador e auditoria. Históricos e HV possuem custos independentes. A reserva de memória e o número de trabalhadores estão em search_resources.json. As referências DTLZ5/WFG3 são empíricas congeladas e limitam as interpretações de convergência e ganhos.
