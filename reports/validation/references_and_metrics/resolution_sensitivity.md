# Sensibilidade de IGD+ à resolução

| Instância | Resoluções efetivas | IGD+ A=128 por resolução | Variação relativa entre as duas últimas |
|---|---|---|---:|
| dtlz2 | 4096, 16384, 65536 | 0.202364987, 0.203589381, 0.203710501 | 0.000594569 |
| dtlz5 | 4096, 16384, 35464 | 0.0407719375, 0.0409240138, 0.0407750671 | 0.00365289 |
| dtlz6 | 4096, 16384, 36849 | 0.0191431103, 0.0194848277, 0.0197118763 | 0.0115184 |
| wfg3 | 4096, 16384, 36853 | 0.0366863996, 0.0360288701, 0.0362121382 | 0.00506096 |
| maf6 | 2790, 5580, 11161 | 0.0131447213, 0.0129914354, 0.0134854956 | 0.0366364 |
| maf8 | 4096, 16384, 65536 | 0.0628458103, 0.0625256839, 0.062333316 | 0.00308612 |
| maf9 | 4096, 16384, 65536 | 0.0677046307, 0.0691001135, 0.0697205992 | 0.0088996 |
| maf13 | 4096, 16384, 65536 | 0.048623164, 0.0484322728, 0.0480169593 | 0.00864931 |
| dtlz7 | 4096, 16384, 65536 | 0.164787988, 0.164909376, 0.164567163 | 0.00207947 |
| wfg4 | 4096, 16384, 65536 | 0.207506522, 0.206222797, 0.206378437 | 0.000754149 |

A=32 e A=128 são conjuntos viáveis independentes, gerados com sementes próprias e sem campanhas ou metaheurísticas. As referências em cada resolução são subconjuntos com extremos preservados do arquivo de maior resolução. O estudo mede a discretização dentro desse arquivo; não demonstra convergência global das quatro aproximações empíricas. Para arquivos menores, usam-se aproximadamente 1/4, 1/2 e todos os pontos, em vez de comparar três vezes o mesmo conjunto.

igd_resolution_sensitivity.csv contém todos os valores e contagens efetivas. Não foi escolhido um limiar após observar os resultados e nenhuma família foi ajustada para melhorar desempenho de algoritmos. DTLZ7 mantém cobertura de 128 regiões na referência final original. Os custos das etapas de refinamento de amostragem permanecem na contabilidade.
