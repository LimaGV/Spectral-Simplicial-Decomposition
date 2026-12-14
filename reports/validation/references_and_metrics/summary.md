# Referências de Pareto e métricas — consolidação executada

Dez referências e conjuntos de parâmetros foram congelados. Seis usam descrições analíticas conhecidas; DTLZ5/6, WFG3 e MaF6 são aproximações independentes explicitamente limitadas. O bloqueio científico global de referências/normalização permanece, além dos bloqueios de preparação compartilhada e NBI.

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

DTLZ7 e WFG4 preservam exatamente os arquivos preparados na etapa anterior. MaF13 mantém a representação completa em oito objetivos, com cinco respostas repetidas. As referências incompletas de curva/linha não foram adotadas como frentes completas das instâncias de oito objetivos.

Testes locais: 243 aprovados, 11 ignorados explicitamente, 0 falhos e 0 erros. Incluem contratos analíticos, integridade, realizabilidade, cobertura e consistência de referências/normalização entre Full e DSE. Ruff passou; a CI Windows/Ubuntu é conferida após o push.

Preparação instrumentada: 1126619 consultas vetoriais, com rascunhos e custos preservados. Nenhuma execução de torneamento, TOPSIS, metaheurística de construção de referência ou campanha definitiva. Payoffs/grupos e otimizadores foram preservados. Manifesto ativo: exatamente 1.820 jobs desativados.

Relatórios: [referências](references.md), [limites de completude](completeness_limits.md), [métricas](normalization_and_metrics.md), [sensibilidade](resolution_sensitivity.md), [custos e preservação](preparation_and_preservation.md). Dados, parâmetros completos e hashes: references.csv e frozen/. A normalização é fixa por instância e compartilhada por todos os algoritmos e sementes.
