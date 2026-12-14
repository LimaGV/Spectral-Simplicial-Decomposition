# Contabilidade da extensão

Payoffs novas: 100 consultas vetoriais. Migração: 72. Validação de produção: 3724. Verificação de referências: 16393. Total instrumentado dessas etapas: 20289 consultas vetoriais completas, 162312 funções individuais, sem incluir a carga dos testes automatizados.

Os 290 custos de consultas originais das nove seleções são preservados como proveniência, sem serem atribuídos como novas chamadas físicas desta extensão. Verificar novamente o conjunto completo de referência DTLZ7 custou 16.393 consultas. A referência WFG4 foi construída algebricamente na esfera, com zero consultas adicionais de produção nessa fase; decisões de frente WFG4 já foram verificadas na validação cruzada.

Cada implementação externa/escalar foi consultada em 3.724 vetores e seus custos estão discriminados, sem fingir que correspondem a chamadas adicionais ao modelo Pymoo. Certificados, combinação de vetores pagos, SVD e persistência custam tempo, sem consultas de objetivo. Tempos CPU/wall de produção e do processo pai da validação são registrados; CPU filho da JVM não foi medida separadamente.

Os registros mantêm os custos originais e a verificação da migração em campos separados, que também aparecem nos resultados de execução. A alocação da preparação compartilhada no teto científico de 50.000 continua pendente. Não há amortização implícita. A campanha permanece bloqueada e nenhuma comparação de desempenho Full/DSE ou cálculo de métricas foi feito.
