# Custos, congelamento e preservação

Total instrumentado de preparação de referências: 1126619 consultas vetoriais de produção, 9012952 funções individuais. preparation_costs.csv discrimina cada instância, CPU/wall e rascunhos exploratórios preservados. Esses valores excluem a carga dos testes automatizados. Custo de geração/verificação prévio de DTLZ7/WFG4 permanece como proveniência, sem ser cobrado novamente como chamadas físicas antigas.

Foram preservados os rascunhos iniciais e seus custos. O refinamento mudou coordenadas de amostragem para respeitar uma região necessária de Pareto e cobrir setores raros, sem otimização de modelos nem dados de campanha. O custo de persistência/congelamento, com zero consultas, está em freezing_manifest.json. O arquivo WFG4 é algébrico e não exigiu chamadas adicionais ao modelo nesta preparação.

Os dez registros são imutáveis e endereçados por conteúdo; hashes de arquivo e registro, identidade das métricas, instância e versões são verificados. A leitura de snapshots públicos usa exatamente os mesmos arquivos/IDs, permitindo CI e reprodução sem regeneração. Importar artefatos preserva os custos originais e não consulta modelos. Corrupção e substituição de registro ativo são recusadas.

Dez payoffs sintéticas e a payoff industrial inativa foram preservadas com os mesmos hashes. Todas as especificações de problemas, kernel DSE, otimizadores e arquivos industriais continuam intactos. Nenhuma busca de payoffs foi chamada. O modelo de torneamento não executou; testes industriais e TOPSIS foram suspensos explicitamente conforme a exclusão temporária. O manifesto ativo tem dez benchmarks, mas o cadastro geral mantém onze para futura reintegração.

O plano contém 1.820 jobs desativados: 600 NSGA-II, 600 NSGA-III, 600 MOEA/D e 20 NBI; 910 por condição. Sementes, orçamento 50.000, MOLA excluído, sem ablações, campaign_enabled=false e results/final vazio. Os 2.877 arquivos históricos não foram tocados e auditorias concluídas não foram repetidas.
