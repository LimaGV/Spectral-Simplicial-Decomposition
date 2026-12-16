# Interpretação por benchmark

Todos os valores citados são medianas das três sementes, salvo indicação explícita. As diferenças são descritivas e não demonstram causalidade isolada da decomposição, pois os arquivos finais têm capacidades diferentes. Nenhum resultado motivou ajuste de payoff, referência, grupos, hiperparâmetros ou indicador.

## DTLZ5 e WFG3

Em DTLZ5, os quatro algoritmos melhoraram IGD+ e HV com DSC. Em WFG3, NSGA-II, NSGA-III e MOLA melhoraram ambos, enquanto MOEA/D piorou ambos. A divisão em sete grupos mantém cerca de 7.143 consultas por grupo e repete o objetivo 8 em todos eles. Esses efeitos de exposição e alocação estão congelados e não foram ajustados. As referências empíricas congeladas não certificam a frente completa, o nadir ou convergência global.

## MaF8

MOLA piorou IGD+ (0.299062 → 0.443904) e HV; a cardinalidade final ND mediana caiu de 22 para 8. Seus arquivos ficaram abaixo da capacidade 100 por grupo. O IGD+ mediano do histórico também piorou (0.299062 → 0.403176), portanto a perda de qualidade não se explica somente pela retenção no arquivo final. A pequena quantidade de soluções e a variação entre sementes indicam dificuldades de cobertura e progresso com os parâmetros mantidos. NSGA-II melhorou ambos os indicadores; NSGA-III melhorou IGD+ e piorou HV; MOEA/D piorou ambos.

## MaF9

NSGA-II Full apresentou HV zero nas três sementes e IGD+ mediano 21.0018; DSC reduziu o IGD+ para 0.599292. NSGA-III e MOEA/D pioraram IGD+/HV com DSC. MOLA teve HV zero em ambas as condições nas três sementes, embora IGD+ final tenha caído de 26.0236 para 2.51317. A comparação dos históricos MOLA é menos favorável à magnitude desse ganho: 3.69632 Full e 2.51317 DSC.

Na semente 202612152, MOLA Full retornou A com IGD+ 19.0624, enquanto B contém soluções pagas com IGD+ 0.52447. Isso evidencia perda de informação relevante na seleção do arquivo final. A/B também diferem em cardinalidade; B não substitui A no resultado principal. HV zero decorre da caixa de referência fixa, não de ausência de soluções viáveis, e pontos fora dessa caixa continuam participando do IGD+.

## MaF13

NSGA-II e NSGA-III melhoraram os dois indicadores principais. MOEA/D e MOLA melhoraram IGD+ e pioraram HV, portanto as conclusões dependem do aspecto da aproximação observado. O grupo de seis arquivos, a repetição dos objetivos 2/3 e os pontos coincidentes preservam a geometria anterior; não houve separação artificial. Os indicadores complementares e os extremos por objetivo ajudam a descrever regularidade e cobertura, sem atribuir a divergência a uma única causa.

## Objetivos omitidos e viabilidade

O quadro usa o diagnóstico já calculado: arrependimento médio normalizado em relação ao melhor valor observado no próprio histórico viável. Para cada benchmark, mostra o algoritmo com maior diferença entre a mediana dos arrependimentos omitidos e incluídos, agregando seus grupos/sementes DSC. Índices de objetivo nos CSVs começam em zero. Essa diferença é um sinal descritivo, não uma métrica adicional de ranking nem uma comparação causal entre conjuntos de objetivos.

| Benchmark | Algoritmo | Arrependimento incluídos | Arrependimento omitidos |
|---|---|---:|---:|
| DTLZ5 | MOEA/D | 0.0453904 | 0.217397 |
| WFG3 | MOEA/D | 0.0103829 | 0.153719 |
| MAF8 | NSGA-III | 0.356196 | 0.732089 |
| MAF9 | MOLA | 50.3453 | 115.578 |
| MAF13 | MOLA | 1.76765 | 8.28906 |

Todos os 6.000.000 vetores de otimização passaram os limites de domínio, viabilidade G/H e verificação de associação das respostas. A conferência independente de respostas foi feita nos testes reduzidos; os arquivos finais das buscas integrais foram associados exatamente aos vetores pagos e filtrados globalmente em oito objetivos. Falhas de qualidade descritas acima não são classificadas como inviabilidade.

## Consumo computacional e decisão sobre MOLA

NSGA-II Full: CPU mediana 10.5781s, wall mediana 10.9964s e maior RSS observado 292.043MiB.

NSGA-III Full: CPU mediana 13.0469s, wall mediana 13.5893s e maior RSS observado 889.562MiB.

MOEA/D Full: CPU mediana 13.5s, wall mediana 13.993s e maior RSS observado 889.57MiB.

MOLA Full: CPU mediana 31.7812s, wall mediana 32.6248s e maior RSS observado 292.062MiB.

NSGA-II DSC: CPU mediana 13.1719s, wall mediana 13.7511s e maior RSS observado 291.828MiB.

NSGA-III DSC: CPU mediana 17s, wall mediana 17.6781s e maior RSS observado 975.832MiB.

MOEA/D DSC: CPU mediana 17.3594s, wall mediana 18.0513s e maior RSS observado 975.164MiB.

MOLA DSC: CPU mediana 30.25s, wall mediana 30.9731s e maior RSS observado 292.18MiB.

Tempos referem-se ao executor e incluem suas fases registradas; diagnóstico de histórico e auditoria adicional têm custos separados. Dois trabalhadores foram usados conforme memória disponível, com BLAS em uma thread; wall não representa execução isolada na máquina. MOLA permanece somente nos pilotos: integração e retomada passaram, mas o custo, a baixa cobertura em MaF8, a perda A/B em MaF9 e a diferença de capacidades exigem revisão explícita de sua adequação futura. Vitórias DSC não constituem critério automático de inclusão.
