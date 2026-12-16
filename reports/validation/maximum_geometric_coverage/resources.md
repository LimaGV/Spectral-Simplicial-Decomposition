# Custos geométricos medidos

A é uma reexecução do seletor anterior para comparação; seus grupos operacionais já estavam congelados. B precisa de arranjo + seleção. Conferências independentes, diagnósticos de decisão, fronteira e I/O são incluídos no total do processo, sem entrar na soma dos dois componentes principais. RSS inclui interpretador/imports e o maior pico, inclusive diagnósticos opcionais.

| Benchmark | A seletor CPU/wall (s) | B arranjo + seletor CPU/wall (s) | Diferença wall B−A (s) | Total A/B wall (s) | Pico A/B (MiB) |
|---|---:|---:|---:|---:|---:|
| DTLZ1 | 0/4.4e-06 | 0/0.0082814 | +0.008277 | 0.0056196/0.0122342 | 94.0391/95.9062 |
| DTLZ2 | 0/4.3e-06 | 0/0.0089472 | +0.0089429 | 0.0059527/0.0132242 | 93.8828/96.2383 |
| DTLZ5 | 0.015625/0.0017017 | 0.015625/0.0129687 | +0.011267 | 0.0049212/0.0240517 | 94.1211/95.7969 |
| WFG3 | 0/0.0021332 | 0/0.0129787 | +0.0108455 | 0.0055331/0.0242732 | 93.7578/95.8633 |
| WFG4 | 0/3.7e-06 | 0/0.0074865 | +0.0074828 | 0.0055324/0.011638 | 93.8828/96.0898 |
| MAF8 | 13.4375/13.7137 | 1.60938/1.4682 | -12.2455 | 14.7293/6.66141 | 99.3398/134.5742 |
| MAF9 | 2.23438/2.2585 | 0.71875/0.636253 | -1.62225 | 2.56668/2.8391 | 99.1484/117.0078 |
| MAF13 | 0/0.0029697 | 0/0.0176876 | +0.0147179 | 0.0113664/0.0280696 | 94.2031/96.1172 |

As diferenças são observações de implementação em uma máquina, sem inferência de desempenho dos algoritmos multiobjetivo. Não existe obrigação de que o seletor novo seja mais lento: o motor de células evita recalcular interseções para todos os pares. Reusar A congelada é diferente de reexecutar seu seletor para esta comparação. Zero CPU em fases curtas é uma leitura do relógio do processo e vem acompanhada de wall; ausências/inconclusões não são preenchidas com zero.
