# Validação executada

Suíte local: {'tests': 197, 'failures': 0, 'errors': 0, 'skipped': 0}. Linha de base anterior à correção: 191 aprovados. Foram testados os quatro níveis lexicográficos, equivalência relativa ao mínimo de sobreposição na menor dimensão, empates, limites inválidos, candidatos sem certificado, inviabilidade, geometrias inconclusivas, ausência de cobertura, orçamento insuficiente, integridade, registro ativo único e congelamento idempotente.

Os casos conhecidos de DTLZ2, MaF6, MaF9, MaF13, MaF8 e WFG3 foram recalculados usando o núcleo geométrico do commit 347b3e9. Oito execuções pequenas de integração cobriram Full/DSE e os quatro algoritmos, com exatamente o mesmo ID/hash de payoff. Elas verificam interface e contadores; métricas foram desativadas e nenhum desempenho foi comparado. A retomada também foi comparada à execução ininterrupta.

A fonte de seleção interna, SVD, interseções, benchmarks, política histórica, otimizadores e NBI permanece idêntica à base. Os nove registros ativos foram carregados novamente e verificados contra suas identidades. Oito snapshots matemáticos públicos acompanham os relatórios; são cópias inativas de auditoria. O registro industrial é exclusivamente local.

Foi examinada também a compatibilidade algébrica de 52 CHIMs sem executar NBI: 13 contextos Full/grupo DSE apresentam degenerescência. Em MaF6, o Full e três dos quatro grupos DSE são degenerados. Isso é registrado em nbi_geometry_compatibility.json e não é usado como critério extra de seleção. Uma geometria vencedora não garante sucesso ou melhoria dos otimizadores.
