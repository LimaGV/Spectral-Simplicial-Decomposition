# Pilotos de desempenho do DSC adaptativo — 16/12/2026

Base: `feature/adaptive-dsc`, commit `2fcca501427f002a0b3380ef47b5927799540202`. Branch: `validation/adaptive-dsc-performance`. Payoffs, âncoras, escalas, referências, espectros e grupos ativos são os artefatos imutáveis da preparação anterior, preservados por hashes. Não se repete sua seleção.

O piloto usa NSGA-II, NSGA-III, MOEA/D e MOLA em DTLZ5, WFG3, MaF8, MaF9 e MaF13, condições Full e DSC, sementes 202612151/152/153, população 48 e 50.000 consultas vetoriais de otimização incluindo inicialização. São 120 buscas, 6.000.000 consultas de otimização; as oito verificações das âncoras por execução são custo operacional adicional. A divisão por grupos usa quociente e resto inteiros. Os contadores de preparação e pós-processamento continuam separados; os custos históricos compartilhados são reutilizados sem contar novas consultas nem amortizar implicitamente.

A única correção no construtor evolutivo é evitar direções de referência para NSGA-II, que não as utiliza. Uma cópia com hash fixado da função do commit de base serve de comparação das trajetórias em todos os benchmarks/subconjuntos relevantes. NSGA-III e MOEA/D mantêm as direções energy e seus parâmetros; MOEA/D mantém Tchebicheff interno. Não se ajustam hiperparâmetros.

O MOLA só é aceito com a política adaptativa em `mode: pilot`, população 48, refinement 0.4, grids 30, arquivo 100 e intervalo interno de checkpoint 1000 já validado. Sua implementação/arquivos de autor são os mesmos da validação anterior e continuam locais. A campanha principal segue com três algoritmos; MOLA e NBI não são autorizados na campanha. Testes antigos extensos de MOLA permanecem excluídos; o marcador explícito `adaptive_mola_pilot` libera apenas os testes de integração necessários nesta revisão.

Há 64 casos reduzidos (oito benchmarks × quatro algoritmos × duas condições), com 997 consultas cada, e 16 conferências independentes de respostas por caso, fora desse orçamento. Domínio, viabilidade, associação X/F/G/H, arquivo ND global, consumo físico e reuso da payoff são conferidos. DTLZ1/2/WFG4 verificam identidade Full/DSC para MOLA; um teste adicional confirma a retomada sem repetir consultas nem verificações.

As buscas rodam em processos novos, BLAS em uma thread, no máximo dois trabalhadores. Nos testes reduzidos, dois são usados somente com pelo menos 5 GiB disponíveis. Nas buscas, o limite usa o maior pico observado nos 64 testes, acrescido de 25% por trabalhador, e reserva 2 GiB para o sistema e diagnóstico. A fila verifica a memória disponível antes de adicionar um segundo caso e reduz a concorrência quando necessário. O pico de RSS inclui interpretador, preparação, otimização e indicadores do arquivo final, sem ser apresentado como memória exclusiva do núcleo de busca. `raw/` guarda configurações, checkpoints, todos os vetores X/F/G/H, fases e identificadores de grupo. `cases/` e `raw/` permanecem locais; tabelas e gráficos consolidados são publicados.

O conjunto A é exatamente a população/arquivo final retornado pelos grupos e filtrado globalmente nos oito objetivos. Ele fundamenta IGD+, HV, spacing e entropia dos ganhos. B é o histórico viável ND global e permanece diagnóstico. Seus marcos 1k/5k/10k/25k/50k usam prefixos proporcionais das cotas congeladas, distribuídos por maiores restos; todos os grupos participam da comparação sincronizada. IGD+ usa a definição/normalização existente e não consulta o modelo. A análise do histórico registra CPU/memória separadamente.

O HV exato de B é uma etapa independente. Usa o indicador WFG exato já conferido contra o backend canônico em 196 comparações (mesma referência e normalização), com hashes do JAR/helper verificados. O limite operacional inicial é 30 segundos por caso e 300 segundos para a etapa, em ordem determinística que intercala benchmarks/algoritmos. Esse limite não altera a busca ou os indicadores concluídos: cálculos interrompidos permanecem pendentes, com HV nulo e custo parcial explícito. Nenhuma aproximação ou zero é colocado no lugar de uma pendência. Novas chamadas da etapa podem completar diagnósticos sobre os mesmos dados, sem novas avaliações do modelo.

O MOLA tem limite 100 por grupo; Full pode retornar até 100 e DSC até 100×K antes da filtragem global. Para os outros três algoritmos, esses limites são 48 e 48×K. Portanto cardinalidade é um fator de confusão explícito nas comparações do arquivo final e do histórico. Não se trunca ou substitui automaticamente o arquivo A para compensar esse efeito. A adequação futura do MOLA considera integração, orçamento, domínio, custos, retomada, desempenho Full e comparabilidade de arquivos, sem ser decidida por vitórias DSC.

DTLZ5 e WFG3 têm referências empíricas congeladas, sem certificação de completude/nadir. Três sementes fornecem descrição exploratória, sem teste confirmatório. A revisão não executa campanha definitiva nem realiza merge na main. O arquivo `configs/experiment.yaml` continua desativado e preservado.

Com dependências travadas e os arquivos locais do MOLA obtidos por `scripts/obtain_mola.py`, as etapas reproduzíveis são:

```powershell
$env:DSE_VALIDATE_WITHOUT_NBI='1'
$env:DSE_VALIDATE_WITHOUT_MOLA='1'
.\.venv\Scripts\python.exe scripts/validate_adaptive_performance.py --phase parity
.\.venv\Scripts\python.exe scripts/validate_adaptive_performance.py --phase preflight --workers 2
.\.venv\Scripts\python.exe scripts/validate_adaptive_performance.py --phase search --workers 2
.\.venv\Scripts\python.exe scripts/analyze_adaptive_performance.py --phase igd
.\.venv\Scripts\python.exe scripts/analyze_adaptive_performance.py --phase hv
.\.venv\Scripts\python.exe scripts/report_adaptive_performance.py
```

`--watch` permite que a análise IGD acompanhe buscas concluídas, com um trabalhador separado. `STOP_NEW_SEARCHES` impede que a fila inicie novos casos e preserva os já em andamento. Casos completos são reutilizados; interrupções com recibo seguro retomam o checkpoint. Sem recibo que permita contabilizar consultas físicas anteriores, a retomada é bloqueada para evitar repetir consultas sem contabilização. `--partial` no consolidador apresenta cobertura e pendências se houver interrupção.

O tempo principal por execução segue o recibo do executor e inclui suas fases exclusivas. O controlador registra adicionalmente CPU do processo novo (incluindo imports), wall da tarefa (sem criação do processo) e pico após a auditoria do resultado, para não misturar o custo de validação com o núcleo da busca. Esses campos adicionais passam a ser registrados na fila integral; os testes reduzidos preservam seus recibos originais.

## Resultado desta etapa

As 120 buscas foram concluídas, sem falhas, com 6.000.000 avaliações de otimização e 960 verificações de âncoras adicionais. As 20 comparações descritivas de medianas tiveram melhora DSC em 15 casos para IGD+ e 11 para HV; não há conclusão confirmatória. O MOLA permanece somente nos pilotos. A referência empírica de DTLZ5/WFG3, a diferença de cardinalidade dos arquivos e as perdas A/B limitam a interpretação.

[Relatório consolidado](../reports/validation/adaptive_dsc_performance/summary.md), [interpretação por benchmark](../reports/validation/adaptive_dsc_performance/interpretation.md), [gráficos](../reports/validation/adaptive_dsc_performance/figures.md) e [validação/preservação](../reports/validation/adaptive_dsc_performance/validation_checks.json). Há 120 históricos IGD+ e 600 marcos sincronizados. O HV exato dos históricos concluiu 12 casos na etapa independente de 300 segundos e deixou 108 pendentes, sem substituição por zero. Históricos completos e checkpoints permanecem locais, com [índice de hashes e instruções de retomada](../reports/validation/adaptive_dsc_performance/storage_and_resume.md).

Doze testes locais focais, 33 comparações de trajetória NSGA-II e 64 integrações reduzidas passaram. A CI do código executado passou nas duas plataformas, com 50 testes e duas exclusões NBI por plataforma. Os 8.399 arquivos históricos protegidos conservaram seus hashes. A campanha definitiva continua desativada e não houve merge na main.
