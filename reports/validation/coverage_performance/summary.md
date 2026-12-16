# Pilotos B: MaF8/MaF9

24 buscas novas, 1.200.000 avaliações de otimização e 192 verificações de âncoras. 48 resultados Full/A reutilizados do commit 64021e6, sem novas buscas dessas condições. Arquivo final retornado e filtro ND global, sem substituição pelo histórico.

| Benchmark | Algoritmo | IGD+ Full/A/B | B vs A (%) | B vs Full (%) | HV Full/A/B | B vs A (%) | B vs Full (%) | ND Full/A/B | CPU Full/A/B (s) |
|---|---|---|---:|---:|---|---:|---:|---|---|
| MAF8 | NSGA-II | 0.111829/0.0959106/0.0726354 | 24.2676 | 35.0479 | 0.0402244/0.0453158/0.0526404 | 16.1636 | 30.8668 | 48/96/221 | 10.5781/10.4844/11.3281 |
| MAF8 | NSGA-III | 0.133346/0.118382/0.0680589 | 42.509 | 48.9608 | 0.0429168/0.0401443/0.0578793 | 44.178 | 34.864 | 48/96/257 | 12.2656/12.3438/14.75 |
| MAF8 | MOEA/D | 0.0802841/0.169068/0.138194 | 18.2614 | -72.1311 | 0.0527497/0.0324484/0.0457714 | 41.059 | -13.2291 | 47/81/123 | 12.5312/12.6562/14.8594 |
| MAF8 | MOLA | 0.299062/0.443904/0.596137 | -34.2942 | -99.3355 | 0.014741/0.00446241/0.00308904 | -30.7764 | -79.0446 | 22/8/3 | 24.875/24.2969/24.875 |
| MAF9 | NSGA-II | 21.0018/0.599292/0.824876 | -37.6417 | 96.0723 | 0/0.0116229/0.00194891 | -83.2322 | indefinido | 48/142/247 | 18.2969/19.75/18.9375 |
| MAF9 | NSGA-III | 0.337715/0.661673/0.511022 | 22.7682 | -51.3175 | 0.0272839/0.00787374/0.0159535 | 102.617 | -41.5277 | 48/139/257 | 20.6562/22.375/22.9062 |
| MAF9 | MOEA/D | 0.121888/0.453946/0.258755 | 42.9986 | -112.29 | 0.0649049/0.0161304/0.0358605 | 122.316 | -44.7492 | 43/75/114 | 19.1875/19.7812/20.7812 |
| MAF9 | MOLA | 26.0236/2.51317/3.53005 | -40.4618 | 86.4352 | 0/0/0 | 0 | 0 | 100/53/62 | 31.7812/30.25/30.9844 |

Percentuais positivos favorecem B; base zero com mudança mantém percentual indefinido e direção em gains.csv. São medianas de três sementes, sem inferência confirmatória. [Resultados individuais](results.csv), [medianas de todos os indicadores](medians.csv), [ganhos](gains.csv), [pares por semente](paired_gains.csv).

Limitações: B possui seis arquivos por execução, contra dois em MaF8 A e três em MaF9 A. Capacidades antes do filtro global: 48×K nos evolutivos e 100×K no MOLA. Cardinalidade e menor orçamento por grupo (8.333–8.334) são fatores de interpretação. Os tempos reutilizados pertencem à coleta anterior, que tinha análise IGD do histórico concorrente; B não executa essa análise. CPU/wall incluem fases do executor, inclusive checkpoints e indicadores finais, com separação no CSV. Os grupos B foram apenas carregados do commit 7a88558; referências não participaram de seleção.

Históricos completos X/F/G/H/fase/grupo e checkpoints B permanecem em raw/search. Não foi calculado HV do histórico, nem gerado gráfico. Falhas de busca: 0. Campanha desativada; MOLA limitado aos pilotos; NBI desativado.

## Verificações desta etapa

Cinco integrações indispensáveis passaram, com zero consultas ao modelo. As 24 buscas passaram domínio/viabilidade, associação às respostas pagas e orçamento; não houve falha ou reinício. As 192 verificações de âncoras são separadas das 1.200.000 avaliações de otimização. Os 11160 arquivos históricos protegidos mantiveram seus hashes. [Indicadores complementares](complementary_metrics.md), [manifesto](manifest.json), [históricos/checkpoints locais com SHA-256](local_artifacts.csv).
