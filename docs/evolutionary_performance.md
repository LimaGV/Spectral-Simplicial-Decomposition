# Pilotos evolutivos e diagnóstico do histórico

**Estado final desta etapa: interrompida por solicitação do usuário.** Foram salvas 115 buscas integrais e 13 análises completas do histórico. O relatório em `reports/validation/evolutionary_performance/summary.md` distingue as comparações completas das pendências. O marcador `STOP_DIAGNOSTIC_QUEUE` mantém a fila diagnóstica encerrada; a retomada não foi autorizada. `scripts/finalize_evolutionary_partial.py` consolida somente os arquivos existentes, sem novas consultas aos benchmarks.

O protocolo em `configs/evolutionary_performance.yaml` fixa 180 execuções: dez benchmarks, três algoritmos, duas condições e as sementes de validação 202612151/152/153. Os 50.000 vetores de oito objetivos pertencem exclusivamente à otimização, incluindo a inicialização. A campanha definitiva permanece bloqueada. MOLA, NBI e torneamento não fazem parte desta etapa.

`mode: pilot` passou a aceitar NSGA-II, NSGA-III e MOEA/D. Seus operadores, parâmetros e seleção não foram alterados. O MOEA/D continua com Tchebicheff e ponto ideal atualizado nas duas condições; não foi introduzida normalização externa em sua escalarização. NSGA-III mantém 48 direções energy na dimensão objetiva de cada problema. Todas as variáveis e as restrições originais são mantidas; MaF9 usa o reparo e a barreira de viabilidade já existentes.

O intervalo de checkpoints é infraestrutura, não parâmetro de busca: `checkpoint_interval_evaluations: 5000` grava aproximadamente a cada 5.000 consultas e nas fronteiras obrigatórias. O padrão continua uma gravação por callback nos outros experimentos. O teste de regressão compara o histórico completo com intervalo 1, intervalo 5000 e uma execução interrompida/retomada, sem diferenças de trajetória.

`history.npz` preserva X, F e phase e acrescenta G, H e group diretamente dos vetores já pagos. As linhas pertencem somente à otimização, sem incluir as oito verificações das âncoras. Os contadores por grupo permitem reconstruir as fronteiras. Nenhuma consulta extra é necessária para conferir a viabilidade ou diagnosticar o histórico. Custos operacionais e os custos originais compartilhados das payoffs permanecem separados.

Dois conjuntos são analisados com os mesmos registros congelados de referência:

- A: população final retornada pelo algoritmo, com a filtragem global já existente nos oito objetivos.
- B: união de todas as decisões viáveis avaliadas na busca, com filtragem global não dominada, sem truncamento. B serve somente ao diagnóstico.

A comparação inclui associação entre X e F, retenção de decisões e vetores objetivos, extremos por objetivo, indicadores e pontos excluídos somente do HV. O conjunto B pode ter mais ou menos pontos que A: pontos históricos melhores podem dominar várias soluções finais. A cardinalidade é um fator de confusão e não foi controlada por ablações.

Os marcos de 1.000, 5.000, 10.000, 25.000 e 50.000 usam prefixos proporcionais de todos os grupos, com divisão inteira e maiores restos das cotas congeladas. As cotas somam o marco e os prefixos foram testados como aninhados nos casos do estudo. Não se compara o primeiro grupo concluído com uma execução Full de mesmo contador serial. Com referência fixa, IGD+ deve não aumentar e HV deve não diminuir, respeitando tolerância absoluta 1e-10 e relativa 1e-9. Qualquer violação é registrada e impede aprovação silenciosa.

As definições das métricas continuam as de `src/dse/metrics.py`, sem mudar referência ou clipping. O custo de calcular indicadores do histórico é registrado separadamente do custo da execução. A memória da busca é o pico do processo até o resultado; o diagnóstico pode elevar o pico cumulativo, registrado em outro campo. Cada caso é executado em processo novo, com no máximo dois trabalhadores e BLAS em uma thread.

O HV exato dos históricos em oito objetivos apresentou custo elevado. `scripts/analyze_evolutionary_histories.py` permite calcular a mesma medida com o indicador WFG exato do MOEA Framework 5.1, sem executar seus otimizadores ou funções de teste. Antes do uso, 196 comparações com o backend canônico produziram diferença absoluta máxima de 2,11e-14 (`exact_hv_equivalence.json`). Os três primeiros diagnósticos completos usam o backend canônico; os outros dez usam WFG. Os recibos distinguem o motor, seu hash e CPU/memória do processo Java. O código-fonte canônico das métricas permaneceu intacto.

O motor opcional exige os caches locais já usados na validação MaF: `.cache/maf-validation/MOEAFramework-5.1/lib/` e `.cache/maf-validation/jdk/jdk-21.0.13.1+2/`. O helper `scripts/java/ExactHV.java` é compilado em `.cache/evolutionary-hv/`, usando o classpath dos JARs desse diretório `lib`. Esses caches não são publicados. As versões exatas dos dois scripts Python usadas durante a execução ficam preservadas localmente em `raw/support/`, antes da formatação editorial para publicação.

DTLZ5/6, WFG3 e MaF6 têm referências empíricas aproximadas cuja completude ainda não foi aprovada. Relatórios e gráficos identificam essa limitação. Spacing, entropia e cardinalidade não substituem indicadores de convergência; três sementes não autorizam significância estatística definitiva.

Os comandos abaixo documentam o protocolo original. Não foram retomados após o pedido de parada:

```powershell
$env:DSE_VALIDATE_WITHOUT_NBI='1'
$env:DSE_VALIDATE_WITHOUT_MOLA='1'
.\.venv\Scripts\python.exe scripts/validate_evolutionary_performance.py --phase preflight --workers 2
.\.venv\Scripts\python.exe scripts/validate_evolutionary_performance.py --phase pilots --workers 2
.\.venv\Scripts\python.exe scripts/report_evolutionary_performance.py
```

As verificações reduzidas precisam completar 60 casos sem falhas antes da matriz integral. Resultados concluídos são reutilizados com os recibos de consultas físicas, sem repetir a otimização. Os relatórios ficam em [evolutionary_performance](../reports/validation/evolutionary_performance/summary.md); arquivos de histórico, checkpoints e configurações por caso ficam em raw/, localmente. `--report` permite uma nova pasta para reprodução. Os scripts recusam outros algoritmos e não liberam a campanha definitiva.
