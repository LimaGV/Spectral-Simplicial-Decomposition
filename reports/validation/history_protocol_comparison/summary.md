# Full × DSC de máxima cobertura: três protocolos

120 execuções reutilizadas (96 anteriores + 24 B); 6.000.000 vetores de otimização já pagos; zero novas otimizações e zero consultas ao modelo. DSC A de MaF8/MaF9 foi excluído. Não foram incluídos DTLZ1/2/WFG4, que não possuem pilotos integrais de 50k neste conjunto.

| Protocolo | IGD+ melhora/piora/empata (20 comparações) | HV melhora/piora/empata/indisponível | HV disponível/verificado (120 arquivos) |
|---|---|---|---|
| conventional | 15/5/0 | 12/7/1/0 | 120/120 |
| history_nd | 8/12/0 | 2/2/1/15 | 44/39 |
| history_equal | 13/7/0 | 11/8/1/0 | 120/120 |

As comparações usam medianas das três sementes e ganhos relativos DSC frente a Full. HV de coortes incompletas não recebe mediana: valores ausentes ficam nulos. Um valor exato disponível e sua verificação independente têm estados separados. [Resultados individuais](results.csv), [medianas](medians.csv), [ganhos](gains.csv), [pares por semente](paired_gains.csv).

## Tabelas completas

### conventional

| Benchmark | Algoritmo | IGD+ Full | IGD+ DSC | Ganho (%) | HV Full | HV DSC | Ganho HV (%) | Cardinalidade Full/DSC |
|---|---|---:|---:|---:|---:|---:|---:|---|
| DTLZ5 | NSGA-II | 0.271989 | 0.0634464 | 76.6732 | 0.670387 | 1.43089 | 113.442 | 48/292 |
| DTLZ5 | NSGA-III | 0.115294 | 0.0697431 | 39.5084 | 1.0751 | 1.40953 | 31.1062 | 48/290 |
| DTLZ5 | MOEA/D | 0.118669 | 0.10412 | 12.2597 | 1.00665 | 1.11378 | 10.6429 | 47/151 |
| DTLZ5 | MOLA | 0.239448 | 0.184631 | 22.8932 | 0.80221 | 1.07192 | 33.6211 | 100/578 |
| WFG3 | NSGA-II | 0.0763831 | 0.057348 | 24.9205 | 1.45998 | 1.54198 | 5.61642 | 48/283 |
| WFG3 | NSGA-III | 0.110515 | 0.0607808 | 45.0024 | 1.30165 | 1.53042 | 17.5751 | 48/287 |
| WFG3 | MOEA/D | 0.128533 | 0.167141 | -30.0371 | 1.24013 | 1.12783 | -9.05545 | 15/168 |
| WFG3 | MOLA | 0.117356 | 0.0940737 | 19.8392 | 1.27391 | 1.3095 | 2.79376 | 100/476 |
| MAF8 | NSGA-II | 0.111829 | 0.0726354 | 35.0479 | 0.0402244 | 0.0526404 | 30.8668 | 48/221 |
| MAF8 | NSGA-III | 0.133346 | 0.0680589 | 48.9608 | 0.0429168 | 0.0578793 | 34.864 | 48/257 |
| MAF8 | MOEA/D | 0.0802841 | 0.138194 | -72.1311 | 0.0527497 | 0.0457714 | -13.2291 | 47/123 |
| MAF8 | MOLA | 0.299062 | 0.596137 | -99.3355 | 0.014741 | 0.00308904 | -79.0446 | 22/3 |
| MAF9 | NSGA-II | 21.0018 | 0.824876 | 96.0723 | 0 | 0.00194891 | pendente/indefinido | 48/247 |
| MAF9 | NSGA-III | 0.337715 | 0.511022 | -51.3175 | 0.0272839 | 0.0159535 | -41.5277 | 48/257 |
| MAF9 | MOEA/D | 0.121888 | 0.258755 | -112.29 | 0.0649049 | 0.0358605 | -44.7492 | 43/114 |
| MAF9 | MOLA | 26.0236 | 3.53005 | 86.4352 | 0 | 0 | 0 | 100/62 |
| MAF13 | NSGA-II | 0.33186 | 0.0812624 | 75.5131 | 0.280007 | 0.432382 | 54.4182 | 48/219 |
| MAF13 | NSGA-III | 0.444169 | 0.0896957 | 79.8059 | 0.0213355 | 0.393884 | 1746.15 | 48/250 |
| MAF13 | MOEA/D | 0.204362 | 0.158847 | 22.2717 | 0.389861 | 0.216722 | -44.4104 | 32/149 |
| MAF13 | MOLA | 0.454486 | 0.242415 | 46.6617 | 0.171217 | 0.071582 | -58.1922 | 100/320 |

### history_nd

| Benchmark | Algoritmo | IGD+ Full | IGD+ DSC | Ganho (%) | HV Full | HV DSC | Ganho HV (%) | Cardinalidade Full/DSC |
|---|---|---:|---:|---:|---:|---:|---:|---|
| DTLZ5 | NSGA-II | 0.0330458 | 0.0547968 | -65.8206 | pendente/indefinido | pendente/indefinido | pendente/indefinido | 16501/16312 |
| DTLZ5 | NSGA-III | 0.0544454 | 0.0563734 | -3.54121 | pendente/indefinido | pendente/indefinido | pendente/indefinido | 21387/13601 |
| DTLZ5 | MOEA/D | 0.0347984 | 0.0680954 | -95.6856 | pendente/indefinido | pendente/indefinido | pendente/indefinido | 32019/26199 |
| DTLZ5 | MOLA | 0.118295 | 0.0816884 | 30.945 | pendente/indefinido | pendente/indefinido | pendente/indefinido | 8217/12183 |
| WFG3 | NSGA-II | 0.0103817 | 0.0367255 | -253.751 | pendente/indefinido | pendente/indefinido | pendente/indefinido | 39265/22342 |
| WFG3 | NSGA-III | 0.0424193 | 0.0360864 | 14.9293 | pendente/indefinido | pendente/indefinido | pendente/indefinido | 28899/21344 |
| WFG3 | MOEA/D | 0.0348606 | 0.0760835 | -118.251 | pendente/indefinido | pendente/indefinido | pendente/indefinido | 11386/27922 |
| WFG3 | MOLA | 0.0766338 | 0.0732877 | 4.36642 | pendente/indefinido | pendente/indefinido | pendente/indefinido | 25244/20767 |
| MAF8 | NSGA-II | 0.0157703 | 0.0583044 | -269.711 | pendente/indefinido | 0.0609888 | pendente/indefinido | 4779/2526 |
| MAF8 | NSGA-III | 0.0322769 | 0.040311 | -24.8911 | pendente/indefinido | pendente/indefinido | pendente/indefinido | 7789/3257 |
| MAF8 | MOEA/D | 0.0246692 | 0.120819 | -389.758 | pendente/indefinido | pendente/indefinido | pendente/indefinido | 6982/2498 |
| MAF8 | MOLA | 0.299062 | 0.596137 | -99.3355 | 0.014741 | 0.00308904 | -79.0446 | 22/4 |
| MAF9 | NSGA-II | 7.82862 | 0.824876 | 89.4633 | 0 | 0.00194891 | pendente/indefinido | 766/1903 |
| MAF9 | NSGA-III | 0.113985 | 0.443843 | -289.389 | pendente/indefinido | 0.0244052 | pendente/indefinido | 5414/2966 |
| MAF9 | MOEA/D | 0.0289822 | 0.233402 | -705.33 | pendente/indefinido | pendente/indefinido | pendente/indefinido | 6583/3638 |
| MAF9 | MOLA | 3.69632 | 3.42254 | 7.40681 | 0 | 0 | 0 | 183/202 |
| MAF13 | NSGA-II | 0.124375 | 0.0520077 | 58.1847 | 0.459527 | 0.499605 | 8.72167 | 931/2673 |
| MAF13 | NSGA-III | 0.0986804 | 0.0646479 | 34.4876 | pendente/indefinido | pendente/indefinido | pendente/indefinido | 3783/3937 |
| MAF13 | MOEA/D | 0.115569 | 0.117367 | -1.55529 | pendente/indefinido | pendente/indefinido | pendente/indefinido | 3746/3854 |
| MAF13 | MOLA | 0.209803 | 0.200162 | 4.595 | 0.263257 | 0.103182 | -60.8056 | 1018/1323 |

### history_equal

| Benchmark | Algoritmo | IGD+ Full | IGD+ DSC | Ganho (%) | HV Full | HV DSC | Ganho HV (%) | Cardinalidade Full/DSC |
|---|---|---:|---:|---:|---:|---:|---:|---|
| DTLZ5 | NSGA-II | 0.299823 | 0.0861161 | 71.2777 | 0.826904 | 1.28568 | 55.4813 | 48/48 |
| DTLZ5 | NSGA-III | 0.108424 | 0.113244 | -4.4452 | 1.18507 | 1.22471 | 3.34557 | 48/48 |
| DTLZ5 | MOEA/D | 0.107313 | 0.104742 | 2.39553 | 1.20743 | 1.20574 | -0.139232 | 48/48 |
| DTLZ5 | MOLA | 0.192409 | 0.125574 | 34.7361 | 0.9304 | 1.15473 | 24.1111 | 100/100 |
| WFG3 | NSGA-II | 0.0980005 | 0.0785575 | 19.8397 | 1.34844 | 1.43817 | 6.65399 | 48/48 |
| WFG3 | NSGA-III | 0.0807333 | 0.0818208 | -1.34696 | 1.35111 | 1.40593 | 4.05767 | 48/48 |
| WFG3 | MOEA/D | 0.0774191 | 0.105988 | -36.9014 | 1.41432 | 1.2459 | -11.9078 | 48/48 |
| WFG3 | MOLA | 0.1084 | 0.0974976 | 10.0575 | 1.24784 | 1.24398 | -0.309108 | 100/100 |
| MAF8 | NSGA-II | 0.0728823 | 0.0921072 | -26.378 | 0.0515813 | 0.0476084 | -7.70232 | 48/48 |
| MAF8 | NSGA-III | 0.0733067 | 0.0760829 | -3.78711 | 0.0536977 | 0.0527689 | -1.72971 | 48/48 |
| MAF8 | MOEA/D | 0.069883 | 0.130167 | -86.2643 | 0.0531627 | 0.044498 | -16.2984 | 48/48 |
| MAF8 | MOLA | 0.520168 | 0.596137 | -14.6048 | 0.00255297 | 0.00308904 | 20.998 | 4/4 |
| MAF9 | NSGA-II | 7.86017 | 0.824876 | 89.5056 | 0 | 0.00194891 | pendente/indefinido | 48/48 |
| MAF9 | NSGA-III | 0.815944 | 0.808375 | 0.927623 | 0.00215564 | 0.00229748 | 6.58001 | 48/48 |
| MAF9 | MOEA/D | 0.859088 | 0.766051 | 10.8298 | 0.00125366 | 0.00351234 | 180.167 | 48/48 |
| MAF9 | MOLA | 3.9454 | 3.55588 | 9.87278 | 0 | 0 | 0 | 100/100 |
| MAF13 | NSGA-II | 0.202937 | 0.152908 | 24.6526 | 0.270428 | 0.254166 | -6.01343 | 48/48 |
| MAF13 | NSGA-III | 0.163648 | 0.137675 | 15.8709 | 0.272869 | 0.31275 | 14.6154 | 48/48 |
| MAF13 | MOEA/D | 0.191579 | 0.17067 | 10.9138 | 0.271774 | 0.192345 | -29.2263 | 48/48 |
| MAF13 | MOLA | 0.366269 | 0.218209 | 40.4239 | 0.080096 | 0.0948956 | 18.4774 | 100/100 |

## Divergências e conclusões

Há 0 divergências de verificação e 32 mudanças de classificação entre protocolos/indicadores. Estas últimas são sensibilidade ao arquivo, não erros de cálculo. [Mudanças de classificação](comparative_divergences.csv), [verificações](verification_divergences.csv), [efeito final→histórico](archive_changes.csv).

Todos os 360 IGD+ foram conferidos por implementação Java independente, usando toda a referência congelada; diferença absoluta máxima 1.38556e-13. A mesma implementação certifica antichain dos arquivos e, no histórico completo, que todo vetor viável excluído é dominado ou duplicado em objetivos. Hashes originais, associação X/F/G/H, duplicatas de decisões e normalização foram conferidos. [Integridade](integrity.csv).

O protocolo convencional conserva o arquivo final original. O histórico ND utiliza exclusivamente as 50.000 avaliações de otimização, incluindo inicialização, com não dominância global nos oito objetivos; verificações operacionais das âncoras são excluídas. O terceiro protocolo usa o mesmo k em cada par Full/DSC: min(48, ND Full, ND DSC) nos evolutivos e min(100, ND Full, ND DSC) no MOLA. Não há preenchimento com duplicatas.

A diversidade é uma seleção gulosa determinística farthest-first, com escala dos intervalos observados no par de históricos ND e semente mais afastada do centro dessa caixa; empates têm regra lexicográfica fixa. Essa escala serve somente à seleção: IGD+/HV mantêm ideal, nadir e referências originais, sem clipping. A seleção ocorre antes de carregar a frente de referência. [Cardinalidades e escalas observadas](selection.csv).

O histórico ND oferece mais informação que o arquivo final, mas também pode ter cardinalidade muito maior. O protocolo de cardinalidade igual controla esse fator dentro de cada par, sem isolar todas as diferenças de busca ou provar superioridade de uma seleção por diversidade. A conclusão sobre DSC deve ser específica ao protocolo; três sementes não sustentam inferência confirmatória. DTLZ5/WFG3 continuam avaliados contra referências empíricas congeladas, sem certificação da frente completa. HV acumulado tem orçamento limitado, com pendências explícitas; não se usa aproximação nem substituição por zero. Não há gráficos.

Mudanças de conclusão em IGD+: 10 das 20 combinações benchmark/algoritmo mudam classificação conforme o protocolo. O benefício descritivo DSC passa de 15/20 no arquivo final para 8/20 no histórico integral e 13/20 com cardinalidade igual. A comparação convencional é sensível ao arquivo; a cardinalidade igual não elimina todas as diferenças de busca e seleção. Sete testes independentes passaram; os 11.465 arquivos históricos protegidos conservaram seus hashes.
