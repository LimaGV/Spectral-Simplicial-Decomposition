# MOLA — APROVADO COM RESSALVAS

O MOLA está tecnicamente apto para integrar o estudo nas dez instâncias sintéticas configuradas, com as ressalvas abaixo. A decisão usa fidelidade às rotinas dos autores, orçamento, estabilidade, reprodutibilidade, viabilidade e infraestrutura; não depende de DSE superar Full. A campanha definitiva continua desativada e MOLA permanece condicional.

Foram concluídos **36 pilotos de 50.000 avaliações de otimização**, seis benchmarks × Full/DSE × três sementes exclusivas. Houve **zero falhas e 0 advertências**. Em cada caso foram conferidas 50.008 consultas físicas: 50.000 da busca e oito das âncoras; 400.064 funções objetivo individuais. Todas as decisões retornadas eram viáveis, o arquivo global era não dominado e cada arquivo local respeitou o limite 100. Os oito objetivos das decisões retornadas foram novamente conferidos por uma auditoria independente, cujas 3622 consultas têm contador separado e não alimentam a busca.

A versão final passou 36 casos reduzidos de 997 avaliações antes dos pilotos. Após sua aprovação, completou 24 casos reduzidos adicionais: DTLZ5, DTLZ6, WFG3 e MaF13 × Full/DSE × três sementes. As checagens preliminares de 193 avaliações e da versão anterior ao processamento em lote estão preservadas localmente; seus CSV ficam disponíveis para rastreabilidade, sem serem misturados aos pilotos finais.

## Resultados dos pilotos

Cada célula de indicador/tempo abaixo é a mediana de três sementes; memória é o maior pico observado. Valores individuais, alocações, custos compartilhados originais e contadores de todas as etapas estão em [pilot.csv](pilot.csv) e [pilot.json](pilot.json). Spacing e entropia seguem exatamente as definições congeladas do projeto.

| Benchmark | Condição | ND mediana | IGD+ | HV | Spacing | Entropia | CPU s | Wall s | Pico MiB |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| dtlz2 | Full | 100 | 1.05029 | 9.16551e-05 | 0.644092 | 0.815321 | 62.5625 | 64.5421 | 284.367 |
| dtlz2 | DSE | 68 | 2.01191 | 0 | 0.202671 | 0.93391 | 56.4531 | 58.4661 | 284.496 |
| dtlz7 | Full | 99 | 0.36377 | 0.304836 | 0.0275243 | 0.942689 | 61.3125 | 63.2069 | 296.441 |
| dtlz7 | DSE | 19 | 0.350242 | 0.329492 | 0.158196 | 0.945551 | 61.9844 | 64.4963 | 295.676 |
| wfg4 | Full | 100 | 0.432026 | 0.658554 | 0.232125 | 0.949615 | 62.4688 | 64.3819 | 291.848 |
| wfg4 | DSE | 20 | 0.514776 | 0.449034 | 0.159341 | 0.966165 | 54.2188 | 56.2057 | 291.473 |
| maf6 | Full | 99 | 0.457922 | 0.147604 | 3.91692 | 0.604951 | 56.9062 | 58.6885 | 283.68 |
| maf6 | DSE | 255 | 3.78518 | 0 | 1.21399 | 0.933948 | 52.4531 | 54.205 | 282.871 |
| maf8 | Full | 22 | 0.299062 | 0.014741 | 0.441694 | 0.831436 | 43.5 | 44.9918 | 272.598 |
| maf8 | DSE | 8 | 0.443904 | 0.00446241 | 0.67545 | 0.769889 | 42.6094 | 44.0744 | 272.105 |
| maf9 | Full | 100 | 26.0236 | 0 | 1300.54 | 0.21892 | 50.6719 | 52.5477 | 273.387 |
| maf9 | DSE | 52 | 2.2106 | 0 | 474.564 | 0.191368 | 50.1875 | 51.9873 | 273.082 |

HV igual a zero significa que nenhuma solução contribui volume sob a caixa de referência fixa; não é falha de execução. Pontos excluídos somente do HV estão contados no JSON, continuando em IGD+, Spacing e entropia. Não houve clipping nem ajuste da referência para melhorar resultados.

Os indicadores de MaF6 usam referência empírica aproximada cuja completude não foi aprovada. DTLZ5/6 e WFG3 têm a mesma limitação nos testes reduzidos. Nenhum registro de referência, normalização ou métrica foi modificado. Os demais registros também são amostras finitas, e não certificados de cobertura do resultado obtido pelo MOLA.

## Validação e diferenças

Suíte local completa permitida: **305 aprovados, 17 omitidos explicitamente, zero falhas/erros**, em 322 testes. Os omitidos incluem NBI, torneamento e TOPSIS conforme as exclusões vigentes. Ruff passou. A CI usa a mesma exclusão de NBI e executa em Windows/Ubuntu; os runs ficam na branch publicada. A suíte inclui paridade exata com a função original em gerações completas, dominância em 2/3/4/8 objetivos, arquivo limitado, geração parcial, domínios, consultas instrumentadas, retomada exata e dois processos com sementes isoladas.

Usou-se o [código original dos autores](https://github.com/PEREIRAJLJ/lichtenberg-algorithms/tree/0e69b6331904b28932ad8803d77ddf020c35de18), sem reimplementar a busca. As correções comprovadas e adaptações de integração estão na [auditoria](audit.md). O MATLAB v5 foi obtido e comparado por inspeção de código, sem alegar execução naquela linguagem. Código e arquivos MATLAB originais permanecem locais; o repositório Python não declara licença. Publicam-se componentes próprios, hashes e instruções de obtenção.

Parâmetros fixados antes dos pilotos: população 48, refinamento 0,4, grade 30 e arquivo 100; mesmos valores em Full/DSE. Sementes 202612151, 202612152 e 202612153, distintas das 30 definitivas. Sem ajuste de desempenho. [Protocolo de reprodução](../../../docs/mola_integration.md).

A primeira CI Ubuntu passou, mas revelou dois avisos de depreciação no teste paralelo: o helper genérico utilizava fork após carregar bibliotecas com threads. Corrigiu-se somente o contexto de criação dos processos para spawn e o teste passou a tratar esse aviso como erro. Os pilotos já utilizavam spawn explicitamente; código do algoritmo, driver, parâmetros, decisões e métricas permanecem os mesmos, sem repetir os pilotos. Os hashes originais das execuções foram preservados e distinguidos do hash da integração após a correção. [Evidência e escopo exato](parallel_start_method_fix.json).

## Custos e preservação

O pico de RSS observado chegou a 296.4 MiB por processo, incluindo interpretador e bibliotecas. CPU e wall de preparação, verificação, etapa espectral/simplicial, busca, checkpoints, pós-processamento, métricas e execução completa constam no JSON. O custo de persistência é efetivamente pago e não escondido no tempo da busca. Custos históricos das payoffs são preservados, registrados uma vez por instância e não debitados nem amortizados entre execuções.

Uma futura parcela MOLA de 600 execuções exigiria 30 milhões de consultas de otimização e 4.800 verificações de âncoras, além da preparação compartilhada única. A extrapolação atual é de aproximadamente 8.99 horas de CPU e 9.37 horas sequenciais; 4.68 horas com dois trabalhadores é apenas uma divisão idealizada. Os quatro benchmarks sem piloto integral foram estimados a partir dos testes reduzidos, sem apresentar projeções como medições. [Método, custos e limites](campaign_cost_estimate.json). Isso não estima o custo dos outros algoritmos nem executa a campanha.

Foram verificados 3548 arquivos protegidos, incluindo 2908 do histórico: nenhum alterado ou ausente. Benchmarks, payoffs, grupos, dimensões, referências, métricas e sementes definitivas permanecem iguais. `results/final` continua vazio, sem torneamento, NBI ou ablações. As alterações preexistentes de orçamento nos outros adaptadores foram preservadas como trabalho anterior; a integração MOLA não altera seus operadores ou formulações.

## Ressalvas e pendências

- Autorização de redistribuição do Python não declarada; obtenção local obrigatória, com hashes fixos.
- A figura elevada conserva o baixo posto do desenho dos autores; não houve substituição por uma distribuição em dimensão maior. O caso específico de três variáveis do MATLAB não faz parte das instâncias aprovadas.
- Validação técnica por pilotos finitos, sem garantia de convergência global ou superioridade estatística.
- Permanecem os bloqueios científicos de referências aproximadas e NBI. Retirou-se somente o bloqueio de alocação de preparação compartilhada, após os testes de contabilidade. MOLA não foi acrescentado ao manifesto definitivo de 1.820 execuções.

Evidências adicionais: [reduzidos](reduced.csv), [quatro restantes](remaining.csv), [avaliação estruturada](assessment.json), [proveniência](provenance.json), [ambiente](environment.json) e [preservação](preservation.json).
