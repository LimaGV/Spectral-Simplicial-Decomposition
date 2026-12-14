# Contabilidade da preparação compartilhada

Preparação formal das nove instâncias: 290 consultas vetoriais e 2320 funções individuais. CPU total incluindo relatório inicial=72.921875s; tempo decorrido=74.223858s. Os CSVs discriminam cada instância e o custo de congelamento.

A construção canônica usa oito consultas classificadas como anchor_search. Toda candidata individual distinta por objetivo é verificada com uma consulta candidate_verification. Os vetores completos já pagos são combinados nas payoffs; construção, SVD, seleção, certificados algébricos e persistência custam tempo, sem novas consultas de objetivo. Falhas de chamadas continuam cobradas pelo Ledger. Cache de geometria não duplica CPU incremental nos registros repetidos.

As oito consultas canônicas da comparação antiga são um componente efetivamente executado da preparação nova; não são somadas outra vez como se fossem uma execução separada. O custo histórico de solver de torneamento é registrado, embora os passos de certificado/secular não consultem o modelo de funções.

Cada execução posterior cobra oito consultas reais frozen_payoff_verification. Retomadas usam o estado salvo e não repetem essa fase. Os resultados expõem o custo compartilhado integral, as consultas reais da execução e a soma hipotética se todo o custo compartilhado fosse debitado a cada execução. Essa soma é identificada como cenário de contabilização, sem fingir que corresponde a novas chamadas físicas.

A alocação justa da preparação compartilhada entre Full/DSE, algoritmos e sementes ainda exige decisão de protocolo. Ela não é amortizada automaticamente nem descontada silenciosamente. A campanha nova é bloqueada explicitamente mesmo se gates gerais forem alterados. Os 50.000 continuam sendo o orçamento científico previsto; nenhuma execução desse tamanho foi feita.

Os testes de software são uma carga de validação separada dos custos de geração congelados. As 32 consultas exploratórias da v1 permanecem documentadas no manifesto histórico e não são atribuídas novamente à v2. A tabela exploratória anterior de DTLZ2 reutilizou apenas valores congelados, com zero consultas novas. A preparação formal v2 faz e cobra suas próprias verificações; não reutiliza os custos medidos da v1.
