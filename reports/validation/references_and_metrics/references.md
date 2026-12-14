# Referências congeladas dos dez benchmarks sintéticos

| Instância | Fonte | Pontos | Tipo | Ideal | Nadir | HV ref. normalizada | Estado |
|---|---|---:|---|---|---|---|---|
| dtlz2 | referência analítica amostrada | 16392 | amostra analítica | [0]×8 | [1]×8 | [1.1]×8 | CONGELADA; frente analítica conhecida |
| dtlz5 | imagem relevante parametrizada + filtro finito | 16384 | empírica | [0]×8 | [0.6859642, 0.6859642, 0.8149339, 3.161972, 3.243288, 3.326696, 3.412248, 1] | [1.1]×8 | CONGELADA; aproximação limitada |
| dtlz6 | imagem relevante parametrizada + filtro finito | 16384 | empírica | [0]×8 | [0.7747848, 0.7747848, 10.86058, 10.88832, 10.91613, 10.94402, 10.97197, 1] | [1.1]×8 | CONGELADA; aproximação limitada |
| wfg3 | imagem relevante parametrizada + filtro finito | 16384 | empírica | [0]×8 | [3, 5, 7, 9, 11, 13, 14.16054, 16] | [1.1]×8 | CONGELADA; aproximação limitada |
| maf6 | imagem relevante parametrizada + filtro finito | 11161 | empírica | [0]×8 | [0.6955639, 0.6946753, 1.312356, 4.216885, 14.02351, 57.35323, 244.7069, 1] | [1.1]×8 | CONGELADA; aproximação limitada |
| maf8 | referência analítica amostrada | 17409 | amostra analítica | [0]×8 | [2]×8 | [1.1]×8 | CONGELADA; frente analítica conhecida |
| maf9 | referência analítica amostrada | 17409 | amostra analítica | [0]×8 | [1.84775907]×8 | [1.1]×8 | CONGELADA; frente analítica conhecida |
| maf13 | referência analítica amostrada | 16388 | amostra analítica | [0, 0, 0, 0.0625, 0.0625, 0.0625, 0.0625, 0.0625] | [1]×8 | [1.1]×8 | CONGELADA; frente analítica conhecida |
| dtlz7 | referência analítica amostrada | 16393 | amostra analítica | [0, 0, 0, 0, 0, 0, 0, 4.149031] | [0.8594009, 0.8594009, 0.8594009, 0.8594009, 0.8594009, 0.8594009, 0.8594009, 16] | [1.1]×8 | CONGELADA; frente analítica conhecida |
| wfg4 | referência analítica amostrada | 16392 | amostra analítica | [0]×8 | [2, 4, 6, 8, 10, 12, 14, 16] | [1.1]×8 | CONGELADA; frente analítica conhecida |

Congelamento significa um único conjunto fixo e auditável para todos os algoritmos e sementes; não transforma uma aproximação empírica em frente exata. Há seis descrições de frente analítica e quatro aproximações explicitamente limitadas. references.csv contém parâmetros e hashes completos. Os dez registros/datasets públicos estão em frozen/; o registro ativo local está em data/references/frozen/reference-metrics-v1.

DTLZ2: esfera unitária no ortante positivo, normais absolutas normalizadas e os oito eixos, com decisões inversas realizáveis. O arquivo anterior de 256 pontos é preservado como smoke-only. DTLZ7 e WFG4: reutilizados exatamente os 16.393/16.392 pontos e os mesmos hashes da extensão anterior; DTLZ7 cobre as 128 regiões e WFG4 mantém as escalas 2i.

MaF8: todos os pontos do octógono são Pareto ótimos; fora de seu fecho convexo, a projeção reduz as distâncias aos vértices. Usam-se estratos triangulares de área igual, arestas, vértices e centro. MaF9: região Pareto poligonal da formulação canônica com o domínio já validado; a referência foi avaliada com as mesmas restrições, sem reparar ou alterar decisões. Nadir MaF8=2; MaF9=2*cos(pi/8), por simetria de vértices/retas opostas.

MaF13: substituir os três resíduos por zero reduz ou mantém os oito objetivos. A frente dos três primeiros é S² no ortante positivo; os cinco últimos repetem u²+v^10+w^10. Sua faixa é [1/16,1], atingida em (0,1/sqrt(2),1/sqrt(2)) e nos eixos. Os oito objetivos são preservados, incluindo todas as cinco colunas repetidas.

As referências são verificadas quanto a oito colunas finitas, decisões viáveis quando disponíveis, não dominância no conjunto finito, duplicatas, extremos, estratos de cobertura e distâncias L1 entre vizinhos. Estatísticas, resíduos e proveniência estão em quality_evidence.json. Igualdade de cosseno no polo e coordenada f8 prescrita são representadas pelo seu valor matemático exato na referência, com resíduo de realizabilidade medido contra o modelo numérico inalterado. Isso não é clipping da normalização.
